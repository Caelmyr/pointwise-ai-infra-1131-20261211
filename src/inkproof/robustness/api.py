"""Ledger-facing robustness reports and archive-gate enforcement."""

from ..origins.api import lineage, revision
from ..transcripts.api import rows
from .models import GATE_EXCLUSION, compact_hold, evaluate


def zone_report(entry, zone, version=None):
    """Exclusion report for one zone at a lineage edition (default latest)."""
    snapshot = lineage(entry, zone, version)
    pairs = rows(entry, zone)
    report = evaluate(pairs, snapshot['groups'])
    report.update({
        'case': entry['configuration']['case'],
        'zone': zone,
        'edition': snapshot['edition'],
        'latest': revision(entry),
        'seal': snapshot['seal'],
        'lineage': snapshot['digest'],
    })
    return report


def zone_reports(entry, zones=None, version=None):
    if zones is None:
        zones = [zone['key'] for zone in entry['configuration']['zones']]
    return [zone_report(entry, zone, version) for zone in zones]


def decision_map(entry, zones, version=None):
    return {report['zone']: report for report in zone_reports(entry, list(zones), version)}


def apply_gate(entry, documents, gate):
    """Filter packaged annex documents through the current robustness verdict.

    A document is released only when every zone it covers is certified under
    the exclusion rule at the ledger's current lineage.  Returns
    ``(kept_documents, holds)`` where each hold is a compact blocker report.
    """
    if gate != GATE_EXCLUSION or not documents:
        return list(documents), []
    zones = sorted({zone for doc in documents for zone in doc['zones']})
    reports = decision_map(entry, zones)
    kept, holds = [], []
    for doc in documents:
        blocked = [zone for zone in doc['zones']
                   if not reports[zone]['verdict']['certified']]
        if blocked:
            for zone in blocked:
                holds.append(compact_hold(reports[zone]))
        else:
            kept.append(doc)
    return kept, holds


def pending_gate_holds(entry, zones, gate):
    """Compact blocker reports for pending order zones at current evidence."""
    if gate != GATE_EXCLUSION or not zones:
        return []
    reports = decision_map(entry, list(zones))
    return [compact_hold(reports[zone]) for zone in zones
            if not reports[zone]['verdict']['certified']]
