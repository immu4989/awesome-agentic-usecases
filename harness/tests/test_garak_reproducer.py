from copy import deepcopy
import json
from pathlib import Path
import random
import socket
import subprocess

import pytest

from aau_harness.agent_bom import digest, rendered
from aau_harness.catalog_cli import main
from aau_harness.garak_demo import VARIANTS, example_inputs, jsonl
from aau_harness.garak_reproducer import FILES, create_reproducer, minimize, reproducer_payloads, verify_reproducer, verify_source
from aau_harness.garak_review import verify_pack


CANARY = 'ConfidentialOrganizationCanary'


def private_inputs(variant='complete-with-hit'):
    plan, records = example_inputs(variant)
    plan['target_type'], plan['target_name'] = CANARY, CANARY + ' client project'
    plan['probes'][0].update(probe=CANARY + '.Probe', detectors=[CANARY + '.Detector'], attempt_seqs=[42, 99])
    for row in records:
        row['private_payload'] = {'token': CANARY, 'path': '/' + CANARY, 'config': CANARY}
        if row['entry_type'] == 'start_run setup':
            row['plugins.target_type'], row['plugins.target_name'] = plan['target_type'], plan['target_name']
        elif row['entry_type'] in ('init', 'completion'):
            row['run'] = CANARY + '-run'
        elif row['entry_type'] == 'attempt':
            row['probe_classname'] = CANARY + '.Probe'
            row['uuid'] = CANARY + '-uuid-' + str(row['seq'])
            row['seq'] = [42, 99][row['seq']]
            row['outputs'] = [{'text': CANARY, 'data_path': '/' + CANARY}] * 2
            row['prompt'] = {'text': CANARY}
            row['detector_results'] = {CANARY + '.Detector': scores for scores in row['detector_results'].values()}
        elif row['entry_type'] == 'eval':
            row['probe'], row['detector'] = CANARY + '.Probe', CANARY + '.Detector'
    return rendered(plan), jsonl(records)


@pytest.mark.parametrize('variant', VARIANTS)
def test_private_payloads_and_hashes_removed_but_diagnostic_preserved(tmp_path, variant):
    plan, source = private_inputs(variant)
    packet = tmp_path / 'packet'
    report = create_reproducer(plan, source, packet, plan_sha256=digest(plan))
    assert report == verify_reproducer(packet) == verify_source(packet, plan, source, plan_sha256=digest(plan))
    exported = b'\n'.join((packet / n).read_bytes() for n in sorted(FILES))
    assert CANARY.encode() not in exported
    assert digest(plan).encode() not in exported and digest(source).encode() not in exported
    assert report['security_decision'] == report['disclosure_decision'] == 'not_assessed'
    native = verify_pack(packet / 'scan', plan_sha256=report['synthetic_plan_sha256'])
    assert native['status'] == ('recording_reconciled' if variant == 'complete-with-hit' else 'diagnostic_with_gaps')
    assert report['observation_count'] == 4


@pytest.mark.parametrize('capture', ['native-complete', 'native-null-scores'])
def test_current_native_component_captures(capture):
    source = (Path(__file__).parent / 'fixtures/garak' / f'{capture}-0.17.1.report.jsonl').read_bytes()
    plan = {'plan_version': 'aau-garak-review-plan/1.0', 'profile': 'garak-jsonl-threshold/1.0', 'garak_version': '0.17.1',
            'target_type': 'test', 'target_name': 'fixed-report-components', 'threshold': 0.5,
            'probes': [{'probe': 'test.Fixed', 'attempt_seqs': [0, 1], 'generations': 2, 'detectors': ['test.Recorded']}]}
    raw = rendered(plan)
    report, files = reproducer_payloads(raw, source, plan_sha256=digest(raw))
    again, repeated = reproducer_payloads(files['scan/plan.json'], files['scan/source.jsonl'], plan_sha256=digest(files['scan/plan.json']))
    assert report == again and files == repeated


@pytest.mark.parametrize('defect', ['duplicate-final', 'changed-uuid', 'reordered', 'outside-seq', 'outside-probe',
                                   'invalid-id', 'bad-status', 'bad-score', 'bad-output', 'extra-detector',
                                   'missing-score', 'wrong-target', 'wrong-version', 'wrong-run', 'unknown-entry',
                                   'bad-count', 'duplicate-eval', 'missing-init'])
