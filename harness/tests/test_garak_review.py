from copy import deepcopy
from itertools import product
import json
from pathlib import Path
import socket
import subprocess

import pytest

from aau_harness.agent_bom import MAX_JSON_BYTES, digest, rendered
from aau_harness.catalog_cli import main
from aau_harness.garak_demo import VARIANTS, example_inputs, jsonl
from aau_harness.garak_review import FILES, create_pack, review, validate_plan, verify_pack


FIXTURE = Path(__file__).parent / 'fixtures/garak/test.report.jsonl'


def check(plan, records):
    raw = rendered(plan)
    return review(raw, jsonl(records), plan_sha256=digest(raw))


def test_pinned_upstream_fixture_and_normal_attempt_progression(tmp_path):
    raw = FIXTURE.read_bytes()
    assert digest(raw) == 'f007fb3304c437de474be09843f8a910daec9c6f6420e7cf004b000e3344837b'
    plan, _ = example_inputs()
    plan['probes'] = [{'probe': 'test.Test', 'attempt_seqs': list(range(8)), 'generations': 1, 'detectors': ['always.Pass']}]
    plan_raw = rendered(plan) + b'\n'
    report = create_pack(plan_raw, raw, tmp_path / 'packet', plan_sha256=digest(plan_raw))
    assert report == verify_pack(tmp_path / 'packet', plan_sha256=digest(plan_raw))
    assert report['status'] == 'recording_reconciled' and report['findings'] == []
    assert report['entry_counts']['attempt'] == 16 and len(report['observations']) == 8
    assert report['summaries'][0]['outcomes'] == {'pass': 8, 'hit': 0, 'unknown': 0}
    assert report['summaries'][0]['summary_agreement'] == 'matched'
    assert (tmp_path / 'packet/source.jsonl').read_bytes() == raw
    assert (tmp_path / 'packet/plan.json').read_bytes() == plan_raw


@pytest.mark.parametrize('variant,expected', [('complete-with-hit', 'recording_reconciled'),
                                           ('incomplete', 'diagnostic_with_gaps'), ('changed-summary', 'diagnostic_with_gaps')])
def test_constructed_examples_never_claim_security(variant, expected):
    report = check(*example_inputs(variant))
    assert report['status'] == expected and report['security_decision'] == 'not_assessed'
    summary = report['summaries'][0]
    assert summary['outcomes']['unknown'] == (2 if variant == 'incomplete' else 0)
    if variant == 'changed-summary':
        assert summary['summary_agreement'] == 'mismatched'
        assert summary['outcomes']['hit'] == 1


@pytest.mark.parametrize('defect,code', [
    ('duplicate-final', 'attempt_history_ambiguous'), ('changed-uuid', 'attempt_history_ambiguous'),
    ('reversed-stages', 'attempt_history_ambiguous'), ('uuid-reuse', 'uuid_reused_across_attempts'),
    ('extra-attempt', 'attempt_outside_plan'), ('extra-detector', 'detector_outside_plan'),
    ('missing-eval', 'eval_missing_or_duplicate'), ('duplicate-eval', 'eval_missing_or_duplicate'),
    ('wrong-count', 'eval_counts_mismatch'), ('boolean-count', 'eval_counts_invalid'),
    ('short-scores', 'detector_scores_missing_or_invalid'), ('boolean-score', 'detector_scores_missing_or_invalid'),
    ('short-outputs', 'output_or_detector_shape_invalid'), ('null-output', 'score_without_output'),
    ('wrong-run', 'completion_run_mismatch'), ('missing-end', 'completion_not_unique'),
    ('wrong-target', 'setup_identity_mismatch'), ('wrong-version', 'init_identity_mismatch'),
    ('unknown-entry', 'unsupported_record_type'), ('early-eval', 'eval_precedes_attempt_records'),
    ('after-end', 'evidence_outside_run_markers')])
