#!/usr/bin/env python3
"""Record one opt-in, disposable offline installation trial, including early failures."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

# Allow isolated invocation with python -I. Never resolve helpers relative to a supplied kit.
sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import offline_trial_evidence as evidence
    import offline_trial_steps as steps
    from verify_offline_kit import encoded, parse, read_regular, sha, valid_hash
finally:
    sys.path.pop(0)


STAGES = ('python', 'kit', 'environment', 'pip', 'install', 'dependencies', 'runtime', 'self_check', 'replay')
GUIDANCE = {
    'python': 'Select an approved, maintained Python 3.11+ interpreter.',
    'kit': 'Check the independent manifest and verifier pins, the complete transfer, and local scratch access.',
    'environment': 'Check that venv is available and the private temporary location permits environment creation.',
    'pip': 'Confirm that this interpreter includes the approved ensurepip bootstrap. Do not fetch a replacement.',
    'install': 'Review the approved wheel, lock, platform and local install restrictions. Keep hash checks enabled.',
    'dependencies': 'Check for missing dependencies or imports outside the disposable environment.',
    'runtime': 'Compare the approved first-party source inventory with the build under review.',
    'self_check': 'Investigate the nine fixed expectations in a separately approved diagnostic environment.',
    'replay': 'Investigate changes between the first self-check and replay before relying on this build.',
}
REASONS = {'unsupported_python', 'rejected', 'timeout', 'interrupted', 'operation_unavailable',
           'command_failed', 'unexpected_error', 'cleanup_failed'}
VERSION = 'aau-offline-trial/1.0'
BOUNDARY = (
    'One local attempt with an explicitly approved kit. Stage durations are observations, not '
    'performance targets. A running checkpoint is incomplete; it does not establish that a process '
    'is still running. A failed self-check is not a model-policy verdict. Passive verification checks '
    'record structure, evidence relationships and supplied byte pins only. It does not install, rerun, '
    'authenticate execution, prove independence or network isolation, approve software, or establish '
    'agency adoption or compliance. Nothing is uploaded. Review before sharing.'
)


def _initial(manifest_pin, verifier_pin):
    if not valid_hash(manifest_pin) or not valid_hash(verifier_pin):
        raise ValueError('two independent lowercase SHA-256 pins required')
    return {'trial_version': VERSION, 'manifest_sha256': manifest_pin, 'verifier_sha256': verifier_pin,
            'python_version': list(sys.version_info[:3]),
            'platform': sys.platform if sys.platform in ('win32', 'linux', 'darwin') else 'other',
            'status': 'incomplete', 'exit_code': 1, 'cleanup': 'not_started',
            'stages': [{'name': name, 'status': 'not_run', 'elapsed_ms': None,
                        'reason': None, 'evidence': {}} for name in STAGES],
            'boundary': BOUNDARY}


def _check_evidence(name, data, prior):
    keys = {'kit': {'wheel_sha256', 'expected_runtime_sha256', 'source_tree_sha256'},
            'runtime': {'runtime_sha256', 'source_tree_sha256', 'expected_runtime_sha256'},
            'self_check': {'runtime_sha256', 'checks_sha256', 'check_ids'},
            'replay': {'runtime_sha256', 'checks_sha256', 'check_ids'}}.get(name, set())
    if not isinstance(data, dict) or set(data) != keys or not all(
            valid_hash(data[k]) for k in keys - {'check_ids'}):
        raise ValueError('stage evidence does not match the fixed contract')
    if name == 'runtime' and any(data[key] != prior['kit'][key]
                                 for key in ('source_tree_sha256', 'expected_runtime_sha256')):
        raise ValueError('runtime tree or expectation changed')
    if name in ('self_check', 'replay') and (
            data['runtime_sha256'] != prior['runtime']['runtime_sha256']
            or data['check_ids'] != list(evidence.CHECK_IDS)):
        raise ValueError('unexpected self-check or runtime')
    if name == 'replay' and data != prior['self_check']:
        raise ValueError('replay evidence changed')


def _checkpoint(directory, record):
    """Replace only the previous checkpoint in our new destination."""
    with tempfile.NamedTemporaryFile('wb', dir=directory, prefix='.writing-', delete=False) as stream:
        stream.write(encoded(record))
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(stream.name, directory / 'trial.json')


def _reason(exc):
    if isinstance(exc, KeyboardInterrupt):
        return 'interrupted'
    if isinstance(exc, subprocess.TimeoutExpired):
        return 'timeout'
    if isinstance(exc, subprocess.CalledProcessError):
        return 'command_failed'
    if isinstance(exc, OSError):
        return 'operation_unavailable'
    if isinstance(exc, (ValueError, TypeError, KeyError, OverflowError, RecursionError)):
        return 'rejected'
    return 'unexpected_error'


def _exercise(name, root):
    steps.execute(name, root)
    if name == 'runtime':
        return evidence.check_runtime(root)
    if name in ('self_check', 'replay'):
        return evidence.check_self(root)
    return {}


def run_trial(kit, directory, *, manifest_sha256, verifier_sha256, allow_install=False):
    """Only an explicit opt-in may run trusted local code in a fresh temporary environment."""
    kit, directory = Path(kit), Path(directory)
    if (allow_install is not True or directory.exists() or directory.is_symlink()
            or directory.resolve().is_relative_to(kit.resolve())):
        raise ValueError('require explicit approval and a new output outside the kit')
    record = _initial(manifest_sha256, verifier_sha256)
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    prior, workspace = {}, None
    for stage in record['stages']:
        name = stage['name']
        stage['status'] = 'running'
        if name == 'kit':
            record['cleanup'] = 'pending'
        _checkpoint(directory, record)
        start = time.monotonic_ns()
        reason, data = None, {}
        try:
            if name == 'python':
                if tuple(record['python_version'][:2]) < (3, 11):
                    reason = 'unsupported_python'
            elif name == 'kit':
                workspace = tempfile.TemporaryDirectory(prefix='aau-first-run-')
                root = Path(workspace.name).resolve() / 'staged'
                data = evidence.stage_kit(kit, root, manifest_sha256=manifest_sha256,
                                          verifier_sha256=verifier_sha256)
            else:
                data = _exercise(name, root)
            _check_evidence(name, data, prior)
        except (Exception, KeyboardInterrupt) as exc:
            # Never retain messages, output, environment, commands, paths or arbitrary user text.
            reason = _reason(exc)
        if reason or name == 'replay':
            if workspace is not None:
                try:
                    workspace.cleanup()
                    record['cleanup'] = 'removed'
                except (Exception, KeyboardInterrupt):
                    record['cleanup'] = 'failed'
                    reason = reason or 'cleanup_failed'
            else:
                record['cleanup'] = 'not_started'
            record['status'] = 'failed' if reason else 'passed'
            record['exit_code'] = int(bool(reason))
        stage.update(status='failed' if reason else 'passed', reason=reason,
                     elapsed_ms=(time.monotonic_ns() - start) // 1_000_000,
                     evidence={} if reason else data)
        if reason or name == 'replay':
            _checkpoint(directory, record)
            return record
        prior[name] = data
    raise RuntimeError('trial has no terminal stage')


def _validate_failure(name, reason, cleanup, supported):
    if not isinstance(reason, str) or reason not in REASONS:
        raise ValueError('unrecognized failure reason')
    if name == 'python':
        if reason != ('interrupted' if supported else 'unsupported_python') or cleanup != 'not_started':
            raise ValueError('inconsistent Python preflight')
        return
    if reason == 'unsupported_python' or (name == 'kit' and reason in ('timeout', 'command_failed')):
        raise ValueError('reason not applicable to stage')
    if reason == 'cleanup_failed' and (name != 'replay' or cleanup != 'failed'):
        raise ValueError('invalid cleanup failure')
    if cleanup not in ('removed', 'failed') and not (name == 'kit' and cleanup == 'not_started'):
        raise ValueError('invalid terminal cleanup state')


def verify_trial(directory, *, manifest_sha256, verifier_sha256, trial_sha256):
    """Check an independently pinned checkpoint passively; never invoke an installer or a kit."""
    directory = Path(directory)
    if (directory.is_symlink() or not directory.is_dir()
            or any(p.name != 'trial.json' for p in directory.iterdir())):
        raise ValueError('one trial record required')
    raw = read_regular(directory / 'trial.json', 64_000)
    if sha(raw) != trial_sha256:
        raise ValueError('trial byte pin mismatch')
    record = parse(raw)
    expected = _initial(manifest_sha256, verifier_sha256)
    version, family, stages = record.get('python_version'), record.get('platform'), record.get('stages')
    if (not isinstance(version, list) or len(version) != 3
            or any(type(n) is not int or not 0 <= n <= 9999 for n in version)
            or family not in ('win32', 'linux', 'darwin', 'other')
            or not isinstance(stages, list) or len(stages) != len(STAGES)):
        raise ValueError('invalid trial metadata')
    supported = tuple(version[:2]) >= (3, 11)
    expected.update(python_version=version, platform=family)
    prior = {}
    for stage, target in zip(stages, expected['stages']):
        if not isinstance(stage, dict):
            raise ValueError('invalid trial stage')
        name, state = target['name'], stage.get('status')
        if state == 'running':
            target['status'] = 'running'
            expected['cleanup'] = 'not_started' if name == 'python' else 'pending'
            break
        elapsed = stage.get('elapsed_ms')
        if type(elapsed) is not int or not 0 <= elapsed <= 2**63 - 1:
            raise ValueError('missing or invalid elapsed time')
        target.update(status=state, elapsed_ms=elapsed)
        if state == 'failed':
            reason, cleanup = stage.get('reason'), record.get('cleanup')
            _validate_failure(name, reason, cleanup, supported)
            target['reason'] = reason
            expected.update(status='failed', cleanup=cleanup)
            break
        if state != 'passed' or not supported:
            raise ValueError('invalid stage order or runtime')
        data = stage.get('evidence')
        _check_evidence(name, data, prior)
        target['evidence'] = prior[name] = data
    else:
        expected.update(status='passed', exit_code=0, cleanup='removed')
    # Closed, canonical record. Includes exact stage order, unused stages, claims and typed values.
    if encoded(expected) != raw:
        raise ValueError('trial does not recompute')
    return expected


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    run = commands.add_parser('run', allow_abbrev=False,
                              help='explicitly install an approved local wheel in a disposable environment')
    run.add_argument('kit', type=Path)
    run.add_argument('--out', type=Path, required=True)
    run.add_argument('--allow-disposable-install', action='store_true', required=True)
    check = commands.add_parser('verify', help='check a pinned trial record without running the trial')
    check.add_argument('directory', type=Path)
    check.add_argument('--trial-sha256', required=True)
    for command in (run, check):
        command.add_argument('--manifest-sha256', required=True)
        command.add_argument('--verifier-sha256', required=True)
    args = parser.parse_args(argv)
    try:
        pins = {'manifest_sha256': args.manifest_sha256, 'verifier_sha256': args.verifier_sha256}
        if args.action == 'run':
            result = run_trial(args.kit, args.out, allow_install=args.allow_disposable_install, **pins)
        else:
            result = verify_trial(args.directory, trial_sha256=args.trial_sha256, **pins)
        print('Offline trial:', result['status'], '| Temporary workspace:', result['cleanup'])
        for stage in result['stages']:
            print(stage['name'], stage['status'], stage['reason'] or '')
        if result['cleanup'] == 'failed':
            print('Review possible temporary files locally using approved cleanup procedures.')
        if result['status'] == 'failed':
            failed = next(row for row in result['stages'] if row['status'] == 'failed')
            if failed['reason'] != 'cleanup_failed':
                print('Next check:', GUIDANCE[failed['name']])
        elif result['status'] == 'incomplete':
            print('Confirm the original process state locally. A checkpoint does not prove it is still running.')
        print('Trial SHA-256 (retain independently):', sha(encoded(result)))
        print('Not an execution attestation or approval.')
        return result['exit_code']
    except (ValueError, OSError, TypeError, KeyError, RecursionError, OverflowError, RuntimeError):
        print('Trial arguments, destination, checkpoint or verification rejected. No verified result.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
