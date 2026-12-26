"""Independent temporal and full-census checks; no live outcomes or model execution."""
from copy import deepcopy
import hashlib
from itertools import product
import json
import socket
import subprocess

import pytest

from aau_harness.catalog_cli import main
from aau_harness.outcome_monitor import create_pack, verify_pack


def raw(value):
    return (json.dumps(value, indent=2, allow_nan=False) + '\n').encode()


def sha(value):
    return hashlib.sha256(value).hexdigest()


def plan():
    return {'plan_version': 'aau-outcome-plan/1.0', 'build_sha256': sha(b'build'),
            'cohort_start_s': 0, 'cohort_end_s': 100, 'followup_s': 100, 'cutoffs_s': [150, 300],
            'decisions': [{'decision_id': f'PRIVATE-d-{i}', 'decision_sha256': sha(f'd{i}'.encode()),
                           'decided_s': when} for i, when in enumerate((10, 90))]}


def event(i, **changes):
    return {'decision_id': f'PRIVATE-d-{i}', 'decision_sha256': sha(f'd{i}'.encode()),
            'evidence_sha256': sha(f'e{i}'.encode()), 'occurred_s': 95, 'available_s': 100,
            'outcome': 'upheld', **changes}


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('unexpected external execution')
    monkeypatch.setattr(socket.socket, 'connect', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    monkeypatch.setattr(subprocess, 'run', forbidden)
    monkeypatch.setattr(subprocess, 'Popen', forbidden)


def review(tmp_path, control, events, name='packet'):
    p, e = raw(control), raw({'format_version': 'aau-outcomes/1.0', 'events': events})
    pins = {'plan_sha256': sha(p), 'outcomes_sha256': sha(e)}
    report = create_pack(p, e, tmp_path / name, **pins)
    assert verify_pack(tmp_path / name, **pins) == report
    assert report['actual_correctness'] == report['approval'] == 'not_assessed'
    assert report['exit_code'] == int(any(c['exit_code'] for c in report['checkpoints']))
    return report, pins


def test_clean_complete_recordings_are_not_actual_correctness(tmp_path):
    control = plan()
    control['decisions'][0]['decided_s'], control['decisions'][1]['decided_s'] = 0, 99
    report, pins = review(tmp_path, control, [event(0, occurred_s=0), event(1, occurred_s=99)])
    assert report['exit_code'] == 0
    for c in report['checkpoints']:
        assert (c['reviewed'], c['upheld'], c['overturned'], c['unknown'], c['late']) == (2, 2, 0, 0, 0)
        assert [r['ordinal'] for r in c['rows']] == [1, 2]
    assert 'PRIVATE-' not in (tmp_path / 'packet/review.html').read_text()
    assert main(['outcome-monitor', 'verify', str(tmp_path / 'packet'), '--plan-sha256', pins['plan_sha256'],
                 '--outcomes-sha256', pins['outcomes_sha256']]) == 0


def test_available_time_not_occurrence_controls_cutoff_and_early_unknown_survives(tmp_path):
    report, _ = review(tmp_path, plan(), [event(0), event(1, occurred_s=95, available_s=190)])
    early, later = report['checkpoints']
    assert (early['reviewed'], early['unknown'], early['pending'], early['overdue']) == (1, 1, 1, 0)
    assert (later['reviewed'], later['unknown'], later['late'], later['exit_code']) == (2, 0, 0, 0)
    assert report['exit_code'] == 1
    html = (tmp_path / 'packet/review.html').read_text(encoding='utf-8')
    assert 'Checkpoints with flags: <strong>1 of 2</strong>' in html
    assert 'No unknown outcomes remain at this cutoff' in html
    assert '0 to 0' not in html and '0 to 1 of 2' in html


def test_unlinked_event_is_visible_even_when_every_planned_decision_is_reviewed(tmp_path):
    report, _ = review(tmp_path, plan(), [event(0), event(1), event(2)])
    assert report['exit_code'] == 1
    assert all(c['unlinked_events'] == 1 and c['unknown'] == 0 and c['reviewed'] == 2
               for c in report['checkpoints'])


@pytest.mark.parametrize('kind', ['repeat', 'conflict', 'reuse', 'wrong-binding', 'predates'])
def test_future_anomalies_do_not_rewrite_earlier_checkpoint(tmp_path, kind):
    base = [event(0), event(1)]
    future = event(0, available_s=250, evidence_sha256=sha(b'future'))
    if kind == 'conflict':
        future['outcome'] = 'overturned'
    elif kind == 'reuse':
        future.update(decision_id='PRIVATE-orphan', evidence_sha256=base[0]['evidence_sha256'])
    elif kind == 'wrong-binding':
        future['decision_sha256'] = sha(b'wrong')
    elif kind == 'predates':
        future['occurred_s'] = 9
    clean, _ = review(tmp_path, plan(), base, 'clean')
    changed, _ = review(tmp_path, plan(), [future, *base], 'changed')
    assert changed['checkpoints'][0] == clean['checkpoints'][0]
    assert changed['checkpoints'][1]['rows'][0]['status'] == 'overdue'
    assert changed['checkpoints'][1]['unknown'] == 1
    assert changed['checkpoints'][1]['unlinked_events'] == int(kind == 'reuse')


@pytest.mark.parametrize('kind,unknown,unlinked', [('duplicate', 1, 0), ('reused', 2, 0),
    ('wrong-binding', 1, 0), ('predates', 1, 0), ('unlinked', 1, 1)])
def test_ambiguous_evidence_is_unknown_not_first_or_last_wins(tmp_path, kind, unknown, unlinked):
    events = [event(0), event(1)]
    if kind == 'duplicate':
        events.append(deepcopy(events[0]))
    elif kind == 'reused':
        events[1]['evidence_sha256'] = events[0]['evidence_sha256']
    elif kind == 'wrong-binding':
        events[0]['decision_sha256'] = sha(b'wrong')
    elif kind == 'predates':
        events[0]['occurred_s'] = 9
    else:
        events[0]['decision_id'] = 'PRIVATE-unlinked'
    report, _ = review(tmp_path, plan(), events)
    assert all(c['unknown'] == unknown and c['unlinked_events'] == unlinked for c in report['checkpoints'])


def test_deadline_equality_is_overdue_if_unknown_but_on_time_if_available(tmp_path):
    control = plan()
    control['cutoffs_s'] = [109, 110, 190, 191]
    report, _ = review(tmp_path, control, [], 'unknown')
    assert [(c['pending'], c['overdue']) for c in report['checkpoints']] == [(2, 0), (1, 1), (0, 2), (0, 2)]
    for available, late in ((110, 0), (111, 1)):
        result, _ = review(tmp_path, plan(), [event(0, available_s=available), event(1)], str(available))
        assert all(c['late'] == late and c['unknown'] == 0 for c in result['checkpoints'])


@pytest.mark.parametrize('states', list(product(('upheld', 'overturned', 'unknown'), repeat=3)))
def test_unknown_error_bounds_equal_exhaustive_completions(tmp_path, states):
    control = plan()
    control['decisions'] = [{**event(i), 'decided_s': 10 + i} for i in range(3)]
    control['decisions'] = [{k: row[k] for k in ('decision_id', 'decision_sha256', 'decided_s')}
                            for row in control['decisions']]
    events = [event(i, outcome=state) for i, state in enumerate(states) if state != 'unknown']
    report, _ = review(tmp_path, control, events)
    unknown, errors = states.count('unknown'), states.count('overturned')
    possible = [errors + sum(bits) for bits in product((0, 1), repeat=unknown)]
    for c in report['checkpoints']:
        assert c['error_count_bounds'] == {'lower': min(possible), 'upper': max(possible), 'denominator': 3}
        assert c['observed_error_fraction'] == {'numerator': errors, 'denominator': 3 - unknown,
                                               'value': errors / (3 - unknown) if unknown != 3 else None}


@pytest.mark.parametrize('kind', ['end-boundary', 'before-start', 'duplicate-id', 'duplicate-hash', 'boolean-time',
    'zero-followup', 'duplicate-cutoff', 'reversed-cutoffs', 'early-cutoff', 'extra-key', 'occurred-after-available'])
def test_invalid_schema_or_chronology_is_rejected(tmp_path, kind):
    control, events = plan(), [event(0)]
    if kind in ('end-boundary', 'before-start', 'boolean-time'):
        control['decisions'][0]['decided_s'] = {'end-boundary': 100, 'before-start': -1, 'boolean-time': True}[kind]
    elif kind.startswith('duplicate-') and kind != 'duplicate-cutoff':
        key = 'decision_id' if kind == 'duplicate-id' else 'decision_sha256'
        control['decisions'][1][key] = control['decisions'][0][key]
    elif kind == 'zero-followup':
        control['followup_s'] = 0
    elif kind.endswith('cutoff') or kind == 'reversed-cutoffs':
        control['cutoffs_s'] = {'duplicate-cutoff': [150, 150], 'reversed-cutoffs': [300, 150], 'early-cutoff': [99]}[kind]
    elif kind == 'extra-key':
        events[0]['source_text'] = 'must not be accepted'
    else:
        events[0]['occurred_s'] = 101
    with pytest.raises(ValueError):
        review(tmp_path, control, events)


def test_pins_all_members_replay_and_cli_exits(tmp_path):
    report, pins = review(tmp_path, plan(), [event(0), event(1, outcome='overturned')])
    packet = tmp_path / 'packet'
    assert report['exit_code'] == 1
    originals = {p.name: p.read_bytes() for p in packet.iterdir()}
    assert set(originals) == {'plan.json', 'outcomes.json', 'report.json', 'review.html', 'manifest.json'}
    for name, content in originals.items():
        (packet / name).write_bytes(content + b' ')
        with pytest.raises(ValueError):
            verify_pack(packet, **pins)
        (packet / name).write_bytes(content)
    args = ['--plan-sha256', pins['plan_sha256'], '--outcomes-sha256', pins['outcomes_sha256']]
    assert main(['outcome-monitor', 'verify', str(packet), *args]) == 1
    assert main(['outcome-monitor', 'create', str(packet / 'plan.json'), str(packet / 'outcomes.json'),
                 *args, '--out', str(tmp_path / 'copy')]) == 1
    for key in pins:
        bad = {**pins, key: '0' * 64}
        with pytest.raises(ValueError):
            verify_pack(packet, **bad)
        with pytest.raises(ValueError):
            create_pack(originals['plan.json'], originals['outcomes.json'], tmp_path / 'rejected', **bad)
        assert main(['outcome-monitor', 'verify', str(packet), '--plan-sha256', bad['plan_sha256'],
                     '--outcomes-sha256', bad['outcomes_sha256']]) == 2
