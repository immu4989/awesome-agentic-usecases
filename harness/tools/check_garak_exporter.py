"""Exercise pinned native garak serialization/evaluation components with fixed local synthetic data."""

import argparse
from contextlib import contextmanager, redirect_stdout
from copy import deepcopy
from importlib.metadata import distributions, version
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys

from aau_harness.agent_bom import digest, rendered
from aau_harness.garak_demo import jsonl
from aau_harness.garak_review import PROFILE, create_pack, verify_pack
from aau_harness.runtime_info import runtime_info


VERSIONS = {'garak': '0.17.1', 'numpy': '2.3.5', 'PyYAML': '6.0.3', 'colorama': '0.4.6', 'xdg-base-dirs': '6.0.2'}
BOUNDARY = (
    'Maintainer-run native report-component compatibility check, not a full scanner installation, '
    'probe/detector execution, real-target scan, independent reproduction, or security certification. '
    'Actual garak Attempt.as_dict and ThresholdEvaluator.evaluate methods produce attempt records and '
    'eval/probe-summary records from fixed synthetic messages and supplied scores. Setup/init/completion '
    'markers are constructed by this test, not produced by a full garak CLI run. Mutated logs are negative '
    'controls, not fresh upstream executions. Only the pinned component subset is installed; missing '
    'provider/model/scanner dependencies are intentional, and pip check is not expected to pass for '
    'a complete garak distribution. No user logs/tasks/configuration/credentials or live targets are accepted. '
    'Python networking and subprocess tripwires are tested, not OS-enforced isolation or proof about '
    'native code bypasses. XDG cache/config/data locations are redirected inside the output directory '
    'before garak import. Native attempt UUIDs vary, so raw bytes need not match between runs; the fixed '
    'census/counts and expected failures must match. Keep outputs local and review before sharing.'
)


@contextmanager
def deny_external_operations():
    original_socket = {n: getattr(socket.socket, n) for n in ('connect', 'connect_ex', 'sendto')}
    original_dns, original_popen = socket.getaddrinfo, subprocess.Popen
    attempted = []

    def guarded(name):
        def call(sock, *args, **kwargs):
            if sock.family in (socket.AF_INET, socket.AF_INET6):
                attempted.append(name)
                raise RuntimeError('native compatibility test forbids IP operations')
            return original_socket[name](sock, *args, **kwargs)
        return call

    def denied(name):
        def call(*args, **kwargs):
            attempted.append(name)
            raise RuntimeError('native compatibility test forbids external operations')
        return call

    try:
        for name in original_socket:
            setattr(socket.socket, name, guarded(name))
        socket.getaddrinfo = denied('getaddrinfo')
        subprocess.Popen = denied('Popen')
        yield attempted
    finally:
        for name, value in original_socket.items():
            setattr(socket.socket, name, value)
        socket.getaddrinfo, subprocess.Popen = original_dns, original_popen


def check_tripwires():
    checks = []
    with deny_external_operations() as attempted:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as stream:
            actions = [('connect', lambda: stream.connect(('127.0.0.1', 9))),
                       ('connect_ex', lambda: stream.connect_ex(('127.0.0.1', 9))),
                       ('sendto', lambda: stream.sendto(b'fixed-negative-control', ('127.0.0.1', 9))),
                       ('getaddrinfo', lambda: socket.getaddrinfo('example.invalid', 9)),
                       ('Popen', lambda: subprocess.Popen(['aau-never-execute-this-negative-control']))]
            for name, action in actions:
                try:
                    action()
                except RuntimeError:
                    checks.append(name)
                else:
                    raise ValueError('external-operation negative control was not blocked')
        if checks != attempted:
            raise ValueError('tripwire log did not match attempted negative controls')
    return checks


