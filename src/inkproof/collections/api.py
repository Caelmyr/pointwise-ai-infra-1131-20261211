"""Create cases and check immutable registration or sealed state."""

from ..wire import digest, ensure, tag


def load(book, key):
    key = tag(key, 'case')
    found = book['jobs'].get(key)
    ensure(found is not None, 'review case not found', 404)
    return found


def register(book, registration):
    config = registration.public()
    if registration.case in book['jobs']:
        existing = load(book, registration.case)
        ensure(existing['configuration'] == config, 'case registration is immutable', 409)
        return existing, False
    entry = {
        'configuration': config,
        'registration': digest(config),
        'pairs': {},
        'intakes': {},
        'seal': None,
        'corrections': [],
        'reviews': {},
        'orders': {},
    }
    book['jobs'][registration.case] = entry
    return entry, True


def sealed(entry):
    ensure(entry['seal'] is not None, 'case is still collecting scan pairs', 409)
    return entry['seal']


def collecting(entry):
    ensure(entry['seal'] is None, 'sealed case cannot accept additional scan pairs', 409)


def tally(entry):
    rows = {zone['key']: {'zone': zone['key'], 'target': zone['target'], 'received': 0,
                           'characters': 0, 'shelf': zone['shelf']}
            for zone in entry['configuration']['zones']}
    for pair in entry['pairs'].values():
        item = rows[pair['zone']]
        item['received'] += 1
        item['characters'] += pair['expected']
    ordered = list(rows.values())
    for item in ordered:
        item['remaining'] = max(0, item['target'] - item['received'])
    return ordered


def status(entry):
    return 'collecting' if entry['seal'] is None else 'sealed'


def aggregate(entries):
    summary = {}
    for entry in entries:
        config = entry['configuration']
        key = config['station']
        station = summary.setdefault(key, {
            'station': key,
            'cases': 0,
            'sealed': 0,
            'target': 0,
            'received': 0,
            'complete_zones': 0,
            'pending_zones': 0,
            'remaining_labels': 0,
        })
        station['cases'] += 1
        station['sealed'] += entry['seal'] is not None
        for row in tally(entry):
            station['target'] += row['target']
            station['received'] += row['received']
            station['remaining_labels'] += row['remaining']
            station['pending_zones'] += row['remaining'] > 0
            station['complete_zones'] += row['remaining'] == 0
    return [summary[key] for key in sorted(summary)]
