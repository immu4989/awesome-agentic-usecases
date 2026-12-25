"""Fixed opt-in subprocess steps for an already verified, disposable offline trial.

The caller owns verification, stage recording, evidence validation and cleanup.
``root`` is private scratch containing copied verified wheels and requirements,
never the received kit. This module neither discovers commands nor interprets
supplied instructions. Subprocess output is discarded, not retained in reports.
"""

import os
from pathlib import Path
import subprocess
import sys


TIMEOUT_SECONDS = 120
STAGES = frozenset({'environment', 'pip', 'install', 'dependencies', 'runtime', 'self_check', 'replay'})

# These are fixed trusted probes. Paths are separate argv entries, never code interpolation.
ENVIRONMENT_CHECK = """import sys
from pathlib import Path
expected = Path(sys.argv[1]).resolve()
valid = Path(sys.prefix).resolve() == expected and sys.prefix != sys.base_prefix
raise SystemExit(0 if valid else 1)
"""
IMPORT_CHECK = """import sys
from pathlib import Path
import aau_harness
expected = Path(sys.argv[1]).resolve()
source = Path(aau_harness.__file__)
valid = (Path(sys.prefix).resolve() == expected and sys.prefix != sys.base_prefix
         and source.is_absolute() and source.is_file() and not source.is_symlink()
         and not source.parent.is_symlink() and expected in source.resolve().parents)
raise SystemExit(0 if valid else 1)
"""


def _directory(path):
    if path.is_symlink() or not path.is_dir():
        raise ValueError('offline_trial_requires_regular_directory')


def _environment(root):
    temporary = root / 'temp'
    if temporary.is_symlink():
        raise ValueError('offline_trial_temporary_directory_invalid')
    temporary.mkdir(exist_ok=True)
    _directory(temporary)
    # PIP_CONFIG_FILE=os.devnull disables global/site config as well as user config,
    # including when pip's --isolated option ignores ordinary PIP_* settings.
    environment = {'PIP_CONFIG_FILE': os.devnull, 'TMPDIR': str(temporary),
                   'TMP': str(temporary), 'TEMP': str(temporary)}
    if sys.platform == 'win32':
        system_root = os.environ.get('SystemRoot')
        if not system_root:
            raise ValueError('offline_trial_windows_system_root_unavailable')
        environment['SystemRoot'] = system_root
    return environment


def _python(root):
    environment = root / 'venv'
    _directory(environment)
    configuration = environment / 'pyvenv.cfg'
    if configuration.is_symlink() or not configuration.is_file():
        raise ValueError('offline_trial_virtual_environment_configuration_missing')
    binary = environment / ('Scripts' if sys.platform == 'win32' else 'bin')
    _directory(binary)
    python = binary / ('python.exe' if sys.platform == 'win32' else 'python')
    # POSIX venv interpreters legitimately symlink to the base interpreter. Keep
    # the absolute venv invocation path; the isolated prefix probe checks its effect.
    if not python.is_file():
        raise ValueError('offline_trial_virtual_environment_interpreter_missing')
    return python


def _run(command, root, environment):
    subprocess.run([str(argument) for argument in command], cwd=root, env=environment,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   shell=False, check=True, timeout=TIMEOUT_SECONDS)


def execute(stage, root):
    """Run one fixed stage; propagate bounded subprocess failures to the recorder."""
    if not isinstance(stage, str) or stage not in STAGES:
        raise ValueError('offline_trial_stage_unknown')
    root = Path(root)
    if not root.is_absolute() or '..' in root.parts:
        raise ValueError('offline_trial_scratch_must_be_absolute')
    _directory(root)
    root = root.resolve()
    environment = _environment(root)
    target = root / 'venv'
    if stage == 'environment':
        if target.exists() or target.is_symlink():
            raise ValueError('offline_trial_virtual_environment_already_exists')
        current = Path(sys.executable)
        if not current.is_absolute() or not current.is_file():
            raise ValueError('offline_trial_current_interpreter_unavailable')
        _run([current, '-I', '-m', 'venv', '--without-pip', target], root, environment)
        return

    python = _python(root)
    _run([python, '-I', '-c', ENVIRONMENT_CHECK, target], root, environment)
    module = [python, '-I', '-m']
    pip = [*module, 'pip', '--isolated', '--disable-pip-version-check', '--no-cache-dir', '--no-input']
    if stage == 'pip':
        _run([*module, 'ensurepip'], root, environment)
    elif stage == 'install':
        wheels, lock = root / 'wheels', root / 'requirements.lock'
        _directory(wheels)
        if lock.is_symlink() or not lock.is_file():
            raise ValueError('offline_trial_verified_lock_missing')
        _run([*pip, 'install', '--no-index', '--require-hashes', '--no-deps', '--only-binary=:all:',
              '--find-links', wheels, '-r', lock], root, environment)
    elif stage == 'dependencies':
        _run([*pip, 'check'], root, environment)
        _run([python, '-I', '-c', IMPORT_CHECK, target], root, environment)
    else:
        cli = [*module, 'aau_harness.catalog_cli']
        if stage == 'runtime':
            output = root / 'runtime.json'
            if output.exists() or output.is_symlink():
                raise ValueError('offline_trial_runtime_output_exists')
            _run([*cli, 'runtime-info', '--out', output], root, environment)
        elif stage == 'self_check':
            output = root / 'self-check'
            if output.exists() or output.is_symlink():
                raise ValueError('offline_trial_self_check_output_exists')
            _run([*cli, 'self-check', 'run', '--out', output], root, environment)
        else:
            _directory(root / 'self-check')
            _run([*cli, 'self-check', 'verify', root / 'self-check'], root, environment)
