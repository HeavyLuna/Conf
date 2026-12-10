#!/usr/bin/env python3
"""Build Surge aggregate lists from the local Git checkouts."""
import argparse
from datetime import date
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.parse import unquote

from tools.upstream import checkout

from .common import BASE, AI_URL, REPO_RAW, SURGE, ROOT, SOURCE, sections

UPSTREAM = 'https://github.com/blackmatrix7/ios_rule_script.git'
CACHE = ROOT / '.ios_rule_script'
DLER_REMOTE = 'https://github.com/dler-io/Rules.git'
DLER_CACHE = ROOT / '.dler_rules'
DEST = SURGE / 'rule'
LICENSE = ROOT / 'LICENSE.blackmatrix7'
RULE_TYPES = set('DOMAIN DOMAIN-SUFFIX DOMAIN-KEYWORD IP-CIDR IP-CIDR6 IP-ASN GEOIP URL-REGEX USER-AGENT PROCESS-NAME AND OR NOT PROTOCOL DEST-PORT SRC-IP SRC-PORT IN-PORT SUBNET HOSTNAME'.split())


def source(url):
    if url == AI_URL:
        root = (DLER_CACHE / 'Surge').resolve()
        rel = Path('Surge 3/Provider/AI Suite.list')
    elif url.startswith(BASE):
        root = (CACHE / 'rule/Surge').resolve()
        rel = Path(unquote(url.removeprefix(BASE)))
    else:
        raise ValueError(f'Unexpected source: {url}')
    path = (root / rel).resolve()
    if not path.is_relative_to(root) or path.suffix != '.list':
        raise ValueError(f'Invalid upstream path: {url}')
    return path.read_text(encoding='utf-8-sig').splitlines()


def render(lines):
    rules = set()
    body = []
    for item in lines:
        kind, _, target = item.partition(',')
        if kind == 'RULE-SET':
            incoming = source(target)
            body.append(f'\n# Source: {target}')
        else:
            incoming = [item]
        count = 0
        for raw in incoming:
            line = raw.strip()
            if not line:
                continue
            if line.startswith(('#', ';', '//')):
                body.append('# ' + line if not line.startswith('#') else line)
                continue
            kind, sep, value = line.partition(',')
            if kind not in RULE_TYPES or not sep or not value.strip():
                raise ValueError(f'Unsupported rule in {target}: {line[:160]}')
            count += 1
            if line not in rules:
                rules.add(line)
                body.append(line)
        if not count:
            raise ValueError(f'Empty rule source: {target}')
    if not rules:
        raise ValueError('Empty category')
    return len(rules), '\n'.join(body).strip() + '\n'


def sections_if_legacy_ai(path):
    text = path.read_text(encoding='utf-8')
    return '[Ruleset AI Suite]\nRULE-SET,' + AI_URL in text and '# Rules:' not in text


def deduplicate_other(outputs, mapping, rule_lines):
    """Remove exact rules already evaluated earlier; retain later-category priority."""
    prior = set()
    for line in rule_lines:
        if not line.startswith('RULE-SET,'):
            continue
        name = line.split(',')[1].strip()
        if name == 'Other':
            break
        if name in mapping:
            prior.update(row for row in outputs[mapping[name]].splitlines()
                         if row and not row.startswith('#'))
    else:
        return
    filename = mapping['Other']
    text = outputs[filename]
    header, _, body = text.partition('\n\n')
    rows = body.splitlines()
    kept = [row for row in rows if row not in prior]
    removed = len(rows) - len(kept)
    count = sum(bool(row) and not row.startswith('#') for row in kept)
    if not count:
        raise ValueError('Other became empty after deduplication')
    header = re.sub(r'^# Rules: \d+$', f'# Rules: {count}', header, flags=re.M)
    outputs[filename] = header + '\n\n' + '\n'.join(kept) + '\n'
    print(f'Other: removed {removed} exact rules already covered by earlier categories')


