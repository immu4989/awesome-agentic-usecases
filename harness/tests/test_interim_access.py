"""Independent interval and request-clock oracles for recorded interim access."""

from copy import deepcopy
import json
import random
import shutil
import socket
import subprocess

import pytest

from aau_harness.agent_bom import digest, rendered
from aau_harness.interim_access import create_pack, main, review_access, verify_pack


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def deny(*args, **kwargs):
        raise AssertionError('review attempted external execution or network')
    for owner, name in ((socket.socket, 'connect'), (socket, 'create_connection'),
                        (subprocess, 'run'), (subprocess, 'Popen')):
        monkeypatch.setattr(owner, name, deny)


def span(identity, route, start, end, state, task='service'):
    return {'record_id': identity, 'task_id': task, 'route_id': route,
            'start_s': start, 'end_s': end, 'state': state}


def inputs():
    plan = {'plan_version': 'aau-interim-access-plan/1.0', 'origin': 'Synthetic elapsed-clock origin',
            'cutoff_s': 40, 'tasks': [{'task_id': 'service', 'required_intervals': [{'start_s': 0, 'end_s': 40}],
            'route_ids': ['phone', 'desk'], 'acknowledgement_target_s': 10, 'fulfilment_target_s': 20}]}
    records = {'records_version': 'aau-interim-access-records/1.0', 'origin': plan['origin'], 'cutoff_s': 40,
               'availability': [span('a', 'phone', 0, 40, 'available'), span('b', 'desk', 0, 40, 'unavailable')],
               'request_census': [{'task_id': 'service', 'request_ids': []}], 'requests': []}
    return plan, records


def request(records, *, requested=1, acknowledged=2, fulfilled=3, route='phone'):
    records['request_census'] = [{'task_id': 'service', 'request_ids': ['request-1']}]
    records['requests'] = [{'request_id': 'request-1', 'task_id': 'service', 'route_id': route,
                            'requested_s': requested, 'acknowledged_s': acknowledged, 'fulfilled_s': fulfilled}]


def arguments(plan, records):
    a, b = rendered(plan), rendered(records)
    return a, b, {'plan_sha256': digest(a), 'records_sha256': digest(b)}


def assess(plan, records):
    a, b, pins = arguments(plan, records)
    return review_access(a, b, **pins)


def pack(tmp_path, plan=None, records=None):
    if plan is None:
        plan, records = inputs()
    a, b, pins = arguments(plan, records)
    result = create_pack(a, b, tmp_path, **pins)
    assert verify_pack(tmp_path, **pins) == result
    return result, pins


def test_identical_overlap_unions_once_and_coverage_does_not_follow_one_success():
    plan, records = inputs()
    request(records)
    records['availability'] = [span('a', 'phone', 0, 6, 'available'), span('b', 'phone', 4, 8, 'available'),
                               span('c', 'phone', 8, 40, 'unavailable'), span('d', 'desk', 0, 40, 'unavailable')]
    report = assess(plan, records)
    assert report['counts']['covered_task_seconds'] == 8
    assert report['counts']['gap_task_seconds'] == 32
    assert report['counts']['required_task_seconds'] == 40
    assert report['counts']['fulfilment']['on_time'] == 1 and report['exit_code'] == 1
    assert report['tasks'][0]['routes'][0]['available_s'] == 8
    records['availability'].reverse()
    reordered = assess(plan, records)
    assert reordered['tasks'] == report['tasks'] and reordered['counts'] == report['counts']


@pytest.mark.parametrize('state', ['missing', 'unknown', 'conflict'])
def test_an_available_route_never_hides_another_routes_unresolved_evidence(state):
    plan, records = inputs()
    records['availability'] = records['availability'][:1]
    if state != 'missing':
        records['availability'].append(span('b', 'desk', 0, 40, 'unknown' if state == 'unknown' else 'available'))
    if state == 'conflict':
        records['availability'].append(span('c', 'desk', 0, 40, 'unavailable'))
    report = assess(plan, records)
    task = report['tasks'][0]
    assert task['covered_s'] == 40 and task['gap_s'] == task['unknown_s'] == task['conflict_s'] == 0
    assert task['unresolved_route_evidence'] is True and report['exit_code'] == 1
    key = {'missing': 'missing_evidence_s', 'unknown': 'recorded_unknown_s', 'conflict': 'conflict_s'}[state]
    assert task['routes'][1][key] == 40


