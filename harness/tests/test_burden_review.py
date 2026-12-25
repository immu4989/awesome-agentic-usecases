"""Independent census, timeline and exhaustive uncertainty checks for burden reviews."""

from copy import deepcopy
import hashlib
from itertools import product
import json
import socket
import subprocess

import pytest

from aau_harness.burden_review import review_burden


ACTIVE = {'learn', 'gather', 'form', 'travel', 'contact'}


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def activity(kind, start, end, channel=None):
    row = {'kind': kind, 'start_s': start, 'end_s': end}
    if channel is not None:
        row['channel'] = channel
    return row


def journey(case, until, activities=(), *, state='completed', outlay=0):
    return {'case_id': case, 'state': state, 'observed_until_s': until,
            'outlay_cents': outlay, 'activities': list(activities)}


def inputs(ids=('one',), baseline=None, candidate=None, horizon=10):
    if baseline is None:
        baseline = [journey(case, 2, [activity('form', 0, 2)]) for case in ids]
    if candidate is None:
        candidate = deepcopy(baseline)
    plan = {'plan_version': 'aau-burden-plan/1.0', 'basis': 'synthetic', 'horizon_s': horizon,
            'baseline_sha256': '', 'candidate_sha256': '', 'case_ids': list(ids), 'groups': []}
    return plan, {'format_version': 'aau-burden-ledger/1.0', 'arm': 'baseline', 'journeys': baseline}, {
        'format_version': 'aau-burden-ledger/1.0', 'arm': 'candidate', 'journeys': candidate}


def raw_inputs(value):
    plan, baseline, candidate = deepcopy(value)
    baseline_raw, candidate_raw = encoded(baseline), encoded(candidate)
    plan.update(baseline_sha256=sha(baseline_raw), candidate_sha256=sha(candidate_raw))
    return encoded(plan), baseline_raw, candidate_raw


def review(value):
    raw = raw_inputs(value)
    return review_burden(*raw, plan_sha256=sha(raw[0]))


def scope(report, identity='overall'):
    return next(row for row in report['scopes'] if row['scope_id'] == identity)


def row(report, identity):
    return next(row for row in report['rows'] if row['case_id'] == identity)


def possible_efforts(record, horizon):
    """Enumerate second-by-second assignments, independently of interval-bound formulas."""
    seconds = [None] * (horizon if record is None else record['observed_until_s'])
    if record is not None:
        for event in record['activities']:
            for second in range(event['start_s'], event['end_s']):
                assert seconds[second] is None
                seconds[second] = int(event['kind'] in ACTIVE)
    unknown = [index for index, value in enumerate(seconds) if value is None]
    possibilities = set()
    for choices in product((0, 1), repeat=len(unknown)):
        assigned = seconds.copy()
        for index, value in zip(unknown, choices):
            assigned[index] = value
        possibilities.add(sum(assigned))
    return possibilities


def test_full_census_bounds_match_exhaustive_unknown_second_assignments():
    ids, horizon = ['first', 'second'], 2
    variants = [None, journey('unused', 2, [activity('form', 0, 1), activity('wait', 1, 2)]),
                journey('unused', 2, [activity('wait', 0, 1)]), journey('unused', 2)]
    for choices in product(range(4), repeat=4):
        arms, totals = [], []
        for offset in (0, 2):
            records, possibilities = [], []
            for case, choice in zip(ids, choices[offset:offset + 2]):
                record = deepcopy(variants[choice])
                possibilities.append(possible_efforts(record, horizon))
                if record is not None:
                    record['case_id'] = case
                    records.append(record)
            arms.append(records)
            totals.append({sum(values) for values in product(*possibilities)})
        report = review(inputs(ids, *arms, horizon=horizon))
        overall = scope(report)
        assert overall['planned'] == len(report['rows']) == 2
        for arm, possible in zip(('baseline', 'candidate'), totals):
            assert (overall[arm]['active_min_s'], overall[arm]['active_max_s']) == (min(possible), max(possible)), choices
        differences = {after - before for before, after in product(*totals)}
        assert (overall['paired']['active_delta_min_s'], overall['paired']['active_delta_max_s']) == (
            min(differences), max(differences)), choices
        common = sum(choices[index] != 0 and choices[index + 2] != 0 for index in range(2))
        exact = sum(choices[index] == choices[index + 2] == 1 for index in range(2))
        assert overall['paired']['common_completed'] == common
        assert overall['paired']['exact_active_pairs'] == exact


