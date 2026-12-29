"""Keep historical migration assertions independent of future policy edits."""
import json
import tempfile
import unittest
from pathlib import Path

from tools import policy
from tools.data import dump, load_json
from tools.profiles import compile_profiles


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.baseline = load_json(Path(__file__).with_name('fixtures') / 'policy-baseline.json')
        self.mapping = self.baseline['mapping']
        self.inputs = self.baseline['input']
        self.rules = self.inputs['rules']['rules']
        self.groups = self.inputs['groups']['groups']
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def load(self):
        for key, data in self.inputs.items():
            (self.root / f'{key}.yaml').write_text(dump(data), encoding='utf-8')
        return policy.load(self.mapping, self.root)

    def test_migration(self):
        rules, groups, interval = self.load()
        self.assertEqual(policy.surge_rules(rules, groups, self.mapping), '\n'.join(self.baseline['rules']))
        self.assertEqual(policy.surge_groups(groups, interval), '\n'.join(self.baseline['groups']) + '\n')

    def test_shared_binding_order_and_display(self):
        self.groups['hk']['name'] = '🇭🇰 Test HK'
        self.rules[2], self.rules[3] = {'AISuite': 'hk'}, {'Reject': 'REJECT'}
        rules, groups, interval = self.load()
        text = policy.surge_rules(rules, groups, self.mapping)
        self.assertLess(text.index('AI Suite,"🇭🇰 Test HK"'), text.index('Reject,REJECT'))
        self.assertIn('"🇭🇰 Test HK"', policy.surge_groups(groups, interval))
        for path, body in compile_profiles(rules, groups, interval, {}).items():
            if not path.endswith('profile.json'):
                continue
            profile = json.loads(body)
            lines = profile.get('filter_remote', profile['rules'])
            ai = next(line for line in lines if 'AISuite' in line)
            reject = next(line for line in lines if 'Reject' in line)
            self.assertLess(lines.index(ai), lines.index(reject))
            self.assertIn('🇭🇰 Test HK', ai)
            self.assertNotIn('SG.list', body)

    def test_bad_groups(self):
        for change in [{'members': ['missing']}, {'members': []}, {'name': 'Other'},
                       {'name': 'DIRECT'}, {'name': 'a,b'}, {'type': 'automatic'}, {'filter': '['}]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.groups['hk'] = {**self.groups['us'], 'name': 'HK', **change}
                self.load()
        self.groups['hk'] = {**self.groups['us'], 'name': '🇭🇰 HK', 'filter': '香港'}
        self.groups['proxy']['members'] = ['plan_b', 'plan_a', 'nodes']
        with self.assertRaisesRegex(ValueError, 'plan_b'):
            self.load()
        self.groups['proxy']['members'] = ['plan_a', 'nodes']
        self.load()
        self.groups['global']['members'] = ['DIRECT', 'plan_b']
        with self.assertRaisesRegex(ValueError, 'plan_b'):
            self.load()

    def test_cycle(self):
        self.groups['proxy']['members'].append('other')
        with self.assertRaisesRegex(ValueError, 'cycle'):
            self.load()

    def test_invalid_rules(self):
        original = self.rules.copy()
        for bad in [original[:-1], original + original[-1:], original[::-1],
                    original[:-1] + [{'FINAL': {'enabled': False, 'dns-failed': True, 'policy': 'other'}}],
                    original[:2] + original[3:], original + [{'Missing': 'DIRECT'}],
                    [{'Reject': 'undefined'}] + original[:2] + original[3:],
                    [{'Reject': {'enabled': 'false', 'policy': 'reject'}}] + original[:2] + original[3:]]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.rules[:] = bad
                self.load()

    def test_duplicate_key(self):
        self.load()
        (self.root / 'rules.yaml').write_text('{"rules": [], "rules": []}', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Duplicate key'):
            policy.load(self.mapping, self.root)

    def test_missing_source(self):
        del self.mapping['SG']  # Disabled policies still need valid definitions.
        with self.assertRaisesRegex(ValueError, 'SG'):
            self.load()
