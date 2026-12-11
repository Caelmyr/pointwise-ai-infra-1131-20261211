"""Import, seal, and inspect paired scan observations."""

from ..collections.api import load, sealed
from ..collections.models import select_zone
from ..wire import count, digest, ensure, fields, tag
from .api import freeze, receive, rows
from .models import Upload, paired_rows, rollup


def intake(book, packet):
    upload = Upload.parse(packet)
    entry = load(book, upload.case)
    header, created = receive(entry, upload)
    return header | {'case': upload.case, 'created': created}


def seal_case(book, packet):
    fields(packet, ('case',))
    entry = load(book, packet['case'])
    seal, created = freeze(entry)
    return seal | {'case': packet['case'], 'created': created}


def sample_list(book, packet):
    fields(packet, ('case',), ('zone', 'scanner', 'after', 'limit'))
    entry = load(book, packet['case'])
    zone = tag(packet['zone'], 'zone') if 'zone' in packet else None
    scanner = tag(packet['scanner'], 'scanner') if 'scanner' in packet else None
    if zone is not None:
        select_zone(entry, zone)
    after = tag(packet['after'], 'after') if 'after' in packet else ''
    limit = count(packet.get('limit', 50), 'limit', 1, 100)
    matching = [row for row in rows(entry, zone) if scanner is None or row['scanner'] == scanner]
    visible = [row for row in matching if row['key'] > after]
    page = visible[:limit]
    return {'case': packet['case'], 'rows': page, 'totals': rollup(matching),
            'next': page[-1]['key'] if len(visible) > limit else None}


def receipt(book, packet):
    fields(packet, ('case', 'batch'))
    entry = load(book, packet['case'])
    batch = tag(packet['batch'], 'batch')
    recorded = entry['intakes'].get(batch)
    ensure(recorded is not None, 'upload was not recorded', 404)
    return recorded | {'case': packet['case']}


def paired_export(book, packet):
    fields(packet, ('case', 'zone'), ('min_expected', 'max_expected'))
    entry = load(book, packet['case'])
    zone = tag(packet['zone'], 'zone')
    select_zone(entry, zone)
    seal = sealed(entry)
    lower = count(packet.get('min_expected', 1), 'min_expected', 1, 512)
    upper = count(packet.get('max_expected', 512), 'max_expected', lower, 512)
    selected = paired_rows(rows(entry, zone), lower, upper)
    document = {
        'case': packet['case'],
        'zone': zone,
        'seal': seal['proof'],
        'pairs': selected,
        'totals': rollup(selected),
    }
    return document | {'proof': digest(document)}
