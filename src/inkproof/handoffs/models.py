"""Ownership and acknowledgement envelopes for a prepared archive order."""

from dataclasses import dataclass

from ..wire import digest, fields, tag


@dataclass(frozen=True)
class Reader:
    case: str
    order: str
    reader: str

    @classmethod
    def parse(cls, packet, required=(), optional=()):
        fields(packet, ('case', 'order', 'reader', *required), optional)
        return cls(tag(packet['case'], 'case'), tag(packet['order'], 'order'),
                   tag(packet['reader'], 'reader'))

    def identity(self):
        return {'case': self.case, 'order': self.order, 'reader': self.reader}


def cover_receipt(header, cover):
    envelope = {key: header[key] for key in ('case', 'order', 'reader', 'seal')}
    envelope['cover'] = cover['proof']
    return envelope | {'receipt': digest(envelope)}


def scope_receipt(header, document):
    envelope = {key: header[key] for key in ('case', 'order', 'reader', 'seal')}
    envelope.update({'annex': document['proof'], 'zones': document['zones']})
    return envelope | {'receipt': digest(envelope)}


def progress(order):
    seen = sorted({zone for item in order['annexes'] for zone in item['zones']})
    pending = [zone for zone in order['header']['zones'] if zone not in seen]
    if order['cover_receipt'] is None:
        status = 'prepared'
    elif pending:
        status = 'cover-received' if not seen else 'partially-received'
    else:
        status = 'received'
    return {'state': status, 'received_zones': seen, 'pending_zones': pending,
            'archive_count': len(order['annexes'])}


def expected_cover_receipt(order):
    receipt = order['cover_receipt']
    if receipt is None:
        return False
    return cover_receipt(order['header'], order['cover']) == receipt


def retry_summary(order):
    stored = order['annex_receipts']
    return {
        'cover': order['cover']['proof'],
        'cover_receipt': order['cover_receipt'],
        'annex_receipts': [stored[item['proof']] for item in order['annexes']],
        **progress(order),
    }
