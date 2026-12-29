"""Independent tick and finite-duration oracles; descriptive bounds, not causal effects."""

from copy import deepcopy
from fractions import Fraction
import importlib.util
from itertools import product
import json
from pathlib import Path
import sys

import pytest


SOURCE = Path(__file__).resolve().parents[2] / 'harness/tools/pilot_time_math.py'
if sys.version_info < (3, 11) or not SOURCE.is_file():
    pytest.skip('the time-burden helper is checkout-only and requires Python 3.11+', allow_module_level=True)
SPEC = importlib.util.spec_from_file_location('independent_pilot_time_math', SOURCE)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
duration, summarize = MODULE.duration, MODULE.summarize
ARMS = ('candidate', 'comparator')
MAX_SECONDS = 253402300799


def event(kind, when, available=None):
    return {'kind': kind, 'occurred_s': when, 'available_s': when if available is None else available}


def record(events=(), **changes):
    return {'received': 'candidate', 'coverage': 'complete', 'through_s': 20, 'available_s': 25,
            'events': list(events), **changes}


def expected(outcome, reason, lower, upper=None, reopenings=0, received='candidate'):
    return {'outcome': outcome, 'reason': reason, 'received': received,
            'lower_s': lower, 'upper_s': lower if upper is None else upper, 'reopenings': reopenings}


def fraction(value):
    assert set(value) == {'numerator', 'denominator'}
    assert type(value['numerator']) is type(value['denominator']) is int and value['denominator'] > 0
    result = Fraction(value['numerator'], value['denominator'])
    assert (value['numerator'], value['denominator']) == (result.numerator, result.denominator)
    return result


def test_every_small_discrete_timeline_matches_independent_per_second_oracle():
    start, due, cutoff = 10, 14, 16
    times = tuple(range(start, due + 2))  # Includes exact deadline and one postdeadline event.
    for selected in product((None, 'fulfilled', 'reopened', 'closed', 'transferred'), repeat=len(times)):
        events = [event(kind, when) for when, kind in zip(times, selected) if kind is not None]
        fulfilled, conflict, reopenings, unfulfilled_ticks = False, False, 0, 0
        for tick in range(start, due + 1):
            kind = selected[tick - start]
            if kind == 'fulfilled':
                conflict |= fulfilled
                fulfilled = True
            elif kind == 'reopened':
                conflict |= not fulfilled
                fulfilled = False
                reopenings += 1
            if tick < due and not fulfilled:
                unfulfilled_ticks += 1
        if conflict:
            want = expected('missing', 'conflicting_events', 0, due - start, None)
        elif fulfilled:
            want = expected('success', 'fulfilled_at_deadline', unfulfilled_ticks, reopenings=reopenings)
        else:
            want = expected('failure', 'not_fulfilled_at_deadline', unfulfilled_ticks, reopenings=reopenings)
        assert duration(start, due, cutoff, record(events, through_s=due, available_s=cutoff)) == want, selected


@pytest.mark.parametrize('events,outcome,seconds,reopenings', [
    ([], 'failure', 10, 0),
    ([event('fulfilled', 10)], 'success', 0, 0),
    ([event('fulfilled', 20)], 'success', 10, 0),
    ([event('fulfilled', 21)], 'failure', 10, 0),
    ([event('fulfilled', 10), event('reopened', 20)], 'failure', 0, 1),
    ([event('fulfilled', 10), event('reopened', 21)], 'success', 0, 0),
    ([event('fulfilled', 11), event('reopened', 15), event('fulfilled', 18)], 'success', 4, 1),
    ([event('fulfilled', 12), event('reopened', 14), event('fulfilled', 16), event('reopened', 19)], 'failure', 5, 2),
    ([event('closed', 10), event('closed', 10), event('transferred', 19), event('closed', 20)], 'failure', 10, 0),
])
def test_endpoint_and_time_unfulfilled_are_distinct_including_deadline_reopening(events, outcome, seconds, reopenings):
    reason = 'fulfilled_at_deadline' if outcome == 'success' else 'not_fulfilled_at_deadline'
    assert duration(10, 20, 25, record(events)) == expected(outcome, reason, seconds, reopenings=reopenings)


def test_administrative_and_postdeadline_order_noise_does_not_change_duration():
    clean = record([event('fulfilled', 12), event('reopened', 14), event('fulfilled', 16)])
    noisy = record([event('closed', 19), event('fulfilled', 12), event('transferred', 10),
                    event('reopened', 14), event('closed', 14), event('fulfilled', 16),
                    event('reopened', 23), event('fulfilled', 22), event('fulfilled', 22),
                    event('transferred', 20, 100)])
    assert duration(10, 20, 25, noisy) == duration(10, 20, 25, clean) == expected(
        'success', 'fulfilled_at_deadline', 4, reopenings=1)


