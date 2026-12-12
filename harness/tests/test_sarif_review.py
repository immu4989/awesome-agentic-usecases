from copy import deepcopy
from itertools import product
import json
from pathlib import Path
import socket
import subprocess

import pytest

from aau_harness.agent_bom import MAX_JSON_BYTES, digest, rendered
from aau_harness.catalog_cli import main
from aau_harness.sarif_demo import VARIANTS, demo_inputs
from aau_harness.sarif_review import EXTERNAL_ARRAYS, FILES, review, create_pack, verify_pack, payloads, validate_plan


FIXTURES = Path(__file__).parent / 'fixtures/sarif/ruff-0.16.0'


def check(plan, source):
    raw = rendered(plan)
    return review(raw, rendered(source), plan_sha256=digest(raw))


def codes(report):
    return {r['code'] for r in report['findings']}


@pytest.mark.parametrize('variant', VARIANTS)
def test_constructed_contrasts_replay_exact_bytes_without_security_claims(tmp_path, variant):
    plan, source = demo_inputs(variant)
    raw, original = rendered(plan) + b'\n', rendered(source) + b'\n'
    report = create_pack(raw, original, tmp_path / 'packet', plan_sha256=digest(raw))
    assert report['exit_code'] == int(variant != 'empty-recorded-success')
    assert report['security_decision'] == 'not_assessed'
    assert report == verify_pack(tmp_path / 'packet', plan_sha256=digest(raw))
    assert (tmp_path / 'packet/source.sarif').read_bytes() == original
    assert (tmp_path / 'packet/plan.json').read_bytes() == raw


@pytest.mark.parametrize('name', ['empty', 'finding'])
def test_actual_ruff_exports_retain_missing_invocation_evidence(name):
    capture = json.loads((FIXTURES / 'capture.json').read_bytes())
    entry = next(r for r in capture['captures'] if r['name'] == name)
    raw = (FIXTURES / (name + '.sarif')).read_bytes()
    assert digest(raw) == entry['sarif_sha256']
    assert b'file:///Users/' not in raw and b'file:///home/' not in raw
    plan, _ = demo_inputs()
    plan['runs'][0].update(tool_name='ruff', tool_version='0.16.0', automation_id=None,
                           required_rule_ids=['F821'] if name == 'finding' else [])
    p = rendered(plan)
    report = review(p, raw, plan_sha256=digest(p))
    assert report['runs'][0]['identity'] == 'declared_match'
    assert len(report['results']) == int(name == 'finding')
    assert 'invocation_census_missing_or_mismatched' in codes(report)
    assert report['exit_code'] == 1  # Native clean export is not invented invocation evidence.
    if name == 'finding':
        assert report['results'][0]['kind'] == 'fail' and report['results'][0]['rule_id'] == 'F821'
        assert 'result_requires_review' in codes(report)


def test_no_declared_severity_suppression_or_baseline_can_hide_a_failure():
    plan, source = demo_inputs('suppressed-failure')
    for level, suppression, baseline in product(('none', 'note', 'warning', 'error'),
                                               ('accepted', 'underReview', 'rejected'),
                                               ('new', 'unchanged', 'updated', 'absent')):
        result = source['runs'][0]['results'][0]
        result.update(level=level, baselineState=baseline)
        result['suppressions'][0]['status'] = suppression
        report = check(plan, source)
        assert report['exit_code'] == 1 and report['result_kind_occurrences']['fail'] == 1
        assert report['results'][0]['declared_level'] == level
        assert report['results'][0]['baseline_state'] == baseline
        assert report['results'][0]['suppression_states'][0]['status'] == suppression


@pytest.mark.parametrize('results,expected', [(None, 'null'), (False, 'invalid'), ({}, 'invalid'), ([], 'array')])
def test_unavailable_and_empty_arrays_remain_distinct(results, expected):
    plan, source = demo_inputs()
    source['runs'][0]['results'] = results
    report = check(plan, source)
    assert report['runs'][0]['results_state'] == expected
    assert report['exit_code'] == int(expected != 'array')
    del source['runs'][0]['results']
    report = check(plan, source)
    assert report['runs'][0]['results_state'] == 'missing' and report['exit_code'] == 1


