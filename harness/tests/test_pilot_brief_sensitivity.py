"""Check the optimized pilot thresholds by resolving each unknown record both ways."""
import sys
from fractions import Fraction
from itertools import product
from pathlib import Path
from runpy import run_path

import pytest

TOOLS = Path(__file__).resolve().parents[1] / 'tools'
pytestmark = pytest.mark.skipif(sys.version_info < (3, 11) or not (TOOLS / 'pilot_brief.py').is_file(),
                                reason='standalone pilot brief requires a Python 3.11+ checkout')


@pytest.fixture(scope='module')
def review():
    compare = run_path(str(TOOLS / 'pilot_strata_math.py'))['compare']
    thresholds = run_path(str(TOOLS / 'pilot_brief_sensitivity.py'))['thresholds']

    def run(groups):
        assignments, observations, strata = {}, {}, {}
        for index, group in enumerate(groups):
            for arm, rows in zip(('candidate', 'comparator'), group):
                for value in rows:
                    unit = str(len(assignments))
                    assignments[unit] = arm
                    strata[unit] = f'group{index}'
                    if value != '.':  # Omitted entirely, not an explicit missing row.
                        outcome = {'1': 'success', '0': 'failure', '?': 'missing'}[value]
                        observations[unit] = {'received': 'unknown', 'outcome': outcome}
        return thresholds(compare(assignments, observations, strata))

    return run


def ratio(value):
    return {'numerator': value.numerator, 'denominator': value.denominator}


def summarize(values):
    possible = next((k for k, scores in enumerate(values) if max(scores) > 0), None)
    guaranteed = next((k for k, scores in enumerate(values) if min(scores) > 0), None)
    points = {0, len(values) - 1}
    if len(values) <= 11:
        points.update(range(len(values)))
    for k in (possible, guaranteed):
        if k is not None:
            points.update((max(0, k - 1), k))
    return {'possible_at': possible, 'guaranteed_at': guaranteed,
            'checkpoints': [{'favorable': k, 'lower': ratio(min(values[k])), 'upper': ratio(max(values[k]))}
                            for k in sorted(points)]}


def exhaustive(groups):
    # Recount complete binary histories directly. Never use production bounds or marginal gains.
    def difference(candidate, comparator):
        return Fraction(candidate.count('1'), len(candidate)) - Fraction(comparator.count('1'), len(comparator))

    size = sum(len(rows) for group in groups for rows in group)
    unknown = sum(v in '?.' for group in groups for rows in group for v in rows)
    original = [[] for _ in range(unknown + 1)]
    common = [[] for _ in range(unknown + 1)] if all(a and b for a, b in groups) else None
    for outcomes in product('01', repeat=unknown):
        fill = iter(outcomes)
        k, complete = 0, []
        for group in groups:
            pair = []
            for rows, favorable in zip(group, '10'):
                resolved = ''.join(next(fill) if v in '?.' else v for v in rows)
                k += resolved.count(favorable) - rows.count(favorable)
                pair.append(resolved)
            complete.append(pair)
        original[k].append(difference(*(''.join(arm) for arm in zip(*complete))))
        if common is not None:
            common[k].append(sum((len(a) + len(b)) * difference(a, b) for a, b in complete) / size)
    return {'unknown': unknown, 'original': summarize(original),
            'common_mix': None if common is None else summarize(common)}


@pytest.mark.parametrize('groups', [
    [('1', '0')], [('10', '1010')], [('0', '1')],     # No missing data: win, tie, loss.
    [('?', '1')], [('0', '.')],                       # Even the best completion is a tie.
    [('100', '1.??')], [('1??', '1000')],             # Only one arm is incomplete.
    [('1.?0', '0'), ('?', '.1000'), ('01', '1?')],   # Different denominators and pooled weights.
    [('??', '0'), ('1', '')], [('', '?.'), ('01', '1')],
    [('?.???', '...??')],                             # All 11 checkpoints at ten unknowns.
    [('?????0', '.'), ('?', '.???1')],                # Sparse, distinct thresholds above ten.
], ids=['win', 'tie', 'loss', 'candidate-tie', 'comparator-tie', 'comparator-only',
        'candidate-only', 'both-imbalanced', 'no-comparator', 'no-candidate', 'ten', 'eleven'])
def test_exact_extrema_and_first_strict_wins_for_every_placement(review, groups):
    assert review(groups) == exhaustive(groups)


def test_full_assignment_limit_keeps_only_boundary_points(review):
    # Equal arms in all twenty groups: exactly 5,000 favorable records is a tie, not a win.
    result = review([('?' * 250, '.' * 250)] * 20)
    metric = {'possible_at': 5001, 'guaranteed_at': 5001,
              'checkpoints': [{'favorable': k, 'lower': ratio(value), 'upper': ratio(value)}
                              for k, value in [(0, -1), (5000, 0), (5001, Fraction(1, 5000)), (10000, 1)]]}
    assert result == {'unknown': 10000, 'original': metric, 'common_mix': metric}
