"""Action controls and in-process native gate, using only local synthetic adapter doubles."""

from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import shlex
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

import pytest

from aau_harness import evaluate, run_ci


ROOT = Path(__file__).resolve().parents[2]
ACTION = ROOT / '.github/actions/aau-evaluate'
PRIVATE = 'synthetic-private-input'


@pytest.fixture
def action(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location('evaluate_action_test', ACTION / 'run.py')
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    monkeypatch.setattr(sys, 'path', sys.path.copy())
    for name in ('AAU_MODE', 'AAU_SUITE_SHA256', 'AAU_REVIEW', 'AAU_TIMEOUT', 'AAU_RECEIPT'):
        monkeypatch.delenv(name, raising=False)
    sharing = {'classification': 'synthetic', 'human_review_complete': True,
               **{key: False for key in evaluate.SHARING_EXCLUSIONS}}
    suite = {'suite_version': 'aau-byo-agent-suite/1.0', 'suite_id': 'synthetic-suite', 'sharing': sharing,
             'cases': [{'scenario_id': 'case-one', 'input': {'text': PRIVATE}, 'expected': {'outcome': 'accepted'}}]}
    raw = (json.dumps(suite, indent=2) + '\n').encode()
    source = tmp_path / 'suite.json'
    source.write_bytes(raw)
    output = tmp_path / 'github-output'
    output.touch()
    values = {'GITHUB_ACTION_PATH': str(ACTION), 'GITHUB_WORKSPACE': str(tmp_path),
              'GITHUB_OUTPUT': str(output), 'AAU_SUITE': source.name, 'AAU_ADAPTER_COMMAND': 'trusted-synthetic-adapter'}
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    calls = []
    def factory(command, timeout):
        assert command == 'trusted-synthetic-adapter' and timeout == 30
        def invoke(payload):
            calls.append(payload)
            return evaluate.AdapterResult({'outcome': 'accepted', 'submitted': True}, .125)
        return invoke
    monkeypatch.setattr(evaluate, 'command_adapter', factory)
    def forbidden(*args, **kwargs):
        raise AssertionError('Action test attempted an actual external operation')
    for owner, name in ((socket, 'create_connection'), (socket.socket, 'connect'),
                        (subprocess, 'Popen'), (subprocess, 'run')):
        monkeypatch.setattr(owner, name, forbidden)
    return runner, source, raw, output, calls


def gate(monkeypatch, raw):
    monkeypatch.setenv('AAU_MODE', 'gate')
    monkeypatch.setenv('AAU_SUITE_SHA256', sha256(raw).hexdigest())


def outputs(path):
    return dict(line.split('=', 1) for line in path.read_text().splitlines())


@pytest.mark.parametrize('outcome', ['accepted', 'mismatch'])
def test_default_collection_preserves_completion_exit_and_only_receipt_output(action, monkeypatch, outcome):
    runner, source, _, output, calls = action
    def invoke(payload):
        calls.append(payload)
        return evaluate.AdapterResult({'outcome': outcome, 'submitted': True}, .125)
    monkeypatch.setattr(evaluate, 'command_adapter', lambda *_: invoke)
    assert runner.main() == 0 and len(calls) == 1
    assert outputs(output) == {'receipt': 'aau-agent-receipt.json'}
    assert not (source.parent / 'aau-evaluation-review').exists()
    receipt = json.loads((source.parent / 'aau-agent-receipt.json').read_bytes())
    assert receipt['results'][0]['exact'] is (outcome == 'accepted')


@pytest.mark.parametrize('kind,exit_code,failures,errors', [('pass', 0, 0, 0), ('fail', 1, 1, 0), ('error', 1, 0, 1)])
def test_gate_preserves_findings_outputs_and_exact_native_byte_controls(action, monkeypatch, kind, exit_code, failures, errors):
    runner, source, raw, output, calls = action
    gate(monkeypatch, raw)
    def invoke(payload):
        calls.append(payload)
        return (evaluate.AdapterResult({}, .125, 'adapter-timeout') if kind == 'error' else
                evaluate.AdapterResult({'outcome': 'accepted' if kind == 'pass' else 'other', 'submitted': True}, .125))
    monkeypatch.setattr(evaluate, 'command_adapter', lambda *_: invoke)
    assert runner.main() == exit_code and len(calls) == 1
    values = outputs(output)
    assert set(values) == {'receipt', 'review', 'suite-sha256', 'receipt-sha256', 'exit-code'}
    receipt_raw = (source.parent / values['receipt']).read_bytes()
    assert values['suite-sha256'] == sha256(raw).hexdigest()
    assert values['receipt-sha256'] == sha256(receipt_raw).hexdigest() and values['exit-code'] == str(exit_code)
    review = source.parent / values['review']
    report = run_ci.export_run(raw, receipt_raw, suite_sha256=values['suite-sha256'],
                               receipt_sha256=values['receipt-sha256'], verify=review)
    assert report['counts'] == {'tests': 1, 'failures': failures, 'errors': errors, 'skipped': 0}
    assert report['approval'] == 'not_assessed'
    junit = ElementTree.fromstring((review / 'junit.xml').read_bytes())
    assert len(junit.findall('.//failure')) == failures and len(junit.findall('.//error')) == errors
    assert len(junit.findall('.//testcase')) == 1
    for path in [output, source.parent / values['receipt'], *review.iterdir()]:
        assert PRIVATE not in path.read_text() and 'trusted-synthetic-adapter' not in path.read_text()


def test_suite_is_captured_once_and_same_capture_executes_and_exports(action, monkeypatch):
    runner, source, raw, output, calls = action
    gate(monkeypatch, raw)
    captured = []
    original = runner.capture
    def capture(path):
        result = original(path)
        captured.append((path, result))
        return result
    monkeypatch.setattr(runner, 'capture', capture)
    def factory(*args):
        source.write_bytes(raw.replace(PRIVATE.encode(), b'changed-after-approved-capture'))
        def invoke(payload):
            calls.append(payload)
            return evaluate.AdapterResult({'outcome': 'accepted', 'submitted': True}, .125)
        return invoke
    monkeypatch.setattr(evaluate, 'command_adapter', factory)
    assert runner.main() == 0
    assert captured == [(source, raw)] and calls[0]['input']['text'] == PRIVATE
    assert outputs(output)['suite-sha256'] == sha256(raw).hexdigest()
    assert source.read_bytes() != raw


@pytest.mark.parametrize('name,value', [
    ('AAU_MODE', ''), ('AAU_MODE', 'automatic'), ('AAU_SUITE_SHA256', ''), ('AAU_SUITE_SHA256', '0' * 64),
    ('AAU_SUITE_SHA256', 'f' * 64 + '\nreview=escape'), ('AAU_TIMEOUT', 'nan'), ('AAU_TIMEOUT', '0'),
    ('AAU_TIMEOUT', '301'), ('AAU_ADAPTER_COMMAND', ' '), ('AAU_RECEIPT', '../escape.json'),
    ('AAU_RECEIPT', '/absolute.json'), ('AAU_RECEIPT', 'receipt.json\ninjected=true'),
    ('AAU_RECEIPT', 'suite.json'), ('AAU_RECEIPT', 'review/receipt.json'),
    ('AAU_REVIEW', 'suite.json'), ('AAU_REVIEW', 'aau-agent-receipt.json'), ('AAU_REVIEW', '../escape'),
])
def test_invalid_gate_controls_reject_before_adapter_and_without_outputs(action, monkeypatch, name, value):
    runner, source, raw, output, calls = action
    gate(monkeypatch, raw)
    monkeypatch.setenv(name, value)
    assert runner.main() == 2 and calls == [] and output.read_bytes() == b''
    assert not (source.parent / 'aau-agent-receipt.json').exists()
    assert not (source.parent / 'aau-evaluation-review').exists()


@pytest.mark.parametrize('control', ['pin', 'review'])
def test_collection_cannot_silently_ignore_gate_controls(action, monkeypatch, control):
    runner, _, raw, output, calls = action
    monkeypatch.setenv('AAU_SUITE_SHA256' if control == 'pin' else 'AAU_REVIEW',
                       sha256(raw).hexdigest() if control == 'pin' else 'custom-review')
    assert runner.main() == 2 and not calls and not output.read_bytes()


def test_collection_keeps_nested_receipt_creation_and_overwrite(action, monkeypatch):
    runner, source, _, output, calls = action
    monkeypatch.setenv('AAU_RECEIPT', 'reports/receipt.json')
    assert runner.main() == 0
    receipt = source.parent / 'reports/receipt.json'
    assert receipt.is_file() and outputs(output) == {'receipt': 'reports/receipt.json'}
    receipt.write_text('existing collection output')
    output.write_bytes(b'')
    assert runner.main() == 0 and len(calls) == 2
    assert json.loads(receipt.read_bytes())['scenario_count'] == 1


def test_bad_collection_parent_rejects_before_execution(action, monkeypatch):
    runner, source, _, output, calls = action
    (source.parent / 'not-a-directory').write_text('preserve')
    monkeypatch.setenv('AAU_RECEIPT', 'not-a-directory/receipt.json')
    assert runner.main() == 2 and not calls and not output.read_bytes()


def test_gate_rejects_oversized_case_census_before_execution(action, monkeypatch):
    runner, source, raw, output, calls = action
    value = json.loads(raw)
    value['cases'] = [{**value['cases'][0], 'scenario_id': f'case-{i}'} for i in range(501)]
    changed = json.dumps(value).encode()
    source.write_bytes(changed)
    gate(monkeypatch, changed)
    assert runner.main() == 2 and not calls and not output.read_bytes()


@pytest.mark.parametrize('kind', ['existing-receipt', 'existing-review', 'output-is-suite', 'output-directory', 'symlink-suite', 'duplicate-json'])
def test_refused_sources_and_destinations_cannot_execute(action, monkeypatch, kind):
    runner, source, raw, output, calls = action
    gate(monkeypatch, raw)
    if kind == 'existing-receipt':
        (source.parent / 'aau-agent-receipt.json').write_text('preserve')
    elif kind == 'existing-review':
        (source.parent / 'aau-evaluation-review').mkdir()
    elif kind == 'output-is-suite':
        monkeypatch.setenv('GITHUB_OUTPUT', str(source))
    elif kind == 'output-directory':
        monkeypatch.setenv('GITHUB_OUTPUT', str(source.parent))
    elif kind == 'symlink-suite':
        target = source.with_name('actual.json')
        source.rename(target)
        try:
            source.symlink_to(target)
        except OSError:
            pytest.skip('symlink unavailable')
    else:
        changed = raw.replace(b'{', b'{"cases": [],', 1)
        source.write_bytes(changed)
        monkeypatch.setenv('AAU_SUITE_SHA256', sha256(changed).hexdigest())
    assert runner.main() == 2 and not calls and not output.read_bytes()
    if kind == 'existing-receipt':
        assert (source.parent / 'aau-agent-receipt.json').read_text() == 'preserve'


@pytest.mark.parametrize('mode', ['collect', 'gate'])
def test_workspace_relative_prefix_keeps_existing_suite_and_receipt_paths(action, monkeypatch, mode):
    runner, source, raw, output, calls = action
    if mode == 'gate':
        gate(monkeypatch, raw)
    monkeypatch.setenv('AAU_SUITE', './suite.json')
    monkeypatch.setenv('AAU_RECEIPT', './receipt.json')
    assert runner.main() == 0 and len(calls) == 1
    assert outputs(output)['receipt'] == './receipt.json'
    assert (source.parent / 'receipt.json').is_file()


def test_action_keeps_pinned_install_and_exposes_gate_without_shell_input_interpolation():
    yaml = (ACTION / 'action.yml').read_text()
    assert 'python -m pip install "$GITHUB_ACTION_PATH/../../../harness"' in yaml
    assert 'python -I -B "$GITHUB_ACTION_PATH/run.py"' in yaml
    assert 'default: collect' in yaml
    for field in ('mode', 'suite-sha256', 'review'):
        assert '${{ inputs.' + field + ' }}' in yaml


def test_real_isolated_action_collect_gate_replay_and_preexecution_refusal():
    """Run the checked-in entrypoint, never installation or a live-service adapter."""
    yaml = (ACTION / 'action.yml').read_text()
    assert 'python -I -B "$GITHUB_ACTION_PATH/run.py"' in yaml and 'default: collect' in yaml
    for name, field in {'MODE': 'mode', 'SUITE_SHA256': 'suite-sha256', 'REVIEW': 'review',
                        'SUITE': 'suite', 'RECEIPT': 'receipt', 'TIMEOUT': 'timeout',
                        'ADAPTER_COMMAND': 'adapter-command'}.items():
        assert f'AAU_{name}: ${{{{ inputs.{field} }}}}' in yaml
    adapter = """import json, sys
from pathlib import Path
request = json.load(sys.stdin)
with Path(sys.argv[1]).open('a', encoding='utf-8') as calls:
    calls.write(request['scenario_id'] + '\\n')
print('synthetic-private-stderr', file=sys.stderr)
print(json.dumps({'outcome': request['input']['answer'], 'submitted': True}))
"""
    bootstrap = (f'import sys; sys.path.insert(0, {str(ROOT / "harness/src")!r}); '
                 'from aau_harness.catalog_cli import main; raise SystemExit(main())')
    with TemporaryDirectory(prefix='aau-evaluation-action-real-') as scratch:
        for mode, fail, refused in [('collect', False, False), ('collect', True, False),
                                    ('gate', False, False), ('gate', True, False), ('gate', False, True)]:
            workspace = Path(scratch).resolve() / f'{mode}-{fail}-{refused}'
            workspace.mkdir()
            script, calls = workspace / 'trusted adapter.py', workspace / 'calls.txt'
            script.write_text(adapter, encoding='utf-8')
            # -I and the fixed Action bootstrap must ignore a downstream import candidate.
            shadow = workspace / 'aau_harness'
            shadow.mkdir()
            (shadow / '__init__.py').write_text('raise RuntimeError("downstream import executed")\n')
            sharing = {'classification': 'synthetic', 'human_review_complete': True,
                       **{key: False for key in evaluate.SHARING_EXCLUSIONS}}
            suite = {'suite_version': 'aau-byo-agent-suite/1.0', 'suite_id': 'real-synthetic-action',
                     'sharing': sharing, 'cases': [
                         {'scenario_id': f'case-{i}', 'input': {'answer': 'other' if fail and i == 2 else 'accepted',
                                                              'private': PRIVATE},
                          'expected': {'outcome': 'accepted'}} for i in (1, 2)]}
            raw = (json.dumps(suite) + '\n').encode()
            (workspace / 'suite.json').write_bytes(raw)
            output = workspace / 'github-output'
            output.touch()
            env = {key: os.environ[key] for key in ('SYSTEMROOT',) if key in os.environ}
            env.update(GITHUB_ACTION_PATH=str(ACTION), GITHUB_WORKSPACE=str(workspace), GITHUB_OUTPUT=str(output),
                       AAU_SUITE='suite.json', AAU_RECEIPT='receipt.json', AAU_REVIEW='aau-evaluation-review',
                       AAU_TIMEOUT='5', AAU_MODE=mode, PYTHONPATH=str(workspace),
                       AAU_SUITE_SHA256=('0' * 64 if refused else sha256(raw).hexdigest()) if mode == 'gate' else '',
                       AAU_ADAPTER_COMMAND=shlex.join([sys.executable, '-I', '-B', str(script), str(calls)]))
            result = subprocess.run([sys.executable, '-I', '-B', str(ACTION / 'run.py')], cwd=workspace,
                                    env=env, capture_output=True, text=True, timeout=20)
            expected = 2 if refused else int(mode == 'gate' and fail)
            assert result.returncode == expected, (result.stdout, result.stderr)
            assert PRIVATE not in result.stdout + result.stderr
            assert 'synthetic-private-stderr' not in result.stdout + result.stderr
            receipt, review = workspace / 'receipt.json', workspace / 'aau-evaluation-review'
            if refused:
                assert not calls.exists() and not output.read_bytes() and not receipt.exists() and not review.exists()
                continue
            assert calls.read_text().splitlines() == ['case-1', 'case-2']
            receipt_raw = receipt.read_bytes()
            assert [row['exact'] for row in json.loads(receipt_raw)['results']] == [True, not fail]
            values = outputs(output)
            if mode == 'collect':
                assert values == {'receipt': 'receipt.json'} and not review.exists()
                continue
            assert values['exit-code'] == str(expected) and values['suite-sha256'] == sha256(raw).hexdigest()
            assert values['receipt-sha256'] == sha256(receipt_raw).hexdigest()
            replay = subprocess.run([sys.executable, '-I', '-B', '-c', bootstrap, 'review-ci', 'run',
                                     'suite.json', 'receipt.json', '--suite-sha256', sha256(raw).hexdigest(),
                                     '--receipt-sha256', sha256(receipt_raw).hexdigest(), '--verify', str(review)],
                                    cwd=workspace, env=env, capture_output=True, text=True, timeout=20)
            assert replay.returncode == expected, (replay.stdout, replay.stderr)
            assert calls.read_text().splitlines() == ['case-1', 'case-2'], 'passive replay invoked the adapter'
            report = json.loads((review / 'report.json').read_bytes())
            assert report['counts'] == {'tests': 2, 'failures': int(fail), 'errors': 0, 'skipped': 0}
