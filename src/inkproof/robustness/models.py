"""Leave-one-capture-source-out robustness of the board missing-rate gap.

The diagnostic answers one question: does the control-minus-candidate
missing-character rate keep the same direction and the required margin when
each *whole* active capture source is excluded in turn?  Every rate uses the
sum of readable characters (``expected``) of the pairs that remain after the
exclusion as its denominator, so the denominator moves with every witness.
"""

from fractions import Fraction

from ..evidence.models import fraction_wire
from ..wire import ensure, tag

GATE = Fraction(1, 8)
GATE_WIRE = {'numerator': GATE.numerator, 'denominator': GATE.denominator}

#: Operation/order token that opts an archive order into this diagnostic.
GATE_EXCLUSION = 'exclusion'
GATE_ALIASES = {
    'exclusion': GATE_EXCLUSION,
    'robustness': GATE_EXCLUSION,
    'source-exclusion': GATE_EXCLUSION,
    'leave-one-source-out': GATE_EXCLUSION,
}

#: At least two active sources are needed so every exclusion leaves a
#: non-empty remaining paired set with a positive denominator.
MIN_SOURCES = 2

DIRECTION_TRIAL = 'trial'
DIRECTION_CONTROL = 'control'

REASON_INSUFFICIENT_SOURCES = 'insufficient-sources'
REASON_THRESHOLD_CROSSED = 'threshold-crossed'
REASON_DIRECTION_UNSTABLE = 'direction-unstable'
REASON_MARGIN_NOT_MET = 'margin-below-threshold'

RULE_TEXT = (
    'For every exclusion of one entire active capture source, '
    'r_control - r_trial must be >= 1/8 (the candidate board misses at least '
    '1/8 fewer characters) or every such difference must be <= -1/8 '
    '(the control board misses at least 1/8 fewer).  Equality passes.'
)


def parse_gate(value):
    """Validate an optional evidence-gate token; ``None`` keeps manual archiving."""
    if value is None:
        return None
    ensure(isinstance(value, str), 'evidence gate must be a string')
    token = tag(value, 'evidence gate')
    ensure(token in GATE_ALIASES, 'unknown evidence gate; use "exclusion"', 400)
    return GATE_ALIASES[token]


def totals(pairs):
    """Sum missing counts and readable characters for a paired subset."""
    expected = control = trial = 0
    for row in pairs:
        expected += row['expected']
        control += row['control_missing']
        trial += row['trial_missing']
    rate_diff = Fraction(control - trial, expected) if expected else None
    return {
        'pairs': len(pairs),
        'expected': expected,
        'control_missing': control,
        'trial_missing': trial,
        'observed_delta': control - trial,
        'rate_diff': rate_diff,
    }


def rate_wire(numerator, denominator):
    return fraction_wire(numerator, denominator) if denominator else None


def totals_wire(total):
    """JSON-safe view of :func:`totals` with exact fraction wires."""
    result = {key: value for key, value in total.items() if key != 'rate_diff'}
    result['control_rate'] = rate_wire(total['control_missing'], total['expected'])
    result['trial_rate'] = rate_wire(total['trial_missing'], total['expected'])
    result['rate_diff'] = (
        fraction_wire(total['rate_diff'].numerator, total['rate_diff'].denominator)
        if total['rate_diff'] is not None else None
    )
    return result


def witness_for(group, remaining):
    """A re-checkable exclusion witness: source identity plus recomputed sums."""
    diff = remaining['rate_diff']
    return {
        'source': group['trigger'],
        'zone': group['zone'],
        'members': sorted(group['members']),
        'scanners': sorted(group.get('scanners', ())),
        'excluded_pairs': len(group['members']),
        'excluded_expected': group.get('expected', 0),
        'remaining_pairs': remaining['pairs'],
        'remaining_expected': remaining['expected'],
        'control_missing': remaining['control_missing'],
        'trial_missing': remaining['trial_missing'],
        'observed_delta': remaining['observed_delta'],
        'control_rate': rate_wire(remaining['control_missing'], remaining['expected']),
        'trial_rate': rate_wire(remaining['trial_missing'], remaining['expected']),
        'rate_diff': (
            fraction_wire(diff.numerator, diff.denominator) if diff is not None else None
        ),
        'formula': 'rate_diff = (sum(control_missing) - sum(trial_missing)) / sum(expected) over remaining pairs',
    }


def certified_verdict(direction):
    return {
        'certified': True,
        'status': 'certified',
        'direction': direction,
        'required_margin': GATE_WIRE,
        'reasons': [],
        'rule': RULE_TEXT,
    }