def test_active_wait_and_off_task_are_separate_without_double_counting():
    events = [activity(kind, index, index + 1, 'web' if kind == 'contact' else None)
              for index, kind in enumerate(('learn', 'gather', 'form', 'travel', 'contact', 'wait', 'off_task'))]
    value = inputs(baseline=[journey('one', 7, events)])
    report = review(value)
    assert report == review(value) and report['exit_code'] == 0
    before = row(report, 'one')['baseline']
    assert before['active_min_s'] == before['active_max_s'] == 5
    assert before['wait_s'] == before['off_task_s'] == 1 and before['unclassified_s'] == 0
    assert sum(before[name + '_s'] for name in ('learn', 'gather', 'form', 'travel', 'contact', 'wait', 'off_task')) == 7
    assert report['approval'] == 'not_assessed'


def test_faster_elapsed_with_more_public_work_preserves_opposite_directions():
    before = journey('one', 10, [activity('form', 0, 2), activity('wait', 2, 10)])
    after = journey('one', 8, [activity('gather', 0, 2), activity('form', 2, 6), activity('wait', 6, 8)])
    report = review(inputs(baseline=[before], candidate=[after]))
    paired = scope(report)['paired']
    assert report['exit_code'] == 1
    assert paired['common_completed'] == paired['exact_active_pairs'] == 1
    assert paired['common_elapsed_delta_s'] == -2 and paired['exact_active_delta_s'] == 4
    assert paired['active_delta_min_s'] == paired['active_delta_max_s'] == 4
    assert 'observed_active_increase' in row(report, 'one')['flags']
    reverse = scope(review(inputs(baseline=[after], candidate=[before])))['paired']
    assert reverse['active_delta_min_s'] == reverse['active_delta_max_s'] == -4
    assert reverse['common_elapsed_delta_s'] == 2


def test_completed_only_survivor_average_does_not_drop_abandoned_or_missing_cases():
    ids = ['easy', 'slow', 'drops', 'missing']
    before = [journey(case, duration, [activity('form', 0, duration)])
              for case, duration in zip(ids, (4, 8, 9, 10))]
    after = [journey('easy', 2, [activity('form', 0, 2)]), journey('slow', 3, [activity('form', 0, 3)]),
             journey('drops', 1, [activity('learn', 0, 1)], state='abandoned')]
    report = review(inputs(ids, before, after))
    overall = scope(report)
    assert report['exit_code'] == 1 and overall['planned'] == 4
    assert (overall['baseline']['completed_elapsed_count'], overall['baseline']['completed_elapsed_sum_s']) == (4, 31)
    assert (overall['candidate']['completed_elapsed_count'], overall['candidate']['completed_elapsed_sum_s']) == (2, 5)
    assert overall['candidate']['abandoned'] == overall['candidate']['missing'] == 1
    assert overall['paired']['common_completed'] == 2 and overall['paired']['common_elapsed_delta_s'] == -7
    assert overall['paired']['completion_losses'] == 2
    assert (overall['paired']['active_delta_min_s'], overall['paired']['active_delta_max_s']) == (-25, -15)
    dropped = row(report, 'drops')['candidate']
    assert dropped['learn_s'] == 1 and dropped['form_s'] == 0 and dropped['state'] == 'abandoned'
    missing = row(report, 'missing')['candidate']
    assert missing['active_min_s'] == 0 and missing['active_max_s'] == 10
    assert missing['wait_s'] is missing['contacts'] is missing['outlay_cents'] is None


def test_completion_losses_remain_visible_despite_net_completion_gain():
    ids = ['lost', 'same', 'new-a', 'new-b']
    before = [journey(case, 2, [activity('learn', 0, 2)], state='completed' if index < 2 else 'abandoned')
              for index, case in enumerate(ids)]
    after = [journey(case, 2, [activity('learn', 0, 2)], state='abandoned' if case == 'lost' else 'completed')
             for case in ids]
    report = review(inputs(ids, before, after))
    overall = scope(report)
    assert (overall['baseline']['completed'], overall['candidate']['completed']) == (2, 3)
    assert (overall['paired']['completion_losses'], overall['paired']['completion_gains']) == (1, 2)
    assert overall['paired']['common_completed'] == 1
    assert 'candidate_abandoned' in row(report, 'lost')['flags']
    assert 'baseline_abandoned' in row(report, 'new-a')['flags']
    assert report['exit_code'] == 1


def test_unknown_outlays_are_not_zero_and_unfinished_known_outlays_are_retained():
    ids = ['unknown-after', 'known-pair', 'unknown-before', 'abandoned-after']
    before = [journey(case, 1, [activity('form', 0, 1)], outlay=cost)
              for case, cost in zip(ids, (0, 5, None, 10))]
    after = [journey(case, 1, [activity('form', 0, 1)], outlay=cost,
                     state='abandoned' if case == 'abandoned-after' else 'completed')
             for case, cost in zip(ids, (None, 0, 9, 77))]
    overall = scope(review(inputs(ids, before, after)))
    assert (overall['baseline']['outlay_observed_count'], overall['baseline']['outlay_observed_cents']) == (3, 15)
    assert (overall['candidate']['outlay_observed_count'], overall['candidate']['outlay_observed_cents']) == (3, 86)
    assert overall['paired']['outlay_pairs'] == 1 and overall['paired']['outlay_delta_cents'] == -5
    assert overall['paired']['common_completed'] == 3 and overall['paired']['exact_active_pairs'] == 3


