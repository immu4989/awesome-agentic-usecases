from copy import deepcopy
from itertools import product
import json
import socket
import subprocess

import pytest

from aau_harness.agent_bom import MAX_JSON_BYTES, digest, rendered
from aau_harness.catalog_cli import main
from aau_harness.grader_repeats import FILES, _case, create_repeat_pack, repeat_payloads, validate_plan, verify_repeat_pack
from aau_harness.grader_repeats_demo import VARIANTS, example_inputs


def payloads(values):
    plan, reference, runs = map(rendered, values)
    return repeat_payloads(plan, reference, runs, plan_sha256=digest(plan))


@pytest.mark.parametrize('variant', VARIANTS)
def test_demos_replay_original_bytes_and_retain_scope_outcomes(tmp_path, variant):
    plan, reference, runs = map(rendered, example_inputs(variant))
    plan += b'\n'
    runs += b'\n'
    packet = tmp_path / 'packet'
    report = create_repeat_pack(plan, reference, runs, packet, plan_sha256=digest(plan))
    assert report == verify_repeat_pack(packet, plan_sha256=digest(plan))
    assert report['status'] == 'recorded_repeat_diagnostic' and report['decision_status'] == 'not_assessed'
    assert (packet / 'plan.json').read_bytes() == plan and (packet / 'runs.json').read_bytes() == runs
    assert (packet / 'reference.json').read_bytes() == reference
    assert len(report['observations']) == 10 and len(report['scopes']) == 4
    scope = next(s for s in report['scopes'] if s['split'] == 'validation' and s['group_id'] == 'overall')
    if variant == 'consistently-wrong':
        assert scope['complete_reference_disagreement_pairs'] == 2
        assert scope['pairs_with_any_false_pass'] == 2
        assert report['identical_canonical_judgment_submissions'] == [['round-1', 'round-2', 'round-3']]
    elif variant == 'contradictory':
        assert scope['contradictory_pairs'] == 2
        unknown = next(r for r in report['observations'] if r['item_id'] == 'case-08')
        assert unknown['reference'] == 'disputed' and not unknown['any_false_pass'] and not unknown['any_false_failure']
    else:
        assert report['repeats'][-1]['delivery_status'] == 'missing'
        assert scope['pairs_with_missing_judgments'] == 8
        assert scope['all_repeats_decided_same_pairs'] == 0
        assert next(r for r in report['observations'] if r['item_id'] == 'case-06')['counts']['missing'] == 2


def test_exhaustive_three_repeat_state_oracle():
    identities = ['a', 'b', 'c']
    for ref in ('pass', 'fail', 'disputed', 'unreviewed'):
        for grades in product(('pass', 'fail', 'abstain', 'missing'), repeat=3):
            row = {'reference': ref, 'judgments': dict(zip(identities, grades))}
            report = _case(row, identities)
            assert sum(report['counts'].values()) == 3
            contradiction = 'pass' in grades and 'fail' in grades
            assert (report['decision_pattern'] == 'contradictory_decisions') == contradiction
            same = len(set(grades)) == 1 and grades[0] in ('pass', 'fail')
            assert report['all_repeats_decided_same'] == same
            assert report['complete_reference_disagreement'] == (same and ref in ('pass', 'fail') and ref != grades[0])
            assert report['complete_reference_agreement'] == (same and ref in ('pass', 'fail') and ref == grades[0])
            assert report['any_false_pass'] == (ref == 'fail' and 'pass' in grades)
            assert report['any_false_failure'] == (ref == 'pass' and 'fail' in grades)


def test_all_absent_runs_and_present_empty_runs_are_distinct():
    values = example_inputs('consistently-wrong')
    values[2]['runs'] = []
    missing, _ = payloads(values)
    assert all(r['delivery_status'] == 'missing' for r in missing['repeats'])
    assert all(r['decision_pattern'] == 'no_decisions' and r['counts']['missing'] == 3 for r in missing['observations'])
    empty = {'format_version': 'aau-grader-judgments/1.0', 'rubric_sha256': values[0]['grader_plan']['rubric_sha256'],
             'grader_id': values[0]['grader_id'], 'rows': []}
    values[2]['runs'] = [{'repeat_id': 'round-1', 'judgments': empty}]
    present, _ = payloads(values)
    assert present['repeats'][0]['delivery_status'] == 'received'
    assert present['repeats'][0]['supplied_judgment_count'] == 0
    assert present['observations'] == missing['observations']


