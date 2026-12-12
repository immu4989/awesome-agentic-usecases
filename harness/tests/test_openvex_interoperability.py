"""Runner and extraction contracts; no Go installation or network is required."""

import copy
import importlib.util
import io
import json
from pathlib import Path
from types import SimpleNamespace
import tarfile

import pytest


ROOT = Path(__file__).resolve().parents[2]


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


probe = load(ROOT / 'harness/tools/check_openvex_exports.py', 'openvex_probe_tests')
prepare = load(ROOT / 'harness/compatibility/openvex/prepare.py', 'openvex_prepare_tests')


def response(findings=()):
    errors = sum(row['severity'] == 'error' for row in findings)
    return {'profile': probe.PROFILE, 'valid': errors == 0, 'errors': errors,
            'warnings': len(findings) - errors, 'findings': list(findings)}


def test_actual_export_corpus_keeps_native_and_semantic_assertions_separate():
    cases = probe.corpus()
    assert len(cases) == 21
    assert len({row['name'] for row in cases}) == len(cases)
    actual = cases[:9]
    assert all(row['expectation'] == 'clean' for row in actual)
    assert all(statement['status'] == 'under_investigation'
               for row in actual for statement in row['document']['statements'])
    accepted_claim = cases[-1]
    assert accepted_claim['document']['statements'][0]['status'] == 'fixed'
    assert 'without a fix' in accepted_claim['semantic_note']
    assert accepted_claim['expectation'] == 'clean'


def test_unknown_native_check_is_preserved_not_silently_filtered():
    finding = {'severity': 'warning', 'check': 'future-upstream-check',
               'path': 'some.field', 'message': 'Needs review', 'future_context': ['retained']}
    document = response([finding])
    observed = probe.check_result(json.dumps(document).encode(), 0)
    assert observed['findings'] == [finding]


@pytest.mark.parametrize('mutation,exit_code', [
    ({'errors': True}, 0), ({'warnings': -1}, 0), ({'valid': False}, 0),
    ({'profile': 'other'}, 0), ({'findings': None}, 0), ({}, 1),
    ({'findings': [{'severity': 'unknown', 'check': 'a', 'message': 'b'}]}, 0),
    ({'findings': [{'severity': 'error', 'check': 'a', 'message': 'b'}]}, 0),
])
def test_inconsistent_native_results_fail_closed(mutation, exit_code):
    document = response() | mutation
    with pytest.raises(ValueError):
        probe.check_result(json.dumps(document).encode(), exit_code)


@pytest.mark.parametrize('raw', [b'not json', b'[]', b'\xff', b'x' * (probe.MAX_BYTES + 1)])
def test_malformed_or_oversized_native_results_fail_closed(raw):
    with pytest.raises(ValueError):
        probe.check_result(raw, 0)


def test_expected_check_must_be_present_not_just_an_unrelated_error():
    case = {'expectation': 'error', 'required_check': 'purl'}
    unrelated = response([{'severity': 'error', 'check': 'timestamp', 'message': 'bad date'}])
    assert not probe.matches(case, unrelated)


def fake_runner(tmp_path, monkeypatch, native, expectation='clean'):
    binary = tmp_path / 'reviewed-helper'
    binary.write_bytes(b'test stub; subprocess is replaced')
    binary.chmod(0o700)
    identity = {'profile': probe.PROFILE, 'library': probe.LIBRARY, 'version': probe.VERSION,
                'module_sum': probe.MODULE_SUM, 'go_version': 'go1.25.9'}
    calls = []

    def invoke(command, **kwargs):
        calls.append((command, kwargs))
        document = identity if '--version' in command else native
        code = 0 if '--version' in command else (1 if native['errors'] else 0)
        return SimpleNamespace(returncode=code, stdout=json.dumps(document).encode(), stderr=b'')

    monkeypatch.setattr(probe.subprocess, 'run', invoke)
    monkeypatch.setattr(probe, 'corpus', lambda: [{'name': 'local', 'document': {'inert': True},
        'expectation': expectation, 'required_check': None, 'semantic_note': None}])
    return binary, identity, calls


