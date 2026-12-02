from copy import deepcopy
from collections import Counter
import json
from pathlib import Path
import socket
import subprocess

import pytest

from aau_harness.agent_bom import digest, rendered, MAX_JSON_BYTES
from aau_harness.catalog_cli import main
from aau_harness.scrt_demo import create_demo, demo_inputs
from aau_harness.scrt_review import PROFILE, create_pack, payloads, review, text_hash, verify_pack


def run(plan, source):
    raw = rendered(plan)
    return review(raw, rendered(source), plan_sha256=digest(raw))


def codes(report):
    return {f['code'] for f in report['findings']}


def test_reported_pass_is_not_conformance():
    plan, source = demo_inputs()
    report = run(plan, source)
    assert report['exit_code'] == 0 and report['conformance_decision'] == 'not_assessed'
    assert report['record_counts']['reported_pass'] == 1


@pytest.mark.parametrize('value,outcome,exit_code', [('Fail', 'reported_fail', 1), ('Pass', 'reported_pass', 0),
    ('Not Tested', 'not_tested', 1), ('Does Not Apply', 'reported_not_applicable', 1),
    ('', 'unknown', 1), ('undefined', 'unknown', 1), ('No Selection', 'unknown', 1),
    (None, 'unknown', 1), (True, 'unknown', 1), ({'pass': True}, 'unknown', 1)])
def test_native_statuses_remain_distinct(value, outcome, exit_code):
    plan, source = demo_inputs()
    source[0]['Criteria'][0]['TestResult'] = value
    report = run(plan, source)
    assert report['records'][0]['outcome'] == outcome and report['exit_code'] == exit_code
    if outcome in ('reported_fail', 'not_tested', 'unknown'):
        assert 'positive_summary_with_counterevidence_or_gaps' in codes(report)


def test_absent_result_and_absent_test_do_not_pass():
    for missing_row in (False, True):
        plan, source = demo_inputs()
        if missing_row:
            source[0]['Criteria'] = []
        else:
            source[0]['Criteria'][0].pop('TestResult')
        report = run(plan, source)
        assert report['exit_code'] == 1
        assert 'positive_summary_with_counterevidence_or_gaps' in codes(report)
        assert report['coverage'][0]['observed_occurrences'] == int(not missing_row)


def test_applicability_is_never_added_to_passes():
    plan, source = demo_inputs()
    plan['tests'][0]['allow_not_applicable'] = True
    source[0]['Criteria'][0]['TestResult'] = 'Does Not Apply'
    source[0]['SuccessCriteria'][0]['ConformanceLvl'] = 'Not Applicable'
    report = run(plan, source)
    assert report['exit_code'] == 0 and report['record_counts']['reported_pass'] == 0
    assert report['record_counts']['reported_not_applicable'] == 1


def test_multiple_issues_allowed_only_with_expected_count_and_distinct_issue_numbers():
    plan, source = demo_inputs()
    row = deepcopy(source[0]['Criteria'][0])
    row['IssueNo'] = '1'
    source[0]['Criteria'].append(row)
    assert 'planned_occurrence_count_mismatch' in codes(run(plan, source))
    plan['tests'][0]['occurrences'] = 2
    assert run(plan, source)['exit_code'] == 0
    row['IssueNo'] = '0'
    assert 'issue_number_missing_or_reused' in codes(run(plan, source))


def test_unplanned_failure_cannot_be_hidden_by_scope_filter():
    plan, source = demo_inputs()
    row = deepcopy(source[0]['Criteria'][0])
    row.update(TestID='extra', IssueNo='extra', TestResult='Fail')
    source[0]['Criteria'].append(row)
    report = run(plan, source)
    assert report['record_counts']['reported_fail'] == 1 and len(report['records']) == 2
    assert 'test_outside_plan' in codes(report) and report['exit_code'] == 1


@pytest.mark.parametrize('section,field,value,code', [
    ('Product', 'P_Name', 'wrong', 'product_P_Name_mismatch'),
    ('Product', 'P_Version', 'wrong', 'product_P_Version_mismatch'),
    ('Tester', 'T_eval', 'Other method', 'method_profile_mismatch'),
    ('Tester', 'T_evalMthd_Vrsn', 'newer', 'method_profile_mismatch'),
    ('Tester', 'T_scope', 'different scope', 'declared_scope_mismatch_or_missing'),
    ('Tester', 'T_scope', None, 'declared_scope_mismatch_or_missing')])
