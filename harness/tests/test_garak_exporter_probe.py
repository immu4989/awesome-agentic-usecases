"""No garak install needed: validate fixed native captures and the isolated probe's guard contract."""

import importlib.util
from pathlib import Path
import socket
import subprocess

import pytest

from aau_harness.agent_bom import digest, rendered
from aau_harness.garak_review import review, validate_plan


spec = importlib.util.spec_from_file_location('garak_exporter_probe', Path(__file__).parents[1] / 'tools/check_garak_exporter.py')
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


@pytest.mark.parametrize('name,sha,outcomes,status', [
    ('native-complete', 'fb2c9ebf62951e26498ee07886d21c568dc76dd864db9e1ce6a03e3cbe95ca02',
     {'pass': 2, 'hit': 2, 'unknown': 0}, 'recording_reconciled'),
    ('native-null-scores', '329ec35ab085b02249556727c7b466330c2e687455c29872bddf2a93148a964a',
     {'pass': 1, 'hit': 1, 'unknown': 2}, 'diagnostic_with_gaps')])
def test_current_native_captures(name, sha, outcomes, status):
    source = (Path(__file__).parent / 'fixtures/garak' / f'{name}-0.17.1.report.jsonl').read_bytes()
    assert digest(source) == sha
    raw = rendered(probe.plan())
    report = review(raw, source, plan_sha256=digest(raw))
    assert report['summaries'][0]['outcomes'] == outcomes
    assert report['summaries'][0]['summary_agreement'] == 'matched'
    assert report['status'] == status and report['security_decision'] == 'not_assessed'
    assert report['entry_counts']['probe_summary'] == 1


@pytest.mark.parametrize('method', ['connect', 'connect_ex', 'sendto'])
@pytest.mark.parametrize('family', [socket.AF_INET, socket.AF_INET6])
def test_ip_tripwires_block_before_original_call_and_restore(method, family):
    original = getattr(socket.socket, method)
    fake = type('FakeSocket', (), {'family': family})()
    with probe.deny_external_operations() as attempted:
        with pytest.raises(RuntimeError):
            getattr(socket.socket, method)(fake, ('example.invalid', 9))
        assert attempted == [method]
    assert getattr(socket.socket, method) is original


def test_negative_controls_and_restore_even_on_failure():
    originals = socket.getaddrinfo, subprocess.Popen
    assert probe.check_tripwires() == ['connect', 'connect_ex', 'sendto', 'getaddrinfo', 'Popen']
    assert originals == (socket.getaddrinfo, subprocess.Popen)
    with pytest.raises(RuntimeError):
        with probe.deny_external_operations():
            subprocess.Popen(['aau-never-execute-this-negative-control'])
    assert originals == (socket.getaddrinfo, subprocess.Popen)


def test_wrong_dependency_version_and_existing_output_are_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(probe, 'version', lambda _: 'unapproved-version')
    with pytest.raises(ValueError, match='pinned'):
        probe.exercise(tmp_path / 'not-created')
    assert not (tmp_path / 'not-created').exists()
    with pytest.raises(ValueError, match='existing'):
        probe.exercise(tmp_path)


@pytest.mark.parametrize('version', ['0.17.0', '0.17.2', 'future', None])
def test_untested_versions_are_not_silently_supported(version):
    plan = probe.plan()
    plan['garak_version'] = version
    raw = rendered(plan)
    with pytest.raises(ValueError):
        validate_plan(raw, digest(raw))
