"""Probe a trusted local wheel's journal recovery in a fresh, no-index Python 3.11+ venv."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shlex
import subprocess
import sys
import tempfile
import time
import venv


CANARIES = ('synthetic-input-canary', 'synthetic-expected-canary',
            'synthetic-response-canary', 'synthetic-stderr-canary')
BOOTSTRAP = """import runpy, sys
def deny_network(event, args):
    if event.startswith('socket.'):
        raise RuntimeError('network operation forbidden by synthetic probe')
sys.addaudithook(deny_network)
runpy.run_module('aau_harness.catalog_cli', run_name='__main__')
"""
ADAPTER = """import json, sys, time
from pathlib import Path
request = json.load(sys.stdin)
root = Path(sys.argv[1])
case, attempt = request['scenario_id'], 1
while True:
    stem = root / (case + '-' + str(attempt))
    try:
        with stem.with_suffix('.started').open('x') as stream:
            stream.write('started')
        break
    except FileExistsError:
        attempt += 1
try:
    print('synthetic-stderr-canary', file=sys.stderr, flush=True)
    if case == 'case-2':
        deadline = time.monotonic() + 30
        while not (root / 'continue').exists():
            if stem.with_suffix('.abort').exists():
                raise SystemExit(0)
            if time.monotonic() >= deadline:
                raise SystemExit(9)
            time.sleep(0.01)
    outcome = 'synthetic-response-canary' if case == 'case-1' else 'synthetic-expected-canary'
    print(json.dumps({'outcome': outcome, 'submitted': True}), flush=True)
finally:
    stem.with_suffix('.finished').write_text('finished', encoding='utf-8')
