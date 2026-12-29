"""Exercise source retention, independent pins and the native assigned-arm handoff."""

from hashlib import sha256
import json
import socket
import subprocess

import pytest

from aau_harness.catalog_cli import main
from aau_harness.pilot_flow import verify_pack as verify_comparison
from aau_harness.pilot_window import create_pack, verify_pack
from aau_harness.pilot_window_demo import inputs


def pin(data):
    return sha256(data).hexdigest()


def dump(obj):
    return (json.dumps(obj, indent=2) + '\n').encode()


def controls(raw):
    return {key + '_sha256': pin(data) for key, data in zip(('plan', 'window', 'records'), raw)}


def test_all_examples_rederive_and_replay_with_the_unmodified_native_comparison(tmp_path, monkeypatch):
    def offline(*args, **kwargs):
        pytest.fail('attempted external action')
    monkeypatch.setattr(socket.socket, 'connect', offline)
    monkeypatch.setattr(subprocess, 'Popen', offline)
    dest = tmp_path / 'timelines'
    assert main(['pilot-window', 'demo', '--out', str(dest)]) == 0
    assert main(['pilot-window', 'demo', '--out', str(dest)]) == 2
    pins = json.loads((dest / 'controls.json').read_bytes())
    # Candidate successes, missing, first case reason, exit code. Comparator always has 2/4.
    expected = {'complete': (3, 0, 'fulfilled_at_deadline', 0),
                'late-completion': (1, 0, 'fulfilled_at_deadline', 1),
                'reopened-before': (2, 0, 'not_fulfilled_at_deadline', 1),
                'reopened-after': (3, 0, 'fulfilled_at_deadline', 0),
                'partial': (2, 1, 'partial_coverage', 1),
                'not-due': (2, 1, 'immature_window', 1),
                'closed-only': (2, 1, 'unknown_coverage', 1),
                'late-record': (2, 1, 'unavailable_event', 1)}
    assert pins.keys() == expected.keys()
    for name, (successes, missing, reason, code) in expected.items():
        target = dest / name
        report = verify_pack(target, **pins[name])
        assert report['rows'][0]['reason'] == reason
        assert report['missing_outcomes'] == missing
        assert report['exit_code'] == code
        assert sum(report['reason_counts'].values()) == 8
        assert report['approval'] == 'not_assessed'
        native = verify_comparison(target / 'comparison', plan_sha256=pins[name]['plan_sha256'],
                                   ledger_sha256=report['derived_ledger_sha256'])
        assert report['contrast'] == native['analysis']['contrast']
        assert report['flags'] == native['flags'] and native['exit_code'] == code
        arms = native['analysis']['arms']
        assert arms['candidate']['successes'] == successes and arms['comparator']['successes'] == 2
        assert arms['candidate']['assigned'] == arms['comparator']['assigned'] == 4
        html = (target / 'review.html').read_text(encoding='utf-8')
        assert 'service-00' not in html + json.dumps(report) and 'comparison/review.html' in html
        assert 'https:' not in html and '<script' not in html
    for line in (dest / 'README.txt').read_text().splitlines():
        if line.startswith('aau '):
            argv = line.split()[1:]
            name = argv[2]
            argv[2] = str(dest / name)
            assert main(argv) == expected[name][-1]


def test_cli_needs_three_correct_pins_and_rejects_wrong_packet_without_overwriting(tmp_path, capsys):
    raw = inputs('late-record')
    files = [tmp_path / f'private-{i}' for i in range(3)]
    for path, data in zip(files, raw):
        path.write_bytes(data)
    output = tmp_path / 'review'
    args = ['pilot-window', 'create', *map(str, files), '--out', str(output)]
    flags = [item for name, data in zip(('plan', 'window', 'records'), raw)
             for item in ('--' + name + '-sha256', pin(data))]
    for index in (1, 3, 5):
        wrong = flags.copy()
        wrong[index] = '0' * 64
        assert main([*args, *wrong]) == 2 and not output.exists()
        capture = capsys.readouterr()
        assert not capture.out and 'private-' not in capture.err
    assert main([*args, *flags]) == 1
    assert main([*args, *flags]) == 2
    assert main(['pilot-window', 'verify', str(output), *flags]) == 1
    for extras in (flags[:-2], [*flags, *flags[-2:]]):
        with pytest.raises(SystemExit) as stop:
            main(['pilot-window', 'verify', str(output), *extras])
        assert stop.value.code == 2


