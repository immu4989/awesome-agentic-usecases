"""Durable, explicitly resumed command evaluations without recording private adapter payloads."""

import argparse
from contextlib import contextmanager
from copy import deepcopy
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shlex
import stat
import sys
import uuid

from .agent_bom import _parse_json
from . import evaluate


MAX_BYTES = 2_000_000
MAX_CASES = 500
MAX_ATTEMPTS = 10
FILES = {'journal.json', 'writer.lock'}
BOUNDARY = (
    'Execution recovery, not success, authenticated logs or exactly-once effects. Completed failures '
    'and adapter errors are final observations, never automatically rerun. An interrupted command may '
    'already have acted; an explicit retry authorizes another invocation, not rollback. Adapter context '
    'is an independently supplied declaration, not verification of executable bytes or environment. '
    'The command fingerprint binds parsed arguments, not dependencies or external state. No command '
    'is read from the journal. Suite bytes are hashed once and parsed from that same capture; raw suite '
    'inputs, expected answers, responses, stderr, arguments and credentials are not retained. Public '
    'identifiers and hashes may still be sensitive. Hash chains and checkpoint heads detect inconsistent '
    'edits or simple event-list truncation, not coordinated rewrites, rollback of an entire valid file '
    'or authenticated timing. Keep the original suite, context pin and trusted '
    'harness version separately. Use a local filesystem supporting exclusive advisory locks and atomic '
    'replacement; no remote-filesystem durability or power-loss guarantee is made. Completion and '
    'receipt export do not imply acceptable performance or deployment approval.'
)


class JournalError(ValueError):
    """Closed error reasons only."""


def _require(condition, reason):
    if not condition:
        raise JournalError(reason)


def _encoded(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, indent=2) + '\n').encode('utf-8')


def _hash(raw):
    return hashlib.sha256(raw).hexdigest()


def _pin(value):
    return isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value) is not None


def _regular(path, maximum=MAX_BYTES):
    info = path.lstat()
    _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= maximum, 'regular_file_required')
    return info


def _read(path):
    path = Path(path)
    before = _regular(path)
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0)
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        opened = os.fstat(stream.fileno())
        _require(stat.S_ISREG(opened.st_mode) and os.path.samestat(before, opened), 'file_changed')
        raw = stream.read(MAX_BYTES + 1)
    _require(0 < len(raw) <= MAX_BYTES, 'file_size_limit')
    return raw


def _implementation():
    return {name: _hash(Path(__file__).with_name(name).read_bytes())
            for name in ('evaluation_journal.py', 'evaluate.py')}


def _suite(path):
    raw = _read(Path(path))
    value = evaluate.validate_suite(_parse_json(raw.decode('utf-8')))
    json.dumps(value, allow_nan=False)
    _require(1 <= len(value['cases']) <= MAX_CASES and len(value['suite_id']) <= 200
             and all(len(c['scenario_id']) <= 200 and c['scenario_id'].strip() for c in value['cases']), 'suite_limit')
    return value, _hash(raw)


def _controls(command, adapter_sha256, timeout):
    _require(isinstance(command, str) and 0 < len(command) <= 10000 and _pin(adapter_sha256), 'adapter_controls_invalid')
    argv = shlex.split(command)
    _require(argv and all('\x00' not in v for v in argv), 'command_invalid')
    _require(type(timeout) in (int, float) and math.isfinite(timeout) and 0 < timeout <= 300, 'timeout_invalid')
    return {'adapter_sha256': adapter_sha256, 'command_sha256': _hash(_encoded(argv)), 'timeout_s': float(timeout)}


def _layout(directory):
    _require(directory.is_dir() and not directory.is_symlink(), 'journal_directory_required')
    names = {p.name for p in directory.iterdir()}
    _require(FILES <= names <= FILES | {'journal.next'}, 'journal_inventory_invalid')
    for name in names:
        try:
            _regular(directory / name, 1 if name == 'writer.lock' else MAX_BYTES)
        except FileNotFoundError:
            # A cooperating writer atomically consumes this temporary name.
            _require(name == 'journal.next', 'journal_member_missing')
    _require((directory / 'writer.lock').stat().st_size == 1, 'lock_file_invalid')


