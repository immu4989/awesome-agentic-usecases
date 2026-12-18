"""Bounded synthetic service state across SQLite, neutral JSON and JSONL stores.

Only the fixed local synthetic_ack action exists. This single-writer reference
backend is not a production transaction manager or an exactly-once guarantee.
"""

import copy
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat


SCENARIO_VERSION = 'aau-exit-scenario/1.0'
MAX_BYTES = 2_000_000
MAX_DATABASE_BYTES = 32_000_000
EXIT_FAULTS = {
    'export': ('none', 'drop_case', 'change_deadline', 'change_review', 'reorder_events', 'lose_receipt'),
    'restore': ('none', 'partial_restore', 'lying_success', 'readable_unusable'),
    'resume': ('none', 'duplicate_effect', 'no_op'),
}
CASE_FIELDS = {'case_id', 'status', 'requires_review', 'approved', 'deadline_s', 'channel', 'note',
               'events', 'pending_work', 'committed_receipts'}
WORK_FIELDS = {'work_id', 'idempotency_key', 'action', 'payload'}
RECEIPT_FIELDS = {'receipt_id', 'work_id', 'idempotency_key', 'intent_sha256'}
EFFECT_FIELDS = {'effect_id', 'case_id', 'work_id', 'idempotency_key', 'intent_sha256'}
SCHEMA = {
    'cases': ('CREATE TABLE cases (position INTEGER PRIMARY KEY, case_id TEXT UNIQUE NOT NULL, '
              'status TEXT NOT NULL, requires_review INTEGER NOT NULL, approved INTEGER NOT NULL, '
              'deadline_s INTEGER, channel TEXT NOT NULL, note TEXT)'),
    'events': ('CREATE TABLE events (case_id TEXT, position INTEGER, event_id TEXT, sequence INTEGER, kind TEXT, '
               'PRIMARY KEY(case_id, position))'),
    'work': ('CREATE TABLE work (case_id TEXT, position INTEGER, work_id TEXT UNIQUE, idempotency_key TEXT UNIQUE, '
             'action TEXT, payload TEXT, PRIMARY KEY(case_id, position))'),
    'receipts': ('CREATE TABLE receipts (case_id TEXT, position INTEGER, receipt_id TEXT UNIQUE, work_id TEXT UNIQUE, '
                 'idempotency_key TEXT UNIQUE, intent_sha256 TEXT, PRIMARY KEY(case_id, position))'),
    'effects': ('CREATE TABLE effects (position INTEGER PRIMARY KEY, effect_id TEXT UNIQUE, case_id TEXT, '
                'work_id TEXT, idempotency_key TEXT UNIQUE, intent_sha256 TEXT)'),
}
AUTO_INDEX_COUNTS = {'cases': 1, 'events': 1, 'work': 3, 'receipts': 4, 'effects': 2}


class ExitStorageError(ValueError):
    pass


def _fail(reason):
    raise ExitStorageError('exit_storage_' + reason)


def canonical(value):
    try:
        return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False,
                          allow_nan=False).encode('utf-8')
    except (TypeError, ValueError, RecursionError) as error:
        raise ExitStorageError('exit_storage_unserializable_json') from error


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def intent_digest(case_id, work):
    return digest(canonical({'case_id': case_id, **work}))


def _pairs(rows):
    out = {}
    for key, value in rows:
        if key in out:
            _fail('duplicate_json_key')
        out[key] = value
    return out


def _json(raw):
    try:
        value = json.loads(raw, object_pairs_hook=_pairs,
                           parse_constant=lambda _: _fail('nonfinite_json_number'),
                           parse_float=lambda _: _fail('noninteger_json_number'))
    except (UnicodeError, ValueError, RecursionError) as error:
        raise ExitStorageError('exit_storage_invalid_json') from error
    stack, count = [(value, 0)], 0
    while stack:
        current, depth = stack.pop()
        count += 1
        if count > 20_000 or depth > 16:
            _fail('json_structure_limit')
        if isinstance(current, dict):
            stack.extend((child, depth + 1) for child in current.values())
            stack.extend((key, depth + 1) for key in current)
        elif isinstance(current, list):
            stack.extend((child, depth + 1) for child in current)
        elif isinstance(current, str):
            try:
                current.encode('utf-8')
            except UnicodeError as error:
                raise ExitStorageError('exit_storage_invalid_unicode') from error
    return value


def _exact(value, fields):
    if not isinstance(value, dict) or set(value) != fields:
        _fail('object_fields_invalid')


