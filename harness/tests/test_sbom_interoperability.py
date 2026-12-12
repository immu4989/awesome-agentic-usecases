"""Synthetic native-producer replay contracts; no Syft binary or network required."""

import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import tarfile

import pytest


ROOT = Path(__file__).resolve().parents[2]


def load(relative, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


capture = load('harness/compatibility/sbom/capture.py', 'test_sbom_capture')
prepare = load('harness/compatibility/sbom/prepare.py', 'test_sbom_prepare')
receiver = load('harness/tools/check_sbom_receiver.py', 'test_sbom_receiver_probe')
BASELINE = ROOT / 'harness/tests/fixtures/sbom/native-syft-1.57.2'


def test_fixed_inputs_and_configuration_match_reviewed_pins():
    assert capture.digest((capture.HERE / 'syft.yaml').read_bytes()) == capture.CONFIG_SHA256
    for name, pin in capture.INPUTS.items():
        path = capture.FIXTURES / name / 'package-lock.json'
        assert capture.digest(path.read_bytes()) == pin
        assert not list(path.parent.glob('node_modules'))
        assert 'scripts' not in path.read_text()


def test_captured_raw_native_outputs_replay_without_a_producer():
    sources = receiver.read_capture(BASELINE)
    assert list(sources) == list(capture.INPUTS)
    for name, raw in sources.items():
        doc = json.loads(raw)
        assert sorted(row['purl'] for row in doc['components']) == capture.EXPECTED_PURLS[name]
        assert 'lifecycles' not in doc['metadata']
        assert doc['metadata']['component']['type'] == 'file'
        assert doc['serialNumber'].startswith('urn:uuid:')
    assert 'dependencies' not in json.loads(sources['declared-leaf'])
    two = json.loads(sources['two-package'])
    graph = {node['ref']: node['dependsOn'] for node in two['dependencies']}
    leaf_ref = next(row['bom-ref'] for row in two['components'] if row['name'] == 'aau-synthetic-leaf')
    assert leaf_ref not in graph
    assert any(leaf_ref in dependencies for dependencies in graph.values())


def test_native_chain_preserves_direct_not_transitive_edges():
    source = json.loads(receiver.read_capture(BASELINE)['three-package-chain'])
    refs = {row['name']: row['bom-ref'] for row in source['components']}
    graph = {node['ref']: node['dependsOn'] for node in source['dependencies']}
    assert graph[refs['aau-synthetic-app']] == [refs['aau-synthetic-middle']]
    assert graph[refs['aau-synthetic-middle']] == [refs['aau-synthetic-leaf']]
    assert refs['aau-synthetic-leaf'] not in graph


def test_complete_upstream_license_and_preparation_identity_retained():
    receipt = json.loads((BASELINE / 'preparation.json').read_bytes())
    assert capture.digest((BASELINE / 'SYFT-LICENSE').read_bytes()) == receipt['license_sha256']
    assert 'END OF TERMS AND CONDITIONS' in (BASELINE / 'SYFT-LICENSE').read_text()
    assert receipt['source_commit'] == prepare.COMMIT
    assert receipt['version'] == prepare.VERSION
    assert receipt['archive_sha256'] in {row[2] for row in prepare.ARCHIVES.values()}


def test_receiving_plan_is_explicit_and_independent():
    plan = receiver.plan_for('two-package', '2026-12-12T23:59:59Z')
    assert plan['expected_root'] == {'name': 'aau-synthetic-sbom', 'version': '1.0.0',
                                     'purl': None, 'sha256': None}
    assert plan['accepted_lifecycle_phases'] == ['pre-build']
    assert plan['required_component_purls'] == capture.EXPECTED_PURLS['two-package']
    assert plan['dependency_policy'] == 'explicit-direct-lists'
    assert plan['as_of'] == '2026-12-12T23:59:59Z'
    plan['required_component_purls'].clear()
    assert receiver.plan_for('two-package', plan['as_of'])['required_component_purls']
    with pytest.raises(ValueError):
        receiver.plan_for('../arbitrary-directory', plan['as_of'])


def test_child_environment_has_no_inherited_credentials_or_home(tmp_path, monkeypatch):
    monkeypatch.setenv('SYFT_JAVASCRIPT_SEARCH_REMOTE_LICENSES', 'true')
    monkeypatch.setenv('AWS_SECRET_ACCESS_KEY', 'synthetic-secret')
    env = capture.environment(tmp_path)
    assert set(env) == {'PATH', 'LANG', 'TMPDIR'}
    assert 'HOME' not in env and not any(key.startswith('SYFT_') for key in env)


@pytest.mark.parametrize('operation', [prepare.prepare, lambda out: capture.capture(Path('/unused'), out)])
def test_existing_output_is_never_overwritten(tmp_path, operation):
    marker = tmp_path / 'keep.txt'
    marker.write_text('keep')
    with pytest.raises(ValueError, match='new directory'):
        operation(tmp_path)
    assert marker.read_text() == 'keep'


@pytest.mark.parametrize('member_name,kind', [
    ('../escape', 'file'), ('/absolute', 'file'), ('nested/file', 'file'),
    ('syft', 'link'), ('syft', 'directory'), ('back\\slash', 'file'),
])
def test_unsafe_archive_members_are_rejected(tmp_path, member_name, kind):
    archive = tmp_path / 'producer.tar.gz'
    with tarfile.open(archive, 'w:gz') as stream:
        member = tarfile.TarInfo(member_name)
        if kind == 'link':
            member.type = tarfile.SYMTYPE
            member.linkname = '/outside'
        elif kind == 'directory':
            member.type = tarfile.DIRTYPE
        else:
            member.size = 1
        stream.addfile(member, io.BytesIO(b'x') if kind == 'file' else None)
    destination = tmp_path / 'extracted'
    destination.mkdir()
    with pytest.raises(ValueError):
        prepare.extract(archive, destination)
    assert list(destination.iterdir()) == []


def test_duplicate_archive_members_rejected_before_extraction(tmp_path):
    archive = tmp_path / 'producer.tar.gz'
    with tarfile.open(archive, 'w:gz') as stream:
        for name in ('syft', 'syft', 'LICENSE'):
            member = tarfile.TarInfo(name)
            member.size = 1
            stream.addfile(member, io.BytesIO(b'x'))
    destination = tmp_path / 'extracted'
    destination.mkdir()
    with pytest.raises(ValueError):
        prepare.extract(archive, destination)
    assert list(destination.iterdir()) == []


def test_bounded_inputs_reject_links_and_oversize(tmp_path):
    target = tmp_path / 'source'
    target.write_bytes(b'abc')
    link = tmp_path / 'linked'
    link.symlink_to(target)
    with pytest.raises(ValueError):
        capture.bounded(link, 10)
    with pytest.raises(ValueError):
        capture.bounded(target, 2)


@pytest.mark.parametrize('repair_manifest', [False, True])
def test_changed_native_inventory_rejected_even_if_hash_is_repaired(tmp_path, repair_manifest):
    directory = tmp_path / 'changed'
    shutil.copytree(BASELINE, directory)
    path = directory / 'declared-leaf/bom.cdx.json'
    document = json.loads(path.read_bytes())
    document['components'][0]['purl'] = 'pkg:npm/unexpected@9.9.9'
    raw = json.dumps(document).encode()
    path.write_bytes(raw)
    if repair_manifest:
        manifest_path = directory / 'capture.json'
        manifest = json.loads(manifest_path.read_bytes())
        manifest['cases'][0]['cyclonedx_sha256'] = hashlib.sha256(raw).hexdigest()
        manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError):
        receiver.read_capture(directory)


def test_receiver_corpus_replays_raw_bytes_and_retains_gaps(tmp_path):
    assert receiver.run(BASELINE, tmp_path / 'review', '2026-12-12T23:59:59Z') == 0
    report = json.loads((tmp_path / 'review/receiver-check.json').read_bytes())
    assert report['case_count'] == report['expectations_met'] == 5
    assert all(row['report']['exit_code'] == 1 for row in report['cases'])
    assert all(row['schema_validation'] == 'not_performed' for row in report['cases'])