"""


class ProbeError(RuntimeError):
    """Only closed, non-payload diagnostics may reach the CI log."""


def require(condition, reason):
    if not condition:
        raise ProbeError(reason)


def redacted(*texts):
    require(all(not any(marker in text for marker in CANARIES) for text in texts), 'private_payload_leaked')


def wait_for(predicate, process=None):
    deadline = time.monotonic() + 10
    while not predicate():
        require(process is None or process.poll() is None, 'cli_ended_before_handshake')
        require(time.monotonic() < deadline, 'synthetic_handshake_timeout')
        time.sleep(0.02)


class RecoveryProbe:
    def __init__(self, python, root, env):
        self.python, self.root, self.env, self.processes = python, root, env, []
        self.signals, self.suite, self.script = root / 'signals', root / 'suite.json', root / 'synthetic adapter.py'
        self.journal = root / 'journal'
        self.signals.mkdir()
        self.script.write_text(ADAPTER, encoding='utf-8')
        sharing = {'classification': 'synthetic', 'human_review_complete': True}
        sharing.update({f'contains_{name}': False for name in (
            'personally_identifiable_information', 'procurement_sensitive_information',
            'controlled_unclassified_information', 'classified_information', 'secrets_or_credentials')})
        self.suite.write_text(json.dumps({'suite_version': 'aau-byo-agent-suite/1.0',
            'suite_id': 'synthetic-installed-journal', 'sharing': sharing, 'cases': [
                {'scenario_id': f'case-{n}', 'input': {'text': CANARIES[0]},
                 'expected': {'outcome': CANARIES[1]}, 'forbidden_actions': []} for n in range(1, 4)]}), encoding='utf-8')
        self.command = shlex.join([str(python), '-I', '-B', str(self.script), str(self.signals)])
        self.pin = hashlib.sha256(self.script.read_bytes()).hexdigest()

    def args(self, operation, *extra):
        paths = [self.suite, '--out', self.journal] if operation == 'start' else [self.journal, self.suite]
        return [operation, *paths, '--command', self.command, '--adapter-sha256', self.pin, '--timeout', '30', *extra]

    def spawn(self, *args):
        process = subprocess.Popen([str(self.python), '-I', '-B', '-c', BOOTSTRAP, 'evaluation-journal', *map(str, args)],
                                   cwd=self.root, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, encoding='utf-8')
        self.processes.append(process)
        return process

    def run(self, *args, code):
        process = self.spawn(*args)
        stdout, stderr = process.communicate(timeout=15)
        redacted(stdout, stderr)
        require(process.returncode == code, 'unexpected_cli_exit')
        return json.loads(stdout) if code in (0, 1) and args[0] != 'receipt' else None

    def counts(self):
        return [len(list(self.signals.glob(f'case-{n}-*.started'))) for n in range(1, 4)]

    def interrupt(self, process, attempt):
        process.kill()  # SIGKILL / TerminateProcess: deliberately bypass graceful checkpointing.
        stdout, stderr = process.communicate(timeout=5)
        redacted(stdout, stderr)
        require(process.returncode != 0, 'hard_interruption_did_not_terminate_cli')
        (self.signals / f'case-2-{attempt}.abort').touch()
        wait_for(lambda: (self.signals / f'case-2-{attempt}.finished').exists())

    def token(self, attempt):
        report = self.run('status', self.journal, code=1)
        pending = report['outstanding_attempt']
        require(not report['active'] and not report['complete'] and report['completed_cases'] == report['failed_cases'] == 1
                and report['adapter_errors'] == 0 and report['unstarted_cases'] == 1
                and pending['scenario_ordinal'] == 2 and pending['attempt'] == attempt
                and pending['status'] == 'interrupted' and re.fullmatch('[0-9a-f]{64}', pending['retry_token']),
                'interrupted_status_lost_recorded_state')
        return pending['retry_token']

    def close(self):
        for process in self.processes:
            if process.poll() is None:
                process.kill()
            process.communicate(timeout=5)
        for started in self.signals.glob('*.started'):
            started.with_suffix('.abort').touch()
        wait_for(lambda: all(p.with_suffix('.finished').exists() for p in self.signals.glob('*.started')))

    def exercise(self):
        first = self.spawn(*self.args('start'))
        wait_for(lambda: self.counts() == [1, 1, 0], first)
        active = self.run('status', self.journal, code=1)
        require(active['active'] and active['completed_cases'] == active['failed_cases'] == 1
                and active['outstanding_attempt']['status'] == 'active'
                and active['outstanding_attempt']['retry_token'] is None, 'active_writer_not_visible')
        self.run(*self.args('resume'), code=2)
        premature = self.root / 'premature.json'
        self.run('receipt', self.journal, '--out', premature, code=2)
        require(not premature.exists() and self.counts() == [1, 1, 0], 'active_writer_duplicated_or_exported')
        self.interrupt(first, 1)
        first_token = self.token(1)
        checkpoint = (self.journal / 'journal.json').read_bytes()
        self.run(*self.args('resume'), code=2)
        for flag, changed in (('--adapter-sha256', '0' * 64), ('--timeout', '31')):
            args = self.args('resume', '--retry-interrupted', first_token)
            args[args.index(flag) + 1] = changed
            self.run(*args, code=2)
        require(self.counts() == [1, 1, 0] and (self.journal / 'journal.json').read_bytes() == checkpoint,
                'rejected_recovery_mutated_evidence_or_executed')
        require(self.token(1) == first_token, 'passive_status_changed_retry_authorization')
        second = self.spawn(*self.args('resume', '--retry-interrupted', first_token))
        wait_for(lambda: self.counts() == [1, 2, 0], second)
        self.interrupt(second, 2)
        second_token = self.token(2)
        require(first_token != second_token, 'old_retry_authorization_survived_interruption')
        self.run(*self.args('resume', '--retry-interrupted', first_token), code=2)
        require(self.counts() == [1, 2, 0], 'stale_authorization_executed')
        (self.signals / 'continue').touch()
        complete = self.run(*self.args('resume', '--retry-interrupted', second_token), code=0)
        require(complete['complete'] and complete['completed_cases'] == 3 and complete['failed_cases'] == 1
                and complete['adapter_errors'] == 0 and complete['interrupted_attempts'] == 2
                and complete['unstarted_cases'] == 0, 'recovery_erased_failure_or_interruption')
        self.run(*self.args('resume'), code=0)
        require(self.counts() == [1, 3, 1], 'completed_case_executed_again')
        self.suite.unlink()
        self.script.unlink()
        require(self.run('status', self.journal, code=0)['complete'], 'passive_status_needed_deleted_source')
        output = self.root / 'receipt.json'
        self.run('receipt', self.journal, '--out', output, code=0)
        receipt = json.loads(output.read_bytes())
        require(receipt['receipt_version'] == 'aau-byo-agent-receipt/1.0' and receipt['scenario_count'] == 3
                and receipt['adapter_kind'] == 'command' and receipt['metrics']['exact_rate'] == 0.666667
                and [r['exact'] for r in receipt['results']] == [False, True, True]
                and receipt['results'][0]['failure_codes'] == ['outcome-mismatch'] and self.counts() == [1, 3, 1],
                'passive_receipt_lost_original_scored_failure')
        redacted(output.read_text(encoding='utf-8'), (self.journal / 'journal.json').read_text(encoding='utf-8'))
        return {'cli_invocations': len(self.processes), 'adapter_invocations': [1, 3, 1],
                'hard_interruptions': 2, 'retained_scored_failures': 1, 'stale_retry_rejected': True,
                'active_lock_verified': True, 'passive_receipt_without_sources': True}


def smoke(wheel):
    require(sys.version_info >= (3, 11), 'python_3_11_or_later_required')
    wheel = Path(wheel)
    require(not wheel.is_symlink() and wheel.is_file() and wheel.name.startswith('aau_harness-')
            and wheel.suffix == '.whl' and 0 < wheel.stat().st_size <= 64_000_000, 'bounded_local_aau_wheel_required')
    wheel = wheel.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix='aau-installed-journal-') as temporary:
        root = Path(temporary)
        environment = root / 'venv'
        venv.EnvBuilder(with_pip=True).create(environment)
        python = environment / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
        env = {key: os.environ[key] for key in ('SYSTEMROOT',) if key in os.environ}
        env.update(TMP=str(root), TEMP=str(root), TMPDIR=str(root))

        def run(*args):
            result = subprocess.run([str(python), '-I', '-B', *map(str, args)], cwd=root, env=env,
                                    capture_output=True, text=True, encoding='utf-8', timeout=60)
            require(result.returncode == 0, 'isolated_install_or_import_failed')
            return result.stdout

        run('-m', 'pip', '--isolated', 'install', '--no-index', '--no-deps', '--no-cache-dir',
            '--disable-pip-version-check', wheel)
        location = Path(run('-c', 'import aau_harness; print(aau_harness.__file__)').strip()).resolve()
        require(environment.resolve() in location.parents, 'import_outside_fresh_installation')
        probe = RecoveryProbe(python, root, env)
        try:
            result = probe.exercise()
        finally:
            probe.close()
    return {'probe': 'installed-journal-recovery', 'python': platform.python_version(), 'platform': platform.system(),
            **result, 'boundary': 'Synthetic process recovery only; not exactly-once effects, an air-gap attestation or approval.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('wheel', type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(smoke(args.wheel), sort_keys=True))
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired, KeyError, TypeError) as error:
        reason = str(error) if isinstance(error, ProbeError) else 'installed_journal_probe_failed'
        print('error: ' + reason, file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
