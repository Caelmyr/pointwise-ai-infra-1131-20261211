"""Build paired reports and retain the original manual findings."""

from ..collections.api import sealed
from ..collections.models import select_zone
from ..origins.api import lineage, revision
from ..transcripts.api import rows
from ..wire import digest, ensure
from .models import paired_counts


def record(entry, decision):
    proof = sealed(entry)['proof']
    select_zone(entry, decision.zone)
    wire = decision.public()
    record = wire | {'seal': proof}
    record['receipt'] = digest(record)
    prior = entry['reviews'].get(decision.zone)
    if prior is not None:
        ensure(prior == record, 'manual decision for this zone is immutable', 409)
        return prior, False
    entry['reviews'][decision.zone] = record
    return record, True


def summary(entry, zone, version=None):
    snapshot = lineage(entry, zone, version)
    pairs = rows(entry, zone)
    findings = paired_counts(pairs)
    reviews = entry['reviews']
    finding = reviews.get(zone)
    return {
        'zone': zone, 'seal': snapshot['seal'], 'edition': snapshot['edition'],
        'lineage': snapshot['digest'], 'source_count': len(snapshot['groups']),
        'paired': findings, 'finding': finding,
        'state': 'unreviewed' if finding is None else finding['state'],
    }


def report_rows(entry, wanted=None, version=None):
    if version is None:
        version = revision(entry)
    if wanted is not None:
        return [summary(entry, wanted, version)]
    zones = [zone['key'] for zone in entry['configuration']['zones']]
    return [summary(entry, zone, version) for zone in zones]
