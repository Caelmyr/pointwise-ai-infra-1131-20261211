"""Paired observations and a supervisor's attestable report."""

from dataclasses import dataclass
from fractions import Fraction

from ..wire import ensure, fields, tag, text


@dataclass(frozen=True)
class Decision:
    case: str
    zone: str
    audit: str
    supervisor: str
    state: str
    note: str

    @classmethod
    def parse(cls, packet):
        fields(packet, ('case', 'zone', 'audit', 'supervisor', 'state', 'note'))
        state = tag(packet['state'], 'state')
        ensure(state in ('approved', 'held'), 'invalid manual finding')
        return cls(tag(packet['case'], 'case'), tag(packet['zone'], 'zone'),
                   tag(packet['audit'], 'audit'), tag(packet['supervisor'], 'supervisor'),
                   state, text(packet['note'], 'note', 240))

    def public(self):
        return {'zone': self.zone, 'audit': self.audit, 'supervisor': self.supervisor,
                'state': self.state, 'note': self.note}


def fraction_wire(numerator, denominator):
    value = Fraction(numerator, denominator) if denominator else Fraction(0)
    return {'numerator': value.numerator, 'denominator': value.denominator}


def paired_counts(pairs):
    positive = zero = negative = 0
    control = trial = expected = 0
    loss = 0
    for row in pairs:
        a, b = row['control_missing'], row['trial_missing']
        control += a
        trial += b
        expected += row['expected']
        loss += abs(a - b)
        positive += a > b
        zero += a == b
        negative += a < b
    return {
        'pairs': len(pairs), 'expected': expected,
        'control_missing': control, 'trial_missing': trial,
        'observed_delta': control - trial, 'absolute_delta': loss,
        'control_rate': fraction_wire(control, expected),
        'trial_rate': fraction_wire(trial, expected),
        'pair_signs': {'positive': positive, 'tied': zero, 'negative': negative},
    }


def partition_summary(pairs, axis):
    groups = {}
    for pair in pairs:
        groups.setdefault(pair[axis], []).append(pair)
    result = []
    for label in sorted(groups):
        counts = paired_counts(groups[label])
        result.append({
            'label': label,
            'pairs': counts['pairs'],
            'observed_delta': counts['observed_delta'],
            'expected': counts['expected'],
            'pair_signs': counts['pair_signs'],
        })
    return result
