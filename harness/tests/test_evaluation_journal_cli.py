"""Real local process interruptions; no services, user data or inferred exactly-once effects."""

from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

import pytest

import aau_harness


CANARIES = ('synthetic-input-canary', 'synthetic-expected-canary',
            'synthetic-response-canary', 'synthetic-stderr-canary')
BOOTSTRAP = (f'import sys; sys.path.insert(0, {str(Path(aau_harness.__file__).parent.parent)!r}); '
             'from aau_harness.catalog_cli import main; raise SystemExit(main())')
ENV = {'SYSTEMROOT': os.environ['SYSTEMROOT']} if 'SYSTEMROOT' in os.environ else {}
ADAPTER = '''import json, os, sys, time
from pathlib import Path
request = json.load(sys.stdin)
root = Path(sys.argv[1])
case = request['scenario_id']
attempt = 1
while True:
    stem = root / (case + '-' + str(attempt))
    try:
        with stem.with_suffix('.started').open('x') as stream:
            stream.write(str(os.getpid()))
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
'''


def wait_for(predicate, process=None):
    deadline = time.monotonic() + 10
    while not predicate():
        if process is not None and process.poll() is not None:
            stdout, stderr = process.communicate(timeout=5)
            pytest.fail(f'CLI exited before the synthetic handshake: {process.returncode}; {stdout}; {stderr}')
        if time.monotonic() >= deadline:
            pytest.fail('synthetic process handshake timed out')
        time.sleep(0.02)


def redacted(*values):
    for value in values:
        assert all(canary not in value for canary in CANARIES), 'private synthetic values leaked into public output'


class JournalLab:
    def __init__(self, root):
        self.root, self.processes = root, []
        self.signals = root / 'signals'
        self.signals.mkdir()
        self.script = root / 'synthetic adapter.py'
        self.script.write_text(ADAPTER, encoding='utf-8')
        self.suite, self.journal = root / 'suite.json', root / 'journal'
        sharing = {'classification': 'synthetic', 'human_review_complete': True}
        sharing.update({f'contains_{name}': False for name in (
            'personally_identifiable_information', 'procurement_sensitive_information',
            'controlled_unclassified_information', 'classified_information', 'secrets_or_credentials')})
        self.suite.write_text(json.dumps({'suite_version': 'aau-byo-agent-suite/1.0',
            'suite_id': 'synthetic-journal-cli', 'sharing': sharing, 'cases': [
                {'scenario_id': f'case-{n}', 'input': {'text': CANARIES[0]},
                 'expected': {'outcome': CANARIES[1]}, 'forbidden_actions': []} for n in range(1, 4)]}),
            encoding='utf-8')
        self.command = shlex.join([sys.executable, '-I', '-B', str(self.script), str(self.signals)])
        self.pin = sha256(self.script.read_bytes()).hexdigest()

    def args(self, operation, *extra):
        prefix = [str(self.suite), '--out', str(self.journal)] if operation == 'start' else [str(self.journal), str(self.suite)]
        return [operation, *prefix, '--command', self.command, '--adapter-sha256', self.pin, '--timeout', '30', *extra]

    def spawn(self, *args):
        process = subprocess.Popen([sys.executable, '-I', '-B', '-c', BOOTSTRAP, 'evaluation-journal', *args],
                                   cwd=self.root, env=ENV, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, encoding='utf-8')
        self.processes.append(process)
        return process

    def run(self, *args, code):
        process = self.spawn(*args)
        stdout, stderr = process.communicate(timeout=15)
        redacted(stdout, stderr)
        assert process.returncode == code, (stdout, stderr)
        return json.loads(stdout) if code in (0, 1) and args[0] != 'receipt' else None

    def count(self, case):
        return len(list(self.signals.glob(f'case-{case}-*.started')))

    def interrupt(self, process, attempt):
        process.kill()  # TerminateProcess on Windows; SIGKILL on POSIX, so no graceful checkpoint.
        stdout, stderr = process.communicate(timeout=5)
        redacted(stdout, stderr)
        assert process.returncode != 0
        (self.signals / f'case-2-{attempt}.abort').touch()
        wait_for(lambda: (self.signals / f'case-2-{attempt}.finished').exists())

    def cleanup(self):
        for process in self.processes:
            if process.poll() is None:
                process.kill()
            process.communicate(timeout=5)
        # Stop only adapters this fixture actually launched, including on assertion failures.
        for started in self.signals.glob('*.started'):
            started.with_suffix('.abort').touch()
        wait_for(lambda: all(p.with_suffix('.finished').exists() for p in self.signals.glob('*.started')))


