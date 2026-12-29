"""Two-pin receipt, replay, and disclosure boundaries for assigned-arm pilot reports."""

from hashlib import sha256
import json
import socket
import subprocess

import pytest

from aau_harness.catalog_cli import main
from aau_harness.pilot_flow import _tipping, create_pack, verify_pack
from aau_harness.pilot_flow_demo import inputs


def pin(raw):
    return sha256(raw).hexdigest()


def test_strict_lead_matches_small_integer_completions_including_ties():
    arms = [{'assigned': n, 'successes': s, 'missing': m}
            for n in range(1, 6) for s in range(n + 1) for m in range(n - s + 1)]
    for a in arms:
        for b in arms:
            scenarios = _tipping({'candidate': a, 'comparator': b})
            assert len(scenarios) == 1 + int(b['missing'] > 0)
            for row, k in zip(scenarios, sorted({0, b['missing']})):
                possible = [j for j in range(a['missing'] + 1)
                            if (a['successes'] + j) * b['assigned'] > (b['successes'] + k) * a['assigned']]
                assert row == {'additional_comparator_successes': k,
                               'minimum_additional_candidate_successes': min(possible, default=None)}


def encode(obj):
    return json.dumps(obj, separators=(',', ':')).encode()


def controls(plan, ledger):
    return {'plan_sha256': pin(plan), 'ledger_sha256': pin(ledger)}


def test_synthetic_workflow_keeps_all_native_findings(tmp_path, monkeypatch):
    def offline(*args, **kwargs):
        pytest.fail('unexpected external activity')
    monkeypatch.setattr(socket.socket, 'connect', offline)
    monkeypatch.setattr(subprocess, 'Popen', offline)
    out = tmp_path / 'synthetic pilots'
    assert main(['pilot-flow', 'demo', '--out', str(out)]) == 0
    saved = json.loads((out / 'controls.json').read_bytes())
    expected = {'attrition': (40, 10, 1), 'complete': (40, 0, 0), 'crossover': (40, 0, 1),
                'no-follow-up': (40, 40, 1), 'reversal': (40, 0, 1), 'unequal': (8, 2, 1)}
    assert set(saved) == set(expected)
    for name, (count, missing, code) in expected.items():
        packet = out / name
        pins = saved[name]
        report = verify_pack(packet, **pins)
        assert report['exit_code'] == code
        assert report['assigned_units'] == count and report['missing_outcomes'] == missing
        assert report['approval'] == 'not_assessed' and report['causal_effect'] == 'not_assessed'
        assert main(['pilot-flow', 'verify', str(packet), '--plan-sha256', pins['plan_sha256'],
                     '--ledger-sha256', pins['ledger_sha256']]) == code
        assert set(p.name for p in packet.iterdir()) == {
            'plan.json', 'ledger.json', 'manifest.json', 'review.html', 'report.json'}
        assert report == json.loads((packet / 'report.json').read_bytes())
        html = (packet / 'review.html').read_text(encoding='utf-8')
        assert 'unit-' not in html and 'unit-' not in json.dumps(report)
        assert '<script' not in html and 'https:' not in html
    assert '−20 to +30 percentage points' in (out / 'attrition/review.html').read_text(encoding='utf-8')
    assert 'at least 5 of 10' in (out / 'attrition/review.html').read_text(encoding='utf-8')
    assert '−100 to +100 percentage points' in (out / 'no-follow-up/review.html').read_text(encoding='utf-8')
    assert main(['pilot-flow', 'demo', '--out', str(out)]) == 2


@pytest.mark.parametrize('error', ['duplicate-person', 'duplicate-observation', 'unknown-person', 'misbound-ledger',
                                   'wrong-definition', 'different-horizon', 'bool-horizon', 'float-horizon',
                                   'bad-id', 'excess-field', 'extra-arm', 'duplicate-key', 'empty-arm',
                                   'bad-outcome', 'numeric-outcome', 'utf16', 'invalid-format', 'missing-receipt'])
def test_bad_inputs_stay_rejected_even_with_new_digests(tmp_path, error):
    plan, ledger = map(json.loads, inputs('complete'))
    people, rows = plan['assignments'], ledger['observations']
    if error == 'duplicate-person':
        people.append(people[0])
    elif error == 'duplicate-observation':
        rows.append(rows[0])
    elif error == 'unknown-person':
        rows[0]['unit_id'] = 'foreign-unit'
    elif error == 'wrong-definition':
        ledger['outcome_definition_sha256'] = 'e' * 64
    elif error == 'different-horizon':
        ledger['follow_up_days'] += 1
    elif error == 'bool-horizon':
        plan['follow_up_days'], ledger['follow_up_days'] = 1, True
    elif error == 'float-horizon':
        plan['follow_up_days'] = 30.0
    elif error == 'bad-id':
        people[0]['unit_id'] = rows[0]['unit_id'] = '<script>'
    elif error == 'excess-field':
        rows[0]['notes'] = 'private'
    elif error == 'extra-arm':
        people[0]['assigned'] = 'third'
    elif error == 'empty-arm':
        for row in people:
            row['assigned'] = 'candidate'
    elif error == 'bad-outcome':
        rows[0]['outcome'] = 'lost'
    elif error == 'numeric-outcome':
        rows[0]['outcome'] = True
    elif error == 'invalid-format':
        ledger['ledger_version'] = 'other'
    elif error == 'missing-receipt':
        del rows[0]['received']
    raw = encode(plan)
    ledger['plan_sha256'] = '0' * 64 if error == 'misbound-ledger' else pin(raw)
    data = encode(ledger)
    if error == 'duplicate-key':
        data = b'{"observations":[],' + data[1:]
    if error == 'utf16':
        data = data.decode().encode('utf-16')
    with pytest.raises(ValueError):
        create_pack(raw, data, tmp_path / 'output', **controls(raw, data))
    assert not (tmp_path / 'output').exists()