@pytest.mark.parametrize('success', [False, None, 0, 1, 'true', {}, []])
def test_execution_success_requires_actual_boolean_true(success):
    plan, source = demo_inputs()
    source['runs'][0]['invocations'][0]['executionSuccessful'] = success
    report = check(plan, source)
    assert 'execution_failed_or_unknown' in codes(report) and report['exit_code'] == 1


def test_process_exit_code_is_not_inferred_as_execution_success():
    plan, source = demo_inputs()
    invocation = source['runs'][0]['invocations'][0]
    invocation['exitCode'] = 1
    assert check(plan, source)['exit_code'] == 0
    invocation.update(exitCode=0, executionSuccessful=False)
    assert check(plan, source)['exit_code'] == 1


@pytest.mark.parametrize('field,value', [('exitSignalName', 'SIGKILL'), ('exitSignalNumber', 9),
                                        ('exitSignalName', None), ('exitSignalNumber', False),
                                        ('processStartFailureMessage', None)])
def test_process_failure_declarations_do_not_disappear_behind_success(field, value):
    plan, source = demo_inputs()
    source['runs'][0]['invocations'][0][field] = value
    report = check(plan, source)
    expected = 'process_start_failure_reported' if field == 'processStartFailureMessage' else 'process_termination_signal_reported'
    assert expected in codes(report) and report['exit_code'] == 1
    assert report['invocations'][0]['execution_successful'] is True  # Preserve, do not authenticate or rewrite, the claim.
    assert report['security_decision'] == 'not_assessed'


def test_explicit_unknown_rule_index_never_uses_python_negative_indexing():
    plan, source = demo_inputs('mixed-duplicates')
    run = source['runs'][0]
    run['tool']['driver']['rules'].append({'id': 'LAST-RULE'})
    run['results'] = [{'ruleId': 'DEMO-1', 'ruleIndex': -1, 'kind': 'pass', 'level': 'none',
                       'message': {'text': 'Constructed passing declaration.'}}]
    report = check(plan, source)
    assert report['exit_code'] == 0 and report['results'][0]['rule_id'] == 'DEMO-1'
    del run['results'][0]['ruleId']
    report = check(plan, source)
    assert report['exit_code'] == 1 and report['results'][0]['rule_id'] is None
    assert 'rule_not_in_delivered_descriptors' in codes(report)


@pytest.mark.parametrize('field,value,code', [('ruleIndex', None, 'rule_index_unresolved'),
                                             ('ruleIndex', -1.0, 'rule_index_unresolved'),
                                             ('ruleIndex', False, 'rule_index_unresolved'),
                                             ('ruleId', None, 'rule_id_invalid'),
                                             ('level', 'unspecified', 'result_level_invalid'),
                                             ('level', None, 'result_level_invalid')])
def test_explicit_invalid_result_metadata_is_not_replaced_with_absence(field, value, code):
    plan, source = demo_inputs()
    source['runs'][0]['results'] = [{'ruleId': 'DEMO-1', 'ruleIndex': 0, 'kind': 'pass', 'level': 'none',
                                    'message': {'text': 'Constructed passing declaration.'}, field: value}]
    report = check(plan, source)
    assert code in codes(report) and report['exit_code'] == 1


@pytest.mark.parametrize('external', [{}, {'results': []}, {name: [] for name in EXTERNAL_ARRAYS},
                                      {'properties': {'receiverNote': 'Metadata, not an external file reference.'}}])
def test_empty_external_reference_containers_are_not_missing_external_results(external):
    plan, source = demo_inputs()
    source['runs'][0]['externalPropertyFileReferences'] = external
    assert check(plan, source)['exit_code'] == 0


@pytest.mark.parametrize('external', [None, [], False, {'results': None}, {'results': False},
                                      {'results': {}}, {'driver': {}}, {'driver': []},
                                      {'conversion': None}, {'externalizedProperties': False},
                                      {'unknown': []}, {'properties': None}])
def test_malformed_external_containers_cannot_look_like_no_external_evidence(external):
    plan, source = demo_inputs()
    source['runs'][0]['externalPropertyFileReferences'] = external
    report = check(plan, source)
    assert 'external_property_references_invalid' in codes(report) and report['exit_code'] == 1


