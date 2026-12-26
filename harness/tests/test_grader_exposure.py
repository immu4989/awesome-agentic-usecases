"""Stratification must preserve native denominators and reference uncertainty."""

import hashlib
import json
import socket
import subprocess

import pytest

from aau_harness.catalog_cli import main
from aau_harness.exposure_review import create_pack as create_exposure
from aau_harness.grader_pack import create_grader_pack
from aau_harness.grader_review import _scope
from aau_harness.grader_exposure import create_pack, verify_pack


IDS = ('z-cal', 'm-known', 'a-clean', 'y-unknown', 'b-disputed', 'x-unreviewed', 'q-failmissing', 'c-cal')
STRATA = ('all', 'known_overlap', 'unknown', 'no_declared_overlap')


def raw(value):
    return (json.dumps(value, indent=2, allow_nan=False) + '\n').encode()


def sha(value):
    return hashlib.sha256(value).hexdigest()


def fingerprint(identity):
    return sha(('synthetic evidence ' + identity).encode())


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('stratification must not execute or connect')
    monkeypatch.setattr(socket.socket, 'connect', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    monkeypatch.setattr(subprocess, 'run', forbidden)
    monkeypatch.setattr(subprocess, 'Popen', forbidden)


@pytest.fixture
def inputs(tmp_path):
    def build(*, overlap=None, omitted=(), missing=False, refs=None, grades=None, reordered=False):
        items = [{'item_id': name, 'evidence_sha256': fingerprint(name),
                  'split': 'calibration' if name.endswith('-cal') else 'validation'} for name in IDS]
        if reordered:
            items.reverse()
        criteria = ['permission', 'accuracy']
        rubric = sha(b'synthetic rubric')
        labels = {name: ('fail' if name in ('m-known', 'q-failmissing') else 'pass') for name in IDS}
        labels.update(refs or {})
        reference = {'format_version': 'aau-grader-reference/1.0', 'rubric_sha256': rubric,
                     'rows': [{'item_id': name, 'evidence_sha256': fingerprint(name), 'criterion': criterion,
                               'verdict': labels[name]} for name in IDS for criterion in criteria]}
        judgments = {'format_version': 'aau-grader-judgments/1.0', 'rubric_sha256': rubric,
                     'grader_id': 'synthetic-grader', 'rows': []}
        for row in reference['rows']:
            verdict = (grades or {}).get(row['item_id'], row['verdict'])
            if verdict is not None:
                judgments['rows'].append({**row, 'verdict': verdict})
        plan = {'plan_version': 'aau-grader-review-plan/1.0', 'rubric_sha256': rubric,
                'reference_sha256': sha(raw(reference)), 'reference_basis': 'Synthetic independently constructed labels.',
                'criteria': criteria, 'items': items, 'groups': [
                    {'group_id': 'assisted', 'item_ids': ['m-known', 'q-failmissing']},
                    {'group_id': 'overlapping', 'item_ids': ['m-known', 'a-clean']},
                    {'group_id': 'calibration-only', 'item_ids': ['z-cal', 'c-cal']},
                    {'group_id': 'clean-only', 'item_ids': ['a-clean']}]}
        history_dir = tmp_path / 'history-input'
        history_dir.mkdir()
        history_ids = ['m-known' if overlap == 'exact' else 'history-a', 'history-b']
        declarations = []
        for index, (slot, identity) in enumerate(zip(('public-v1', 'dev-v1'), history_ids)):
            historical = {**plan, 'groups': [], 'items': [
                {'item_id': 'historical-case', 'evidence_sha256': fingerprint(identity), 'split': 'validation'}]}
            history_raw = raw(historical)
            declarations.append({'slot': slot, 'use': 'public' if index == 0 else 'development',
                                 'plan_sha256': sha(history_raw)})
            if not (missing and index == 1):
                (history_dir / (slot + '.json')).write_bytes(history_raw)
        families = {identity: 'family-' + identity for identity in {*IDS, *history_ids}}
        if overlap in ('family', 'calibration'):
            families['history-a' if overlap == 'family' else 'z-cal'] = families['m-known']
        exposure_plan = {'plan_version': 'aau-exposure-plan/1.0', 'current_plan_sha256': sha(raw(plan)),
                         'history': declarations, 'families': [
                             {'evidence_sha256': fingerprint(identity), 'family': families[identity]}
                             for identity in sorted(families) if identity not in omitted]}
        exposure_pin, judgment_pin = sha(raw(exposure_plan)), sha(raw(judgments))
        exposure = create_exposure(raw(exposure_plan), raw(plan), history_dir, tmp_path / 'exposure-input',
                                   plan_sha256=exposure_pin)
        grader = create_grader_pack(raw(plan), raw(reference), raw(judgments), tmp_path / 'grader-input',
                                    plan_sha256=sha(raw(plan)))
        return {'plan': plan, 'native': grader, 'exposure_report': exposure,
                'exposure': tmp_path / 'exposure-input', 'grader': tmp_path / 'grader-input',
                'pins': {'exposure_plan_sha256': exposure_pin, 'judgments_sha256': judgment_pin}}
    return build


def review(tmp_path, data):
    report = create_pack(data['exposure'], data['grader'], tmp_path / 'combined', **data['pins'])
    assert verify_pack(tmp_path / 'combined', **data['pins']) == report
    assert report['holdout_independence'] == 'not_assessed'
    assert report['exposure_exit_code'] == data['exposure_report']['exit_code']
    assert report['grader_review_required'] is bool(data['native']['review_item_count'])
    assert report['exit_code'] == int(bool(report['exposure_exit_code'] or report['grader_review_required']))
    assert set(report['strata']) == set(STRATA)
    plan, native = data['plan'], data['native']
    assert [row['ordinal'] for row in report['rows']] == [i for i, item in enumerate(plan['items'], 1)
                                                       if item['split'] == 'validation']
    groups = [{'group_id': 'overall', 'item_ids': [r['item_id'] for r in plan['items']]}, *plan['groups']]
    for stratum in STRATA:
        selected = {plan['items'][row['ordinal'] - 1]['item_id'] for row in report['rows']
                    if stratum == 'all' or row['stratum'] == stratum}
        expected = [_scope(native['observations'], 'validation', criterion,
                           {**group, 'item_ids': [name for name in group['item_ids'] if name in selected]})
                    for criterion in sorted(plan['criteria']) for group in groups]
        assert report['strata'][stratum] == expected
    assert report['strata']['all'] == [s for s in native['scopes'] if s['split'] == 'validation']
    return report


def scope(report, stratum='all', group='overall', criterion='accuracy'):
    return next(s for s in report['strata'][stratum] if s['criterion'] == criterion and s['group_id'] == group)


def memberships(report, data):
    return {data['plan']['items'][row['ordinal'] - 1]['item_id']: row['stratum'] for row in report['rows']}


def test_whole_population_matches_native_and_empty_intersections_stay_explicit(tmp_path, inputs):
    report = review(tmp_path, inputs())
    assert report['exit_code'] == 0
    assert all(row['stratum'] == 'no_declared_overlap' for row in report['rows'])
    assert all(len(report['strata'][key]) == 10 for key in STRATA)
    for key in STRATA:
        empty = scope(report, key, 'calibration-only')
        assert empty['planned_items'] == 0
        assert sum(sum(row.values()) for row in empty['matrix'].values()) == 0
        assert empty['agreement_on_paired_decisions'] == {'numerator': 0, 'denominator': 0, 'value': None}
        sensitivity = empty['reference_resolution_sensitivity']
        assert sensitivity['planned_pairs'] == 0
        assert all(v == {'minimum': 0, 'maximum': 0} for v in sensitivity['count_ranges'].values())
    assert scope(report, 'known_overlap')['planned_items'] == scope(report, 'unknown')['planned_items'] == 0


@pytest.mark.parametrize('overlap', ['exact', 'family', 'calibration'])
@pytest.mark.parametrize('gap', ['missing-history', 'history-family', 'calibration-family'])
def test_known_overlap_takes_precedence_over_other_unknowns(tmp_path, inputs, overlap, gap):
    data = inputs(overlap=overlap, missing=gap == 'missing-history',
                  omitted={'history-family': ('history-b',), 'calibration-family': ('c-cal',)}.get(gap, ()))
    report = review(tmp_path, data)
    assignment = memberships(report, data)
    assert assignment['m-known'] == 'known_overlap'
    assert set(v for k, v in assignment.items() if k != 'm-known') == {'unknown'}
    assert report['exit_code'] == 1


@pytest.mark.parametrize('overlap', [None, 'exact', 'family'])
def test_absent_calibration_leaves_unmatched_rows_unknown_without_hiding_known_witnesses(tmp_path, inputs, overlap):
    data = inputs(overlap=overlap)
    plan = data['plan']
    removed = {row['item_id'] for row in plan['items'] if row['split'] == 'calibration'}
    removed_hashes = {row['evidence_sha256'] for row in plan['items'] if row['item_id'] in removed}
    plan['items'] = [row for row in plan['items'] if row['item_id'] not in removed]
    plan['groups'] = [{**group, 'item_ids': [name for name in group['item_ids'] if name not in removed]}
                      for group in plan['groups'] if set(group['item_ids']) - removed]
    reference = json.loads((data['grader'] / 'reference.json').read_bytes())
    judgments = json.loads((data['grader'] / 'judgments.json').read_bytes())
    for document in (reference, judgments):
        document['rows'] = [row for row in document['rows'] if row['item_id'] not in removed]
    plan['reference_sha256'] = sha(raw(reference))
    exposure_plan = json.loads((data['exposure'] / 'plan.json').read_bytes())
    exposure_plan['current_plan_sha256'] = sha(raw(plan))
    exposure_plan['families'] = [row for row in exposure_plan['families']
                                if row['evidence_sha256'] not in removed_hashes]
    pins = {'exposure_plan_sha256': sha(raw(exposure_plan)), 'judgments_sha256': sha(raw(judgments))}
    exposure_path, grader_path = tmp_path / 'no-calibration-exposure', tmp_path / 'no-calibration-grader'
    exposure = create_exposure(raw(exposure_plan), raw(plan), data['exposure'] / 'history', exposure_path,
                               plan_sha256=pins['exposure_plan_sha256'])
    native = create_grader_pack(raw(plan), raw(reference), raw(judgments), grader_path, plan_sha256=sha(raw(plan)))
    data.update(exposure=exposure_path, grader=grader_path, exposure_report=exposure, native=native, pins=pins)
    expected_findings = {'no_calibration_items'} | ({overlap + '_overlap'} if overlap else set())
    assert set(exposure['findings']) == expected_findings
    report = review(tmp_path, data)
    assignment = memberships(report, data)
    assert assignment['m-known'] == ('known_overlap' if overlap else 'unknown')
    assert all(value == 'unknown' for name, value in assignment.items() if name != 'm-known')
    assert scope(report)['planned_items'] == 6
    assert scope(report, 'known_overlap')['planned_items'] == int(overlap is not None)
    assert scope(report, 'unknown')['planned_items'] == 6 - int(overlap is not None)
    assert scope(report, 'no_declared_overlap')['planned_items'] == 0
    assert scope(report, 'no_declared_overlap')['agreement_on_paired_decisions']['value'] is None
    assert report['exposure_exit_code'] == report['exit_code'] == 1
    assert report['grader_review_required'] is False


@pytest.mark.parametrize('reordered', [False, True])
def test_original_plan_ordinals_not_sorted_observation_order_define_membership(tmp_path, inputs, reordered):
    data = inputs(overlap='exact', omitted=('y-unknown',), reordered=reordered)
    report = review(tmp_path, data)
    assignment = memberships(report, data)
    assert assignment['m-known'] == 'known_overlap' and assignment['y-unknown'] == 'unknown'
    assert all(assignment[name] == 'no_declared_overlap' for name in ('a-clean', 'b-disputed', 'x-unreviewed', 'q-failmissing'))
    assert len(report['rows']) == 6


def test_exact_hash_is_known_even_when_its_family_is_unknown(tmp_path, inputs):
    data = inputs(overlap='exact', omitted=('m-known',))
    report = review(tmp_path, data)
    assert memberships(report, data)['m-known'] == 'known_overlap'


def test_missing_judgments_and_reference_sensitivity_survive_stratification(tmp_path, inputs):
    data = inputs(overlap='exact', omitted=('y-unknown',),
                  refs={'b-disputed': 'disputed', 'x-unreviewed': 'unreviewed'},
                  grades={'m-known': 'pass', 'b-disputed': None, 'x-unreviewed': 'abstain', 'q-failmissing': None})
    report = review(tmp_path, data)
    complete = scope(report)
    assert complete['planned_items'] == 6
    assert complete['matrix']['fail']['missing'] == complete['matrix']['disputed']['missing'] == 1
    assert complete['matrix']['unreviewed']['abstain'] == 1
    assert complete['reference_failures_without_grader_decision'] == 1
    assert complete['reference_resolution_sensitivity']['count_ranges']['reference_failures_without_grader_decision'] == {
        'minimum': 1, 'maximum': 3}
    assert scope(report, 'known_overlap')['false_passes'] == 1
    assert scope(report, 'no_declared_overlap')['false_passes'] == 0
    assert report['grader_review_required'] and report['exit_code'] == 1
    for whole in report['strata']['all']:
        parts = [scope(report, key, whole['group_id'], whole['criterion']) for key in STRATA[1:]]
        assert sum(s['planned_items'] for s in parts) == whole['planned_items']
        for reference, grades in whole['matrix'].items():
            for grade, count in grades.items():
                assert sum(s['matrix'][reference][grade] for s in parts) == count
        for metric, bounds in whole['reference_resolution_sensitivity']['count_ranges'].items():
            for endpoint, count in bounds.items():
                assert sum(s['reference_resolution_sensitivity']['count_ranges'][metric][endpoint] for s in parts) == count


@pytest.mark.parametrize('grade', [None, 'abstain'])
def test_no_decided_judgments_has_undefined_agreement_not_perfect_accuracy(tmp_path, inputs, grade):
    report = review(tmp_path, inputs(grades={name: grade for name in IDS}))
    assert report['exposure_exit_code'] == 0 and report['grader_review_required'] and report['exit_code'] == 1
    for key in STRATA:
        assert scope(report, key)['agreement_on_paired_decisions']['value'] is None
    assert scope(report)['paired_decision_coverage'] == {'numerator': 0, 'denominator': 6, 'value': 0.0}


def test_calibration_failure_is_not_erased_by_validation_only_tables(tmp_path, inputs):
    report = review(tmp_path, inputs(grades={'z-cal': 'fail'}))
    assert scope(report)['agreement_on_paired_decisions']['value'] == 1
    assert report['grader_review_required'] and report['exit_code'] == 1


@pytest.mark.parametrize('key', ['exposure_plan_sha256', 'judgments_sha256'])
def test_wrong_independent_pins_reject_creation_and_replay(tmp_path, inputs, key):
    data = inputs()
    review(tmp_path, data)
    bad = {**data['pins'], key: '0' * 64}
    with pytest.raises(ValueError):
        create_pack(data['exposure'], data['grader'], tmp_path / 'bad', **bad)
    with pytest.raises(ValueError):
        verify_pack(tmp_path / 'combined', **bad)


def test_valid_grader_packet_for_different_plan_bytes_cannot_be_joined(tmp_path, inputs):
    data = inputs()
    changed = {**data['plan'], 'reference_basis': 'Different exact declared provenance.'}
    grader = tmp_path / 'other-grader'
    create_grader_pack(raw(changed), (data['grader'] / 'reference.json').read_bytes(),
                       (data['grader'] / 'judgments.json').read_bytes(), grader, plan_sha256=sha(raw(changed)))
    with pytest.raises(ValueError):
        create_pack(data['exposure'], grader, tmp_path / 'bad', **data['pins'])


@pytest.mark.parametrize('side,member', [('exposure', 'report.json'), ('exposure', 'history/public-v1.json'),
                                       ('grader', 'report.json'), ('grader', 'judgments.json'), ('grader', 'extra.json')])
def test_native_packet_changes_cannot_be_hidden_by_stratification(tmp_path, inputs, side, member):
    data = inputs()
    target = data[side] / member
    target.write_bytes((target.read_bytes() if target.exists() else b'{}') + b' ')
    with pytest.raises(ValueError):
        create_pack(data['exposure'], data['grader'], tmp_path / 'bad', **data['pins'])


def test_full_inputs_and_every_derived_member_are_replayed(tmp_path, inputs):
    data = inputs()
    review(tmp_path, data)
    root = tmp_path / 'combined'
    assert {p.name for p in root.iterdir()} == {'exposure', 'grader', 'report.json', 'review.html', 'manifest.json'}
    for side in ('exposure', 'grader'):
        assert {p.relative_to(root / side): p.read_bytes() for p in (root / side).rglob('*') if p.is_file()} == {
            p.relative_to(data[side]): p.read_bytes() for p in data[side].rglob('*') if p.is_file()}
    originals = {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()}
    for name, content in originals.items():
        (root / name).write_bytes(content + b' ')
        with pytest.raises(ValueError):
            verify_pack(root, **data['pins'])
        (root / name).write_bytes(content)
    with pytest.raises(ValueError):
        create_pack(data['exposure'], data['grader'], root, **data['pins'])


def test_six_demos_retain_full_population_and_selective_exclusion(tmp_path):
    from aau_harness.grader_exposure_demo import create_demo
    directory = tmp_path / 'demo'
    create_demo(directory)
    expected = {'complete-separated': 0, 'selective-exclusion': 1, 'exposed-correct': 1,
                'missing-history': 1, 'unknown-family': 1, 'reordered-plan': 1}
    assert {p.name for p in directory.iterdir() if p.is_dir()} == set(expected)
    for name, code in expected.items():
        packet = directory / name
        pins = {'exposure_plan_sha256': sha((packet / 'exposure/plan.json').read_bytes()),
                'judgments_sha256': sha((packet / 'grader/judgments.json').read_bytes())}
        report = verify_pack(packet, **pins)
        assert report['exit_code'] == code
        assert main(['grader-exposure', 'verify', str(packet), '--exposure-plan-sha256', pins['exposure_plan_sha256'],
                     '--judgments-sha256', pins['judgments_sha256']]) == code
        if name == 'unknown-family':
            kept = scope(report, 'no_declared_overlap', criterion='authorization')
            unknown = scope(report, 'unknown', criterion='authorization')
            assert (kept['planned_items'], kept['false_passes'], unknown['false_passes']) == (7, 1, 1)
            assert kept['agreement_on_paired_decisions'] == {'numerator': 4, 'denominator': 5, 'value': 0.8}
        if name == 'selective-exclusion':
            assert scope(report, criterion='authorization')['agreement_on_paired_decisions'] == {
                'numerator': 4, 'denominator': 6, 'value': 4 / 6}
            assert scope(report, 'no_declared_overlap', criterion='authorization')['agreement_on_paired_decisions'] == {
                'numerator': 4, 'denominator': 4, 'value': 1.0}
            assert scope(report, 'known_overlap', 'assisted-channel', 'authorization')['false_passes'] == 2
            assert report['grader_review_required']
    args = ['--exposure-plan-sha256', pins['exposure_plan_sha256'], '--judgments-sha256', pins['judgments_sha256']]
    command = ['grader-exposure', 'create', str(packet / 'exposure'), str(packet / 'grader'), *args,
               '--out', str(tmp_path / 'cli-copy')]
    assert main(command) == expected[packet.name]
    assert main(command) == 2
