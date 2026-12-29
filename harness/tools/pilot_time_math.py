"""Exact descriptive time unfulfilled inside an assigned follow-up window.

The native endpoint classifier owns source validation and evidence sufficiency.
Unidentified endpoints retain the entire duration range, not a partial estimate.
"""

from fractions import Fraction

from aau_harness.pilot_window_analysis import classify


def duration(start_s, due_s, cutoff_s, row):
    """Count unfulfilled seconds on [start, due), preserving the inclusive endpoint."""
    result = classify(start_s, due_s, cutoff_s, row)
    if result['outcome'] == 'missing':
        return {**result, 'lower_s': 0, 'upper_s': due_s - start_s, 'reopenings': None}
    total, previous, reopenings = 0, start_s, 0
    unfulfilled = True
    for event in row['events']:
        when, kind = event['occurred_s'], event['kind']
        if kind not in ('fulfilled', 'reopened') or when > due_s:
            continue
        if unfulfilled:
            total += when - previous
        unfulfilled = kind == 'reopened'
        reopenings += int(unfulfilled)
        previous = when
    if unfulfilled:
        total += due_s - previous
    return {**result, 'lower_s': total, 'upper_s': total, 'reopenings': reopenings}


def _fraction(value):
    return {'numerator': value.numerator, 'denominator': value.denominator}


def summarize(groups):
    """Average all assigned durations; rows are trusted outputs of duration().

    Minimal shape/arithmetic guards do not revalidate the underlying timeline.
    Missingness bounds are not confidence intervals or causal-effect estimates.
    """
    if type(groups) is not dict or set(groups) != {'candidate', 'comparator'}:
        raise ValueError('pilot_time_math_invalid_groups')
    arms, means = {}, {}
    for arm in ('candidate', 'comparator'):
        rows = groups[arm]
        if type(rows) is not list or not rows:
            raise ValueError('pilot_time_math_empty_or_invalid_arm')
        for row in rows:
            if (type(row) is not dict or row.get('outcome') not in ('success', 'failure', 'missing')
                    or type(row.get('lower_s')) is not int or type(row.get('upper_s')) is not int
                    or not 0 <= row['lower_s'] <= row['upper_s']):
                raise ValueError('pilot_time_math_invalid_duration')
        assigned = len(rows)
        lower, upper = sum(row['lower_s'] for row in rows), sum(row['upper_s'] for row in rows)
        means[arm] = Fraction(lower, assigned), Fraction(upper, assigned)
        arms[arm] = {'assigned': assigned, 'unknown': sum(row['outcome'] == 'missing' for row in rows),
                     'lower_total_s': lower, 'upper_total_s': upper,
                     'mean_lower_s': _fraction(means[arm][0]), 'mean_upper_s': _fraction(means[arm][1])}
    lower, upper = means['candidate'][0] - means['comparator'][1], means['candidate'][1] - means['comparator'][0]
    direction = ('shorter' if upper < 0 else 'longer' if lower > 0 else
                 'equal' if lower == upper == 0 else 'uncertain')
    return {'arms': arms, 'contrast': {'lower_s': _fraction(lower), 'upper_s': _fraction(upper),
                                     'direction': direction}}
