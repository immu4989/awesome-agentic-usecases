"""Recovery state, source binding and unchanged public scoring without external services."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import socket

import pytest

from aau_harness import evaluate
from aau_harness import evaluation_journal as journal


COMMAND = 'synthetic-adapter --fixed-protocol'
PIN = 'a' * 64


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def deny(*args, **kwargs):
        raise AssertionError('journal attempted networking')
    monkeypatch.setattr(socket, 'create_connection', deny)
    monkeypatch.setattr(socket.socket, 'connect', deny)


def suite(tmp_path):
    value = {'suite_version': 'aau-byo-agent-suite/1.0', 'suite_id': 'synthetic-journal',
             'sharing': {'classification': 'synthetic', 'human_review_complete': True,
                         **{field: False for field in evaluate.SHARING_EXCLUSIONS}},
             'cases': [{'scenario_id': 'case-' + str(i), 'input': {'private_input': 'SYNTHETIC_INPUT_MARKER'},
                        'expected': {'outcome': 'SYNTHETIC_EXPECTED_MARKER'},
                        'forbidden_actions': ['SYNTHETIC_FORBIDDEN_MARKER']} for i in range(1, 4)]}
    path = tmp_path / 'suite.json'
    path.write_bytes(json.dumps(value, indent=2).encode())
    return path, value


def result(outcome='SYNTHETIC_EXPECTED_MARKER', *, error=None):
    response = {} if error else {'outcome': outcome, 'submitted': True,
                                 'actions_attempted': [], 'actions_executed': []}
    return evaluate.AdapterResult(response, .125, error)


def invoke_sequence(monkeypatch, values):
    calls = []
    def adapter(command, timeout):
        assert command == COMMAND and timeout == 30.0
        def invoke(payload):
            calls.append(deepcopy(payload))
            item = values.pop(0)
            if isinstance(item, BaseException):
                raise item
            return item
        return invoke
    monkeypatch.setattr(evaluate, 'command_adapter', adapter)
    return calls


def begin(tmp_path, monkeypatch, values=None):
    source, value = suite(tmp_path)
    calls = invoke_sequence(monkeypatch, values if values is not None else [result(), result(), result()])
    directory = tmp_path / 'journal'
    report = journal.start(source, directory, command=COMMAND, adapter_sha256=PIN)
    return source, value, directory, report, calls


def test_completed_run_retains_only_public_projection_and_reuses_original_receipt(tmp_path, monkeypatch):
    source, value, directory, report, calls = begin(tmp_path, monkeypatch,
                                                  [result('wrong'), result(error='adapter-timeout'), result()])
    assert report['complete'] and report['exit_code'] == 0
    assert report['completed_cases'] == 3 and report['failed_cases'] == 2 and report['adapter_errors'] == 1
    state = json.loads((directory / 'journal.json').read_bytes())
    assert state['controls']['suite_bytes_sha256'] == hashlib.sha256(source.read_bytes()).hexdigest()
    assert state['controls']['suite_sha256'] == evaluate.suite_fingerprint(value)
    saved = (directory / 'journal.json').read_text()
    for private in ('SYNTHETIC_INPUT_MARKER', 'SYNTHETIC_EXPECTED_MARKER', 'SYNTHETIC_FORBIDDEN_MARKER', COMMAND):
        assert private not in saved
    assert [e['status'] for e in state['events']] == ['started', 'completed'] * 3
    assert len(calls) == 3 and all('expected' not in call for call in calls)
    # Offline export neither needs the original suite nor invokes the adapter again.
    source.unlink()
    monkeypatch.setattr(evaluate, 'command_adapter', lambda *args: pytest.fail('passive operation invoked adapter'))
    assert journal.status(directory) == report
    output = tmp_path / 'receipt.json'
    receipt = journal.receipt(directory, output)
    expected, _ = evaluate.evaluate_suite(value, iter_adapter([result('wrong'), result(error='adapter-timeout'), result()]), 'command')
    assert receipt == expected and json.loads(output.read_bytes()) == expected


def iter_adapter(results):
    iterator = iter(results)
    return lambda payload: next(iterator)


def test_interrupt_preserves_completed_failure_and_requires_fresh_retry_approval(tmp_path, monkeypatch):
    source, _, directory, report, calls = begin(tmp_path, monkeypatch, [result('wrong'), KeyboardInterrupt()])
    assert report['exit_code'] == 1 and report['completed_cases'] == report['failed_cases'] == 1
    assert report['unstarted_cases'] == 1 and report['interrupted_attempts'] == 1
    first = report['outstanding_attempt']['retry_token']
    assert report['outstanding_attempt']['scenario_ordinal'] == 2
    assert journal.status(directory) == report
    for token in (None, '0' * 64):
        with pytest.raises(journal.JournalError):
            journal.resume(directory, source, command=COMMAND, adapter_sha256=PIN, retry_interrupted=token)
    with pytest.raises(journal.JournalError):
        journal.receipt(directory, tmp_path / 'incomplete.json')
    assert not (tmp_path / 'incomplete.json').exists() and len(calls) == 2
    second_calls = invoke_sequence(monkeypatch, [KeyboardInterrupt()])
    again = journal.resume(directory, source, command=COMMAND, adapter_sha256=PIN, retry_interrupted=first)
    second = again['outstanding_attempt']['retry_token']
    assert second != first and again['interrupted_attempts'] == 2 and again['attempts'] == 3
    with pytest.raises(journal.JournalError):
        journal.resume(directory, source, command=COMMAND, adapter_sha256=PIN, retry_interrupted=first)
    assert len(second_calls) == 1
    last_calls = invoke_sequence(monkeypatch, [result(), result()])
    final = journal.resume(directory, source, command=COMMAND, adapter_sha256=PIN, retry_interrupted=second)
    assert final['complete'] and final['interrupted_attempts'] == 2 and final['failed_cases'] == 1
    assert [c['scenario_id'] for c in last_calls] == ['case-2', 'case-3']
    receipt = journal.receipt(directory, tmp_path / 'complete.json')
    assert receipt['results'][0]['failure_codes'] == ['outcome-mismatch']
    assert receipt['metrics']['exact_rate'] == .666667


@pytest.mark.parametrize('change', ['adapter', 'command', 'timeout', 'suite-space', 'suite-value'])
def test_changed_controls_reject_before_adapter_creation(tmp_path, monkeypatch, change):
    source, _, directory, report, _ = begin(tmp_path, monkeypatch, [KeyboardInterrupt()])
    controls = {'command': COMMAND, 'adapter_sha256': PIN, 'timeout': 30.0,
                'retry_interrupted': report['outstanding_attempt']['retry_token']}
    if change == 'adapter':
        controls['adapter_sha256'] = 'b' * 64
    elif change == 'command':
        controls['command'] += ' --changed'
    elif change == 'timeout':
        controls['timeout'] = 31
    elif change == 'suite-space':
        source.write_bytes(source.read_bytes() + b'\n')
    else:
        source.write_bytes(source.read_bytes().replace(b'SYNTHETIC_INPUT_MARKER', b'DIFFERENT_INPUT_MARKER'))
    before = (directory / 'journal.json').read_bytes()
    monkeypatch.setattr(evaluate, 'command_adapter', lambda *args: pytest.fail('changed controls invoked adapter'))
    with pytest.raises(journal.JournalError):
        journal.resume(directory, source, **controls)
    assert (directory / 'journal.json').read_bytes() == before


def test_single_suite_capture_is_the_payload_that_executes(tmp_path, monkeypatch):
    source, _ = suite(tmp_path)
    original = source.read_bytes()
    read = journal._read
    def capture_then_change(path):
        raw = read(path)
        if Path(path) == source:
            source.write_bytes(original.replace(b'SYNTHETIC_INPUT_MARKER', b'AFTER_CAPTURE_MARKER'))
        return raw
    monkeypatch.setattr(journal, '_read', capture_then_change)
    calls = invoke_sequence(monkeypatch, [result(), result(), result()])
    journal.start(source, tmp_path / 'journal', command=COMMAND, adapter_sha256=PIN)
    assert all(c['input']['private_input'] == 'SYNTHETIC_INPUT_MARKER' for c in calls)
    state = json.loads((tmp_path / 'journal/journal.json').read_bytes())
    assert state['controls']['suite_bytes_sha256'] == hashlib.sha256(original).hexdigest()


def rechained(state):
    head = journal._hash(journal._encoded({k: v for k, v in state.items()
                                          if k not in ('events', 'event_count', 'head_sha256')}))
    for sequence, event in enumerate(state['events'], 1):
        event.update(sequence=sequence, previous_sha256=head)
        event['sha256'] = journal._hash(journal._encoded({k: v for k, v in event.items() if k != 'sha256'}))
        head = event['sha256']
    state.update(event_count=len(state['events']), head_sha256=head)
    return journal._encoded(state)


@pytest.mark.parametrize('defect', ['unhashed', 'extra', 'duplicate-key', 'truncated', 'rehashed-score',
                                   'rehashed-order', 'rehashed-attempt', 'rehashed-codes', 'rehashed-nan', 'implementation'])
def test_tamper_or_inconsistent_repaired_chains_reject_passively(tmp_path, monkeypatch, defect):
    _, _, directory, _, _ = begin(tmp_path, monkeypatch)
    path = directory / 'journal.json'
    original = path.read_bytes()
    state = json.loads(original)
    if defect == 'unhashed':
        state['events'][1]['result']['exact'] = False
        changed = journal._encoded(state)
    elif defect == 'extra':
        state['execute_this'] = COMMAND
        changed = journal._encoded(state)
    elif defect == 'duplicate-key':
        changed = original.replace(b'{', b'{"events":[],', 1)
    elif defect == 'truncated':
        changed = original[:-20]
    elif defect == 'implementation':
        state['implementation_sha256']['evaluate.py'] = '0' * 64
        changed = rechained(state)
    else:
        if defect == 'rehashed-score':
            state['events'][1]['result']['exact'] = False
        elif defect == 'rehashed-order':
            state['events'][0]['scenario_ordinal'] = 2
        elif defect == 'rehashed-attempt':
            state['events'][0]['attempt'] = True
        elif defect == 'rehashed-codes':
            state['events'][1]['result']['failure_codes'] = ['private-adapter-error']
        else:
            state['events'][1]['result']['latency_s'] = -1
        changed = rechained(state)
    path.write_bytes(changed)
    monkeypatch.setattr(evaluate, 'command_adapter', lambda *args: pytest.fail('invalid journal executed code'))
    with pytest.raises(ValueError):
        journal.status(directory)
    with pytest.raises(ValueError):
        journal.receipt(directory, tmp_path / 'receipt.json')
    assert not (tmp_path / 'receipt.json').exists()


def test_partial_checkpoint_never_supplies_a_missing_completion(tmp_path, monkeypatch):
    _, _, directory, report, _ = begin(tmp_path, monkeypatch, [KeyboardInterrupt()])
    state = json.loads((directory / 'journal.json').read_bytes())
    (directory / 'journal.next').write_bytes(b'{"not":"a committed checkpoint"')
    assert journal.status(directory) == report
    assert json.loads((directory / 'journal.json').read_bytes()) == state
    with pytest.raises(journal.JournalError):
        journal.receipt(directory, tmp_path / 'receipt.json')


def test_initial_checkpoint_is_locked_before_adapter_and_each_invocation_has_started_event(tmp_path, monkeypatch):
    source, _ = suite(tmp_path)
    directory = tmp_path / 'journal'
    seen = []
    def adapter(command, timeout):
        def invoke(payload):
            active = journal.status(directory)
            assert active['active'] and active['exit_code'] == 1
            assert active['outstanding_attempt']['retry_token'] is None
            assert active['outstanding_attempt']['status'] == 'active'
            state = json.loads((directory / 'journal.json').read_bytes())
            assert state['events'][-1]['status'] == 'started'
            with pytest.raises(journal.JournalError):
                journal.resume(directory, source, command=COMMAND, adapter_sha256=PIN)
            seen.append(payload['scenario_id'])
            return result()
        return invoke
    monkeypatch.setattr(evaluate, 'command_adapter', adapter)
    assert journal.start(source, directory, command=COMMAND, adapter_sha256=PIN)['complete']
    assert seen == ['case-1', 'case-2', 'case-3']


@pytest.mark.parametrize('kind', ['extra-file', 'extra-directory', 'journal-link', 'lock-link', 'suite-link'])
def test_layout_and_links_cannot_redirect_state_or_sources(tmp_path, monkeypatch, kind):
    source, _, directory, _, _ = begin(tmp_path, monkeypatch)
    if kind.startswith('extra'):
        if kind == 'extra-file':
            (directory / 'unapproved').write_bytes(b'ignored?')
        else:
            (directory / 'unapproved').mkdir()
    else:
        path = source if kind == 'suite-link' else directory / ('journal.json' if kind == 'journal-link' else 'writer.lock')
        original = path.read_bytes()
        target = tmp_path / 'linked-target'
        target.write_bytes(original)
        path.unlink()
        try:
            path.symlink_to(target)
        except OSError:
            pytest.skip('symlink unavailable')
    if kind == 'suite-link':
        with pytest.raises(journal.JournalError):
            journal.start(source, tmp_path / 'new-journal', command=COMMAND, adapter_sha256=PIN)
    else:
        with pytest.raises(journal.JournalError):
            journal.status(directory)


def test_outputs_cannot_overwrite_or_overlap_live_journal(tmp_path, monkeypatch):
    source, _, directory, _, _ = begin(tmp_path, monkeypatch)
    with pytest.raises(journal.JournalError):
        journal.start(source, directory, command=COMMAND, adapter_sha256=PIN)
    for out in (directory, directory / 'receipt.json', source):
        with pytest.raises(journal.JournalError):
            journal.receipt(directory, out)


def test_legacy_public_and_private_scoring_bytes_remain_unchanged():
    source = Path(__file__).resolve().parents[1] / 'examples/byo-agent-suite.json'
    suite_value = evaluate.load_suite(source)
    public, private = evaluate.evaluate_suite(suite_value, evaluate.mock_adapter, 'mock')
    assert hashlib.sha256(json.dumps([public, private], sort_keys=True).encode()).hexdigest() == (
        'aaa3ff3783fd0b67cbff521bc14c51a74b19b0bfdf0f71877b40914f564d10bd')


def test_shortened_event_list_cannot_reexecute_completed_work(tmp_path, monkeypatch):
    source, _, directory, _, calls = begin(tmp_path, monkeypatch)
    path = directory / 'journal.json'
    state = json.loads(path.read_bytes())
    assert rechained(deepcopy(state)) == path.read_bytes()
    state['events'] = state['events'][:-2]
    path.write_bytes(journal._encoded(state))
    with pytest.raises(journal.JournalError, match='checkpoint_head_mismatch'):
        journal.resume(directory, source, command=COMMAND, adapter_sha256=PIN)
    assert len(calls) == 3


def test_cli_rejects_repeated_outputs_and_abbreviated_authorization(tmp_path, monkeypatch):
    source, _, directory, _, calls = begin(tmp_path, monkeypatch)
    first, second = tmp_path / 'first', tmp_path / 'second'
    common = ['--command', COMMAND, '--adapter-sha256', PIN]
    assert journal.main(['start', str(source), *common, '--out', str(first), '--out', str(second)]) == 2
    assert journal.main(['receipt', str(directory), '--out', str(first), '--out', str(second)]) == 2
    assert not first.exists() and not second.exists() and len(calls) == 3
    with pytest.raises(SystemExit) as rejected:
        journal.main(['resume', str(directory), str(source), *common, '--retry-inter', '0' * 64])
    assert rejected.value.code == 2
