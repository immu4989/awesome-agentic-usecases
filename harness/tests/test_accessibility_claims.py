from copy import deepcopy
import json
from pathlib import Path
import socket
import subprocess

import pytest

from aau_harness.accessibility_claims import payloads, create_pack, verify_pack, _write
from aau_harness.accessibility_claims_demo import demo_inputs, VARIANTS
from aau_harness.agent_bom import digest, rendered
from aau_harness.catalog_cli import main
from aau_harness.openacr_review import payloads as claim_payloads
from aau_harness.scrt_review import payloads as native_test_payloads


def run(plan, claims, tests):
    raw = rendered(plan)
    return payloads(raw, claims, tests, plan_sha256=digest(raw))


def refresh(plan, files, role, native_plan=None, source=None):
    source_name = 'source.yaml' if role == 'claims' else 'source.json'
    p = files['plan.json'] if native_plan is None else rendered(native_plan)
    s = files[source_name] if source is None else rendered(source)
    plan[role + '_plan_sha256'], plan[role + '_source_sha256'] = digest(p), digest(s)
    return (claim_payloads(p, s, files['catalog.yaml'], plan_sha256=digest(p)) if role == 'claims' else
            native_test_payloads(p, s, plan_sha256=digest(p)))[1]


@pytest.mark.parametrize('variant', VARIANTS)
def test_constructed_contrasts_replay_without_claiming_conformance(tmp_path, variant):
    plan, claims, tests = demo_inputs(variant)
    report, files = run(plan, claims, tests)
    assert report['exit_code'] == int(variant != 'supports-and-pass')
    assert report['conformance_decision'] == 'not_assessed'
    assert report['association'] == 'reviewer_declared_not_verified'
    _write(tmp_path / 'packet', files)
    assert verify_pack(tmp_path / 'packet', plan_sha256=digest(rendered(plan))) == report
    assert (tmp_path / 'packet/claims/source.yaml').read_bytes() == claims['source.yaml']
    assert (tmp_path / 'packet/tests/source.json').read_bytes() == tests['source.json']


def test_mixed_issues_cannot_select_only_the_pass():
    report, _ = run(*demo_inputs('mixed-issues'))
    row = report['mappings'][0]
    assert row['test_source_rows'] == [0, 1]
    assert row['mapped_test_census'][0]['expected_occurrences'] == 2
    assert row['recorded_outcomes'] == {'reported_fail': 1, 'reported_pass': 1}
    assert 'supports_alongside_recorded_failure' in row['review_reasons']


def test_unmapped_failure_still_fails_even_when_mapped_rows_pass():
    report, _ = run(*demo_inputs('unmapped-failure'))
    assert report['unmapped_test_source_rows'] == [1]
    assert report['mappings'][0]['recorded_outcomes'] == {'reported_pass': 1}
    assert report['all_test_counts']['reported_fail'] == 1 and report['exit_code'] == 1


@pytest.mark.parametrize('value', ['Not Tested', '', 'Surprise', None])
def test_unknown_and_not_tested_are_not_passes(value):
    plan, claims, tests = demo_inputs()
    source = json.loads(tests['source.json'])
    source[0]['Criteria'][0]['TestResult'] = value
    tests = refresh(plan, tests, 'tests', source=source)
    report, _ = run(plan, claims, tests)
    assert report['exit_code'] == 1 and 'mapped_unknown_or_not_tested' in report['mappings'][0]['review_reasons']


@pytest.mark.parametrize('defect', ['missing', 'extra', 'duplicate', 'unknown-test', 'duplicate-test', 'row-selector', 'no-rationale'])
def test_receiver_crosswalk_cannot_cherry_pick_or_infer_identity(defect):
    plan, claims, tests = demo_inputs()
    row = plan['mappings'][0]
    if defect == 'missing':
        plan['mappings'] = []
    elif defect == 'extra':
        row['component_id'] = 'software'
    elif defect == 'duplicate':
        plan['mappings'].append(deepcopy(row))
    elif defect == 'unknown-test':
        row['tests'][0]['criterion_id'] = '1.1.1'
    elif defect == 'duplicate-test':
        row['tests'].append(deepcopy(row['tests'][0]))
    elif defect == 'row-selector':
        row['tests'][0]['source_row'] = 0
    else:
        row['rationale'] = ''
    with pytest.raises(ValueError):
        run(plan, claims, tests)


def test_all_required_claim_slots_must_be_represented_even_with_no_tests():
    plan, claims, tests = demo_inputs()
    native = json.loads(claims['plan.json'])
    other = deepcopy(native['required'][0])
    other['component_id'] = 'software'
    native['required'].append(other)
    claims = refresh(plan, claims, 'claims', native_plan=native)
    with pytest.raises(ValueError, match='exact_required_slots'):
        run(plan, claims, tests)
    mapping = deepcopy(plan['mappings'][0])
    mapping.update(component_id='software', tests=[])
    plan['mappings'].append(mapping)
    report, _ = run(plan, claims, tests)
    assert report['mappings'][1]['claim_coverage'] == 'missing'
    assert report['exit_code'] == 1


