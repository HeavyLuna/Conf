"""Read-only offline checks for native Surge rulesets; not an engine validator."""
import ipaddress
from pathlib import Path
import re
import unittest

from .common import AI_URL, BASE, REPO_RAW, REPO_WEB, ROOT, SOURCE, SURGE, sections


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
    published = sections(SOURCE)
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

    def test_other_dedup_keeps_later_priority_and_options(self):
        from .sync import deduplicate_other
        outputs = {'Early.list': '# Rules: 1\n\nDOMAIN,duplicate.test\n',
                   'Other.list': '# Rules: 4\n\nDOMAIN,duplicate.test\nDOMAIN,later.test\nIP-CIDR,1.2.3.0/24,no-resolve\nDOMAIN,keep.test\n',
                   'Later.list': '# Rules: 2\n\nDOMAIN,later.test\nIP-CIDR,1.2.3.0/24\n'}
        mapping = {'Early': 'Early.list', 'Other': 'Other.list', 'Later': 'Later.list'}
        deduplicate_other(outputs, mapping, ['RULE-SET,Early,DIRECT', 'RULE-SET,Other,Other',
                                           'RULE-SET,Later,Global'])
        self.assertNotIn('DOMAIN,duplicate.test', outputs['Other.list'])
        for rule in ('DOMAIN,later.test', 'IP-CIDR,1.2.3.0/24,no-resolve', 'DOMAIN,keep.test'):
            self.assertIn(rule, outputs['Other.list'])
        self.assertTrue(outputs['Other.list'].startswith('# Rules: 3\n'))

    def test_remote_components_have_update_headers(self):
        for path in SURGE.glob('*.conf'):
            expected = f'#!MANAGED-CONFIG {REPO_RAW}surge/{path.name} interval=86400'
            self.assertEqual(path.read_text().splitlines()[0], expected, path.name)
            self.assertEqual(sum(line.startswith('#!MANAGED-CONFIG')
                                 for line in path.read_text().splitlines()), 1, path.name)

    def test_single_source_and_published_rule_directory(self):
        self.assertEqual(len(self.sets), 18)
        self.assertTrue(all(self.sets.values()))
        self.assertFalse((SURGE / 'aggregate').exists())
        self.assertFalse((SURGE / 'rule_aggregate.conf').exists())
        self.assertNotIn('#!include', (SURGE / 'rule.conf').read_text())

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
                               ('Mainland Media', 'Global Media'),
                               ('Mainland Media', 'Mainland')]:
            self.assertLess(position(earlier), position(later))

    def test_custom_rules_and_optional_sg(self):
        for name, count in [('Global Custom', 24), ('Mainland Custom', 7),
                            ('US', 5), ('HK', 2), ('SG', 5)]:
            self.assertEqual(len(self.sets[name]), count)
            self.assertTrue(all(not line.startswith('RULE-SET,') for line in self.sets[name]))
        self.assertIn('DOMAIN-SUFFIX,proton.me', self.sets['Global Custom'])
        self.assertIn('DOMAIN-SUFFIX,meijutt.tv', self.sets['Mainland Custom'])
        self.assertEqual(self.sets['US'], self.sets['SG'])
        self.assertNotIn('RULE-SET,SG,"🇸🇬 SG"', self.rules)
        self.assertIn('# RULE-SET,SG,"🇸🇬 SG"', SOURCE.read_text())

    def test_emoji_groups_dependencies_and_rule_policies(self):
        definitions = resolve(SURGE / 'group.conf', 'Proxy Group')
        groups = {}
        dependencies = {}
        external = {'🛰️ Plan A', '🛰️ Plan B'}
        builtins = {'DIRECT', 'REJECT'}
        for line in definitions:
            name, value = [v.strip() for v in line.split('=', 1)]
            self.assertNotIn(name, groups)
            keep_emoji = {'🚀 Proxy', '🌏 Global', '🇨🇳 Mainland', '🌐 Nodes',
                          '🇭🇰 HK', '🇺🇸 US', '🇸🇬 SG', '🇯🇵 JP'}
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
                            ('🇸🇬 SG', '新加坡|狮城'), ('🇯🇵 JP', '日本')]:
            self.assertIn('include-other-group="🛰️ Plan A, 🛰️ Plan B"', groups[name])
            self.assertIn('policy-regex-filter=' + regex, groups[name])
        for line in self.rules:
            p = fields(line)
            policy = p[1] if p[0] == 'FINAL' else p[2]
            self.assertIn(policy, set(groups) | builtins)
        self.assertIn('Reject', groups)
        # Groups follow the existing categories, not the old service-specific groups.
        category_names = set(self.sets) - {'Global Custom', 'Mainland Custom', 'Other Direct'}
        expected_labels = category_names | {'Nodes', 'Proxy', 'JP'}
        self.assertEqual({name.split(' ', 1)[1] if name in keep_emoji else name for name in groups}, expected_labels)
        self.assertEqual(len(groups), 18)
        for obsolete in ['YouTube', 'Steam', 'Google FCM', 'HTTPDNS']:
            self.assertNotIn(obsolete, self.sets)
        # YouTube is matched by the Global Media aggregate, not a manual service list.
        self.assertIn('youtube', (SURGE / 'rule' / 'GlobalMedia.list').read_text().lower())
        self.assertTrue(any('/YouTubeMusic/YouTubeMusic.list' in l for l in self.sets['Google']))
        self.assertTrue(any('/GoogleFCM/GoogleFCM.list' in l for l in self.sets['Google']))
        self.assertTrue(any('/Steam/Steam.list' in l for l in self.sets['Game']))
        self.assertTrue(any('/BlockHttpDNS/BlockHttpDNS.list' in l for l in self.sets['Reject']))
        for name in ['🇭🇰 HK', '🇺🇸 US', '🇸🇬 SG', '🇯🇵 JP']:
            self.assertIn(name, dependencies['AI Suite'])
        self.assertEqual(dependencies['🚀 Proxy'], ['🛰️ Plan A', '🛰️ Plan B', '🌐 Nodes'])
        self.assertEqual(list(groups)[:2], ['🚀 Proxy', '🌐 Nodes'])
        for name, members in dependencies.items():
            country_groups = {'🇭🇰 HK', '🇺🇸 US', '🇸🇬 SG', '🇯🇵 JP'}
            self.assertEqual('🌐 Nodes' in members, name not in country_groups | {'🌐 Nodes'}, name)
            if name in country_groups:
                self.assertEqual(members, ['🛰️ Plan A', '🛰️ Plan B'], name)
        lite = sections(SURGE / 'rule_lite.conf')
        lite_groups = dict([v.strip() for v in line.split('=', 1)] for line in lite['Proxy Group'])
        # Both expose the same groups; business options may differ by edition.
        self.assertEqual(set(lite_groups), set(groups))
        for country in ('🇭🇰 HK', '🇺🇸 US', '🇸🇬 SG', '🇯🇵 JP'):
            self.assertEqual(lite_groups[country], groups[country])
        upstream = [fields(line)[1] for line in lite['Rule']
                    if line.startswith('RULE-SET,') and fields(line)[1].startswith('https://')]
        self.assertEqual(len(upstream), 11)
        for line in lite['Rule']:
            p = fields(line)
            self.assertIn(p[1] if p[0] == 'FINAL' else p[2], set(lite_groups) | builtins)
        choice_order = ['DIRECT', '🚀 Proxy', '🌐 Nodes', '🇭🇰 HK', '🇺🇸 US', '🇸🇬 SG', '🇯🇵 JP', 'REJECT']
        node_groups = {'🌐 Nodes', '🇭🇰 HK', '🇺🇸 US', '🇸🇬 SG', '🇯🇵 JP'}
        for name, members in dependencies.items():
            if name in node_groups or name == '🚀 Proxy':
                continue
            self.assertEqual(members, sorted(members, key=choice_order.index), name)
            self.assertEqual(members[0], 'DIRECT', name)
        self.assertEqual(fields(self.rules[-1]), ['FINAL', 'Other', 'dns-failed'])

    def test_media_sources_exact_and_no_legacy(self):
        self.assertNotIn('Global TV', self.sets)
        self.assertFalse((SURGE / 'rule/GlobalTV.list').exists())
        self.assertFalse((ROOT / 'legacy').exists())
        self.assertFalse((SURGE / 'legacy').exists())
        # Each media category references exactly one blackmatrix7 aggregate list.
        self.assertEqual(self.sets['Mainland Media'],
                         ['RULE-SET,' + BASE + 'ChinaMedia/ChinaMedia.list'])
        self.assertEqual(self.sets['Global Media'],
                         ['RULE-SET,' + BASE + 'GlobalMedia/GlobalMedia.list'])
        # The removed Asian/Other media categories leave no ruleset or published file.
        for obsolete in ['Asian Media', 'Other Media']:
            self.assertNotIn(obsolete, self.sets)
        for filename in ['AsianMedia.list', 'OtherMedia.list']:
            self.assertFalse((SURGE / 'rule' / filename).exists())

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

    def test_aggregate_preserves_rule_order_and_policies(self):
        config = sections(SURGE / 'rule.conf')
        prefix = REPO_RAW + 'surge/rule/'
        expected_files = {name: name.replace(' ', '') + '.list' for name in self.sets}
        self.assertEqual(config.pop('Rule'), self.rules)
        self.assertEqual(config, {'Ruleset ' + name: ['RULE-SET,' + prefix + filename]
                                  for name, filename in expected_files.items()})
        self.assertTrue((ROOT / 'LICENSE.blackmatrix7').is_file())
        self.assertEqual({p.name for p in (SURGE / 'rule').iterdir()}, set(expected_files.values()))
        for filename in expected_files.values():
            text = (SURGE / 'rule' / filename).read_text()
            rules = [line for line in text.splitlines() if line and not line.startswith('#')]
            self.assertTrue(rules, filename)
            self.assertEqual(len(rules), len(set(rules)), filename)
            self.assertFalse(any(line.startswith(('[', 'RULE-SET,', 'FINAL,')) for line in rules), filename)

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
        for section in ('Ruleset *', 'Rule'):
            self.assertIn(f'[{section}]\n#!include ' + REPO_RAW + 'surge/rule.conf', text)
        for line in text.splitlines():
            if line.startswith('#!include '):
                self.assertTrue(line.startswith('#!include ' + REPO_RAW), line)
        self.assertNotIn('build_rules.py', text)


if __name__ == '__main__':
    unittest.main()
