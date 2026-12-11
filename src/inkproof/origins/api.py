"""Read the current and historical lineage for an immutable sample seal."""

from ..collections.api import sealed
from ..collections.models import select_zone
from ..transcripts.api import rows
from ..wire import digest, ensure
from .models import group_rows, remap


def revision(entry):
    return len(entry['corrections'])


def lineage(entry, zone=None, version=None):
    proof = sealed(entry)['proof']
    if version is None:
        version = revision(entry)
    ensure(0 <= version <= revision(entry), 'unknown lineage revision', 404)
    if zone is not None:
        select_zone(entry, zone)
    pairs = rows(entry, zone)
    notices = entry['corrections'][:version]
    relevant = [item for item in notices if zone is None or item['zone'] == zone]
    active = remap(pairs, relevant)
    groups = group_rows(pairs, active)
    return {'seal': proof, 'edition': version, 'groups': groups, 'notices': relevant,
            'digest': digest({'seal': proof, 'groups': groups})}


def merge(entry, request):
    proposed = request.public()
    for row in entry['corrections']:
        if row['notice'] == request.notice:
            comparable = {key: row[key] for key in proposed}
            ensure(comparable == proposed, 'notice id is already used for another correction', 409)
            return row, False
    current = lineage(entry, request.zone)
    active = {item['trigger']: item for item in current['groups']}
    ensure(all(key in active for key in request.sources), 'a source trigger is not active in this zone', 409)
    historic = {pair['trigger'] for pair in rows(entry, request.zone)}
    historic.update(item['merged'] for item in current['notices'])
    ensure(request.merged not in historic, 'merged trigger key has already been used', 409)
    effected = sorted(key for label in request.sources for key in active[label]['members'])
    record = proposed | {'edition': current['edition'] + 1, 'members': effected}
    entry['corrections'].append(record)
    return record, True
