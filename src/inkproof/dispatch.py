"""One operation registry for CLI and the local review desk service."""

from .collections import service as collections
from .evidence import service as evidence
from .handoffs import service as handoffs
from .manifests import service as manifests
from .origins import service as origins
from .reconciler import service as reconciler
from .robustness import service as robustness
from .transcripts import service as transcripts
from .wire import ensure


READS = {
    'progress': collections.progress,
    'station-coverage': collections.station_coverage,
    'cases': collections.cases,
    'samples': transcripts.sample_list,
    'paired-export': transcripts.paired_export,
    'upload': transcripts.receipt,
    'origins': origins.sources,
    'source-change': origins.source_change,
    'notices': origins.notices,
    'diagnose': evidence.diagnose,
    'stratify': evidence.stratify,
    'compare': evidence.comparison,
    'robustness': robustness.robustness,
    'exclusion': robustness.robustness,
    'draft': manifests.draft,
    'fit-reader': manifests.fit_reader,
    'sizes': manifests.document_sizes,
    'resume-order': handoffs.resume_order,
    'copy-annex': handoffs.copy_annex,
    'audit': reconciler.audit,
    'inspect-order': reconciler.inspect_one,
    'verify-download': reconciler.verify_download,
    'verify': reconciler.verify,
}
WRITES = {
    'open': collections.open_case,
    'intake': transcripts.intake,
    'seal': transcripts.seal_case,
    'correct': origins.correct,
    'review': evidence.review,
    'prepare': handoffs.prepare,
    'take-cover': handoffs.take_cover,
    'take-annexes': handoffs.take_annexes,
}


def apply(book, command, packet):
    read = READS.get(command)
    if read is not None:
        with book.transaction(write=False) as state:
            return read(state, packet)
    write = WRITES.get(command)
    ensure(write is not None, 'archive operation does not exist', 404)
    with book.transaction(write=True) as state:
        return write(state, packet)


def route_map():
    return {f'/v1/{name}': 'query' for name in READS} | {f'/v1/{name}': 'write' for name in WRITES}
