"""Shared Surge source manifest and section parser."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SURGE = ROOT / 'surge'
SOURCE = Path(__file__).with_name('sources.conf')
BASE = 'https://raw.githubusercontent.com/blackmatrix7/ios_rule_script/refs/heads/master/rule/Surge/'
AI_URL = 'https://raw.githubusercontent.com/dler-io/Rules/refs/heads/main/Surge/Surge%203/Provider/AI%20Suite.list'
REPO_RAW = 'https://raw.githubusercontent.com/HeavyLuna/Conf/refs/heads/master/'
REPO_WEB = 'https://github.com/HeavyLuna/Conf/blob/refs/heads/master/'


def sections(path):
    """Parse the local project's limited INI structure, retaining include lines."""
    result = {}
    current = None
    for number, raw in enumerate(path.read_text().splitlines(), 1):
        line = raw.strip()
        if line.startswith('[') and line.endswith(']'):
            current = line[1:-1]
            if current in result:
                raise ValueError(f'{path}:{number}: duplicate section {current}')
            result[current] = []
        elif line.startswith('#!include '):
            if current is None:
                raise ValueError(f'{path}:{number}: include outside section')
            result[current].append(line)
        elif line and not line.startswith(('#', ';', '//')):
            if current is None:
                raise ValueError(f'{path}:{number}: content outside section')
            result[current].append(line)
    return result


