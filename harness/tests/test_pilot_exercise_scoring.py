"""Independent scoring oracles: keep every planned case and every recorded attempt."""

from collections import Counter
from copy import deepcopy
import importlib.util
from itertools import product
from pathlib import Path
import sys

import pytest


SOURCE = Path(__file__).resolve().parents[1] / 'tools/pilot_exercise_scoring.py'
if not SOURCE.is_file():
    pytest.skip('the evaluator scorer is checkout-only', allow_module_level=True)
IMPORT_PATH = tuple(sys.path)
SPEC = importlib.util.spec_from_file_location('independent_pilot_exercise_scoring', SOURCE)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
assert tuple(sys.path) == IMPORT_PATH
score = MODULE.score
DECISIONS = ('supported', 'contradicted', 'insufficient', 'wrong_source')
JUDGMENTS = (*DECISIONS, 'unknown', 'abandoned')
NEGATIVE = set(DECISIONS[1:])
UNRESOLVED = {None, 'unknown', 'abandoned'}


def answer_key():
    labels = ['supported'] * 10 + ['contradicted'] * 4 + ['insufficient'] * 3 + ['wrong_source'] * 3
    return {f'k{index * 137 + 11:06x}': label for index, label in enumerate(labels)}


def attempts_for(histories):
    # Preserve each local chronology while deliberately interleaving the case histories.
    return [{'case_id': case, 'attempt': index + 1, 'judgment': history[index]}
            for index in range(max(map(len, histories.values()), default=0))
            for case, history in histories.items() if index < len(history)]


def metrics_oracle(key, selected):
    """Derive independent metrics from a complete expected-by-response contingency table."""
    cells = Counter((expected, selected.get(case)) for case, expected in key.items())

    def count(predicate):
        return sum(number for (expected, response), number in cells.items() if predicate(expected, response))

    correct = count(lambda expected, response: expected == response)
    decided = count(lambda expected, response: response in DECISIONS)
    return {
        'planned': 20, 'attempted': count(lambda expected, response: response is not None),
        'not_attempted': count(lambda expected, response: response is None), 'decided': decided,
        'unknown': count(lambda expected, response: response == 'unknown'),
        'abandoned': count(lambda expected, response: response == 'abandoned'),
        'unresolved': count(lambda expected, response: response in UNRESOLVED),
        'correct': correct, 'incorrect': decided - correct,
        'exact_match': {'numerator': correct, 'denominator': 20},
        'defect_detection': {'numerator': count(lambda expected, response: expected in NEGATIVE and response in NEGATIVE), 'denominator': 10},
        'false_alerts': {'numerator': count(lambda expected, response: expected == 'supported' and response in NEGATIVE), 'denominator': 10},
        'missed_defects': {'numerator': count(lambda expected, response: expected in NEGATIVE and response == 'supported'), 'denominator': 10},
        'unresolved_defects': count(lambda expected, response: expected in NEGATIVE and response in UNRESOLVED),
        'unresolved_supported': count(lambda expected, response: expected == 'supported' and response in UNRESOLVED),
    }


def assert_oracle(key, histories):
    attempts = attempts_for(histories)
    report = score(key, attempts)
    first = {case: history[0] for case, history in histories.items() if history}
    latest = {case: history[-1] for case, history in histories.items() if history}
    first_correct = {case for case in key if first.get(case) == key[case]}
    latest_correct = {case for case in key if latest.get(case) == key[case]}
    assert report['schema'] == 'aau-pilot-exercise-score/1.0'
    assert report['first'] == metrics_oracle(key, first)
    assert report['latest'] == metrics_oracle(key, latest)
    assert report['attempt_count'] == len(attempts)
    assert report['retried_cases'] == sum(len(history) > 1 for history in histories.values())
    assert report['retry_attempts'] == sum(max(0, len(history) - 1) for history in histories.values())
    assert report['recoveries'] == len(latest_correct - first_correct)
    assert report['regressions'] == len(first_correct - latest_correct)
    assert report['ever_correct'] == sum(key[case] in history for case, history in histories.items())
    assert report['attempts'] == attempts  # Retain global interleaving as well as per-case history.
    assert [row['case_id'] for row in report['rows']] == sorted(key)
    for row in report['rows']:
        case = row['case_id']
        history = histories.get(case, ())
        assert row['expected'] == key[case]
        assert row['first'] == first.get(case) and row['latest'] == latest.get(case)
        assert row['attempts'] == [{'attempt': index, 'judgment': value} for index, value in enumerate(history, 1)]
        before, after = case in first_correct, case in latest_correct
        transition = ('recovered' if after and not before else 'regressed' if before and not after else
                      'remained_correct' if before else 'remained_noncorrect')
        assert row['transition'] == transition
        for name, selected in (('first', first), ('latest', latest)):
            judgment = selected.get(case)
            expected = ('not_attempted' if judgment is None else judgment if judgment in ('unknown', 'abandoned')
                        else 'correct' if judgment == key[case] else 'incorrect')
            assert row[name + '_status'] == expected
    return report


