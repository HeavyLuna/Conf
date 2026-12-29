"""Offline tests: module sources are tested separately in test_modules."""
import unittest
from unittest.mock import patch

from tools import features


class FeatureTests(unittest.TestCase):
    def test_exact_scope(self):
        for name in ('*', '*.*', '*.com', 'google.cn, *', 'google.cn\n[Proxy]'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                features._mitm({'hostnames': [name], 'exclude': []})
        scope = features._mitm({'hostnames': ['a.test', 'b.test'], 'exclude': ['a.test']})
        self.assertEqual(scope['hostnames'], ['b.test'])

    def test_public_settings(self):
        for key in ('external-controller-access', 'http-api', 'ca-p12', 'auth-key'):
            data = features.load_json(features.CONFIG / 'general.yaml')
            data['surge_general'][key] = 'FAKE_SECRET'
            with patch.object(features, 'load_json', return_value=data), self.assertRaises(ValueError):
                features.settings()

    @patch.object(features.modules, 'build', return_value={})
    def test_local_only_and_dependent_rewrite(self, _build):
        data = features.settings()
        data['features'].update(mitm=True, rewrite=True)
        data['mitm'] = {'hostnames': ['a.test'], 'exclude': ['excluded.test']}
        rule = dict(id='test', enabled=True, pattern='^https://a[.]test/ad/',
                    action='reject', target='', requires_mitm=True)
        data['rewrite'] = features._rewrites({'rewrite': [rule]})
        with patch.object(features, 'settings', return_value=data):
            files, _ = features.build(600)
            local = files['examples/surge-local.conf']
            self.assertIn('hostname = -excluded.test, a.test', local)
            self.assertNotIn('[Proxy]', local)
            self.assertNotIn('auth-key =', local)
            self.assertIn('interval=600', files['surge/head.conf'])
            self.assertNotIn('[MITM]', files['surge/head.conf'])
            self.assertIn('^https://a[.]test/ad/ - reject', files['surge/rewrite.conf'])
            data['features']['mitm'] = False
            files, _ = features.build(600)
            self.assertIn('MITM disabled', files['surge/rewrite.conf'])
            self.assertNotIn(' - reject', files['surge/rewrite.conf'])
            rule['requires_mitm'] = False
            with self.assertRaises(ValueError):
                features._rewrites({'rewrite': [rule]})
