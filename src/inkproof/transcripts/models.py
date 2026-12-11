"""Fixed observations from paired label board transcriptions."""

from dataclasses import asdict, dataclass

from ..wire import count, digest, ensure, fields, tag


@dataclass(frozen=True)
class Pair:
    key: str
    zone: str
    trigger: str
    expected: int
    control_missing: int
    trial_missing: int

    @classmethod
    def parse(cls, packet):
        fields(packet, ('key', 'zone', 'trigger', 'expected', 'control_missing', 'trial_missing'))
        expected = count(packet['expected'], 'expected', 1, 512)
        return cls(
            tag(packet['key'], 'pair key'),
            tag(packet['zone'], 'zone'),
            tag(packet['trigger'], 'trigger'),
            expected,
            count(packet['control_missing'], 'control_missing', 0, expected),
            count(packet['trial_missing'], 'trial_missing', 0, expected),
        )

    def public(self):
        return asdict(self)


@dataclass(frozen=True)
class Upload:
    case: str
    batch: str
    scanner: str
    pairs: tuple[Pair, ...]

    @classmethod
    def parse(cls, packet):
        fields(packet, ('case', 'batch', 'scanner', 'pairs'))
        case = tag(packet['case'], 'case')
        batch = tag(packet['batch'], 'batch')
        scanner = tag(packet['scanner'], 'scanner')
        rows = packet['pairs']
        ensure(isinstance(rows, list) and 1 <= len(rows) <= 100, 'upload needs 1..100 pairs')
        pairs = tuple(sorted((Pair.parse(row) for row in rows), key=lambda row: row.key))
        ensure(len({row.key for row in pairs}) == len(rows), 'duplicate pair key in upload')
        return cls(case, batch, scanner, pairs)

    def proof(self):
        return digest({'scanner': self.scanner, 'pairs': [row.public() for row in self.pairs]})


def rollup(pairs):
    result = {'pairs': 0, 'expected': 0, 'control_missing': 0, 'trial_missing': 0}
    for row in pairs:
        result['pairs'] += 1
        for key in ('expected', 'control_missing', 'trial_missing'):
            result[key] += row[key]
    return result


def paired_rows(rows, first, last):
    observed = []
    for row in rows:
        if not first <= row['expected'] <= last:
            continue
        item = {
            'key': row['key'], 'zone': row['zone'], 'trigger': row['trigger'],
            'expected': row['expected'],
            'control_missing': row['control_missing'], 'trial_missing': row['trial_missing'],
            'delta': row['control_missing'] - row['trial_missing'],
        }
        observed.append(item)
    return observed
