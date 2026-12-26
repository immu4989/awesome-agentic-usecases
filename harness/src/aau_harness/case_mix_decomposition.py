"""Exact descriptive decomposition of two completely classified recorded cohorts.

The caller supplies verified native case-mix cells, not overlapping group scopes.
Shares and success rates are reconstructed from integer counts; display floats
and receiver-chosen standardization weights never enter the calculation.
"""

from fractions import Fraction


METHOD = 'symmetric_midpoint'
ARMS = ('baseline', 'candidate')
COUNTS = ('cases', 'successes', 'failures', 'unknown', 'possible_additional_cases', 'complete_cases')
COVERAGE = {'coverage_met', 'coverage_not_met', 'coverage_not_verified', 'excluded'}


def _fail(reason):
    raise ValueError('case_mix_decomposition_' + reason)


def _quantity(value):
    return {'numerator': value.numerator, 'denominator': value.denominator, 'value': float(value)}


def decompose(cells):
    """Return symmetric within-cell and composition contributions, or withhold both.

This is an accounting identity, not causal attribution or independent-sample
inference. Cohorts may share cases. A known failure stays known even when some
measurements are absent; native coverage must independently meet its floor.
"""
    if not isinstance(cells, list) or len(cells) > 200:
        _fail('invalid_cells')
    reasons = []
    seen = set()
    dimensions = None
    totals = {arm: 0 for arm in ARMS}
    for row in cells:
        if not isinstance(row, dict) or not {'coordinates', *ARMS} <= row.keys():
            _fail('invalid_cell')
        coordinates = row['coordinates']
        if (not isinstance(coordinates, dict) or not 1 <= len(coordinates) <= 5
                or any(not isinstance(value, str) or not value.strip() or len(value) > 80
                       for pair in coordinates.items() for value in pair)):
            _fail('invalid_coordinates')
        key = tuple(sorted(coordinates.items()))
        names = tuple(sorted(coordinates))
        if key in seen or dimensions is not None and names != dimensions:
            _fail('duplicate_or_incompatible_coordinates')
        seen.add(key)
        dimensions = names
        for arm in ARMS:
            detail = row[arm]
            if (not isinstance(detail, dict) or not {*COUNTS, 'coverage'} <= detail.keys()
                    or any(type(detail[name]) is not int or not 0 <= detail[name] <= 500 for name in COUNTS)
                    or not isinstance(detail['coverage'], str) or detail['coverage'] not in COVERAGE):
                _fail('invalid_counts_or_coverage')
            count = detail['cases']
            if (detail['successes'] + detail['failures'] + detail['unknown'] != count
                    or detail['complete_cases'] > count):
                _fail('inconsistent_counts')
            totals[arm] += count
            if not count:
                reasons.append(arm + '_empty_cell')
            if detail['possible_additional_cases']:
                reasons.append(arm + '_uncertain_classification')
            if detail['coverage'] != 'coverage_met':
                reasons.append(arm + '_coverage_not_met')
            if detail['unknown']:
                reasons.append(arm + '_unknown_outcomes')
    if any(total > 500 for total in totals.values()):
        _fail('cohort_exceeds_native_case_limit')
    if not cells:
        reasons.append('no_cells')
    result = {'method': METHOD, 'status': 'withheld' if reasons else 'computed',
              'reasons': list(dict.fromkeys(reasons)), 'within_cell': None, 'composition': None,
              'raw_change': None, 'cells': []}
    if reasons:
        return result

    within_total, composition_total, change_total = Fraction(0), Fraction(0), Fraction(0)
    for row in cells:
        before, after = row['baseline'], row['candidate']
        p0, p1 = Fraction(before['cases'], totals['baseline']), Fraction(after['cases'], totals['candidate'])
        r0, r1 = Fraction(before['successes'], before['cases']), Fraction(after['successes'], after['cases'])
        within = (p0 + p1) * (r1 - r0) / 2
        composition = (r0 + r1) * (p1 - p0) / 2
        change = p1 * r1 - p0 * r0
        if within + composition != change:
            _fail('cell_identity_mismatch')
        within_total += within
        composition_total += composition
        change_total += change
        result['cells'].append({'coordinates': dict(row['coordinates']), 'within_cell': _quantity(within),
                                'composition': _quantity(composition), 'raw_change': _quantity(change)})
    raw_change = (Fraction(sum(row['candidate']['successes'] for row in cells), totals['candidate'])
                  - Fraction(sum(row['baseline']['successes'] for row in cells), totals['baseline']))
    if within_total + composition_total != change_total or change_total != raw_change:
        _fail('aggregate_identity_mismatch')
    result.update(within_cell=_quantity(within_total), composition=_quantity(composition_total),
                  raw_change=_quantity(raw_change))
    return result