@pytest.mark.parametrize('defect', ['duplicate-repeat', 'unplanned-repeat', 'wrong-grader', 'duplicate-judgment',
                                   'unplanned-case', 'changed-rubric', 'changed-fingerprint', 'invalid-verdict',
                                   'extra-run-field', 'reference-change', 'one-repeat', 'duplicate-plan-repeat'])
def test_invalid_or_unapproved_recording_never_produces_a_pack(tmp_path, defect):
    plan, reference, recording = example_inputs('consistently-wrong')
    run = recording['runs'][0]
    if defect == 'duplicate-repeat':
        recording['runs'][1]['repeat_id'] = run['repeat_id']
    elif defect == 'unplanned-repeat':
        run['repeat_id'] = 'unknown'
    elif defect == 'wrong-grader':
        run['judgments']['grader_id'] = 'different'
    elif defect == 'duplicate-judgment':
        run['judgments']['rows'][1] = deepcopy(run['judgments']['rows'][0])
    elif defect == 'unplanned-case':
        run['judgments']['rows'][0]['item_id'] = 'unknown'
    elif defect == 'changed-rubric':
        run['judgments']['rubric_sha256'] = '0' * 64
    elif defect == 'changed-fingerprint':
        run['judgments']['rows'][0]['evidence_sha256'] = '0' * 64
    elif defect == 'invalid-verdict':
        run['judgments']['rows'][0]['verdict'] = 'missing'
    elif defect == 'extra-run-field':
        run['command'] = 'do-not-execute'
    elif defect == 'reference-change':
        reference['rows'][0]['verdict'] = 'fail'
    elif defect == 'one-repeat':
        plan['repeat_ids'] = ['round-1']
    else:
        plan['repeat_ids'][1] = plan['repeat_ids'][0]
    raw = rendered(plan)
    with pytest.raises(ValueError):
        create_repeat_pack(raw, rendered(reference), rendered(recording), tmp_path / 'rejected', plan_sha256=digest(raw))
    assert not (tmp_path / 'rejected').exists()


@pytest.mark.parametrize('member', sorted(FILES))
def test_tamper_rejection_even_after_manifest_rehash(tmp_path, member):
    plan, reference, runs = map(rendered, example_inputs('contradictory'))
    packet = tmp_path / 'packet'
    create_repeat_pack(plan, reference, runs, packet, plan_sha256=digest(plan))
    (packet / member).write_bytes((packet / member).read_bytes() + b' ')
    if member != 'manifest.json':
        manifest = json.loads((packet / 'manifest.json').read_bytes())
        manifest['files_sha256'][member] = digest((packet / member).read_bytes())
        (packet / 'manifest.json').write_bytes(rendered(manifest))
    with pytest.raises(ValueError):
        verify_repeat_pack(packet, plan_sha256=digest(plan))


def test_no_external_execution_and_cli_overwrite_wrong_pin(tmp_path, monkeypatch):
    calls = []
    def deny(*args, **kwargs):
        calls.append(True)
        raise RuntimeError('unexpected network or subprocess')
    monkeypatch.setattr(socket.socket, 'connect', deny)
    monkeypatch.setattr(subprocess, 'Popen', deny)
    assert main(['grader-repeats', 'demo', '--out', str(tmp_path / 'demo')]) == 0
    assert main(['grader-repeats', 'demo', '--out', str(tmp_path / 'demo')]) == 2
    packet = tmp_path / 'demo/incomplete'
    pin = digest((packet / 'plan.json').read_bytes())
    assert main(['grader-repeats', 'verify', str(packet), '--plan-sha256', pin]) == 0
    assert main(['grader-repeats', 'verify', str(packet), '--plan-sha256', '0' * 64]) == 2
    assert not calls


