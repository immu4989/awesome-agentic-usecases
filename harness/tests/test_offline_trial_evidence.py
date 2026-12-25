"""Controlled-byte trial evidence tests; no fixture wheel is installed or executed."""

import ast
from copy import deepcopy
import hashlib
import importlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys

import pytest


TOOLS = Path(__file__).resolve().parents[1] / 'tools'
sys.path.insert(0, str(TOOLS))
try:
    module = importlib.import_module('offline_trial_evidence')
finally:
    sys.path.pop(0)


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def tree_hash(value):
    return sha(json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode())


def read_json(path):
    return json.loads(path.read_bytes())


def native_cases():
    source = TOOLS.parent / 'src/aau_harness/self_check.py'
    tree = ast.parse(source.read_text())
    assignment = next(node for node in tree.body if isinstance(node, ast.Assign)
                      and any(isinstance(target, ast.Name) and target.id == 'CASES' for target in node.targets))
    return ast.literal_eval(assignment.value)


@pytest.fixture
def kit(tmp_path):
    directory = tmp_path / 'kit'
    directory.mkdir()
    (directory / 'wheels').mkdir()
    (directory / 'source').mkdir()
    inventory = {'__init__.py': sha(b'Synthetic package only.\n'), 'cli.py': sha(b'No fixture execution.\n')}
    expected = {'receipt_version': 'aau-offline-runtime-expectation/1.0', 'distribution_version': '1.6.0',
                'source_files': inventory, 'source_tree_sha256': tree_hash(inventory)}
    wheel_name, source_name = 'wheels/aau_harness-1.6.0-py3-none-any.whl', 'source/aau_harness-1.6.0.tar.gz'
    wheel, source = b'Opaque synthetic wheel bytes; never install.', b'Opaque synthetic source archive; never extract.'
    files = {wheel_name: wheel, source_name: source, 'expected-runtime.json': encoded(expected),
             'requirements.lock': f'aau-harness==1.6.0 --hash=sha256:{sha(wheel)}\n'.encode(),
             'verify_offline_kit.py': (TOOLS / 'verify_offline_kit.py').read_bytes(),
             'README.md': b'Synthetic test kit, not independently audited distribution.\n',
             'LICENSE': b'Synthetic fixture only.\n',
             'package-audit.json': encoded({'status': 'contents_match', 'version': '1.6.0',
                                           'distribution': 'aau-harness',
                                           'artifacts': {'wheel_sha256': sha(wheel), 'sdist_sha256': sha(source)},
                                           'source_files': {'aau_harness/' + name: pin for name, pin in inventory.items()}})}
    for name, raw in files.items():
        (directory / name).write_bytes(raw)
    manifest = {'kit_version': 'aau-offline-installation-kit/1.0', 'distribution_version': '1.6.0',
                'python_minimum': '3.11', 'files': {name: sha(raw) for name, raw in files.items()},
                'boundary': 'Controlled test bytes, not an actual audit.'}
    (directory / 'manifest.json').write_bytes(encoded(manifest))
    return {'directory': directory, 'manifest_pin': sha(encoded(manifest)),
            'verifier_pin': sha(files['verify_offline_kit.py']), 'expected': expected, 'files': files}


def stage(kit, root):
    return module.stage_kit(kit['directory'], root, manifest_sha256=kit['manifest_pin'],
                            verifier_sha256=kit['verifier_pin'])


def runtime(root):
    expected = read_json(root / 'expected-runtime.json')
    value = {key: val for key, val in expected.items() if key != 'receipt_version'}
    value.update(report_version='aau-runtime-source-receipt/1.0',
                 python={'implementation': 'CPython', 'version': '3.12.9'},
                 boundary='Controlled synthetic receipt, not actual execution.')
    (root / 'runtime.json').write_bytes(encoded(value))
    return value


def self_check(root):
    runtime_raw = (root / 'runtime.json').read_bytes()
    report = {'report_version': 'aau-self-check/1.0', 'suite_version': 'aau-offline-smoke/1.0',
              'status': 'expected_behavior_observed', 'runtime_receipt_sha256': sha(runtime_raw),
              'checks': [{'case_id': case_id, 'expected': description, 'status': 'matched_expected', 'error_code': None}
                         for case_id, description in native_cases().items()],
              'boundary': 'Synthetic receipt, not a claim that these controls executed.'}
    directory = root / 'self-check'
    directory.mkdir()
    files = {'checks.json': encoded(report), 'runtime.json': runtime_raw, 'README.txt': b'Synthetic control receipt.\n'}
    for name, raw in files.items():
        (directory / name).write_bytes(raw)
    repin_self(root)
    return report


