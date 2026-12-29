"""Stage explicitly selected Surge modules without installing them in Surge."""
import os
from pathlib import Path
import re

from tools.data import load_json
from tools.surge.common import ROOT, sections

MANIFEST = ROOT / 'config/modules.yaml'
OUTPUT = Path(os.environ.get('CONF_STAGE', ROOT)) / 'surge/modules'
UPSTREAMS = {
    'blackmatrix7': ROOT / '.ios_rule_script',
    'dler': ROOT / '.dler_rules',
}
ALLOWED_SECTIONS = {'General', 'URL Rewrite', 'MITM'}


def audit(text):
    # Reuse the parser on staged files in validate(); reject sensitive content early.
    if re.search(r'(?i)\b(?:ca-passphrase|ca-p12|auth-key|external-controller-access|http-api|skip-server-cert-verify|tcp-connection)\s*=', text):
        raise ValueError('Certificate or security overrides must not be published')
    if '#!include' in text.lower():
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
            if any(not re.fullmatch(r'[a-zA-Z0-9_*][a-zA-Z0-9_.*-]*(?::\d+)?', h)
                   or not re.search('[a-zA-Z0-9]', h.split(':')[0]) for h in hosts):
                raise ValueError(f'{path}: invalid or all-domain interception')
    if any('https' in line for line in data['URL Rewrite']) and not data.get('MITM'):
        raise ValueError(f'{path}: HTTPS rewrite without MITM scope')
    return data


def specs():
    manifest = load_json(MANIFEST)
    if set(manifest) != {'modules'} or not isinstance(manifest['modules'], list):
        raise ValueError('Invalid module manifest')
    seen = {'id': set(), 'name': set()}
    for spec in manifest['modules']:
        if set(spec) != {'id', 'name', 'enabled', 'upstream', 'source'} or type(spec['enabled']) is not bool:
            raise ValueError('Invalid module fields')
        for key, values in seen.items():
            value = spec[key]
            if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]*', value) or value.lower() in values:
                raise ValueError(f'Invalid or duplicate module {key}')
            values.add(value.lower())
        if spec['upstream'] not in UPSTREAMS or not re.fullmatch(r'[\w./ -]+\.sgmodule', spec['source']):
            raise ValueError('Invalid module upstream or path')
    return manifest['modules']


def build(records=None):
    outputs = {}
    for spec in specs() if records is None else records:
        if not spec['enabled']:
            continue
        name = spec['name']
        filename = name + '.sgmodule'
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
    expected = {s['name'] + '.sgmodule' for s in specs() if s['enabled']}
    actual = {p.name for p in OUTPUT.glob('*.sgmodule')}
    if actual != expected:
        raise ValueError(f'Module outputs differ from manifest: {actual ^ expected}')
    for name in expected:
        validate(OUTPUT / name)
    print(f'{len(expected)} module(s) structurally validated (not Surge runtime validation)')


if __name__ == '__main__':
    check()
