import json
import unittest
from collections import Counter

from tools.convert import convert


class ConvertTests(unittest.TestCase):
    def build(self, *rules, counts=None):
        if counts is None:
            counts = Counter(rule.partition(',')[0] for rule in rules)
        artifacts = convert({'Demo.list': '\n'.join(rules)}, {'Demo.list': counts})
        report = json.loads(artifacts.pop('generated/report.json'))
        self.assertEqual(len(artifacts), 3)
        self.stats = report['files']['Demo.list']
        return {t: artifacts[f'generated/{t}/rules/Demo.list'].splitlines()
                for t in ('mihomo', 'flclash', 'quanx')}

    def test_common(self):
        rules = ['DOMAIN,a.example', 'DOMAIN-SUFFIX,b.example', 'DOMAIN-KEYWORD,foo',
                 'IP-CIDR,192.0.2.0/24,no-resolve', 'IP-CIDR6,2001:db8::1,no-resolve', 'GEOIP,CN']
        result = self.build(*rules)
        self.assertEqual(result['quanx'], ['HOST,a.example,direct', 'HOST-SUFFIX,b.example,direct',
                         'HOST-KEYWORD,foo,direct', 'IP-CIDR,192.0.2.0/24,direct',
                         'IP6-CIDR,2001:db8::1/128,direct', 'GEOIP,CN,direct'])
        rules[4] = 'IP-CIDR6,2001:db8::1/128,no-resolve'
        self.assertEqual(result['mihomo'], rules)
        self.assertEqual(result['flclash'], rules)

    def test_report_and_attribution(self):
        result = self.build('# License: example', '# Rules: 2', 'DOMAIN,a.example', 'USER-AGENT,Test*',
                            counts={'DOMAIN': 3, 'USER-AGENT': 1, 'DOMAIN-SUFFIX': 2})
        self.assertEqual(result['mihomo'], ['# License: example', 'DOMAIN,a.example'])
        self.assertEqual(self.stats['DOMAIN']['raw'], 3)
        self.assertEqual(self.stats['DOMAIN']['deduplicated'], 1)
        self.assertEqual(self.stats['DOMAIN-SUFFIX']['deduplicated'], 0)
        for target in result:
            self.assertEqual(self.stats['DOMAIN']['targets'][target]['output'], 1)
            skipped = self.stats['USER-AGENT']['targets'][target]
            self.assertEqual(skipped['skipped'], 1)
            self.assertEqual(skipped['examples'], ['USER-AGENT,Test*'])
            self.assertEqual(skipped['reasons'], {'unsupported: USER-AGENT': 1})

    def test_logic_is_atomic(self):
        allowed = ['PROCESS-NAME,Example App', 'IP-ASN,123,no-resolve',
                   'OR,((IP-ASN,123,no-resolve),(NOT,((DOMAIN,b.example))))']
        result = self.build(*allowed, 'AND,((DOMAIN,a.example),(NOT,((URL-REGEX,^a(b,c){2,3}$))))')
        self.assertEqual(result['mihomo'], allowed)
        self.assertEqual(self.stats['AND']['targets']['mihomo']['reasons'], {'unsupported: URL-REGEX': 1})
        for target in ('flclash', 'quanx'):
            self.assertFalse(any(result[target]))

    def test_unknown_even_behind_unsupported(self):
        for line in ['NEW,x', 'AND,((USER-AGENT,*),(OR,((DOMAIN,a),(NEW,x))))']:
            with self.assertRaisesRegex(ValueError, 'NEW'):
                self.build(line)

    def test_invalid_values_or_options(self):
        for rule in ['IP-CIDR,192.0.2.0/33', 'IP-CIDR6,192.0.2.0/24', 'DOMAIN,x,no-resolve',
                     'IP-ASN,0', 'IP-CIDR,192.0.2.0/24,DIRECT', 'NOT,((DOMAIN,x),(DOMAIN,y))',
                     'AND,((DOMAIN,x))', 'OR,((DOMAIN,x),(DOMAIN,y)', 'OR,((DOMAIN,x)(DOMAIN,y))']:
            with self.subTest(rule=rule), self.assertRaises(ValueError):
                self.build(rule)
