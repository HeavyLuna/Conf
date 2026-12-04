"""Read-only offline checks for native Surge rulesets; not an engine validator."""
import ipaddress
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parent.parent
SURGE = ROOT / 'surge'
BASE = 'https://raw.githubusercontent.com/blackmatrix7/ios_rule_script/refs/heads/master/rule/Surge/'
AI_URL = 'https://raw.githubusercontent.com/dler-io/Rules/refs/heads/main/Surge/Surge%203/Provider/AI%20Suite.list'
REPO_RAW = 'https://raw.githubusercontent.com/HeavyLuna/Conf/refs/heads/master/'
REPO_WEB = 'https://github.com/HeavyLuna/Conf/blob/refs/heads/master/'


def sections(path):
    """Parse the local project's limited INI structure, retaining include lines."""
    result = {}
    current = None
    for number, raw in enumerate(path.read_text().splitlines(), 1):
        line = raw.strip()
        if line.startswith('[') and line.endswith(']'):
            current = line[1:-1]
            if current in result:
                raise ValueError(f'{path}:{number}: duplicate section {current}')
            result[current] = []
        elif line.startswith('#!include '):
            if current is None:
                raise ValueError(f'{path}:{number}: include outside section')
            result[current].append(line)
        elif line and not line.startswith(('#', ';', '//')):
            if current is None:
                raise ValueError(f'{path}:{number}: content outside section')
            result[current].append(line)
    return result


def resolve(path, name, stack=()):
    """Resolve named detached sections; deliberately does not fetch any URLs."""
    pair = (path.resolve(), name)
    if pair in stack:
        raise ValueError(f'Circular include: {pair}')
    result = []
    for line in sections(path)[name]:
        if line.startswith('#!include '):
            for target in line[len('#!include '):].split(','):
                target = target.strip()
                if not target.startswith(REPO_RAW):
                    raise ValueError(f'Include must use the repository absolute URL: {target}')
                # Map this repository's URL to its checkout for offline checks.
                # This checks structure only; it does not check remote availability.
                child = (ROOT / target[len(REPO_RAW):]).resolve()
                if not child.is_relative_to(SURGE):
                    raise ValueError(f'Include outside Surge directory: {child}')
                result.extend(resolve(child, name, stack + (pair,)))
        else:
            result.append(line)
    return result


def fields(line):
    return [p.strip().strip('"') for p in line.split(',')]


def model():
    published = sections(SURGE / 'rule.conf')
    return {n[len('Ruleset '):]: lines for n, lines in published.items()
            if n.startswith('Ruleset ')}, published['Rule']


def expand(sets, name, stack=()):
    if name in stack:
        raise ValueError(f'Circular ruleset: {name}')
    if len(stack) >= 8:
        raise ValueError('Ruleset nesting exceeds 8 levels')
    result = []
    for line in sets[name]:
        p = fields(line)
        if p[0] == 'RULE-SET' and not p[1].startswith('https://'):
            result.extend(expand(sets, p[1], stack + (name,)))
        else:
            result.append(p)
    return result


