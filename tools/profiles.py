"""Compile ordered public subscription fragments. No personal data here."""
from copy import deepcopy
from tools.data import dump
from tools.surge.common import REPO_RAW

TARGETS = ('surge', 'mihomo', 'flclash', 'quanx')
# Explicit, portable approximation; never consume the shared CGNAT range.
LAN = ('DOMAIN-SUFFIX,local', 'IP-CIDR,127.0.0.0/8', 'IP-CIDR,10.0.0.0/8',
       'IP-CIDR,172.16.0.0/12', 'IP-CIDR,192.168.0.0/16', 'IP-CIDR,169.254.0.0/16',
       'IP-CIDR6,::1/128', 'IP-CIDR6,fc00::/7', 'IP-CIDR6,fe80::/10')


def compile_profiles(rules, groups, interval, settings):
    files = {}
    for target in TARGETS:
        surge, qx = target == 'surge', target == 'quanx'
        base = f'generated/{target}/'
        templates = deepcopy(groups)
        if qx:
            # Quantumult X reserves reject and direct (case insensitive).
            for group in templates.values():
                if group['name'].lower() in ('reject', 'direct', 'proxy'):
                    group['name'] += ' (Group)'
            if len({g['name'].lower() for g in templates.values()}) != len(templates):
                raise ValueError('Conflicting Quantumult X policy names')
        lines, remote, providers = [], [], {}
        profile = dict(version=1, target=target, groups=templates, rules=lines, settings=settings)
        if qx:
            profile['filter_remote'] = remote
        elif not surge:
            profile['rule-providers'] = providers
        for rule in rules:
            if not rule['enabled']:
                continue
            key, policy = rule['id'], rule['policy']
            if policy in ('DIRECT', 'REJECT'):
                name = policy.lower() if qx else policy
            else:
                name = templates[policy]['name']
                if surge:
                    name = f'"{name}"'
            path = f'rules/{key}.list'
            url = REPO_RAW + base + path
            if key == 'FINAL':
                if surge:
                    lines.append('FINAL,' + name + (',dns-failed' if rule.get('dns-failed') else ''))
                else:
                    lines.append(('final,' if qx else 'MATCH,') + name)
            elif qx:
                # Keep GEOIP in the remote sequence: local filters have separate precedence.
                if key == 'LAN':
                    files[base + path] = ''.join(x.replace('DOMAIN-SUFFIX', 'HOST-SUFFIX').replace(
                        'IP-CIDR6', 'IP6-CIDR') + ',direct\n' for x in LAN)
                if key == 'GEOIP':
                    files[base + path] = f"GEOIP,{rule['country']},direct\n"
                remote.append(f'{url}, tag={key}, force-policy={name}, update-interval={interval}, enabled=true')
            elif key == 'GEOIP':
                lines.append(f"GEOIP,{rule['country']},{name}")
            elif surge:
                source = 'LAN' if key == 'LAN' else REPO_RAW + f'surge/rule/{key}.list'
                lines.append(f'RULE-SET,{source},{name}' + (',extended-matching' if rule['extended'] else ''))
            elif key == 'LAN':
                lines.extend(f'{x},{name}' + (',no-resolve' if x.startswith('IP-') else '') for x in LAN)
            else:
                providers[key] = dict(type='http', behavior='classical', format='text',
                                      url=url, path='./' + path, interval=interval)
                lines.append(f'RULE-SET,{key},{name}')
        files[base + 'profile.json'] = dump(profile)
    return files
