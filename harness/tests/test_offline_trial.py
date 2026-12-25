"""Closed first-run receipts: no real installation, network, or external process in these tests."""

from copy import deepcopy
import hashlib
import importlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

from test_offline_kit import create, package as package


TOOLS = Path(__file__).resolve().parents[1] / 'tools'
STAGES = ('python', 'kit', 'environment', 'pip', 'install', 'dependencies', 'runtime', 'self_check', 'replay')
SECRET = 'PRIVATE-USERNAME-CREDENTIAL-SENTINEL-92486'


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _encoded(value):
    return (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + '\n').encode('utf-8')


def _forbidden(*args, **kwargs):
    raise AssertionError('unexpected installer, process, or network operation')


@pytest.fixture(autouse=True)
def no_external_execution(monkeypatch):
    monkeypatch.setattr(subprocess, 'run', _forbidden)
    monkeypatch.setattr(subprocess, 'Popen', _forbidden)
    monkeypatch.setattr('socket.create_connection', _forbidden)


@pytest.fixture
def trial():
    sys.path.insert(0, str(TOOLS))
    try:
        return importlib.import_module('offline_trial')
    finally:
        sys.path.pop(0)


@pytest.fixture
def inputs(package, tmp_path):
    kit, pins = create(package, tmp_path)
    return kit, pins, tmp_path / 'trial'


def _run(trial, inputs):
    kit, pins, destination = inputs
    return trial.run_trial(kit, destination, allow_install=True, **pins)


def _verify(trial, inputs, *, raw=None):
    _, pins, destination = inputs
    raw = raw if raw is not None else (destination / 'trial.json').read_bytes()
    return trial.verify_trial(destination, trial_sha256=_sha(raw), **pins)


def _successful_steps(trial, monkeypatch, *, execute=None):
    source_pin = 'a' * 64
    monkeypatch.setattr(trial.steps, 'execute', execute or (lambda stage, root: None))
    monkeypatch.setattr(trial.evidence, 'stage_kit', lambda *args, **kwargs: {
        'wheel_sha256': 'b' * 64, 'expected_runtime_sha256': 'c' * 64, 'source_tree_sha256': source_pin})
    monkeypatch.setattr(trial.evidence, 'check_runtime', lambda root: {
        'source_tree_sha256': source_pin, 'runtime_sha256': 'd' * 64,
        'expected_runtime_sha256': 'c' * 64})
    monkeypatch.setattr(trial.evidence, 'check_self', lambda root: {
        'runtime_sha256': 'd' * 64, 'checks_sha256': 'e' * 64,
        'check_ids': list(trial.evidence.CHECK_IDS)})


def test_consent_is_required_before_any_side_effect(trial, inputs, monkeypatch):
    kit, pins, destination = inputs
    monkeypatch.setattr(trial.steps, 'execute', _forbidden)
    monkeypatch.setattr(trial.evidence, 'stage_kit', _forbidden)
    with pytest.raises((ValueError, OSError)):
        trial.run_trial(kit, destination, **pins)
    assert not destination.exists()
    with pytest.raises(SystemExit) as stopped:
        trial.main(['run', str(kit), '--manifest-sha256', pins['manifest_sha256'],
                    '--verifier-sha256', pins['verifier_sha256'], '--out', str(destination)])
    assert stopped.value.code == 2
    assert not destination.exists()
    with pytest.raises(SystemExit) as abbreviated:
        trial.main(['run', str(kit), '--allow', '--manifest-sha256', pins['manifest_sha256'],
                    '--verifier-sha256', pins['verifier_sha256'], '--out', str(destination)])
    assert abbreviated.value.code == 2
    assert not destination.exists()


