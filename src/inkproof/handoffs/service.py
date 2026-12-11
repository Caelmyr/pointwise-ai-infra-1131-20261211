"""Prepare, receive, and resume the archive workflow."""

from ..collections.api import load
from ..evidence.api import report_rows
from ..manifests.api import package_index, prepare_release
from ..manifests.models import PlanRequest
from ..wire import ensure, tag
from .api import append_annexes, check_cover, owner, receive_cover, register
from .models import Reader, progress, retry_summary


def prepare(book, packet):
    request = PlanRequest.parse(packet)
    root = load(book, request.case)
    order, created = register(root, request)
    return order['header'] | {'created': created, 'cover': order['cover']['proof'], **progress(order)}


def take_cover(book, packet):
    request = Reader.parse(packet)
    entry = load(book, request.case)
    order = owner(entry, request)
    receipt, created = receive_cover(order)
    return {'cover': order['cover'], 'acknowledgement': receipt, 'created': created}


def take_annexes(book, packet):
    request = Reader.parse(packet, ('receipt',))
    observed = tag(packet['receipt'], 'receipt')
    entry = load(book, request.case)
    order = owner(entry, request)
    check_cover(order, observed)
    offered, waiting = prepare_release(entry, order, report_rows(entry))
    added = append_annexes(order, offered)
    held = [zone for zone in waiting if zone not in progress(order)['received_zones']]
    return request.identity() | {
        'cover_receipt': observed,
        'annexes': package_index(order['annexes']),
        'new_receipts': added,
        'waiting_evidence': held,
        **progress(order),
    }


def copy_annex(book, packet):
    request = Reader.parse(packet, ('proof',))
    proof = tag(packet['proof'], 'proof')
    order = owner(load(book, request.case), request)
    receipt = order['annex_receipts'].get(proof)
    ensure(receipt is not None, 'annex has not been received on this order', 404)
    item = next(doc for doc in order['annexes'] if doc['proof'] == proof)
    return {'annex': item, 'acknowledgement': receipt}


def resume_order(book, packet):
    request = Reader.parse(packet)
    entry = load(book, request.case)
    order = owner(entry, request)
    cached = retry_summary(order)
    evidence = report_rows(entry)
    relevant = {row['zone']: row for row in evidence if row['zone'] in order['header']['zones']}
    blockers = []
    for zone in cached['pending_zones']:
        finding = relevant[zone]
        if finding['state'] != 'approved':
            blockers.append({'zone': zone, 'state': finding['state'], 'edition': finding['edition']})
    return request.identity() | cached | {
        'policy': order['header']['policy'],
        'evidence_holds': blockers,
        'awaiting_cover': cached['cover_receipt'] is None,
        'readable_annexes': package_index(order['annexes']),
    }