@pytest.mark.parametrize('row,reason,received', [
    (None, 'omitted_row', 'unknown'),
    (record([event('fulfilled', 10)], available_s=26), 'row_unavailable', 'unknown'),
    (record([event('fulfilled', 10)], coverage='unknown', through_s=None), 'unknown_coverage', 'candidate'),
    (record([event('fulfilled', 10)], coverage='partial'), 'partial_coverage', 'candidate'),
    (record([event('fulfilled', 10)], through_s=19), 'short_coverage', 'candidate'),
    (record([event('fulfilled', 10), event('reopened', 20, 26)]), 'unavailable_event', 'candidate'),
    (record([event('fulfilled', 10), event('fulfilled', 19)]), 'conflicting_events', 'candidate'),
    (record([event('reopened', 19), event('fulfilled', 10)]), 'conflicting_events', 'candidate'),
    (record([event('fulfilled', 10), event('reopened', 10)]), 'conflicting_events', 'candidate'),
])
def test_any_missing_endpoint_withholds_partial_time_and_reopening_estimates(row, reason, received):
    assert duration(10, 20, 25, row) == expected('missing', reason, 0, 10, None, received)


def test_immaturity_uses_whole_planned_window_not_elapsed_time_so_far():
    row = record([event('fulfilled', 10)], received='none', through_s=25)
    assert duration(10, 30, 25, row) == expected('missing', 'immature_window', 0, 20, None, 'none')


def test_late_evidence_is_unidentified_until_cutoff_reaches_availability():
    row = record([event('fulfilled', 15, 26)])
    assert duration(10, 20, 25, row) == expected('missing', 'unavailable_event', 0, 10, None)
    assert duration(10, 20, 26, row) == expected('success', 'fulfilled_at_deadline', 5)
    row['available_s'] = 27
    assert duration(10, 20, 26, row) == expected('missing', 'row_unavailable', 0, 10, None, 'unknown')


@pytest.mark.parametrize('received', ['candidate', 'comparator', 'none', 'unknown'])
def test_recorded_receipt_does_not_reassign_or_impute_time(received):
    assert duration(10, 20, 25, record([event('fulfilled', 15)], received=received)) == expected(
        'success', 'fulfilled_at_deadline', 5, received=received)


def test_translation_scaling_large_seconds_and_input_preservation():
    row = record([event('fulfilled', 11), event('reopened', 15), event('fulfilled', 18)])
    original = deepcopy(row)
    baseline = duration(10, 20, 25, row)
    assert row == original
    for scale, offset in ((1, MAX_SECONDS - 25), (1_000_000_000, 0)):
        shifted = deepcopy(row)
        for key in ('through_s', 'available_s'):
            shifted[key] = shifted[key] * scale + offset
        for item in shifted['events']:
            for key in ('occurred_s', 'available_s'):
                item[key] = item[key] * scale + offset
        assert duration(10 * scale + offset, 20 * scale + offset, 25 * scale + offset, shifted) == {
            **baseline, 'lower_s': 4 * scale, 'upper_s': 4 * scale}


def templates():
    return [duration(0, 2, 2, record([event('fulfilled', when)], through_s=2, available_s=2)) for when in (0, 1)] + [
        duration(0, 2, 2, record(through_s=2, available_s=2)), duration(0, 2, 2, None)]


def assert_summary_oracle(groups):
    original = deepcopy(groups)
    report = summarize(groups)
    assert groups == original and set(report) == {'arms', 'contrast'} and set(report['arms']) == set(ARMS)
    possible_means = []
    for arm in ARMS:
        rows, result = groups[arm], report['arms'][arm]
        # Enumerate every integer duration allowed by each supplied conservative range.
        totals = [sum(values) for values in product(*(range(row['lower_s'], row['upper_s'] + 1) for row in rows))]
        means = [Fraction(value, len(rows)) for value in totals]
        possible_means.append(means)
        assert set(result) == {'assigned', 'unknown', 'lower_total_s', 'upper_total_s', 'mean_lower_s', 'mean_upper_s'}
        assert result['assigned'] == len(rows) and result['unknown'] == sum(row['outcome'] == 'missing' for row in rows)
        assert result['lower_total_s'] == min(totals) and result['upper_total_s'] == max(totals)
        assert fraction(result['mean_lower_s']) == min(means) and fraction(result['mean_upper_s']) == max(means)
    differences = [left - right for left, right in product(*possible_means)]
    contrast = report['contrast']
    assert set(contrast) == {'lower_s', 'upper_s', 'direction'}
    assert fraction(contrast['lower_s']) == min(differences) and fraction(contrast['upper_s']) == max(differences)
    direction = ('shorter' if all(value < 0 for value in differences) else
                 'longer' if all(value > 0 for value in differences) else
                 'equal' if all(value == 0 for value in differences) else 'uncertain')
    assert contrast['direction'] == direction
    return report


