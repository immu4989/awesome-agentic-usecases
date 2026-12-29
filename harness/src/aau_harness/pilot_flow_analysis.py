"""Exact descriptive outcome bounds retaining every originally assigned pilot unit.

Missing outcomes can take either binary value. The resulting ranges express
missing-data uncertainty, not sampling uncertainty, causal effects or probabilities.
Receipt never changes assignment or imputes an outcome. Private unit IDs are used
only to join the supplied records and are never included in the returned aggregate.
"""

from fractions import Fraction
import re


ARMS = ('candidate', 'comparator')
RECEIVED = (*ARMS, 'none', 'unknown')
OUTCOMES = ('success', 'failure', 'missing')
MAX_UNITS = 10_000


def _require(condition):
    if not condition:
        raise ValueError('pilot_flow_analysis_invalid_input')


def _fraction(value):
    if value is None:
        return None
    return {'numerator': value.numerator, 'denominator': value.denominator}


def analyze(assignments, observations):
    """Describe assigned-arm outcomes, preserving omitted and explicitly missing rows.

    ``observed`` counts known binary outcomes, not received interventions or ledger
    rows. ``missing`` includes both explicitly missing outcomes and omitted rows.
    Recorded receipt ``unknown`` and an unrecorded receipt remain distinct. A
    strictly positive/negative contrast range determines increase/decrease; a
    range touching zero is uncertain unless it is exactly zero on both ends.
    """
    _require(type(assignments) is dict and 1 <= len(assignments) <= MAX_UNITS
             and type(observations) is dict and len(observations) <= len(assignments))
    for unit, arm in assignments.items():
        _require(isinstance(unit, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', unit)
                 and isinstance(arm, str) and arm in ARMS)
    _require(set(assignments.values()) == set(ARMS))
    for unit, row in observations.items():
        _require(isinstance(unit, str) and unit in assignments and type(row) is dict
                 and set(row) == {'received', 'outcome'}
                 and isinstance(row['received'], str) and row['received'] in RECEIVED
                 and isinstance(row['outcome'], str) and row['outcome'] in OUTCOMES)

    arms = {arm: {'assigned': 0, 'observed': 0, 'successes': 0, 'failures': 0,
                  'missing': 0, 'omitted_rows': 0, 'explicit_missing': 0,
                  'received': {receipt: 0 for receipt in (*RECEIVED, 'unrecorded')}}
            for arm in ARMS}
    for unit, arm in assignments.items():
        counts = arms[arm]
        counts['assigned'] += 1
        if unit not in observations:
            counts['omitted_rows'] += 1
            counts['missing'] += 1
            counts['received']['unrecorded'] += 1
            continue
        row = observations[unit]
        counts['received'][row['received']] += 1
        if row['outcome'] == 'missing':
            counts['explicit_missing'] += 1
            counts['missing'] += 1
        else:
            counts['observed'] += 1
            counts['successes' if row['outcome'] == 'success' else 'failures'] += 1

    rates, lower, upper = {}, {}, {}
    for arm, counts in arms.items():
        successes, missing, assigned = counts['successes'], counts['missing'], counts['assigned']
        rates[arm] = Fraction(successes, counts['observed']) if counts['observed'] else None
        lower[arm], upper[arm] = Fraction(successes, assigned), Fraction(successes + missing, assigned)
        counts.update(observed_rate=_fraction(rates[arm]), lower=_fraction(lower[arm]), upper=_fraction(upper[arm]))
    low, high = lower['candidate'] - upper['comparator'], upper['candidate'] - lower['comparator']
    observed = rates['candidate'] - rates['comparator'] if all(rate is not None for rate in rates.values()) else None
    direction = ('increase' if low > 0 else 'decrease' if high < 0 else
                 'unchanged' if low == high == 0 else 'uncertain')
    return {'arms': arms, 'contrast': {'lower': _fraction(low), 'upper': _fraction(high),
                                     'observed_difference': _fraction(observed), 'direction': direction}}