def test_partial_recording_is_unknown_not_an_outage_and_no_point_extrapolation():
    plan, records = inputs()
    records['availability'] = [span('a', 'phone', 0, 1, 'available'), span('b', 'phone', 39, 40, 'available'),
                               span('c', 'desk', 0, 40, 'unavailable')]
    report = assess(plan, records)
    assert report['counts']['covered_task_seconds'] == 2
    assert report['counts']['unknown_task_seconds'] == 38
    assert report['counts']['gap_task_seconds'] == 0


def test_integer_second_oracle_for_overlaps_conflicts_and_disjoint_required_windows():
    rng = random.Random(804)
    for _ in range(25):
        plan, records = inputs()
        plan['tasks'][0]['required_intervals'] = [{'start_s': 0, 'end_s': 5}, {'start_s': 7, 'end_s': 10}]
        records['availability'] = []
        for i in range(12):
            left = rng.randrange(10)
            records['availability'].append(span(f'r-{i}', rng.choice(['phone', 'desk']), left,
                                                rng.randrange(left + 1, 11), rng.choice(['available', 'unavailable', 'unknown'])))
        expected = dict.fromkeys(('covered_s', 'gap_s', 'unknown_s', 'conflict_s'), 0)
        for second in [*range(5), *range(7, 10)]:
            states = []
            for route in ('phone', 'desk'):
                observed = {r['state'] for r in records['availability']
                            if r['route_id'] == route and r['start_s'] <= second < r['end_s']}
                states.append('conflict' if len(observed) > 1 else next(iter(observed)) if observed else 'unknown')
            state = ('covered' if 'available' in states else 'conflict' if 'conflict' in states
                     else 'unknown' if 'unknown' in states else 'gap')
            expected[state + '_s'] += 1
        task = assess(plan, records)['tasks'][0]
        assert {key: task[key] for key in expected} == expected
        assert sum(expected.values()) == task['required_s'] == 8
        for route in task['routes']:
            assert sum(route[key] for key in ('available_s', 'unavailable_s', 'unknown_s', 'conflict_s')) == 8


@pytest.mark.parametrize('census,expected', [([], 'unverified'),
    ([{'task_id': 'service', 'request_ids': None}], 'unverified'),
    ([{'task_id': 'service', 'request_ids': []}], 'recorded_zero')])
def test_missing_census_is_not_explicit_recorded_zero(census, expected):
    plan, records = inputs()
    records['request_census'] = census
    report = assess(plan, records)
    assert report['tasks'][0]['request_census']['status'] == expected
    assert report['exit_code'] == int(expected != 'recorded_zero')
    assert report['request_census_completeness'] == 'not_assessed'


@pytest.mark.parametrize('problem', ['missing-record', 'extra-record', 'wrong-task'])
def test_request_register_is_reconciled_not_trusted_as_a_success_count(problem):
    plan, records = inputs()
    request(records)
    if problem == 'missing-record':
        records['requests'] = []
    elif problem == 'extra-record':
        records['request_census'][0]['request_ids'] = []
    else:
        records['requests'][0]['task_id'] = 'other-task'
    report = assess(plan, records)
    assert report['exit_code'] == 1 and report['counts']['request_rows'] == 1
    assert report['tasks'][0]['request_census']['status'] == 'conflicting'
    assert report['requests'][0]['flags']
    if problem == 'missing-record':
        assert report['counts']['missing_request_records'] == 1
        assert report['requests'][0]['fulfilment'] == {'status': 'unverified', 'due_s': None, 'elapsed_s': None}


@pytest.mark.parametrize('ack,fulfil,cutoff,ack_status,fulfil_status', [
    (30, 40, 40, 'on_time', 'on_time'), (31, 40, 40, 'late', 'on_time'),
    (30, 41, 41, 'on_time', 'late'), (None, None, 30, 'pending', 'pending'),
    (None, None, 31, 'overdue', 'pending'), (None, None, 40, 'overdue', 'pending'),
    (None, None, 41, 'overdue', 'overdue'), (None, 40, 40, 'overdue', 'on_time'),
    (30, None, 40, 'on_time', 'pending'), (19, 40, 40, 'unverified', 'on_time'),
    (35, 30, 40, 'unverified', 'unverified')])
def test_deadline_equality_and_independent_event_clocks(ack, fulfil, cutoff, ack_status, fulfil_status):
    plan, records = inputs()
    plan['cutoff_s'] = records['cutoff_s'] = cutoff
    plan['tasks'][0]['required_intervals'][0]['end_s'] = cutoff
    for row in records['availability']:
        row['end_s'] = cutoff
    request(records, requested=20, acknowledged=ack, fulfilled=fulfil)
    report = assess(plan, records)
    row = report['requests'][0]
    assert row['acknowledgement']['status'] == ack_status and row['acknowledgement']['due_s'] == 30
    assert row['fulfilment']['status'] == fulfil_status and row['fulfilment']['due_s'] == 40
    assert report['exit_code'] == int((ack_status, fulfil_status) != ('on_time', 'on_time'))