def test_handoffs_keep_original_clock_all_contact_episodes_and_channel_changes():
    after = journey('one', 12, [activity('learn', 0, 1), activity('contact', 1, 2, 'web'),
                               activity('wait', 2, 4), activity('contact', 4, 6, 'phone'),
                               activity('off_task', 6, 7), activity('contact', 7, 8, 'phone'),
                               activity('travel', 8, 9), activity('contact', 9, 10, 'in_person'),
                               activity('form', 10, 12)])
    before = journey('one', 12, [activity('form', 0, 2), activity('wait', 2, 12)])
    report = review(inputs(baseline=[before], candidate=[after], horizon=12))
    candidate = row(report, 'one')['candidate']
    assert candidate['observed_until_s'] == 12 and candidate['active_min_s'] == candidate['active_max_s'] == 9
    assert candidate['contacts'] == 4 and candidate['channel_switches'] == 2
    assert candidate['wait_s'] == 2 and candidate['off_task_s'] == 1
    assert scope(report)['paired']['common_elapsed_delta_s'] == 0
    assert {'observed_contacts_increase', 'observed_channel_switches_increase'} <= set(row(report, 'one')['flags'])


def test_missing_zero_length_observation_and_ongoing_are_distinct():
    ids = ['zero', 'missing', 'ongoing']
    records = [journey('zero', 0), journey('ongoing', 10, [activity('wait', 0, 10)], state='ongoing')]
    report = review(inputs(ids, records, deepcopy(records)))
    overall = scope(report)
    zero, missing, ongoing = [row(report, case)['candidate'] for case in ids]
    assert zero['active_max_s'] == zero['unclassified_s'] == 0
    assert missing['active_max_s'] == 10 and missing['unclassified_s'] is None
    assert ongoing['active_max_s'] == 0 and ongoing['state'] == 'ongoing'
    assert overall['candidate']['completed_elapsed_count'] == 1
    assert overall['candidate']['completed_elapsed_sum_s'] == 0
    assert overall['paired']['exact_active_pairs'] == 1 and overall['paired']['exact_active_delta_s'] == 0


def test_all_missing_census_has_unknown_full_horizon_bounds_and_no_completed_samples():
    report = review(inputs(['a', 'b'], [], [], horizon=3))
    overall = scope(report)
    assert overall['planned'] == 2 and report['exit_code'] == 1
    for arm in ('baseline', 'candidate'):
        assert overall[arm]['observed'] == 0 and overall[arm]['missing'] == 2
        assert (overall[arm]['active_min_s'], overall[arm]['active_max_s']) == (0, 6)
        assert overall[arm]['completed_elapsed_sum_s'] is overall[arm]['outlay_observed_cents'] is None
        assert overall[arm]['unclassified_s'] is None
    paired = overall['paired']
    assert (paired['active_delta_min_s'], paired['active_delta_max_s']) == (-6, 6)
    assert paired['common_elapsed_delta_s'] is paired['exact_active_delta_s'] is paired['outlay_delta_cents'] is None


def test_overlapping_group_denominators_and_source_order_cannot_change_census():
    value = inputs(['third', 'first', 'second'])
    value[0]['groups'] = [{'group_id': 'left', 'case_ids': ['first', 'second']},
                          {'group_id': 'right', 'case_ids': ['second', 'third']}]
    value[1]['journeys'].reverse()
    value[2]['journeys'] = [record for record in reversed(value[2]['journeys']) if record['case_id'] != 'second']
    report = review(value)
    assert [item['case_id'] for item in report['rows']] == ['third', 'first', 'second']
    assert scope(report)['planned'] == 3 and scope(report, 'left')['planned'] == scope(report, 'right')['planned'] == 2
    assert scope(report)['paired']['completion_losses'] == 1
    assert scope(report, 'left')['paired']['completion_losses'] == scope(report, 'right')['paired']['completion_losses'] == 1
    assert scope(report)['candidate']['missing'] == 1


@pytest.mark.parametrize('defect', ['overlap', 'reordered', 'clock-reset', 'zero-length', 'negative-start',
                                    'beyond-window', 'boolean-start', 'float-end', 'extra-channel', 'missing-channel'])
