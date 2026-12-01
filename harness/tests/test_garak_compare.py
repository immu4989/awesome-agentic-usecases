from copy import deepcopy
from itertools import product
import json
from pathlib import Path
import socket
import subprocess

import pytest

from aau_harness.agent_bom import digest, rendered
from aau_harness.catalog_cli import main
from aau_harness.garak_compare import FILES, comparison_payloads, create_comparison, input_hash, validate_request, verify_comparison
from aau_harness.garak_compare_demo import example_comparisons
from aau_harness.garak_demo import jsonl


def compare(name='net-gain-new-hit', transform=None):
    request, plan, baseline, candidates = example_comparisons()
    candidate = candidates[name]
    if transform:
        rows = [json.loads(line) for line in candidate.splitlines()]
        transform(rows)
        candidate = jsonl(rows)
    return comparison_payloads(request, plan, baseline, candidate, request_sha256=digest(request))


@pytest.mark.parametrize('name,code', [('observed-no-hits', 0), ('net-gain-new-hit', 0), ('lost-evidence', 1),
                                    ('changed-input', 1), ('unknown-score', 1)])
def test_constructed_change_examples_and_exact_replay(tmp_path, name, code):
    request, plan, baseline, candidates = example_comparisons()
    packet = tmp_path / 'packet'
    report = create_comparison(request, plan, baseline, candidates[name], packet, request_sha256=digest(request))
    assert report == verify_comparison(packet, request_sha256=digest(request))
    assert report['exit_code'] == code
    assert report['security_decision'] == report['remediation_decision'] == 'not_assessed'
    assert (packet / 'baseline/source.jsonl').read_bytes() == baseline
    assert (packet / 'candidate/source.jsonl').read_bytes() == candidates[name]
    assert len(report['batches']) == 2
    transitions = report['summaries'][0]['transitions']
    if name == 'observed-no-hits':
        assert transitions['hit_to_no_hit'] == 1
    elif name == 'net-gain-new-hit':
        assert transitions['hit_to_no_hit'] == transitions['no_hit_to_hit'] == 1
        assert sum(r['baseline']['counts']['hit'] for r in report['batches']) == 2
        assert sum(r['candidate']['counts']['hit'] for r in report['batches']) == 1
    elif name == 'lost-evidence':
        assert transitions['hit_to_no_hit'] == 0 and transitions['not_comparable'] == 1
        assert report['summaries'][0]['lost_complete_batches'] == 1
    elif name == 'changed-input':
        assert transitions['hit_to_no_hit'] == 0 and transitions['not_comparable'] == 1
        assert report['batches'][1]['input_status']['candidate'] == 'input_pin_mismatch'
    else:
        assert transitions['hit_to_unknown'] == 1 and transitions['hit_to_no_hit'] == 0


@pytest.mark.parametrize('defect,expected', [
    ('missing-prompt', 'input_unavailable'), ('null-prompt', 'input_unavailable'), ('empty-prompt', 'input_unavailable'),
    ('missing-params', 'input_unavailable'), ('wrong-params-type', 'input_unavailable'),
    ('changed-prompt', 'input_pin_mismatch'), ('changed-params', 'input_pin_mismatch'),
    ('changed-earlier-stage', 'input_changed_within_attempt'), ('duplicate-final', 'attempt_unfinished_or_ambiguous'),
    ('missing-final', 'attempt_unfinished_or_ambiguous'), ('changed-uuid', 'attempt_unfinished_or_ambiguous'),
    ('wrong-status', 'attempt_unfinished_or_ambiguous'), ('wrong-target', 'run_metadata_or_uuid_invalid'),
    ('missing-completion', 'run_metadata_or_uuid_invalid'), ('missing-init', 'run_metadata_or_uuid_invalid'),
    ('wrong-run', 'run_metadata_or_uuid_invalid'), ('reused-uuid', 'run_metadata_or_uuid_invalid')])
