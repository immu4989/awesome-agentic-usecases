"""Unit acceptance route tests; actual no-index installation remains the CI smoke's job."""

import contextlib
import importlib
import io
import json
from pathlib import Path
import socket
import subprocess
import sys

import pytest

from aau_harness.catalog_cli import main as catalog_main


TOOLS = Path(__file__).resolve().parents[1] / 'tools'
sys.path.insert(0, str(TOOLS))
try:
    smoke = importlib.import_module('smoke_offline_kit')
finally:
    sys.path.pop(0)


def _forbidden(*args, **kwargs):
    raise AssertionError('unit acceptance attempted installation or external execution')


def _runner(calls, mutate=None):
    def run(args, expected=0):
        args = [str(value) for value in args[1:]]
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = catalog_main(args)
        assert code == expected, (args, code, expected, output.getvalue())
        calls.append((args, expected))
        if mutate is not None:
            mutate(args, expected)
        return output.getvalue()
    return run


def test_actual_cli_learning_route_retains_verifiable_adverse_examples(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, 'run', _forbidden)
    monkeypatch.setattr(socket.socket, 'connect', _forbidden)
    calls = []
    directory = tmp_path / 'fixtures'
    run = _runner(calls)
    smoke._workflow_smoke(run, ['unit-cli'], directory)
    assert {p.name for p in directory.iterdir()} == {'outcome-revision', 'grader-exposure'}
    assert len(list(directory.glob('*/example/*/review.html'))) == 12
    assert sum(expected == 2 for _, expected in calls) == 20
    assert [args[2] for args, _ in calls if args[:2] == ['workflows', 'find']] == [
        'backfill', 'agreement exposure']
    before = {str(p.relative_to(directory)): p.read_bytes() for p in directory.rglob('*') if p.is_file()}
    for args, expected in list(calls):
        if args[1] == 'verify':
            run(['unit-cli', *args], expected)
    assert before == {str(p.relative_to(directory)): p.read_bytes() for p in directory.rglob('*') if p.is_file()}
    with pytest.raises(FileExistsError):
        smoke._workflow_smoke(run, ['unit-cli'], directory)


@pytest.mark.parametrize('family,variant,field,value', [
    ('outcome-revision', 'changed-evidence', 'history_exit_code', 0),
    ('outcome-revision', 'later-arrivals', 'exit_code', 0),
    ('grader-exposure', 'selective-exclusion', 'holdout_independence', 'verified'),
    ('grader-exposure', 'missing-history', 'exit_code', 0),
])
def test_acceptance_rejects_lost_adverse_meaning(tmp_path, family, variant, field, value):
    # Alter only the test-generated report after its last native verify, to test the
    # acceptance assertions independently of the native verifier's integrity checks.
    def mutate(args, expected):
        if args[:2] == [family, 'verify'] and Path(args[2]).name == variant and expected == 2:
            if family == 'grader-exposure' and args[-1] != '0' * 64:
                return
            path = Path(args[2]) / 'report.json'
            report = json.loads(path.read_bytes())
            report[field] = value
            path.write_text(json.dumps(report), encoding='utf-8')
    with pytest.raises(RuntimeError, match='offline .*lost'):
        smoke._workflow_smoke(_runner([], mutate), ['unit-cli'], tmp_path / 'fixtures')


def test_discovery_mismatch_stops_before_creating_output(tmp_path):
    calls = []
    def run(args, expected=0):
        calls.append(args)
        return json.dumps({'workflows': [], 'workflow': {}})
    with pytest.raises(RuntimeError, match='discovery'):
        smoke._workflow_smoke(run, ['unit-cli'], tmp_path / 'fixtures')
    assert not (tmp_path / 'fixtures').exists()
    assert len(calls) == 2


@pytest.mark.parametrize('target', ['exists', 'file', 'source/new', 'sdist/new', 'wheels/new', 'missing/new'])
def test_bad_destination_stops_before_kit_or_install(tmp_path, monkeypatch, target):
    for name in ('source', 'sdist', 'wheels', 'exists'):
        (tmp_path / name).mkdir()
    (tmp_path / 'file').write_bytes(b'keep')
    monkeypatch.setattr(smoke, 'create_kit', _forbidden)
    monkeypatch.setattr(subprocess, 'run', _forbidden)
    with pytest.raises(ValueError, match='workflow fixtures'):
        smoke.smoke(tmp_path / 'source', tmp_path / 'sdist/a.tar.gz', tmp_path / 'wheels/a.whl',
                    workflow_fixtures=tmp_path / target)
    assert (tmp_path / 'file').read_bytes() == b'keep'


def test_destination_guard_resolves_source_alias_and_rejects_dangling_link(tmp_path):
    source = tmp_path / 'source'
    source.mkdir()
    try:
        (tmp_path / 'alias').symlink_to(source, target_is_directory=True)
        (tmp_path / 'dangling').symlink_to(tmp_path / 'absent', target_is_directory=True)
    except OSError:
        pytest.skip('platform does not permit creating test symlinks')
    for destination in (tmp_path / 'alias/new', tmp_path / 'dangling'):
        with pytest.raises(ValueError, match='workflow fixtures'):
            smoke._fixture_destination(destination, source)
    assert smoke._fixture_destination(tmp_path / 'new', source) == tmp_path / 'new'
    assert smoke._fixture_destination(None, source) is None
    with pytest.raises(ValueError, match='temporary kit'):
        smoke._fixture_destination(tmp_path / 'new', tmp_path)


@pytest.mark.parametrize('option', [False, True])
def test_existing_cli_forwards_optional_destination_only(tmp_path, monkeypatch, option):
    observed = []
    monkeypatch.setattr(smoke, 'smoke', lambda *args, **kwargs: observed.append((args, kwargs)) or {'member_count': 9})
    argv = ['source.tar.gz', 'wheel.whl']
    if option:
        argv += ['--workflow-fixtures', str(tmp_path / 'fixtures')]
    assert smoke.main(argv) == 0
    assert observed[0][1] == {'workflow_fixtures': tmp_path / 'fixtures' if option else None}