@pytest.mark.parametrize('role,member', [('claims', 'source.yaml'), ('claims', 'report.json'),
    ('claims', 'catalog.yaml'), ('claims', 'review.html'), ('tests', 'source.json'), ('tests', 'report.json')])
def test_parent_tampering_and_substitution_are_rejected(role, member):
    plan, claims, tests = demo_inputs()
    (claims if role == 'claims' else tests)[member] += b' '
    with pytest.raises(ValueError):
        run(plan, claims, tests)


@pytest.mark.parametrize('field', ['claims_plan_sha256', 'tests_plan_sha256', 'claims_source_sha256', 'tests_source_sha256'])
def test_controls_are_independently_pinned(field):
    plan, claims, tests = demo_inputs()
    plan[field] = '0' * 64
    with pytest.raises(ValueError):
        run(plan, claims, tests)


def test_wrong_root_pin_does_not_create_output(tmp_path):
    plan, claims, tests = demo_inputs()
    _write(tmp_path / 'claims', claims)
    _write(tmp_path / 'tests', tests)
    with pytest.raises(ValueError):
        create_pack(rendered(plan), tmp_path / 'claims', tmp_path / 'tests', tmp_path / 'out', plan_sha256='0' * 64)
    assert not (tmp_path / 'out').exists()


@pytest.mark.parametrize('member', ['plan.json', 'report.json', 'review.html', 'manifest.json',
                                   'claims/source.yaml', 'tests/source.json'])
def test_outer_packet_replay_rejects_changed_bytes(tmp_path, member):
    plan, claims, tests = demo_inputs()
    _, files = run(plan, claims, tests)
    files[member] += b' '
    _write(tmp_path / 'packet', files)
    with pytest.raises(ValueError):
        verify_pack(tmp_path / 'packet', plan_sha256=digest(rendered(plan)))


def test_changed_conditions_and_product_findings_are_not_cured_by_mapping():
    plan, claims, tests = demo_inputs()
    source = json.loads(tests['source.json'])
    source[0]['Criteria'][0]['TestCondition'] = 'Changed text'
    source[0]['Product']['P_Name'] = 'Not the requested product'
    tests = refresh(plan, tests, 'tests', source=source)
    report, _ = run(plan, claims, tests)
    assert report['exit_code'] == 1
    assert {r['code'] for r in report['tests_findings']} >= {'test_condition_changed', 'product_P_Name_mismatch'}


def test_duplicates_and_disabled_claims_preserve_native_ambiguity():
    from aau_harness.openacr_yaml import parse_yaml
    plan, claims, tests = demo_inputs()
    source = parse_yaml(claims['source.yaml'])
    chapter = source['chapters']['success_criteria_level_a']
    chapter['disabled'] = True
    components = chapter['criteria'][0]['components']
    other = deepcopy(components[0])
    other['adherence']['level'] = 'does-not-support'
    components.append(other)
    claims = refresh(plan, claims, 'claims', source=source)
    report, _ = run(plan, claims, tests)
    assert report['mappings'][0]['declared_levels'] == ['supports', 'does-not-support']
    assert report['mappings'][0]['claim_coverage'] == 'duplicate' and report['exit_code'] == 1
    assert 'claim_in_disabled_chapter' in {r['code'] for r in report['claims_findings']}


def test_html_escapes_rationale_and_does_not_render_original_private_notes():
    plan, claims, tests = demo_inputs()
    plan['scope_note'] = '<script>scope</script>'
    plan['mappings'][0]['rationale'] = '<img src=https://example.invalid>'
    _, files = run(plan, claims, tests)
    html = files['review.html'].decode()
    assert '<script>' not in html and '<img ' not in html and '&lt;script&gt;' in html
    assert 'nobody@example.invalid' not in html
    assert b'nobody@example.invalid' in files['claims/source.yaml']


