"""Pure conversion of deduplicated Surge lists to classical text and QuanX filters."""
import ipaddress
import json
import re


_DOMAINS = {'DOMAIN': 'HOST', 'DOMAIN-SUFFIX': 'HOST-SUFFIX',
            'DOMAIN-KEYWORD': 'HOST-KEYWORD'}
_QUANX = {**_DOMAINS, 'IP-CIDR': 'IP-CIDR', 'IP-CIDR6': 'IP6-CIDR', 'GEOIP': 'GEOIP'}
_LOGIC = {'AND', 'OR', 'NOT'}
_KNOWN = set(_QUANX) | _LOGIC | {'USER-AGENT', 'URL-REGEX', 'IP-ASN', 'PROCESS-NAME'}
_SUPPORTED = {
    'mihomo': _KNOWN - {'USER-AGENT', 'URL-REGEX'},
    'flclash': set(_QUANX),  # Concord 0.9.7: only the common subset until verified.
    'quanx': set(_QUANX),
}
_NOTES = {
    'all': 'Surge extended-matching and FINAL dns-failed are not reproduced. Device validation pending.',
    'mihomo': 'IP-ASN needs an ASN database; PROCESS-NAME needs OS process lookup and permissions.',
    'flclash': 'Concord 0.9.7: ASN, process lookup and logical conditions withheld pending verification.',
    'quanx': 'Bind direct placeholders via force-policy. Surge no-resolve is not emitted; verify DNS behavior.',
}


def _children(text):
    """Split ((type,value),(type,value,...)) only at sibling boundaries."""
    if not (text.startswith('(') and text.endswith(')')):
        raise ValueError('expected parenthesized operands')
    body = text[1:-1].strip()
    depth = 0
    start = None
    escaped = False
    for i, char in enumerate(body):
        if depth == 0:
            if char.isspace():
                continue
            if start is None and char == '(':
                start = i + 1
                depth = 1
            elif start is not None and char == ',':
                start = None
            else:
                raise ValueError('invalid operand separator')
        elif escaped:
            escaped = False
        elif char == '\\':
            escaped = True
        elif char == '(':
            depth += 1
        elif char == ')':
            depth -= 1
            if depth == 0:
                yield body[start:i]
    if depth or start is None:
        raise ValueError('unbalanced operands')


def _parse(line):
    kind, sep, value = line.partition(',')
    kind, value = kind.strip().upper(), value.strip()
    if kind not in _KNOWN:
        raise ValueError(f'unknown rule type {kind}')
    if not sep or not value:
        raise ValueError(f'missing {kind} value')
    if kind in _LOGIC:
        children = [_parse(child.strip()) for child in _children(value)]
        if (len(children) != 1 if kind == 'NOT' else len(children) < 2):
            raise ValueError(f'invalid {kind} arity')
        types = {kind}
        for _, nested in children:
            types.update(nested)
        return kind + ',(' + ','.join('(' + rule + ')' for rule, _ in children) + ')', types
    if kind in {'USER-AGENT', 'URL-REGEX'}:
        return line, {kind}
    arg, comma, option = value.partition(',')
    arg = arg.strip()
    if not arg or (comma and (option.strip() != 'no-resolve' or kind not in
                              {'IP-CIDR', 'IP-CIDR6', 'IP-ASN', 'GEOIP'})):
        raise ValueError(f'invalid {kind} value or option')
    if kind in {'IP-CIDR', 'IP-CIDR6'}:
        family = 4 if kind == 'IP-CIDR' else 6
        network = ipaddress.ip_network(arg, strict=False)
        if network.version != family:
            raise ValueError(f'invalid {kind} network')
        if '/' not in arg:  # Bare addresses in Other.list are single-host matches.
            arg = str(network)
    if kind == 'IP-ASN' and not (re.fullmatch('[0-9]+', arg) and 0 < int(arg) < 2**32):
        raise ValueError('invalid ASN')
    if kind in _DOMAINS and re.search(r'[\s/#]', arg):
        raise ValueError(f'invalid {kind} pattern')
    return kind + ',' + arg + (',no-resolve' if comma else ''), {kind}


def _stats(raw):
    return {'raw': raw, 'deduplicated': 0, 'targets': {
        target: {'output': 0, 'skipped': 0, 'reasons': {}, 'examples': []}
        for target in _SUPPORTED}}


def convert(outputs: dict[str, str], raw_counts: dict[str, dict[str, int]]) -> dict[str, str]:
    """Return repository-relative artifacts without reading or writing the workspace."""
    files = {}
    result = {}
    for name, source in outputs.items():
        if not re.fullmatch(r'[A-Za-z0-9_-]+\.list', name):
            raise ValueError(f'invalid list name: {name}')
        counts = raw_counts[name]
        unknown = set(counts) - _KNOWN
        if unknown:
            raise ValueError(f'{name}: unknown rule types {sorted(unknown)}')
        stats = files[name] = {kind: _stats(n) for kind, n in counts.items()}
        bodies = {target: [] for target in _SUPPORTED}
        for number, row in enumerate(source.splitlines(), 1):
            line = row.strip()
            if not line or line.startswith('#'):
                if not line.startswith('# Rules:'):
                    for body in bodies.values():
                        body.append(row)
                continue
            try:
                rule, types = _parse(line)
            except ValueError as exc:
                raise ValueError(f'{name}:{number}: {exc}') from exc
            kind = rule.partition(',')[0]
            if kind not in stats or stats[kind]['deduplicated'] >= counts[kind]:
                raise ValueError(f'{name}: inconsistent raw count for {kind}')
            stats[kind]['deduplicated'] += 1
            for target, supported in _SUPPORTED.items():
                info = stats[kind]['targets'][target]
                missing = types - supported
                if missing:
                    reason = 'unsupported: ' + ', '.join(sorted(missing))
                    info['skipped'] += 1
                    info['reasons'][reason] = info['reasons'].get(reason, 0) + 1
                    if len(info['examples']) < 3:
                        info['examples'].append(line[:256])
                    continue
                rendered = rule
                if target == 'quanx':
                    rendered = f"{_QUANX[kind]},{rule.split(',')[1]},direct"
                bodies[target].append(rendered)
                info['output'] += 1
        for target, body in bodies.items():
            result[f'generated/{target}/rules/{name}'] = '\n'.join(body).rstrip() + '\n'
    report = {'version': 1, 'limitations': _NOTES, 'files': files}
    result['generated/report.json'] = json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + '\n'
    return result
