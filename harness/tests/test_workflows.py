import json
from pathlib import Path
import socket
import subprocess

import pytest

from aau_harness.catalog_cli import main
from aau_harness.workflows import ENTRIES, create_workspace, find_workflows, get_workflow


def test_question_search_is_deterministic_and_returns_copies():
    assert len({e['id'] for e in ENTRIES}) == len(ENTRIES)
    assert [e['id'] for e in find_workflows('cost')] == ['lifecycle-costs']
    assert [e['id'] for e in find_workflows('SCAN CHANGE')] == ['scan-change']
    assert find_workflows('does-not-exist') == []
    selected = get_workflow('scan-change')
    selected['tags'].clear()
    assert get_workflow('scan-change')['tags']
    with pytest.raises(ValueError):
        find_workflows('x' * 201)


@pytest.mark.parametrize('entry', ENTRIES, ids=lambda e: e['id'])
def test_guides_include_controls_limits_and_existing_documentation(entry):
    assert entry['receiving_controls'] and entry['human_review_still_required'] and entry['real_evidence_inputs']
    root = Path(__file__).resolve().parents[2]
    filename, _, anchor = entry['documentation'].partition('#')
    text = (root / filename).read_text()
    if anchor:
        import re
        anchors = {re.sub(r'[^a-z0-9 -]', '', line.lstrip('#').strip().lower()).replace(' ', '-')
                   for line in text.splitlines() if line.startswith('#')}
        assert anchor in anchors


@pytest.mark.parametrize('entry', [e for e in ENTRIES if e['installed_demo_available']], ids=lambda e: e['id'])
def test_every_native_command_help_is_real(entry):
    with pytest.raises(SystemExit) as stopped:
        main([*entry['native_demo_command'][1:], '--help'])
    assert stopped.value.code == 0


@pytest.mark.parametrize('entry', [e for e in ENTRIES if e['installed_demo_available']], ids=lambda e: e['id'])
def test_every_fixed_walkthrough_runs_without_network_or_subprocess(tmp_path, monkeypatch, entry):
    def deny(*args, **kwargs):
        raise AssertionError('external action attempted')
    monkeypatch.setattr(socket.socket, 'connect', deny)
    monkeypatch.setattr(subprocess, 'Popen', deny)
    out = tmp_path / entry['id']
    assert create_workspace(entry['id'], out) == 0
    assert (out / 'example').is_dir() and list((out / 'example').iterdir())
    receipt = json.loads((out / 'workflow.json').read_bytes())
    assert receipt['workflow'] == entry and receipt['evidence_acceptance'] == 'not_assessed'
    assert str(tmp_path) not in json.dumps(receipt)
    assert 'native' in (out / 'README.md').read_text()
    with pytest.raises(ValueError, match='output_already_exists'):
        create_workspace(entry['id'], out)


def test_installation_failure_is_propagated_not_promoted_to_success(tmp_path, monkeypatch):
    import aau_harness.self_check as module

    def failed(directory):
        directory.mkdir()
        return {'status': 'expected_behavior_not_observed'}
    monkeypatch.setattr(module, 'create_check', failed)
    assert main(['workflows', 'demo', 'installation', '--out', str(tmp_path / 'failed')]) == 1
    assert json.loads((tmp_path / 'failed/workflow.json').read_bytes())['creation_exit_code'] == 1


def test_search_and_show_work_outside_checkout_and_never_run_a_demo(tmp_path, monkeypatch, capsys):
    import aau_harness.workflows as module
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(module, '_run_demo', lambda *args: pytest.fail('search executed demo'))
    assert main(['workflows', 'list', '--json']) == 0
    document = json.loads(capsys.readouterr().out)
    assert document['count'] == len(ENTRIES)
    assert main(['workflows', 'find', 'cost', '--json']) == 0
    assert json.loads(capsys.readouterr().out)['workflows'][0]['id'] == 'lifecycle-costs'
    assert main(['workflows', 'show', 'accessibility', '--json']) == 0
    assert json.loads(capsys.readouterr().out)['workflow']['installed_demo_available'] is False
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize('identity', ['accessibility', 'vendor-claims', 'signed-artifact', 'exit-rehearsal', 'unknown', '../../escape', 'os.system'])
def test_checkout_only_or_unknown_demo_never_creates_output(tmp_path, identity):
    assert main(['workflows', 'demo', identity, '--out', str(tmp_path / 'output')]) == 2
    assert not (tmp_path / 'output').exists()


def test_existing_directory_and_symlink_are_preserved(tmp_path):
    (tmp_path / 'existing').mkdir()
    (tmp_path / 'existing/keep').write_text('user content')
    (tmp_path / 'linked').symlink_to(tmp_path / 'existing', target_is_directory=True)
    for name in ('existing', 'linked'):
        assert main(['workflows', 'demo', 'scan-change', '--out', str(tmp_path / name)]) == 2
    assert (tmp_path / 'existing/keep').read_text() == 'user content'
