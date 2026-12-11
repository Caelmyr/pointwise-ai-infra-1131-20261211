"""Use a sealed observation batch to prepare its cover and annexes."""

from ..collections.api import sealed
from ..collections.models import zone_table
from ..evidence.api import report_rows
from ..origins.api import revision
from ..wire import ensure
from .models import package, parts


def intent(entry, request):
    declared = zone_table(entry['configuration'])
    selected = list(request.zones) or sorted(declared)
    ensure(all(zone in declared for zone in selected), 'order contains an unknown zone', 404)
    return {'case': request.case, 'order': request.order, 'reader': request.reader,
            'policy': request.policy, 'zones': selected, 'gate': request.gate,
            'seal': sealed(entry)['proof']}


def establish(entry, request):
    config = entry['configuration']
    header = intent(entry, request)
    summaries = {row['zone']: row for row in report_rows(entry)}
    cover_rows = [{
        'zone': name, 'shelf': zone_table(config)[name]['shelf'],
        'pairs_at_prepare': summaries[name]['paired']['pairs'],
    } for name in header['zones']]
    cover = package('cover', header['zones'], header | {
        'title': config['title'], 'station': config['station'], 'edition': revision(entry),
        'index': cover_rows,
    })
    return header, cover


def prepare_release(entry, order, reports):
    wanted = order['header']['zones']
    allowed = {row['zone']: row for row in reports if row['state'] == 'approved'}
    grouped, waiting = parts(order['header']['policy'], wanted, allowed)
    result = []
    for zones in grouped:
        body = order['header'] | {
            'edition': revision(entry),
            'findings': [allowed[zone] for zone in zones],
            'cover': order['cover']['proof'],
        }
        result.append(package('annex', zones, body))
    return result, waiting


def package_index(documents):
    return [
        {
            'proof': doc['proof'],
            'zones': doc['zones'],
            'size': doc['bytes'],
            'edition': doc['body']['edition'],
        }
        for doc in documents
    ]
