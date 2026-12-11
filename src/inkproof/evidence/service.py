"""Show blind pair diagnostics and record manual review decisions."""

from ..collections.api import load
from ..origins.api import revision
from ..robustness.api import zone_reports as robustness_reports
from ..transcripts.api import rows
from ..wire import count, ensure, fields, tag
from .api import record, report_rows
from .models import Decision, partition_summary


def review(book, packet):
    finding = Decision.parse(packet)
    entry = load(book, finding.case)
    record_data, created = record(entry, finding)
    return record_data | {'case': finding.case, 'created': created}


def diagnose(book, packet):
    fields(packet, ('case',), ('zone', 'edition'))
    entry = load(book, packet['case'])
    zone = tag(packet['zone'], 'zone') if 'zone' in packet else None
    latest = revision(entry)
    version = count(packet.get('edition', latest), 'edition', 0, 100_000)
    reports = report_rows(entry, zone, version)
    counts = {state: 0 for state in ('approved', 'unreviewed', 'held')}
    for row in reports:
        counts[row['state']] += 1
    robust = robustness_reports(entry, [zone] if zone is not None else None, version)
    return {
        'case': packet['case'],
        'edition': version,
        'latest': latest,
        'zones': reports,
        'states': counts,
        'observed_delta': sum(row['paired']['observed_delta'] for row in reports),
        'robustness': {
            'threshold': robust[0]['threshold'],
            'zones': robust,
            'certified_zones': [row['zone'] for row in robust if row['verdict']['certified']],
            'blocked_zones': [row['zone'] for row in robust
                              if not row['verdict']['certified']],
        },
    }


def comparison(book, packet):
    fields(packet, ('case', 'zone', 'from', 'to'))
    entry = load(book, packet['case'])
    zone = tag(packet['zone'], 'zone')
    before = count(packet['from'], 'from', 0, 100_000)
    after = count(packet['to'], 'to', before, 100_000)
    first, = report_rows(entry, zone, before)
    latest, = report_rows(entry, zone, after)
    return {
        'case': packet['case'], 'zone': zone,
        'before': first, 'after': latest,
        'source_difference': latest['source_count'] - first['source_count'],
        'observations_unchanged': first['paired'] == latest['paired'],
        'lineage_changed': first['lineage'] != latest['lineage'],
    }


def stratify(book, packet):
    fields(packet, ('case', 'zone', 'axis'))
    entry = load(book, packet['case'])
    zone = tag(packet['zone'], 'zone')
    axis = tag(packet['axis'], 'axis')
    ensure(axis in ('scanner', 'batch'), 'axis must be scanner or batch')
    report, = report_rows(entry, zone)
    partitions = partition_summary(rows(entry, zone), axis)
    return {
        'case': packet['case'],
        'zone': zone,
        'axis': axis,
        'paired': report['paired'],
        'partitions': partitions,
        'sums_balance': sum(item['observed_delta'] for item in partitions) == report['paired']['observed_delta'],
    }
