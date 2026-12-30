"""Read-only offline checks for native Surge rulesets; not an engine validator."""
import ipaddress
import os
from pathlib import Path
import re
import unittest

from tools.surge.common import AI_URL, BASE, REPO_RAW, REPO_WEB, ROOT, SOURCE, SURGE, sections


OUTPUT = Path(os.environ.get('CONF_STAGE', ROOT)) / 'surge'
GENERATED = ('rule.conf', 'group.conf', 'head.conf', 'rewrite.conf')


def fields(line):
    return [p.strip().strip('"') for p in line.split(',')]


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
        self.sets = {n.removeprefix('Ruleset '): lines for n, lines in sections(SOURCE).items()
                     if n.startswith('Ruleset ')}
        self.rules = sections(OUTPUT / 'rule.conf')['Rule']

    def test_other_dedup_keeps_later_priority_and_options(self):
        from tools.surge.sync import deduplicate_other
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
        # Only read published components, never local profiles or credentials.
        paths = [OUTPUT / name for name in GENERATED] + [SURGE / 'host.conf', OUTPUT / 'rule_lite.conf']
        for path in paths:
            lines = path.read_text().splitlines()
            prefix = f'#!MANAGED-CONFIG {REPO_RAW}surge/{path.name} interval='
            self.assertRegex(lines[0], '^' + re.escape(prefix) + r'[1-9]\d*$', path.name)
            self.assertEqual(sum(line.startswith('#!MANAGED-CONFIG') for line in lines), 1, path.name)

    def test_single_source_and_published_rule_directory(self):
        self.assertTrue(self.sets)
        self.assertTrue(all(self.sets.values()))
        self.assertFalse((SURGE / 'aggregate').exists())
        self.assertFalse((SURGE / 'rule_aggregate.conf').exists())
        self.assertNotIn('#!include', (OUTPUT / 'rule.conf').read_text())

    def test_policy_free_payloads_and_no_duplicate_urls(self):
        urls = []
        for name, lines in self.sets.items():
            self.assertEqual(len(lines), len(set(lines)), name)
            for line in lines:
                p = fields(line)
                if p[0] in {'IP-CIDR', 'IP-CIDR6', 'IP-ASN'}:
                    self.assertIn(len(p), (2, 3), line)
                    self.assertIn(p[2:], ([], ['no-resolve']), line)
                    if p[0] != 'IP-ASN':
                        network = ipaddress.ip_network(p[1], strict=False)
                        self.assertEqual(network.version, 6 if p[0] == 'IP-CIDR6' else 4)
                    continue
                self.assertEqual(len(p), 2, (name, line))
                self.assertIn(p[0], {'RULE-SET', 'DOMAIN', 'DOMAIN-SUFFIX', 'DOMAIN-KEYWORD',
                                     'PROCESS-NAME', 'USER-AGENT', 'URL-REGEX'})
                if p[0] == 'RULE-SET':
                    if p[1].startswith('https://'):
                        self.assertTrue(p[1].startswith(BASE) or p[1] == AI_URL)
                        urls.append(p[1])
                    else:
                        self.assertIn(p[1], self.sets)
            expand(self.sets, name)
        self.assertEqual(len(urls), len(set(urls)))

    def test_outer_references_options_and_final(self):
        used = set()
        for line in self.rules:
            p = fields(line)
            self.assertIn(p[0], {'RULE-SET', 'GEOIP', 'FINAL'})
            if p[0] == 'RULE-SET':
                self.assertIn(len(p), {3, 4})
                self.assertIn(p[1], set(self.sets) | {'LAN'})
                if len(p) == 4:
                    self.assertIn(p[3], {'extended-matching', 'no-resolve'})
                self.assertNotIn(p[1], used)
                used.add(p[1])
        self.assertTrue(self.rules[-1].startswith('FINAL,'))
        self.assertEqual(sum(line.startswith('FINAL,') for line in self.rules), 1)

    def test_policies_and_priority(self):
        from tools import policy
        from tools.surge.sync import source_mapping
        mapping = source_mapping()
        rules, groups, interval = policy.load(mapping)
        # sections() drops comments, including disabled rules. Compare the raw body too.
        body = (OUTPUT / 'rule.conf').read_text().split('\n[Rule]\n', 1)[1]
        self.assertEqual(body.strip(), policy.surge_rules(rules, groups, mapping).strip())
        self.assertEqual((OUTPUT / 'group.conf').read_text(), policy.surge_groups(groups, interval))

    def test_group_dependencies_and_rule_policies(self):
        config = sections(OUTPUT / 'group.conf')
        dependencies = {}
        builtins = {'DIRECT', 'REJECT'}
        for line in config['Proxy Group']:
            name, value = [v.strip() for v in line.split('=', 1)]
            self.assertNotIn(name, dependencies)
            parts = re.split(r',(?=(?:[^"]*"[^"]*")*[^"]*$)', value)
            members = []
            for part in parts[1:]:
                part = part.strip()
                if part.startswith('include-other-group='):
                    members.extend(v.strip() for v in part.split('=', 1)[1].strip('"').split(','))
                elif '=' not in part:
                    members.append(part.strip('"'))
            dependencies[name] = members

        # External groups belong to the local profile; policy.load validates their IDs.
        visited = set()

        def visit(name, stack=()):
            if name in visited:
                return
            self.assertNotIn(name, stack, 'Circular policy-group dependency')
            for member in dependencies[name]:
                if member in dependencies:
                    visit(member, stack + (name,))
            visited.add(name)

        for name in dependencies:
            visit(name)
        for line in self.rules:
            p = fields(line)
            self.assertIn(p[1] if p[0] == 'FINAL' else p[2], set(dependencies) | builtins)

    def test_lite_rule_policies(self):
        lite = sections(OUTPUT / 'rule_lite.conf')
        self.assertEqual(lite['Proxy Group'], sections(OUTPUT / 'group.conf')['Proxy Group'])
        groups = {line.split('=', 1)[0].strip() for line in lite['Proxy Group']}
        self.assertEqual(len(groups), len(lite['Proxy Group']))
        self.assertTrue(lite['Rule'][-1].startswith('FINAL,'))
        for line in lite['Rule']:
            p = fields(line)
            self.assertIn(p[1] if p[0] == 'FINAL' else p[2], groups | {'DIRECT', 'REJECT'})

    def test_static_parser_rejects_excessive_depth_and_cycles(self):
        cyclic = {'A': ['RULE-SET,B'], 'B': ['RULE-SET,A']}
        with self.assertRaises(ValueError):
            expand(cyclic, 'A')
        too_deep = {str(i): ['RULE-SET,' + str(i + 1)] for i in range(9)}
        too_deep['9'] = ['DOMAIN,example.com']
        with self.assertRaises(ValueError):
            expand(too_deep, '0')

    def test_head_settings_syntax(self):
        settings = {}
        for line in sections(OUTPUT / 'head.conf')['General']:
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
        config = sections(OUTPUT / 'rule.conf')
        prefix = REPO_RAW + 'surge/rule/'
        from tools.surge.sync import source_mapping
        expected_files = source_mapping()
        self.assertEqual(set(expected_files), set(self.sets))
        config.pop('Rule')
        self.assertEqual(config, {'Ruleset ' + name: ['RULE-SET,' + prefix + filename]
                                  for name, filename in expected_files.items()})
        self.assertTrue((ROOT / 'LICENSE.blackmatrix7').is_file())
        self.assertEqual({p.name for p in (OUTPUT / 'rule').glob('*.list')}, set(expected_files.values()))
        for name, filename in expected_files.items():
            text = (OUTPUT / 'rule' / filename).read_text()
            rules = [line for line in text.splitlines() if line and not line.startswith('#')]
            self.assertTrue(rules, filename)
            self.assertEqual(len(rules), len(set(rules)), filename)
            self.assertFalse(any(line.startswith(('[', 'RULE-SET,', 'FINAL,')) for line in rules), filename)
            # Only Other undergoes cross-category deduplication.
            if name != 'Other' and not any(row.startswith('RULE-SET,') for row in self.sets[name]):
                self.assertEqual(rules, self.sets[name], filename)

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