def test_intake_on_unavailable_route_is_not_cleared_by_an_available_alternative():
    plan, records = inputs()
    records['availability'][0]['state'] = 'unavailable'
    records['availability'][1]['state'] = 'available'
    request(records)
    report = assess(plan, records)
    assert report['tasks'][0]['covered_s'] == 40 and report['tasks'][0]['unresolved_route_evidence'] is False
    row = report['requests'][0]
    assert row['intake_scope'] == 'required' and row['intake_availability'] == 'unavailable'
    assert 'intake_route_unavailable' in row['flags'] and report['exit_code'] == 1


@pytest.mark.parametrize('instant', [40, 45])
def test_outside_required_periods_does_not_create_an_unapproved_deadline_obligation(instant):
    plan, records = inputs()
    plan['cutoff_s'] = records['cutoff_s'] = 50
    request(records, requested=instant, acknowledged=None, fulfilled=None, route='outside-plan-route')
    report = assess(plan, records)
    row = report['requests'][0]
    assert row['intake_scope'] == 'not_required' and row['intake_availability'] == 'not_assessed'
    assert row['acknowledgement']['status'] == row['fulfilment']['status'] == 'not_assessed'
    assert row['flags'] == [] and report['exit_code'] == 0


def test_other_tasks_or_unapproved_routes_do_not_supply_coverage():
    plan, records = inputs()
    records['availability'] = [span('a', 'phone', 0, 40, 'available', task='other'),
                               span('b', 'unapproved-route', 0, 40, 'available')]
    report = assess(plan, records)
    assert report['tasks'][0]['unknown_s'] == 40 and report['tasks'][0]['covered_s'] == 0
    assert len(report['unmapped_availability']) == 2 and report['exit_code'] == 1


@pytest.mark.parametrize('defect', ['origin', 'cutoff', 'boolean-cutoff', 'horizon-cap', 'overlap', 'unordered',
                                  'zero-interval', 'float-time', 'unknown-field', 'duplicate-record',
                                  'duplicate-request', 'duplicate-census', 'negative-event', 'future-event'])
def test_invalid_controls_or_record_contract_reject_before_creating_output(tmp_path, defect):
    plan, records = inputs()
    if defect == 'origin':
        records['origin'] = 'Different clock'
    elif defect == 'cutoff':
        records['cutoff_s'] = 39
    elif defect == 'boolean-cutoff':
        plan['cutoff_s'] = True
    elif defect == 'horizon-cap':
        plan['cutoff_s'] = 31_536_001
    elif defect in ('overlap', 'unordered'):
        plan['tasks'][0]['required_intervals'].append({'start_s': 20 if defect == 'overlap' else 0, 'end_s': 30})
    elif defect == 'zero-interval':
        records['availability'][0]['end_s'] = 0
    elif defect == 'float-time':
        records['availability'][0]['start_s'] = 0.0
    elif defect == 'unknown-field':
        plan['approved'] = True
    elif defect == 'duplicate-record':
        records['availability'].append(deepcopy(records['availability'][0]))
    else:
        request(records)
        if defect == 'duplicate-request':
            records['requests'].append(deepcopy(records['requests'][0]))
        elif defect == 'duplicate-census':
            records['request_census'][0]['request_ids'].append('request-1')
        else:
            records['requests'][0]['acknowledged_s'] = -1 if defect == 'negative-event' else 41
    a, b, pins = arguments(plan, records)
    with pytest.raises(ValueError):
        create_pack(a, b, tmp_path / 'rejected', **pins)
    assert not (tmp_path / 'rejected').exists()


@pytest.mark.parametrize('field,limit', [('availability', 1000), ('requests', 500), ('request_census', 20)])
def test_record_limits_are_not_silently_truncated(field, limit):
    plan, records = inputs()
    records[field] = [{}] * (limit + 1)
    with pytest.raises(ValueError):
        assess(plan, records)


def test_json_duplicates_finite_values_and_pin_controls(tmp_path):
    a, b, pins = arguments(*inputs())
    for raw in (a.replace(b'{', b'{"cutoff_s":40,', 1), a.replace(b'40', b'NaN', 1), a.decode().encode('utf-16')):
        with pytest.raises(ValueError):
            create_pack(raw, b, tmp_path / 'invalid', plan_sha256=digest(raw), records_sha256=pins['records_sha256'])
    for changed in ('plan_sha256', 'records_sha256'):
        with pytest.raises(ValueError):
            create_pack(a, b, tmp_path / 'invalid', **{**pins, changed: '0' * 64})
    assert not (tmp_path / 'invalid').exists()


