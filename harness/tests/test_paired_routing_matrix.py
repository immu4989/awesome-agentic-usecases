"""Exercise the checkout-only synthetic interpreter transfer matrix."""

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


SCRIPT = Path(__file__).resolve().parents[2] / 'harness/examples/paired-routing/matrix.py'
pytestmark = pytest.mark.skipif(not SCRIPT.is_file(), reason='trusted checkout matrix is absent')
ENV = {key: os.environ[key] for key in ('SYSTEMROOT',) if key in os.environ}


def execute(arguments, cwd):
    return subprocess.run([sys.executable, '-I', '-B', str(SCRIPT), *arguments], cwd=cwd,
                          env=ENV, capture_output=True, text=True, encoding='utf-8', timeout=40)


def test_real_interpreter_transfers_only_evidence_without_disclosing_paths(tmp_path):
    workspace = tmp_path / 'independent workspace é'
    workspace.mkdir()
    result = execute(['--python', sys.executable], workspace)
    assert result.returncode == 0, (result.stdout, result.stderr)
    report = json.loads(result.stdout)
    assert report['schema'] == 'aau-routing-matrix/1.0' and report['synthetic'] is True
    assert report['approval'] == 'not_assessed' and len(report['versions']) == 1
    assert report['cells'] == [{'sender': 1, 'receiver': 1, 'status': 'verified'}]
    assert all(value not in result.stdout for value in (sys.executable, str(SCRIPT), str(workspace)))
    assert list(workspace.iterdir()) == []


@pytest.mark.parametrize('arguments', [[], ['--python', 'python3'],
    ['--python', sys.executable, '--python', str(Path(sys.executable).resolve())],
    ['--python', sys.executable] * 6, ['--unknown', 'value']])
def test_invalid_controls_refuse_without_matrix(arguments, tmp_path):
    result = execute(arguments, tmp_path)
    assert result.returncode == 2 and result.stdout == ''
    assert list(tmp_path.iterdir()) == []


def test_failed_sender_retains_every_cell(monkeypatch, tmp_path, capsys):
    spec = importlib.util.spec_from_file_location('trusted_routing_matrix', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    interpreters = [tmp_path / name for name in ('first-python', 'second-python')]
    for path in interpreters:
        path.write_text('never executed: replaced by the trusted interpreter', encoding='utf-8')
        path.chmod(0o700)
    real_run = subprocess.run
    failed_senders = []

    def controlled_run(command, **kwargs):
        if Path(command[0]) == interpreters[0] and any(Path(part).name == 'run.py' for part in command[1:]):
            failed_senders.append(1)
            return real_run([sys.executable, '-I', '-B', '-c', 'raise SystemExit(7)'], **kwargs)
        return real_run([sys.executable, *command[1:]], **kwargs)

    monkeypatch.setattr(module.subprocess, 'run', controlled_run)
    result = module.main([part for path in interpreters for part in ('--python', str(path))])
    captured = capsys.readouterr()
    assert result == 1 and failed_senders == [1]
    report = json.loads(captured.out)
    cells = {(row['sender'], row['receiver']): row['status'] for row in report['cells']}
    assert len(report['cells']) == 4 and set(cells) == {(1, 1), (1, 2), (2, 1), (2, 2)}
    assert all(cells[(1, receiver)] == 'unavailable' for receiver in (1, 2))
    assert cells[(2, 1)] == cells[(2, 2)] == 'verified'
    assert all(str(path) not in captured.out for path in interpreters)


def test_receiver_zero_exit_does_not_hide_changed_evidence(monkeypatch, capsys):
    spec = importlib.util.spec_from_file_location('matrix_bad_receipt', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    execute_local = module._execute

    def altered(python, arguments, cwd):
        output = execute_local(python, arguments, cwd)
        if Path(arguments[0]).name == 'replay.py':
            receipt = json.loads(output)
            assert receipt['candidate_exit'] == 1
            receipt['candidate_exit'] = 0
            return json.dumps(receipt)
        return output

    monkeypatch.setattr(module, '_execute', altered)
    assert module.main(['--python', sys.executable]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report['cells'] == [{'sender': 1, 'receiver': 1, 'status': 'failed'}]
