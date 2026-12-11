"""Independent archive fixtures for service and adapter tests."""

import copy
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path

from inkproof.book import Book, blank
from inkproof.dispatch import apply


class MemoryBook:
    def __init__(self):
        self.root = blank()

    @contextmanager
    def transaction(self, write):
        current = copy.deepcopy(self.root)
        yield current
        if write:
            self.root = current


def pair(key, zone='dock', trigger=None, expected=16, control=5, trial=2):
    return {'key': key, 'zone': zone, 'trigger': trigger or key, 'expected': expected,
            'control_missing': control, 'trial_missing': trial}


class ReviewCase(unittest.TestCase):
    def setUp(self):
        self.book = MemoryBook()

    def use_file(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name, 'registry.book.json')
        self.book = Book(self.file)

    def call(self, cmd, **data):
        return apply(self.book, cmd, {'case': 'case-5', **data})

    def open(self, dock_target=2, aisle_target=None, **config):
        zones = [{'key': 'dock', 'shelf': 'dr-2', 'target': dock_target}]
        if aisle_target is not None:
            zones.append({'key': 'aisle', 'shelf': 'as-6', 'target': aisle_target})
        return self.call('open', **({'station': 'cold-1', 'title': 'Cold Room', 'zones': zones} | config))

    def intake(self, rows, batch='intake-1', scanner='camera-x'):
        return self.call('intake', batch=batch, scanner=scanner, pairs=rows)

    def sealed(self, aisle=False):
        self.open(aisle_target=2 if aisle else None)
        rows = [pair('D1'), pair('D2', control=4, trial=3)]
        if aisle:
            rows += [pair('A1', zone='aisle'), pair('A2', zone='aisle')]
        self.intake(rows)
        return self.call('seal')

    def approve(self, zone='dock', result='approved'):
        return self.call('review', zone=zone, audit='sign-1', supervisor='shift-b',
                         state=result, note='Verified on printed card.')

    def correction(self, zone='dock', sources=('D1', 'D2'), merged='pass-b', notice='fix-1'):
        return self.call('correct', zone=zone, sources=list(sources), merged=merged,
                         notice=notice, note='Shared capture pulse.')

    def prepare(self, policy='separate', order='box-1'):
        return self.call('prepare', policy=policy, order=order, reader='archive')

    def cover(self, order='box-1'):
        return self.call('take-cover', order=order, reader='archive')

    def take(self, receipt, order='box-1'):
        return self.call('take-annexes', order=order, reader='archive',
                         receipt=receipt['acknowledgement']['receipt'])
