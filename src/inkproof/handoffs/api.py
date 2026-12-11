"""Maintain consistent archive order and immutable emission receipts."""

from ..manifests.api import establish, intent
from ..manifests.models import valid_package
from ..wire import ensure
from .models import cover_receipt, expected_cover_receipt, progress, scope_receipt


def find(entry, order):
    record = entry['orders'].get(order)
    ensure(record is not None, 'archive order does not exist', 404)
    return record


def owner(entry, reader):
    record = find(entry, reader.order)
    ensure(record['header']['reader'] == reader.reader, 'archive order belongs to a different reader', 403)
    return record


def register(entry, request):
    header = intent(entry, request)
    prior = entry['orders'].get(request.order)
    if prior is not None:
        ensure(prior['header'] == header, 'archive order id has a different commitment', 409)
        return prior, False
    header, cover = establish(entry, request)
    record = {
        'header': header,
        'cover': cover,
        'cover_receipt': None,
        'annexes': [],
        'annex_receipts': {},
    }
    entry['orders'][request.order] = record
    return record, True


def receive_cover(order):
    if order['cover_receipt'] is not None:
        return order['cover_receipt'], False
    ensure(valid_package(order['cover']), 'stored cover digest is invalid', 409)
    receipt = cover_receipt(order['header'], order['cover'])
    order['cover_receipt'] = receipt
    return receipt, True


def check_cover(order, observed):
    ensure(order['cover_receipt'] is not None, 'receive the cover before opening annexes', 409)
    ensure(expected_cover_receipt(order), 'stored cover receipt is invalid', 409)
    ensure(order['cover_receipt']['receipt'] == observed, 'cover receipt does not match the order', 409)


def append_annexes(order, offered):
    seen = set(progress(order)['received_zones'])
    added = []
    for item in offered:
        ensure(valid_package(item), 'proposed annex digest is invalid', 409)
        area = set(item['zones'])
        ensure(area <= set(order['header']['zones']), 'annex falls outside order', 409)
        if area <= seen:
            continue
        ensure(not area & seen, 'annex partly duplicates received areas', 409)
        rec = scope_receipt(order['header'], item)
        order['annexes'].append(item)
        order['annex_receipts'][item['proof']] = rec
        seen.update(area)
        added.append(rec)
    return added
