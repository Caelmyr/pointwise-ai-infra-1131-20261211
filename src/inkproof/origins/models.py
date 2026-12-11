"""Operator-confirmed links between labels from a common trigger."""

from dataclasses import dataclass

from ..wire import ensure, fields, tag, text


@dataclass(frozen=True)
class Correction:
    case: str
    notice: str
    zone: str
    sources: tuple[str, ...]
    merged: str
    note: str

    @classmethod
    def parse(cls, packet):
        fields(packet, ('case', 'notice', 'zone', 'sources', 'merged', 'note'))
        raw = packet['sources']
        ensure(isinstance(raw, list) and 2 <= len(raw) <= 24, 'need 2..24 source triggers')
        sources = tuple(sorted(tag(item, 'trigger') for item in raw))
        ensure(len(set(sources)) == len(sources), 'duplicate source trigger')
        merged = tag(packet['merged'], 'merged')
        ensure(merged not in sources, 'merged trigger must use a fresh key')
        return cls(tag(packet['case'], 'case'), tag(packet['notice'], 'notice'),
                   tag(packet['zone'], 'zone'), sources, merged, text(packet['note'], 'note', 240))

    def public(self):
        return {'notice': self.notice, 'zone': self.zone, 'sources': list(self.sources),
                'merged': self.merged, 'note': self.note}


def remap(raw, corrections):
    active = {pair['key']: pair['trigger'] for pair in raw}
    for notice in corrections:
        inputs = set(notice['sources'])
        for pair in raw:
            key = pair['key']
            if pair['zone'] == notice['zone'] and active[key] in inputs:
                active[key] = notice['merged']
    return active


def group_rows(pairs, active):
    groups = {}
    for pair in pairs:
        key = pair['zone'], active[pair['key']]
        item = groups.setdefault(key, {'zone': key[0], 'trigger': key[1], 'members': [],
                                       'scanners': set(), 'expected': 0})
        item['members'].append(pair['key'])
        item['scanners'].add(pair['scanner'])
        item['expected'] += pair['expected']
    return [groups[key] | {'scanners': sorted(groups[key]['scanners'])} for key in sorted(groups)]


def movements(before, after):
    old = {key: item['trigger'] for item in before for key in item['members']}
    changes = []
    for group in after:
        labels = sorted({old[key] for key in group['members']})
        if labels == [group['trigger']]:
            continue
        changes.append({
            'active': group['trigger'],
            'predecessors': labels,
            'members': group['members'],
            'samples_moved': sum(old[key] != group['trigger'] for key in group['members']),
        })
    return changes