@pytest.mark.parametrize('pin', ['manifest_sha256', 'verifier_sha256'])
def test_mismatching_kit_pins_retain_failure_before_processes(trial, inputs, monkeypatch, pin):
    kit, pins, destination = inputs
    pins = {**pins, pin: '0' * 64}
    calls = []
    monkeypatch.setattr(trial.steps, 'execute', lambda stage, root: calls.append(stage))
    report = trial.run_trial(kit, destination, allow_install=True, **pins)
    assert report['status'] == 'failed' and report['exit_code'] == 1
    assert report['stages'][1]['status'] == 'failed'
    assert report['stages'][1]['reason'] == 'rejected'
    assert all(row['status'] == 'not_run' for row in report['stages'][2:])
    assert not calls
    raw = (destination / 'trial.json').read_bytes()
    assert trial.verify_trial(destination, trial_sha256=_sha(raw), **pins) == report
    assert trial.main(['run', str(kit), '--manifest-sha256', pins['manifest_sha256'],
                       '--verifier-sha256', pins['verifier_sha256'], '--allow-disposable-install',
                       '--out', str(destination.parent / 'cli-rejected')]) == 1
    assert not calls


@pytest.mark.parametrize('pin', ['manifest_sha256', 'verifier_sha256'])
def test_malformed_pins_are_invalid_inputs_not_attempts(trial, inputs, monkeypatch, pin):
    kit, pins, destination = inputs
    pins = {**pins, pin: 'not-a-sha256'}
    monkeypatch.setattr(trial.steps, 'execute', _forbidden)
    with pytest.raises((ValueError, OSError)):
        trial.run_trial(kit, destination, allow_install=True, **pins)
    assert not destination.exists()
    assert trial.main(['run', str(kit), '--manifest-sha256', pins['manifest_sha256'],
                       '--verifier-sha256', pins['verifier_sha256'], '--allow-disposable-install',
                       '--out', str(destination)]) == 2


def test_unsupported_python_preserves_failure_before_kit_or_environment(trial, inputs, monkeypatch):
    calls = []
    monkeypatch.setattr(trial.sys, 'version_info', (3, 10, 9))
    monkeypatch.setattr(trial.steps, 'execute', lambda *args: calls.append('execute'))
    monkeypatch.setattr(trial.evidence, 'stage_kit', lambda *args, **kwargs: calls.append('kit'))
    report = _run(trial, inputs)
    assert not calls
    assert report['status'] == 'failed' and report['exit_code'] == 1
    assert report['python_version'] == [3, 10, 9]
    assert report['stages'][0]['status'] == 'failed'
    assert report['stages'][0]['reason'] == 'unsupported_python'
    assert all(row['status'] == 'not_run' for row in report['stages'][1:])
    assert _verify(trial, inputs) == report


@pytest.mark.parametrize('failure,reason', [
    (subprocess.CalledProcessError(93, [SECRET], output=SECRET.encode(), stderr=SECRET.encode()), 'command_failed'),
    (subprocess.TimeoutExpired([SECRET], 30, output=SECRET.encode(), stderr=SECRET.encode()), 'timeout'),
    (OSError(SECRET), 'operation_unavailable'),
    (RuntimeError(SECRET), 'unexpected_error'),
    (KeyboardInterrupt(SECRET), 'interrupted'),
])
def test_early_failure_retains_real_verified_kit_and_no_exception_material(trial, inputs, monkeypatch, failure, reason):
    _, _, destination = inputs
    calls = []
    monkeypatch.setenv('AAU_PRIVATE_TEST_TOKEN', SECRET)
    def fail(stage, root):
        calls.append(stage)
        raise failure
    monkeypatch.setattr(trial.steps, 'execute', fail)
    report = _run(trial, inputs)
    assert calls == ['environment']
    assert report['status'] in ('failed', 'incomplete') and report['exit_code'] == 1
    assert [stage['name'] for stage in report['stages']] == list(STAGES)
    assert [stage['status'] for stage in report['stages'][:2]] == ['passed', 'passed']
    assert report['stages'][2]['status'] == 'failed'
    assert report['stages'][2]['reason'] == reason
    assert all(stage['status'] == 'not_run' for stage in report['stages'][3:])
    assert {path.name for path in destination.iterdir()} == {'trial.json'}
    raw = (destination / 'trial.json').read_bytes()
    assert SECRET.encode() not in raw
    assert str(destination.parent).encode() not in raw
    assert b'CalledProcessError' not in raw and b'Traceback' not in raw
    assert _verify(trial, inputs) == report


