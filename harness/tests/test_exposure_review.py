"""Independent exposure censuses; declared hashes and families are not validated independence."""

from copy import deepcopy
import hashlib
import json
import socket
import subprocess

import pytest

from aau_harness.catalog_cli import main
from aau_harness.grader_demo import example_inputs
from aau_harness.exposure_review import create_pack, verify_pack


CURRENT = [('cal-a', 'calibration'), ('val-a', 'validation'), ('cal-b', 'calibration'),
           ('val-b', 'validation'), ('val-c', 'validation')]


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + '\n').encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def fingerprint(label):
    return sha(('synthetic evidence ' + label).encode())


def native(items):
    plan = deepcopy(example_inputs()[0])
    plan['reference_basis'] = 'PRIVATE-SOURCE-TEXT, not an actual human reference'
    plan['criteria'] = ['PRIVATE-CRITERION']
    plan['items'] = [{'item_id': f'PRIVATE-CASE-{index}', 'evidence_sha256': fingerprint(label), 'split': split}
                     for index, (label, split) in enumerate(items)]
    plan['groups'] = [{'group_id': 'PRIVATE-GROUP', 'item_ids': [item['item_id'] for item in plan['items']]}]
    return plan


@pytest.fixture(autouse=True)
def no_external_execution_or_outcomes(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('exposure review must not execute, connect or import outcomes')
    monkeypatch.setattr(socket.socket, 'connect', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    monkeypatch.setattr(subprocess, 'run', forbidden)
    monkeypatch.setattr(subprocess, 'Popen', forbidden)
    monkeypatch.setattr('aau_harness.grader_review._labels', forbidden)
    monkeypatch.setattr('aau_harness.grader_review.review_grader', forbidden)


@pytest.fixture
def inputs(tmp_path):
    def build(*, current=None, histories=None, families=None, omitted=(), missing=()):
        current = CURRENT if current is None else current
        histories = [('public-v1', 'public', [('old-a', 'validation')])] if histories is None else histories
        history = tmp_path / 'history-input'
        history.mkdir()
        declarations, labels = [], {label for label, _ in current}
        for slot, use, items in histories:
            raw = encoded(native(items))
            declarations.append({'slot': slot, 'use': use, 'plan_sha256': sha(raw)})
            labels.update(label for label, _ in items)
            if slot not in missing:
                (history / (slot + '.json')).write_bytes(raw)
        current_raw = encoded(native(current))
        family_map = families or {}
        plan = {'plan_version': 'aau-exposure-plan/1.0', 'current_plan_sha256': sha(current_raw),
                'history': declarations,
                'families': [{'evidence_sha256': fingerprint(label),
                              'family': family_map.get(label, 'PRIVATE-FAMILY-' + label)}
                             for label in sorted(labels) if label not in omitted]}
        return plan, current_raw, history
    return build


def review(tmp_path, inputs):
    plan, current, history = inputs
    raw = encoded(plan)
    result = create_pack(raw, current, history, tmp_path / 'review', plan_sha256=sha(raw))
    assert verify_pack(tmp_path / 'review', plan_sha256=sha(raw)) == result
    assert result['holdout_independence'] == result['training_contamination'] == 'not_assessed'
    return result


def test_full_capacity_retains_all_history_without_expanding_every_related_pair(tmp_path, inputs):
    current = [(f'row-{i}', 'validation' if i else 'calibration') for i in range(500)]
    sources = [(f'prior-{i}', 'prior_evaluation', current) for i in range(8)]
    report = review(tmp_path, inputs(current=current, histories=sources,
                                     families={label: 'one-family' for label, _ in current}))
    assert report['exit_code'] == 1
    assert len(report['groups']) == 1
    assert len(report['groups'][0]['history_rows']) == 4000
    assert all(report['counts'][key] == 499 for key in
               ('validation', 'exact_overlap', 'family_overlap', 'calibration_overlap'))
    assert all(len(item['exact_matches']) == 8 and item['related_history_count'] == 3992
               for item in report['validation'])


def test_complete_disjoint_declared_history_is_not_validated_independence(tmp_path, inputs):
    report = review(tmp_path, inputs())
    assert report['exit_code'] == 0
    assert {key: report['counts'][key] for key in ('validation', 'calibration', 'exact_overlap', 'family_overlap',
                                                 'calibration_overlap', 'missing_history', 'unknown_families')} == {
        'validation': 3, 'calibration': 2, 'exact_overlap': 0, 'family_overlap': 0,
        'calibration_overlap': 0, 'missing_history': 0, 'unknown_families': 0}
    assert [row['ordinal'] for row in report['validation']] == [2, 4, 5]
    assert all(not row[key] for row in report['validation']
               for key in ('exact_overlap', 'family_overlap', 'calibration_overlap'))


def test_repeated_exact_exposure_counts_each_affected_validation_item_once(tmp_path, inputs):
    histories = [(f'prior-{i}', use, [('val-a', 'validation')])
                 for i, use in enumerate(('public', 'development', 'prior_evaluation'))]
    report = review(tmp_path, inputs(histories=histories))
    assert report['exit_code'] == 1
    assert report['counts']['exact_overlap'] == 1
    assert report['counts']['family_overlap'] == report['counts']['calibration_overlap'] == 0
    assert [row['ordinal'] for row in report['validation'] if row['exact_overlap']] == [2]


def test_repeated_family_witnesses_and_calibration_cases_do_not_inflate_counts(tmp_path, inputs):
    histories = [('public-v1', 'public', [('old-a', 'validation'), ('old-b', 'calibration')]),
                 ('dev-v1', 'development', [('old-a', 'calibration')])]
    families = {label: 'PRIVATE-FAMILY-SHARED' for label in ('val-a', 'old-a', 'old-b', 'cal-a', 'cal-b')}
    report = review(tmp_path, inputs(histories=histories, families=families))
    assert report['exit_code'] == 1
    assert report['counts']['exact_overlap'] == 0
    assert report['counts']['family_overlap'] == report['counts']['calibration_overlap'] == 1
    row = report['validation'][0]
    assert row['ordinal'] == 2 and row['family_overlap'] and row['calibration_overlap']


def test_exact_and_different_byte_family_witnesses_can_both_affect_one_validation_item(tmp_path, inputs):
    histories = [('public-v1', 'public', [('val-a', 'calibration'), ('old-a', 'validation')])]
    report = review(tmp_path, inputs(histories=histories,
                                    families={'val-a': 'PRIVATE-FAMILY-SHARED', 'old-a': 'PRIVATE-FAMILY-SHARED'}))
    assert report['counts']['exact_overlap'] == report['counts']['family_overlap'] == 1
    assert report['validation'][0]['exact_overlap'] and report['validation'][0]['family_overlap']


def test_calibration_history_overlap_is_not_miscounted_as_validation_exposure(tmp_path, inputs):
    report = review(tmp_path, inputs(histories=[('public-v1', 'public', [('cal-a', 'validation')])]))
    assert report['exit_code'] == 0
    assert report['counts']['exact_overlap'] == report['counts']['family_overlap'] == 0


def test_current_calibration_family_overlap_requires_no_history_match(tmp_path, inputs):
    report = review(tmp_path, inputs(families={'val-b': 'PRIVATE-FAMILY-SHARED', 'cal-a': 'PRIVATE-FAMILY-SHARED'}))
    assert report['exit_code'] == 1 and report['counts']['calibration_overlap'] == 1
    assert report['counts']['exact_overlap'] == report['counts']['family_overlap'] == 0
    assert [row['ordinal'] for row in report['validation'] if row['calibration_overlap']] == [4]


@pytest.mark.parametrize('shared', [False, True])
def test_unknown_families_are_distinct_observed_hashes_not_assumed_shared(tmp_path, inputs, shared):
    histories = [('public-v1', 'public', [('val-a' if shared else 'old-a', 'validation')])]
    report = review(tmp_path, inputs(histories=histories, omitted=('val-a', 'old-a')))
    assert report['exit_code'] == 1
    assert report['counts']['unknown_families'] == (1 if shared else 2)
    assert report['counts']['exact_overlap'] == int(shared)
    assert report['counts']['family_overlap'] == 0


def test_missing_history_is_not_empty_evidence_or_an_unknown_unobserved_hash(tmp_path, inputs):
    report = review(tmp_path, inputs(missing=('public-v1',), omitted=('old-a',)))
    assert report['exit_code'] == 1 and report['counts']['missing_history'] == 1
    assert report['counts']['unknown_families'] == 0
    assert report['counts']['validation'] == 3
    assert (tmp_path / 'review/history').is_dir()
    assert not list((tmp_path / 'review/history').iterdir())


@pytest.mark.parametrize('split', ['calibration', 'validation'])
def test_missing_current_partition_is_a_gap(tmp_path, inputs, split):
    report = review(tmp_path, inputs(current=[('one', split)]))
    assert report['exit_code'] == 1
    assert report['counts'][split] == 1
    assert report['counts']['validation' if split == 'calibration' else 'calibration'] == 0


@pytest.mark.parametrize('target', ['plan', 'current', 'history'])
def test_wrong_independent_byte_pins_fail_before_writing(tmp_path, inputs, target):
    plan, current, history = inputs()
    if target == 'current':
        plan['current_plan_sha256'] = '0' * 64
    elif target == 'history':
        plan['history'][0]['plan_sha256'] = '0' * 64
    raw = encoded(plan)
    with pytest.raises(ValueError):
        create_pack(raw, current, history, tmp_path / 'bad', plan_sha256='0' * 64 if target == 'plan' else sha(raw))
    assert not (tmp_path / 'bad').exists()


@pytest.mark.parametrize('slot', ['', '.', '..', '../outside', '/absolute', 'sub/slot', 'con', 'a:b', 'trailing.'])
def test_unsafe_history_slots_are_rejected(tmp_path, inputs, slot):
    plan, current, history = inputs()
    plan['history'][0]['slot'] = slot
    raw = encoded(plan)
    with pytest.raises(ValueError):
        create_pack(raw, current, history, tmp_path / 'bad', plan_sha256=sha(raw))


@pytest.mark.parametrize('kind', ['duplicate-slot', 'case-collision', 'no-history', 'nine-history', 'bad-use',
                                'duplicate-family', 'conflicting-family', 'unsafe-family', 'extra-control'])
def test_closed_control_inventory_is_not_normalized(tmp_path, inputs, kind):
    plan, current, history = inputs()
    if kind in ('duplicate-slot', 'case-collision'):
        row = deepcopy(plan['history'][0])
        if kind == 'case-collision':
            row['slot'] = row['slot'].upper()
        plan['history'].append(row)
    elif kind == 'no-history':
        plan['history'] = []
    elif kind == 'nine-history':
        plan['history'] = [{**plan['history'][0], 'slot': f'prior-{i}'} for i in range(9)]
    elif kind == 'bad-use':
        plan['history'][0]['use'] = 'never-seen'
    elif kind in ('duplicate-family', 'conflicting-family'):
        row = deepcopy(plan['families'][0])
        if kind == 'conflicting-family':
            row['family'] = 'different-family'
        plan['families'].append(row)
    elif kind == 'unsafe-family':
        plan['families'][0]['family'] = '../family'
    else:
        plan['extra'] = True
    raw = encoded(plan)
    with pytest.raises(ValueError):
        create_pack(raw, current, history, tmp_path / 'bad', plan_sha256=sha(raw))


@pytest.mark.parametrize('target', ['current', 'history'])
@pytest.mark.parametrize('kind', ['duplicate-hash', 'invalid-native', 'outcomes-added'])
def test_repinned_invalid_native_plans_are_still_rejected(tmp_path, inputs, target, kind):
    histories = [('public-v1', 'public', [('old-a', 'validation'), ('old-b', 'calibration')])]
    plan, current, history = inputs(histories=histories)
    path = history / 'public-v1.json'
    document = json.loads(current if target == 'current' else path.read_bytes())
    if kind == 'duplicate-hash':
        document['items'][1]['evidence_sha256'] = document['items'][0]['evidence_sha256']
    elif kind == 'invalid-native':
        document['items'][0]['split'] = 'training'
    else:
        document['judgments'] = [{'verdict': 'pass'}]
    raw = encoded(document)
    if target == 'current':
        current = raw
        plan['current_plan_sha256'] = sha(raw)
    else:
        path.write_bytes(raw)
        plan['history'][0]['plan_sha256'] = sha(raw)
    control = encoded(plan)
    with pytest.raises(ValueError):
        create_pack(control, current, history, tmp_path / 'bad', plan_sha256=sha(control))


def test_unplanned_history_file_is_rejected_not_silently_ignored(tmp_path, inputs):
    plan, current, history = inputs()
    (history / 'unrequested.json').write_bytes(encoded(native([('unrequested', 'validation')])))
    raw = encoded(plan)
    with pytest.raises(ValueError):
        create_pack(raw, current, history, tmp_path / 'bad', plan_sha256=sha(raw))


def test_full_inputs_retained_without_source_labels_in_summary_or_outcomes(tmp_path, inputs):
    data = inputs()
    report = review(tmp_path, data)
    root = tmp_path / 'review'
    assert {p.name for p in root.iterdir()} == {'plan.json', 'current.json', 'history', 'report.json',
                                             'review.html', 'manifest.json'}
    assert (root / 'plan.json').read_bytes() == encoded(data[0])
    assert (root / 'current.json').read_bytes() == data[1]
    assert (root / 'history/public-v1.json').read_bytes() == (data[2] / 'public-v1.json').read_bytes()
    assert b'PRIVATE-' not in encoded(report)
    assert 'PRIVATE-' not in (root / 'review.html').read_text()
    assert not {'judgments', 'reference', 'accuracy', 'agreement', 'verdict'} & report.keys()


def test_every_packet_member_replays_and_overwrite_is_rejected(tmp_path, inputs):
    data = inputs()
    review(tmp_path, data)
    root = tmp_path / 'review'
    pin = sha(encoded(data[0]))
    originals = {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()}
    for name, raw in originals.items():
        (root / name).write_bytes(raw + b' ')
        with pytest.raises(ValueError):
            verify_pack(root, plan_sha256=pin)
        (root / name).write_bytes(raw)
    with pytest.raises(ValueError):
        create_pack(encoded(data[0]), data[1], data[2], root, plan_sha256=pin)
    assert originals == {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()}
    (root / 'extra.txt').write_text('extra')
    with pytest.raises(ValueError):
        verify_pack(root, plan_sha256=pin)


@pytest.mark.parametrize('adverse', [False, True])
def test_cli_create_verify_and_invalid_control_exits(tmp_path, inputs, adverse):
    histories = [('public-v1', 'public', [('val-a' if adverse else 'old-a', 'validation')])]
    plan, current, history = inputs(histories=histories)
    raw = encoded(plan)
    control, current_file, output = tmp_path / 'control.json', tmp_path / 'current.json', tmp_path / 'cli-review'
    control.write_bytes(raw)
    current_file.write_bytes(current)
    command = ['exposure-review', 'create', str(control), str(current_file), str(history),
               '--plan-sha256', sha(raw), '--out', str(output)]
    assert main(command) == int(adverse)
    assert main(['exposure-review', 'verify', str(output), '--plan-sha256', sha(raw)]) == int(adverse)
    assert main(['exposure-review', 'verify', str(output), '--plan-sha256', '0' * 64]) == 2
    assert main(command) == 2