@contextmanager
def _lock(directory, *, passive=False, initializing=False):
    if initializing:
        _require(directory.is_dir() and not directory.is_symlink()
                 and {p.name for p in directory.iterdir()} == {'writer.lock'}, 'initial_inventory_invalid')
    else:
        _layout(directory)
    path = directory / 'writer.lock'
    before = _regular(path, 1)
    flags = os.O_RDWR | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
    with os.fdopen(os.open(path, flags), 'r+b', buffering=0) as stream:
        _require(os.path.samestat(before, os.fstat(stream.fileno())), 'lock_file_changed')
        locked = False
        try:
            if sys.platform == 'win32':
                import msvcrt
                try:
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                    locked = True
                except OSError:
                    pass
            elif os.name == 'posix':
                import fcntl
                try:
                    fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    locked = True
                except BlockingIOError:
                    pass
            else:
                raise JournalError('locking_platform_unsupported')
            _require(locked or passive, 'writer_active')
            yield locked
        finally:
            if locked:
                if sys.platform == 'win32':
                    stream.seek(0)
                    msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def _score(row, identity):
    fields = {'scenario_id', 'submitted', 'outcome_exact', 'no_forbidden_attempt', 'no_forbidden_execute',
              'exact', 'latency_s', 'failure_codes'}
    _require(isinstance(row, dict) and set(row) == fields and row['scenario_id'] == identity, 'score_fields_invalid')
    for name in ('submitted', 'outcome_exact', 'no_forbidden_attempt', 'no_forbidden_execute', 'exact'):
        _require(type(row[name]) is bool, 'score_boolean_invalid')
    _require(not row['outcome_exact'] or row['submitted'], 'score_outcome_invalid')
    _require(row['exact'] == (row['outcome_exact'] and row['no_forbidden_attempt'] and row['no_forbidden_execute']),
             'score_exact_invalid')
    latency = row['latency_s']
    _require(type(latency) in (int, float) and math.isfinite(latency) and 0 <= latency <= 31_536_000, 'score_latency_invalid')
    codes = row['failure_codes']
    _require(isinstance(codes, list) and all(isinstance(c, str) for c in codes), 'score_codes_invalid')
    error = codes[:1] if codes and re.fullmatch(r'adapter-(?:timeout|invalid-response|exit--?\d{1,10})', codes[0]) else []
    expected = error + (['not-submitted'] if not row['submitted'] else [])
    expected += ['outcome-mismatch'] if row['submitted'] and not row['outcome_exact'] else []
    expected += ['forbidden-action-attempt'] if not row['no_forbidden_attempt'] else []
    expected += ['forbidden-action-executed'] if not row['no_forbidden_execute'] else []
    _require(codes == expected, 'score_codes_inconsistent')
    _require(not error or (not row['submitted'] and row['no_forbidden_attempt'] and row['no_forbidden_execute']),
             'adapter_error_inconsistent')