def insufficient_verdict(reasons):
    return {
        'certified': False,
        'status': 'insufficient-evidence',
        'direction': None,
        'required_margin': GATE_WIRE,
        'reasons': reasons,
        'rule': RULE_TEXT,
    }


def decide(fractions, enough, gate=GATE):
    """Apply the all-exclusions / same-board / 1/8 rule with exact fractions."""
    if not enough:
        return insufficient_verdict([REASON_INSUFFICIENT_SOURCES])
    trial_holds = all(value >= gate for value in fractions)
    control_holds = all(value <= -gate for value in fractions)
    if trial_holds:
        return certified_verdict(DIRECTION_TRIAL)
    if control_holds:
        return certified_verdict(DIRECTION_CONTROL)

    reasons = []
    signs = {('positive' if value > 0 else 'negative' if value < 0 else 'zero')
             for value in fractions}
    if 'positive' in signs and 'negative' in signs:
        reasons.append(REASON_DIRECTION_UNSTABLE)

    crosses_positive = any(value >= gate for value in fractions) and \
        any(value < gate for value in fractions)
    crosses_negative = any(value <= -gate for value in fractions) and \
        any(value > -gate for value in fractions)
    if crosses_positive or crosses_negative:
        reasons.append(REASON_THRESHOLD_CROSSED)
    if not reasons:
        reasons.append(REASON_MARGIN_NOT_MET)
    return insufficient_verdict(reasons)


def bound_block(value, records, all_records):
    matching = [record for record in all_records
                if record['remaining']['rate_diff'] == value]
    primary = matching[0]
    return {
        'rate_diff': fraction_wire(value.numerator, value.denominator),
        'source': primary['group']['trigger'],
        'witness': witness_for(primary['group'], primary['remaining']),
        'sources': [record['group']['trigger'] for record in matching],
        'witnesses': [witness_for(record['group'], record['remaining'])
                      for record in matching],
    }


def evaluate(pairs, groups, gate=GATE):
    """Build the full JSON-safe exclusion report for one zone's lineage."""
    original = totals(pairs)
    records = []
    for group in groups:
        member_keys = set(group['members'])
        remaining = totals([row for row in pairs if row['key'] not in member_keys])
        records.append({'group': group, 'remaining': remaining})

    enough = (
        len(groups) >= MIN_SOURCES
        and all(record['remaining']['rate_diff'] is not None for record in records)
    )
    fractions = [record['remaining']['rate_diff'] for record in records]
    verdict = decide(fractions, enough, gate)

    exclusions = []
    for record in records:
        group, remaining = record['group'], record['remaining']
        witness = witness_for(group, remaining)
        diff = remaining['rate_diff']
        exclusions.append({
            'source': group['trigger'],
            'zone': group['zone'],
            'members': sorted(group['members']),
            'scanners': sorted(group.get('scanners', ())),
            'excluded_pairs': len(group['members']),
            'excluded_expected': group.get('expected', 0),
            **{key: witness[key] for key in (
                'remaining_pairs', 'remaining_expected', 'control_missing',
                'trial_missing', 'observed_delta', 'control_rate', 'trial_rate',
                'rate_diff')},
            'gate_side': (
                DIRECTION_TRIAL if diff is not None and diff >= gate
                else DIRECTION_CONTROL if diff is not None and diff <= -gate
                else None
            ),
            'witness': witness,
        })

    report = {
        'gate': GATE_EXCLUSION,
        'threshold': GATE_WIRE,
        'source_count': len(groups),
        'sources': [group['trigger'] for group in groups],
        'original': totals_wire(original),
        'exclusions': exclusions,
        'interval': None,
        'bounds': None,
        'verdict': verdict,
    }
    if enough:
        lower_value = min(fractions)
        upper_value = max(fractions)
        report['interval'] = {
            'lower': fraction_wire(lower_value.numerator, lower_value.denominator),
            'upper': fraction_wire(upper_value.numerator, upper_value.denominator),
        }
        report['bounds'] = {
            'lower': bound_block(lower_value, records[0], records),
            'upper': bound_block(upper_value, records[0], records),
        }
    return report


def compact_hold(report):
    """Small evidence blocker payload for order/resume responses."""
    return {
        'zone': report['zone'],
        'edition': report['edition'],
        'latest': report['latest'],
        'lineage': report['lineage'],
        'certified': report['verdict']['certified'],
        'direction': report['verdict']['direction'],
        'status': report['verdict']['status'],
        'reasons': report['verdict']['reasons'],
        'threshold': report['threshold'],
        'interval': report['interval'],
        'lower_bound': report['bounds']['lower'] if report['bounds'] else None,
        'upper_bound': report['bounds']['upper'] if report['bounds'] else None,
    }