@pytest.mark.parametrize('inline', [None, {}, False, 0, ''])
def test_malformed_inline_external_containers_are_not_treated_as_absent(inline):
    plan, source = demo_inputs()
    source['inlineExternalProperties'] = inline
    report = check(plan, source)
    assert 'inline_external_properties_invalid' in codes(report) and report['exit_code'] == 1
    source['inlineExternalProperties'] = []
    assert check(plan, source)['exit_code'] == 0
    source['inlineExternalProperties'] = [{'results': [{'kind': 'fail'}]}]
    report = check(plan, source)
    assert 'inline_external_properties_not_interpreted' in codes(report) and report['exit_code'] == 1


@pytest.mark.parametrize('field', ['toolExecutionNotifications', 'toolConfigurationNotifications'])
def test_error_notifications_conflict_with_success_and_are_not_ignored(field):
    plan, source = demo_inputs()
    source['runs'][0]['invocations'][0][field] = [{'level': 'error', 'message': {'text': 'synthetic'}}]
    report = check(plan, source)
    assert 'error_or_unknown_notification' in codes(report)
    assert report['invocations'][0]['execution_successful'] is True and report['exit_code'] == 1


def test_occurrences_are_not_deduplicated_or_voted_and_unplanned_runs_survive():
    plan, source = demo_inputs('mixed-duplicates')
    report = check(plan, source)
    assert report['result_kind_occurrences']['fail'] == 2 and report['result_kind_occurrences']['pass'] == 1
    assert [r['result_index'] for r in report['results']] == [0, 1, 2]
    assert report['results'][0]['parsed_record_sha256'] == report['results'][1]['parsed_record_sha256']
    source['runs'].append(deepcopy(source['runs'][0]))
    report = check(plan, source)
    assert len(report['results']) == 6 and 'run_outside_receiving_plan' in codes(report)


@pytest.mark.parametrize('defect,code', [
    ('tool', 'declared_run_identity_mismatch'), ('version', 'declared_run_identity_mismatch'),
    ('automation', 'declared_run_identity_mismatch'), ('rule-missing', 'requested_rule_descriptors_missing'),
    ('rules-duplicate', 'rule_descriptors_invalid_or_ambiguous'), ('rule-index', 'rule_index_unresolved'),
    ('rule-conflict', 'rule_id_index_disagree'), ('other-rule', 'other_rule_reference_not_interpreted'),
    ('bad-result', 'result_not_an_object'), ('bad-kind', 'result_requires_review'),
    ('bad-level', 'result_level_invalid'), ('mixed-suppression', 'mixed_suppression_metadata_availability'),
    ('mixed-baseline', 'incomplete_baseline_declarations'), ('external', 'external_properties_not_resolved'),
    ('null-invocations', 'invocation_census_missing_or_mismatched'), ('start-failure', 'process_start_failure_reported')])
def test_malformed_or_incomplete_native_evidence_stays_diagnostic(defect, code):
    plan, source = demo_inputs('mixed-duplicates')
    run, row = source['runs'][0], source['runs'][0]['results'][0]
    if defect in ('tool', 'version'):
        run['tool']['driver']['name' if defect == 'tool' else 'version'] = 'different'
    elif defect == 'automation':
        run['automationDetails']['id'] = 'different/'
    elif defect == 'rule-missing':
        run['tool']['driver']['rules'] = []
    elif defect == 'rules-duplicate':
        run['tool']['driver']['rules'].append({'id': 'DEMO-1'})
    elif defect == 'rule-index':
        row['ruleIndex'] = True
    elif defect == 'rule-conflict':
        row.update(ruleIndex=0, ruleId='different')
    elif defect == 'other-rule':
        row['rule'] = {'toolComponent': {'index': 0}, 'index': 0}
    elif defect == 'bad-result':
        run['results'][0] = None
    elif defect == 'bad-kind':
        row['kind'] = {'unexpected': True}
    elif defect == 'bad-level':
        row['level'] = ['error']
    elif defect == 'mixed-suppression':
        row['suppressions'] = []
    elif defect == 'mixed-baseline':
        row['baselineState'] = 'new'
    elif defect == 'external':
        run['externalPropertyFileReferences'] = {'results': [{'location': {'uri': '/do-not-read'}}]}
    elif defect == 'null-invocations':
        run['invocations'] = None
    elif defect == 'start-failure':
        run['invocations'][0]['processStartFailureMessage'] = {'text': 'failed'}
    assert code in codes(check(plan, source))


