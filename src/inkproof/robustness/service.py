"""Source-exclusion robustness diagnostic for CLI and HTTP callers."""

from ..collections.api import load
from ..wire import count, fields, tag
from .api import zone_reports


def robustness(book, packet):
    """Report the exact leave-one-source-out rate interval and witnesses."""
    fields(packet, ('case',), ('zone', 'edition'))
    entry = load(book, packet['case'])
    zone = tag(packet['zone'], 'zone') if 'zone' in packet else None
    latest = len(entry['corrections'])
    version = count(packet.get('edition', latest), 'edition', 0, 100_000)
    reports = zone_reports(entry, [zone] if zone is not None else None, version)
    return {
        'case': packet['case'],
        'edition': version,
        'latest': latest,
        'threshold': reports[0]['threshold'],
        'zones': reports,
        'certified_zones': [row['zone'] for row in reports
                            if row['verdict']['certified']],
        'blocked_zones': [row['zone'] for row in reports
                          if not row['verdict']['certified']],
    }
