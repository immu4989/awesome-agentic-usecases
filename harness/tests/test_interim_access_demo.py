"""Exercise the exact offline guide, including contrasts with the same recorded outcome."""

import json
import shlex

from aau_harness.agent_bom import digest
from aau_harness.catalog_cli import main


def test_alternatives_exercise_distinguishes_missing_time_from_downtime(tmp_path, monkeypatch):
    target = tmp_path / 'alternative access'
    assert main(['interim-access', 'demo', '--out', str(target)]) == 0
    assert main(['interim-access', 'demo', '--out', str(target)]) == 2
    monkeypatch.chdir(target)
    expected_hours = {
        'eight-of-forty': (8, 32, 0, 0), 'unobserved': (8, 0, 32, 0),
        'handoff': (40, 0, 0, 0), 'late-fulfilment': (40, 0, 0, 0),
        'contradiction': (38, 0, 0, 2), 'missing-census': (40, 0, 0, 0),
        'intake-mismatch': (40, 0, 0, 0),
    }
    lines = (target / 'README.txt').read_text(encoding='utf-8').splitlines()
    commands = [shlex.split(line, comments=True) for line in lines if line.startswith('aau ')]
    assert len(commands) == len(expected_hours)
    reports, plans = {}, set()
    for command in commands:
        assert command[:3] == ['aau', 'interim-access', 'verify']
        name = command[3]
        example = target / name
        plan_pin = digest((example / 'plan.json').read_bytes())
        plans.add(plan_pin)
        assert command[4:] == ['--plan-sha256', plan_pin, '--records-sha256',
                              digest((example / 'records.json').read_bytes())]
        assert main(command[1:]) == int(name != 'handoff')
        report = json.loads((example / 'report.json').read_bytes())
        reports[name] = report
        counts = report['counts']
        assert report['equivalent_access'] == report['approval'] == 'not_assessed'
        assert counts['required_task_seconds'] == 40 * 3600
        assert [counts[state + '_task_seconds'] for state in ('covered', 'gap', 'unknown', 'conflict')] == [
            n * 3600 for n in expected_hours[name]]
    assert len(plans) == 1 and set(reports) == set(expected_hours)
    assert reports['eight-of-forty']['requests'] == reports['unobserved']['requests'] == reports['handoff']['requests']
    assert reports['late-fulfilment']['counts']['acknowledgement']['on_time'] == 1
    assert reports['late-fulfilment']['counts']['fulfilment']['late'] == 1
    assert reports['missing-census']['counts']['unverified_request_censuses'] == 1
    assert reports['intake-mismatch']['requests'][0]['intake_availability'] == 'unavailable'