@pytest.mark.parametrize('member', sorted(FILES))
def test_rehashed_packet_edits_fail_replay(tmp_path, member):
    plan, source = demo_inputs('mixed-duplicates')
    p = rendered(plan)
    folder = tmp_path / 'packet'
    create_pack(p, rendered(source), folder, plan_sha256=digest(p))
    target = folder / member
    target.write_bytes(target.read_bytes() + b' ')
    if member != 'manifest.json':
        manifest = json.loads((folder / 'manifest.json').read_bytes())
        manifest['files_sha256'][member] = digest(target.read_bytes())
        (folder / 'manifest.json').write_bytes(rendered(manifest))
    with pytest.raises(ValueError):
        verify_pack(folder, plan_sha256=digest(p))


def test_exact_plan_pin_closed_controls_and_resource_bounds():
    plan, source = demo_inputs()
    raw = rendered(plan)
    for pin in ('0' * 64, '', True):
        with pytest.raises(ValueError):
            validate_plan(raw, pin)
    for field, value in [('run_index', True), ('expected_invocations', 0), ('required_rule_ids', ['X', 'X']),
                         ('tool_name', ''), ('automation_id', 12), ('version_field', 'arbitrary')]:
        invalid = deepcopy(plan)
        invalid['runs'][0][field] = value
        p = rendered(invalid)
        with pytest.raises(ValueError):
            validate_plan(p, digest(p))
    for raw_source in (b'{"version":"2.0","runs":[]}', b'{"version":"2.1.0","runs":[],"runs":[]}',
                       b' ' * (MAX_JSON_BYTES + 1)):
        with pytest.raises(ValueError):
            review(raw, raw_source, plan_sha256=digest(raw))
    source['runs'][0]['results'] = [{}] * 2001
    with pytest.raises(ValueError, match='exceeds_limit'):
        check(plan, source)


def test_report_does_not_render_received_messages_links_fixes_or_scripts(monkeypatch):
    plan, source = demo_inputs('suppressed-failure')
    row = source['runs'][0]['results'][0]
    private = '<script>PRIVATE-MESSAGE</script> https://example.invalid/do-not-fetch'
    row.update(message={'text': private}, fixes=[{'description': {'text': private}}],
               codeFlows=[{'message': {'text': private}}])
    plan['runs'][0]['required_rule_ids'] = ['<script>rule</script>']
    source['runs'][0]['tool']['driver']['rules'][0]['id'] = '<script>rule</script>'
    row['ruleId'] = '<script>rule</script>'
    def forbidden(*args, **kwargs):
        raise AssertionError('passive review must not execute processes or network calls')
    monkeypatch.setattr(subprocess, 'run', forbidden)
    monkeypatch.setattr(subprocess, 'Popen', forbidden)
    monkeypatch.setattr(socket, 'socket', forbidden)
    p = rendered(plan)
    report, files = payloads(p, rendered(source), plan_sha256=digest(p))
    assert private.encode() in files['source.sarif']
    assert b'PRIVATE-MESSAGE' not in files['review.html'] and b'<script>' not in files['review.html']
    assert b'&lt;script&gt;rule&lt;/script&gt;' in files['review.html']
    assert report['security_decision'] == 'not_assessed'


def test_cli_preserves_adverse_results_no_overwrite_and_private_errors(tmp_path, capsys):
    plan, source = demo_inputs('suppressed-failure')
    p = rendered(plan)
    (tmp_path / 'plan.json').write_bytes(p)
    (tmp_path / 'source.sarif').write_bytes(rendered(source))
    folder = tmp_path / 'packet'
    args = ['sarif-review', 'create', str(tmp_path / 'plan.json'), str(tmp_path / 'source.sarif'),
            '--plan-sha256', digest(p), '--out', str(folder)]
    assert main(args) == 1
    assert main(args) == 2
    assert main(['sarif-review', 'verify', str(folder), '--plan-sha256', digest(p)]) == 1
    assert main(['sarif-review', 'verify', str(folder), '--plan-sha256', '0' * 64]) == 2
    assert main(['sarif-review', 'verify', str(tmp_path / 'PRIVATE-PATH'), '--plan-sha256', digest(p)]) == 2
    captured = capsys.readouterr()
    assert 'PRIVATE-PATH' not in captured.out + captured.err
    assert main(['sarif-review', 'demo', '--out', str(tmp_path / 'demo')]) == 0
    assert main(['sarif-review', 'demo', '--out', str(tmp_path / 'demo')]) == 2