def test_runner_strips_credentials_retains_raw_sources_and_refuses_overwrite(tmp_path, monkeypatch):
    monkeypatch.setenv('OPENAI_API_KEY', 'unused-test-secret')
    binary, _, calls = fake_runner(tmp_path, monkeypatch, response())
    output = tmp_path / 'results'
    assert probe.run(binary, output) == 0
    assert set(path.name for path in output.iterdir()) == {'compatibility.json', 'local.openvex.json'}
    for _, call in calls:
        assert call['env']['GOPROXY'] == call['env']['GOSUMDB'] == 'off'
        assert call['env']['GOTOOLCHAIN'] == 'local'
        assert 'OPENAI_API_KEY' not in call['env']
    with pytest.raises(ValueError, match='new directory'):
        probe.run(binary, output)


def test_failed_expectation_still_saves_all_findings(tmp_path, monkeypatch):
    native = response([{'severity': 'warning', 'check': 'unexpected', 'message': 'Still visible'}])
    binary, _, _ = fake_runner(tmp_path, monkeypatch, native)
    output = tmp_path / 'results'
    assert probe.run(binary, output) == 1
    report = json.loads((output / 'compatibility.json').read_text())
    assert report['cases'][0]['native_result'] == native
    assert report['expectations_met'] == 0


def test_wrong_library_rejected_before_emitting_results(tmp_path, monkeypatch):
    binary, identity, _ = fake_runner(tmp_path, monkeypatch, response())
    identity['version'] = 'v0.2.9'
    with pytest.raises(ValueError, match='identity mismatch'):
        probe.run(binary, tmp_path / 'results')
    assert not (tmp_path / 'results').exists()


def test_symbolic_output_and_helper_are_rejected(tmp_path, monkeypatch):
    binary, _, _ = fake_runner(tmp_path, monkeypatch, response())
    output = tmp_path / 'output'
    output.symlink_to(tmp_path / 'not-created')
    with pytest.raises(ValueError, match='new directory'):
        probe.run(binary, output)
    helper = tmp_path / 'linked-helper'
    helper.symlink_to(binary)
    with pytest.raises(ValueError, match='regular executable'):
        probe.run(helper, tmp_path / 'results')


def archive_file(tmp_path, name, kind=tarfile.REGTYPE):
    archive = tmp_path / 'toolchain.tar.gz'
    with tarfile.open(archive, 'w:gz') as stream:
        member = tarfile.TarInfo(name)
        member.type = kind
        member.mode = 0o755
        member.size = 4 if kind == tarfile.REGTYPE else 0
        stream.addfile(member, io.BytesIO(b'test') if member.size else None)
    return archive


@pytest.mark.parametrize('name,kind', [('go/../outside', tarfile.REGTYPE),
    ('/absolute', tarfile.REGTYPE), ('other/file', tarfile.REGTYPE),
    ('go/link', tarfile.SYMTYPE), ('go/hard-link', tarfile.LNKTYPE)])
def test_toolchain_extraction_rejects_unsafe_members(tmp_path, name, kind):
    archive = archive_file(tmp_path, name, kind)
    with pytest.raises(ValueError, match='archive member'):
        prepare.extract(archive, tmp_path / 'extracted')


def test_toolchain_extraction_only_creates_reviewed_regular_paths(tmp_path):
    archive = archive_file(tmp_path, 'go/bin/go')
    destination = tmp_path / 'extracted'
    prepare.extract(archive, destination)
    assert (destination / 'go/bin/go').read_bytes() == b'test'
    assert (destination / 'go/bin/go').stat().st_mode & 0o111


def test_preparation_refuses_existing_or_unsupported_destination(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match='new directory'):
        prepare.prepare(tmp_path)
    monkeypatch.setattr(prepare.platform, 'system', lambda: 'unsupported')
    with pytest.raises(ValueError, match='supports'):
        prepare.prepare(tmp_path / 'tools')
    assert not (tmp_path / 'tools').exists()


def test_semantic_export_failure_prevents_native_acceptance_from_hiding_it(monkeypatch):
    real_loader = probe._module

    def altered_loader(path, name):
        module = real_loader(path, name)
        if path.name == 'aau_fix.py':
            original = module.build_openvex

            def altered(contract, receipt):
                document = copy.deepcopy(original(contract, receipt))
                document['statements'][0]['status'] = 'fixed'
                return document

            module.build_openvex = altered
        return module

    monkeypatch.setattr(probe, '_module', altered_loader)
    with pytest.raises(ValueError, match='inferred impact status'):
        probe.corpus()
