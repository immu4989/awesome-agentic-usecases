from copy import deepcopy
import json
from pathlib import Path
import socket
import subprocess

import pytest

from aau_harness.accessibility_index_demo import VARIANTS, add_examples, build_inputs
from aau_harness.accessibility_review import DERIVED, review_payloads
from aau_harness.agent_bom import AgentBomError, digest, rendered
from aau_harness.catalog_cli import main
from aau_harness.evidence_index import index_payloads, validate_request, verify_index
from aau_harness.scrt_review import PROFILE, payloads as scrt_payloads, text_hash


def index(request, files, dirs):
    raw = rendered(request)
    return index_payloads(raw, files, dirs, request_sha256=digest(raw))


@pytest.mark.parametrize('variant,expected', VARIANTS.items())
def test_handoff_cases_preserve_originals_and_separate_decisions(variant, expected):
    request, files, dirs = build_inputs(variant)
    original = deepcopy((request, files, dirs))
    report, generated, _ = index(request, files, dirs)
    assert (request, files, dirs) == original
    assert report['exit_code'] == expected
    assert report['decision_status'] == 'not_assessed' and report['human_review_required']
    for name, raw in files.items():
        assert generated['evidence/' + name] == raw
    if variant != 'missing-scrt':
        native = report['items'][1]['native_report']
        assert native['record_counts']['reported_fail'] == 1 and native['exit_code'] == 1
        assert native['conformance_decision'] == 'not_assessed'
        assert report['items'][1]['verification_status'] == 'verified'
        assert 'recorded_failures: 1' in report['items'][1]['native_outcome_status']
    expected_binding = ('matched' if expected == 0 else 'not_checked_unverified_item' if variant == 'missing-scrt'
                        else 'mismatched' if variant == 'substituted-report' else 'selected_member_unavailable')
    assert report['bindings'][0]['status'] == expected_binding
    if variant == 'linked-recorded-failure':
        manual = report['items'][0]['native_report']['manual_checks'][0]
        assert manual['result'] == 'reported_pass'  # Never rewrite an assertion to hide the disagreement.
        assert b'form-error: keyboard-path' in generated['review.html']
        assert b'recorded failures: 1' in generated['review.html']


@pytest.mark.parametrize('defect', ['missing-state', 'missing-check', 'extra-path', 'extra-hash',
                                  'path-state', 'object-id', 'blank-id', 'wrong-profile',
                                  'scan-extra-check', 'static-extra-state', 'duplicate', 'reversed'])
def test_selector_contract_is_closed_and_pinned(defect):
    request, _, _ = build_inputs()
    point = request['bindings'][0]['left']
    if defect == 'missing-state':
        del point['state_id']
    elif defect == 'missing-check':
        del point['check_id']
    elif defect == 'extra-path':
        point['path'] = '../source.json'
    elif defect == 'extra-hash':
        point['sha256'] = 'a' * 64
    elif defect == 'path-state':
        point['state_id'] = '../outside'
    elif defect == 'object-id':
        point['check_id'] = {}
    elif defect == 'blank-id':
        point['state_id'] = ''
    elif defect == 'wrong-profile':
        point['item_id'] = 'scrt'
    elif defect == 'scan-extra-check':
        point['role'] = 'scan'
    elif defect == 'static-extra-state':
        point['role'] = 'plan'
    else:
        binding = deepcopy(request['bindings'][0])
        request['bindings'].append(binding if defect == 'duplicate' else
                                   {'left': binding['right'], 'right': binding['left']})
    raw = rendered(request)
    with pytest.raises(AgentBomError):
        validate_request(raw, digest(raw))


def replace_accessibility(files, mutate):
    child = {n.split('/')[1]: b for n, b in files.items() if n.startswith('accessibility/')}
    plan = child['plan.json']
    manual = json.loads(child['manual.json'])
    sources = {n: b for n, b in child.items() if n not in DERIVED}
    mutate(manual, sources)
    _, new = review_payloads(plan, rendered(manual), sources, plan_sha256=digest(plan))
    return {**{n: b for n, b in files.items() if not n.startswith('accessibility/')},
            **{'accessibility/' + n: b for n, b in new.items()}}


@pytest.mark.parametrize('defect', ['no-record', 'no-note-pin', 'unrequested-state', 'wrong-plan-pin', 'tampered-child'])
def test_no_fallback_to_other_member_or_unverified_child(defect):
    request, files, dirs = build_inputs()
    if defect in ('no-record', 'no-note-pin'):
        def mutate(manual, sources):
            note = manual['records'][0]['evidence_sha256'] + '.bin'
            sources.pop(note)
            if defect == 'no-record':
                manual['records'] = []
            else:
                manual['records'][0]['evidence_sha256'] = None
        files = replace_accessibility(files, mutate)
    elif defect == 'unrequested-state':
        request['bindings'][0]['left']['state_id'] = 'different-state'
    elif defect == 'wrong-plan-pin':
        request['items'][0]['controls']['plan_sha256'] = '0' * 64
    else:
        files['accessibility/report.json'] += b' '
    report, _, _ = index(request, files, dirs)
    assert report['exit_code'] == 1
    assert report['bindings'][0]['left_file_sha256'] is None
    assert report['bindings'][0]['status'] == ('not_checked_unverified_item' if defect in
                                              ('wrong-plan-pin', 'tampered-child') else 'selected_member_unavailable')


