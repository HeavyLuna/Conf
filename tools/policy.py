"""Ordered public policy shared by the offline platform builders."""
import re
from pathlib import Path

from tools.data import load_json
from tools.surge.common import REPO_RAW

CONFIG = Path(__file__).resolve().parents[1] / 'config'
ACTIONS = {'DIRECT', 'REJECT'}
PLANS = {'plan_a': '🛰️ Plan A', 'plan_b': '🛰️ Plan B'}
SPECIAL = {'LAN': 'type', 'GEOIP': 'country', 'FINAL': 'dns-failed'}


def _fields(value, required, optional, label):
    if not isinstance(value, dict) or not required <= value.keys() <= required | optional:
        raise ValueError(f'{label}: expected fields {sorted(required)}, optional {sorted(optional)}')


def _document(path, keys):
    data = load_json(path)
    _fields(data, keys | {'version'}, set(), path.name)
    if type(data['version']) is not int or data['version'] != 1:
        raise ValueError(f'{path.name}: unsupported version')
    return data


def _safe_text(value):
    return (isinstance(value, str) and value and value.isprintable()
            and value == value.strip() and not re.search(r'[,"#;]', value))


def _groups(groups):
    if not isinstance(groups, dict) or not groups:
        raise ValueError('groups: expected non-empty object')
    names = ACTIONS.union(PLANS.values())
    known = ACTIONS.union(PLANS, groups)
    for key, group in groups.items():
        if key in PLANS or not re.fullmatch('[a-z][a-z0-9_]*', key):
            raise ValueError(f'invalid group ID: {key}')
        _fields(group, {'name', 'members', 'type'}, {'filter'}, key)
        name = group['name']
        if not _safe_text(name) or '=' in name or name in names:
            raise ValueError(f'{key}: duplicate or invalid display name')
        names.add(name)
        members = group['members']
        if (group['type'] != 'select' or not isinstance(members, list) or not members
                or any(not isinstance(m, str) or m not in known for m in members)
                or len(set(members)) != len(members)):
            raise ValueError(f'{key}: invalid select group or unknown/duplicate member')
        if key == 'nodes' or 'filter' in group:
            if not set(members) <= PLANS.keys():
                raise ValueError(f'{key}: expected upstream plan members')
        elif 'plan_b' in members and (key != 'proxy' or members[0] == 'plan_b'):
            raise ValueError(f'{key}: plan_b is manual-only on proxy and cannot be the default first member')
        if 'filter' in group:
            if not _safe_text(group['filter']):
                raise ValueError(f'{key}: invalid filter')
            try:
                re.compile(group['filter'])
            except re.error as exc:
                raise ValueError(f'{key}: invalid filter: {exc}') from exc

    done = set()
    visiting = set()

    def visit(key):
        if key in visiting:
            raise ValueError(f'group cycle at {key}')
        if key in groups and key not in done:
            visiting.add(key)
            for member in groups[key]['members']:
                visit(member)
            visiting.remove(key)
            done.add(key)

    for key in groups:
        visit(key)
    return groups


def _rulesets(mapping):
    names = {}
    for name, filename in mapping.items():
        key = filename.removesuffix('.list')
        if (not filename.endswith('.list') or not re.fullmatch('[A-Za-z0-9_-]+', key)
                or key in names or key in SPECIAL or not _safe_text(name) or name == 'LAN'):
            raise ValueError(f'invalid or duplicate ruleset: {filename}')
        names[key] = name
    return names


