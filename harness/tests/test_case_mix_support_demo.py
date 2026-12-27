"""Exercise the published CLI and the design/evidence distinction in its walkthrough."""

import json
from pathlib import Path
import shlex

from aau_harness.agent_bom import digest
from aau_harness.catalog_cli import main


def test_demo_keeps_scores_constant_and_changes_only_the_declared_evidence(tmp_path, monkeypatch):
    path = tmp_path / 'offline exercise'
    assert main(['case-mix-support', 'demo', '--out', str(path)]) == 0
    original = (path / 'README.txt').read_bytes()
    assert main(['case-mix-support', 'demo', '--out', str(path)]) == 2
    assert (path / 'README.txt').read_bytes() == original
    monkeypatch.chdir(path)
    expected = {'small': ('inconclusive', 1), 'large': ('conditional_increase', 0),
                'fixed-benchmark': ('inference_withheld', 1), 'stopped-early': ('inference_withheld', 1)}
    assert {p.name for p in path.iterdir()} == set(expected) | {'README.txt'}
    commands = [shlex.split(line, comments=True) for line in original.decode().splitlines() if line.startswith('aau ')]
    assert len(commands) == len(expected)
    pins = {}
    for command in commands:
        assert command[:3] == ['aau', 'case-mix-support', 'verify']
        name = command[3]
        status, code = expected[name]
        packet = Path(name)
        pins[name] = (digest((packet / 'plan.json').read_bytes()),
                      digest((packet / 'case-mix/request.json').read_bytes()))
        assert command[4:] == ['--plan-sha256', pins[name][0], '--request-sha256', pins[name][1]]
        assert main(command[1:]) == code
        report = json.loads((packet / 'report.json').read_bytes())
        assert (report['status'], report['exit_code'], report['native_exit_code']) == (status, code, 0)
        html = (packet / 'review.html').read_text(encoding='utf-8')
        assert f'Combined exit: {code}.' in html
        for section in ('fixed', 'conditions', 'limits'):
            assert f'href="#{section}"' in html and f'id="{section}" tabindex="-1"' in html
        assert 'href="case-mix/review.html"' in html and '<script' not in html
        assert report['approval'] == report['precommitment'] == 'not_assessed'
        for row in report['cells']:
            a, b = row['observed']['baseline'], row['observed']['candidate']
            assert a['successes'] * 2 == a['cases'] and b['successes'] * 5 == b['cases'] * 4
        delta = report['fixed_mix']['delta']
        if name == 'small':
            assert delta['lower'] < 0 < delta['upper']
        elif name == 'large':
            assert 0 < delta['lower'] < 0.3 < delta['upper']
        else:
            assert delta is None
    # Only the design changes across each pair; no outcome bytes are needed to pin a design.
    assert pins['small'][1] == pins['stopped-early'][1]
    assert pins['large'][1] == pins['fixed-benchmark'][1]
    assert pins['large'][0] == pins['stopped-early'][0]
    assert pins['small'][0] != pins['stopped-early'][0]
    assert pins['large'][0] != pins['fixed-benchmark'][0]
    for plan, request in [('fixed-benchmark', 'large'), ('large', 'stopped-early')]:
        assert main(['case-mix-support', 'verify', 'large', '--plan-sha256', pins[plan][0],
                     '--request-sha256', pins[request][1]]) == 2