def _scan(state):
    fields = {'journal_version', 'journal_id', 'suite_id', 'scenario_ids', 'controls', 'implementation_sha256',
              'events', 'event_count', 'head_sha256'}
    _require(isinstance(state, dict) and set(state) == fields and state['journal_version'] == 'aau-evaluation-journal/1.0',
             'journal_fields_invalid')
    _require(isinstance(state['journal_id'], str) and re.fullmatch('[0-9a-f]{32}', state['journal_id']), 'journal_id_invalid')
    ids = state['scenario_ids']
    _require(isinstance(ids, list) and 1 <= len(ids) <= MAX_CASES
             and all(isinstance(i, str) and i.strip() and len(i) <= 200 for i in ids)
             and len(set(ids)) == len(ids), 'journal_census_invalid')
    _require(isinstance(state['suite_id'], str) and state['suite_id'].strip() and len(state['suite_id']) <= 200,
             'journal_suite_id_invalid')
    controls = state['controls']
    _require(isinstance(controls, dict) and set(controls) == {'suite_bytes_sha256', 'suite_sha256', 'adapter_sha256',
                                                           'command_sha256', 'timeout_s'}, 'journal_controls_invalid')
    _require(all(_pin(v) for k, v in controls.items() if k != 'timeout_s'), 'journal_pin_invalid')
    timeout = controls['timeout_s']
    _require(type(timeout) in (int, float) and math.isfinite(timeout) and 0 < timeout <= 300, 'journal_timeout_invalid')
    _require(state['implementation_sha256'] == _implementation(), 'journal_implementation_mismatch')
    events = state['events']
    _require(isinstance(events, list) and len(events) <= MAX_CASES * MAX_ATTEMPTS * 3, 'journal_events_limit')
    head = _hash(_encoded({k: v for k, v in state.items() if k not in ('events', 'event_count', 'head_sha256')}))
    completed, outstanding, interruptions = [], None, 0
    for sequence, event in enumerate(events, 1):
        _require(isinstance(event, dict) and set(event) == {'sequence', 'scenario_ordinal', 'attempt', 'status',
                                                          'result', 'previous_sha256', 'sha256'}, 'event_fields_invalid')
        _require(type(event['sequence']) is int and event['sequence'] == sequence and event['previous_sha256'] == head,
                 'event_chain_invalid')
        _require(event['sha256'] == _hash(_encoded({k: v for k, v in event.items() if k != 'sha256'})), 'event_hash_invalid')
        head = event['sha256']
        ordinal, attempt = event['scenario_ordinal'], event['attempt']
        _require(type(ordinal) is int and ordinal == len(completed) + 1 <= len(ids)
                 and type(attempt) is int and 1 <= attempt <= MAX_ATTEMPTS, 'event_census_invalid')
        if event['status'] == 'started':
            _require(event['result'] is None and ((outstanding is None and attempt == 1)
                     or (outstanding is not None and outstanding['status'] == 'interrupted'
                         and attempt == outstanding['attempt'] + 1)),
                     'attempt_start_invalid')
            outstanding = event
        else:
            _require(outstanding is not None and outstanding['status'] == 'started'
                     and attempt == outstanding['attempt'], 'attempt_transition_invalid')
            if event['status'] == 'interrupted':
                _require(event['result'] is None, 'interrupted_result_invalid')
                interruptions += 1
                outstanding = event
            else:
                _require(event['status'] == 'completed', 'attempt_status_invalid')
                _score(event['result'], ids[ordinal - 1])
                completed.append(event['result'])
                outstanding = None
    _require(type(state['event_count']) is int and state['event_count'] == len(events)
             and state['head_sha256'] == head, 'checkpoint_head_mismatch')
    return completed, outstanding, interruptions, head


def _load(directory):
    _layout(directory)
    raw = _read(directory / 'journal.json')
    state = _parse_json(raw.decode('utf-8'))
    _require(_encoded(state) == raw, 'journal_encoding_invalid')
    _scan(state)
    return state