@pytest.mark.parametrize('defect', ['none', 'missing-scan', 'changed-scan', 'unknown-state'])
def test_scan_selector_uses_declared_and_matched_original_only(defect):
    request, files, dirs = build_inputs()
    if defect in ('missing-scan', 'changed-scan'):
        def mutate(manual, sources):
            name = next(n for n in sources if n.endswith('.json'))
            if defect == 'missing-scan':
                sources.pop(name)
            else:
                sources[name] += b' '
        files = replace_accessibility(files, mutate)
    # Two independently requested packets, with explicit scan-only linkage; no equal-result claim.
    request['items'][1] = {**deepcopy(request['items'][0]), 'item_id': 'second'}
    files = {n: b for n, b in files.items() if n.startswith('accessibility/')}
    files.update({'second/' + n.split('/')[1]: b for n, b in list(files.items())})
    request['bindings'] = [{'left': {'item_id': 'accessibility', 'role': 'scan', 'state_id': 'form-error'},
                            'right': {'item_id': 'second', 'role': 'scan', 'state_id': 'form-error'}}]
    if defect == 'unknown-state':
        request['bindings'][0]['left']['state_id'] = 'unrequested-state'
    report, _, _ = index(request, files, ['accessibility', 'second'])
    assert report['exit_code'] == int(defect != 'none')
    assert report['bindings'][0]['status'] == ('matched' if defect == 'none' else 'selected_member_unavailable')


def test_no_binding_asserts_no_relationship_and_static_roles_work():
    request, files, dirs = build_inputs('substituted-report')
    request['bindings'] = []
    report, _, _ = index(request, files, dirs)
    assert report['exit_code'] == 0 and report['bindings'] == []
    request['bindings'] = [{'left': {'item_id': 'accessibility', 'role': 'manual'},
                            'right': {'item_id': 'scrt', 'role': 'plan'}}]
    report, _, _ = index(request, files, dirs)
    assert report['exit_code'] == 1 and report['bindings'][0]['status'] == 'mismatched'


def test_examples_replay_from_cli_and_reject_tampering(tmp_path, monkeypatch):
    def deny(*args, **kwargs):
        raise AssertionError('handoff must not execute programs or connect to a network')
    monkeypatch.setattr(socket.socket, 'connect', deny)
    monkeypatch.setattr(subprocess, 'Popen', deny)
    assert len(add_examples(tmp_path)) == len(VARIANTS)
    for variant, expected in VARIANTS.items():
        packet = tmp_path / ('accessibility-' + variant)
        pin = digest((packet / 'request.json').read_bytes())
        assert verify_index(packet, request_sha256=pin)['exit_code'] == expected
        assert main(['evidence-index', 'verify', str(packet), '--request-sha256', pin]) == expected
    assert main(['evidence-index', 'verify', str(packet), '--request-sha256', '0' * 64]) == 2
    (packet / 'report.json').write_bytes((packet / 'report.json').read_bytes() + b' ')
    assert main(['evidence-index', 'verify', str(packet), '--request-sha256', pin]) == 2


def test_selector_changes_require_new_independent_request_pin():
    request, _, _ = build_inputs()
    pin = digest(rendered(request))
    request['bindings'][0]['left']['check_id'] = 'other'
    with pytest.raises(AgentBomError, match='request_byte_pin_mismatch'):
        validate_request(rendered(request), pin)


def test_native_scrt_fixture_survives_citation_and_portable_transfer(tmp_path):
    from aau_harness.evidence_index import create_index
    # Fixed synthetic export captured from the real upstream serializer, not actual human tests.
    raw = (Path(__file__).parent / 'fixtures/scrt/native-mixed-tt5.1.3.json').read_bytes()
    source = json.loads(raw)[0]
    # Test-fixture plan only. Production receiving plans/pins must be reviewed independently.
    plan = {'plan_version': 'aau-scrt-plan/1.0', 'profile': PROFILE,
            'product_name': source['Product']['P_Name'], 'product_version': source['Product']['P_Version'],
            'scope_sha256': text_hash(source['Tester']['T_scope']),
            'tests': [{'test_id': r['TestID'], 'criterion_id': r['CrtID'],
                       'condition_sha256': text_hash(r['TestCondition']), 'occurrences': 1,
                       'allow_not_applicable': True} for r in source['Criteria']]}
    pin = digest(rendered(plan))
    _, native_files = scrt_payloads(rendered(plan), raw, plan_sha256=pin)
    request, files, dirs = build_inputs()
    def mutate(manual, sources):
        sources.pop(manual['records'][0]['evidence_sha256'] + '.bin')
        manual['records'][0]['evidence_sha256'] = digest(raw)
        sources[digest(raw) + '.bin'] = raw
    files = replace_accessibility(files, mutate)
    files.update({'scrt/' + n: b for n, b in native_files.items()})
    request['items'][1]['controls']['plan_sha256'] = pin
    delivery = tmp_path / 'delivery'
    for name in dirs:
        (delivery / name).mkdir(parents=True)
    for name, value in files.items():
        (delivery / name).write_bytes(value)
    packet = tmp_path / 'packet'
    request_pin = digest(rendered(request))
    report = create_index(rendered(request), delivery, packet, request_sha256=request_pin)
    assert report['exit_code'] == 0 and report['bindings'][0]['status'] == 'matched'
    native = report['items'][1]['native_report']
    assert native['record_counts'] == {'reported_pass': 1, 'reported_fail': 1, 'reported_not_applicable': 1,
                                       'not_tested': 1, 'unknown': 57}
    assert len(native['records']) == 61 and native['conformance_decision'] == 'not_assessed'
    bag = tmp_path / 'bag'
    assert main(['evidence-bag', 'create', str(packet), '--out', str(bag)]) == 0
    bag_pin = digest((bag / 'tagmanifest-sha256.txt').read_bytes())
    assert main(['evidence-bag', 'verify', str(bag), '--tagmanifest-sha256', bag_pin]) == 0
    assert verify_index(bag / 'data', request_sha256=request_pin) == report
    assert (bag / 'data/evidence/scrt/source.json').read_bytes() == raw
