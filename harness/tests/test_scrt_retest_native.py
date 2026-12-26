"""Pinned upstream serializer captures with synthetic values, not human tests or deployment."""

from collections import Counter
import json
from pathlib import Path

from aau_harness.agent_bom import digest, rendered
from aau_harness.scrt_review import PROFILE, create_pack as native_pack, text_hash
from aau_harness.scrt_retest import create_pack, verify_pack


FIXTURES = Path(__file__).parent / 'fixtures/scrt'
PINS = {
    'mixed': '7ff136398db87c9e98dd74b2d907cf171aa2356a20eaafa9c9e8f73794017f2c',
    'all-reported-pass': '446342d76d5eb4707ce076bf672e5fa26f74b173e2226b715942f37d0f25f350',
    'multiple-issues': 'fd272fda66d577badc784185c9f7b1a06746aad96cf531ee3159b56c9773d9a4',
}


def reconcile(tmp_path, before, after, after_rows):
    controls, originals = {}, {}
    for side, variant in (('before', before), ('after', after)):
        raw = (FIXTURES / f'native-{variant}-tt5.1.3.json').read_bytes()
        assert digest(raw) == PINS[variant]
        source = json.loads(raw)[0]
        counts = Counter((r['CrtID'], r['TestID'], r['TestCondition']) for r in source['Criteria'])
        # Fixture-only controls: deriving these from a delivery is not independent receiving authority.
        native = rendered({'plan_version': 'aau-scrt-plan/1.0', 'profile': PROFILE,
            'product_name': source['Product']['P_Name'], 'product_version': source['Product']['P_Version'],
            'scope_sha256': text_hash(source['Tester']['T_scope']), 'tests': [
                {'criterion_id': c, 'test_id': t, 'condition_sha256': text_hash(condition),
                 'occurrences': n, 'allow_not_applicable': True} for (c, t, condition), n in counts.items()]})
        controls[side] = {'plan_sha256': digest(native), 'source_sha256': digest(raw)}
        originals[side] = raw
        native_pack(native, raw, tmp_path / side, plan_sha256=digest(native))
    plan = rendered({'plan_version': 'aau-scrt-retest-plan/1.0', **controls,
                     'matches': [{'before_row': i, 'after_row': j} for i, j in enumerate(after_rows)]})
    packet = tmp_path / 'retest'
    report = create_pack(plan, tmp_path / 'before', tmp_path / 'after', packet, plan_sha256=digest(plan))
    assert report == verify_pack(packet, plan_sha256=digest(plan))
    for side, raw in originals.items():
        assert (packet / side / 'source.json').read_bytes() == raw
    assert report['exit_code'] == 1
    assert report['conformance_decision'] == report['remediation_decision'] == 'not_assessed'
    return report


def test_native_full_passing_followup_does_not_erase_57_baseline_blanks(tmp_path):
    report = reconcile(tmp_path, 'mixed', 'all-reported-pass', range(61))
    assert len(report['rows']) == 61 and report['after']['exit_code'] == 0
    assert report['before']['record_counts']['unknown'] == 57
    assert report['counts']['baseline_failures'] == report['counts']['recorded_retest_passes'] == 1
    assert report['counts']['unresolved_failures'] == 0
    assert Counter(r['status'] for r in report['rows']) == {
        'recorded_retest_pass': 1, 'control_pass_retained': 1, 'baseline_or_followup_uncertain': 59}
    assert 'baseline_intake_findings' in report['findings']


def test_native_full_followup_retains_new_failure_and_unknown_results(tmp_path):
    report = reconcile(tmp_path, 'all-reported-pass', 'mixed', range(61))
    assert len(report['rows']) == 61 and report['before']['exit_code'] == 0
    assert report['after']['record_counts']['unknown'] == 57
    assert report['counts']['regressions'] == report['counts']['after_failures'] == 1
    assert Counter(r['status'] for r in report['rows']) == {
        'recorded_regression': 1, 'control_pass_retained': 1, 'control_pass_lost': 59}
    assert 'followup_intake_requires_review' in report['findings']


def test_native_added_issue_is_not_deduplicated_into_a_61_row_passing_followup(tmp_path):
    # Upstream addIssue(0) inserted a second first-test occurrence at row 1; map the original rows explicitly.
    report = reconcile(tmp_path, 'all-reported-pass', 'multiple-issues', [0, *range(2, 62)])
    assert report['before']['exit_code'] == report['after']['exit_code'] == 0
    assert report['before']['record_counts']['reported_pass'] == 61
    assert report['after']['record_counts']['reported_pass'] == len(report['rows']) == 62
    assert report['counts']['unmapped_after'] == 1 and report['counts']['unmapped_before'] == 0
    assert report['rows'][-1]['after_row'] == 1 and report['rows'][-1]['status'] == 'unmapped_after'
    assert report['rows'][0]['status'] == 'requirements_changed'
    assert 'planned_test_requirements_changed' in report['findings']
