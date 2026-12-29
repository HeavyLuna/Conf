"""Portable YAML 1.2 flow subset, with strict duplicate-key detection."""
import json


def _unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f'Duplicate key: {key}')
        result[key] = value
    return result


def _invalid(number):
    raise ValueError(f'Non-finite number: {number}')


def load_json(path):
    return json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=_unique,
                      parse_constant=_invalid)


def dump(value):
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