def load(mapping, directory=None):
    root = CONFIG if directory is None else Path(directory)
    groups = _groups(_document(root / 'groups.yaml', {'groups'})['groups'])
    data = _document(root / 'rules.yaml', {'interval', 'defaults', 'rules'})
    defaults = data['defaults']
    _fields(defaults, {'enabled', 'extended'}, set(), 'defaults')
    if not all(isinstance(v, bool) for v in defaults.values()):
        raise ValueError('defaults must be booleans')
    interval = data['interval']
    if type(interval) is not int or interval <= 0:
        raise ValueError('interval must be a positive integer')
    if not isinstance(data['rules'], list):
        raise ValueError('rules must be an ordered array')
    expected = set(_rulesets(mapping)).union(SPECIAL)
    rules = []
    for entry in data['rules']:
        if not isinstance(entry, dict) or len(entry) != 1:
            raise ValueError('expected one rule ID per entry')
        key, value = next(iter(entry.items()))
        if key not in expected:
            raise ValueError(f'unknown or duplicate rule: {key}')
        expected.remove(key)
        if isinstance(value, str):
            value = {'policy': value}
        required = {'policy'}
        if key in SPECIAL:
            required.add(SPECIAL[key])
        _fields(value, required, {'enabled', 'extended'}, key)
        rule = {'id': key, **defaults, **value}
        policy = rule['policy']
        if not isinstance(policy, str) or policy not in ACTIONS.union(groups):
            raise ValueError(f'{key}: unknown policy {policy}')
        if key in ('GEOIP', 'FINAL'):
            rule['extended'] = value.get('extended', False)
            if rule['extended'] is not False:
                raise ValueError(f'{key}: extended matching unavailable')
        if any(not isinstance(rule[k], bool) for k in defaults):
            raise ValueError(f'{key}: enabled and extended must be booleans')
        if key == 'LAN' and rule['type'] != 'builtin':
            raise ValueError('LAN must be builtin')
        if key == 'GEOIP' and not re.fullmatch('[A-Z]{2}', str(rule['country'])):
            raise ValueError('GEOIP: invalid country')
        if key == 'FINAL' and (not rule['enabled'] or not isinstance(rule['dns-failed'], bool)):
            raise ValueError('FINAL must be enabled with boolean dns-failed')
        rules.append(rule)
    if expected:
        raise ValueError(f'missing rules: {sorted(expected)}')
    if rules[-1]['id'] != 'FINAL':
        raise ValueError('FINAL must be last')
    return rules, groups, interval


def _target(key, groups):
    if key in ACTIONS:
        return key
    name = PLANS[key] if key in PLANS else groups[key]['name']
    return f'"{name}"'


def surge_rules(rules, groups, mapping):
    names = _rulesets(mapping)
    lines = []
    for rule in rules:
        key = rule['id']
        if key in {'Reject', 'HK', 'Telegram', 'GEOIP'} and lines:
            lines.append('')
        if key == 'LAN':
            lines.append('# Local traffic and explicit direct allowlist precede all subscriptions.')
        elif key == 'HK':
            lines.append('# US and SG have identical targets: enable only one of the two lines.')
        elif key == 'Telegram':
            lines.append('# Specific services before broad media/domain collections.')
        target = _target(rule['policy'], groups)
        if key == 'FINAL':
            line = f'FINAL,{target}' + (',dns-failed' if rule['dns-failed'] else '')
        elif key == 'GEOIP':
            line = f"GEOIP,{rule['country']},{target}"
        else:
            name = 'LAN' if key == 'LAN' else names[key]
            line = f'RULE-SET,{name},{target}'
            if rule['extended']:
                line += ',extended-matching'
        lines.append(('' if rule['enabled'] else '# ') + line)
    return '\n'.join(lines)


def surge_groups(groups, interval):
    url = REPO_RAW + 'surge/group.conf'
    lines = [f'#!MANAGED-CONFIG {url} interval={interval}', '[Proxy Group]',
             '# Upstream groups must be defined in your own profile with real subscriptions.']
    for key, group in groups.items():
        if key in {'mainland', 'global_media', 'game'}:
            lines.append('')
        if key == 'mainland':
            lines.append('# Choice order: DIRECT, Proxy, Nodes, country nodes, REJECT.')
        members = group['members']
        if key == 'nodes' or 'filter' in group:
            plans = ', '.join(PLANS[m] for m in members)
            value = f'include-other-group="{plans}"'
            if 'filter' in group:
                value += ', policy-regex-filter=' + group['filter']
        else:
            value = ', '.join(_target(m, groups) for m in members)
        lines.append(f"{group['name']} = select, {value}")
    return '\n'.join(lines) + '\n'
