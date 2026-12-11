"""Compare received archive material against the ledger and its scopes."""

from ..handoffs.models import cover_receipt, scope_receipt
from ..manifests.models import valid_package


def inspect_order(order):
    header = order['header']
    cover = order['cover']
    problems = []
    if not valid_package(cover):
        problems.append('cover-digest')
    cover_header = cover['body']
    fields = ('case', 'order', 'reader', 'policy', 'seal')
    if any(cover_header.get(key) != header[key] for key in fields):
        problems.append('cover-origin')
    if cover['zones'] != header['zones']:
        problems.append('cover-scope')
    if order['cover_receipt'] is not None:
        if order['cover_receipt'] != cover_receipt(header, cover):
            problems.append('cover-receipt')
    visited = set()
    for doc in order['annexes']:
        name = doc['proof']
        zones = set(doc['zones'])
        if not valid_package(doc):
            problems.append(f'annex-digest:{name}')
        if not zones <= set(header['zones']) or zones & visited:
            problems.append(f'annex-scope:{name}')
        body = doc['body']
        if any(body[key] != header[key] for key in fields) or body['cover'] != cover['proof']:
            problems.append(f'annex-origin:{name}')
        if {row['zone'] for row in body['findings']} != zones:
            problems.append(f'annex-findings:{name}')
        if order['annex_receipts'].get(name) != scope_receipt(header, doc):
            problems.append(f'annex-receipt:{name}')
        if header['policy'] == 'bound' and zones != set(header['zones']):
            problems.append(f'annex-binding:{name}')
        if header['policy'] == 'separate' and len(zones) != 1:
            problems.append(f'annex-partition:{name}')
        if any(row['edition'] > body['edition'] for row in body['findings']):
            problems.append(f'annex-edition:{name}')
        visited.update(zones)
    if set(order['annex_receipts']) != {doc['proof'] for doc in order['annexes']}:
        problems.append('unmatched-annex-receipt')
    if visited and order['cover_receipt'] is None:
        problems.append('missing-cover-receipt')
    return problems


def compare_findings(doc, known):
    result = []
    for row in doc['body']['findings']:
        active = known[row['zone']]
        result.append({'zone': row['zone'], 'stored_edition': row['edition'],
                       'lineage_matches': row['lineage'] == active['lineage'],
                       'stored_finding': row['state'], 'current_finding': active['state']})
    return result


def verify_bytes(value, proof, length):
    return {
        'checksum_ok': value['proof'] == proof,
        'length_ok': value['bytes'] == length,
        'document_ok': valid_package(value),
    }


def scope_history(order):
    return [{
        'proof': doc['proof'],
        'zones': doc['zones'],
        'edition': doc['body']['edition'],
        'receipt': order['annex_receipts'][doc['proof']]['receipt'],
        'kind': doc['kind'],
    } for doc in order['annexes']]