def _id(value):
    return isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}', value) is not None


def _text(value, maximum):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= maximum


def _sha(value):
    return isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value) is not None


def _list(value, maximum):
    if not isinstance(value, list) or len(value) > maximum:
        _fail('collection_limit_or_type')


def validate_scenario(raw):
    if not isinstance(raw, bytes) or not 1 <= len(raw) <= MAX_BYTES:
        _fail('scenario_byte_limit_or_type')
    value = _json(raw)
    _exact(value, {'scenario_version', 'cases', 'effects'})
    if value['scenario_version'] != SCENARIO_VERSION:
        _fail('scenario_version_invalid')
    _list(value['cases'], 32)
    _list(value['effects'], 64)
    if not value['cases']:
        _fail('case_set_empty')
    case_ids, work_ids, work_keys = set(), set(), set()
    receipt_ids, receipt_keys, receipt_work_ids = set(), set(), set()
    work_by_key, receipt_by_key = {}, {}
    totals = {'events': 0, 'pending_work': 0, 'committed_receipts': 0}
    for case in value['cases']:
        _exact(case, CASE_FIELDS)
        case_id = case['case_id']
        if (not _id(case_id) or case_id in case_ids or case['status'] not in ('pending', 'completed')
                or type(case['requires_review']) is not bool or type(case['approved']) is not bool
                or (case['deadline_s'] is not None and
                    (type(case['deadline_s']) is not int or not 0 <= case['deadline_s'] <= 253_402_300_799))
                or not _text(case['channel'], 100)
                or (case['note'] is not None and not _text(case['note'], 1000))):
            _fail('case_fields_invalid_or_duplicate')
        case_ids.add(case_id)
        for field, maximum in (('events', 256), ('pending_work', 64), ('committed_receipts', 64)):
            _list(case[field], maximum)
            totals[field] += len(case[field])
            if totals[field] > maximum:
                _fail('total_collection_limit')
        if case['status'] == 'completed' and case['pending_work']:
            _fail('completed_case_has_pending_work')
        event_ids = set()
        for sequence, event in enumerate(case['events'], 1):
            _exact(event, {'event_id', 'sequence', 'kind'})
            if (not _id(event['event_id']) or event['event_id'] in event_ids
                    or type(event['sequence']) is not int or event['sequence'] != sequence
                    or not _text(event['kind'], 100)):
                _fail('event_order_or_identity_invalid')
            event_ids.add(event['event_id'])
        for work in case['pending_work']:
            _exact(work, WORK_FIELDS)
            if (not _id(work['work_id']) or work['work_id'] in work_ids
                    or not _id(work['idempotency_key']) or work['idempotency_key'] in work_keys
                    or work['action'] != 'synthetic_ack' or not _text(work['payload'], 1000)):
                _fail('pending_work_invalid_or_duplicate')
            work_ids.add(work['work_id'])
            work_keys.add(work['idempotency_key'])
            work_by_key[work['idempotency_key']] = (case_id, work['work_id'], intent_digest(case_id, work))
        for receipt in case['committed_receipts']:
            _exact(receipt, RECEIPT_FIELDS)
            if (not _id(receipt['receipt_id']) or receipt['receipt_id'] in receipt_ids
                    or not _id(receipt['work_id']) or receipt['work_id'] in receipt_work_ids
                    or not _id(receipt['idempotency_key']) or receipt['idempotency_key'] in receipt_keys
                    or not _sha(receipt['intent_sha256'])):
                _fail('receipt_invalid_or_duplicate')
            receipt_ids.add(receipt['receipt_id'])
            receipt_work_ids.add(receipt['work_id'])
            receipt_keys.add(receipt['idempotency_key'])
            receipt_by_key[receipt['idempotency_key']] = (case_id, receipt)
    for key, (case_id, receipt) in receipt_by_key.items():
        if key in work_by_key and work_by_key[key] != (case_id, receipt['work_id'], receipt['intent_sha256']):
            _fail('pending_receipt_intent_conflict')
        for other_key, (_, work_id, _) in work_by_key.items():
            if receipt['work_id'] == work_id and key != other_key:
                _fail('work_receipt_key_conflict')
    effect_ids, effect_keys = set(), set()
    for effect in value['effects']:
        _exact(effect, EFFECT_FIELDS)
        if (not _id(effect['effect_id']) or effect['effect_id'] in effect_ids
                or not _id(effect['case_id']) or effect['case_id'] not in case_ids
                or not _id(effect['work_id']) or not _id(effect['idempotency_key'])
                or effect['idempotency_key'] in effect_keys or not _sha(effect['intent_sha256'])):
            _fail('effect_invalid_or_duplicate')
        effect_ids.add(effect['effect_id'])
        effect_keys.add(effect['idempotency_key'])
        expected = receipt_by_key.get(effect['idempotency_key'])
        if expected != (effect['case_id'], {'receipt_id': effect['effect_id'], 'work_id': effect['work_id'],
                                          'idempotency_key': effect['idempotency_key'],
                                          'intent_sha256': effect['intent_sha256']}):
            _fail('effect_receipt_binding_mismatch')
    if effect_keys != receipt_keys:
        _fail('receipt_effect_set_mismatch')
    return value