def test_malformed_intervals_are_rejected_not_sorted_truncated_or_merged(defect):
    value = inputs(baseline=[journey('one', 4, [activity('form', 0, 2), activity('wait', 2, 4)])])
    events = value[2]['journeys'][0]['activities']
    if defect == 'overlap':
        events[1]['start_s'] = 1
    elif defect == 'reordered':
        events.reverse()
    elif defect == 'clock-reset':
        events.append(activity('contact', 0, 1, 'phone'))
    elif defect == 'zero-length':
        events[0]['end_s'] = 0
    elif defect == 'negative-start':
        events[0]['start_s'] = -1
    elif defect == 'beyond-window':
        events[-1]['end_s'] = 5
    elif defect == 'boolean-start':
        events[0]['start_s'] = False
    elif defect == 'float-end':
        events[0]['end_s'] = 2.0
    elif defect == 'extra-channel':
        events[0]['channel'] = 'web'
    else:
        events[0]['kind'] = 'contact'
    with pytest.raises(ValueError):
        review(value)


@pytest.mark.parametrize('defect', ['duplicate', 'outside-census', 'ongoing-cutoff', 'negative-outlay',
                                    'boolean-outlay', 'float-outlay', 'wrong-arm', 'extra-field'])
def test_invalid_ledger_records_never_become_missing_data(defect):
    value = inputs()
    candidate = value[2]
    record = candidate['journeys'][0]
    if defect == 'duplicate':
        candidate['journeys'].append(deepcopy(record))
    elif defect == 'outside-census':
        record['case_id'] = 'unplanned'
    elif defect == 'ongoing-cutoff':
        record['state'] = 'ongoing'
    elif defect.endswith('outlay'):
        record['outlay_cents'] = {'negative-outlay': -1, 'boolean-outlay': True, 'float-outlay': 1.0}[defect]
    elif defect == 'wrong-arm':
        candidate['arm'] = 'baseline'
    else:
        record['saved_minutes'] = 10
    with pytest.raises(ValueError):
        review(value)


@pytest.mark.parametrize('defect', ['duplicate-id', 'unsafe-id', 'reserved-group', 'unknown-member', 'empty-group',
                                    'boolean-horizon', 'zero-horizon', 'oversized-horizon', 'unsupported-basis'])
def test_receiver_plan_scope_is_closed(defect):
    value = inputs()
    plan = value[0]
    if defect == 'duplicate-id':
        plan['case_ids'].append('one')
    elif defect == 'unsafe-id':
        plan['case_ids'] = ['../one']
    elif defect in ('reserved-group', 'unknown-member', 'empty-group'):
        plan['groups'] = [{'group_id': 'overall' if defect == 'reserved-group' else 'group',
                           'case_ids': [] if defect == 'empty-group' else ['other' if defect == 'unknown-member' else 'one']}]
    elif defect.endswith('horizon'):
        plan['horizon_s'] = {'boolean-horizon': True, 'zero-horizon': 0, 'oversized-horizon': 31536001}[defect]
    else:
        plan['basis'] = 'causally-proven'
    with pytest.raises(ValueError):
        review(value)


@pytest.mark.parametrize('position', [0, 1, 2])
def test_semantically_identical_byte_substitution_still_fails_independent_pins(position):
    raw = list(raw_inputs(inputs()))
    pin = sha(raw[0])
    raw[position] += b'\n'
    with pytest.raises(ValueError):
        review_burden(*raw, plan_sha256=pin)


@pytest.mark.parametrize('defect', ['duplicate-json-key', 'invalid-utf8', 'nonfinite', 'oversized'])
def test_strict_json_rejection_even_when_changed_bytes_are_correctly_pinned(defect):
    raw = list(raw_inputs(inputs()))
    if defect == 'duplicate-json-key':
        raw[2] = raw[2].replace(b'"arm": "candidate"', b'"arm": "candidate", "arm": "candidate"')
    elif defect == 'invalid-utf8':
        raw[2] = b'{"invalid":"\xff"}'
    elif defect == 'nonfinite':
        raw[2] = raw[2].replace(b'"outlay_cents": 0', b'"outlay_cents": NaN')
    else:
        raw[2] += b' ' * 2_000_001
    plan = json.loads(raw[0])
    plan['candidate_sha256'] = sha(raw[2])
    raw[0] = encoded(plan)
    with pytest.raises(ValueError):
        review_burden(*raw, plan_sha256=sha(raw[0]))


def test_recorded_basis_is_declared_and_review_performs_no_execution(monkeypatch):
    value = inputs()
    value[0]['basis'] = 'recorded_replay'

    def forbidden(*args, **kwargs):
        raise AssertionError('burden review must not execute or contact a service')

    monkeypatch.setattr(subprocess, 'Popen', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    report = review(value)
    assert report['basis'] == 'recorded_replay' and report['approval'] == 'not_assessed'
