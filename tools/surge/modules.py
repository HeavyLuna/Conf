"""Stage explicitly selected Surge modules without installing them in Surge."""
import json
from pathlib import Path
import re

from .common import ROOT, sections

MANIFEST = Path(__file__).with_name('modules.json')
OUTPUT = ROOT / 'surge/modules'
UPSTREAMS = {
    'blackmatrix7': ROOT / '.ios_rule_script',
    'dler': ROOT / '.dler_rules',
}
ALLOWED_SECTIONS = {'General', 'URL Rewrite', 'MITM'}


def audit(text):
    # Reuse the parser on staged files in validate(); reject sensitive content early.
    if re.search(r'(?im)^\s*(?:ca-passphrase|ca-p12|skip-server-cert-verify|tcp-connection)\s*=', text):
        raise ValueError('Certificate or security overrides must not be published')
    if '#!include' in text:
        raise ValueError('Recursive includes are not supported')


def validate(path):
    text = path.read_text(encoding='utf-8')
    audit(text)
    data = sections(path)
    if not data or set(data) - ALLOWED_SECTIONS:
        raise ValueError(f'{path}: script, mock, rule or unknown sections require a dedicated dependency review')
    if not data.get('URL Rewrite'):
        raise ValueError(f'{path}: empty URL Rewrite section')
    for line in data['URL Rewrite']:
        if not line.endswith(' - reject'):
            raise ValueError(f'{path}: non-reject rewrite requires review: {line}')
    for section, key in [('MITM', 'hostname'), ('General', 'force-http-engine-hosts')]:
        for line in data.get(section, []):
            pattern = rf'{key}\s*=\s*%APPEND%\s*(.+)'
            match = re.fullmatch(pattern, line)
            if not match:
                raise ValueError(f'{path}: unexpected {section} setting')
            hosts = [h.strip() for h in match[1].split(',')]
            if any(not h or h == '*' or h.startswith('-') or ' ' in h for h in hosts):
                raise ValueError(f'{path}: invalid or all-domain interception')
    if any('https' in line for line in data['URL Rewrite']) and not data.get('MITM'):
        raise ValueError(f'{path}: HTTPS rewrite without MITM scope')
    return data


def build():
    manifest = json.loads(MANIFEST.read_text(encoding='utf-8'))
    outputs = {}
    for spec in manifest['modules']:
        if not spec['enabled']:
            continue
        name = spec['name']
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]*', name):
            raise ValueError(f'Invalid module name: {name}')
        filename = name + '.sgmodule'
        if filename in outputs:
            raise ValueError(f'Duplicate module: {name}')
        root = UPSTREAMS[spec['upstream']].resolve()
        source = (root / spec['source']).resolve()
        if not source.is_relative_to(root) or source.suffix != '.sgmodule':
            raise ValueError('Module source escapes upstream checkout')
        validate(source)
        text = source.read_text(encoding='utf-8')
        text = re.sub(r'(?m)^#!name=.*$', '#!name=' + name, text)
        text += '\n# Synced from local ' + spec['upstream'] + ': ' + spec['source'] + '\n'
        text += '# Retains upstream behavior; user certificate and activation stay local.\n'
        outputs[filename] = text
    return outputs


def check():
    specs = json.loads(MANIFEST.read_text(encoding='utf-8'))['modules']
    expected = {s['name'] + '.sgmodule' for s in specs if s['enabled']}
    actual = {p.name for p in OUTPUT.glob('*.sgmodule')}
    if actual != expected:
        raise ValueError(f'Module outputs differ from manifest: {actual ^ expected}')
    for name in expected:
        validate(OUTPUT / name)
    print(f'{len(expected)} module(s) structurally validated (not Surge runtime validation)')


if __name__ == '__main__':
    check()
