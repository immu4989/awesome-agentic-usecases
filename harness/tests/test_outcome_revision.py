"""Independent multiset revisions retain native uncertainty instead of trusting margins."""

import hashlib
import json
from pathlib import Path
import socket
import subprocess

import pytest

from aau_harness.catalog_cli import main
from aau_harness.outcome_monitor import create_pack as native_create
from aau_harness.outcome_revision import create_pack, verify_pack
from aau_harness.outcome_revision_demo import create_demo


def encoded(value):
    return (json.dumps(value, indent=2, allow_nan=False) + '\n').encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def event(index, **changes):
    return {'decision_id': f'PRIVATE-decision-{index}', 'decision_sha256': sha(f'd{index}'.encode()),
            'evidence_sha256': sha(f'e{index}'.encode()), 'occurred_s': 50, 'available_s': 80,
            'outcome': 'upheld', **changes}


@pytest.fixture(autouse=True)
def no_external_execution(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('revisions must not execute or connect')
    monkeypatch.setattr(socket.socket, 'connect', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    monkeypatch.setattr(subprocess, 'run', forbidden)
    monkeypatch.setattr(subprocess, 'Popen', forbidden)


@pytest.fixture
def inputs(tmp_path):
    def build(before=None, after=None, *, through=150, drift=False):
        plan = {'plan_version': 'aau-outcome-plan/1.0', 'build_sha256': sha(b'build'),
                'cohort_start_s': 0, 'cohort_end_s': 100, 'followup_s': 100, 'cutoffs_s': [100, 150, 300],
                'decisions': [{'decision_id': f'PRIVATE-decision-{i}', 'decision_sha256': sha(f'd{i}'.encode()),
                               'decided_s': 10 + i * 10} for i in range(2)]}
        plan_raw = encoded(plan)
        events = {'before': [event(0), event(1)] if before is None else before,
                  'after': [event(0), event(1)] if after is None else after}
        logs = {}
        for side in ('before', 'after'):
            logs[side] = encoded({'format_version': 'aau-outcomes/1.0', 'events': events[side]})
            native_plan = encoded({**plan, 'followup_s': 101}) if drift and side == 'after' else plan_raw
            native_create(native_plan, logs[side], tmp_path / side,
                          plan_sha256=sha(native_plan), outcomes_sha256=sha(logs[side]))
        request = {'request_version': 'aau-outcome-revision-request/1.0', 'plan_sha256': sha(plan_raw),
                   'before_sha256': sha(logs['before']), 'after_sha256': sha(logs['after']), 'through_s': through}
        return request, tmp_path / 'before', tmp_path / 'after'
    return build


def review(tmp_path, data):
    request, before, after = data
    raw = encoded(request)
    report = create_pack(raw, before, after, tmp_path / 'revision', request_sha256=sha(raw))
    assert verify_pack(tmp_path / 'revision', request_sha256=sha(raw)) == report
    native = {side: json.loads((path / 'report.json').read_bytes()) for side, path in zip(('before', 'after'), data[1:])}
    assert report['before_exit_code'] == native['before']['exit_code']
    assert report['after_exit_code'] == native['after']['exit_code']
    assert report['exit_code'] == int(any(report[k] for k in ('history_exit_code', 'before_exit_code', 'after_exit_code')))
    assert [c['cutoff_s'] for c in report['checkpoints']] == [c['cutoff_s'] for c in native['before']['checkpoints']
                                                          if c['cutoff_s'] <= request['through_s']]
    for check in report['checkpoints']:
        for side in ('before', 'after'):
            original = next(c for c in native[side]['checkpoints'] if c['cutoff_s'] == check['cutoff_s'])
            assert check[side] == {k: v for k, v in original.items() if k != 'rows'}
            for row in check['changed_rows']:
                assert row[side] == original['rows'][row['ordinal'] - 1]
    return report


def test_reordered_events_preserve_history_despite_different_ledger_bytes(tmp_path, inputs):
    data = inputs(after=[event(1), event(0)])
    assert data[0]['before_sha256'] != data[0]['after_sha256']
    report = review(tmp_path, data)
    assert report['exit_code'] == report['history_exit_code'] == 0
    assert all(c['added_events'] == c['removed_events'] == 0 and c['changed_rows'] == [] for c in report['checkpoints'])
    assert 'PRIVATE-' not in (tmp_path / 'revision/review.html').read_text()


@pytest.mark.parametrize('before_count,after_count', [(1, 3), (3, 1), (2, 2)])
def test_duplicate_event_multiplicity_is_not_discarded(tmp_path, inputs, before_count, after_count):
    report = review(tmp_path, inputs(before=[event(0)] * before_count + [event(1)],
                                    after=[event(1)] + [event(0)] * after_count))
    for c in report['checkpoints']:
        assert c['added_events'] == max(0, after_count - before_count)
        assert c['removed_events'] == max(0, before_count - after_count)
        assert c['history_exit_code'] == int(before_count != after_count)
        assert len(c['changed_rows']) == int(before_count != after_count)
    assert report['exit_code'] == 1


def test_offsetting_outcomes_change_individual_rows_despite_identical_margins(tmp_path, inputs):
    report = review(tmp_path, inputs(before=[event(0), event(1, outcome='overturned')],
                                    after=[event(0, outcome='overturned'), event(1)]))
    assert report['history_exit_code'] == 1
    for c in report['checkpoints']:
        assert c['before'] == c['after']
        assert c['added_events'] == c['removed_events'] == 2
        assert [r['ordinal'] for r in c['changed_rows']] == [1, 2]
        assert {r['change'] for r in c['changed_rows']} == {'outcome'}
        assert all(r['direct_event_change'] and r['before']['status'] != r['after']['status'] for r in c['changed_rows'])


def test_changed_evidence_is_visible_even_when_native_cells_are_equal(tmp_path, inputs):
    report = review(tmp_path, inputs(after=[event(0, evidence_sha256=sha(b'changed')), event(1)]))
    assert report['before_exit_code'] == report['after_exit_code'] == 0
    assert report['history_exit_code'] == report['exit_code'] == 1
    for c in report['checkpoints']:
        assert c['added_events'] == c['removed_events'] == 1
        assert len(c['changed_rows']) == 1
        row = c['changed_rows'][0]
        assert row['change'] == 'evidence fingerprint'
        assert row['ordinal'] == 1 and row['direct_event_change'] and row['before'] == row['after']


def test_unlinked_event_change_is_visible_without_any_planned_row_change(tmp_path, inputs):
    report = review(tmp_path, inputs(after=[event(0), event(1), event(9)]))
    assert report['history_exit_code'] == report['after_exit_code'] == 1
    for c in report['checkpoints']:
        assert (c['added_events'], c['removed_events'], c['changed_rows']) == (1, 0, [])
        assert c['after']['unlinked_events'] == 1


def test_reused_evidence_can_change_a_row_without_changing_that_rows_events(tmp_path, inputs):
    report = review(tmp_path, inputs(after=[event(0), event(1, evidence_sha256=event(0)['evidence_sha256'])]))
    for c in report['checkpoints']:
        assert [(r['ordinal'], r['direct_event_change']) for r in c['changed_rows']] == [(1, False), (2, True)]
        assert [r['change'] for r in c['changed_rows']] == ['indirect', 'evidence fingerprint']
        assert all(r['before']['status'] == 'upheld' and r['after']['status'] != 'upheld' for r in c['changed_rows'])


def test_exact_cancellation_and_ambiguous_replacements(tmp_path, inputs):
    data = inputs(before=[event(0), event(0, available_s=90), event(1), event(1)],
                  after=[event(0, available_s=91), event(0), event(1, available_s=81), event(1, available_s=82)])
    for c in review(tmp_path, data)['checkpoints']:
        assert [r['change'] for r in c['changed_rows']] == ['availability time', 'multiple entries']


@pytest.mark.parametrize('through', [150, 300])
def test_later_arrivals_do_not_backfill_earlier_cutoffs_or_erase_native_gaps(tmp_path, inputs, through):
    report = review(tmp_path, inputs(before=[event(0)], after=[event(0), event(1, available_s=200)], through=through))
    assert report['before_exit_code'] == report['after_exit_code'] == report['exit_code'] == 1
    assert report['history_exit_code'] == int(through == 300)
    for c in report['checkpoints']:
        assert c['added_events'] == int(c['cutoff_s'] == 300)
        assert c['removed_events'] == 0
        assert len(c['changed_rows']) == int(c['cutoff_s'] == 300)


def test_availability_exactly_at_cutoff_is_included(tmp_path, inputs):
    report = review(tmp_path, inputs(before=[event(0)], after=[event(0), event(1, available_s=150)]))
    assert [(c['cutoff_s'], c['added_events']) for c in report['checkpoints']] == [(100, 0), (150, 1)]


@pytest.mark.parametrize('value', [True, False, 151, 301, 50, '150', -1, 150.0])
def test_comparison_boundary_must_be_an_exact_declared_integer_cutoff(tmp_path, inputs, value):
    request, before, after = inputs(through=value)
    raw = encoded(request)
    with pytest.raises(ValueError):
        create_pack(raw, before, after, tmp_path / 'bad', request_sha256=sha(raw))
    assert not (tmp_path / 'bad').exists()


@pytest.mark.parametrize('key', ['request', 'plan_sha256', 'before_sha256', 'after_sha256'])
def test_independently_pinned_request_and_native_roles_are_required(tmp_path, inputs, key):
    request, before, after = inputs(after=[event(0), event(1, outcome='overturned')])
    if key != 'request':
        request[key] = '0' * 64
    raw = encoded(request)
    with pytest.raises(ValueError):
        create_pack(raw, before, after, tmp_path / 'bad', request_sha256='0' * 64 if key == 'request' else sha(raw))


def test_valid_native_packet_with_changed_plan_is_rejected(tmp_path, inputs):
    request, before, after = inputs(drift=True)
    raw = encoded(request)
    with pytest.raises(ValueError):
        create_pack(raw, before, after, tmp_path / 'bad', request_sha256=sha(raw))


@pytest.mark.parametrize('side', ['before', 'after'])
@pytest.mark.parametrize('member', ['plan.json', 'outcomes.json', 'report.json', 'review.html', 'manifest.json', 'extra.json'])
def test_changed_or_extra_native_packet_members_are_rejected(tmp_path, inputs, side, member):
    request, before, after = inputs()
    path = (before if side == 'before' else after) / member
    path.write_bytes((path.read_bytes() if path.exists() else b'{}') + b' ')
    raw = encoded(request)
    with pytest.raises(ValueError):
        create_pack(raw, before, after, tmp_path / 'bad', request_sha256=sha(raw))


@pytest.mark.parametrize('retained', [False, True])
@pytest.mark.parametrize('member', ['report.json', 'review.html', 'manifest.json'])
def test_other_valid_native_outputs_cannot_be_substituted(tmp_path, inputs, retained, member):
    data = inputs(after=[event(0), event(1, outcome='overturned')])
    if retained:
        review(tmp_path, data)
    request, before, after = data
    target = tmp_path / 'revision/after' if retained else after
    (target / member).write_bytes((before / member).read_bytes())
    with pytest.raises(ValueError):
        if retained:
            verify_pack(tmp_path / 'revision', request_sha256=sha(encoded(request)))
        else:
            create_pack(encoded(request), before, after, tmp_path / 'bad', request_sha256=sha(encoded(request)))


@pytest.mark.parametrize('side', ['before', 'after'])
def test_output_must_not_be_nested_in_a_native_input(tmp_path, inputs, side):
    request, before, after = inputs()
    output = (before if side == 'before' else after) / 'nested-output'
    raw = encoded(request)
    with pytest.raises(ValueError):
        create_pack(raw, before, after, output, request_sha256=sha(raw))
    assert not output.exists()


def test_all_retained_members_replay_and_rehashed_forgery_is_rejected(tmp_path, inputs):
    data = inputs(after=[event(0, evidence_sha256=sha(b'changed')), event(1)])
    report = review(tmp_path, data)
    root, pin = tmp_path / 'revision', sha(encoded(data[0]))
    assert {p.name for p in root.iterdir()} == {'request.json', 'before', 'after', 'report.json', 'review.html', 'manifest.json'}
    originals = {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()}
    assert len(originals) == 14
    for name, content in originals.items():
        (root / name).write_bytes(content + b' ')
        with pytest.raises(ValueError):
            verify_pack(root, request_sha256=pin)
        (root / name).write_bytes(content)
    extra = root / 'extra.json'
    extra.write_bytes(b'{}')
    with pytest.raises(ValueError):
        verify_pack(root, request_sha256=pin)
    extra.unlink()
    report['history_exit_code'] = report['exit_code'] = 0
    (root / 'report.json').write_bytes(encoded(report))
    manifest = json.loads(originals[Path('manifest.json')])
    manifest['files_sha256']['report.json'] = sha(encoded(report))
    (root / 'manifest.json').write_bytes(encoded(manifest))
    with pytest.raises(ValueError):
        verify_pack(root, request_sha256=pin)


@pytest.mark.parametrize('location', ['native-root', 'native-file', 'outer-root', 'outer-file'])
def test_symlinks_are_not_verified_as_regular_evidence(tmp_path, inputs, location):
    data = inputs()
    review(tmp_path, data)
    request, before, after = data
    try:
        if location.endswith('root'):
            link = tmp_path / 'linked'
            link.symlink_to(before if location == 'native-root' else tmp_path / 'revision', target_is_directory=True)
        else:
            member = (before if location == 'native-file' else tmp_path / 'revision') / 'report.json'
            target = tmp_path / 'detached-report.json'
            member.rename(target)
            member.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip('symlinks unavailable on this platform')
    with pytest.raises(ValueError):
        if location.startswith('native'):
            create_pack(encoded(request), link if location == 'native-root' else before, after,
                        tmp_path / 'bad', request_sha256=sha(encoded(request)))
        else:
            verify_pack(link if location == 'outer-root' else tmp_path / 'revision', request_sha256=sha(encoded(request)))


def test_six_demonstrations_replay_with_independent_request_pins(tmp_path):
    directory = tmp_path / 'demo'
    create_demo(directory)
    expected = {'reordered': (0, 0, 0, 0), 'later-arrivals': (0, 0, 0, 1),
                'removed-overturn': (0, 1, 1, 1), 'backfilled': (8, 0, 8, 1),
                'offsetting-changes': (2, 2, 2, 1), 'changed-evidence': (1, 1, 1, 1)}
    assert {p.name for p in directory.iterdir() if p.is_dir()} == set(expected)
    for name, (added, removed, changed, code) in expected.items():
        packet = directory / name
        pin = sha((packet / 'request.json').read_bytes())
        report = verify_pack(packet, request_sha256=pin)
        assert report['exit_code'] == code
        assert report['history_exit_code'] == int(bool(added or removed))
        assert [(c['added_events'], c['removed_events'], len(c['changed_rows'])) for c in report['checkpoints']] == [(added, removed, changed)]
        assert main(['outcome-revision', 'verify', str(packet), '--request-sha256', pin]) == code
        assert main(['outcome-revision', 'verify', str(packet), '--request-sha256', '0' * 64]) == 2
    packet = directory / 'changed-evidence'
    pin = sha((packet / 'request.json').read_bytes())
    command = ['outcome-revision', 'create', str(packet / 'request.json'), str(packet / 'before'), str(packet / 'after'),
               '--request-sha256', pin, '--out', str(tmp_path / 'cli-copy')]
    assert main(command) == 1
    assert main(command) == 2