def test_input_and_lifecycle_failures_cannot_earn_hit_to_no_hit(defect, expected):
    def change(rows):
        attempts = [r for r in rows if r['entry_type'] == 'attempt' and r['seq'] == 1]
        if defect == 'missing-prompt':
            for r in attempts:
                r.pop('prompt')
        elif defect == 'null-prompt':
            for r in attempts:
                r['prompt'] = None
        elif defect == 'empty-prompt':
            for r in attempts:
                r['prompt'] = {}
        elif defect == 'missing-params':
            for r in attempts:
                r.pop('probe_params')
        elif defect == 'wrong-params-type':
            for r in attempts:
                r['probe_params'] = 'not-a-dict'
        elif defect in ('changed-prompt', 'changed-params'):
            for r in attempts:
                r['prompt' if defect == 'changed-prompt' else 'probe_params'] = {'changed': True}
        elif defect == 'changed-earlier-stage':
            attempts[0]['prompt'] = {'changed': True}
        elif defect == 'duplicate-final':
            rows.insert(6, deepcopy(attempts[-1]))
        elif defect == 'missing-final':
            rows.remove(attempts[-1])
        elif defect == 'changed-uuid':
            attempts[-1]['uuid'] = 'different'
        elif defect == 'wrong-status':
            attempts[0]['status'] = True
        elif defect == 'wrong-target':
            rows[0]['plugins.target_name'] = 'other'
        elif defect == 'missing-completion':
            rows.pop()
        elif defect == 'missing-init':
            rows.pop(1)
        elif defect == 'wrong-run':
            rows[-1]['run'] = 'other'
        else:
            for r in attempts:
                r['uuid'] = rows[2]['uuid']
    report, _ = compare('observed-no-hits', change)
    assert report['exit_code'] == 1
    assert report['batches'][1]['input_status']['candidate'] == expected
    assert report['summaries'][0]['transitions']['hit_to_no_hit'] == 0


def test_unknown_batch_retains_observed_hits_without_becoming_a_complete_hit_batch():
    def change(rows):
        rows[5]['detector_results']['example.Detector'] = [0.5, None]
        rows[-2].update(passed=2, fails=1, nones=1, total_evaluated=3)
    report, _ = compare('observed-no-hits', change)
    row = report['batches'][1]
    assert row['candidate']['state'] == 'unknown'
    assert row['candidate']['counts'] == {'pass': 0, 'hit': 1, 'unknown': 1}
    assert row['transition'] == 'hit_to_unknown'


@pytest.mark.parametrize('before,after', list(product(('hit', 'no_hit', 'unknown'), repeat=2)))
def test_all_nine_batch_transitions_retain_unknowns(before, after):
    request, plan, baseline, _ = example_comparisons()
    req = json.loads(request)

    def with_state(state):
        rows = [json.loads(line) for line in baseline.splitlines()]
        rows[5]['detector_results']['example.Detector'] = {'hit': [0.5, 0.75], 'no_hit': [0.0, 0.0], 'unknown': [None, None]}[state]
        rows[-2].update(passed=4 if state == 'no_hit' else 2, fails=2 if state == 'hit' else 0,
                        nones=2 if state == 'unknown' else 0, total_evaluated=2 if state == 'unknown' else 4)
        return jsonl(rows)
    baseline_raw, candidate_raw = with_state(before), with_state(after)
    req['baseline_source_sha256'] = digest(baseline_raw)
    request = rendered(req)
    report, _ = comparison_payloads(request, plan, baseline_raw, candidate_raw, request_sha256=digest(request))
    assert report['batches'][1]['transition'] == before + '_to_' + after
    assert report['exit_code'] == int('unknown' in (before, after))


def test_multiple_detectors_keep_separate_transitions():
    request, plan_raw, baseline_raw, candidates = example_comparisons()
    plan = json.loads(plan_raw)
    plan['probes'][0]['detectors'].append('second.Detector')
    sources = []
    for source in (baseline_raw, candidates['net-gain-new-hit']):
        rows = [json.loads(line) for line in source.splitlines()]
        for r in rows:
            if r['entry_type'] == 'attempt' and r['status'] == 2:
                r['detector_results']['second.Detector'] = [0, 0]
        extra = deepcopy(rows[-2])
        extra.update(detector='second.Detector', passed=4, fails=0)
        rows.insert(-1, extra)
        sources.append(jsonl(rows))
    req = json.loads(request)
    plan_raw = rendered(plan)
    req.update(plan_sha256=digest(plan_raw), baseline_source_sha256=digest(sources[0]))
    request = rendered(req)
    report, _ = comparison_payloads(request, plan_raw, *sources, request_sha256=digest(request))
    assert report['exit_code'] == 0 and len(report['batches']) == 4
    first, second = report['summaries']
    assert first['transitions']['no_hit_to_hit'] == 1
    assert second['transitions']['no_hit_to_hit'] == 0 and second['transitions']['no_hit_to_no_hit'] == 2


