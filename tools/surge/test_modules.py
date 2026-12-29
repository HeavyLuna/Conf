"""Offline regression tests for module safety gates."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools.surge.modules import OUTPUT, UPSTREAMS, build, validate, check, specs


class ModuleTests(unittest.TestCase):
    def test_generated_module(self):
        check()

    def test_dependency_and_certificate_gates(self):
        examples = [
            '[Script]\nfetch = type=http-response,script-path=https://example.com/a.js\n',
            '[MITM]\nca-p12 = secret\n',
            '[URL Rewrite]\n^https://example.com - reject\n[MITM]\nhostname = %APPEND% *\n',
            '[URL Rewrite]\n^https://example.com - reject\n',
            '[URL Rewrite]\n#!include https://example.com/a.conf\n',
        ]
        with TemporaryDirectory() as directory:
            p = Path(directory) / 'test.sgmodule'
            for text in examples:
                with self.subTest(text=text):
                    p.write_text(text)
                    with self.assertRaises(ValueError):
                        validate(p)

    def test_local_build_is_deterministic(self):
        if any(not UPSTREAMS[s['upstream']].is_dir() for s in specs() if s['enabled']):
            self.skipTest('No local module upstream checkout')
        for name, text in build().items():
            self.assertEqual((OUTPUT / name).read_text(), text)


if __name__ == '__main__':
    unittest.main()
