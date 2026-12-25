"""Mock-only checks for disposable trial commands; never create or install a venv."""

import ast
import importlib.util
import os
from pathlib import Path
import subprocess
import sys

import pytest

import aau_harness


SOURCE = Path(__file__).resolve().parents[1] / 'tools/offline_trial_steps.py'
SPEC = importlib.util.spec_from_file_location('tested_offline_trial_steps', SOURCE)
steps = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(steps)


@pytest.fixture(autouse=True)
def never_launch_processes(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('mock-only adapter tests must not launch a process')
    monkeypatch.setattr(subprocess, 'Popen', forbidden)


@pytest.fixture
def scratch(tmp_path):
    root = tmp_path / "private trial ' ; $ marker"
    root.mkdir()
    (root / 'wheels').mkdir()
    (root / 'wheels/example.whl').write_bytes(b'Synthetic non-installable wheel fixture.')
    (root / 'requirements.lock').write_bytes(b'Synthetic lock fixture; not installation input.\n')
    return root


def fake_environment(root, platform):
    target = root / 'venv'
    binary = target / ('Scripts' if platform == 'win32' else 'bin')
    binary.mkdir(parents=True)
    (target / 'pyvenv.cfg').write_text('Synthetic marker only.\n')
    python = binary / ('python.exe' if platform == 'win32' else 'python')
    python.write_bytes(b'Not executable. No real interpreter or environment was created.')
    return python


@pytest.fixture
def recorded_calls(monkeypatch):
    calls = []

    def record(command, **kwargs):
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(subprocess, 'run', record)
    return calls


@pytest.mark.parametrize('platform', ['linux', 'win32'])
@pytest.mark.parametrize('stage', ['environment', 'pip', 'install', 'dependencies', 'runtime', 'self_check', 'replay'])
def test_exact_closed_commands_and_child_environment(stage, platform, scratch, monkeypatch, recorded_calls):
    monkeypatch.setattr(sys, 'platform', platform)
    monkeypatch.setenv('SystemRoot', r'C:\Windows')
    for name in ('PATH', 'PYTHONPATH', 'PYTHONHOME', 'PIP_INDEX_URL', 'PIP_EXTRA_INDEX_URL',
                 'PIP_CONFIG_FILE', 'AWS_SECRET_ACCESS_KEY', 'OPENAI_API_KEY', 'HTTP_PROXY', 'HTTPS_PROXY',
                 'TMPDIR', 'TEMP', 'TMP'):
        monkeypatch.setenv(name, 'synthetic-do-not-forward')
    root = scratch.resolve()
    before = {(root / name).read_bytes() for name in ('wheels/example.whl', 'requirements.lock')}
    if stage == 'environment':
        expected = [[sys.executable, '-I', '-m', 'venv', '--without-pip', str(root / 'venv')]]
    else:
        python = str(fake_environment(root, platform))
        expected = [[python, '-I', '-c', steps.ENVIRONMENT_CHECK, str(root / 'venv')]]
        pip = [python, '-I', '-m', 'pip', '--isolated', '--disable-pip-version-check', '--no-cache-dir', '--no-input']
        cli = [python, '-I', '-m', 'aau_harness.catalog_cli']
        if stage == 'pip':
            expected.append([python, '-I', '-m', 'ensurepip'])
        elif stage == 'install':
            expected.append([*pip, 'install', '--no-index', '--require-hashes', '--no-deps', '--only-binary=:all:',
                             '--find-links', str(root / 'wheels'), '-r', str(root / 'requirements.lock')])
        elif stage == 'dependencies':
            expected += [[*pip, 'check'], [python, '-I', '-c', steps.IMPORT_CHECK, str(root / 'venv')]]
        elif stage == 'runtime':
            expected.append([*cli, 'runtime-info', '--out', str(root / 'runtime.json')])
        elif stage == 'self_check':
            expected.append([*cli, 'self-check', 'run', '--out', str(root / 'self-check')])
        else:
            (root / 'self-check').mkdir()
            expected.append([*cli, 'self-check', 'verify', str(root / 'self-check')])
    assert steps.execute(stage, root) is None
    assert [command for command, _ in recorded_calls] == expected
    expected_env = {'PIP_CONFIG_FILE': os.devnull,
                    **{name: str(root / 'temp') for name in ('TMPDIR', 'TEMP', 'TMP')}}
    if platform == 'win32':
        expected_env['SystemRoot'] = r'C:\Windows'
    for command, kwargs in recorded_calls:
        assert Path(command[0]).is_absolute()
        assert kwargs == {'cwd': root, 'env': expected_env, 'stdin': subprocess.DEVNULL,
                          'stdout': subprocess.DEVNULL, 'stderr': subprocess.DEVNULL,
                          'shell': False, 'check': True, 'timeout': 120}
        assert 0 < kwargs['timeout'] <= 120
        if command[2] == '-c':
            assert str(root) not in command[3] and command[4] == str(root / 'venv')
    assert {(root / name).read_bytes() for name in ('wheels/example.whl', 'requirements.lock')} == before


@pytest.mark.parametrize('stage', ['uninstall', 'cleanup', 'python', '../install', '', None])
def test_unknown_stage_never_executes_or_cleans_scratch(stage, scratch, recorded_calls):
    marker = scratch / 'keep.txt'
    marker.write_bytes(b'Keep existing material.')
    with pytest.raises(ValueError, match='stage_unknown'):
        steps.execute(stage, scratch)
    assert recorded_calls == [] and marker.read_bytes() == b'Keep existing material.'


@pytest.mark.parametrize('system_root', [None, ''])
def test_windows_requires_system_root_before_any_process(system_root, scratch, monkeypatch, recorded_calls):
    monkeypatch.setattr(sys, 'platform', 'win32')
    if system_root is None:
        monkeypatch.delenv('SystemRoot', raising=False)
    else:
        monkeypatch.setenv('SystemRoot', system_root)
    with pytest.raises(ValueError, match='windows_system_root_unavailable'):
        steps.execute('environment', scratch)
    assert recorded_calls == []


def test_posix_preserves_venv_interpreter_symlink_invocation(scratch, monkeypatch, recorded_calls):
    monkeypatch.setattr(sys, 'platform', 'linux')
    python = fake_environment(scratch, 'linux')
    base = scratch / 'base-interpreter'
    python.rename(base)
    try:
        python.symlink_to(base)
    except OSError:
        pytest.skip('host does not permit symlinks')
    steps.execute('pip', scratch)
    assert all(command[0] == str(scratch.resolve() / 'venv/bin/python')
               for command, _ in recorded_calls)
    assert all(command[0] != str(base) for command, _ in recorded_calls)


@pytest.mark.parametrize('stage,member', [('environment', 'venv'), ('runtime', 'runtime.json'),
                                         ('self_check', 'self-check')])
def test_existing_outputs_are_preserved_without_cleanup(stage, member, scratch, monkeypatch, recorded_calls):
    monkeypatch.setattr(sys, 'platform', 'linux')
    fake_environment(scratch, 'linux')
    target = scratch / member
    if member == 'runtime.json':
        target.write_bytes(b'Existing evidence.')
        marker = target
    else:
        target.mkdir(exist_ok=True)
        marker = target / 'keep.txt'
        marker.write_bytes(b'Existing evidence.')
    with pytest.raises(ValueError, match='exists'):
        steps.execute(stage, scratch)
    assert marker.read_bytes() == b'Existing evidence.'
    assert all(command[2] == '-c' for command, _ in recorded_calls)


def test_failed_environment_probe_prevents_ensurepip(scratch, monkeypatch):
    monkeypatch.setattr(sys, 'platform', 'linux')
    fake_environment(scratch, 'linux')
    calls = []

    def refuse(command, **kwargs):
        calls.append(command)
        raise subprocess.CalledProcessError(1, command)

    monkeypatch.setattr(subprocess, 'run', refuse)
    with pytest.raises(subprocess.CalledProcessError):
        steps.execute('pip', scratch)
    assert len(calls) == 1 and calls[0][2:4] == ['-c', steps.ENVIRONMENT_CHECK]


@pytest.mark.parametrize('error', [subprocess.CalledProcessError(7, ['synthetic']),
                                  subprocess.TimeoutExpired(['synthetic'], 120), OSError('synthetic failure')])
def test_process_failure_propagates_without_fallback_cleanup_or_logs(error, scratch, monkeypatch, capsys):
    monkeypatch.setattr(sys, 'platform', 'linux')
    fake_environment(scratch, 'linux')
    calls = []

    def fail_install(command, **kwargs):
        calls.append(command)
        if command[2] == '-c':
            return subprocess.CompletedProcess(command, 0)
        raise error

    monkeypatch.setattr(subprocess, 'run', fail_install)
    with pytest.raises(type(error)) as caught:
        steps.execute('install', scratch)
    assert caught.value is error and len(calls) == 2
    assert (scratch / 'venv/pyvenv.cfg').read_text() == 'Synthetic marker only.\n'
    captured = capsys.readouterr()
    assert captured.out == captured.err == ''


@pytest.mark.parametrize('condition', ['valid', 'outside-prefix', 'global-interpreter'])
def test_environment_probe_checks_effective_prefix(condition, scratch, monkeypatch):
    target = scratch / 'venv'
    target.mkdir()
    monkeypatch.setattr(sys, 'argv', ['fixed-probe', str(target)])
    monkeypatch.setattr(sys, 'prefix', str(target if condition != 'outside-prefix' else scratch / 'outside'))
    monkeypatch.setattr(sys, 'base_prefix', sys.prefix if condition == 'global-interpreter' else str(scratch / 'base'))
    with pytest.raises(SystemExit) as outcome:
        exec(steps.ENVIRONMENT_CHECK, {})
    assert outcome.value.code == (0 if condition == 'valid' else 1)


@pytest.mark.parametrize('condition', ['valid', 'outside', 'package-link', 'file-link'])
def test_import_probe_requires_actual_in_environment_nonlinked_package(condition, scratch, monkeypatch):
    target = scratch / 'venv'
    package = (scratch / 'outside' if condition == 'outside' else target) / 'site-packages/aau_harness'
    package.mkdir(parents=True)
    source = package / '__init__.py'
    source.write_bytes(b'Synthetic file, never imported or executed.')
    if condition in ('package-link', 'file-link'):
        linked = package.with_name('alias') if condition == 'package-link' else package / 'alias.py'
        try:
            linked.symlink_to(package if condition == 'package-link' else source, target_is_directory=condition == 'package-link')
        except OSError:
            pytest.skip('host does not permit symlinks')
        source = linked / '__init__.py' if condition == 'package-link' else linked
    monkeypatch.setattr(sys, 'argv', ['fixed-probe', str(target)])
    monkeypatch.setattr(sys, 'prefix', str(target))
    monkeypatch.setattr(sys, 'base_prefix', str(scratch / 'base'))
    monkeypatch.setattr(aau_harness, '__file__', str(source))
    with pytest.raises(SystemExit) as outcome:
        exec(steps.IMPORT_CHECK, {})
    assert outcome.value.code == (0 if condition == 'valid' else 1)


def test_adapter_and_fixed_probes_accept_python_311_syntax():
    for source in (SOURCE.read_text(), steps.ENVIRONMENT_CHECK, steps.IMPORT_CHECK):
        ast.parse(source, feature_version=(3, 11))