def test_checkpoints_precede_each_execute_and_survive_as_incomplete_receipts(trial, inputs, monkeypatch):
    _, pins, destination = inputs
    snapshots, calls = [], []
    def execute(stage, root):
        calls.append(stage)
        raw = (destination / 'trial.json').read_bytes()
        checkpoint = json.loads(raw)
        assert checkpoint['status'] == 'incomplete' and checkpoint['exit_code'] == 1
        current = next(row for row in checkpoint['stages'] if row['name'] == stage)
        assert current['status'] == 'running' and current['elapsed_ms'] is None
        index = STAGES.index(stage)
        assert all(row['status'] == 'passed' for row in checkpoint['stages'][:index])
        assert all(row['status'] == 'not_run' for row in checkpoint['stages'][index + 1:])
        snapshots.append(raw)
    _successful_steps(trial, monkeypatch, execute=execute)
    stage_kit = trial.evidence.stage_kit
    def checked_kit(kit, root, **pins):
        checkpoint = json.loads((destination / 'trial.json').read_bytes())
        assert checkpoint['status'] == 'incomplete'
        assert checkpoint['stages'][1]['name'] == 'kit'
        assert checkpoint['stages'][1]['status'] == 'running'
        assert checkpoint['stages'][1]['elapsed_ms'] is None
        assert all(row['status'] == 'not_run' for row in checkpoint['stages'][2:])
        return stage_kit(kit, root, **pins)
    monkeypatch.setattr(trial.evidence, 'stage_kit', checked_kit)
    report = _run(trial, inputs)
    assert calls == list(STAGES[2:])
    assert report['status'] == 'passed' and report['exit_code'] == 0
    assert all(row['status'] == 'passed' and type(row['elapsed_ms']) is int and row['elapsed_ms'] >= 0
               for row in report['stages'])
    assert _verify(trial, inputs) == report
    # A retained pre-effect checkpoint is incomplete evidence, never promoted to success.
    interrupted = destination.parent / 'interrupted-snapshot'
    interrupted.mkdir()
    (interrupted / 'trial.json').write_bytes(snapshots[-1])
    replay = trial.verify_trial(interrupted, trial_sha256=_sha(snapshots[-1]), **pins)
    assert replay['status'] == 'incomplete' and replay['exit_code'] == 1


def test_passive_verification_never_reruns_steps_or_reads_original_kit(trial, inputs, monkeypatch):
    kit, _, _ = inputs
    _successful_steps(trial, monkeypatch)
    report = _run(trial, inputs)
    for method in ('stage_kit', 'check_runtime', 'check_self'):
        monkeypatch.setattr(trial.evidence, method, _forbidden)
    monkeypatch.setattr(trial.steps, 'execute', _forbidden)
    kit.rename(kit.with_name('kit-not-at-original-path'))
    assert _verify(trial, inputs) == report


@pytest.mark.parametrize('failed_stage', STAGES[3:])
def test_middle_stage_failure_never_skips_to_later_checks(trial, inputs, monkeypatch, failed_stage):
    calls = []
    def execute(stage, root):
        calls.append(stage)
        if stage == failed_stage:
            raise subprocess.CalledProcessError(1, [SECRET], stderr=SECRET.encode())
    _successful_steps(trial, monkeypatch, execute=execute)
    report = _run(trial, inputs)
    failed_index = STAGES.index(failed_stage)
    assert calls == list(STAGES[2:failed_index + 1])
    assert report['status'] == 'failed' and report['exit_code'] == 1
    assert all(row['status'] == 'passed' for row in report['stages'][:failed_index])
    assert report['stages'][failed_index]['status'] == 'failed'
    assert report['stages'][failed_index]['reason'] == 'command_failed'
    assert all(row['status'] == 'not_run' for row in report['stages'][failed_index + 1:])
    assert SECRET.encode() not in (inputs[2] / 'trial.json').read_bytes()
    assert _verify(trial, inputs) == report


