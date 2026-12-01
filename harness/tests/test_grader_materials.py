import json
import socket
import subprocess

import pytest

from aau_harness.agent_bom import MAX_JSON_BYTES, digest, rendered
from aau_harness.catalog_cli import main
from aau_harness.evidence_index import create_index, index_payloads, verify_index
from aau_harness.grader_materials import create_materials_pack, materials_payloads, verify_materials_pack
from aau_harness.grader_materials_demo import VARIANTS, build_inputs
from aau_harness.grader_demo import example_inputs
from aau_harness.inspect_pack import _capture


def fixture():
    plan, _, _ = example_inputs()
    values = [b'opaque rubric\xff\x00', b'', b'raise RuntimeError("never execute")', b'<script>never execute</script>']
    plan['rubric_sha256'] = digest(values[0])
    plan['items'] = [{**item, 'evidence_sha256': digest(raw)} for item, raw in zip(plan['items'], values[1:])]
    plan['groups'] = []
    return rendered(plan), {digest(raw) + '.bin': raw for raw in values}


def write_source(root, files):
    root.mkdir()
    for name, raw in files.items():
        (root / name).write_bytes(raw)


def test_opaque_binary_empty_and_executable_bytes_are_preserved_without_execution(tmp_path, monkeypatch):
    calls = []
    def denied(*args, **kwargs):
        calls.append(True)
        raise RuntimeError('unexpected external execution')
    monkeypatch.setattr(socket.socket, 'connect', denied)
    monkeypatch.setattr(subprocess, 'Popen', denied)
    plan, files = fixture()
    write_source(tmp_path / 'source', files)
    report = create_materials_pack(plan, tmp_path / 'source', tmp_path / 'packet', plan_sha256=digest(plan))
    assert report == verify_materials_pack(tmp_path / 'packet', plan_sha256=digest(plan))
    assert report['counts'] == {'matched': 4, 'missing': 0, 'mismatched': 0}
    assert report['decision_status'] == 'not_assessed' and report['exit_code'] == 0
    for name, raw in files.items():
        assert (tmp_path / 'packet' / name).read_bytes() == raw
    assert not calls


@pytest.mark.parametrize('defect', ['all-missing', 'missing-rubric', 'missing-case', 'changed-rubric', 'changed-case'])
def test_incomplete_and_mismatching_materials_remain_valid_nonpassing_diagnostics(tmp_path, defect):
    raw, files = fixture()
    plan = json.loads(raw)
    key = (plan['rubric_sha256'] if 'rubric' in defect else plan['items'][0]['evidence_sha256']) + '.bin'
    if defect == 'all-missing':
        files = {}
    elif defect.startswith('missing'):
        files.pop(key)
    else:
        files[key] = b'different contents'
    write_source(tmp_path / 'source', files)
    report = create_materials_pack(raw, tmp_path / 'source', tmp_path / 'packet', plan_sha256=digest(raw))
    assert report == verify_materials_pack(tmp_path / 'packet', plan_sha256=digest(raw))
    assert report['exit_code'] == 1
    assert report['counts']['missing' if 'missing' in defect else 'mismatched'] >= 1


@pytest.mark.parametrize('name', ['plan.json', 'report.json', 'README.txt', 'manifest.json', 'material'])
def test_tampering_stays_invalid_after_manifest_rehash(tmp_path, name):
    plan, files = fixture()
    write_source(tmp_path / 'source', files)
    packet = tmp_path / 'packet'
    create_materials_pack(plan, tmp_path / 'source', packet, plan_sha256=digest(plan))
    name = next(iter(files)) if name == 'material' else name
    (packet / name).write_bytes((packet / name).read_bytes() + b' ')
    if name != 'manifest.json':
        manifest = json.loads((packet / 'manifest.json').read_bytes())
        manifest['files_sha256'][name] = digest((packet / name).read_bytes())
        (packet / 'manifest.json').write_bytes(rendered(manifest))
    with pytest.raises(ValueError):
        verify_materials_pack(packet, plan_sha256=digest(plan))


@pytest.mark.parametrize('defect', ['unexpected', 'nested', 'symlink', 'oversized', 'wrong-pin', 'inside-source'])
def test_invalid_source_or_controls_fail_before_output(tmp_path, defect):
    plan, files = fixture()
    source, target, pin = tmp_path / 'source', tmp_path / 'packet', digest(plan)
    write_source(source, files)
    if defect == 'unexpected':
        (source / 'README.txt').write_text('not a declared slot')
    elif defect == 'nested':
        (source / 'nested').mkdir()
    elif defect == 'symlink':
        target_file = source / next(iter(files))
        target_file.rename(tmp_path / 'original')
        target_file.symlink_to(tmp_path / 'original')
    elif defect == 'oversized':
        (source / next(iter(files))).write_bytes(b'x' * (MAX_JSON_BYTES + 1))
    elif defect == 'wrong-pin':
        pin = '0' * 64
    else:
        target = source / 'packet'
    with pytest.raises(ValueError):
        create_materials_pack(plan, source, target, plan_sha256=pin)
    assert not target.exists()