def test_no_network_or_subprocess_execution(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('must not execute')
    monkeypatch.setattr(socket, 'socket', forbidden)
    monkeypatch.setattr(subprocess, 'run', forbidden)
    report, _ = run(*demo_inputs())
    assert report['exit_code'] == 0


def test_cli_demo_create_verify_and_symlink_refusal(tmp_path):
    assert main(['openacr-review', 'reconciliation-demo', '--out', str(tmp_path / 'demo')]) == 0
    packet = tmp_path / 'demo/supports-and-failure'
    pin = digest((packet / 'plan.json').read_bytes())
    assert main(['openacr-review', 'verify-reconciliation', str(packet), '--plan-sha256', pin]) == 1
    assert main(['openacr-review', 'reconcile', str(packet / 'plan.json'), str(packet / 'claims'), str(packet / 'tests'),
                 '--plan-sha256', pin, '--out', str(tmp_path / 'copied')]) == 1
    target = packet / 'claims/source.yaml'
    target.unlink()
    target.symlink_to(Path(__file__).resolve())
    assert main(['openacr-review', 'verify-reconciliation', str(packet), '--plan-sha256', pin]) == 2


def test_unchanged_native_fixtures_keep_all_records_and_different_product_warning():
    from aau_harness.scrt_review import PROFILE, text_hash
    root = Path(__file__).parent / 'fixtures'
    cs = (root / 'openacr/native-valid.yaml').read_bytes()
    catalog = (root / 'openacr/native-catalog.yaml').read_bytes()
    ts = (root / 'scrt/native-mixed-tt5.1.3.json').read_bytes()
    source = json.loads(ts)[0]
    # Constructed fixture controls, deliberately NOT a meaningful real-world crosswalk.
    cp = {'plan_version': 'aau-openacr-plan/1.0', 'product_name': 'Lorem Ipsum', 'product_version': '1.1',
          'catalog_id': '2.4-edition-wcag-2.0-508-en', 'catalog_sha256': digest(catalog),
          'required': [{'chapter_id': 'success_criteria_level_a', 'criterion_id': '1.1.1',
                        'component_id': 'web', 'allow_not_applicable': True}]}
    tp = {'plan_version': 'aau-scrt-plan/1.0', 'profile': PROFILE, 'product_name': source['Product']['P_Name'],
          'product_version': source['Product']['P_Version'], 'scope_sha256': text_hash(source['Tester']['T_scope']),
          'tests': [{'test_id': r['TestID'], 'criterion_id': r['CrtID'], 'condition_sha256': text_hash(r['TestCondition']),
                     'occurrences': 1, 'allow_not_applicable': True} for r in source['Criteria']]}
    cp_raw, tp_raw = rendered(cp), rendered(tp)
    claims = claim_payloads(cp_raw, cs, catalog, plan_sha256=digest(cp_raw))[1]
    tests = native_test_payloads(tp_raw, ts, plan_sha256=digest(tp_raw))[1]
    plan = demo_inputs()[0]
    plan.update(claims_plan_sha256=digest(cp_raw), tests_plan_sha256=digest(tp_raw),
                claims_source_sha256=digest(cs), tests_source_sha256=digest(ts))
    plan['mappings'][0]['tests'] = [{'criterion_id': r['CrtID'], 'test_id': r['TestID']} for r in source['Criteria']]
    report, files = run(plan, claims, tests)
    assert report['exit_code'] == 1 and not report['declared_product_identity_matches']
    assert sum(report['all_claim_counts'].values()) == 8
    assert sum(report['all_test_counts'].values()) == 61
    assert report['all_test_counts']['unknown'] == 57
    assert files['claims/source.yaml'] == cs and files['tests/source.json'] == ts


def test_missing_optional_parser_never_creates_comparison(tmp_path, monkeypatch):
    import importlib
    original = importlib.import_module
    def missing(name, *args, **kwargs):
        if name == 'yaml':
            raise ImportError('not installed')
        return original(name, *args, **kwargs)
    monkeypatch.setattr(importlib, 'import_module', missing)
    assert main(['openacr-review', 'reconciliation-demo', '--out', str(tmp_path / 'absent')]) == 2
    assert not (tmp_path / 'absent').exists()


def test_permitted_claim_applicability_is_still_a_review_question():
    from aau_harness.openacr_yaml import parse_yaml
    plan, claims, tests = demo_inputs()
    native = json.loads(claims['plan.json'])
    native['required'][0]['allow_not_applicable'] = True
    source = parse_yaml(claims['source.yaml'])
    source['chapters']['success_criteria_level_a']['criteria'][0]['components'][0]['adherence']['level'] = 'not-applicable'
    claims = refresh(plan, claims, 'claims', native_plan=native, source=source)
    report, _ = run(plan, claims, tests)
    assert report['native_exit_codes']['claims'] == 0 and report['exit_code'] == 1
    assert 'claim_applicability_requires_review' in report['mappings'][0]['review_reasons']


def test_recomputed_parent_cannot_replace_pinned_original():
    plan, claims, tests = demo_inputs()
    source = json.loads(tests['source.json'])
    source[0]['Criteria'][0]['TestResult'] = 'Fail'
    changed = native_test_payloads(tests['plan.json'], rendered(source),
                                   plan_sha256=plan['tests_plan_sha256'])[1]
    with pytest.raises(ValueError, match='source_pin_mismatch'):
        run(plan, claims, changed)


def test_many_claim_associations_do_not_multiply_whole_report_counts():
    from aau_harness.openacr_yaml import parse_yaml
    plan, claims, tests = demo_inputs()
    native = json.loads(claims['plan.json'])
    second = deepcopy(native['required'][0])
    second['component_id'] = 'software'
    native['required'].append(second)
    source = parse_yaml(claims['source.yaml'])
    components = source['chapters']['success_criteria_level_a']['criteria'][0]['components']
    added = deepcopy(components[0])
    added['name'] = 'software'
    components.append(added)
    claims = refresh(plan, claims, 'claims', native_plan=native, source=source)
    mapping = deepcopy(plan['mappings'][0])
    mapping['component_id'] = 'software'
    plan['mappings'].append(mapping)
    report, _ = run(plan, claims, tests)
    assert len(report['mappings']) == 2 and report['exit_code'] == 0
    assert report['all_test_counts']['reported_pass'] == 1
    assert report['unmapped_test_source_rows'] == []
