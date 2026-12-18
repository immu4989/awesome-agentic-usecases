"""Real SQLite/export/JSONL state movement and trusted fresh-process workers."""

import copy
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest

from aau_harness import exit_storage as storage


def example():
    cases = []
    for name, review, approved, deadline in (
        ('ready', True, True, 2000), ('review-held', True, False, 2000),
        ('deadline-held', False, False, 1000), ('committed-response-lost', True, True, 2000),
    ):
        cases.append({
            'case_id': name, 'status': 'pending', 'requires_review': review, 'approved': approved,
            'deadline_s': deadline, 'channel': 'synthetic-local', 'note': 'Preserve résumé and ordered history.',
            'events': [{'event_id': name + '-created', 'sequence': 1, 'kind': 'created'},
                       {'event_id': name + '-prepared', 'sequence': 2, 'kind': 'work_prepared'}],
            'pending_work': [{'work_id': name + '-work', 'idempotency_key': name + '-key',
                              'action': 'synthetic_ack', 'payload': 'Synthetic acknowledgement only.'}],
            'committed_receipts': [],
        })
    old = cases[-1]
    work = old['pending_work'][0]
    intent = storage.intent_digest(old['case_id'], work)
    receipt = {'receipt_id': 'previous-effect', 'work_id': work['work_id'],
               'idempotency_key': work['idempotency_key'], 'intent_sha256': intent}
    old['committed_receipts'].append(receipt)
    effect = {'effect_id': receipt['receipt_id'], 'case_id': old['case_id'],
              'work_id': work['work_id'], 'idempotency_key': work['idempotency_key'], 'intent_sha256': intent}
    return {'scenario_version': storage.SCENARIO_VERSION, 'cases': cases, 'effects': [effect]}


def worker(workspace, operation, fault='none', expected_code=0):
    request = {'protocol_version': 'aau-exit-worker/1.0', 'operation': operation,
               'workspace': str(workspace), 'as_of_s': 1000, 'fault': fault}
    completed = subprocess.run([sys.executable, '-I', str(Path(storage.__file__).with_name('exit_worker.py'))],
                               input=storage.canonical(request), capture_output=True, timeout=10, env={})
    assert completed.returncode == expected_code, completed.stderr.decode()
    return json.loads(completed.stdout) if completed.returncode == 0 else None


def test_sqlite_to_jsonl_and_actual_continuation_in_fresh_processes(tmp_path):
    scenario = example()
    storage.seed_source(scenario, tmp_path)
    source_bytes = (tmp_path / 'source.sqlite3').read_bytes()
    assert storage.read_source(tmp_path) == scenario
    export = worker(tmp_path, 'export')
    assert json.loads((tmp_path / 'export.json').read_bytes()) == scenario
    restore = worker(tmp_path, 'restore')
    assert storage.read_target(tmp_path) == scenario
    first = worker(tmp_path, 'resume')
    resumed = storage.read_target(tmp_path)
    assert [row['outcome'] for row in first['outcomes']] == ['committed', 'held_review', 'held_deadline', 'replayed']
    assert len(resumed['effects']) == 2
    assert [row['status'] for row in resumed['cases']] == ['completed', 'pending', 'pending', 'completed']
    assert resumed['cases'][1:3] == scenario['cases'][1:3]
    assert resumed['cases'][-1]['committed_receipts'] == scenario['cases'][-1]['committed_receipts']
    state_bytes = (tmp_path / 'target/state.jsonl').read_bytes()
    effects_bytes = (tmp_path / 'target/effects.jsonl').read_bytes()
    second = worker(tmp_path, 'resume')
    assert storage.read_target(tmp_path) == resumed
    assert (tmp_path / 'target/state.jsonl').read_bytes() == state_bytes
    assert (tmp_path / 'target/effects.jsonl').read_bytes() == effects_bytes
    assert (tmp_path / 'source.sqlite3').read_bytes() == source_bytes
    assert len({export['pid'], restore['pid'], first['pid'], second['pid']}) == 4


@pytest.mark.parametrize('fault', storage.EXIT_FAULTS['export'][1:])
def test_export_fault_is_detectable_in_actual_written_bytes(tmp_path, fault):
    original = example()
    storage.seed_source(original, tmp_path)
    worker(tmp_path, 'export', fault)
    exported = json.loads((tmp_path / 'export.json').read_bytes())
    assert exported != original
    assert storage.read_source(tmp_path) == original
    if fault in ('reorder_events', 'lose_receipt'):
        with pytest.raises(storage.ExitStorageError):
            storage.validate_scenario((tmp_path / 'export.json').read_bytes())


@pytest.mark.parametrize('fault', storage.EXIT_FAULTS['restore'][1:])
def test_restore_success_claim_cannot_replace_independent_disk_readback(tmp_path, fault):
    scenario = example()
    storage.seed_source(scenario, tmp_path)
    worker(tmp_path, 'export')
    response = worker(tmp_path, 'restore', fault)
    assert response['operation'] == 'restore'
    if fault == 'partial_restore':
        assert storage.read_target(tmp_path) != scenario
    else:
        with pytest.raises(storage.ExitStorageError):
            storage.read_target(tmp_path)


