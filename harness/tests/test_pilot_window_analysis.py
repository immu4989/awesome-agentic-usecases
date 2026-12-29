"""Independent small-timeline oracles for a fulfilled-at-deadline endpoint."""

from copy import deepcopy
from itertools import product

import pytest

from aau_harness.pilot_window_analysis import classify


MAX_SECONDS = 253402300799


def event(kind, when, available=None):
    return {'kind': kind, 'occurred_s': when, 'available_s': when if available is None else available}


def record(events=(), **changes):
    return {'received': 'candidate', 'coverage': 'complete', 'through_s': 20,
            'available_s': 25, 'events': list(events), **changes}


def result(outcome, reason, received='candidate'):
    return {'outcome': outcome, 'reason': reason, 'received': received}


def test_every_small_ordered_timeline_matches_an_independent_deadline_state_oracle():
    # One optional event at each time; enumerate administrative noise and all state transitions.
    # The last slot is after the deadline and must not affect the state at the deadline.
    times = (10, 19, 20, 21)
    kinds = (None, 'fulfilled', 'reopened', 'closed', 'transferred')
    for selected in product(kinds, repeat=len(times)):
        events = [event(kind, when) for kind, when in zip(selected, times) if kind is not None]
        fulfilled, conflict = False, False
        for kind, when in zip(selected, times):
            if when > 20 or kind in (None, 'closed', 'transferred'):
                continue
            if kind == 'fulfilled':
                conflict |= fulfilled
                fulfilled = True
            else:
                conflict |= not fulfilled
                fulfilled = False
        expected = (result('missing', 'conflicting_events') if conflict else
                    result('success', 'fulfilled_at_deadline') if fulfilled else
                    result('failure', 'not_fulfilled_at_deadline'))
        assert classify(10, 20, 25, record(events)) == expected, selected


@pytest.mark.parametrize('events,outcome,reason', [
    ([], 'failure', 'not_fulfilled_at_deadline'),
    ([event('fulfilled', 10)], 'success', 'fulfilled_at_deadline'),
    ([event('fulfilled', 20)], 'success', 'fulfilled_at_deadline'),
    ([event('fulfilled', 21)], 'failure', 'not_fulfilled_at_deadline'),
    ([event('fulfilled', 10), event('reopened', 20)], 'failure', 'not_fulfilled_at_deadline'),
    ([event('fulfilled', 10), event('reopened', 21)], 'success', 'fulfilled_at_deadline'),
    ([event('fulfilled', 10), event('reopened', 19), event('fulfilled', 20)], 'success', 'fulfilled_at_deadline'),
    ([event('closed', 10), event('transferred', 19)], 'failure', 'not_fulfilled_at_deadline'),
])
def test_endpoint_is_inclusive_state_at_deadline_not_any_eventual_fulfillment(events, outcome, reason):
    assert classify(10, 20, 25, record(events)) == result(outcome, reason)


@pytest.mark.parametrize('events', [
    [event('reopened', 10)],
    [event('fulfilled', 10), event('fulfilled', 19)],
    [event('fulfilled', 10), event('reopened', 19), event('reopened', 20)],
    [event('fulfilled', 10), event('reopened', 10)],
    [event('reopened', 19), event('fulfilled', 10)],
    [event('fulfilled', 19), event('reopened', 10)],
])
def test_ambiguous_sequence_is_missing_not_sorted_deduplicated_or_scored_as_failure(events):
    assert classify(10, 20, 25, record(events)) == result('missing', 'conflicting_events')


def test_administrative_ties_and_postdeadline_bad_transitions_do_not_rewrite_state():
    events = [event('closed', 19), event('fulfilled', 10), event('transferred', 10),
              event('closed', 10), event('reopened', 23), event('fulfilled', 22),
              event('fulfilled', 22), event('transferred', 20, 100)]
    assert classify(10, 20, 25, record(events)) == result('success', 'fulfilled_at_deadline')


@pytest.mark.parametrize('changes,reason', [
    ({'coverage': 'unknown', 'through_s': None}, 'unknown_coverage'),
    ({'coverage': 'partial', 'through_s': 20}, 'partial_coverage'),
    ({'coverage': 'complete', 'through_s': 19}, 'short_coverage'),
])
def test_fulfillment_without_full_usable_coverage_cannot_establish_no_reopening(changes, reason):
    assert classify(10, 20, 25, record([event('fulfilled', 10)], **changes)) == result('missing', reason)


