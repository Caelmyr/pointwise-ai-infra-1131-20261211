"""Audit archived material and check a copied receipt."""

from ..collections.api import load, sealed
from ..evidence.api import report_rows
from ..handoffs.api import find
from ..handoffs.models import progress
from ..origins.api import revision
from ..wire import count, fields, tag
from .api import list_orders, lookup, receipt_totals
from .models import compare_findings, inspect_order, scope_history, verify_bytes


def verify(book, packet):
    fields(packet, ('case', 'order', 'proof', 'receipt'))
    entry = load(book, packet['case'])
    order_key = tag(packet['order'], 'order')
    proof = tag(packet['proof'], 'proof')
    receipt = tag(packet['receipt'], 'receipt')
    order = find(entry, order_key)
    doc, archive = lookup(order, proof)
    problems = inspect_order(order)
    known = {row['zone']: row for row in report_rows(entry)}
    provenance = compare_findings(doc, known) if doc['kind'] == 'annex' else []
    return {
        'case': packet['case'], 'order': order_key, 'kind': doc['kind'],
        'valid': receipt == archive['receipt'] and not problems,
        'zones': doc['zones'], 'problems': problems, 'lineage': provenance,
    }


def audit(book, packet):
    fields(packet, ('case',), ('reader', 'after', 'limit'))
    entry = load(book, packet['case'])
    seal = sealed(entry)
    reader = tag(packet['reader'], 'reader') if 'reader' in packet else None
    after = tag(packet['after'], 'after') if 'after' in packet else ''
    limit = count(packet.get('limit', 25), 'limit', 1, 100)
    work = list_orders(entry, reader, after)
    page = []
    for row in work[:limit]:
        order = find(entry, row['order'])
        page.append(row | {'problems': inspect_order(order)})
    return {
        'case': packet['case'], 'seal': seal['proof'], 'edition': revision(entry),
        'orders': page, 'coverage': receipt_totals(work),
        'next': page[-1]['order'] if len(work) > limit else None,
    }


def inspect_one(book, packet):
    fields(packet, ('case', 'order'))
    entry = load(book, packet['case'])
    order = find(entry, tag(packet['order'], 'order'))
    active = {row['zone']: row for row in report_rows(entry)}
    checks = [compare_findings(doc, active) for doc in order['annexes']]
    return order['header'] | {'cover_acknowledgement': order['cover_receipt'],
                              'checks': checks, 'history': scope_history(order), 'problems': inspect_order(order), **progress(order)}


def verify_download(book, packet):
    fields(packet, ('case', 'order', 'proof', 'bytes', 'document'))
    entry = load(book, packet['case'])
    order = find(entry, tag(packet['order'], 'order'))
    proof = tag(packet['proof'], 'proof')
    length = count(packet['bytes'], 'bytes', 0, 262_144)
    stored, receipt = lookup(order, proof)
    candidate = fields(packet['document'], ('kind', 'zones', 'body', 'proof', 'bytes'))
    values = verify_bytes(candidate, proof, length)
    matches = candidate == stored
    return {
        'case': packet['case'], 'order': packet['order'], 'kind': stored['kind'],
        'matches_stored': matches, 'material': values,
        'valid': matches and all(values.values()), 'receipt': receipt['receipt'],
    }
