"""Exact descriptive comparison at the original pooled assigned-cohort mixture.

Unknown outcomes retain their full binary bounds. A group without both assigned
arms cannot supply a contrast; its weight is never dropped or redistributed.
"""

from fractions import Fraction
import re

from aau_harness.pilot_flow_analysis import analyze


def _fraction(value):
    return {'numerator': value.numerator, 'denominator': value.denominator}


def _contrast(lower, upper):
    direction = ('increase' if lower > 0 else 'decrease' if upper < 0 else
                 'unchanged' if lower == upper == 0 else 'uncertain')
    return {'lower': _fraction(lower), 'upper': _fraction(upper), 'direction': direction}


def compare(assignments, observations, strata):
    """Keep every assigned unit and weight, with no population or causal inference."""
    overall = analyze(assignments, observations)
    if (type(strata) is not dict or strata.keys() != assignments.keys()
            or any(type(name) is not str or re.fullmatch(r'[a-z][a-z0-9_-]{0,31}', name) is None
                   for name in strata.values())):
        raise ValueError('pilot_strata_math_invalid_input')
    names = sorted(set(strata.values()))
    if not 1 <= len(names) <= 20:
        raise ValueError('pilot_strata_math_invalid_input')
    grouped = {name: {arm: {'assigned': 0, 'successes': 0, 'failures': 0, 'missing': 0}
                      for arm in ('candidate', 'comparator')} for name in names}
    for unit, arm in assignments.items():
        counts = grouped[strata[unit]][arm]
        counts['assigned'] += 1
        outcome = observations[unit]['outcome'] if unit in observations else 'missing'
        counts[{'success': 'successes', 'failure': 'failures', 'missing': 'missing'}[outcome]] += 1

    groups, unsupported = [], []
    total_lower, total_upper = Fraction(0), Fraction(0)
    for name in names:
        arms = grouped[name]
        assigned = sum(arm['assigned'] for arm in arms.values())
        weight = Fraction(assigned, len(assignments))
        bounds = {}
        for arm, counts in arms.items():
            if counts['assigned']:
                lower = Fraction(counts['successes'], counts['assigned'])
                upper = Fraction(counts['successes'] + counts['missing'], counts['assigned'])
                bounds[arm] = (lower, upper)
                counts.update(lower=_fraction(lower), upper=_fraction(upper))
            else:
                counts.update(lower=None, upper=None)
        contrast = None
        if len(bounds) != 2:
            unsupported.append(name)
        else:
            lower = bounds['candidate'][0] - bounds['comparator'][1]
            upper = bounds['candidate'][1] - bounds['comparator'][0]
            contrast = _contrast(lower, upper)
            total_lower += weight * lower
            total_upper += weight * upper
        groups.append({'name': name, 'assigned': assigned, 'weight': _fraction(weight),
                       'arms': arms, 'contrast': contrast})
    standardized = None if unsupported else _contrast(total_lower, total_upper)
    reversal = standardized is not None and (overall['contrast']['direction'], standardized['direction']) in (
        ('increase', 'decrease'), ('decrease', 'increase'))
    return {'overall': overall, 'groups': groups, 'standardized': standardized,
            'unsupported_groups': unsupported, 'reversal': reversal}
