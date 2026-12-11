"""Export documents and the reader's exact byte commitment."""

from dataclasses import dataclass

from ..robustness.models import parse_gate
from ..wire import canonical, digest, ensure, fields, tag


POLICIES = ('bound', 'separate')


@dataclass(frozen=True)
class PlanRequest:
    case: str
    order: str
    policy: str
    reader: str
    zones: tuple[str, ...]
    gate: str | None = None

    @classmethod
    def parse(cls, packet):
        fields(packet, ('case', 'order', 'policy', 'reader'), ('zones', 'gate'))
        policy = tag(packet['policy'], 'policy')
        ensure(policy in POLICIES, 'unknown archive policy')
        zones = packet.get('zones', [])
        ensure(isinstance(zones, list) and len(zones) <= 12, 'expected an array of zones')
        listed = tuple(sorted(tag(zone, 'zone') for zone in zones))
        ensure(len(set(listed)) == len(listed), 'duplicate requested zone')
        gate = parse_gate(packet.get('gate')) if 'gate' in packet else None
        return cls(tag(packet['case'], 'case'), tag(packet['order'], 'order'), policy,
                   tag(packet['reader'], 'reader'), listed, gate)


def package(kind, zones, body):
    doc = {'kind': kind, 'zones': zones, 'body': body}
    return doc | {'proof': digest(doc), 'bytes': len(canonical(doc).encode('utf-8'))}


def valid_package(value):
    if not isinstance(value, dict):
        return False
    if set(value) != {'kind', 'zones', 'body', 'proof', 'bytes'}:
        return False
    if value['kind'] not in ('cover', 'annex') or not isinstance(value['body'], dict):
        return False
    if type(value['bytes']) is not int or not isinstance(value['proof'], str):
        return False
    zones = value['zones']
    if not isinstance(zones, list) or not all(isinstance(zone, str) for zone in zones):
        return False
    if zones != sorted(set(zones)) or not zones:
        return False
    return value == package(value['kind'], zones, value['body'])


def parts(policy, wanted, available):
    approved = [zone for zone in wanted if zone in available]
    waiting = [zone for zone in wanted if zone not in available]
    if policy == 'bound':
        grouped = [approved] if not waiting else []
    else:
        grouped = [[zone] for zone in approved]
    return grouped, waiting


def storage_quota(documents):
    stats = {'pieces': len(documents), 'bytes': 0, 'max_piece': 0, 'zones': 0}
    covered = set()
    for doc in documents:
        stats['bytes'] += doc['bytes']
        stats['max_piece'] = max(stats['max_piece'], doc['bytes'])
        covered.update(doc['zones'])
    stats['zones'] = len(covered)
    return stats


def signed_references(documents):
    return [{'proof': doc['proof'], 'zones': doc['zones'], 'kind': doc['kind']}
            for doc in documents]