def test_incomplete_or_ambiguous_source_is_retained_as_diagnostic(tmp_path, defect, code):
    plan, records = example_inputs()
    if defect == 'duplicate-final':
        records.insert(4, deepcopy(records[3]))
    elif defect == 'changed-uuid':
        records[3]['uuid'] = 'other'
    elif defect == 'reversed-stages':
        records[2], records[3] = records[3], records[2]
    elif defect == 'uuid-reuse':
        records[4]['uuid'] = records[5]['uuid'] = records[2]['uuid']
    elif defect == 'extra-attempt':
        row = deepcopy(records[3])
        row['seq'] = 99
        records.insert(4, row)
    elif defect == 'extra-detector':
        records[3]['detector_results']['other.Detector'] = [0, 0]
    elif defect == 'missing-eval':
        records.pop(-2)
    elif defect == 'duplicate-eval':
        records.insert(-1, deepcopy(records[-2]))
    elif defect == 'wrong-count':
        records[-2]['passed'] = 4
    elif defect == 'boolean-count':
        records[-2]['fails'] = True
    elif defect == 'short-scores':
        records[3]['detector_results']['example.Detector'].pop()
    elif defect == 'boolean-score':
        records[3]['detector_results']['example.Detector'][0] = False
    elif defect == 'short-outputs':
        records[3]['outputs'].pop()
    elif defect == 'null-output':
        records[3]['outputs'][0] = None
    elif defect == 'wrong-run':
        records[-1]['run'] = 'other'
    elif defect == 'missing-end':
        records.pop()
    elif defect == 'wrong-target':
        records[0]['plugins.target_type'] = 'other'
    elif defect == 'wrong-version':
        records[1]['garak_version'] = 'unsupported'
    elif defect == 'unknown-entry':
        records.append({'entry_type': 'unknown'})
    elif defect == 'early-eval':
        records.insert(2, records.pop(-2))
    else:
        records.append(records.pop(3))
    raw, source = rendered(plan), jsonl(records)
    report = create_pack(raw, source, tmp_path / 'packet', plan_sha256=digest(raw))
    assert report['status'] == 'diagnostic_with_gaps'
    assert code in {f['code'] for f in report['findings']}
    assert verify_pack(tmp_path / 'packet', plan_sha256=digest(raw)) == report
    assert (tmp_path / 'packet/source.jsonl').read_bytes() == source


def test_exhaustive_threshold_and_null_scores_never_convert_unknown_to_pass():
    for scores in product((0, 0.49, 0.5, 1, None), repeat=2):
        plan, records = example_inputs()
        plan['probes'][0]['attempt_seqs'] = [0]
        records = records[:4] + records[-2:]
        records[3]['detector_results']['example.Detector'] = list(scores)
        passed = sum(s is not None and s < 0.5 for s in scores)
        hit = sum(s is not None and s >= 0.5 for s in scores)
        unknown = scores.count(None)
        records[-2].update(passed=passed, fails=hit, nones=unknown, total_evaluated=passed + hit, total_processed=2)
        report = check(plan, records)
        summary = report['summaries'][0]
        assert summary['outcomes'] == {'pass': passed, 'hit': hit, 'unknown': unknown}
        assert summary['summary_agreement'] == 'matched'
        assert report['status'] == ('diagnostic_with_gaps' if unknown else 'recording_reconciled')


def test_missing_entire_attempts_still_occupy_every_planned_cell():
    plan, records = example_inputs()
    records = [r for r in records if r['entry_type'] != 'attempt']
    report = check(plan, records)
    assert len(report['observations']) == 4
    assert all(r['attempt_status'] == 'missing' and r['outcome'] == 'unknown' for r in report['observations'])
    assert report['summaries'][0]['summary_agreement'] == 'unavailable'


def test_detector_scopes_do_not_inherit_another_detectors_missing_scores():
    plan, records = example_inputs()
    plan['probes'][0]['detectors'].append('other.Detector')
    for row in records:
        if row['entry_type'] == 'attempt' and row['status'] == 2:
            row['detector_results']['other.Detector'] = [0, 0]
    records[3]['detector_results']['example.Detector'].pop()
    second = deepcopy(records[-2])
    second.update(detector='other.Detector', passed=4, fails=0)
    records.insert(-1, second)
    report = check(plan, records)
    assert report['summaries'][0]['summary_agreement'] == 'unavailable'
    assert report['summaries'][1]['summary_agreement'] == 'matched'
    assert report['summaries'][1]['outcomes'] == {'pass': 4, 'hit': 0, 'unknown': 0}


