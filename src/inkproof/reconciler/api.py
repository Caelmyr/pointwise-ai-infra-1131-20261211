"""Seek orders and locate proof chains by signed document digest."""

from ..handoffs.models import progress
from ..wire import ensure


def list_orders(entry, reader=None, after=''):
    result = []
    for label, order in sorted(entry['orders'].items()):
        owner = order['header']['reader']
        if label <= after or (reader is not None and owner != reader):
            continue
        record = {'order': label, 'reader': owner, 'policy': order['header']['policy'],
                  'cover': order['cover']['proof'], **progress(order)}
        result.append(record)
    return result


def lookup(order, proof):
    if order['cover']['proof'] == proof:
        ensure(order['cover_receipt'] is not None, 'cover is still pending receipt', 409)
        return order['cover'], order['cover_receipt']
    for envelope in order['annexes']:
        if envelope['proof'] == proof:
            return envelope, order['annex_receipts'][proof]
    ensure(False, 'proof is unknown on this order', 404)


def receipt_totals(orders):
    zones = {}
    for order in orders:
        for zone in order['received_zones'] + order['pending_zones']:
            band = zones.setdefault(zone, {'zone': zone, 'received': 0, 'pending': 0})
            state = 'received' if zone in order['received_zones'] else 'pending'
            band[state] += 1
    return [zones[zone] for zone in sorted(zones)]