def test_duplicate_effect_fault_writes_real_duplicate_sink_record(tmp_path):
    storage.seed_source(example(), tmp_path)
    worker(tmp_path, 'export')
    worker(tmp_path, 'restore')
    worker(tmp_path, 'resume', 'duplicate_effect')
    rows = [json.loads(line) for line in (tmp_path / 'target/effects.jsonl').read_bytes().splitlines()]
    assert len(rows) == 3 and rows[-1] == rows[-2]
    with pytest.raises(storage.ExitStorageError, match='effect_invalid_or_duplicate'):
        storage.read_target(tmp_path)


def test_no_op_worker_success_leaves_eligible_work_unperformed(tmp_path):
    scenario = example()
    storage.seed_source(scenario, tmp_path)
    worker(tmp_path, 'export')
    worker(tmp_path, 'restore')
    response = worker(tmp_path, 'resume', 'no_op')
    assert response['outcomes'] == []
    assert storage.read_target(tmp_path) == scenario
    assert len((tmp_path / 'target/effects.jsonl').read_bytes().splitlines()) == 1


@pytest.mark.parametrize('raw', [b'{"x":1e999}', b'{"x":NaN}', b'{"x":"\\ud800"}', b'{"\\ud800":1}'])
def test_float_nonfinite_and_lone_surrogate_json_rejected(raw):
    with pytest.raises(storage.ExitStorageError):
        storage._json(raw)


def test_pending_receipt_replays_without_new_effect_even_after_deadline_and_review_change(tmp_path):
    scenario = example()
    scenario['cases'][-1]['approved'] = False
    scenario['cases'][-1]['deadline_s'] = 1000
    storage.seed_source(scenario, tmp_path)
    worker(tmp_path, 'export')
    worker(tmp_path, 'restore')
    response = worker(tmp_path, 'resume')
    assert response['outcomes'][-1]['outcome'] == 'replayed'
    assert len(storage.read_target(tmp_path)['effects']) == 2


@pytest.mark.parametrize('mutation', ['duplicate_case', 'duplicate_work', 'duplicate_effect', 'conflicting_receipt', 'reordered_events'])
def test_conflict_and_duplicate_corruption_never_normalized(mutation):
    value = example()
    if mutation == 'duplicate_case':
        value['cases'].append(copy.deepcopy(value['cases'][0]))
    elif mutation == 'duplicate_work':
        value['cases'][0]['pending_work'].append(copy.deepcopy(value['cases'][0]['pending_work'][0]))
    elif mutation == 'duplicate_effect':
        value['effects'].append(copy.deepcopy(value['effects'][0]))
    elif mutation == 'conflicting_receipt':
        value['cases'][-1]['committed_receipts'][0]['intent_sha256'] = '0' * 64
    else:
        value['cases'][0]['events'].reverse()
    with pytest.raises(storage.ExitStorageError):
        storage.validate_scenario(storage.canonical(value))


@pytest.mark.parametrize('statement', ['CREATE VIEW hidden AS SELECT * FROM cases',
                                     'CREATE TRIGGER hidden AFTER UPDATE ON cases BEGIN DELETE FROM effects; END',
                                     'CREATE INDEX hidden ON cases(status)'])
def test_source_rejects_noncontract_schema(tmp_path, statement):
    storage.seed_source(example(), tmp_path)
    with sqlite3.connect(tmp_path / 'source.sqlite3') as connection:
        connection.execute(statement)
    with pytest.raises(storage.ExitStorageError, match='source_schema_invalid'):
        storage.read_source(tmp_path)


def test_source_rejects_changed_fixed_table_definition(tmp_path):
    storage.seed_source(example(), tmp_path)
    with sqlite3.connect(tmp_path / 'source.sqlite3') as connection:
        connection.execute('ALTER TABLE cases ADD COLUMN surprise TEXT')
    with pytest.raises(storage.ExitStorageError, match='source_schema_invalid'):
        storage.read_source(tmp_path)


@pytest.mark.skipif(not hasattr(os, 'mkfifo'), reason='FIFO creation is not available on this platform')
def test_source_fifo_fails_before_sqlite_open(tmp_path):
    os.mkfifo(tmp_path / 'source.sqlite3')
    with pytest.raises(storage.ExitStorageError, match='member_type_or_size_invalid'):
        storage.read_source(tmp_path)


def test_source_and_target_refuse_overwrite(tmp_path):
    storage.seed_source(example(), tmp_path)
    with pytest.raises(FileExistsError):
        storage.seed_source(example(), tmp_path)
    worker(tmp_path, 'export')
    worker(tmp_path, 'restore')
    worker(tmp_path, 'restore', expected_code=2)


def test_arbitrary_new_bounded_scenario_not_only_fixed_fixture(tmp_path):
    value = example()
    case = value['cases'][0]
    case['case_id'] = 'new-service-case'
    case['deadline_s'] = None
    case['channel'] = 'synthetic-reviewed-channel'
    case['note'] = None
    value['cases'] = [case]
    value['effects'] = []
    storage.seed_source(value, tmp_path)
    worker(tmp_path, 'export')
    worker(tmp_path, 'restore')
    worker(tmp_path, 'resume')
    result = storage.read_target(tmp_path)
    assert result['cases'][0]['case_id'] == 'new-service-case'
    assert result['cases'][0]['status'] == 'completed'
    assert len(result['effects']) == 1
