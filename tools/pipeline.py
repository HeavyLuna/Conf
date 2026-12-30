"""Stage, test and install public outputs without touching personal files."""
import json
import os
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from tools import features, policy
from tools.convert import convert
from tools.data import dump, load_json
from tools.profiles import compile_profiles
from tools.surge import sync
from tools.surge.common import REPO_RAW, ROOT
from tools.upstream import checkout

SECRET = re.compile(r'(?im)(?:^\s*|")(?:ca-passphrase|ca-p12|auth-key|external-controller-access)"?\s*[:=]|'
                    r'-----BEGIN (?:RSA |EC )?PRIVATE KEY|[?&]token=|tskey-auth-')
MANIFEST = 'generated/build.json'


def digest(data):
    return sha256(data).hexdigest()


def inputs():
    fixed = ('data', 'convert', 'features', 'policy', 'profiles', 'pipeline', 'surge/common', 'surge/modules', 'surge/sync')
    # Never include names or hashes of unrelated files in the public manifest.
    configs = ('general', 'groups', 'mitm', 'modules', 'redistribution', 'rewrite', 'rules')
    paths = [ROOT / f'tools/{name}.py' for name in fixed] + [sync.SOURCE, ROOT / 'tools/surge/lite.conf']
    paths.extend(ROOT / 'config' / f'{name}.yaml' for name in configs)
    return {p.relative_to(ROOT).as_posix(): digest(p.read_bytes()) for p in paths}


def managed(name):
    return bool(re.fullmatch(r'(?:surge/rule/[A-Za-z0-9_-]+\.list|surge/modules/[A-Za-z0-9_-]+\.sgmodule|'
                             r'generated/(?:mihomo|flclash|quanx)/rules/[A-Za-z0-9_-]+\.list)', name))


def check_permissions(manifest):
    # Bind the human review to these exact public outputs, not a permanent flag.
    review = load_json(ROOT / 'config/redistribution.yaml')
    fingerprint = digest(json.dumps(manifest['outputs'], sort_keys=True).encode())
    for source in ('dler-io', 'blackmatrix7'):
        evidence = review.get(source) if isinstance(review, dict) else None
        if not isinstance(evidence, str) or not evidence.strip():
            raise ValueError(f'Redistribution not reviewed: {source}; outputs SHA256: {fingerprint}')
    if review.get('outputs_sha256') != fingerprint:
        raise ValueError(f'Redistribution review stale; outputs SHA256: {fingerprint}')


def release_check(manifest):
    refs = set()
    for target in ('surge', 'mihomo', 'flclash', 'quanx'):
        profile = load_json(ROOT / f'generated/{target}/profile.json')
        urls = [v['url'] for v in profile.get('rule-providers', {}).values()]
        urls += [line.split(',', 1)[0] for line in profile.get('filter_remote', [])]
        urls += [line.split(',')[1] for line in profile['rules'] if line.startswith('RULE-SET,https://')]
        for url in urls:
            if not url.startswith(REPO_RAW):
                raise ValueError('Unexpected release provider origin')
            refs.add(url.removeprefix(REPO_RAW))
    if refs - manifest['outputs'].keys():
        raise ValueError('Unrecorded release providers: ' + ', '.join(sorted(refs - manifest['outputs'].keys())))
    # Require the actual index contents, not just files present in the worktree.
    paths = [*manifest['inputs'], *manifest['outputs'], MANIFEST, 'init.sh', 'tools/manage.py', 'scripts/render.js']
    indexed = set(subprocess.check_output(['git', 'ls-files', '--cached', '-z'], cwd=ROOT).decode().split('\0'))
    ignored = subprocess.check_output(['git', 'ls-files', '--cached', '--ignored', '--exclude-standard', '-z'], cwd=ROOT)
    if ignored:
        raise ValueError('Ignored files present in release index; review locally before publishing')
    missing = sorted(set(paths) - indexed)
    if missing:
        raise ValueError('Release snapshot missing indexed files: ' + ', '.join(missing))
    result = subprocess.run(['git', 'diff', '--quiet', '--', *paths], cwd=ROOT)
    if result.returncode != 0:
        raise ValueError('Release files differ from the index; review and stage the intended snapshot first')