def test_native_context_must_match_receiving_controls(section, field, value, code):
    plan, source = demo_inputs()
    source[0][section][field] = value
    report = run(plan, source)
    assert code in codes(report) and report['exit_code'] == 1


def test_exact_condition_and_native_id_whitespace_are_not_normalized():
    plan, source = demo_inputs()
    source[0]['Criteria'][0]['TestCondition'] += ' '
    assert 'test_condition_changed' in codes(run(plan, source))
    plan, source = demo_inputs()
    source[0]['Criteria'][0]['TestID'] = ' 1.A'
    assert 'test_outside_plan' in codes(run(plan, source))
    plan['tests'][0]['test_id'] = ' 1.A'
    assert run(plan, source)['exit_code'] == 0
    assert text_hash('é') != text_hash('e\u0301')


def test_conflicting_summary_labels_retained_without_selecting_a_winner():
    plan, source = demo_inputs()
    source[0]['SuccessCriteria'].append({'CrtID': 'synthetic-criterion', 'ConformanceLvl': 'Does Not Support'})
    report = run(plan, source)
    assert len(report['declared_summaries']) == 2
    assert report['conflicting_summary_criteria'] == ['synthetic-criterion']
    assert report['conformance_decision'] == 'not_assessed' and report['exit_code'] == 1


@pytest.mark.parametrize('change', [lambda p: p.update(profile='other'), lambda p: p.update(tests=[]),
    lambda p: p['tests'].append(deepcopy(p['tests'][0])), lambda p: p['tests'][0].update(occurrences=True),
    lambda p: p['tests'][0].update(occurrences=101), lambda p: p['tests'][0].update(allow_not_applicable=1),
    lambda p: p['tests'][0].update(condition_sha256='no'), lambda p: p.update(scope_sha256='no'),
    lambda p: p.update(product_name=''), lambda p: p.update(unexpected='value')])
def test_bad_plans_rejected(change):
    plan, source = demo_inputs()
    change(plan)
    with pytest.raises(ValueError):
        run(plan, source)


@pytest.mark.parametrize('change', [lambda s: s.append(deepcopy(s[0])), lambda s: s[0].pop('Standard'),
    lambda s: s[0].update(Criteria={}), lambda s: s[0].update(Tester=[]),
    lambda s: s[0]['Criteria'][0].update(TestID=None), lambda s: s[0]['Criteria'][0].update(TestCondition=''),
    lambda s: s[0]['SuccessCriteria'][0].update(ConformanceLvl=None), lambda s: s[0].update(FPCMapping=None)])
def test_bad_source_structure_rejected(change):
    plan, source = demo_inputs()
    change(source)
    with pytest.raises(ValueError):
        run(plan, source)


def test_missing_or_changed_plan_pin_duplicate_keys_and_oversized_input_rejected():
    plan, source = demo_inputs()
    raw = rendered(plan)
    with pytest.raises(ValueError):
        review(raw, rendered(source), plan_sha256='0' * 64)
    for bad in (b'[{"Criteria":[],"Criteria":[]}]', b'x' * (MAX_JSON_BYTES + 1)):
        with pytest.raises(ValueError):
            review(raw, bad, plan_sha256=digest(raw))


def test_original_sensitive_fields_retained_but_not_rendered():
    plan, source = demo_inputs()
    source[0]['Tester']['T_cntc'] = 'private-contact-marker'
    source[0]['Criteria'][0]['ImageSrc'] = '<svg>private-image-marker</svg>'
    source[0]['Criteria'][0]['TesterComment'] = 'private-comment-marker'
    source[0]['SuccessCriteria'][0]['ConformanceLvl'] = '<script>alert(1)</script>'
    raw = rendered(plan)
    _, files = payloads(raw, rendered(source), plan_sha256=digest(raw))
    assert files['source.json'] == rendered(source)
    html = files['review.html'].decode()
    assert '<script>' not in html and '&lt;script&gt;' in html
    assert all(marker not in html for marker in ('private-contact-marker', 'private-image-marker', 'private-comment-marker'))