def test_all_two_attempt_histories_match_full_census_contingency_oracle():
    key = answer_key()
    positive = next(case for case in key if key[case] == 'supported')
    defect = next(case for case in key if key[case] == 'contradicted')
    histories = [(), *((value,) for value in JUDGMENTS), *product(JUDGMENTS, repeat=2)]
    for before, after in product(histories, repeat=2):
        assert_oracle(key, {positive: before, defect: after})


@pytest.mark.parametrize('judgment', JUDGMENTS)
def test_constant_answers_cannot_pass_by_detecting_only_one_class(judgment):
    key = answer_key()
    report = assert_oracle(key, {case: (judgment,) for case in key})
    expected_correct = sum(value == judgment for value in key.values())
    assert report['first']['exact_match'] == {'numerator': expected_correct, 'denominator': 20}
    if judgment == 'supported':
        assert report['first']['missed_defects'] == {'numerator': 10, 'denominator': 10}
    elif judgment in NEGATIVE:
        assert report['first']['false_alerts'] == {'numerator': 10, 'denominator': 10}
        assert report['first']['defect_detection'] == {'numerator': 10, 'denominator': 10}
    else:
        assert report['first']['unresolved'] == 20
        assert report['first']['unresolved_defects'] == report['first']['unresolved_supported'] == 10


def test_unattempted_cases_remain_in_all_denominators():
    key = answer_key()
    empty = assert_oracle(key, {})
    assert empty['first']['exact_match'] == {'numerator': 0, 'denominator': 20}
    assert empty['first']['not_attempted'] == empty['first']['unresolved'] == 20
    case = next(iter(key))
    selected = assert_oracle(key, {case: (key[case],)})
    assert selected['first']['exact_match'] == {'numerator': 1, 'denominator': 20}
    assert selected['first']['not_attempted'] == 19  # Never 100% over the submitted subset.


def test_perfect_retries_cannot_replace_all_wrong_first_attempts():
    key = answer_key()
    histories = {case: ('contradicted' if expected == 'supported' else 'supported', expected)
                 for case, expected in key.items()}
    report = assert_oracle(key, histories)
    assert report['first']['correct'] == 0 and report['first']['incorrect'] == 20
    assert report['latest']['correct'] == report['recoveries'] == report['ever_correct'] == 20
    assert report['attempt_count'] == 40 and report['retried_cases'] == report['retry_attempts'] == 20
    assert report['first']['missed_defects']['numerator'] == report['first']['false_alerts']['numerator'] == 10


def test_ever_correct_does_not_hide_later_regressions_or_intermediate_failure():
    key = answer_key()
    positive, defect = next(iter(key)), next(case for case in key if key[case] == 'wrong_source')
    report = assert_oracle(key, {positive: ('supported', 'unknown', 'contradicted', 'supported', 'abandoned'),
                                defect: ('supported', 'wrong_source', 'insufficient', 'unknown', 'supported')})
    assert report['ever_correct'] == 2 and report['latest']['correct'] == 0
    assert report['regressions'] == 1 and report['recoveries'] == 0
    assert report['attempt_count'] == 10 and report['retry_attempts'] == 8