def repin_self(root):
    directory = root / 'self-check'
    manifest = {'pack_version': 'aau-self-check-receipt/1.0',
                'files': {name: sha((directory / name).read_bytes()) for name in ('checks.json', 'runtime.json', 'README.txt')}}
    (directory / 'manifest.json').write_bytes(encoded(manifest))


def successful_evidence(kit, root):
    stage(kit, root)
    runtime(root)
    self_check(root)


def test_stage_only_three_exact_pinned_inputs_without_executing_transferred_helpers(kit, tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('evidence verification attempted execution or network')
    monkeypatch.setattr(subprocess, 'run', forbidden)
    monkeypatch.setattr(subprocess, 'Popen', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    monkeypatch.setattr(socket, 'socket', forbidden)
    root = tmp_path / 'private-stage'
    result = stage(kit, root)
    assert {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()} == {
        'requirements.lock', 'wheels/aau_harness-1.6.0-py3-none-any.whl', 'expected-runtime.json'}
    assert {p.name for p in root.iterdir()} == {'requirements.lock', 'wheels', 'expected-runtime.json'}
    for name in ('requirements.lock', 'wheels/aau_harness-1.6.0-py3-none-any.whl', 'expected-runtime.json'):
        assert (root / name).read_bytes() == kit['files'][name]
    assert result == {'wheel_sha256': sha(kit['files']['wheels/aau_harness-1.6.0-py3-none-any.whl']),
                      'expected_runtime_sha256': sha(kit['files']['expected-runtime.json']),
                      'source_tree_sha256': kit['expected']['source_tree_sha256']}
    if os.name != 'nt':
        assert root.stat().st_mode & 0o777 == 0o700
        assert (root / 'requirements.lock').stat().st_mode & 0o777 == 0o600
    runtime(root)
    self_check(root)
    assert module.check_self(root)['check_ids'] == list(native_cases())


def test_fixed_check_profile_matches_current_native_control_ids_and_descriptions():
    assert module.CHECK_IDS == tuple(native_cases())
    assert module.CHECKS == tuple(native_cases().items())
    assert len(module.CHECK_IDS) == 9


@pytest.mark.parametrize('field', ['manifest_pin', 'verifier_pin'])
def test_external_pins_cannot_be_replaced_by_packet_declarations(kit, tmp_path, field):
    kit[field] = '0' * 64
    with pytest.raises((ValueError, OSError)):
        stage(kit, tmp_path / 'rejected')
    assert not (tmp_path / 'rejected').exists()


def test_newly_repinned_transferred_verifier_cannot_replace_trusted_sibling(kit, tmp_path):
    directory = kit['directory']
    malicious = b'raise AssertionError("transferred helper must never execute")\n'
    (directory / 'verify_offline_kit.py').write_bytes(malicious)
    manifest = read_json(directory / 'manifest.json')
    manifest['files']['verify_offline_kit.py'] = sha(malicious)
    (directory / 'manifest.json').write_bytes(encoded(manifest))
    kit['manifest_pin'] = sha(encoded(manifest))
    for pin in (kit['verifier_pin'], sha(malicious)):
        with pytest.raises((ValueError, OSError)):
            module.stage_kit(directory, tmp_path / 'rejected', manifest_sha256=kit['manifest_pin'], verifier_sha256=pin)
    assert not (tmp_path / 'rejected').exists()


@pytest.mark.parametrize('member', ['requirements.lock', 'wheels/aau_harness-1.6.0-py3-none-any.whl',
                                   'expected-runtime.json', 'manifest.json'])
def test_material_is_reread_and_pinned_after_successful_kit_verification(kit, tmp_path, monkeypatch, member):
    original = module.kitlib.verify
    def change_after_check(*args, **kwargs):
        result = original(*args, **kwargs)
        target = kit['directory'] / member
        target.write_bytes(target.read_bytes() + b' ')
        return result
    monkeypatch.setattr(module.kitlib, 'verify', change_after_check)
    with pytest.raises((ValueError, OSError)):
        stage(kit, tmp_path / 'rejected')
    assert not (tmp_path / 'rejected').exists()


def test_staging_rejects_existing_destination_and_destination_inside_kit(kit, tmp_path):
    existing = tmp_path / 'existing'
    existing.mkdir()
    (existing / 'keep.txt').write_bytes(b'user-owned')
    for target in (existing, kit['directory'] / 'new-stage'):
        with pytest.raises((ValueError, OSError)):
            stage(kit, target)
    assert (existing / 'keep.txt').read_bytes() == b'user-owned'
    assert not (kit['directory'] / 'new-stage').exists()


def symlink_or_skip(path, target, *, directory=False):
    try:
        path.symlink_to(target, target_is_directory=directory)
    except (OSError, NotImplementedError):
        pytest.skip('symlinks unavailable in this environment')


@pytest.mark.parametrize('location', ['kit', 'wheel-directory', 'wheel', 'scratch', 'scratch-parent'])
def test_stage_does_not_follow_source_or_destination_symlinks(kit, tmp_path, location):
    root = tmp_path / 'scratch'
    if location == 'kit':
        alias = tmp_path / 'kit-alias'
        symlink_or_skip(alias, kit['directory'], directory=True)
        kit['directory'] = alias
    elif location in ('wheel-directory', 'wheel'):
        target = kit['directory'] / ('wheels' if location == 'wheel-directory' else 'wheels/aau_harness-1.6.0-py3-none-any.whl')
        moved = tmp_path / 'saved-member'
        target.rename(moved)
        symlink_or_skip(target, moved, directory=location == 'wheel-directory')
    elif location == 'scratch':
        symlink_or_skip(root, tmp_path / 'nonexistent')
    else:
        real_parent = tmp_path / 'real-parent'
        real_parent.mkdir()
        alias = tmp_path / 'parent-alias'
        symlink_or_skip(alias, real_parent, directory=True)
        root = alias / 'scratch'
    with pytest.raises((ValueError, OSError)):
        stage(kit, root)


def test_runtime_matches_complete_inventory_and_recomputes_its_digest(kit, tmp_path):
    root = tmp_path / 'scratch'
    stage(kit, root)
    value = runtime(root)
    assert module.check_runtime(root) == {'runtime_sha256': sha(encoded(value)),
                                          'source_tree_sha256': tree_hash(value['source_files']),
                                          'expected_runtime_sha256': sha((root / 'expected-runtime.json').read_bytes())}


def test_runtime_exposes_exact_expected_bytes_for_comparison_with_the_staging_pin(kit, tmp_path):
    root = tmp_path / 'scratch'
    staged = stage(kit, root)
    runtime(root)
    expected_path = root / 'expected-runtime.json'
    expected_path.write_bytes(expected_path.read_bytes() + b' ')
    result = module.check_runtime(root)
    assert result['source_tree_sha256'] == staged['source_tree_sha256']
    assert result['expected_runtime_sha256'] == sha(expected_path.read_bytes())
    assert result['expected_runtime_sha256'] != staged['expected_runtime_sha256']


@pytest.mark.parametrize('defect', ['version', 'missing-source', 'extra-source', 'wrong-tree', 'extra-field',
                                   'python-fields', 'expected-tree', 'unsafe-source', 'duplicate-json', 'invalid-utf8'])
def test_runtime_cannot_claim_a_different_or_incomplete_source_census(kit, tmp_path, defect):
    root = tmp_path / 'scratch'
    stage(kit, root)
    value = runtime(root)
    if defect == 'version':
        value['distribution_version'] = '9.9.9'
    elif defect in ('missing-source', 'extra-source'):
        if defect == 'missing-source':
            value['source_files'].pop('cli.py')
        else:
            value['source_files']['extra.py'] = sha(b'new')
        value['source_tree_sha256'] = tree_hash(value['source_files'])
    elif defect == 'wrong-tree':
        value['source_tree_sha256'] = '0' * 64
    elif defect == 'extra-field':
        value['stdout'] = 'PRIVATE PATH MUST NOT BE ACCEPTED AS A STRUCTURED FIELD'
    elif defect == 'python-fields':
        value['python']['path'] = '/private/python'
    elif defect == 'expected-tree':
        expected = read_json(root / 'expected-runtime.json')
        expected['source_tree_sha256'] = '0' * 64
        (root / 'expected-runtime.json').write_bytes(encoded(expected))
    elif defect == 'unsafe-source':
        value['source_files']['../outside.py'] = sha(b'unsafe path')
        value['source_tree_sha256'] = tree_hash(value['source_files'])
    (root / 'runtime.json').write_bytes(encoded(value))
    if defect == 'duplicate-json':
        (root / 'runtime.json').write_bytes(b'{"x":1,"x":2}')
    elif defect == 'invalid-utf8':
        (root / 'runtime.json').write_bytes(b'\xff')
    with pytest.raises((ValueError, OSError)):
        module.check_runtime(root)


def test_successful_self_check_returns_only_fixed_ids_and_hashes(kit, tmp_path):
    root = tmp_path / 'scratch'
    successful_evidence(kit, root)
    report = read_json(root / 'self-check/checks.json')
    report['boundary'] = 'PRIVATE_BOUNDARY_SENTINEL /private/host/not-to-export'
    (root / 'self-check/checks.json').write_bytes(encoded(report))
    repin_self(root)
    result = module.check_self(root)
    assert result == {'runtime_sha256': sha((root / 'runtime.json').read_bytes()),
                      'checks_sha256': sha((root / 'self-check/checks.json').read_bytes()),
                      'check_ids': list(native_cases())}
    assert 'PRIVATE_BOUNDARY_SENTINEL' not in json.dumps(result) and str(root) not in json.dumps(result)
    assert module.check_self(root) == result


@pytest.mark.parametrize('defect', ['missing', 'duplicate', 'reordered', 'changed-expected', 'failed', 'error-code',
                                   'row-extra', 'report-extra', 'status', 'suite', 'runtime-pin'])
def test_self_check_rejects_forged_success_even_with_rehashed_manifest(kit, tmp_path, defect):
    root = tmp_path / 'scratch'
    successful_evidence(kit, root)
    report = read_json(root / 'self-check/checks.json')
    rows = report['checks']
    if defect == 'missing':
        rows.pop()
    elif defect == 'duplicate':
        rows[-1] = deepcopy(rows[0])
    elif defect == 'reordered':
        rows.reverse()
    elif defect == 'changed-expected':
        rows[0]['expected'] = 'Accept anything.'
    elif defect == 'failed':
        rows[0]['status'] = 'failed'
    elif defect == 'error-code':
        rows[0]['error_code'] = 'required_module_unavailable'
    elif defect == 'row-extra':
        rows[0]['return_text'] = '/private/path'
    elif defect == 'report-extra':
        report['stdout'] = 'arbitrary return text'
    elif defect == 'status':
        report['status'] = 'self_check_failed'
    elif defect == 'suite':
        report['suite_version'] = 'different-suite'
    else:
        report['runtime_receipt_sha256'] = '0' * 64
    (root / 'self-check/checks.json').write_bytes(encoded(report))
    repin_self(root)
    with pytest.raises((ValueError, OSError)):
        module.check_self(root)


@pytest.mark.parametrize('defect', ['extra', 'nested', 'missing', 'runtime-formatting', 'manifest-pin', 'manifest-extra'])
def test_self_check_inventory_and_exact_runtime_bytes_are_required(kit, tmp_path, defect):
    root = tmp_path / 'scratch'
    successful_evidence(kit, root)
    directory = root / 'self-check'
    if defect == 'extra':
        (directory / 'run.py').write_bytes(b'raise AssertionError("never run")')
    elif defect == 'nested':
        (directory / 'subdirectory').mkdir()
    elif defect == 'missing':
        (directory / 'README.txt').unlink()
    elif defect == 'runtime-formatting':
        (directory / 'runtime.json').write_bytes((directory / 'runtime.json').read_bytes() + b' ')
        repin_self(root)
    else:
        manifest = read_json(directory / 'manifest.json')
        if defect == 'manifest-pin':
            manifest['files']['checks.json'] = '0' * 64
        else:
            manifest['files']['extra.txt'] = sha(b'not present')
        (directory / 'manifest.json').write_bytes(encoded(manifest))
    with pytest.raises((ValueError, OSError)):
        module.check_self(root)


@pytest.mark.parametrize('member', ['runtime.json', 'expected-runtime.json', 'self-check', 'self-check/checks.json'])
def test_runtime_and_self_checks_reject_symlinks(kit, tmp_path, member):
    root = tmp_path / 'scratch'
    successful_evidence(kit, root)
    target = root / member
    moved = tmp_path / 'saved-evidence'
    target.rename(moved)
    symlink_or_skip(target, moved, directory=member == 'self-check')
    with pytest.raises((ValueError, OSError)):
        module.check_self(root)


def test_runtime_capture_rejects_changes_between_reads(kit, tmp_path, monkeypatch):
    root = tmp_path / 'scratch'
    stage(kit, root)
    runtime(root)
    original = module.kitlib.read_regular
    changed = False
    def changing_read(path, *args, **kwargs):
        nonlocal changed
        raw = original(path, *args, **kwargs)
        if path == root / 'runtime.json' and not changed:
            changed = True
            path.write_bytes(raw + b' ')
        return raw
    monkeypatch.setattr(module.kitlib, 'read_regular', changing_read)
    with pytest.raises((ValueError, OSError)):
        module.check_runtime(root)