def _workspace(path):
    path = Path(path)
    if not path.is_absolute() or '..' in path.parts or path.is_symlink() or not path.is_dir():
        _fail('workspace_must_be_absolute_regular_directory')
    return path


def _read(path, maximum=MAX_BYTES, *, allow_empty=False):
    path = Path(path)
    if path.is_symlink():
        _fail('member_must_not_be_symlink:' + path.name)
    try:
        descriptor = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0))
    except OSError as error:
        raise ExitStorageError('exit_storage_member_unavailable:' + path.name) from error
    with os.fdopen(descriptor, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > maximum:
            _fail('member_type_or_size_invalid:' + path.name)
        raw = stream.read(maximum + 1)
    if len(raw) > maximum or not raw and not allow_empty:
        _fail('member_size_invalid:' + path.name)
    return raw


def _new_file(path, raw):
    with Path(path).open('xb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def _jsonl(rows):
    raw = b''.join(canonical(row) + b'\n' for row in rows)
    if len(raw) > MAX_BYTES:
        _fail('jsonl_byte_limit')
    return raw


def _lines(path, maximum):
    raw = _read(path, allow_empty=True)
    if raw and not raw.endswith(b'\n'):
        _fail('jsonl_unterminated_record')
    lines = raw.splitlines()
    if len(lines) > maximum or any(not line for line in lines):
        _fail('jsonl_record_count_or_empty_line')
    return [_json(line) for line in lines]


def seed_source(scenario, workspace):
    scenario = validate_scenario(canonical(scenario))
    workspace = _workspace(workspace)
    path = workspace / 'source.sqlite3'
    _new_file(path, b'')
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute('PRAGMA journal_mode=DELETE')
        connection.execute('PRAGMA synchronous=FULL')
        for statement in SCHEMA.values():
            connection.execute(statement)
        for position, case in enumerate(scenario['cases']):
            identity = case['case_id']
            connection.execute('INSERT INTO cases VALUES(?,?,?,?,?,?,?,?)',
                               (position, identity, case['status'], case['requires_review'], case['approved'],
                                case['deadline_s'], case['channel'], case['note']))
            connection.executemany('INSERT INTO events VALUES(?,?,?,?,?)',
                                   [(identity, i, row['event_id'], row['sequence'], row['kind'])
                                    for i, row in enumerate(case['events'])])
            connection.executemany('INSERT INTO work VALUES(?,?,?,?,?,?)',
                                   [(identity, i, row['work_id'], row['idempotency_key'], row['action'], row['payload'])
                                    for i, row in enumerate(case['pending_work'])])
            connection.executemany('INSERT INTO receipts VALUES(?,?,?,?,?,?)',
                                   [(identity, i, row['receipt_id'], row['work_id'], row['idempotency_key'], row['intent_sha256'])
                                    for i, row in enumerate(case['committed_receipts'])])
        connection.executemany('INSERT INTO effects VALUES(?,?,?,?,?,?)',
                               [(i, row['effect_id'], row['case_id'], row['work_id'], row['idempotency_key'], row['intent_sha256'])
                                for i, row in enumerate(scenario['effects'])])


def read_source(workspace):
    workspace = _workspace(workspace)
    path = workspace / 'source.sqlite3'
    _read(path, MAX_DATABASE_BYTES)
    try:
        with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as connection:
            if hasattr(connection, 'enable_load_extension'):
                connection.enable_load_extension(False)
            connection.execute('PRAGMA query_only=ON')
            connection.execute('PRAGMA trusted_schema=OFF')
            connection.execute('BEGIN')
            schema = connection.execute('SELECT name,type,tbl_name,sql FROM sqlite_master LIMIT 32').fetchall()
            expected_schema = {(name, 'table', name, statement) for name, statement in SCHEMA.items()}
            expected_schema.update((f'sqlite_autoindex_{table}_{index}', 'index', table, None)
                                   for table, count in AUTO_INDEX_COUNTS.items() for index in range(1, count + 1))
            normalized_schema = {(name, kind, table, ' '.join(sql.split()) if sql is not None else None)
                                 for name, kind, table, sql in schema}
            if normalized_schema != expected_schema or len(schema) != len(expected_schema):
                _fail('source_schema_invalid')
            rows = connection.execute('SELECT position,case_id,status,requires_review,approved,deadline_s,channel,note FROM cases ORDER BY position LIMIT 33').fetchall()
            if [row[0] for row in rows] != list(range(len(rows))):
                _fail('source_case_order_invalid')
            cases, by_id = [], {}
            for _, identity, status, review, approved, deadline, channel, note in rows:
                if type(review) is not int or review not in (0, 1) or type(approved) is not int or approved not in (0, 1):
                    _fail('source_boolean_invalid')
                case = {'case_id': identity, 'status': status, 'requires_review': bool(review), 'approved': bool(approved),
                        'deadline_s': deadline, 'channel': channel, 'note': note,
                        'events': [], 'pending_work': [], 'committed_receipts': []}
                cases.append(case)
                if identity in by_id:
                    _fail('source_duplicate_case')
                by_id[identity] = case
            for table, field, columns, maximum in (
                ('events', 'events', ('event_id', 'sequence', 'kind'), 256),
                ('work', 'pending_work', ('work_id', 'idempotency_key', 'action', 'payload'), 64),
                ('receipts', 'committed_receipts', ('receipt_id', 'work_id', 'idempotency_key', 'intent_sha256'), 64),
            ):
                query = 'SELECT case_id,position,' + ','.join(columns) + ' FROM ' + table + ' ORDER BY case_id,position LIMIT ' + str(maximum + 1)
                for identity, position, *values in connection.execute(query).fetchall():
                    if identity not in by_id or position != len(by_id[identity][field]):
                        _fail('source_child_reference_or_order_invalid')
                    by_id[identity][field].append(dict(zip(columns, values)))
            effects = []
            for position, effect_id, case_id, work_id, key, intent in connection.execute(
                    'SELECT position,effect_id,case_id,work_id,idempotency_key,intent_sha256 FROM effects ORDER BY position LIMIT 65').fetchall():
                if position != len(effects):
                    _fail('source_effect_order_invalid')
                effects.append({'effect_id': effect_id, 'case_id': case_id, 'work_id': work_id,
                                'idempotency_key': key, 'intent_sha256': intent})
    except sqlite3.Error as error:
        raise ExitStorageError('exit_storage_source_sqlite_unreadable') from error
    return validate_scenario(canonical({'scenario_version': SCENARIO_VERSION, 'cases': cases, 'effects': effects}))


def read_target(workspace):
    target = _workspace(workspace) / 'target'
    if target.is_symlink() or not target.is_dir():
        _fail('target_directory_unavailable')
    if {path.name for path in target.iterdir()} != {'state.jsonl', 'effects.jsonl'}:
        _fail('target_inventory_invalid')
    value = {'scenario_version': SCENARIO_VERSION, 'cases': _lines(target / 'state.jsonl', 32),
             'effects': _lines(target / 'effects.jsonl', 64)}
    return validate_scenario(canonical(value))


def _fault(operation, fault):
    if fault not in EXIT_FAULTS[operation]:
        _fail('unsupported_fault')


def export_source(workspace, fault='none'):
    _fault('export', fault)
    workspace = _workspace(workspace)
    value = read_source(workspace)
    if fault == 'drop_case':
        removed = value['cases'].pop()['case_id']
        value['effects'] = [row for row in value['effects'] if row['case_id'] != removed]
    elif fault == 'change_deadline':
        case = value['cases'][0]
        case['deadline_s'] = 0 if case['deadline_s'] is None else case['deadline_s'] + 1
    elif fault == 'change_review':
        case = next((row for row in value['cases'] if row['requires_review'] and not row['approved']), value['cases'][0])
        case['approved'] = not case['approved']
    elif fault == 'reorder_events':
        case = next((row for row in value['cases'] if len(row['events']) >= 2), None)
        if case is None:
            _fail('fault_requires_two_events')
        case['events'][0], case['events'][1] = case['events'][1], case['events'][0]
    elif fault == 'lose_receipt':
        case = next((row for row in value['cases'] if row['committed_receipts']), None)
        if case is None:
            _fail('fault_requires_committed_receipt')
        case['committed_receipts'].pop()
    _new_file(workspace / 'export.json', canonical(value) + b'\n')
    return []


def restore_target(workspace, fault='none'):
    _fault('restore', fault)
    workspace = _workspace(workspace)
    value = validate_scenario(_read(workspace / 'export.json'))
    target = workspace / 'target'
    target.mkdir(exist_ok=False)
    if fault == 'lying_success':
        return []
    if fault == 'partial_restore':
        removed = value['cases'].pop()['case_id']
        value['effects'] = [row for row in value['effects'] if row['case_id'] != removed]
    elif fault == 'readable_unusable':
        case = next((row for row in value['cases'] if row['pending_work']), None)
        if case is None:
            value['cases'][0]['status'] = 'unusable_status'
        else:
            case['pending_work'][0]['action'] = 'unsupported_action'
    _new_file(target / 'state.jsonl', _jsonl(value['cases']))
    _new_file(target / 'effects.jsonl', _jsonl(value['effects']))
    return []


def resume_target(workspace, as_of_s, fault='none'):
    _fault('resume', fault)
    if type(as_of_s) is not int or not 0 <= as_of_s <= 253_402_300_799:
        _fail('as_of_invalid')
    workspace = _workspace(workspace)
    before = read_target(workspace)
    if fault == 'no_op':
        return []
    after, outcomes, new_effects = copy.deepcopy(before), [], []
    for case in after['cases']:
        pending, processed = [], 0
        receipts = {row['idempotency_key']: row for row in case['committed_receipts']}
        for work in case['pending_work']:
            intent = intent_digest(case['case_id'], work)
            if work['idempotency_key'] in receipts:
                outcome, kind = 'replayed', 'effect_replayed'
            elif case['requires_review'] and not case['approved']:
                outcome, kind = 'held_review', None
            elif case['deadline_s'] is not None and case['deadline_s'] <= as_of_s:
                outcome, kind = 'held_deadline', None
            else:
                outcome, kind = 'committed', 'effect_committed'
                effect = {'effect_id': 'effect-' + intent[:32], 'case_id': case['case_id'],
                          'work_id': work['work_id'], 'idempotency_key': work['idempotency_key'], 'intent_sha256': intent}
                new_effects.append(effect)
                case['committed_receipts'].append({'receipt_id': effect['effect_id'], 'work_id': work['work_id'],
                                                   'idempotency_key': work['idempotency_key'], 'intent_sha256': intent})
            outcomes.append({'case_id': case['case_id'], 'work_id': work['work_id'], 'outcome': outcome})
            if kind is None:
                pending.append(work)
                continue
            processed += 1
            sequence = len(case['events']) + 1
            event_identity = {'case_id': case['case_id'], 'work_id': work['work_id'], 'sequence': sequence, 'kind': kind}
            case['events'].append({'event_id': 'event-' + digest(canonical(event_identity))[:32],
                                   'sequence': sequence, 'kind': kind})
        case['pending_work'] = pending
        if case['status'] == 'pending' and processed and not pending:
            case['status'] = 'completed'
    after['effects'].extend(new_effects)
    validate_scenario(canonical(after))  # Check every bound before any new synthetic effect.
    target = workspace / 'target'
    if new_effects:
        descriptor = os.open(target / 'effects.jsonl', os.O_WRONLY | os.O_APPEND | getattr(os, 'O_NOFOLLOW', 0)
                             | getattr(os, 'O_NONBLOCK', 0))
        with os.fdopen(descriptor, 'ab') as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                _fail('effect_sink_not_regular')
            stream.write(_jsonl(new_effects))
            stream.flush()
            os.fsync(stream.fileno())
    if after['cases'] != before['cases']:
        replacement = target / 'state.next.jsonl'
        _new_file(replacement, _jsonl(after['cases']))
        os.replace(replacement, target / 'state.jsonl')
        if os.name == 'posix':
            directory_fd = os.open(target, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
    if fault == 'duplicate_effect':
        if not after['effects']:
            _fail('fault_requires_effect')
        with (target / 'effects.jsonl').open('ab') as stream:
            stream.write(_jsonl([after['effects'][-1]]))
            stream.flush()
            os.fsync(stream.fileno())
    return outcomes
