#!/usr/bin/env python3
"""Build Surge aggregate lists from the local Git checkouts."""
import argparse
from collections import Counter
from pathlib import Path
import re
from tools import policy
from urllib.parse import unquote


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


def render(lines, counts=None):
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
            if counts is not None:
                counts[kind] += 1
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


def source_mapping():
    mapping = {}
    for section in sections(SOURCE):
        if not re.fullmatch(r'Ruleset [A-Za-z0-9]+(?: [A-Za-z0-9]+)*', section):
            raise ValueError(f'Invalid source section: {section}')
        name = section.removeprefix('Ruleset ')
        filename = name.replace(' ', '') + '.list'
        if filename.lower() in {v.lower() for v in mapping.values()}:
            raise ValueError(f'Duplicate output: {filename}')
        mapping[name] = filename
    return mapping


def build(revision, dler_revision, raw_counts=None):
    mapping = source_mapping()
    entries, groups, interval = policy.load(mapping)
    rules = policy.surge_rules(entries, groups, mapping).rstrip() + '\n'
    sources = sections(SOURCE)
    outputs = {}
    for name, filename in mapping.items():
        lines = sources['Ruleset ' + name]
        counts = Counter()
        count, body = render(lines, counts)
        if raw_counts is not None:
            raw_counts[filename] = counts
        ai = 'RULE-SET,' + AI_URL in lines
        upstream, commit = (DLER_REMOTE, dler_revision) if ai else (UPSTREAM, revision)
        notice = ('# Upstream license: not declared in the dler-io/Rules checkout.' if ai else
                  '# Upstream-derived content: GPL-2.0, without warranty; see ../../LICENSE.blackmatrix7.')
        outputs[filename] = (f'# Aggregated and deduplicated by HeavyLuna/Conf.\n'
                             f'# Upstream: {upstream} at {commit}\n{notice}\n# Rules: {count}\n\n{body}')
    deduplicate_other(outputs, mapping, rules.splitlines())
    for filename, text in outputs.items():
        previous = DEST / filename
        if not previous.exists() or sections_if_legacy_ai(previous):
            continue
        old = previous.read_text(encoding='utf-8')
        old_header, _, old_body = old.partition('\n\n')
        header, _, body = text.partition('\n\n')
        before = int(re.search(r'^# Rules: (\d+)$', old_header, re.M)[1])
        after = int(re.search(r'^# Rules: (\d+)$', header, re.M)[1])
        if after * 2 < before:
            raise ValueError(f'{filename}: abnormal drop {before} -> {after}')
        if old_body == body and old_header.splitlines()[2:] == header.splitlines()[2:]:
            outputs[filename] = old
    prefix = REPO_RAW + 'surge/rule/'
    inline = '\n\n'.join(f'[Ruleset {name}]\nRULE-SET,{prefix}{filename}'
                         for name, filename in mapping.items())
    return outputs, (f'#!MANAGED-CONFIG {REPO_RAW}surge/rule.conf interval={interval}\n'
                     '# Import both [Ruleset *] and [Rule].\n\n'
                     + inline + '\n\n[Rule]\n' + rules)



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh', action='store_true', help='Fast-forward the local upstream checkout')
    parser.add_argument('--check', action='store_true', help='Build in memory without replacing output files')
    args = parser.parse_args()
    from tools.pipeline import run
    run(args.refresh, args.check)


if __name__ == '__main__':
    main()