def test_cleanup_failure_prevents_success_and_is_retained(trial, inputs, monkeypatch):
    _successful_steps(trial, monkeypatch)
    original = trial.tempfile.TemporaryDirectory.cleanup
    def fail_cleanup(workspace):
        original(workspace)
        raise OSError(SECRET)
    monkeypatch.setattr(trial.tempfile.TemporaryDirectory, 'cleanup', fail_cleanup)
    report = _run(trial, inputs)
    assert report['status'] == 'failed' and report['exit_code'] == 1
    assert report['cleanup'] == 'failed'
    assert report['stages'][-1]['reason'] == 'cleanup_failed'
    assert SECRET.encode() not in (inputs[2] / 'trial.json').read_bytes()
    assert _verify(trial, inputs) == report


@pytest.mark.parametrize('kind', ['runtime-tree', 'runtime-expectation', 'self-runtime', 'self-check-ids', 'replay-drift'])
def test_successful_commands_do_not_bypass_evidence_relationships(trial, inputs, monkeypatch, kind):
    _successful_steps(trial, monkeypatch)
    if kind in ('runtime-tree', 'runtime-expectation'):
        monkeypatch.setattr(trial.evidence, 'check_runtime', lambda root: {
            'source_tree_sha256': 'f' * 64 if kind == 'runtime-tree' else 'a' * 64,
            'runtime_sha256': 'd' * 64,
            'expected_runtime_sha256': 'f' * 64 if kind == 'runtime-expectation' else 'c' * 64})
        failed_stage = 'runtime'
    else:
        original = trial.evidence.check_self
        calls = 0
        def changed(root):
            nonlocal calls
            calls += 1
            result = original(root)
            if kind == 'self-runtime':
                result['runtime_sha256'] = 'f' * 64
            elif kind == 'self-check-ids':
                result['check_ids'] = result['check_ids'][:-1]
            elif calls == 2:
                result['checks_sha256'] = 'f' * 64
            return result
        monkeypatch.setattr(trial.evidence, 'check_self', changed)
        failed_stage = 'replay' if kind == 'replay-drift' else 'self_check'
    report = _run(trial, inputs)
    assert report['status'] == 'failed' and report['exit_code'] == 1
    assert report['stages'][STAGES.index(failed_stage)]['reason'] == 'rejected'
    assert _verify(trial, inputs) == report


def test_completed_receipt_cannot_overwrite_and_cli_requires_receipt_pin(trial, inputs, monkeypatch):
    kit, pins, destination = inputs
    _successful_steps(trial, monkeypatch)
    report = _run(trial, inputs)
    raw = (destination / 'trial.json').read_bytes()
    assert trial.main(['verify', str(destination), '--manifest-sha256', pins['manifest_sha256'],
                       '--verifier-sha256', pins['verifier_sha256'], '--trial-sha256', _sha(raw)]) == 0
    assert trial.main(['verify', str(destination), '--manifest-sha256', pins['manifest_sha256'],
                       '--verifier-sha256', pins['verifier_sha256'], '--trial-sha256', '0' * 64]) == 2
    for pin in ('manifest_sha256', 'verifier_sha256'):
        with pytest.raises((ValueError, OSError)):
            trial.verify_trial(destination, trial_sha256=_sha(raw), **{**pins, pin: '0' * 64})
    with pytest.raises((ValueError, OSError)):
        _run(trial, inputs)
    assert trial.main(['run', str(kit), '--manifest-sha256', pins['manifest_sha256'],
                       '--verifier-sha256', pins['verifier_sha256'], '--allow-disposable-install',
                       '--out', str(destination)]) == 2
    assert (destination / 'trial.json').read_bytes() == raw
    assert _verify(trial, inputs) == report