@pytest.mark.parametrize('defect', ['report', 'records', 'html', 'extra-file', 'empty-directory', 'missing-source'])
def test_passive_replay_rejects_rehashed_tamper_or_inventory_changes(tmp_path, defect):
    target = tmp_path / 'pack'
    _, pins = pack(target)
    if defect in ('report', 'records'):
        path = target / (defect + '.json')
        value = json.loads(path.read_bytes())
        if defect == 'report':
            value['counts']['required_task_seconds'] = 1
        else:
            value['availability'][0]['state'] = 'unavailable'
        path.write_bytes(rendered(value))
    elif defect == 'html':
        (target / 'review.html').write_text('<p>A favorable invented result</p>')
    elif defect == 'extra-file':
        (target / 'run.py').write_text('raise RuntimeError("must not execute")')
    elif defect == 'empty-directory':
        (target / 'extra').mkdir()
    else:
        (target / 'records.json').unlink()
    manifest = json.loads((target / 'manifest.json').read_bytes())
    manifest['files_sha256'] = {p.name: digest(p.read_bytes()) for p in target.iterdir()
                                if p.is_file() and p.name != 'manifest.json'}
    (target / 'manifest.json').write_bytes(rendered(manifest))
    with pytest.raises(ValueError):
        verify_pack(target, **pins)


def test_local_report_html_and_transfer_keep_sources_and_unknowns(tmp_path):
    plan, records = inputs()
    plan['origin'] = records['origin'] = '<img src=x onerror=alert(1)>'
    records['request_census'] = []
    result, pins = pack(tmp_path / 'first', plan, records)
    assert result['exit_code'] == 1
    html = (tmp_path / 'first/review.html').read_text()
    assert '<script' not in html and '<img' not in html and '&lt;img' in html
    assert html.count('<main>') == 1 and html.count('<h1>') == 1
    assert 'class="report-nav"' in html
    for fragment in ('coverage', 'routes', 'requests', 'boundaries'):
        assert f'href="#{fragment}"' in html and f'id="{fragment}" tabindex="-1"' in html
    assert 'unverified' in html and 'task-seconds' in html and 'route-seconds' in html
    moved = shutil.copytree(tmp_path / 'first', tmp_path / 'moved')
    assert verify_pack(moved, **pins) == result
    assert (moved / 'plan.json').read_bytes() == rendered(plan)
    assert (moved / 'records.json').read_bytes() == rendered(records)
    with pytest.raises(ValueError):
        create_pack(rendered(plan), rendered(records), moved, **pins)


def test_cli_success_adversity_wrong_pin_and_repeated_controls(tmp_path):
    plan, records = inputs()
    a, b, pins = arguments(plan, records)
    (tmp_path / 'plan.json').write_bytes(a)
    (tmp_path / 'records.json').write_bytes(b)
    flags = ['--plan-sha256', pins['plan_sha256'], '--records-sha256', pins['records_sha256']]
    command = ['create', str(tmp_path / 'plan.json'), str(tmp_path / 'records.json'), *flags,
               '--out', str(tmp_path / 'pack')]
    assert main(command) == 0 and main(command) == 2
    verification = ['verify', str(tmp_path / 'pack'), *flags]
    assert main(verification) == 0
    for flag, pin in (('--plan-sha256', pins['plan_sha256']), ('--records-sha256', pins['records_sha256'])):
        assert main([*verification, flag, pin]) == 2
        assert main([*verification, flag, '0' * 64]) == 2
    assert main(['verify', str(tmp_path / 'pack'), '--plan-sha256', pins['plan_sha256'], '--records-sha256', '0' * 64]) == 2
    records['request_census'] = []
    b = rendered(records)
    (tmp_path / 'records.json').write_bytes(b)
    assert main(['create', str(tmp_path / 'plan.json'), str(tmp_path / 'records.json'),
                 '--plan-sha256', pins['plan_sha256'], '--records-sha256', digest(b),
                 '--out', str(tmp_path / 'adverse')]) == 1


def test_linked_member_is_rejected_without_following_it(tmp_path):
    target = tmp_path / 'pack'
    _, pins = pack(target)
    actual = tmp_path / 'outside-records.json'
    (target / 'records.json').rename(actual)
    try:
        (target / 'records.json').symlink_to(actual)
    except (OSError, NotImplementedError):
        pytest.skip('symlinks unavailable')
    with pytest.raises(ValueError):
        verify_pack(target, **pins)