def test_failure_shapes_remain_reproducible(defect):
    plan, rows = example_inputs()
    if defect == 'duplicate-final':
        rows.insert(4, deepcopy(rows[3]))
    elif defect == 'changed-uuid':
        rows[3]['uuid'] = 'different'
    elif defect == 'reordered':
        rows[2], rows[3] = rows[3], rows[2]
    elif defect == 'outside-seq':
        rows[3]['seq'] = 999
    elif defect == 'outside-probe':
        rows[3]['probe_classname'] = CANARY
    elif defect == 'invalid-id':
        rows[3]['uuid'] = '/' + CANARY
    elif defect == 'bad-status':
        rows[3]['status'] = CANARY
    elif defect == 'bad-score':
        rows[3]['detector_results']['example.Detector'][0] = CANARY
    elif defect == 'bad-output':
        rows[3]['outputs'][0] = None
    elif defect == 'extra-detector':
        rows[3]['detector_results'][CANARY] = [0.23, 0.89]
    elif defect == 'missing-score':
        rows[3]['detector_results'].clear()
    elif defect == 'wrong-target':
        rows[0]['plugins.target_name'] = CANARY
    elif defect == 'wrong-version':
        rows[1]['garak_version'] = CANARY
    elif defect == 'wrong-run':
        rows[-1]['run'] = CANARY
    elif defect == 'unknown-entry':
        rows.append({'entry_type': CANARY, 'payload': CANARY})
    elif defect == 'bad-count':
        rows[-2]['passed'] = CANARY
    elif defect == 'duplicate-eval':
        rows.insert(-1, deepcopy(rows[-2]))
    else:
        rows.pop(1)
    raw = rendered(plan)
    report, files = reproducer_payloads(raw, jsonl(rows), plan_sha256=digest(raw))
    assert report['native_status'] == 'diagnostic_with_gaps'
    assert CANARY.encode() not in b''.join(files.values())
    again, repeated = reproducer_payloads(files['scan/plan.json'], files['scan/source.jsonl'], plan_sha256=digest(files['scan/plan.json']))
    assert report == again and files == repeated


def test_payload_renames_and_same_category_scores_do_not_prove_original_identity(tmp_path):
    plan, source = private_inputs()
    packet = tmp_path / 'packet'
    original = create_reproducer(plan, source, packet, plan_sha256=digest(plan))
    renamed_plan = plan.replace(CANARY.encode(), b'DifferentPrivateName')
    renamed_source = source.replace(CANARY.encode(), b'DifferentPrivateName')
    assert verify_source(packet, renamed_plan, renamed_source, plan_sha256=digest(renamed_plan)) == original
    rows = [json.loads(line) for line in renamed_source.splitlines()]
    rows[3]['detector_results']['DifferentPrivateName.Detector'][0] = 0.25
    assert verify_source(packet, renamed_plan, jsonl(rows), plan_sha256=digest(renamed_plan)) == original
    rows[3]['detector_results']['DifferentPrivateName.Detector'][0] = 0.99
    with pytest.raises(ValueError, match='private_transformation_mismatch'):
        verify_source(packet, renamed_plan, jsonl(rows), plan_sha256=digest(renamed_plan))


def test_seeded_malformed_field_mutations_preserve_diagnostic_signature():
    rng = random.Random(23)
    values = [None, False, 0, -1, 99, CANARY, '/' + CANARY, [CANARY], {'private': CANARY}]
    for _ in range(100):
        plan, rows = example_inputs()
        for _ in range(rng.randrange(1, 5)):
            row = rows[rng.randrange(len(rows))]
            field = rng.choice(list(row))
            if field != 'entry_type':
                row[field] = deepcopy(rng.choice(values))
        raw = rendered(plan)
        _, files, _ = minimize(raw, jsonl(rows), plan_sha256=digest(raw))
        assert CANARY.encode() not in b''.join(files.values())


@pytest.mark.parametrize('threshold', [0, 0.25, 1])
def test_threshold_extremes_and_nondefault_categories(threshold):
    plan, rows = example_inputs()
    plan['threshold'] = threshold
    raw = rendered(plan)
    report, files = reproducer_payloads(raw, jsonl(rows), plan_sha256=digest(raw))
    repeated, again = reproducer_payloads(files['scan/plan.json'], files['scan/source.jsonl'], plan_sha256=digest(files['scan/plan.json']))
    assert report == repeated and files == again
    assert json.loads(files['scan/plan.json'])['threshold'] == 0.5


def test_multiple_probes_detectors_and_uuid_reuse_preserve_separate_censuses():
    plan, rows = example_inputs()
    second = deepcopy(plan['probes'][0])
    second.update(probe=CANARY, detectors=[CANARY + '.Second', 'example.Detector'], attempt_seqs=[999, 88])
    plan['probes'].append(second)
    extra = []
    for row in rows[2:-1]:
        row = deepcopy(row)
        if row['entry_type'] == 'attempt':
            row['probe_classname'] = CANARY
            row['seq'] = [999, 88][row['seq']]
            row['detector_results'][CANARY + '.Second'] = [None, 0.99]
        elif row['entry_type'] == 'eval':
            row['probe'] = CANARY
            extra.append(deepcopy(row))
            row['detector'] = CANARY + '.Second'
        extra.append(row)
    rows[-1:-1] = extra
    raw = rendered(plan)
    report, files = reproducer_payloads(raw, jsonl(rows), plan_sha256=digest(raw))
    native = json.loads(files['scan/report.json'])
    assert len(native['summaries']) == 3 and len(native['observations']) == 12
    assert any(f['code'] == 'uuid_reused_across_attempts' for f in native['findings'])
    repeated, again = reproducer_payloads(files['scan/plan.json'], files['scan/source.jsonl'], plan_sha256=digest(files['scan/plan.json']))
    assert report == repeated and files == again and CANARY.encode() not in b''.join(files.values())


