"""Scan packet and immutable seal lookups."""

from ..wire import digest, ensure
from ..collections.api import collecting, tally
from ..collections.models import LIMIT_POINTS, select_zone


def rows(entry, zone=None):
    return [item for _, item in sorted(entry['pairs'].items()) if zone is None or item['zone'] == zone]


def receive(entry, upload):
    recorded = entry['intakes'].get(upload.batch)
    proof = upload.proof()
    if recorded is not None:
        ensure(recorded['proof'] == proof, 'upload id already belongs to other observations', 409)
        return recorded, False
    collecting(entry)
    count = len(entry['pairs']) + len(upload.pairs)
    ensure(count <= LIMIT_POINTS, 'case sample budget exceeded')
    changes = {}
    for pair in upload.pairs:
        select_zone(entry, pair.zone)
        ensure(pair.key not in entry['pairs'], f'pair {pair.key} already received', 409)
        changes[pair.key] = pair.public() | {'batch': upload.batch, 'scanner': upload.scanner}
    entry['pairs'].update(changes)
    header = {
        'batch': upload.batch,
        'proof': proof,
        'scanner': upload.scanner,
        'pairs': sorted(changes),
        'received': len(changes),
        'zones': sorted({pair.zone for pair in upload.pairs}),
        'expected_characters': sum(pair.expected for pair in upload.pairs),
    }
    entry['intakes'][upload.batch] = header
    return header, True


def freeze(entry):
    if entry['seal'] is not None:
        return entry['seal'], False
    coverage = tally(entry)
    missing = [item['zone'] for item in coverage if item['remaining']]
    ensure(not missing, f'missing target observations in {", ".join(missing)}', 409)
    snapshot = {'registration': entry['registration'], 'pairs': rows(entry), 'coverage': coverage}
    entry['seal'] = {'proof': digest(snapshot), 'pairs': len(snapshot['pairs']), 'coverage': coverage}
    return entry['seal'], True