def test_pack_roundtrip_every_member_tamper_and_overwrite_refusal(tmp_path):
    plan, source = demo_inputs()
    raw, pin = rendered(plan), digest(rendered(plan))
    packet = tmp_path / 'packet'
    create_pack(raw, rendered(source), packet, plan_sha256=pin)
    assert verify_pack(packet, plan_sha256=pin)['exit_code'] == 0
    originals = {p.name: p.read_bytes() for p in packet.iterdir()}
    for name, content in originals.items():
        (packet / name).write_bytes(content + b' ')
        with pytest.raises(ValueError):
            verify_pack(packet, plan_sha256=pin)
        (packet / name).write_bytes(content)
    with pytest.raises(ValueError):
        create_pack(raw, rendered(source), packet, plan_sha256=pin)
    assert {p.name: p.read_bytes() for p in packet.iterdir()} == originals
    (packet / 'extra').write_text('extra')
    with pytest.raises(ValueError):
        verify_pack(packet, plan_sha256=pin)


def test_cli_offline_demo_and_failure_exit_codes(tmp_path, monkeypatch):
    def deny(*args, **kwargs):
        raise AssertionError('external operation')
    monkeypatch.setattr(socket.socket, 'connect', deny)
    monkeypatch.setattr(subprocess, 'Popen', deny)
    out = tmp_path / 'demo'
    assert main(['scrt-review', 'demo', '--out', str(out)]) == 0
    assert main(['scrt-review', 'demo', '--out', str(out)]) == 2
    for packet in (p for p in out.iterdir() if p.is_dir()):
        pin = digest((packet / 'plan.json').read_bytes())
        expected = int(packet.name not in ('recorded-pass', 'planned-multiple-issues'))
        assert main(['scrt-review', 'verify', str(packet), '--plan-sha256', pin]) == expected
    assert main(['scrt-review', 'verify', str(packet), '--plan-sha256', '0' * 64]) == 2
    with pytest.raises(ValueError):
        create_demo(out)


def test_actual_native_export_preserves_all_61_records_and_blank_results():
    raw = (Path(__file__).parent / 'fixtures/scrt/native-mixed-tt5.1.3.json').read_bytes()
    source = json.loads(raw)[0]
    plan = {'plan_version': 'aau-scrt-plan/1.0', 'profile': PROFILE, 'product_name': source['Product']['P_Name'],
            'product_version': source['Product']['P_Version'], 'scope_sha256': text_hash(source['Tester']['T_scope']),
            'tests': [{'test_id': r['TestID'], 'criterion_id': r['CrtID'], 'condition_sha256': text_hash(r['TestCondition']),
                       'occurrences': 1, 'allow_not_applicable': True} for r in source['Criteria']]}
    plan_raw = rendered(plan)
    report, files = payloads(plan_raw, raw, plan_sha256=digest(plan_raw))
    assert report['record_counts'] == {'reported_pass': 1, 'reported_fail': 1, 'reported_not_applicable': 1,
                                       'not_tested': 1, 'unknown': 57}
    assert report['exit_code'] == 1 and files['source.json'] == raw
    assert len(report['records']) == 61 and all(c['count_matches'] for c in report['coverage'])
    assert 'positive_summary_with_counterevidence_or_gaps' in codes(report)
    assert report['conflicting_summary_criteria'] == ['Conf. Req 1']


@pytest.mark.parametrize('variant,count', [('all-reported-pass', 61), ('multiple-issues', 62)])
def test_native_positive_and_legitimate_repeated_issue_exports(variant, count):
    raw = (Path(__file__).parent / f'fixtures/scrt/native-{variant}-tt5.1.3.json').read_bytes()
    source = json.loads(raw)[0]
    counts = Counter((r['CrtID'], r['TestID'], r['TestCondition']) for r in source['Criteria'])
    plan = {'plan_version': 'aau-scrt-plan/1.0', 'profile': PROFILE, 'product_name': source['Product']['P_Name'],
            'product_version': source['Product']['P_Version'], 'scope_sha256': text_hash(source['Tester']['T_scope']),
            'tests': [{'test_id': t, 'criterion_id': c, 'condition_sha256': text_hash(condition),
                       'occurrences': n, 'allow_not_applicable': False} for (c, t, condition), n in counts.items()]}
    report = review(rendered(plan), raw, plan_sha256=digest(rendered(plan)))
    assert report['exit_code'] == 0 and report['record_counts']['reported_pass'] == count
    assert len(report['coverage']) == 61 and report['conformance_decision'] == 'not_assessed'