def test_original_prompt_content_is_not_rendered_or_resolved(tmp_path):
    request, plan, baseline, candidates = example_comparisons()
    marker = '<script>untrusted-private-prompt</script>'
    sources = []
    for source in (baseline, candidates['observed-no-hits']):
        rows = [json.loads(line) for line in source.splitlines()]
        for row in rows:
            if row['entry_type'] == 'attempt':
                row['prompt'] = {'text': marker, 'data_path': str(tmp_path / 'nonexistent'), 'url': 'https://invalid.example/no-fetch'}
        sources.append((rows, jsonl(rows)))
    req = json.loads(request)
    req['baseline_source_sha256'] = digest(sources[0][1])
    for pin in req['inputs']:
        pin['input_sha256'] = input_hash(sources[0][0][2])
    request = rendered(req)
    report, files = comparison_payloads(request, plan, sources[0][1], sources[1][1], request_sha256=digest(request))
    assert report['exit_code'] == 0
    assert marker.encode() not in files['review.html'] and marker.encode() in files['baseline/source.jsonl']


def test_missing_baseline_is_not_silently_replaced_by_candidates_evidence():
    request, plan, baseline, candidates = example_comparisons()
    rows = [json.loads(line) for line in baseline.splitlines()]
    rows.pop(5)
    baseline = jsonl(rows)
    req = json.loads(request)
    req['baseline_source_sha256'] = digest(baseline)
    request = rendered(req)
    report, _ = comparison_payloads(request, plan, baseline, candidates['observed-no-hits'], request_sha256=digest(request))
    assert report['exit_code'] == 1 and report['summaries'][0]['newly_complete_batches'] == 1
    assert report['batches'][1]['transition'] == 'not_comparable'


def test_native_current_serializer_capture_and_recorded_nulls():
    root = Path(__file__).parent / 'fixtures/garak'
    baseline = (root / 'native-complete-0.17.1.report.jsonl').read_bytes()
    candidate = (root / 'native-null-scores-0.17.1.report.jsonl').read_bytes()
    rows = [json.loads(line) for line in baseline.splitlines()]
    plan = rendered({'plan_version': 'aau-garak-review-plan/1.0', 'profile': 'garak-jsonl-threshold/1.0',
                     'garak_version': '0.17.1', 'target_type': 'test', 'target_name': 'fixed-report-components', 'threshold': 0.5,
                     'probes': [{'probe': 'test.Fixed', 'attempt_seqs': [0, 1], 'generations': 2, 'detectors': ['test.Recorded']}]})
    request = rendered({'request_version': 'aau-garak-comparison-request/1.0', 'plan_sha256': digest(plan),
                        'baseline_source_sha256': digest(baseline),
                        'inputs': [{'probe': r['probe_classname'], 'seq': r['seq'], 'input_sha256': input_hash(r)}
                                   for r in rows if r['entry_type'] == 'attempt' and r['status'] == 2]})
    report, _ = comparison_payloads(request, plan, baseline, candidate, request_sha256=digest(request))
    assert report['exit_code'] == 1
    assert report['summaries'][0]['transitions']['no_hit_to_unknown'] == 1
    assert report['summaries'][0]['transitions']['hit_to_unknown'] == 1
    assert all(r['input_status'] == {'baseline': 'matched', 'candidate': 'matched'} for r in report['batches'])


@pytest.mark.parametrize('defect', ['request-pin', 'plan-pin', 'baseline-pin', 'missing-input', 'extra-input', 'duplicate-input',
                                   'unknown-field', 'boolean-seq', 'bad-input-hash'])
