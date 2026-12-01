"""Exact finite-census what-if ranges; never resolve labels or estimate population uncertainty."""


METRICS = ('false_passes', 'false_failures', 'reference_failures_without_grader_decision',
           'reference_passes_without_grader_decision')
BOUNDARY = (
    'Conditional reference-resolution sensitivity, not confidence intervals, probabilities, truth, '
    'or measured future outcomes. Each disputed/unreviewed reference may independently resolve to '
    'pass or fail; already decided references and all grader judgments are held fixed. Abstentions '
    'and missing judgments stay undecided. Each count range is separately attainable under those '
    'assumptions; endpoints across different metrics or overlapping scopes need not be jointly '
    'attainable. No labels are assigned or rewritten. Actual adjudication may remain unresolved '
    'or revise existing labels, outside this analysis. Paired changes use the SAME hypothetical '
    'reference for both graders on each item, never differences of unrelated marginal extremes. '
    'No net winner, risk acceptance, population inference, or approval follows.'
)


def _counts(reference, grader):
    if reference not in ('pass', 'fail') or grader not in ('pass', 'fail', 'abstain', 'missing'):
        raise ValueError('sensitivity requires binary resolved references and closed grader states')
    undecided = grader in ('abstain', 'missing')
    return (int(reference == 'fail' and grader == 'pass'), int(reference == 'pass' and grader == 'fail'),
            int(reference == 'fail' and undecided), int(reference == 'pass' and undecided))


def resolution_ranges(rows, *, paired=False):
    """Sum per-item extrema: additive counts, with one shared label per item in paired mode."""
    limits = {key: {'minimum': 0, 'maximum': 0} for key in METRICS}
    unresolved = {'disputed': 0, 'unreviewed': 0}
    for row in rows:
        ref = row['reference']
        if ref in unresolved:
            unresolved[ref] += 1
            options = ('pass', 'fail')
        elif ref in ('pass', 'fail'):
            options = (ref,)
        else:
            raise ValueError('sensitivity reference state invalid')
        possibilities = []
        for label in options:
            if paired:
                baseline, candidate = _counts(label, row['baseline']), _counts(label, row['candidate'])
                possibilities.append(tuple(c - b for b, c in zip(baseline, candidate)))
            else:
                possibilities.append(_counts(label, row['grader']))
        for index, metric in enumerate(METRICS):
            limits[metric]['minimum'] += min(p[index] for p in possibilities)
            limits[metric]['maximum'] += max(p[index] for p in possibilities)
    return {'method_version': 'aau-reference-resolution-sensitivity/1.0',
            'quantity': 'candidate_minus_baseline_counts' if paired else 'grader_counts',
            'planned_pairs': len(rows), 'unresolved_references': unresolved, 'count_ranges': limits,
            'boundary': BOUNDARY}
