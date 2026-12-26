"""Independent synthetic retests preserve defects, controls, and incomplete matching."""

from copy import deepcopy
import hashlib
import json
import socket
import subprocess

import pytest

from aau_harness.catalog_cli import main
from aau_harness.scrt_review import create_pack as create_native
from aau_harness.scrt_review import verify_pack as verify_native
from aau_harness.scrt_retest import create_pack, verify_pack


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + '\n').encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


@pytest.fixture(autouse=True)
def no_external_execution(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('supplied records must not execute or connect')
    monkeypatch.setattr(socket.socket, 'connect', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    monkeypatch.setattr(subprocess, 'run', forbidden)
    monkeypatch.setattr(subprocess, 'Popen', forbidden)


def native_inputs(results, version):
    condition = 'PRIVATE-CONDITION: keyboard operation on the full application'
    control = 'PRIVATE-CONTROL: visible focus remains available'
    scope = 'PRIVATE-SCOPE: complete synthetic application'
    rows = [{'TestID': 'PRIVATE-TEST-A' if index < 2 else 'PRIVATE-TEST-B',
             'CrtID': 'PRIVATE-CRITERION-A' if index < 2 else 'PRIVATE-CRITERION-B',
             'IssueNo': f'PRIVATE-ISSUE-{index}', 'TestCondition': condition if index < 2 else control,
             'TestResult': result, 'TesterComment': 'PRIVATE-COMMENT',
             'ImageSrc': '<img src="https://invalid.example/PRIVATE-IMAGE">'}
            for index, result in enumerate(results)]
    source = [{'Product': {'P_Name': 'PRIVATE-PRODUCT', 'P_Version': version}, 'System': {},
               'Tester': {'T_eval': 'Trusted Tester', 'T_evalMthd_Vrsn': 'v.5.1.3',
                          'T_scope': scope, 'T_cntc': 'PRIVATE-CONTACT'},
               'Standard': {}, 'FPCMapping': [], 'SuccessCriteria': [], 'Criteria': rows}]
    plan = {'plan_version': 'aau-scrt-plan/1.0', 'profile': 'scrt-tt5.1.3-json/1.0',
            'product_name': 'PRIVATE-PRODUCT', 'product_version': version,
            'scope_sha256': sha(scope.encode()), 'tests': [
                {'test_id': 'PRIVATE-TEST-A', 'criterion_id': 'PRIVATE-CRITERION-A',
                 'condition_sha256': sha(condition.encode()), 'occurrences': 2, 'allow_not_applicable': False},
                {'test_id': 'PRIVATE-TEST-B', 'criterion_id': 'PRIVATE-CRITERION-B',
                 'condition_sha256': sha(control.encode()), 'occurrences': 1, 'allow_not_applicable': False}]}
    return plan, source


@pytest.fixture
def packets(tmp_path):
    def build(*, before_change=None, after_change=None, matches=None,
              before_results=('Fail', 'Fail', 'Pass'), after_results=('Pass', 'Pass', 'Pass'),
              same_source=False):
        before_inputs = native_inputs(before_results, 'PRIVATE-VERSION-1')
        after_inputs = deepcopy(before_inputs) if same_source else native_inputs(after_results, 'PRIVATE-VERSION-2')
        controls = {}
        for side, inputs, change in (('before', before_inputs, before_change), ('after', after_inputs, after_change)):
            if change:
                change(*inputs)
            plan_raw, source_raw = map(encoded, inputs)
            controls[side] = {'plan_sha256': sha(plan_raw), 'source_sha256': sha(source_raw)}
            create_native(plan_raw, source_raw, tmp_path / side, plan_sha256=sha(plan_raw))
        plan = {'plan_version': 'aau-scrt-retest-plan/1.0', **controls,
                'matches': ([{'before_row': i, 'after_row': i} for i in range(3)] if matches is None else matches)}
        return plan, tmp_path / 'before', tmp_path / 'after'
    return build


def review(tmp_path, inputs):
    plan, before, after = inputs
    raw = encoded(plan)
    report = create_pack(raw, before, after, tmp_path / 'retest', plan_sha256=sha(raw))
    assert verify_pack(tmp_path / 'retest', plan_sha256=sha(raw)) == report
    assert report['conformance_decision'] == report['remediation_decision'] == 'not_assessed'
    assert report['status'] == ('no_retest_gaps' if report['exit_code'] == 0 else 'review_required')
    return report


def test_distinct_defects_and_control_retested_on_a_new_version(tmp_path, packets):
    inputs = packets()
    before = verify_native(inputs[1], plan_sha256=inputs[0]['before']['plan_sha256'])
    assert before['exit_code'] == 1 and before['findings'] == []
    assert verify_native(inputs[2], plan_sha256=inputs[0]['after']['plan_sha256'])['exit_code'] == 0
    report = review(tmp_path, inputs)
    assert report['exit_code'] == 0
    assert report['counts'] == {'baseline_failures': 2, 'recorded_retest_passes': 2,
                                'unresolved_failures': 0, 'regressions': 0, 'unmapped_before': 0,
                                'unmapped_after': 0, 'after_failures': 0}
    assert {(row['before_row'], row['after_row'], row['before_outcome'], row['after_outcome'])
            for row in report['rows']} == {(0, 0, 'reported_fail', 'reported_pass'),
                                           (1, 1, 'reported_fail', 'reported_pass'),
                                           (2, 2, 'reported_pass', 'reported_pass')}
    assert all(isinstance(row['status'], str) and row['status'] for row in report['rows'])


def test_one_to_one_mapping_can_follow_reordered_native_rows(tmp_path, packets):
    def reverse(plan, source):
        source[0]['Criteria'].reverse()
    inputs = packets(after_change=reverse,
                     matches=[{'before_row': i, 'after_row': 2 - i} for i in range(3)])
    report = review(tmp_path, inputs)
    assert report['exit_code'] == 0 and report['counts']['recorded_retest_passes'] == 2
    assert {(row['before_row'], row['after_row']) for row in report['rows']} == {(0, 2), (1, 1), (2, 0)}


@pytest.mark.parametrize('matches,unmapped,passes', [
    ([{'before_row': 0, 'after_row': 0}, {'before_row': 2, 'after_row': 2}], 1, 1),
    ([{'before_row': 0, 'after_row': 0}, {'before_row': 1, 'after_row': 1}], 1, 2), ([], 3, 0)])
def test_omitted_matches_keep_both_sides_and_unresolved_defects(tmp_path, packets, matches, unmapped, passes):
    report = review(tmp_path, packets(matches=matches))
    assert report['exit_code'] == 1
    assert report['counts']['unmapped_before'] == report['counts']['unmapped_after'] == unmapped
    assert report['counts']['recorded_retest_passes'] == passes
    assert report['counts']['unresolved_failures'] == 2 - passes
    assert sum(row['before_row'] is None for row in report['rows']) == unmapped
    assert sum(row['after_row'] is None for row in report['rows']) == unmapped
    assert all(row['before_outcome'] is None for row in report['rows'] if row['before_row'] is None)
    assert all(row['after_outcome'] is None for row in report['rows'] if row['after_row'] is None)


def test_allowed_not_applicable_does_not_close_a_formerly_failing_test(tmp_path, packets):
    def allow(plan, source):
        plan['tests'][0]['allow_not_applicable'] = True
    def after(plan, source):
        allow(plan, source)
        source[0]['Criteria'][0]['TestResult'] = 'Does Not Apply'
    inputs = packets(before_change=allow, after_change=after)
    assert verify_native(inputs[2], plan_sha256=inputs[0]['after']['plan_sha256'])['exit_code'] == 0
    report = review(tmp_path, inputs)
    assert report['exit_code'] == 1
    assert report['counts']['recorded_retest_passes'] == report['counts']['unresolved_failures'] == 1
    assert report['rows'][0]['after_outcome'] == 'reported_not_applicable'


@pytest.mark.parametrize('kind', ['condition', 'scope', 'test_id', 'criterion_id', 'product', 'method'])
def test_changed_context_or_identity_cannot_receive_fail_to_pass_credit(tmp_path, packets, kind):
    def change(plan, source):
        native = source[0]
        if kind == 'condition':
            for row in native['Criteria'][:2]:
                row['TestCondition'] += ' changed'
            plan['tests'][0]['condition_sha256'] = sha(native['Criteria'][0]['TestCondition'].encode())
        elif kind == 'scope':
            native['Tester']['T_scope'] += ' reduced'
            plan['scope_sha256'] = sha(native['Tester']['T_scope'].encode())
        elif kind in ('test_id', 'criterion_id'):
            field = 'TestID' if kind == 'test_id' else 'CrtID'
            for row in native['Criteria'][:2]:
                row[field] += '-different'
            plan['tests'][0][kind] = native['Criteria'][0][field]
        elif kind == 'product':
            native['Product']['P_Name'] = plan['product_name'] = 'DIFFERENT-PRODUCT'
        else:
            native['Tester']['T_evalMthd_Vrsn'] = 'different-method'
    report = review(tmp_path, packets(after_change=change))
    assert report['exit_code'] == 1 and report['counts']['recorded_retest_passes'] == 0
    assert report['counts']['unresolved_failures'] == 2


@pytest.mark.parametrize('kind', ['occurrences', 'applicability'])
def test_changed_receiver_controls_do_not_establish_closure(tmp_path, packets, kind):
    def change(plan, source):
        if kind == 'occurrences':
            source[0]['Criteria'].pop(1)
            plan['tests'][0]['occurrences'] = 1
        else:
            plan['tests'][0]['allow_not_applicable'] = True
    matches = ([{'before_row': 0, 'after_row': 0}, {'before_row': 2, 'after_row': 1}]
               if kind == 'occurrences' else None)
    inputs = packets(after_change=change, matches=matches)
    assert verify_native(inputs[2], plan_sha256=inputs[0]['after']['plan_sha256'])['exit_code'] == 0
    report = review(tmp_path, inputs)
    assert report['exit_code'] == 1 and report['counts']['recorded_retest_passes'] == 0


def test_regressed_control_is_not_cancelled_by_two_retested_defects(tmp_path, packets):
    report = review(tmp_path, packets(after_results=('Pass', 'Pass', 'Fail')))
    assert report['exit_code'] == 1
    assert report['counts']['regressions'] == report['counts']['after_failures'] == 1
    assert report['counts']['baseline_failures'] == 2


def test_lost_control_applicability_blocks_closure_even_with_all_defects_retested(tmp_path, packets):
    def allow(plan, source):
        plan['tests'][1]['allow_not_applicable'] = True
    def after(plan, source):
        allow(plan, source)
        source[0]['Criteria'][2]['TestResult'] = 'Does Not Apply'
    inputs = packets(before_change=allow, after_change=after)
    assert verify_native(inputs[2], plan_sha256=inputs[0]['after']['plan_sha256'])['exit_code'] == 0
    report = review(tmp_path, inputs)
    assert report['exit_code'] == 1 and report['counts']['recorded_retest_passes'] == 2
    assert report['counts']['unresolved_failures'] == report['counts']['after_failures'] == 0


def test_new_unpaired_failure_remains_visible(tmp_path, packets):
    def change(plan, source):
        row = deepcopy(source[0]['Criteria'][2])
        row.update(TestID='NEW-TEST', CrtID='NEW-CRITERION', IssueNo='NEW-ISSUE', TestResult='Fail')
        source[0]['Criteria'].append(row)
        control = deepcopy(plan['tests'][1])
        control.update(test_id='NEW-TEST', criterion_id='NEW-CRITERION')
        plan['tests'].append(control)
    report = review(tmp_path, packets(after_change=change))
    assert report['exit_code'] == 1
    assert report['counts']['unmapped_after'] == report['counts']['after_failures'] == 1
    assert any(row['before_row'] is None and row['after_row'] == 3
               and row['after_outcome'] == 'reported_fail' for row in report['rows'])


@pytest.mark.parametrize('case', ['no-baseline-defect', 'before-intake-gap', 'after-unknown', 'same-source'])
def test_clean_retest_requires_defects_and_otherwise_complete_intake(tmp_path, packets, case):
    if case == 'no-baseline-defect':
        inputs = packets(before_results=('Pass', 'Pass', 'Pass'))
    elif case == 'before-intake-gap':
        def positive_summary(plan, source):
            source[0]['SuccessCriteria'] = [{'CrtID': 'PRIVATE-CRITERION-A', 'ConformanceLvl': 'Supports'}]
        inputs = packets(before_change=positive_summary)
    elif case == 'after-unknown':
        inputs = packets(after_results=('Pass', 'Pass', 'Not Tested'))
    else:
        inputs = packets(same_source=True)
        assert (inputs[1] / 'source.json').read_bytes() == (inputs[2] / 'source.json').read_bytes()
    assert review(tmp_path, inputs)['exit_code'] == 1


@pytest.mark.parametrize('matches', [
    [{'before_row': 0, 'after_row': 0}, {'before_row': 1, 'after_row': 0}],
    [{'before_row': 0, 'after_row': 0}, {'before_row': 0, 'after_row': 1}],
    [{'before_row': 0, 'after_row': 0}, {'before_row': 0, 'after_row': 0}],
    [{'before_row': True, 'after_row': 0}], [{'before_row': 0, 'after_row': False}],
    [{'before_row': -1, 'after_row': 0}], [{'before_row': 0, 'after_row': -1}],
    [{'before_row': 3, 'after_row': 0}], [{'before_row': 0, 'after_row': 3}],
    [{'before_row': '0', 'after_row': 0}], [{'before_row': 0, 'after_row': 0.0}],
    [{'before_row': 0}], [{'before_row': 0, 'after_row': 0, 'extra': True}],
])
def test_two_defects_cannot_share_one_pass_and_bad_assignments_are_rejected(tmp_path, packets, matches):
    plan, before, after = packets(matches=matches)
    raw = encoded(plan)
    with pytest.raises(ValueError):
        create_pack(raw, before, after, tmp_path / 'bad', plan_sha256=sha(raw))
    assert not (tmp_path / 'bad').exists()


@pytest.mark.parametrize('side', ['before', 'after'])
@pytest.mark.parametrize('pin', ['plan_sha256', 'source_sha256'])
@pytest.mark.parametrize('change', ['wrong', 'missing', 'crossed'])
def test_all_four_independent_input_pins_are_required(tmp_path, packets, side, pin, change):
    plan, before, after = packets()
    if change == 'missing':
        del plan[side][pin]
    else:
        plan[side][pin] = ('0' * 64 if change == 'wrong' else plan['after' if side == 'before' else 'before'][pin])
    raw = encoded(plan)
    with pytest.raises(ValueError):
        create_pack(raw, before, after, tmp_path / 'bad', plan_sha256=sha(raw))
    assert not (tmp_path / 'bad').exists()


@pytest.mark.parametrize('side', ['before', 'after'])
@pytest.mark.parametrize('member', ['plan.json', 'source.json', 'report.json', 'review.html', 'manifest.json'])
def test_mismatched_native_packet_bytes_are_not_retest_evidence(tmp_path, packets, side, member):
    plan, before, after = packets()
    target = (before if side == 'before' else after) / member
    target.write_bytes(target.read_bytes() + b' ')
    if member in ('plan.json', 'source.json'):
        plan[side]['plan_sha256' if member == 'plan.json' else 'source_sha256'] = sha(target.read_bytes())
    raw = encoded(plan)
    with pytest.raises(ValueError):
        create_pack(raw, before, after, tmp_path / 'bad', plan_sha256=sha(raw))


def test_full_native_bytes_retained_but_source_text_and_ids_not_rendered(tmp_path, packets):
    inputs = packets()
    review(tmp_path, inputs)
    destination = tmp_path / 'retest'
    assert {p.name for p in destination.iterdir()} == {'before', 'after', 'plan.json', 'report.json',
                                                     'review.html', 'manifest.json'}
    for side, original in zip(('before', 'after'), inputs[1:]):
        assert {p.name: p.read_bytes() for p in (destination / side).iterdir()} == {
            p.name: p.read_bytes() for p in original.iterdir()}
    html = (destination / 'review.html').read_text()
    assert 'PRIVATE-' not in html and 'invalid.example' not in html
    assert '<script' not in html.lower() and '<img' not in html.lower()


def test_every_retained_member_is_replayed_and_overwrite_is_refused(tmp_path, packets):
    inputs = packets()
    review(tmp_path, inputs)
    destination = tmp_path / 'retest'
    raw = encoded(inputs[0])
    pin = sha(raw)
    originals = {p.relative_to(destination): p.read_bytes() for p in destination.rglob('*') if p.is_file()}
    assert len(originals) == 14
    for name, content in originals.items():
        (destination / name).write_bytes(content + b' ')
        with pytest.raises(ValueError):
            verify_pack(destination, plan_sha256=pin)
        (destination / name).write_bytes(content)
    with pytest.raises(ValueError):
        create_pack(raw, *inputs[1:], destination, plan_sha256=pin)
    assert originals == {p.relative_to(destination): p.read_bytes() for p in destination.rglob('*') if p.is_file()}
    (destination / 'unexpected.txt').write_text('unexpected')
    with pytest.raises(ValueError):
        verify_pack(destination, plan_sha256=pin)


def test_rehashing_a_forged_success_does_not_make_it_replay(tmp_path, packets):
    inputs = packets(after_results=('Pass', 'Pass', 'Fail'))
    report = review(tmp_path, inputs)
    report['exit_code'] = 0
    report['status'] = 'no_retest_gaps'
    report['counts']['regressions'] = report['counts']['after_failures'] = 0
    destination = tmp_path / 'retest'
    report_raw = encoded(report)
    (destination / 'report.json').write_bytes(report_raw)
    manifest = json.loads((destination / 'manifest.json').read_bytes())
    manifest['files_sha256']['report.json'] = sha(report_raw)
    (destination / 'manifest.json').write_bytes(encoded(manifest))
    with pytest.raises(ValueError):
        verify_pack(destination, plan_sha256=sha(encoded(inputs[0])))


@pytest.mark.parametrize('kind', ['wrong-pin', 'extra-key', 'duplicate-key', 'nonfinite', 'invalid-utf8', 'oversized'])
def test_invalid_retest_controls_fail_closed(tmp_path, packets, kind):
    plan, before, after = packets()
    raw = encoded(plan)
    if kind == 'extra-key':
        raw = encoded({**plan, 'extra': 'not allowed'})
    elif kind == 'duplicate-key':
        raw = raw.replace(b'"matches":', b'"matches": [], "matches":', 1)
    elif kind == 'nonfinite':
        raw = raw.replace(b'"before_row": 0', b'"before_row": NaN', 1)
    elif kind == 'invalid-utf8':
        raw += b'\xff'
    elif kind == 'oversized':
        raw += b' ' * 2_000_001
    with pytest.raises(ValueError):
        create_pack(raw, before, after, tmp_path / 'bad', plan_sha256='0' * 64 if kind == 'wrong-pin' else sha(raw))


@pytest.mark.parametrize('adverse', [False, True])
def test_cli_native_zero_one_and_invalid_pin_two_are_distinct(tmp_path, packets, adverse):
    plan, before, after = packets(after_results=('Pass', 'Pass', 'Fail') if adverse else ('Pass', 'Pass', 'Pass'))
    raw = encoded(plan)
    control = tmp_path / 'control.json'
    control.write_bytes(raw)
    destination = tmp_path / 'cli-retest'
    create = ['scrt-retest', 'create', str(control), str(before), str(after), '--plan-sha256', sha(raw),
              '--out', str(destination)]
    assert main(create) == int(adverse)
    assert main(['scrt-retest', 'verify', str(destination), '--plan-sha256', sha(raw)]) == int(adverse)
    assert main(['scrt-retest', 'verify', str(destination), '--plan-sha256', '0' * 64]) == 2
    assert main(create) == 2