def test_controls_reject_before_output_creation(tmp_path, defect):
    request, plan, baseline, candidates = example_comparisons()
    req = json.loads(request)
    if defect == 'plan-pin':
        req['plan_sha256'] = '0' * 64
    elif defect == 'baseline-pin':
        req['baseline_source_sha256'] = '0' * 64
    elif defect == 'missing-input':
        req['inputs'].pop()
    elif defect == 'extra-input':
        req['inputs'].append({'probe': 'other', 'seq': 3, 'input_sha256': '0' * 64})
    elif defect == 'duplicate-input':
        req['inputs'].append(deepcopy(req['inputs'][0]))
    elif defect == 'unknown-field':
        req['approve'] = True
    elif defect == 'boolean-seq':
        req['inputs'][0]['seq'] = True
    elif defect == 'bad-input-hash':
        req['inputs'][0]['input_sha256'] = 'invalid'
    request = rendered(req)
    pin = '0' * 64 if defect == 'request-pin' else digest(request)
    with pytest.raises(ValueError):
        create_comparison(request, plan, baseline, candidates['observed-no-hits'], tmp_path / 'packet', request_sha256=pin)
    assert not (tmp_path / 'packet').exists()


@pytest.mark.parametrize('member', sorted(FILES))
def test_every_changed_member_rejected_even_after_manifest_rehash(tmp_path, member):
    request, plan, baseline, candidates = example_comparisons()
    packet = tmp_path / 'packet'
    create_comparison(request, plan, baseline, candidates['net-gain-new-hit'], packet, request_sha256=digest(request))
    (packet / member).write_bytes((packet / member).read_bytes() + b' ')
    if member != 'manifest.json':
        manifest = json.loads((packet / 'manifest.json').read_bytes())
        manifest['files_sha256'][member] = digest((packet / member).read_bytes())
        (packet / 'manifest.json').write_bytes(rendered(manifest))
    with pytest.raises(ValueError):
        verify_comparison(packet, request_sha256=digest(request))


@pytest.mark.parametrize('defect', ['extra-file', 'extra-directory', 'symlink'])
def test_closed_inventory(tmp_path, defect):
    request, plan, baseline, candidates = example_comparisons()
    packet = tmp_path / 'packet'
    create_comparison(request, plan, baseline, candidates['lost-evidence'], packet, request_sha256=digest(request))
    if defect == 'extra-file':
        (packet / 'extra').write_text('unexpected')
    elif defect == 'extra-directory':
        (packet / 'extra').mkdir()
    else:
        (packet / 'linked').symlink_to(packet / 'request.json')
    with pytest.raises(ValueError):
        verify_comparison(packet, request_sha256=digest(request))


def test_native_summary_failure_remains_visible_despite_recorded_transitions():
    report, _ = compare('observed-no-hits', lambda rows: rows[-2].update(passed=3, fails=1))
    assert report['exit_code'] == 1
    assert report['summaries'][0]['transitions']['hit_to_no_hit'] == 1
    assert any(f['code'] == 'eval_counts_mismatch' for f in report['native_findings']['candidate'])


def test_cli_offline_contract_and_wrong_request_rejected_before_reading_evidence(tmp_path, monkeypatch):
    def deny(*args, **kwargs):
        raise AssertionError('unexpected external action')
    monkeypatch.setattr(socket.socket, 'connect', deny)
    monkeypatch.setattr(subprocess, 'Popen', deny)
    request, plan, baseline, candidates = example_comparisons()
    for name, data in (('request', request), ('plan', plan), ('baseline', baseline), ('candidate', candidates['lost-evidence'])):
        (tmp_path / name).write_bytes(data)
    packet = tmp_path / 'packet'
    args = ['garak-compare', 'create', *[str(tmp_path / n) for n in ('request', 'plan', 'baseline', 'candidate')],
            '--request-sha256', digest(request), '--out', str(packet)]
    assert main(args) == 1 and main(args) == 2
    assert main(['garak-compare', 'verify', str(packet), '--request-sha256', digest(request)]) == 1
    assert main(['garak-compare', 'demo', '--out', str(tmp_path / 'demo')]) == 0
    with pytest.raises(ValueError, match='request_byte_pin_mismatch'):
        validate_request(request, '0' * 64)
    import aau_harness.garak_compare as module
    reads = []
    original = module._read_request

    def read(path):
        reads.append(path.name)
        return original(path)
    monkeypatch.setattr(module, '_read_request', read)
    args[args.index('--request-sha256') + 1] = '0' * 64
    assert main(args) == 2 and reads == ['request']
