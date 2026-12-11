"""Inspect document options before an archive operator binds an order."""

from ..collections.api import load
from ..evidence.api import report_rows
from ..wire import count, fields
from .api import establish, package_index, prepare_release
from .models import PlanRequest, signed_references, storage_quota


def draft(book, packet):
    request = PlanRequest.parse(packet)
    entry = load(book, request.case)
    header, cover = establish(entry, request)
    preview, waiting = prepare_release(entry, {'header': header, 'cover': cover}, report_rows(entry))
    return {
        'cover': cover,
        'annexes': package_index(preview),
        'references': signed_references(preview),
        'waiting': waiting,
        'signature_checks': len(preview),
        'ready_zones': [zone for doc in preview for zone in doc['zones']],
        'one_archive': request.policy == 'bound',
    }


def document_sizes(book, packet):
    fields(packet, ('case', 'order', 'reader'))
    entry = load(book, packet['case'])
    common = {key: packet[key] for key in ('case', 'order', 'reader')}
    output = []
    reports = report_rows(entry)
    for policy in ('bound', 'separate'):
        request = PlanRequest.parse(common | {'policy': policy})
        header, cover = establish(entry, request)
        release, waiting = prepare_release(entry, {'header': header, 'cover': cover}, reports)
        output.append({
            'policy': policy,
            'cover_bytes': cover['bytes'],
            'annex_bytes': sum(doc['bytes'] for doc in release),
            'signature_checks': len(release),
            'waiting': waiting,
        })
    return {'case': packet['case'], 'options': output}


def fit_reader(book, packet):
    fields(packet, ('case', 'order', 'reader', 'max_piece', 'max_checks'), ('zones',))
    entry = load(book, packet['case'])
    piece_maximum = count(packet['max_piece'], 'max_piece', 1, 262_144)
    check_maximum = count(packet['max_checks'], 'max_checks', 1, 12)
    envelope = {key: value for key, value in packet.items() if key not in ('max_piece', 'max_checks')}
    reports = report_rows(entry)
    result = []
    for policy in ('bound', 'separate'):
        request = PlanRequest.parse(envelope | {'policy': policy})
        header, cover = establish(entry, request)
        documents, waiting = prepare_release(entry, {'header': header, 'cover': cover}, reports)
        stats = storage_quota(documents)
        budget = max(cover['bytes'], stats['max_piece']) <= piece_maximum
        result.append({
            'policy': policy, 'cover_bytes': cover['bytes'], 'annexes': stats,
            'document_limit_ok': budget, 'check_limit_ok': stats['pieces'] <= check_maximum,
            'supports_complete_delivery': not waiting and budget and stats['pieces'] <= check_maximum,
        })
    return {'case': packet['case'], 'options': result}
