"""Exercise transaction failures using synthetic inputs only."""
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import pipeline
from tools.profiles import TARGETS
from tools.surge import sync


class PipelineTests(unittest.TestCase):
    def test_permission_review_is_bound_to_outputs(self):
        manifest = {'outputs': {}}
        review = {'outputs_sha256': pipeline.digest(b'{}')}
        with patch.object(pipeline, 'load_json', return_value=review):
            for source in ('dler-io', 'blackmatrix7'):
                with self.assertRaisesRegex(ValueError, source):
                    pipeline.check_permissions(manifest)
                review[source] = 'fixture only'
            pipeline.check_permissions(manifest)
            manifest['outputs']['changed'] = 'new hash'
            with self.assertRaisesRegex(ValueError, 'review stale'):
                pipeline.check_permissions(manifest)

    def test_stale_inputs_fail_without_upstream(self):
        with TemporaryDirectory() as tmp, patch.object(pipeline, 'ROOT', Path(tmp)), \
                patch.object(pipeline, 'inputs', return_value={'source': 'changed'}):
            with self.assertRaisesRegex(ValueError, 'Build inputs changed'):
                pipeline.run(check=True)

    def test_orphan_output_rejected(self):
        for rel in ('surge/modules/Orphan.sgmodule', 'generated/quanx/rules/Old Rules.list'):
            with self.subTest(rel=rel), TemporaryDirectory() as tmp:
                root = Path(tmp).resolve()
                target = root / rel
                target.parent.mkdir(parents=True)
                target.write_text('orphan\n')
                (root / 'generated').mkdir(exist_ok=True)
                (root / 'generated/build.json').write_text('{"version": 1, "inputs": {}, "outputs": {}}')
                with patch.object(pipeline, 'ROOT', root), patch.object(pipeline, 'inputs', return_value={}):
                    with self.assertRaisesRegex(ValueError, 'Unregistered output'):
                        pipeline.run(check=True)

    def test_release_rejects_foreign_or_unrecorded_providers(self):
        with TemporaryDirectory() as tmp, patch.object(pipeline, 'ROOT', Path(tmp)):
            root = Path(tmp)
            self.write_release_profiles(root)
            (root / 'generated/flclash/profile.json').write_text(
                '{"rule-providers": {"A": {"url": "https://example.invalid/A.list"}}, "rules": []}\n')
            with self.assertRaisesRegex(ValueError, 'Unexpected release provider origin'):
                pipeline.release_check({'outputs': {}})
            (root / 'generated/flclash/profile.json').write_text(
                f'{{"rule-providers": {{"AISuite": {{"url": "{pipeline.REPO_RAW}generated/flclash/rules/AISuite.list"}}}}, "rules": []}}\n')
            with self.assertRaisesRegex(ValueError, 'Unrecorded release providers'):
                pipeline.release_check({'outputs': {}})

    def write_release_profiles(self, root):
        paths = [f'generated/{target}/profile.json' for target in TARGETS]
        pipeline.stage_files(root, dict.fromkeys(paths, '{"rules": []}\n'))
        return paths

    def test_release_requires_indexed_matching_snapshot(self):
        # Git hooks can export paths to the caller's repository and index.
        # Isolate both the fixture commands and release_check's own Git calls.
        env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
        with TemporaryDirectory() as tmp, patch.object(pipeline, 'ROOT', Path(tmp)), \
                patch.dict(os.environ, env, clear=True):
            root = Path(tmp)
            profiles = self.write_release_profiles(root)
            required = [pipeline.MANIFEST, 'init.sh', 'tools/manage.py', 'scripts/render.js']
            pipeline.stage_files(root, dict.fromkeys(required, 'fixture\n'))
            manifest = {'inputs': {}, 'outputs': dict.fromkeys(profiles, 'hash')}

            def git(*args):
                subprocess.run(['git', *args], cwd=root, check=True, capture_output=True)

            git('init', '-q')
            with self.assertRaisesRegex(ValueError, 'missing indexed files'):
                pipeline.release_check(manifest)
            git('add', '--', *profiles, *required)
            pipeline.release_check(manifest)
            (root / '.gitignore').write_text('/private/\n')
            pipeline.stage_files(root, {'private/test.txt': 'fixture'})
            git('add', '-f', '--', 'private/test.txt')
            with self.assertRaisesRegex(ValueError, 'Ignored files'):
                pipeline.release_check(manifest)
            git('rm', '--cached', '--', 'private/test.txt')
            (root / 'scripts/render.js').write_text('unstaged change\n')
            with self.assertRaisesRegex(ValueError, 'differ from the index'):
                pipeline.release_check(manifest)

    def test_target_specific_shrinkage(self):
        with self.assertRaisesRegex(ValueError, 'flclash'):
            pipeline.check_shrinkage({'A': {'flclash': 100}}, {'A': {'flclash': 49}})

    def test_obsolete_outputs_are_owned_and_rollback(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            path = root / 'surge/modules/Old.sgmodule'
            path.parent.mkdir(parents=True)
            path.write_text('old')
            obsolete = {'surge/modules/Old.sgmodule': pipeline.digest(b'old')}
            with self.assertRaises(FileNotFoundError):
                pipeline.install(root, root / 'stage', ['missing'], obsolete)
            self.assertEqual(path.read_text(), 'old')
            path.write_text('user edit')
            with self.assertRaisesRegex(ValueError, 'Refusing to remove'):
                pipeline.install(root, root / 'stage', [], obsolete)
            path.write_text('old')
            pipeline.install(root, root / 'stage', [], obsolete)
            self.assertFalse(path.exists())

    def test_upstream_errors_never_install(self):
        with patch.object(pipeline, 'install') as install, patch.object(pipeline, 'checkout', side_effect=TimeoutError):
            with self.assertRaises(TimeoutError):
                pipeline.run(True)
            install.assert_not_called()
        with patch.object(sync, 'source', return_value=['# no conditions']):
            with self.assertRaisesRegex(ValueError, 'Empty rule source'):
                sync.render(['RULE-SET,test'])

    def test_install_failure_restores_previous_files(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            stage = root / 'stage'
            (root / 'a').write_text('old')
            pipeline.stage_files(stage, {'a': 'new', 'b': 'new'})
            with self.assertRaises(FileNotFoundError):
                pipeline.install(root, stage, ['a', 'b', 'missing'])
            self.assertEqual((root / 'a').read_text(), 'old')
            self.assertFalse((root / 'b').exists())

    def test_private_material_blocked(self):
        with TemporaryDirectory() as tmp:
            for sample in ('auth-key = NOT_FOR_DELIVERY', 'ca-p12 = NOT_FOR_DELIVERY',
                           '{"auth-key": "NOT_FOR_DELIVERY"}',
                           'https://example.invalid/share?token=NOT_FOR_DELIVERY', 'tskey-auth-FAKE'):
                with self.assertRaises(ValueError):
                    pipeline.stage_files(Path(tmp), {'profile': sample})