def check_shrinkage(previous, current):
    for name, before in previous.items():
        for target, count in before.items():
            if name in current and current[name][target] * 2 < count:
                raise ValueError(f'{name} ({target}): abnormal drop {count} -> {current[name][target]}')


def assemble(refresh=False):
    counts = {}
    outputs, config = sync.build(checkout(sync.CACHE, sync.UPSTREAM, 'master', refresh),
                                 checkout(sync.DLER_CACHE, sync.DLER_REMOTE, 'main', refresh), counts)
    rules, groups, interval = policy.load(sync.source_mapping())
    files, settings = features.build(interval)
    files['surge/group.conf'] = policy.surge_groups(groups, interval)
    lite = (ROOT / 'tools/surge/lite.conf').read_text(encoding='utf-8')
    files['surge/rule_lite.conf'] = files['surge/group.conf'].replace(
        'surge/group.conf', 'surge/rule_lite.conf', 1) + '\n' + lite
    files['surge/rule.conf'] = config
    files[sync.LICENSE.name] = (sync.CACHE / 'LICENSE').read_text(encoding='utf-8')
    files.update({'surge/rule/' + name: text for name, text in outputs.items()})
    files.update(convert(outputs, counts))
    files.update(compile_profiles(rules, groups, interval, settings))
    return files


def verify(root):
    expected = compile_profiles(*policy.load(sync.source_mapping()), features.settings())
    for name, text in expected.items():
        if (root / name).read_text(encoding='utf-8') != text:
            raise ValueError(f'Stale platform fragment: {name}')
    report = load_json(root / 'generated/report.json')
    if set(report['files']) != set(sync.source_mapping().values()):
        raise ValueError('Conversion report does not match source categories')
    for filename, stats in report['files'].items():
        for target in ('mihomo', 'flclash', 'quanx'):
            path = root / 'generated' / target / 'rules' / filename
            count = sum(s['targets'][target]['output'] for s in stats.values())
            with path.open(encoding='utf-8') as stream:
                if not count or count != sum(1 for line in stream if line.strip() and not line.startswith('#')):
                    raise ValueError(f'Empty or truncated provider: {path}')
    env = dict(os.environ, CONF_STAGE=str(root))
    for command in ([sys.executable, '-B', '-m', 'unittest', 'discover', '-s', 'tools/surge', '-p', 'test_*.py'],
                    ['node', 'scripts/test_render.js']):
        subprocess.run(command, cwd=ROOT, env=env, check=True)


def stage_files(stage, files):
    for name, text in files.items():
        dest = stage / name
        if not dest.resolve().is_relative_to(stage.resolve()) or not text.strip() or SECRET.search(text):
            raise ValueError(f'Unsafe or empty public output: {name}')
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text, encoding='utf-8')


def install(root, stage, files, obsolete=None):
    # Same-filesystem replacements. Keep old files for rollback until all succeed.
    changed = []
    obsolete = obsolete or {}
    for name, expected in obsolete.items():
        path = root / name
        if not managed(name) or path.resolve() != path.absolute() or (
                path.exists() and digest(path.read_bytes()) != expected):
            raise ValueError(f'Refusing to remove modified or unmanaged output: {name}')
    try:
        for name in [*obsolete, *sorted(files, key=lambda n: n.endswith(('profile.json', 'rule.conf', 'build.json')))]:
            dest, src = root / name, stage / name
            if dest.resolve() != dest.absolute() or not dest.resolve().is_relative_to(root.resolve()):
                raise ValueError(f'Unexpected output path: {name}')
            dest.parent.mkdir(parents=True, exist_ok=True)
            backup = None
            if name in obsolete and not dest.exists():
                continue
            if dest.exists():
                if name not in obsolete and dest.read_bytes() == src.read_bytes():
                    continue
                backup = stage / '.previous' / name
                backup.parent.mkdir(parents=True, exist_ok=True)
                os.link(dest, backup)
            if name in obsolete:
                dest.unlink()
            else:
                src.replace(dest)
            changed.append((dest, backup))
    except BaseException:
        for dest, backup in reversed(changed):
            if backup is None:
                dest.unlink()
            else:
                backup.replace(dest)
        raise
    print(f'Installed {len(changed)} changed files locally; nothing published.')


