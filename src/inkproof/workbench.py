"""Offline examples, measured replay cost, and seeded retry checks."""

import random
import tracemalloc
from time import perf_counter

from .dispatch import apply
from .evidence.models import paired_counts
from .origins.models import group_rows, remap
from .wire import ensure


def pair(zone, index, a, b, scanner='optic-1'):
    key = f'{zone}-{index}'
    return {'key': key, 'zone': zone, 'trigger': key, 'expected': 16,
            'control_missing': a, 'trial_missing': b, 'scanner': scanner}


def demo(book, case):
    def call(name, **payload):
        return apply(book, name, {'case': case, **payload})

    area = 'loading'
    call('open', title='Loading zone display', station='north',
         zones=[{'key': area, 'shelf': 'rack-E', 'target': 3}])
    pairs = [pair(area, index, a, b) for index, (a, b) in enumerate(((4, 2), (2, 2), (3, 1)))]
    call('intake', batch='camera-cards', scanner='desk',
         pairs=[{key: value for key, value in row.items() if key != 'scanner'} for row in pairs])
    seal = call('seal')
    call('review', zone=area, audit='paper-check', supervisor='chief', state='approved',
         note='Paper comparison complete.')
    who = {'order': 'bundle-5', 'reader': 'archive-2'}
    call('prepare', policy='bound', **who)
    cover = call('take-cover', **who)
    annex = call('take-annexes', receipt=cover['acknowledgement']['receipt'], **who)
    last, = annex['annexes']
    copy = call('copy-annex', **who, proof=last['proof'])
    checked = call('verify', order=who['order'], proof=last['proof'],
                   receipt=copy['acknowledgement']['receipt'])
    return {'seal': seal, 'evidence': call('diagnose'), 'archive': annex, 'verified': checked['valid']}


def bench(size, rounds):
    ensure(1 <= size <= 320, 'pairs must be in 1..320')
    ensure(1 <= rounds <= 10_000, 'rounds must be in 1..10000')
    sample = [pair('loading', index, index % 13, index % 7) for index in range(size)]
    trace = []
    tracemalloc.start()
    started = perf_counter()
    try:
        for _ in range(rounds):
            first = perf_counter()
            active = remap(sample, [])
            groups = group_rows(sample, active)
            evidence = paired_counts(sample)
            ensure(len(groups) == evidence['pairs'], 'benchmark population drift')
            trace.append(perf_counter() - first)
        elapsed = perf_counter() - started
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    trace.sort()
    return {
        'pairs': size, 'rounds': rounds, 'pairs_per_second': size * rounds / elapsed,
        'elapsed_seconds': elapsed, 'p95_ms': trace[(95 * rounds - 1) // 100] * 1000,
        'peak_bytes': peak,
    }


def replay(seed, rounds):
    ensure(1 <= rounds <= 10_000, 'rounds must be in 1..10000')
    rng = random.Random(seed)
    merged_samples = 0
    for _ in range(rounds):
        size = rng.randrange(2, 25)
        sample = [pair('outer', index, rng.randrange(16), rng.randrange(16)) for index in range(size)]
        selected = sorted(row['key'] for row in rng.sample(sample, rng.randrange(2, size + 1)))
        corrections = [{'zone': 'outer', 'sources': selected, 'merged': 'verified-trigger'}]
        checks = paired_counts(sample)
        rng.shuffle(sample)
        active = remap(sample, corrections)
        groups = group_rows(sample, active)
        ensure(checks == paired_counts(sample), 'row order changed observed losses')
        ensure(len(groups) == size + 1 - len(selected), 'incorrect source group conservation')
        merged, = [entry for entry in groups if entry['trigger'] == 'verified-trigger']
        ensure(sorted(merged['members']) == selected, 'source reassignment lost sample membership')
        merged_samples += len(selected)
    return {'seed': seed, 'rounds': rounds, 'merged_samples': merged_samples}


def run_diagnostic(book, args):
    if args.command == 'demo':
        return demo(book, args.case)
    if args.command == 'bench':
        return bench(args.pairs, args.rounds)
    return replay(args.seed, args.rounds)
