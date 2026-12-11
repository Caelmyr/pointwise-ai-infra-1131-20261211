"""Single-writer archival book with an atomic fsync and rename at commit."""

import fcntl
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

from .wire import canonical, ensure


def blank():
    return {'version': 1, 'jobs': {}}


class Book:
    def __init__(self, path):
        self.path = Path(path)
        self.lock = self.path.with_name(f'{self.path.name}.lock')

    def read(self):
        try:
            with self.path.open(encoding='utf-8') as stream:
                root = json.load(stream)
        except FileNotFoundError:
            return blank()
        ensure(isinstance(root, dict) and root.get('version') == 1 and isinstance(root.get('jobs'), dict),
               'ledger format is not supported', 409)
        return root

    def replace(self, body):
        folder = self.path.parent
        fd, temporary = tempfile.mkstemp(prefix=f'.{self.path.name}.', dir=folder)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as stream:
                stream.write(canonical(body))
                stream.write('\n')
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
            directory = os.open(folder, os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    @contextmanager
    def transaction(self, write):
        with self.lock.open('a+b') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX if write else fcntl.LOCK_SH)
            state = self.read()
            yield state
            if write:
                self.replace(state)
