"""Score a fixed twenty-case synthetic exercise without replacing first attempts.

This dependency-free evaluator accepts only opaque case identifiers and closed
judgment labels. It does not collect participant identities, timings or free text.
"""


ANSWERS = ('supported', 'contradicted', 'insufficient', 'wrong_source')
DEFECTS = ANSWERS[1:]
JUDGMENTS = (*ANSWERS, 'unknown', 'abandoned')
BOUNDARY = (
    'Scores describe submitted judgments on twenty keyed synthetic cases, not causal '
    'effects, field effectiveness, participant identity, independence, complete attempt '
    'history or adoption. Opaque case IDs are retained without interpreting their text. '
    'First and latest select each case independently in supplied attempt order; they '
    'are not necessarily common chronological rounds. All assigned cases remain in '
    'exact-match denominators; all ten keyed defects and ten supported controls remain '
    'in their respective denominators. Any negative judgment detects a keyed defect, '
    'but a wrong defect category is still an incorrect exact judgment. Unknown, '
    'abandoned and unattempted cases remain unresolved, not negative judgments or '
    'silently excluded observations. Recoveries and regressions compare first versus '
    'latest exact correctness only. Ever-correct is descriptive and never substitutes '
    'for first or latest scores. These evaluator results contain the answer key; '
    'keep them separate from the participant kit. No approval is established.'
)


def _require(condition):
    if not condition:
        raise ValueError('pilot_exercise_scoring_invalid_input')


def _status(judgment, expected):
    if judgment is None:
        return 'not_attempted'
    if judgment in ('unknown', 'abandoned'):
        return judgment
    return 'correct' if judgment == expected else 'incorrect'


def _ratio(numerator, denominator):
    # These are census counts, intentionally not reduced fractions: keep the
    # original denominator visible even for perfect, empty or incomplete returns.
    return {'numerator': numerator, 'denominator': denominator}


def _metrics(rows, selected):
    statuses = [row[selected + '_status'] for row in rows]
    counts = {state: statuses.count(state)
              for state in ('correct', 'incorrect', 'unknown', 'abandoned', 'not_attempted')}
    defects = [row for row in rows if row['expected'] != 'supported']
    supported = [row for row in rows if row['expected'] == 'supported']
    unresolved = ('not_attempted', 'unknown', 'abandoned')
    return {
        'planned': len(rows), 'attempted': len(rows) - counts['not_attempted'],
        'not_attempted': counts['not_attempted'],
        'decided': counts['correct'] + counts['incorrect'],
        'unknown': counts['unknown'], 'abandoned': counts['abandoned'],
        'unresolved': sum(counts[state] for state in unresolved),
        'correct': counts['correct'], 'incorrect': counts['incorrect'],
        'exact_match': _ratio(counts['correct'], len(rows)),
        'defect_detection': _ratio(sum(row[selected] in DEFECTS for row in defects), len(defects)),
        'false_alerts': _ratio(sum(row[selected] in DEFECTS for row in supported), len(supported)),
        'missed_defects': _ratio(sum(row[selected] == 'supported' for row in defects), len(defects)),
        'unresolved_defects': sum(row[selected + '_status'] in unresolved for row in defects),
        'unresolved_supported': sum(row[selected + '_status'] in unresolved for row in supported),
    }


def score(key, attempts):
    """Retain every attempt and score the first/latest judgment for all twenty cases.

    Exactly ten keyed cases must be supported controls. Other keyed cases use any
    of the three defect labels. Attempt numbers are consecutive from one for each
    case in supplied order, with at most five attempts; interleaving is permitted.
    Blank or non-UTF-8 identifiers, malformed controls and unknown cases raise a
    generic ValueError. Inputs are not changed, and the result owns its own copies.
    """
    _require(type(key) is dict and len(key) == 20)
    for case_id, expected in key.items():
        _require(type(case_id) is str and bool(case_id.strip())
                 and type(expected) is str and expected in ANSWERS)
        try:
            case_id.encode('utf-8')
        except UnicodeError as error:
            raise ValueError('pilot_exercise_scoring_invalid_input') from error
    _require(sum(expected == 'supported' for expected in key.values()) == 10)
    _require(type(attempts) is list and len(attempts) <= 100)
    grouped = {case_id: [] for case_id in key}
    retained = []
    for row in attempts:
        _require(type(row) is dict and set(row) == {'case_id', 'attempt', 'judgment'})
        case_id, attempt, judgment = row['case_id'], row['attempt'], row['judgment']
        _require(type(case_id) is str and case_id in key and type(attempt) is int
                 and 1 <= attempt <= 5 and attempt == len(grouped[case_id]) + 1
                 and type(judgment) is str and judgment in JUDGMENTS)
        grouped[case_id].append({'attempt': attempt, 'judgment': judgment})
        retained.append({'case_id': case_id, 'attempt': attempt, 'judgment': judgment})

    rows = []
    for case_id in sorted(key):
        history = grouped[case_id]
        first, latest = (history[0]['judgment'], history[-1]['judgment']) if history else (None, None)
        first_status, latest_status = _status(first, key[case_id]), _status(latest, key[case_id])
        first_correct, latest_correct = first_status == 'correct', latest_status == 'correct'
        transition = ('recovered' if latest_correct and not first_correct else
                      'regressed' if first_correct and not latest_correct else
                      'remained_correct' if first_correct else 'remained_noncorrect')
        rows.append({'case_id': case_id, 'expected': key[case_id], 'attempts': history,
                     'first': first, 'latest': latest, 'first_status': first_status,
                     'latest_status': latest_status, 'transition': transition})
    return {
        'schema': 'aau-pilot-exercise-score/1.0',
        'first': _metrics(rows, 'first'), 'latest': _metrics(rows, 'latest'),
        'attempt_count': len(retained), 'retried_cases': sum(len(row['attempts']) > 1 for row in rows),
        'retry_attempts': sum(max(0, len(row['attempts']) - 1) for row in rows),
        'recoveries': sum(row['transition'] == 'recovered' for row in rows),
        'regressions': sum(row['transition'] == 'regressed' for row in rows),
        'ever_correct': sum(any(attempt['judgment'] == row['expected'] for attempt in row['attempts']) for row in rows),
        'attempts': retained, 'rows': rows, 'boundary': BOUNDARY,
    }
