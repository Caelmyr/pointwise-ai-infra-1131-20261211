"""Station staff register review cases and track collection coverage."""

from ..wire import count, fields, tag
from .api import aggregate, load, register, status, tally
from .models import Registration


def open_case(book, packet):
    request = Registration.parse(packet)
    entry, created = register(book, request)
    return entry['configuration'] | {'receipt': entry['registration'], 'created': created}


def progress(book, packet):
    fields(packet, ('case',))
    entry = load(book, packet['case'])
    rows = tally(entry)
    return {
        'case': packet['case'],
        'state': status(entry),
        'registration': entry['registration'],
        'seal': entry['seal'],
        'zones': rows,
        'samples_remaining': sum(item['remaining'] for item in rows),
        'samples_received': sum(item['received'] for item in rows),
    }


def cases(book, packet):
    fields(packet, (), ('station', 'limit', 'after'))
    station = tag(packet['station'], 'station') if 'station' in packet else None
    cursor = tag(packet['after'], 'after') if 'after' in packet else ''
    limit = count(packet.get('limit', 25), 'limit', 1, 100)
    result = []
    for case, entry in sorted(book['jobs'].items()):
        config = entry['configuration']
        if case <= cursor or (station is not None and config['station'] != station):
            continue
        result.append({
            'case': case,
            'station': config['station'],
            'title': config['title'],
            'state': status(entry),
            'zone_count': len(config['zones']),
        })
    rows = result[:limit]
    return {'cases': rows, 'next': rows[-1]['case'] if len(result) > limit else None}


def station_coverage(book, packet):
    fields(packet, (), ('station',))
    station = tag(packet['station'], 'station') if 'station' in packet else None
    matched = [entry for entry in book['jobs'].values()
               if station is None or entry['configuration']['station'] == station]
    return {
        'stations': aggregate(matched),
        'registered_cases': len(matched),
        'collecting_cases': sum(entry['seal'] is None for entry in matched),
    }