def test_declared_slot_does_not_accept_actual_hash_filename_as_a_repair():
    plan, files = fixture()
    files[digest(b'substitute') + '.bin'] = b'substitute'
    with pytest.raises(ValueError):
        materials_payloads(plan, files, plan_sha256=digest(plan))


def test_sixty_distinct_material_limit_and_shared_rubric_count():
    plan = json.loads(fixture()[0])
    plan['items'] = [{'item_id': f'case-{i}', 'split': 'validation', 'evidence_sha256': digest(str(i).encode())}
                     for i in range(60)]
    raw = rendered(plan)
    with pytest.raises(ValueError, match='sixty'):
        materials_payloads(raw, {}, plan_sha256=digest(raw))
    plan['rubric_sha256'] = plan['items'][0]['evidence_sha256']
    raw = rendered(plan)
    report, _ = materials_payloads(raw, {}, plan_sha256=digest(raw))
    assert report['distinct_material_count'] == 60 and report['counts']['missing'] == 60
    assert len(report['items']) == 60 and report['rubric']['status'] == 'missing'


def test_maximum_complete_packet_replays_within_capture_limits(tmp_path):
    plan = json.loads(fixture()[0])
    materials = [str(i).encode() for i in range(60)]
    plan['rubric_sha256'] = digest(materials[0])
    plan['items'] = [{'item_id': f'case-{i}', 'split': 'validation', 'evidence_sha256': digest(raw)}
                     for i, raw in enumerate(materials[1:])]
    raw = rendered(plan) + b'\n'
    write_source(tmp_path / 'source', {digest(value) + '.bin': value for value in materials})
    report = create_materials_pack(raw, tmp_path / 'source', tmp_path / 'packet', plan_sha256=digest(raw))
    assert report['counts']['matched'] == 60
    assert report == verify_materials_pack(tmp_path / 'packet', plan_sha256=digest(raw))
    assert len(list((tmp_path / 'packet').iterdir())) == 64


@pytest.mark.parametrize('variant', VARIANTS)
def test_linked_index_requires_matching_materials_and_preserves_grader_false_passes(tmp_path, variant):
    request, delivery = build_inputs(tmp_path, variant)
    raw = rendered(request)
    report = create_index(raw, delivery, tmp_path / 'index', request_sha256=digest(raw))
    assert report == verify_index(tmp_path / 'index', request_sha256=digest(raw))
    complete = variant == 'complete-with-false-passes'
    assert report['exit_code'] == (0 if complete else 1)
    assert report['items'][0]['verification_status'] == report['items'][1]['verification_status'] == 'verified'
    material = report['items'][2]
    assert material['verification_status'] == ('verified' if complete else 'receiver_controls_not_matched')
    assert material['native_report']['exit_code'] == (0 if complete else 1)
    assert report['bindings'][-1]['status'] == ('matched' if complete else 'not_checked_unverified_item')
    native = report['items'][1]['native_report']
    assert next(s for s in native['scopes'] if s['split'] == 'validation' and s['group_id'] == 'overall')['false_passes'] == 2


def test_valid_materials_for_a_different_plan_do_not_bind_to_grader(tmp_path):
    request, delivery = build_inputs(tmp_path, 'complete-with-false-passes')
    files, dirs = _capture(delivery)
    plan = json.loads(files['materials/plan.json'])
    plan['items'][1]['split'] = 'calibration'
    raw = rendered(plan)
    _, replacement = materials_payloads(raw, {n.removeprefix('materials/'): b for n, b in files.items()
                                             if n.startswith('materials/') and n.endswith('.bin')}, plan_sha256=digest(raw))
    files.update({'materials/' + n: b for n, b in replacement.items()})
    request['items'][2]['controls']['plan_sha256'] = digest(raw)
    request_raw = rendered(request)
    report, _, _ = index_payloads(request_raw, files, dirs, request_sha256=digest(request_raw))
    assert report['verified_count'] == 3 and report['bindings'][-1]['status'] == 'mismatched'
    assert report['exit_code'] == 1


def test_cli_complete_partial_overwrite_wrong_pin_and_demo(tmp_path):
    raw, files = fixture()
    (tmp_path / 'plan.json').write_bytes(raw)
    write_source(tmp_path / 'source', files)
    args = ['grader-materials', 'create', str(tmp_path / 'plan.json'), str(tmp_path / 'source'),
            '--out', str(tmp_path / 'packet'), '--plan-sha256', digest(raw)]
    assert main(args) == 0 and main(args) == 2
    assert main(['grader-materials', 'verify', str(tmp_path / 'packet'), '--plan-sha256', digest(raw)]) == 0
    assert main(['grader-materials', 'verify', str(tmp_path / 'packet'), '--plan-sha256', '0' * 64]) == 2
    empty = tmp_path / 'empty'
    empty.mkdir()
    args[3] = str(empty)
    args[5] = str(tmp_path / 'partial')
    assert main(args) == 1
    assert main(['grader-materials', 'verify', str(tmp_path / 'partial'), '--plan-sha256', digest(raw)]) == 1
    assert main(['grader-materials', 'demo', '--out', str(tmp_path / 'demo')]) == 0
    assert main(['grader-materials', 'demo', '--out', str(tmp_path / 'demo')]) == 2
