"""Shared representation for persisted records and adapter errors."""

import hashlib
import json
import re


class Reject(ValueError):
    def __init__(self, reason, code=400):
        super().__init__(reason)
        self.code = code


def ensure(ok, reason, code=400):
    if not ok:
        raise Reject(reason, code)


def fields(packet, required, optional=()):
    ensure(isinstance(packet, dict), 'expected a JSON object')
    absent = set(required) - packet.keys()
    unknown = packet.keys() - set(required) - set(optional)
    ensure(not absent, f'missing fields: {", ".join(sorted(absent))}')
    ensure(not unknown, f'unknown fields: {", ".join(sorted(unknown))}')
    return packet


def tag(value, name):
    ensure(isinstance(value, str) and re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9.-]{0,63}', value),
           f'{name} must be an identifier')
    return value


def count(value, name, low, high):
    ensure(type(value) is int and low <= value <= high, f'{name} must be in {low}..{high}')
    return value


def text(value, name, max_length):
    ensure(isinstance(value, str) and 1 <= len(value.strip()) <= max_length,
           f'{name} must be nonempty text of at most {max_length} characters')
    return value.strip()


def boolean(value, name):
    ensure(type(value) is bool, f'{name} must be true or false')
    return value


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False,
                      separators=(',', ':'))


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()