def test_source_omissions_crossover_and_unknowns_are_distinct(tmp_path):
    plan, window, raw = inputs('complete')
    data = json.loads(raw)
    rows = data['records']
    rows.pop(0)
    rows[0]['received'] = 'comparator'
    rows[1].update(received='none', available_s=50 * 86400)
    rows.reverse()
    sources = plan, window, dump(data)
    report = create_pack(*sources, tmp_path / 'mixed', **controls(sources))
    assert [r['reason'] for r in report['rows'][:3]] == ['omitted_row', 'fulfilled_at_deadline', 'row_unavailable']
    assert report['rows'][2]['received'] == 'unknown'
    assert 'service_crossover' in report['flags']
    assert report['missing_outcomes'] == 2 and len(report['rows']) == 8
    nested = json.loads((tmp_path / 'mixed/comparison/ledger.json').read_bytes())
    assert len(nested['observations']) == 7
    assert nested['observations'][0]['received'] == 'comparator'


@pytest.mark.parametrize('name', ['window.json', 'records.json', 'comparison/plan.json', 'comparison/ledger.json',
                                  'comparison/report.json', 'comparison/review.html', 'review.html', 'report.json',
                                  'comparison/manifest.json', 'extra-file'])
def test_repaired_manifest_cannot_substitute_sources_or_native_outputs(tmp_path, name):
    raw, root = inputs('complete'), tmp_path / 'packet'
    pins = controls(raw)
    create_pack(*raw, root, **pins)
    member = root / name
    member.write_bytes((member.read_bytes() if member.exists() else b'') + b' ')
    meta = json.loads((root / 'manifest.json').read_bytes())
    meta['files_sha256'][name] = pin(member.read_bytes())
    (root / 'manifest.json').write_bytes(dump(meta))
    with pytest.raises(ValueError):
        verify_pack(root, **pins)


@pytest.mark.parametrize('problem', ['wrong-plan', 'wrong-window', 'no-start', 'duplicate-start', 'bad-start',
                                     'foreign-unit', 'duplicate-unit', 'duplicate-key', 'wrong-endpoint',
                                     'extra-metadata', 'event-budget', 'unit-budget', 'late-start', 'overflow'])
def test_bad_data_with_fresh_pins_is_still_rejected(tmp_path, problem):
    plan, window, records = map(json.loads, inputs('complete'))
    starts, rows = window['starts'], records['records']
    if problem == 'no-start':
        starts.pop()
    if problem == 'duplicate-start':
        starts.append(starts[0])
    if problem == 'bad-start':
        starts[0]['start_s'] = True
    if problem == 'foreign-unit':
        rows[0]['unit_id'] = 'outside'
    if problem == 'duplicate-unit':
        rows.append(rows[0])
    if problem == 'wrong-endpoint':
        window['endpoint'] = 'closed'
    if problem == 'extra-metadata':
        rows[1]['private'] = 123
    if problem == 'late-start':
        starts[0]['start_s'] = window['cutoff_s'] + 1
    if problem == 'overflow':
        starts[0]['start_s'] = window['cutoff_s'] = 253402300799
    if problem in ('event-budget', 'unit-budget'):
        for i in range(31 if problem == 'event-budget' else 501):
            unit = f'added-{i}'
            starts.append({'unit_id': unit, 'start_s': 0})
            plan['assignments'].append({'unit_id': unit, 'assigned': 'candidate'})
            if problem == 'event-budget':
                event = {'kind': 'closed', 'occurred_s': 10, 'available_s': 11}
                rows.append({**rows[0], 'unit_id': unit, 'events': [event] * 100})
    plan = dump(plan)
    window['plan_sha256'] = '0' * 64 if problem == 'wrong-plan' else pin(plan)
    window = dump(window)
    records['window_sha256'] = '0' * 64 if problem == 'wrong-window' else pin(window)
    records = dump(records)
    if problem == 'duplicate-key':
        records = b'{"records":[],' + records[1:]
    raw = plan, window, records
    with pytest.raises(ValueError):
        create_pack(*raw, tmp_path / 'output', **controls(raw))
    assert not (tmp_path / 'output').exists()