@pytest.mark.parametrize('sizes', [(1, 1), (1, 2), (2, 3)])
def test_all_small_summaries_match_completed_duration_oracle_with_unequal_denominators(sizes):
    choices = templates()
    for indices in product(range(len(choices)), repeat=sum(sizes)):
        rows = [choices[index] for index in indices]
        assert_summary_oracle({'candidate': rows[:sizes[0]], 'comparator': rows[sizes[0]:]})


def test_unknown_units_cannot_be_removed_to_turn_an_observed_shorter_time_into_a_lead():
    zero, one, two, unknown = templates()
    report = assert_summary_oracle({'candidate': [zero, unknown, unknown], 'comparator': [one]})
    assert report['arms']['candidate']['assigned'] == 3 and report['arms']['candidate']['unknown'] == 2
    assert fraction(report['arms']['candidate']['mean_upper_s']) == Fraction(4, 3)
    assert fraction(report['contrast']['lower_s']) == -1 and fraction(report['contrast']['upper_s']) == Fraction(1, 3)
    assert report['contrast']['direction'] == 'uncertain'
    assert_summary_oracle({'candidate': [unknown, unknown], 'comparator': [unknown]})
    # A known failure still contributes its exact duration, not missingness or an exclusion.
    exact = assert_summary_oracle({'candidate': [two], 'comparator': [zero]})
    assert exact['arms']['candidate']['unknown'] == 0 and exact['contrast']['direction'] == 'longer'


def test_summary_is_order_invariant_and_contains_only_aggregate_outputs():
    choices = templates()
    groups = {'candidate': choices[:3], 'comparator': choices[1:]}
    report = summarize(groups)
    assert summarize({arm: list(reversed(groups[arm])) for arm in reversed(ARMS)}) == report
    raw = json.dumps(report, allow_nan=False)
    assert not any(key in raw for key in ('received', 'reason', 'reopenings', 'unit_id', 'confidence', 'causal', 'approval'))


@pytest.mark.parametrize('start,due,cutoff', [(-1, 20, 25), (10, 10, 25), (26, 30, 25),
                                            (True, 20, 25), (10, 20.0, 25), (10, 20, MAX_SECONDS + 1)])
def test_invalid_clocks_reject_even_for_omitted_rows(start, due, cutoff):
    with pytest.raises(ValueError):
        duration(start, due, cutoff, None)


@pytest.mark.parametrize('row', [
    [], {}, record(extra='PRIVATE_SOURCE_VALUE'), record(coverage='unknown', through_s=20),
    record(through_s=True), record([event('fulfilled', 9)], coverage='partial'),
    record([event('reopened', 21, 20)], available_s=100), record([event('closed', 21, MAX_SECONDS + 1)]),
    record([{**event('transferred', 21), 'private': 'PRIVATE_SOURCE_VALUE'}]),
    record([event('closed', 21)] * 101),
])
def test_native_validation_precedes_partial_or_unavailable_evidence_and_ignored_events(row):
    with pytest.raises(ValueError) as caught:
        duration(10, 20, 25, row)
    assert 'PRIVATE_SOURCE_VALUE' not in str(caught.value)


@pytest.mark.parametrize('groups', [None, [], {}, {'candidate': [], 'comparator': []},
                                   {'candidate': [], 'comparator': [{}]},
                                   {'candidate': (), 'comparator': [{}]},
                                   {'candidate': [{}], 'comparator': [{}], 'other': []}])
def test_summary_requires_both_nonempty_trusted_arm_lists(groups):
    with pytest.raises(ValueError):
        summarize(groups)


@pytest.mark.parametrize('changes', [{'lower_s': True}, {'upper_s': 2.0}, {'lower_s': -1},
                                    {'lower_s': 2, 'upper_s': 1}, {'outcome': 'PRIVATE_BAD_OUTCOME'}])
def test_summary_rejects_invalid_arithmetic_without_claiming_timeline_revalidation(changes):
    rows = templates()
    with pytest.raises(ValueError) as caught:
        summarize({'candidate': [{**rows[0], **changes}], 'comparator': [rows[1]]})
    assert 'PRIVATE_BAD_OUTCOME' not in str(caught.value)