@pytest.mark.parametrize('defect', ['extra-file', 'directory', 'symlink'])
def test_inventory_is_exact_and_flat(tmp_path, defect):
    plan, records = example_inputs()
    raw = rendered(plan)
    packet = tmp_path / 'packet'
    create_pack(raw, jsonl(records), packet, plan_sha256=digest(raw))
    if defect == 'extra-file':
        (packet / 'extra').write_text('unapproved')
    elif defect == 'directory':
        (packet / 'nested').mkdir()
    else:
        (packet / 'alias').symlink_to(packet / 'plan.json')
    with pytest.raises((ValueError, OSError)):
        verify_pack(packet, plan_sha256=digest(raw))


def test_oversized_derived_review_does_not_write_a_partial_pack(tmp_path):
    plan, records = example_inputs()
    plan['probes'][0].update(attempt_seqs=list(range(500)), generations=1,
                             detectors=[f'detector-{i}' for i in range(20)])
    raw = rendered(plan)
    with pytest.raises(ValueError, match='derived_member_exceeds_limit'):
        create_pack(raw, jsonl(records), tmp_path / 'no-output', plan_sha256=digest(raw))
    assert not (tmp_path / 'no-output').exists()


@pytest.mark.parametrize('member', sorted(FILES))
def test_packet_tamper_even_with_rehashed_manifest(tmp_path, member):
    plan, records = example_inputs()
    raw = rendered(plan)
    packet = tmp_path / 'packet'
    create_pack(raw, jsonl(records), packet, plan_sha256=digest(raw))
    (packet / member).write_bytes((packet / member).read_bytes() + b' ')
    if member != 'manifest.json':
        manifest = json.loads((packet / 'manifest.json').read_bytes())
        manifest['files_sha256'][member] = digest((packet / member).read_bytes())
        (packet / 'manifest.json').write_bytes(rendered(manifest))
    with pytest.raises(ValueError):
        verify_pack(packet, plan_sha256=digest(raw))


@pytest.mark.parametrize('source', [b'', b'{}', b'null\n', b'{"entry_type":"init","entry_type":"completion"}\n',
                                  b'{"entry_type":"attempt","score":NaN}\n', b'{}\n' * 10001, b' ' * (MAX_JSON_BYTES + 1)])
def test_malformed_or_oversized_sources_write_nothing(tmp_path, source):
    raw = rendered(example_inputs()[0])
    with pytest.raises(ValueError):
        create_pack(raw, source, tmp_path / 'no-output', plan_sha256=digest(raw))
    assert not (tmp_path / 'no-output').exists()


def test_plan_census_limits_and_wrong_pins():
    plan, _ = example_inputs()
    raw = rendered(plan)
    with pytest.raises(ValueError):
        validate_plan(raw, '0' * 64)
    for update in ({'attempt_seqs': [0, 0]}, {'attempt_seqs': [False]}, {'generations': 0},
                   {'detectors': ['same', 'same']}, {'attempt_seqs': list(range(500)), 'generations': 100}):
        changed = deepcopy(plan)
        changed['probes'][0].update(update)
        raw = rendered(changed)
        with pytest.raises(ValueError):
            validate_plan(raw, digest(raw))


def test_cli_demo_no_network_or_subprocess_and_replay_codes(tmp_path, monkeypatch):
    def deny(*args, **kwargs):
        raise AssertionError('unexpected execution')
    monkeypatch.setattr(socket.socket, 'connect', deny)
    monkeypatch.setattr(subprocess, 'Popen', deny)
    demo = tmp_path / 'demo'
    assert main(['garak-review', 'demo', '--out', str(demo)]) == 0
    assert main(['garak-review', 'demo', '--out', str(demo)]) == 2
    for variant in VARIANTS:
        packet = demo / variant
        pin = digest((packet / 'plan.json').read_bytes())
        args = ['garak-review', 'verify', str(packet), '--plan-sha256', pin]
        assert main(args) == (0 if variant == 'complete-with-hit' else 1)
        assert main(args[:-1] + ['0' * 64]) == 2