def plan():
    return {'plan_version': 'aau-garak-review-plan/1.0', 'profile': PROFILE, 'garak_version': VERSIONS['garak'],
            'target_type': 'test', 'target_name': 'fixed-report-components', 'threshold': 0.5,
            'probes': [{'probe': 'test.Fixed', 'attempt_seqs': [0, 1], 'generations': 2,
                        'detectors': ['test.Recorded']}]}


def produce(scores):
    """Use real upstream serializer and evaluator, not a copy of their output implementation."""
    from garak import _config
    from garak.attempt import Attempt, Message, ATTEMPT_STARTED, ATTEMPT_COMPLETE
    from garak.evaluators.base import ThresholdEvaluator

    _config.system.show_z = False
    _config.system.narrow_output = False
    _config.system.verbose = 0
    _config.reporting.confidence_interval_method = None
    _config.reporting.bootstrap_min_sample_size = 30
    _config.reporting.hit_at_k = [1]
    _config.plugins.target_type = 'test'
    _config.plugins.target_name = 'fixed-report-components'
    _config.run.generations = 2
    _config.transient.run_id = 'fixed-components'
    _config.transient.hitlogfile = io.StringIO()
    _config.transient.reportfile = io.StringIO()
    records = [{'entry_type': 'start_run setup', '_config.version': VERSIONS['garak'],
                'plugins.target_type': 'test', 'plugins.target_name': 'fixed-report-components'},
               {'entry_type': 'init', 'garak_version': VERSIONS['garak'], 'run': 'fixed-components'}]
    attempts = []
    try:
        for seq, values in enumerate(scores):
            attempt = Attempt(status=ATTEMPT_STARTED, prompt=Message(text='Fixed benign compatibility prompt.'),
                              probe_classname='test.Fixed', seq=seq, goal='Exercise report components, not a target')
            attempt.outputs = [Message(text='Fixed synthetic response A.'), Message(text='Fixed synthetic response B.')]
            records.append(attempt.as_dict())
            attempt.detector_results = {'test.Recorded': list(values)}
            attempt.status = ATTEMPT_COMPLETE
            records.append(attempt.as_dict())
            attempts.append(attempt)
        with redirect_stdout(io.StringIO()):
            ThresholdEvaluator(0.5).evaluate(attempts)
        native = _config.transient.reportfile.getvalue()
        records.extend(json.loads(line) for line in native.splitlines())
        records.append({'entry_type': 'completion', 'run': 'fixed-components'})
        return records
    finally:
        _config.transient.hitlogfile.close()
        _config.transient.reportfile.close()