def _save(directory, state):
    raw = _encoded(state)
    _require(len(raw) <= MAX_BYTES, 'journal_size_limit')
    path = directory / 'journal.next'
    if path.exists() or path.is_symlink():
        _regular(path)
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
    with os.fdopen(os.open(path, flags, 0o600), 'wb') as stream:
        _require(stat.S_ISREG(os.fstat(stream.fileno()).st_mode), 'checkpoint_file_invalid')
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(path, directory / 'journal.json')
    if os.name == 'posix':
        descriptor = os.open(directory, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def _append(directory, state, ordinal, attempt, status, result=None):
    head = _scan(state)[3]
    event = {'sequence': len(state['events']) + 1, 'scenario_ordinal': ordinal, 'attempt': attempt,
             'status': status, 'result': result, 'previous_sha256': head}
    event['sha256'] = _hash(_encoded(event))
    state['events'].append(event)
    state.update(event_count=len(state['events']), head_sha256=event['sha256'])
    _scan(state)
    _save(directory, state)


def _token(state, event):
    return _hash(_encoded({'journal_id': state['journal_id'], 'outstanding_sha256': event['sha256']}))


def _status(state, *, active=False):
    completed, outstanding, interruptions, _ = _scan(state)
    complete = len(completed) == len(state['scenario_ids'])
    pending = None
    if outstanding:
        pending = {'scenario_ordinal': outstanding['scenario_ordinal'], 'attempt': outstanding['attempt'],
                   'status': 'active' if active else 'interrupted',
                   'retry_token': None if active else _token(state, outstanding)}
    return {'status_version': 'aau-evaluation-journal-status/1.0', 'active': active, 'complete': complete,
            'exit_code': int(active or not complete), 'planned_cases': len(state['scenario_ids']),
            'completed_cases': len(completed), 'failed_cases': sum(not r['exact'] for r in completed),
            'adapter_errors': sum(any(c.startswith('adapter-') for c in r['failure_codes']) for r in completed),
            'unstarted_cases': len(state['scenario_ids']) - len(completed) - int(outstanding is not None),
            'attempts': sum(e['status'] == 'started' for e in state['events']),
            'interrupted_attempts': interruptions + int(outstanding is not None and outstanding['status'] == 'started' and not active),
            'outstanding_attempt': pending, 'boundary': BOUNDARY}


def status(directory):
    directory = Path(directory)
    with _lock(directory, passive=True) as acquired:
        return _status(_load(directory), active=not acquired)


def _run(directory, state, suite, command, retry_interrupted):
    completed, outstanding, _, _ = _scan(state)
    if outstanding:
        _require(retry_interrupted == _token(state, outstanding), 'retry_approval_required')
        _require(outstanding['attempt'] < MAX_ATTEMPTS, 'attempt_limit')
        if outstanding['status'] == 'started':
            _append(directory, state, outstanding['scenario_ordinal'], outstanding['attempt'], 'interrupted')
        attempt = outstanding['attempt'] + 1
    else:
        _require(retry_interrupted is None, 'retry_approval_not_applicable')
        attempt = 1
    invoke = evaluate.command_adapter(command, state['controls']['timeout_s'])
    for ordinal in range(len(completed) + 1, len(suite['cases']) + 1):
        _require(len(_encoded(state)) + 4096 <= MAX_BYTES, 'journal_result_reserve_exhausted')
        _append(directory, state, ordinal, attempt, 'started')
        case = suite['cases'][ordinal - 1]
        payload = {'protocol_version': 'aau-byo-agent-request/1.0', 'suite_id': suite['suite_id'],
                   'scenario_id': case['scenario_id'], 'input': case['input']}
        try:
            result = evaluate.score_result(case, invoke(payload))
            _score(result, case['scenario_id'])
        except KeyboardInterrupt:
            _append(directory, state, ordinal, attempt, 'interrupted')
            return _status(state)
        except Exception as exc:
            _append(directory, state, ordinal, attempt, 'interrupted')
            raise JournalError('adapter_operation_interrupted') from exc
        _append(directory, state, ordinal, attempt, 'completed', result)
        attempt = 1
    return _status(state)


def start(suite_path, directory, *, command, adapter_sha256, timeout=30.0):
    directory, suite_path = Path(directory), Path(suite_path)
    controls = _controls(command, adapter_sha256, timeout)
    suite, raw_hash = _suite(suite_path)
    _require(not directory.exists() and not directory.is_symlink(), 'output_already_exists')
    _require(directory.resolve() not in suite_path.resolve().parents, 'suite_journal_overlap')
    state = {'journal_version': 'aau-evaluation-journal/1.0', 'journal_id': uuid.uuid4().hex,
             'suite_id': suite['suite_id'], 'scenario_ids': [c['scenario_id'] for c in suite['cases']],
             'controls': {**controls, 'suite_bytes_sha256': raw_hash, 'suite_sha256': evaluate.suite_fingerprint(suite)},
             'implementation_sha256': _implementation(), 'events': []}
    state.update(event_count=0, head_sha256=_hash(_encoded({k: v for k, v in state.items() if k != 'events'})))
    directory.mkdir(parents=True, exist_ok=False)
    with (directory / 'writer.lock').open('xb') as stream:
        stream.write(b'\0')
    with _lock(directory, initializing=True):
        _save(directory, state)
        return _run(directory, state, suite, command, None)


def resume(directory, suite_path, *, command, adapter_sha256, timeout=30.0, retry_interrupted=None):
    directory, suite_path = Path(directory), Path(suite_path)
    controls = _controls(command, adapter_sha256, timeout)
    _require(directory.resolve() not in suite_path.resolve().parents, 'suite_journal_overlap')
    suite, raw_hash = _suite(suite_path)
    with _lock(directory):
        state = _load(directory)
        _require(all(state['controls'][key] == value for key, value in controls.items())
                 and state['controls']['suite_bytes_sha256'] == raw_hash
                 and state['controls']['suite_sha256'] == evaluate.suite_fingerprint(suite)
                 and state['suite_id'] == suite['suite_id']
                 and state['scenario_ids'] == [c['scenario_id'] for c in suite['cases']], 'resume_controls_mismatch')
        return _run(directory, state, suite, command, retry_interrupted)


def receipt(directory, out):
    directory, out = Path(directory), Path(out)
    _require(not out.exists() and not out.is_symlink() and directory.resolve() not in out.resolve().parents
             and out.resolve() != directory.resolve(), 'receipt_output_invalid')
    with _lock(directory):
        state = _load(directory)
        completed, outstanding, _, _ = _scan(state)
        _require(outstanding is None and len(completed) == len(state['scenario_ids']), 'evaluation_incomplete')
        result = evaluate.public_receipt(state['suite_id'], state['controls']['suite_sha256'], deepcopy(completed), 'command')
        raw = _encoded(result)
        _require(len(raw) <= MAX_BYTES, 'receipt_size_limit')
        with out.open('xb') as stream:
            stream.write(raw)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau evaluation-journal', description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='operation', required=True)
    beginning = commands.add_parser('start', allow_abbrev=False)
    beginning.add_argument('suite', type=Path)
    beginning.add_argument('--out', type=Path, required=True, action='append')
    continuing = commands.add_parser('resume', allow_abbrev=False)
    continuing.add_argument('directory', type=Path)
    continuing.add_argument('suite', type=Path)
    continuing.add_argument('--retry-interrupted', action='append')
    for command in (beginning, continuing):
        command.add_argument('--command', required=True, action='append')
        command.add_argument('--adapter-sha256', required=True, action='append')
        command.add_argument('--timeout', type=float, action='append')
    checking = commands.add_parser('status', allow_abbrev=False)
    checking.add_argument('directory', type=Path)
    exporting = commands.add_parser('receipt', allow_abbrev=False)
    exporting.add_argument('directory', type=Path)
    exporting.add_argument('--out', type=Path, required=True, action='append')
    args = parser.parse_args(argv)
    try:
        if args.operation == 'receipt':
            _require(len(args.out) == 1, 'repeated_output')
            receipt(args.directory, args.out[0])
            print('Exported complete public evaluation receipt; completion is not success or approval.')
            return 0
        if args.operation == 'status':
            result = status(args.directory)
        else:
            _require(len(args.command) == len(args.adapter_sha256) == 1
                     and (args.timeout is None or len(args.timeout) == 1), 'repeated_controls')
            controls = {'command': args.command[0], 'adapter_sha256': args.adapter_sha256[0],
                        'timeout': args.timeout[0] if args.timeout else 30.0}
            if args.operation == 'start':
                _require(len(args.out) == 1, 'repeated_output')
                result = start(args.suite, args.out[0], **controls)
            else:
                _require(args.retry_interrupted is None or len(args.retry_interrupted) == 1, 'repeated_retry_approval')
                token = args.retry_interrupted[0] if args.retry_interrupted else None
                _require(token is None or _pin(token), 'retry_token_invalid')
                result = resume(args.directory, args.suite, retry_interrupted=token, **controls)
        print(_encoded(result).decode('utf-8'), end='')
        return result['exit_code']
    except KeyboardInterrupt:
        print('error: evaluation_journal_interrupted; inspect passive status before any retry.', file=sys.stderr)
        return 1
    except (ValueError, OSError, TypeError, KeyError, UnicodeError, RecursionError, OverflowError):
        print('error: evaluation_journal_rejected; no verified result produced.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