@pytest.mark.parametrize('mutation', [
    lambda r: r.update(status='failed'),
    lambda r: r.update(exit_code=1),
    lambda r: r.update(extra='not-allowed'),
    lambda r: r['stages'][2].update(status='not_run', elapsed_ms=None),
    lambda r: r['stages'][2].update(status='failed', reason='command_failed'),
    lambda r: r['stages'][2].update(elapsed_ms=-1),
    lambda r: r['stages'][2].update(elapsed_ms=True),
    lambda r: r['stages'][2].update(elapsed_ms=1.5),
    lambda r: r['stages'][2].update(elapsed_ms=None),
    lambda r: r['stages'][2].update(reason=SECRET),
    lambda r: r['stages'][2].update(extra='not-allowed'),
    lambda r: r['stages'][6]['evidence'].update(source_tree_sha256='f' * 64),
    lambda r: r['stages'][6]['evidence'].update(expected_runtime_sha256='f' * 64),
    lambda r: r['stages'][7]['evidence'].update(runtime_sha256='f' * 64),
    lambda r: r['stages'][8]['evidence'].update(checks_sha256='f' * 64),
    lambda r: r['stages'].pop(),
    lambda r: r['stages'].reverse(),
])
def test_rehashed_receipt_rejects_forged_success_skip_and_invalid_timing(trial, inputs, monkeypatch, mutation):
    _successful_steps(trial, monkeypatch)
    original = _run(trial, inputs)
    assert _encoded(original) == (inputs[2] / 'trial.json').read_bytes()
    changed = deepcopy(original)
    mutation(changed)
    raw = _encoded(changed)
    (inputs[2] / 'trial.json').write_bytes(raw)
    with pytest.raises((ValueError, OSError, TypeError)):
        _verify(trial, inputs, raw=raw)


@pytest.mark.parametrize('value', [float('nan'), float('inf'), float('-inf')])
def test_nonfinite_timing_is_invalid_even_under_a_matching_raw_receipt_pin(trial, inputs, monkeypatch, value):
    _successful_steps(trial, monkeypatch)
    original = _run(trial, inputs)
    assert _encoded(original) == (inputs[2] / 'trial.json').read_bytes()
    changed = deepcopy(original)
    changed['stages'][2]['elapsed_ms'] = value
    # Deliberately emit invalid JSON numeric tokens; the normal encoder prohibits them.
    raw = (json.dumps(changed, indent=2, ensure_ascii=False, allow_nan=True) + '\n').encode('utf-8')
    (inputs[2] / 'trial.json').write_bytes(raw)
    with pytest.raises((ValueError, OSError, TypeError)):
        _verify(trial, inputs, raw=raw)


@pytest.mark.parametrize('defect', ['extra', 'directory', 'link', 'missing', 'duplicate-json', 'oversized'])
def test_trial_inventory_is_exact_and_receipt_is_bounded(trial, inputs, monkeypatch, defect):
    _successful_steps(trial, monkeypatch)
    _run(trial, inputs)
    destination = inputs[2]
    receipt = destination / 'trial.json'
    raw = receipt.read_bytes()
    if defect == 'extra':
        (destination / 'extra.txt').write_text('unexpected')
    elif defect == 'directory':
        (destination / 'extra').mkdir()
    elif defect == 'link':
        moved = destination.parent / 'original-trial.json'
        receipt.rename(moved)
        try:
            receipt.symlink_to(moved)
        except OSError:
            pytest.skip('symlink creation unavailable')
    elif defect == 'missing':
        receipt.rename(destination.parent / 'withheld-trial.json')
    elif defect == 'duplicate-json':
        raw = raw.replace(b'{', b'{"status":"passed",', 1)
        receipt.write_bytes(raw)
    else:
        raw = b' ' * 2_000_001
        receipt.write_bytes(raw)
    with pytest.raises((ValueError, OSError)):
        _verify(trial, inputs, raw=raw)