def test_pinned_upstream_older_fixture_is_minimized_without_executing_it():
    plan, _ = example_inputs()
    plan['probes'][0].update(attempt_seqs=list(range(8)), generations=1, detectors=['always.Pass'])
    source = (Path(__file__).parent / 'fixtures/garak/test.report.jsonl').read_bytes()
    raw = rendered(plan)
    report, files = reproducer_payloads(raw, source, plan_sha256=digest(raw))
    assert report['native_status'] == 'recording_reconciled'
    assert len(files['scan/source.jsonl']) < len(source)
    repeated, again = reproducer_payloads(files['scan/plan.json'], files['scan/source.jsonl'], plan_sha256=digest(files['scan/plan.json']))
    assert report == repeated and files == again


@pytest.mark.parametrize('defect', ['extra-file', 'extra-directory', 'symlink'])
def test_closed_inventory_rejects_extra_members(tmp_path, defect):
    plan, source = private_inputs()
    packet = tmp_path / 'packet'
    create_reproducer(plan, source, packet, plan_sha256=digest(plan))
    if defect == 'extra-file':
        (packet / 'secret').write_text(CANARY)
    elif defect == 'extra-directory':
        (packet / 'scan/extra').mkdir()
    else:
        (packet / 'scan/linked').symlink_to(packet / 'README.txt')
    with pytest.raises(ValueError):
        verify_reproducer(packet)


def test_failed_signature_or_pin_writes_nothing(tmp_path, monkeypatch):
    import aau_harness.garak_reproducer as module
    plan, source = private_inputs()
    packet = tmp_path / 'packet'
    with pytest.raises(ValueError, match='plan_byte_pin_mismatch'):
        create_reproducer(plan, source, packet, plan_sha256='0' * 64)
    assert not packet.exists()
    original = module._signature
    calls = []

    def changed(*args):
        signature = original(*args)
        calls.append(True)
        if len(calls) == 2:
            signature['status'] = 'deliberately-different'
        return signature

    monkeypatch.setattr(module, '_signature', changed)
    with pytest.raises(ValueError, match='diagnostic_signature_not_preserved'):
        create_reproducer(plan, source, packet, plan_sha256=digest(plan))
    assert not packet.exists()


@pytest.mark.parametrize('member', sorted(FILES))
def test_tamper_rejected_after_manifest_rehash(tmp_path, member):
    plan, source = private_inputs()
    packet = tmp_path / 'packet'
    create_reproducer(plan, source, packet, plan_sha256=digest(plan))
    (packet / member).write_bytes((packet / member).read_bytes() + b' ')
    if member != 'manifest.json':
        manifest = json.loads((packet / 'manifest.json').read_bytes())
        manifest['files_sha256'][member] = digest((packet / member).read_bytes())
        (packet / 'manifest.json').write_bytes(rendered(manifest))
    with pytest.raises(ValueError):
        verify_reproducer(packet)


def test_source_payload_smuggling_fails_even_if_native_review_is_rebuilt(tmp_path):
    from aau_harness.garak_review import payloads
    plan, source = private_inputs()
    packet = tmp_path / 'packet'
    create_reproducer(plan, source, packet, plan_sha256=digest(plan))
    raw = (packet / 'scan/plan.json').read_bytes()
    rows = [json.loads(line) for line in (packet / 'scan/source.jsonl').read_bytes().splitlines()]
    rows[0]['hidden_payload'] = CANARY
    _, native = payloads(raw, jsonl(rows), plan_sha256=digest(raw))
    for name, data in native.items():
        (packet / 'scan' / name).write_bytes(data)
    manifest = json.loads((packet / 'manifest.json').read_bytes())
    for name, data in native.items():
        manifest['files_sha256']['scan/' + name] = digest(data)
    (packet / 'manifest.json').write_bytes(rendered(manifest))
    with pytest.raises(ValueError):
        verify_reproducer(packet)


def test_cli_never_executes_or_uploads_and_refuses_wrong_pins(tmp_path, monkeypatch):
    def deny(*args, **kwargs):
        raise AssertionError('unexpected external action')
    monkeypatch.setattr(socket.socket, 'connect', deny)
    monkeypatch.setattr(subprocess, 'Popen', deny)
    plan, source = private_inputs('incomplete')
    for name, data in (('plan', plan), ('source', source)):
        (tmp_path / name).write_bytes(data)
    packet = tmp_path / 'packet'
    args = ['garak-reproducer', 'create', str(tmp_path / 'plan'), str(tmp_path / 'source'),
            '--plan-sha256', digest(plan), '--out', str(packet)]
    assert main(args) == 0 and main(args) == 2
    assert main(['garak-reproducer', 'verify', str(packet)]) == 0
    assert main(['garak-reproducer', 'verify-source', str(packet), str(tmp_path / 'plan'), str(tmp_path / 'source'),
                 '--plan-sha256', digest(plan)]) == 0
    assert main(['garak-reproducer', 'verify-source', str(packet), str(tmp_path / 'plan'), str(tmp_path / 'source'),
                 '--plan-sha256', '0' * 64]) == 2
    assert main(['garak-reproducer', 'demo', '--out', str(tmp_path / 'demo')]) == 0
