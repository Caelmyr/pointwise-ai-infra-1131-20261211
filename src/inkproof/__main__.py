"""Local paired-label investigation commands."""

import argparse
import json
import sys
from pathlib import Path

from .book import Book
from .dispatch import READS, WRITES, apply
from .wire import canonical, ensure


def read_json(path, inline):
    if path is None:
        return json.loads(inline)
    with path.open('rb') as stream:
        body = stream.read(262_145)
    ensure(len(body) <= 262_144, 'input file is too large')
    return json.loads(body)


def argument_parser():
    parser = argparse.ArgumentParser(prog='inkproof')
    parser.add_argument('--book', type=Path, default=Path('desk.book.json'))
    sub = parser.add_subparsers(dest='command', required=True)
    for name in sorted(READS.keys() | WRITES.keys()):
        access = sub.add_parser(name)
        group = access.add_mutually_exclusive_group()
        group.add_argument('--file', type=Path)
        group.add_argument('--json', default='{}')
    server = sub.add_parser('serve')
    server.add_argument('--host', default='127.0.0.1')
    server.add_argument('--port', default=8080, type=int)
    demo = sub.add_parser('demo')
    demo.add_argument('--case', default='coldroom-demo')
    bench = sub.add_parser('bench')
    bench.add_argument('--pairs', type=int, default=120)
    bench.add_argument('--rounds', type=int, default=400)
    replay = sub.add_parser('fault-replay')
    replay.add_argument('--seed', type=int, default=23)
    replay.add_argument('--rounds', type=int, default=256)
    return parser


def run(argv=None):
    args = argument_parser().parse_args(argv)
    book = Book(args.book)
    try:
        if args.command == 'serve':
            from .http import serve

            serve(book, args.host, args.port)
            return 0
        if args.command in ('demo', 'bench', 'fault-replay'):
            from .workbench import run_diagnostic

            result = run_diagnostic(book, args)
        else:
            result = apply(book, args.command, read_json(args.file, args.json))
        print(canonical(result))
        return 0
    except (ValueError, OSError) as error:
        print(canonical({'error': str(error)}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(run())