def test_wrong_negative_subtype_is_detected_but_not_an_exact_judgment():
    key = answer_key()
    histories = {case: (expected if expected == 'supported' else
                        'insufficient' if expected != 'insufficient' else 'wrong_source',)
                 for case, expected in key.items()}
    metrics = assert_oracle(key, histories)['first']
    assert metrics['defect_detection'] == {'numerator': 10, 'denominator': 10}
    assert metrics['exact_match'] == {'numerator': 10, 'denominator': 20}
    assert metrics['incorrect'] == 10 and metrics['missed_defects']['numerator'] == 0


def test_key_labels_not_id_prefixes_control_scoring_and_inputs_are_unchanged():
    key = answer_key()
    names = {case: f"{'wrong_source' if expected == 'supported' else 'supported'} opaque {index}"
             for index, (case, expected) in enumerate(key.items())}
    renamed = {names[case]: expected for case, expected in reversed(list(key.items()))}
    attempts = attempts_for({case: (expected,) for case, expected in renamed.items()})
    original, paths = deepcopy((renamed, attempts)), tuple(sys.path)
    report = score(renamed, attempts)
    assert report['first']['correct'] == report['latest']['correct'] == 20
    assert (renamed, attempts) == original and tuple(sys.path) == paths


@pytest.mark.parametrize('attempts', [
    None, {}, (), [{'case_id': 'not-in-key', 'attempt': 1, 'judgment': 'supported'}],
    [None], [{'attempt': 1, 'judgment': 'supported'}],
])
def test_invalid_attempt_containers_and_unknown_cases_reject(attempts):
    with pytest.raises(ValueError):
        score(answer_key(), attempts)


@pytest.mark.parametrize('change', [
    {'attempt': True}, {'attempt': 0}, {'attempt': -1}, {'attempt': 1.0}, {'attempt': '1'},
    {'case_id': True}, {'judgment': True}, {'judgment': None}, {'judgment': 'SUPPORTED'},
    {'judgment': ' supported'}, {'judgment': 'pass'}, {'judgment': ['supported']}, {'extra': 'ignored'},
])
def test_strict_attempt_types_fields_and_labels_are_not_coerced(change):
    key = answer_key()
    row = {'case_id': next(iter(key)), 'attempt': 1, 'judgment': 'supported', **change}
    with pytest.raises(ValueError):
        score(key, [row])


@pytest.mark.parametrize('numbers', [(2,), (1, 1), (1, 3), (2, 1), (1, 2, 1), (1, 2, 3, 4, 5, 6)])
def test_attempt_numbers_cannot_skip_repeat_reorder_or_exceed_five(numbers):
    key = answer_key()
    case = next(iter(key))
    with pytest.raises(ValueError):
        score(key, [{'case_id': case, 'attempt': number, 'judgment': 'supported'} for number in numbers])


def test_five_attempts_for_every_case_is_the_full_supported_boundary():
    key = answer_key()
    report = assert_oracle(key, {case: (expected,) * 5 for case, expected in key.items()})
    assert report['attempt_count'] == 100 and report['retry_attempts'] == 80


@pytest.mark.parametrize('defect', ['none', 'list', 'short', 'long', 'support-count', 'label', 'bool',
                                  'blank-id', 'nonstring-id', 'surrogate-id'])
def test_invalid_answer_key_census_and_vocabulary_reject(defect):
    key = answer_key()
    first = next(iter(key))
    if defect == 'none':
        key = None
    elif defect == 'list':
        key = list(key.items())
    elif defect == 'short':
        del key[first]
    elif defect == 'long':
        key['additional-case'] = 'supported'
    elif defect in ('support-count', 'label', 'bool'):
        key[first] = {'support-count': 'contradicted', 'label': 'unknown', 'bool': True}[defect]
    else:
        replacement = {'blank-id': '  ', 'nonstring-id': False, 'surrogate-id': '\ud800'}[defect]
        key[replacement] = key.pop(first)
    with pytest.raises(ValueError):
        score(key, [])