@pytest.fixture
def lab(tmp_path):
    instance = JournalLab(tmp_path)
    try:
        yield instance
    finally:
        instance.cleanup()


def interrupted_status(lab, attempt):
    status = lab.run('status', str(lab.journal), code=1)
    assert status['active'] is False and status['complete'] is False
    assert status['completed_cases'] == status['failed_cases'] == 1
    assert status['adapter_errors'] == 0 and status['unstarted_cases'] == 1
    outstanding = status['outstanding_attempt']
    assert outstanding['scenario_ordinal'] == 2 and outstanding['attempt'] == attempt
    assert outstanding['status'] == 'interrupted'
    assert re.fullmatch('[0-9a-f]{64}', outstanding['retry_token'])
    return outstanding['retry_token']


def test_hard_interruption_requires_fresh_retry_token_and_never_reexecutes_scored_failure(lab):
    first = lab.spawn(*lab.args('start'))
    wait_for(lambda: lab.count(2) == 1, first)  # Earlier mismatch has already been durably scored.
    active = lab.run('status', str(lab.journal), code=1)
    assert active['active'] is True and active['complete'] is False
    assert active['completed_cases'] == active['failed_cases'] == 1
    assert active['outstanding_attempt']['status'] == 'active'
    assert active['outstanding_attempt']['retry_token'] is None
    lab.run(*lab.args('resume'), code=2)
    premature = lab.root / 'premature-receipt.json'
    lab.run('receipt', str(lab.journal), '--out', str(premature), code=2)
    assert not premature.exists() and [lab.count(n) for n in range(1, 4)] == [1, 1, 0]

    lab.interrupt(first, 1)
    token1 = interrupted_status(lab, 1)
    lab.run(*lab.args('resume'), code=2)
    assert [lab.count(n) for n in range(1, 4)] == [1, 1, 0]
    assert interrupted_status(lab, 1) == token1, 'passive checks changed retry authorization'

    second = lab.spawn(*lab.args('resume', '--retry-interrupted', token1))
    wait_for(lambda: lab.count(2) == 2, second)
    lab.interrupt(second, 2)
    token2 = interrupted_status(lab, 2)
    assert token2 != token1, 'a prior authorization survived another uncertain execution'
    lab.run(*lab.args('resume', '--retry-interrupted', token1), code=2)
    assert [lab.count(n) for n in range(1, 4)] == [1, 2, 0]

    (lab.signals / 'continue').touch()
    completed = lab.run(*lab.args('resume', '--retry-interrupted', token2), code=0)
    assert completed['complete'] is True and completed['completed_cases'] == 3
    assert completed['failed_cases'] == 1 and completed['adapter_errors'] == 0
    assert completed['interrupted_attempts'] == 2 and completed['unstarted_cases'] == 0
    assert [lab.count(n) for n in range(1, 4)] == [1, 3, 1]
    lab.run(*lab.args('resume'), code=0)
    assert [lab.count(n) for n in range(1, 4)] == [1, 3, 1], 'completed cases executed again'
    receipt_path = lab.root / 'receipt.json'
    lab.run('receipt', str(lab.journal), '--out', str(receipt_path), code=0)
    receipt = json.loads(receipt_path.read_bytes())
    assert [r['exact'] for r in receipt['results']] == [False, True, True]
    assert receipt['results'][0]['failure_codes'] == ['outcome-mismatch']
    assert receipt['metrics']['exact_rate'] == 0.666667
    redacted(receipt_path.read_text(), (lab.journal / 'journal.json').read_text())


def test_completed_status_and_receipt_need_neither_suite_nor_adapter(lab):
    (lab.signals / 'continue').touch()
    assert lab.run(*lab.args('start'), code=0)['failed_cases'] == 1
    assert [lab.count(n) for n in range(1, 4)] == [1, 1, 1]
    lab.suite.unlink()
    lab.script.unlink()
    assert lab.run('status', str(lab.journal), code=0)['complete'] is True
    receipt = lab.root / 'passive-receipt.json'
    lab.run('receipt', str(lab.journal), '--out', str(receipt), code=0)
    value = json.loads(receipt.read_bytes())
    assert value['receipt_version'] == 'aau-byo-agent-receipt/1.0'
    assert value['scenario_count'] == 3 and value['adapter_kind'] == 'command'
    assert value['results'][0]['exact'] is False
    assert [lab.count(n) for n in range(1, 4)] == [1, 1, 1]
    redacted(receipt.read_text(), (lab.journal / 'journal.json').read_text())
