"""Exact sensitivity of a strict candidate lead to hypothetical binary outcomes.

Only consume trusted aggregates from pilot_strata_math.compare. A favorable
completion is a candidate success or a comparator failure. This describes
possible completions, not their probabilities or the value of a particular case.
"""

from fractions import Fraction


def _fraction(value):
    return {'numerator': value.numerator, 'denominator': value.denominator}


def _first_lead(value, blocks):
    """First strict crossing in a sequence of constant positive increments."""
    if value > 0:
        return 0
    used = 0
    for gain, count in blocks:
        if value + count * gain > 0:
            # One beyond the last nonpositive result, including an exact tie.
            return used + (-value) // gain + 1
        value += count * gain
        used += count
    return None


def _bound(value, blocks, favorable):
    for gain, count in blocks:
        take = min(count, favorable)
        value += take * gain
        favorable -= take
        if not favorable:
            break
    return _fraction(value)


def _metric(groups, unknown, contrast):
    baseline, capacity = Fraction(0), {}
    for weight, arms in groups:
        for arm, cell in arms.items():
            gain = weight / cell['assigned']
            if arm == 'candidate':
                baseline += gain * cell['successes']
            else:
                baseline -= gain * (cell['successes'] + cell['missing'])
            if cell['missing']:
                capacity[gain] = capacity.get(gain, 0) + cell['missing']

    # Exchanging a smaller gain for a larger one can only raise the result.
    # Filling the cheapest or costliest cells first therefore attains each bound.
    cheapest = sorted(capacity.items())
    costliest = cheapest[::-1]
    if (sum(capacity.values()) != unknown or _fraction(baseline) != contrast['lower']
            or _bound(baseline, cheapest, unknown) != contrast['upper']):
        raise ValueError('pilot_brief_sensitivity_bounds_mismatch')
    possible = _first_lead(baseline, costliest)
    guaranteed = _first_lead(baseline, cheapest)
    counts = set(range(unknown + 1)) if unknown <= 10 else {0, unknown}
    for crossing in (possible, guaranteed):
        if crossing is not None and crossing > 0:
            counts.update((crossing - 1, crossing))
    checkpoints = [{'favorable': k, 'lower': _bound(baseline, cheapest, k),
                    'upper': _bound(baseline, costliest, k)} for k in sorted(counts)]
    return {'possible_at': possible, 'guaranteed_at': guaranteed, 'checkpoints': checkpoints}


def thresholds(workload):
    """Compare the original arms and, only with full overlap, the pooled mix."""
    overall = workload['overall']
    unknown = sum(cell['missing'] for cell in overall['arms'].values())
    original = _metric([(Fraction(1), overall['arms'])], unknown, overall['contrast'])
    common = None
    if workload['standardized'] is not None:
        groups = ((Fraction(**g['weight']), g['arms']) for g in workload['groups'])
        common = _metric(groups, unknown, workload['standardized'])
    return {'unknown': unknown, 'original': original, 'common_mix': common}