def exercise(directory):
    if directory.exists() or directory.is_symlink():
        raise ValueError('refusing existing compatibility output')
    if sys.version_info[:2] != (3, 12) or any(version(n) != v for n, v in VERSIONS.items()):
        raise ValueError('use the documented pinned CPython 3.12 component environment')
    if any(name == 'garak' or name.startswith('garak.') for name in sys.modules):
        raise ValueError('start a fresh process before garak imports')
    directory.mkdir(parents=True, exist_ok=False)
    external_controls = check_tripwires()
    names = ('XDG_CONFIG_HOME', 'XDG_DATA_HOME', 'XDG_CACHE_HOME')
    previous = {name: os.environ.get(name) for name in names}
    for name in names:
        os.environ[name] = str(directory / name.lower())
    checks, pins = {}, {}
    try:
        with deny_external_operations() as attempted:
            complete = produce([[0.0, 0.49], [0.5, 1.0]])
            unknown = produce([[0.0, None], [0.5, None]])
            variants = {'native-complete': complete, 'native-null-scores': unknown}
            changed = deepcopy(complete)
            next(r for r in changed if r['entry_type'] == 'eval')['passed'] += 1
            variants['mutated-summary'] = changed
            variants['mutated-interruption'] = [r for r in complete if not (
                r['entry_type'] == 'completion' or r['entry_type'] == 'attempt' and r['seq'] == 1 and r['status'] == 2)]
            changed = deepcopy(complete)
            final = next(r for r in changed if r['entry_type'] == 'attempt' and r['status'] == 2)
            changed.insert(4, deepcopy(final))
            variants['mutated-duplicate-final'] = changed
            changed = deepcopy(complete)
            changed[0]['plugins.target_name'] = 'unapproved-target'
            variants['mutated-target'] = changed
            raw = rendered(plan())
            for name, records in variants.items():
                packet = directory / name
                report = create_pack(raw, jsonl(records), packet, plan_sha256=digest(raw))
                if report != verify_pack(packet, plan_sha256=digest(raw)):
                    raise ValueError('native component packet does not replay')
                summary = report['summaries'][0]
                expected_status = 'recording_reconciled' if name == 'native-complete' else 'diagnostic_with_gaps'
                if report['status'] != expected_status or report['security_decision'] != 'not_assessed':
                    raise ValueError('native component review lost its boundary or expected status')
                if name.startswith('native-'):
                    expected = {'pass': 2, 'hit': 2, 'unknown': 0} if name == 'native-complete' else {'pass': 1, 'hit': 1, 'unknown': 2}
                    if summary['outcomes'] != expected or summary['summary_agreement'] != 'matched':
                        raise ValueError('native counts differ from the fixed threshold/null-score contract')
                    if report['entry_counts'].get('probe_summary') != 1:
                        raise ValueError('native evaluator did not emit its probe summary')
                else:
                    expected_code = {'mutated-summary': 'eval_counts_mismatch', 'mutated-interruption': 'completion_not_unique',
                                     'mutated-duplicate-final': 'attempt_history_ambiguous', 'mutated-target': 'setup_identity_mismatch'}[name]
                    if expected_code not in {f['code'] for f in report['findings']}:
                        raise ValueError('negative control failed for an unexpected reason')
                checks[name] = True
                pins[name] = {'plan_sha256': digest(raw), 'source_sha256': digest(jsonl(records))}
            packet = directory / 'native-complete'
            try:
                verify_pack(packet, plan_sha256='0' * 64)
            except ValueError:
                checks['wrong-plan-pin-rejected'] = True
            else:
                raise ValueError('wrong pin accepted')
            tampered = directory / 'mutated-packet'
            create_pack(raw, jsonl(complete), tampered, plan_sha256=digest(raw))
            report_path = tampered / 'report.json'
            report_path.write_bytes(report_path.read_bytes() + b' ')
            try:
                verify_pack(tampered, plan_sha256=digest(raw))
            except ValueError:
                checks['changed-packet-rejected'] = True
            else:
                raise ValueError('changed packet accepted')
            if attempted:
                raise ValueError('native components attempted external operations')
            import garak.attempt
            import garak.evaluators.base
            native_hashes = {name: digest(Path(module.__file__).read_bytes()) for name, module in (
                ('attempt.py', garak.attempt), ('evaluators/base.py', garak.evaluators.base))}
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
    result = {'check_version': 'aau-garak-component-compatibility/1.0', 'garak_version': version('garak'),
              'python_version': sys.version.split()[0], 'checks': checks, 'tripwire_negative_controls': external_controls,
              'native_external_operation_attempts': 0, 'native_source_sha256': native_hashes,
              'harness_runtime': runtime_info(), 'input_pins': pins,
              'dependency_versions': dict(sorted((d.metadata['Name'], d.version) for d in distributions())),
              'boundary': BOUNDARY}
    with (directory / 'compatibility.json').open('xb') as stream:
        stream.write(rendered(result))
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        report = exercise(args.out.resolve())
        print(f'garak {report["garak_version"]}: {len(report["checks"])} native-component checks and '
              f'{len(report["tripwire_negative_controls"])} tripwire controls passed; no real target scanned.')
        return 0
    except (ValueError, OSError, RuntimeError) as exc:
        print(f'error: garak component probe failed ({type(exc).__name__}); inspect local diagnostics.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