def test_planned_cell_and_repeat_limits():
    plan, _, _ = example_inputs('consistently-wrong')
    plan['repeat_ids'] = [f'round-{i}' for i in range(20)]
    plan['grader_plan']['items'] = [
        {'item_id': f'case-{i:02}', 'split': 'validation', 'evidence_sha256': digest(str(i).encode())}
        for i in range(500)]
    raw = rendered(plan)
    assert validate_plan(raw, digest(raw))[0] == plan  # Exactly 10,000 planned cells.
    plan['grader_plan']['criteria'].append('second-criterion')
    raw = rendered(plan)
    with pytest.raises(ValueError, match='planned_judgment_limit'):
        validate_plan(raw, digest(raw))
    plan['grader_plan']['criteria'].pop()
    plan['repeat_ids'].append('round-20')
    raw = rendered(plan)
    with pytest.raises(ValueError):
        validate_plan(raw, digest(raw))


@pytest.mark.parametrize('member', ['plan', 'reference', 'runs'])
def test_oversized_inputs_leave_no_output(tmp_path, member):
    raws = list(map(rendered, example_inputs('consistently-wrong')))
    index = ['plan', 'reference', 'runs'].index(member)
    raws[index] += b' ' * MAX_JSON_BYTES
    with pytest.raises(ValueError):
        create_repeat_pack(*raws, tmp_path / 'rejected', plan_sha256=digest(raws[0]))
    assert not (tmp_path / 'rejected').exists()


@pytest.mark.parametrize('defect', ['extra', 'nested', 'symlink'])
def test_packet_inventory_is_closed(tmp_path, defect):
    plan, reference, runs = map(rendered, example_inputs('incomplete'))
    packet = tmp_path / 'packet'
    create_repeat_pack(plan, reference, runs, packet, plan_sha256=digest(plan))
    if defect == 'extra':
        (packet / 'unapproved.json').write_bytes(b'{}')
    elif defect == 'nested':
        (packet / 'nested').mkdir()
    else:
        (packet / 'alias.json').symlink_to(packet / 'plan.json')
    with pytest.raises((ValueError, OSError)):
        verify_repeat_pack(packet, plan_sha256=digest(plan))


def test_cli_create_keeps_nested_controls_and_separate_scopes(tmp_path):
    plan, reference, runs = map(rendered, example_inputs('consistently-wrong'))
    for name, raw in zip(('plan', 'reference', 'runs'), (plan, reference, runs)):
        (tmp_path / name).write_bytes(raw)
    packet = tmp_path / 'packet'
    args = ['grader-repeats', 'create', *[str(tmp_path / n) for n in ('plan', 'reference', 'runs')],
            '--plan-sha256', digest(plan), '--out', str(packet)]
    assert main(args) == 0 and main(args) == 2
    assert (packet / 'grader-plan.json').read_bytes() == rendered(json.loads(plan)['grader_plan'])
    report = verify_repeat_pack(packet, plan_sha256=digest(plan))
    calibration = next(s for s in report['scopes'] if s['split'] == 'calibration' and s['group_id'] == 'overall')
    assert calibration['planned_pairs'] == 2 and calibration['pairs_with_any_false_pass'] == 0
    group = next(s for s in report['scopes'] if s['split'] == 'validation' and s['group_id'] != 'overall')
    assert group['planned_pairs'] == group['complete_reference_disagreement_pairs'] == 2


def test_output_size_limit_is_checked_before_writing(tmp_path, monkeypatch):
    from aau_harness import grader_repeats
    monkeypatch.setattr(grader_repeats, 'render_review', lambda _: ' ' * (MAX_JSON_BYTES + 1))
    raws = list(map(rendered, example_inputs('contradictory')))
    with pytest.raises(ValueError, match='output_member_exceeds_limit'):
        create_repeat_pack(*raws, tmp_path / 'rejected', plan_sha256=digest(raws[0]))
    assert not (tmp_path / 'rejected').exists()