class RuleTests(unittest.TestCase):
    def setUp(self):
        self.sets, self.rules = model()

    def test_published_rulesets_match_maintenance_files(self):
        sources = sorted((SURGE / 'rule').glob('*.list'))
        self.assertEqual(len(sources), 17)
        self.assertEqual(len(self.sets), 20)
        self.assertFalse((ROOT / 'tools/build_rules.py').exists())
        contents = (SURGE / 'rule.conf').read_text()
        self.assertNotIn('#!include', contents)
        self.assertNotIn(REPO_RAW + 'surge/rule/', contents)
        expected = {}
        for p in sources:
            for name, lines in sections(p).items():
                self.assertTrue(name.startswith('Ruleset '), name)
                name = name.removeprefix('Ruleset ')
                self.assertNotIn(name, expected)
                self.assertTrue(lines, name)
                expected[name] = lines
        self.assertEqual(self.sets, expected)

    def test_policy_free_payloads_and_no_duplicate_urls(self):
        urls = []
        for name, lines in self.sets.items():
            self.assertEqual(len(lines), len(set(lines)), name)
            for line in lines:
                p = fields(line)
                self.assertEqual(len(p), 2, (name, line))
                self.assertIn(p[0], {'RULE-SET', 'DOMAIN', 'DOMAIN-SUFFIX', 'DOMAIN-KEYWORD'})
                if p[0] == 'RULE-SET':
                    if p[1].startswith('https://'):
                        self.assertTrue(p[1].startswith(BASE) or p[1] == AI_URL)
                        urls.append(p[1])
                    else:
                        self.assertIn(p[1], self.sets)
            expand(self.sets, name)
        self.assertEqual(len(urls), len(set(urls)))
        self.assertEqual(self.sets['AI Suite'], ['RULE-SET,' + AI_URL])

    def test_outer_references_options_and_final(self):
        used = []
        for line in self.rules:
            p = fields(line)
            if p[0] == 'RULE-SET':
                self.assertIn(len(p), {3, 4})
                self.assertIn(p[1], set(self.sets) | {'LAN'})
                if len(p) == 4:
                    self.assertIn(p[3], {'extended-matching', 'no-resolve'})
                if p[1] != 'LAN':
                    used.append(p[1])
                    if any(row[0] == 'RULE-SET' for row in expand(self.sets, p[1])):
                        self.assertIn('extended-matching', p[3:])
        self.assertEqual(set(used), set(self.sets) - {'SG'})
        self.assertEqual(len(used), len(set(used)))
        self.assertEqual(self.rules[0], 'RULE-SET,LAN,DIRECT')
        self.assertEqual(self.rules[-2:], ['GEOIP,CN,"🇨🇳 Mainland"', 'FINAL,"Other",dns-failed'])
        self.assertEqual(sum(l.startswith('FINAL,') for l in self.rules), 1)

    def test_policies_and_priority(self):
        rows = {fields(l)[1]: fields(l) for l in self.rules if l.startswith('RULE-SET,')}
        for name in ['Mainland Custom', 'Other Direct']:
            self.assertEqual(rows[name][2], 'DIRECT')
        self.assertEqual(rows['Mainland'][2], '🇨🇳 Mainland')
        self.assertEqual(rows['Reject'][2], 'Reject')
        self.assertEqual(rows['Global Custom'][2], '🌏 Global')
        def position(name):
            return next(i for i, line in enumerate(self.rules)
                        if fields(line)[:2] == ['RULE-SET', name])
        for earlier, later in [('Mainland Custom', 'Reject'), ('Reject', 'AI Suite'),
                               ('AI Suite', 'Google'), ('AI Suite', 'Other'),
                               ('Global Custom', 'Game'), ('Other Direct', 'Other'),
                               ('Telegram', 'Global'),
                               ('Asian TV', 'GlobalMedia'), ('Media', 'GlobalMedia'),
                               ('MainlandMedia', 'Mainland')]:
            self.assertLess(position(earlier), position(later))
        # The broad GlobalMedia set must not be nested in the earlier Media set.
        self.assertFalse(any('/GlobalMedia/GlobalMedia.list' in l for l in self.sets['Media']))

    def test_custom_rules_and_optional_sg(self):
        for name, count in [('Global Custom', 24), ('Mainland Custom', 7),
                            ('US', 5), ('HK', 2), ('SG', 5)]:
            self.assertEqual(len(self.sets[name]), count)
            self.assertTrue(all(not line.startswith('RULE-SET,') for line in self.sets[name]))
        self.assertIn('DOMAIN-SUFFIX,proton.me', self.sets['Global Custom'])
        self.assertIn('DOMAIN-SUFFIX,meijutt.tv', self.sets['Mainland Custom'])
        self.assertEqual(self.sets['US'], self.sets['SG'])
        self.assertNotIn('RULE-SET,SG,"🇸🇬 SG"', self.rules)
        self.assertIn('# RULE-SET,SG,"🇸🇬 SG"', (SURGE / 'rule.conf').read_text())

    def test_emoji_groups_dependencies_and_rule_policies(self):
        definitions = resolve(SURGE / 'group.conf', 'Proxy Group')
        groups = {}
        dependencies = {}
        external = {'Plan A', 'Plan B'}
        builtins = {'DIRECT', 'REJECT'}
        for line in definitions:
            name, value = [v.strip() for v in line.split('=', 1)]
            self.assertNotIn(name, groups)
            keep_emoji = {'🚀 Proxy', '🌏 Global', '🇨🇳 Mainland', '🌐 All select',
                          '🇭🇰 HK', '🇺🇸 US', '🇸🇬 SG', '🇯🇵 Jp'}
            if name not in keep_emoji:
                self.assertTrue(name.isascii(), name)
            parts = re.split(r',(?=(?:[^\"]*\"[^\"]*\")*[^\"]*$)', value)
            self.assertEqual(parts[0].strip(), 'select')
            members = []
            for part in parts[1:]:
                part = part.strip()
                if part.startswith('include-other-group='):
                    members.extend(v.strip() for v in part.split('=', 1)[1].strip('"').split(','))
                elif '=' not in part:
                    members.append(part.strip('"'))
            groups[name] = value
            dependencies[name] = members
        for name in groups:
            for member in dependencies[name]:
                self.assertIn(member, set(groups) | builtins | external, (name, member))
        def visit(name, stack=()):
            self.assertNotIn(name, stack, 'Circular policy-group dependency')
            for member in dependencies[name]:
                if member in groups:
                    visit(member, stack + (name,))
        for name in groups:
            visit(name)
        for name, regex in [('🇭🇰 HK', '香港'), ('🇺🇸 US', '美国'),
                            ('🇸🇬 SG', '新加坡|狮城'), ('🇯🇵 Jp', '日本')]:
            self.assertIn('include-other-group="Plan A, Plan B"', groups[name])
            self.assertIn('policy-regex-filter=' + regex, groups[name])
        for line in self.rules:
            p = fields(line)
            policy = p[1] if p[0] == 'FINAL' else p[2]
            self.assertIn(policy, set(groups) | builtins)
        self.assertIn('Reject', groups)
        # Groups follow the existing categories, not the old service-specific groups.
        category_names = set(self.sets) - {'Global Custom', 'Mainland Custom', 'Other Direct'}
        expected_labels = category_names | {'All select', 'Proxy', 'Jp'}
        self.assertEqual({name.split(' ', 1)[1] if name in keep_emoji else name for name in groups}, expected_labels)
        self.assertEqual(len(groups), 20)
        for obsolete in ['YouTube', 'Steam', 'Google FCM', 'HTTPDNS']:
            self.assertNotIn(obsolete, self.sets)
        self.assertTrue(any('/YouTube/YouTube.list' in l for l in self.sets['Media']))
        self.assertTrue(any('/YouTubeMusic/YouTubeMusic.list' in l for l in self.sets['Google']))
        self.assertTrue(any('/GoogleFCM/GoogleFCM.list' in l for l in self.sets['Google']))
        self.assertTrue(any('/Steam/Steam.list' in l for l in self.sets['Game']))
        self.assertTrue(any('/BlockHttpDNS/BlockHttpDNS.list' in l for l in self.sets['Reject']))
        for name in ['🇭🇰 HK', '🇺🇸 US', '🇸🇬 SG', '🇯🇵 Jp']:
            self.assertIn(name, dependencies['AI Suite'])
        self.assertEqual(dependencies['🚀 Proxy'], ['Plan A', 'Plan B', '🌐 All select'])
        direct_defaults = {'🇨🇳 Mainland', 'MainlandMedia', 'Apple'}
        node_groups = {'🌐 All select', '🇭🇰 HK', '🇺🇸 US', '🇸🇬 SG', '🇯🇵 Jp'}
        for name, members in dependencies.items():
            if name in node_groups or name == '🚀 Proxy':
                continue
            expected = 'DIRECT' if name in direct_defaults else 'REJECT' if name == 'Reject' else '🚀 Proxy'
            self.assertEqual(members[0], expected, name)
        self.assertEqual(fields(self.rules[-1]), ['FINAL', 'Other', 'dns-failed'])

    def test_merged_global_media_and_no_legacy(self):
        self.assertNotIn('Global TV', self.sets)
        self.assertFalse((SURGE / 'rule/GlobalTV.list').exists())
        self.assertFalse((ROOT / 'legacy').exists())
        self.assertFalse((SURGE / 'legacy').exists())
        self.assertEqual(len(self.sets['GlobalMedia']), 45)
        for service in ['BBC', 'Netflix', 'AmazonPrimeVideo', 'Disney', 'DAZN']:
            self.assertTrue(any('/' + service + '/' + service + '.list' in l
                                for l in self.sets['GlobalMedia']))
        self.assertTrue(self.sets['GlobalMedia'][-1].endswith('/GlobalMedia/GlobalMedia.list'))

    def test_static_parser_rejects_duplicates_and_cycles(self):
        cyclic = {'A': ['RULE-SET,B'], 'B': ['RULE-SET,A']}
        with self.assertRaises(ValueError):
            expand(cyclic, 'A')
        too_deep = {str(i): ['RULE-SET,' + str(i + 1)] for i in range(9)}
        too_deep['9'] = ['DOMAIN,example.com']
        with self.assertRaises(ValueError):
            expand(too_deep, '0')

    def test_head_settings_syntax(self):
        settings = {}
        for line in resolve(SURGE / 'head.conf', 'General'):
            k, v = [p.strip() for p in line.split('=', 1)]
            self.assertNotIn(k, settings)
            settings[k] = v
        # Listener choices are user settings, not repository-wide invariants.
        for key in ['http-listen', 'socks5-listen']:
            host, port = settings[key].rsplit(':', 1)
            ipaddress.ip_address(host)
            self.assertTrue(1 <= int(port) <= 65535)
        for key in ['ipv6', 'allow-wifi-access', 'allow-hotspot-access',
                    'exclude-simple-hostnames', 'show-error-page-for-reject']:
            self.assertIn(settings[key], {'true', 'false'}, key)
        self.assertIn(settings['udp-policy-not-supported-behaviour'], {'DIRECT', 'REJECT'})
        self.assertGreater(float(settings['test-timeout']), 0)
        self.assertTrue(all(v.strip().startswith('https://')
                            for v in settings['encrypted-dns-server'].split(',')))
        for k in ['skip-proxy', 'always-real-ip']:
            values = [v.strip() for v in settings[k].split(',')]
            self.assertEqual(len(values), len(set(values)))
        for value in settings['skip-proxy'].split(','):
            if '/' in value:
                net = ipaddress.ip_network(value.strip(), strict=True)
                self.assertGreaterEqual(net.prefixlen, 7)
                self.assertTrue(net.is_private or net.is_link_local or net.is_loopback)

    def test_readme_local_links_and_native_import_example(self):
        text = (ROOT / 'README.md').read_text()
        for target in re.findall(r'\]\(<([^>]+)>\)', text):
            if target.startswith(REPO_WEB):
                target = target[len(REPO_WEB):]
            elif target.startswith('https://github.com/HeavyLuna/Conf/tree/refs/heads/master/'):
                target = target[len('https://github.com/HeavyLuna/Conf/tree/refs/heads/master/'):]
            elif target.startswith('https://'):
                continue
            self.assertTrue((ROOT / target.split('#')[0]).exists(), target)
        self.assertIn('[Ruleset *]\n#!include ' + REPO_RAW + 'surge/rule.conf', text)
        self.assertIn('[Rule]\n#!include ' + REPO_RAW + 'surge/rule.conf', text)
        for line in text.splitlines():
            if line.startswith('#!include '):
                self.assertTrue(line.startswith('#!include ' + REPO_RAW), line)
        self.assertNotIn('build_rules.py', text)


if __name__ == '__main__':
    unittest.main()