def test_omitted_unavailable_and_immature_rows_preserve_reason_and_receipt_boundaries():
    assert classify(10, 30, 25, None) == result('missing', 'omitted_row', 'unknown')
    unavailable = record([event('fulfilled', 10)], received='comparator', available_s=26)
    assert classify(10, 30, 25, unavailable) == result('missing', 'row_unavailable', 'unknown')
    immature = record([event('fulfilled', 10)], received='none', through_s=25)
    assert classify(10, 30, 25, immature) == result('missing', 'immature_window', 'none')
    assert classify(10, 20, 20, record([event('fulfilled', 20)], available_s=20)) == result('success', 'fulfilled_at_deadline')


@pytest.mark.parametrize('available,outcome,reason', [
    (19, 'success', 'fulfilled_at_deadline'),
    (25, 'success', 'fulfilled_at_deadline'),
    (26, 'missing', 'unavailable_event'),
])
def test_substantive_event_availability_uses_cutoff_not_occurrence_or_row_timestamp(available, outcome, reason):
    assert classify(10, 20, 25, record([event('fulfilled', 19, available)])) == result(outcome, reason)


def test_late_available_reopening_withholds_but_late_postdeadline_event_is_irrelevant():
    assert classify(10, 20, 25, record([event('fulfilled', 10), event('reopened', 20, 26)])) == result('missing', 'unavailable_event')
    assert classify(10, 20, 25, record([event('fulfilled', 10), event('reopened', 21, 100)])) == result('success', 'fulfilled_at_deadline')
    hidden_and_conflicting = [event('fulfilled', 10), event('fulfilled', 19, 26)]
    assert classify(10, 20, 25, record(hidden_and_conflicting)) == result('missing', 'unavailable_event')
    assert classify(10, 20, 25, record(hidden_and_conflicting, coverage='partial')) == result('missing', 'partial_coverage')


@pytest.mark.parametrize('received', ['candidate', 'comparator', 'none', 'unknown'])
def test_receipt_category_neither_reassigns_nor_imputes_endpoint(received):
    assert classify(10, 20, 25, record([event('fulfilled', 10)], received=received)) == result('success', 'fulfilled_at_deadline', received)
    assert classify(10, 20, 25, record(received=received)) == result('failure', 'not_fulfilled_at_deadline', received)


def test_input_is_not_mutated_and_time_translation_does_not_change_result():
    row = record([event('fulfilled', 10), event('reopened', 19), event('fulfilled', 20)])
    original = deepcopy(row)
    expected = classify(10, 20, 25, row)
    assert row == original
    for offset in (1, MAX_SECONDS - 25):
        shifted = deepcopy(row)
        shifted['through_s'] += offset
        shifted['available_s'] += offset
        for item in shifted['events']:
            item['occurred_s'] += offset
            item['available_s'] += offset
        assert classify(10 + offset, 20 + offset, 25 + offset, shifted) == expected


@pytest.mark.parametrize('start,due,cutoff', [
    (-1, 20, 25), (10, 10, 25), (10, 9, 25), (26, 30, 25),
    (True, 20, 25), (10, False, 25), (10, 20, 25.0),
    (10, MAX_SECONDS + 1, 25), (10, 20, MAX_SECONDS + 1),
])
def test_invalid_clocks_reject_before_missing_row_classification(start, due, cutoff):
    with pytest.raises(ValueError):
        classify(start, due, cutoff, None)


@pytest.mark.parametrize('row', [
    [], {}, record(received=True), record(received='other'), record(coverage='other'),
    record(coverage='unknown', through_s=20), record(through_s=None), record(through_s=9),
    record(coverage='unknown', through_s=None, available_s=9),
    record(through_s=26), record(through_s=True), record(available_s=-1), record(available_s=MAX_SECONDS + 1),
    {**record(), 'events': None}, record(events=[None]), record(events=[event('decision', 15)]),
    record(events=[event('fulfilled', 9)]), record(events=[event('fulfilled', 21, 20)]),
    record(events=[event('fulfilled', 21, MAX_SECONDS + 1)]),
    record(events=[event('fulfilled', True)]), record(extra='private value'),
    record(events=[{**event('closed', 21), 'extra': 'private value'}]),
])
def test_malformed_rows_reject_even_when_late_or_semantically_ignored(row):
    with pytest.raises(ValueError):
        classify(10, 20, 25, row)


def test_event_limit_counts_administrative_and_postdeadline_records():
    events = [event('closed', 21)] * 100
    assert classify(10, 20, 25, record(events)) == result('failure', 'not_fulfilled_at_deadline')
    with pytest.raises(ValueError):
        classify(10, 20, 25, record([*events, event('closed', 21)]))


def test_validation_precedes_unavailable_row_and_incomplete_coverage():
    for changes in ({'available_s': 100}, {'coverage': 'unknown', 'through_s': None}):
        with pytest.raises(ValueError):
            classify(10, 20, 25, record([event('fulfilled', 9)], **changes))
