"""Apply and review evidence of common optical capture triggers."""

from ..collections.api import load
from ..wire import count, ensure, fields, tag
from .api import lineage, merge, revision
from .models import Correction, movements


def correct(book, packet):
    request = Correction.parse(packet)
    entry = load(book, request.case)
    record, created = merge(entry, request)
    current = lineage(entry, request.zone)
    return record | {
        'case': request.case,
        'created': created,
        'zone_digest': current['digest'],
        'active_groups': len(current['groups']),
        'affected_pairs': len(record['members']),
        'current_edition': current['edition'],
    }


def sources(book, packet):
    fields(packet, ('case',), ('zone', 'edition'))
    entry = load(book, packet['case'])
    zone = tag(packet['zone'], 'zone') if 'zone' in packet else None
    version = count(packet.get('edition', revision(entry)), 'edition', 0, 100_000)
    snapshot = lineage(entry, zone, version)
    groups = snapshot['groups']
    return snapshot | {
        'case': packet['case'],
        'zone': zone,
        'group_count': len(groups),
        'sample_count': sum(len(group['members']) for group in groups),
        'largest_group': max((len(group['members']) for group in groups), default=0),
    }


def notices(book, packet):
    fields(packet, ('case',), ('zone', 'after', 'limit'))
    entry = load(book, packet['case'])
    zone = tag(packet['zone'], 'zone') if 'zone' in packet else None
    after = count(packet.get('after', 0), 'after', 0, 100_000)
    limit = count(packet.get('limit', 20), 'limit', 1, 100)
    snapshot = lineage(entry, zone)
    ensure(after <= snapshot['edition'], 'notice cursor beyond current revision')
    rows = [item for item in snapshot['notices'] if item['edition'] > after]
    visible = rows[:limit]
    return {
        'case': packet['case'],
        'edition': snapshot['edition'],
        'notice_count': len(rows),
        'notices': visible,
        'next': visible[-1]['edition'] if len(rows) > limit else None,
    }


def source_change(book, packet):
    fields(packet, ('case', 'zone', 'from', 'to'))
    entry = load(book, packet['case'])
    zone = tag(packet['zone'], 'zone')
    first = count(packet['from'], 'from', 0, revision(entry))
    last = count(packet['to'], 'to', first, revision(entry))
    initial = lineage(entry, zone, first)
    recent = lineage(entry, zone, last)
    changes = movements(initial['groups'], recent['groups'])
    return {
        'case': packet['case'], 'zone': zone, 'from': first, 'to': last,
        'from_digest': initial['digest'], 'to_digest': recent['digest'],
        'changes': changes,
        'samples_moved': sum(item['samples_moved'] for item in changes),
    }
