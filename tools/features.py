"""Public feature defaults and Surge fragments. Device identity never enters the build."""
import re

from tools.data import load_json
from tools.surge import modules
from tools.surge.common import ROOT, REPO_RAW

CONFIG = ROOT / 'config'
SURGE_KEYS = set('''dns-server encrypted-dns-server hijack-dns udp-policy-not-supported-behaviour
    http-listen socks5-listen wifi-access-http-port wifi-access-socks5-port allow-wifi-access
    allow-hotspot-access internet-test-url proxy-test-url test-timeout skip-proxy
    exclude-simple-hostnames always-real-ip show-error-page-for-reject'''.split())


def _fields(data, keys):
    if not isinstance(data, dict) or set(data) != set(keys.split()):
        raise ValueError('Expected feature fields: ' + keys)


def _mitm(data):
    _fields(data, 'hostnames exclude')
    # Use exact names only: exclusion is then unambiguous on both clients.
    for key, names in data.items():
        if not isinstance(names, list) or any(not isinstance(h, str) or not re.fullmatch(
                r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}', h) for h in names):
            raise ValueError('MITM requires exact lowercase DNS names')
        data[key] = list(dict.fromkeys(names))
    data['hostnames'] = [h for h in data['hostnames'] if h not in data['exclude']]
    return data


def _rewrites(data):
    _fields(data, 'rewrite')
    seen = set()
    if not isinstance(data['rewrite'], list):
        raise ValueError('Expected ordered rewrites')
    for rule in data['rewrite']:
        _fields(rule, 'id enabled pattern action target requires_mitm')
        name, pattern, target = rule['id'], rule['pattern'], rule['target']
        if not re.fullmatch('[a-zA-Z][a-zA-Z0-9_-]*', name) or name in seen:
            raise ValueError('Invalid or duplicate rewrite ID')
        seen.add(name)
        if any(type(rule[k]) is not bool for k in ('enabled', 'requires_mitm')):
            raise ValueError('Expected rewrite flags')
        if not re.fullmatch(r'\^https?\??://\S+', pattern) or (
                not rule['requires_mitm'] and not pattern.startswith('^http://')):
            raise ValueError('Expected anchored URL pattern with correct MITM requirement')
        re.compile(pattern)
        if rule['action'] == 'reject' and target == '':
            continue
        if rule['action'] not in ('302', '307') or not re.fullmatch(r'https?://[\w.-]+(?:[/$][^\s@]*)?', target):
            raise ValueError('Unsupported rewrite action or target')
    return data['rewrite']


def settings(records=None):
    data = load_json(CONFIG / 'general.yaml')
    _fields(data, 'general features surge_general')
    general, flags = data['general'], data['features']
    _fields(general, 'ipv6 mode log-level')
    _fields(flags, 'mitm modules rewrite')
    if any(type(v) is not bool for v in [general['ipv6'], *flags.values()]):
        raise ValueError('Expected boolean feature flags and ipv6')
    if general['mode'] != 'rule' or general['log-level'] not in ('silent', 'error', 'warning', 'info', 'debug'):
        raise ValueError('Unsupported mode or log level')
    options = data['surge_general']
    if not isinstance(options, dict) or set(options) - SURGE_KEYS:
        raise ValueError('Unexpected public Surge General setting')
    if any(not isinstance(v, str) or not v or not v.isprintable() or '@' in v or '?' in v for v in options.values()):
        raise ValueError('Unsafe public Surge General value')
    lines = [f'{key} = {value}' for key, value in options.items()]
    lines.insert(3, 'ipv6 = ' + str(general['ipv6']).lower())
    data['surge_general'] = lines
    data['mitm'] = _mitm(load_json(CONFIG / 'mitm.yaml'))
    data['rewrite'] = _rewrites(load_json(CONFIG / 'rewrite.yaml'))
    data['modules'] = [dict(id=s['id'], name=s['name'], enabled=s['enabled'],
                            resources={'surge': REPO_RAW + 'surge/modules/' + s['name'] + '.sgmodule'})
                       for s in (modules.specs() if records is None else records)]
    return data


def _local(data):
    scope = data['mitm']
    hosts = ['-' + h for h in scope['exclude']] + scope['hostnames']
    lines = ['# 仅合并到本地主配置，不要用作托管配置。保留本机 CA，在设备上安装并信任。',
             '# 排除域名以负号开头，放在匹配列表前；不要启用全域解密。', '[MITM]']
    if data['features']['mitm'] and scope['hostnames']:
        lines.append('hostname = ' + ', '.join(hosts))
    return '\n'.join(lines) + '\n'


def build(interval):
    records = modules.specs()
    data = settings(records)
    flags = data['features']
    rewrite = []
    for rule in data['rewrite']:
        if not flags['rewrite'] or not rule['enabled']:
            continue
        if rule['requires_mitm'] and not (flags['mitm'] and data['mitm']['hostnames']):
            rewrite.append(f"# {rule['id']} skipped: MITM disabled or no permitted hosts")
            continue
        rewrite.append(f"{rule['pattern']} {rule['target'] or '-'} {rule['action']}")
    files = {'examples/surge-local.conf': _local(data)}
    for name, section, lines in [('head', 'General', data['surge_general']), ('rewrite', 'URL Rewrite', rewrite)]:
        path = f'surge/{name}.conf'
        header = f'#!MANAGED-CONFIG {REPO_RAW}{path} interval={interval}'
        files[path] = '\n'.join([header, f'[{section}]', *lines]) + '\n'
    guide = ['# Surge 模块（仅手动安装）', '',
             '清单 enabled 只决定同步。模块会追加 MITM 域名，无法保证不扩大解密范围，默认不安装。',
             '先检查源码、许可及与个人排除项的冲突。不能确认范围时保持关闭。',
             '确认授权后在 Surge → 模块中从本地文件安装，手动启停；每次更新重新检查。', '']
    for name, text in modules.build(records).items():
        files['surge/modules/' + name] = text
        guide.append(f'- [{name}]({name})：未自动安装，需本机审核。')
    files['surge/modules/README.md'] = '\n'.join(guide) + '\n'
    return files, data