def run(refresh=False, check=False, release=False):
    manifest_path = ROOT / MANIFEST
    old = load_json(manifest_path) if manifest_path.exists() else {}
    stamps = inputs()
    if check:
        if old.get('inputs') != stamps:
            raise ValueError('Build inputs changed; run ./init.sh --init')
        known = set(old.get('outputs', {}))
        roots = [ROOT / 'surge/rule', ROOT / 'surge/modules',
                 *(ROOT / 'generated' / t / 'rules' for t in ('mihomo', 'flclash', 'quanx'))]
        for base in roots:
            if not base.is_dir():
                continue
            for path in base.rglob('*'):
                if path.is_file():
                    name = path.relative_to(ROOT).as_posix()
                    if name not in known:
                        raise ValueError(f'Unregistered output: {name}')
        for name, expected in old['outputs'].items():
            path = ROOT / name
            if not path.is_file() or digest(path.read_bytes()) != expected:
                raise ValueError(f'Missing or stale output: {name}')
        if release:
            check_permissions(old)
            release_check(old)
    with TemporaryDirectory(prefix='.conf-stage-', dir=ROOT) as directory:
        stage = Path(directory)
        if check and not all(p.is_dir() for p in (sync.CACHE, sync.DLER_CACHE)):
            # A clean Git checkout lacks restricted derivatives. Reconstruct them
            # solely from the existing Surge snapshot, never download on --check.
            report = load_json(ROOT / 'generated/report.json')['files']
            counts = {name: {k: v['raw'] for k, v in stats.items()} for name, stats in report.items()}
            lists = {name: (sync.DEST / name).read_text() for name in sync.source_mapping().values()}
            files = convert(lists, counts)
            for name, text in files.items():
                if (ROOT / name).read_text() != text:
                    raise ValueError(f'Stale conversion: {name}')
            for name in ('surge/rule.conf', 'surge/rule_lite.conf', 'surge/group.conf', 'surge/head.conf', 'surge/rewrite.conf',
                         *('surge/rule/' + n for n in lists),
                         *(str(p.relative_to(ROOT)) for p in (ROOT / 'surge/modules').glob('*.sgmodule')),
                         *compile_profiles(*policy.load(sync.source_mapping()), features.settings())):
                files[name] = (ROOT / name).read_text()
            print('Offline snapshot mode: cannot compare against missing upstream clones.')
        else:
            files = assemble(refresh)
            if check:
                stale = [p for p, text in files.items() if not (ROOT / p).is_file() or (ROOT / p).read_text() != text]
                if stale:
                    raise ValueError('Outdated outputs; run ./init.sh --init: ' + ', '.join(stale))
        if not check:
            report = json.loads(files['generated/report.json'])['files']
            counts = {name: {target: sum(s['targets'][target]['output'] for s in stats.values())
                             for target in ('mihomo', 'flclash', 'quanx')} for name, stats in report.items()}
            check_shrinkage(old.get('counts', {}), counts)
            files[MANIFEST] = dump({'version': 1, 'inputs': stamps, 'counts': counts,
                                    'outputs': {name: digest(text.encode()) for name, text in files.items()}})
        stage_files(stage, files)
        verify(stage)
        if not check:
            install(ROOT, stage, files, {n: h for n, h in old.get('outputs', {}).items()
                                        if n not in files and managed(n)})