def build(revision, dler_revision):
    mapping = {}
    outputs = {}
    for section, lines in sections(SOURCE).items():
        if section == 'Rule':
            continue
        if not section.startswith('Ruleset '):
            raise ValueError(f'Unexpected source section: {section}')
        name = section.removeprefix('Ruleset ')
        if name in mapping:
            raise ValueError(f'Duplicate category: {name}')
        if not re.fullmatch(r'[A-Za-z0-9]+(?: [A-Za-z0-9]+)*', name):
            raise ValueError(f'Invalid category name: {name}')
        filename = name.replace(' ', '') + '.list'
        is_ai = lines == ['RULE-SET,' + AI_URL]
        filename = 'AISuite.list' if is_ai else filename
        count, body = render(lines)
        upstream, commit = (DLER_REMOTE, dler_revision) if is_ai else (UPSTREAM, revision)
        notice = ('# Upstream license: not declared in the dler-io/Rules checkout.\n' if is_ai else
                  '# Upstream-derived content: GPL-2.0, without warranty; see ../../LICENSE.blackmatrix7.\n')
        previous = DEST / filename
        if previous.exists() and not (is_ai and sections_if_legacy_ai(previous)):
            old_header, _, old_body = previous.read_text(encoding='utf-8').partition('\n\n')
            old_count = int(re.search(r'^# Rules: (\d+)$', old_header, re.M)[1])
            if count * 2 < old_count:
                raise ValueError(f'{filename}: abnormal drop {old_count} -> {count}')
            if old_body == body and notice.strip() in old_header:
                outputs[filename] = old_header + '\n\n' + old_body
        if filename in mapping.values():
            raise ValueError(f'Duplicate output: {filename}')
        outputs.setdefault(filename, f'# Aggregated and deduplicated by HeavyLuna/Conf on {date.today()}.\n'
                           f'# Upstream: {upstream} at {commit}\n'
                           f'{notice}'
                           f'# Rules: {count}\n\n{body}')
        mapping[name] = filename
        print(f'{filename}: {count:,} rules')
    _, marker, rules = SOURCE.read_text(encoding='utf-8').partition('\n[Rule]\n')
    if not marker:
        raise ValueError('Missing [Rule] section')
    deduplicate_other(outputs, mapping, rules.splitlines())
    prefix = REPO_RAW + 'surge/rule/'
    inline = '\n\n'.join(f'[Ruleset {name}]\nRULE-SET,{prefix}{filename}'
                         for name, filename in mapping.items())
    return outputs, (f'#!MANAGED-CONFIG {REPO_RAW}surge/rule.conf interval=86400\n'
                     '# Import both [Ruleset *] and [Rule].\n\n'
                     + inline + '\n\n[Rule]\n' + rules)



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh', action='store_true', help='Fast-forward the local upstream checkout')
    parser.add_argument('--check', action='store_true', help='Build in memory without replacing output files')
    args = parser.parse_args()
    outputs, config = build(checkout(CACHE, UPSTREAM, 'master', args.refresh),
                            checkout(DLER_CACHE, DLER_REMOTE, 'main', args.refresh))
    from .modules import build as build_modules, OUTPUT as MODULE_OUTPUT
    module_outputs = build_modules()
    if args.check:
        return
    DEST.mkdir(exist_ok=True)
    MODULE_OUTPUT.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=SURGE) as temp:
        stage = Path(temp)
        for name, text in {**outputs, 'rule.conf': config, LICENSE.name: (CACHE / 'LICENSE').read_text(encoding='utf-8')}.items():
            (stage / name).write_text(text, encoding='utf-8')
        module_stage = stage / 'modules'
        module_stage.mkdir()
        for name, text in module_outputs.items():
            (module_stage / name).write_text(text, encoding='utf-8')
        for name in outputs:
            (stage / name).replace(DEST / name)
        for name in module_outputs:
            (module_stage / name).replace(MODULE_OUTPUT / name)
        (stage / LICENSE.name).replace(LICENSE)
        (stage / 'rule.conf').replace(SURGE / 'rule.conf')


if __name__ == '__main__':
    main()