@pytest.mark.parametrize('target', ['plan.json', 'ledger.json', 'report.json', 'review.html',
                                     'manifest.json', 'extra.txt', 'empty-folder'])
def test_even_repaired_manifests_cannot_replace_sources_or_reports(tmp_path, target):
    plan, ledger = inputs('attrition')
    out = tmp_path / 'packet'
    pins = controls(plan, ledger)
    create_pack(plan, ledger, out, **pins)
    path = out / target
    if target == 'empty-folder':
        path.mkdir()
    else:
        raw = path.read_bytes() if path.exists() else b''
        if target == 'report.json':
            report = json.loads(raw)
            report['exit_code'] = 0
            raw = encode(report)
        path.write_bytes(raw + b' ')
        if target != 'manifest.json':
            manifest = json.loads((out / 'manifest.json').read_bytes())
            manifest['files_sha256'][target] = pin(path.read_bytes())
            (out / 'manifest.json').write_bytes((json.dumps(manifest, indent=2) + '\n').encode())
    with pytest.raises(ValueError):
        verify_pack(out, **pins)


def test_cli_binds_both_files_replays_and_never_replaces_output(tmp_path, capsys):
    plan, ledger = inputs('complete')
    a, b, out = tmp_path / 'plan-private', tmp_path / 'ledger-private', tmp_path / 'packet'
    a.write_bytes(plan)
    b.write_bytes(ledger)
    flags = ['--plan-sha256', pin(plan), '--ledger-sha256', pin(ledger)]
    command = ['pilot-flow', 'create', str(a), str(b), '--out', str(out)]
    for index in (1, 3):
        bad = flags.copy()
        bad[index] = '0' * 64
        assert main([*command, *bad]) == 2 and not out.exists()
        captured = capsys.readouterr()
        assert not captured.out and 'private' not in captured.err
    assert main([*command, *flags]) == 0
    assert (out / 'plan.json').read_bytes() == plan and (out / 'ledger.json').read_bytes() == ledger
    assert main([*command, *flags]) == 2
    assert main(['pilot-flow', 'verify', str(out), *flags]) == 0
    with pytest.raises(SystemExit) as rejected:
        main(['pilot-flow', 'verify', str(out), *flags, '--ledger-sha256', pin(ledger)])
    assert rejected.value.code == 2
    with pytest.raises(SystemExit) as no_pin:
        main(['pilot-flow', 'verify', str(out), *flags[:2]])
    assert no_pin.value.code == 2


@pytest.mark.parametrize('member', ['plan.json', 'ledger.json', 'report.json'])
def test_links_are_not_regular_deliveries(tmp_path, member):
    plan, ledger = inputs('complete')
    out = tmp_path / 'packet'
    pins = controls(plan, ledger)
    create_pack(plan, ledger, out, **pins)
    original = out / member
    moved = original.rename(tmp_path / 'outside')
    try:
        original.symlink_to(moved)
    except (NotImplementedError, OSError):
        pytest.skip('symlinks unavailable')
    with pytest.raises(ValueError):
        verify_pack(out, **pins)


def test_missing_does_not_become_zero_or_a_smaller_assigned_arm(tmp_path):
    plan, ledger = inputs('complete')
    shorter = json.loads(ledger)
    shorter['observations'] = shorter['observations'][10:]
    data = encode(shorter)
    report = create_pack(plan, data, tmp_path / 'fewer', **controls(plan, data))
    assert (report['assigned_units'], report['missing_outcomes'], report['exit_code']) == (40, 10, 1)
    with pytest.raises(ValueError):
        verify_pack(tmp_path / 'fewer', **controls(plan, ledger))


def test_oversized_census_and_inputs_reject_before_publication(tmp_path):
    plan, ledger = map(json.loads, inputs('complete'))
    plan['assignments'] = [{'unit_id': str(i), 'assigned': ('comparator' if i else 'candidate')}
                           for i in range(10_001)]
    raw = encode(plan)
    ledger.update(plan_sha256=pin(raw), observations=[])
    data = encode(ledger)
    for too_big in (raw, raw + b' ' * 2_000_000):
        with pytest.raises(ValueError):
            create_pack(too_big, data, tmp_path / 'bad', **controls(too_big, data))
    assert not (tmp_path / 'bad').exists()
