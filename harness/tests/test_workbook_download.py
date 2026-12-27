"""Accept a fixed teaching download before extraction, not a supplied checksum claim."""

from copy import copy
from hashlib import sha256
from io import BytesIO
import importlib.util
import json
from pathlib import Path
import socket
import subprocess
import zipfile

import pytest

from aau_harness.agent_bom import rendered
from aau_harness.catalog_cli import main
from aau_harness.evaluator_workbook import create_workbook


PRODUCER = Path(__file__).resolve().parents[2] / 'docs/evaluator_workbook_archive.py'
if not PRODUCER.is_file():
    pytest.skip('the approved publication producer is checkout-only', allow_module_level=True)


def deny(*args, **kwargs):
    raise AssertionError('download verification attempted network, execution or extraction')


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(socket.socket, 'connect', deny)
    monkeypatch.setattr(socket, 'create_connection', deny)
    monkeypatch.setattr(subprocess, 'Popen', deny)
    monkeypatch.setattr(subprocess, 'run', deny)
    monkeypatch.setattr(zipfile.ZipFile, 'extract', deny)
    monkeypatch.setattr(zipfile.ZipFile, 'extractall', deny)


@pytest.fixture(scope='module')
def published(tmp_path_factory):
    spec = importlib.util.spec_from_file_location('approved_workbook_download_producer', PRODUCER)
    producer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(producer)
    root = tmp_path_factory.mktemp('approved-workbook-download')
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(socket.socket, 'connect', deny)
        patch.setattr(socket, 'create_connection', deny)
        patch.setattr(subprocess, 'Popen', deny)
        create_workbook(root / 'workbook')
        producer.write_archive(root / 'workbook', root / 'published.zip')
    return (root / 'published.zip').read_bytes()


def invoke(path):
    return main(['workflows', 'verify-workbook-archive', str(path)])


def test_published_download_receipt_ignores_sidecar_claims_and_creates_nothing(published, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    delivered = tmp_path / 'renamed-download.zip'
    delivered.write_bytes(published)
    # Neither a mismatching transport checksum nor favorable metadata is a verifier control.
    (tmp_path / 'SHA256SUMS').write_text('0' * 64 + '  renamed-download.zip\n', encoding='ascii')
    (tmp_path / 'build.json').write_text('{"native_exit_counts":{"0":18,"1":0}}', encoding='ascii')
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    assert invoke(delivered) == 0
    receipt = capsys.readouterr().out.lower()
    assert '18' in receipt and '15' in receipt
    assert 'not' in receipt and 'approval' in receipt
    assert before == {p.name: p.read_bytes() for p in tmp_path.iterdir()}


def test_json_receipt_binds_verified_bytes_without_paths_and_rejection_is_silent(published, tmp_path, capsys):
    delivered = tmp_path / 'private-submitted-filename.zip'
    delivered.write_bytes(published)
    args = ['workflows', 'verify-workbook-archive', str(delivered), '--json']
    with zipfile.ZipFile(BytesIO(published)) as trusted:
        manifest_pin = sha256(trusted.read('evaluator-start/manifest.json')).hexdigest()
    assert main(args) == 0
    captured = capsys.readouterr()
    assert captured.err == ''
    assert json.loads(captured.out) == {
        'format': 'aau-workbook-archive-receipt/1.0',
        'archive_sha256': sha256(published).hexdigest(), 'archive_bytes': len(published),
        'workbook_manifest_sha256': manifest_pin, 'profile': 'evaluator-start', 'examples': 18,
        'native_exit_counts': {'0': 3, '1': 15}, 'evidence_acceptance': 'not_assessed',
        'publisher_authentication': 'not_assessed', 'synthetic': True,
    }
    assert str(tmp_path) not in captured.out and delivered.name not in captured.out
    assert delivered.read_bytes() == published and list(tmp_path.iterdir()) == [delivered]
    delivered.write_bytes(b'private-submitted-value-not-a-zip')
    assert main(args) == 2
    captured = capsys.readouterr()
    assert captured.out == ''
    assert 'private-submitted' not in captured.err and str(tmp_path) not in captured.err
    assert 'do not extract' in captured.err and 'trusted source revision' in captured.err
    assert 'output directory' not in captured.err


def test_unverified_folder_gives_recovery_steps_without_echoing_paths(tmp_path, capsys):
    folder = tmp_path / 'private-submitted-folder'
    folder.mkdir()
    assert main(['workflows', 'verify-workbook', str(folder)]) == 2
    captured = capsys.readouterr()
    assert captured.out == '' and not list(folder.iterdir())
    assert 'do not use' in captured.err and 'reverify the original ZIP' in captured.err
    assert 'private-submitted' not in captured.err and str(tmp_path) not in captured.err
    assert 'output directory' not in captured.err


def rewrite(published, defect):
    # Only parse our trusted fixture to construct explicit hostile deliveries; never extract it.
    with zipfile.ZipFile(BytesIO(published)) as original:
        entries = [(copy(info), original.read(info)) for info in original.infolist()]
    if defect == 'repaired-html':
        altered = dict((info.filename, raw) for info, raw in entries)
        name = 'evaluator-start/index.html'
        altered[name] = altered[name].replace(b'Evaluator workbook', b'Evaluator workboox')
        assert altered[name] != dict((info.filename, raw) for info, raw in entries)[name]
        manifest_name = 'evaluator-start/manifest.json'
        manifest = json.loads(altered[manifest_name])
        manifest['files_sha256']['index.html'] = sha256(altered[name]).hexdigest()
        altered[manifest_name] = rendered(manifest)
        entries = [(info, altered[info.filename]) for info, _ in entries]
    elif defect == 'missing-empty-history':
        missing = 'evaluator-start/grader-exposure/missing-history/exposure/history/'
        assert any(info.filename == missing for info, _ in entries)
        entries = [(info, raw) for info, raw in entries if info.filename != missing]
    elif defect == 'repacked-metadata':
        entries[0][0].date_time = (2000, 1, 1, 0, 0, 0)
    output = BytesIO()
    with zipfile.ZipFile(output, 'w') as archive:
        for info, raw in entries:
            archive.writestr(info, raw)
        if defect == 'extra-code':
            archive.writestr('evaluator-start/run.py', b'raise RuntimeError("must never execute")\n')
        elif defect == 'traversal':
            archive.writestr('../escaped.txt', b'must never be extracted')
    return output.getvalue()


@pytest.mark.parametrize('defect', ['repaired-html', 'missing-empty-history', 'extra-code',
                                  'traversal', 'repacked-metadata'])
def test_changed_delivery_rejects_even_with_repaired_transport_checksum(published, tmp_path, defect):
    delivered = tmp_path / 'download.zip'
    raw = rewrite(published, defect)
    assert raw != published
    delivered.write_bytes(raw)
    checksum = f'{sha256(raw).hexdigest()}  download.zip\n'.encode()
    (tmp_path / 'SHA256SUMS').write_bytes(checksum)
    assert invoke(delivered) == 2
    assert delivered.read_bytes() == raw
    assert (tmp_path / 'SHA256SUMS').read_bytes() == checksum
    assert {p.name for p in tmp_path.iterdir()} == {'download.zip', 'SHA256SUMS'}
    assert not (tmp_path.parent / 'escaped.txt').exists()


def test_same_size_modified_input_is_never_opened_as_a_zip(published, tmp_path, monkeypatch):
    raw = published.replace(b'Evaluator workbook', b'Evaluator workboox', 1)
    assert raw != published and len(raw) == len(published)
    delivered = tmp_path / 'changed.zip'
    delivered.write_bytes(raw)
    original_init = zipfile.ZipFile.__init__

    def forbid_received(self, file, *args, **kwargs):
        filename = file if isinstance(file, (str, Path)) else getattr(file, 'name', None)
        if isinstance(filename, (str, Path)) and Path(filename) == delivered:
            deny()
        if isinstance(file, BytesIO) and file.getvalue() == raw:
            deny()
        return original_init(self, file, *args, **kwargs)

    monkeypatch.setattr(zipfile.ZipFile, '__init__', forbid_received)
    assert invoke(delivered) == 2
    assert delivered.read_bytes() == raw


@pytest.mark.parametrize('kind', ['missing', 'empty', 'directory', 'oversized'])
def test_nonregular_missing_or_oversized_input_is_rejected(tmp_path, kind):
    delivered = tmp_path / 'download.zip'
    if kind == 'empty':
        delivered.write_bytes(b'')
    elif kind == 'directory':
        delivered.mkdir()
    elif kind == 'oversized':
        with delivered.open('wb') as stream:
            stream.truncate(64_000_001)  # Sparse fixture; never load the excessive input into memory.
    assert invoke(delivered) == 2
    if kind == 'oversized':
        assert delivered.stat().st_size == 64_000_001


def test_link_to_correct_archive_is_not_an_accepted_delivery(published, tmp_path):
    actual = tmp_path / 'original.zip'
    actual.write_bytes(published)
    link = tmp_path / 'linked.zip'
    try:
        link.symlink_to(actual)
    except (OSError, NotImplementedError):
        pytest.skip('test symlinks unavailable')
    assert invoke(link) == 2
    assert actual.read_bytes() == published and link.is_symlink()


@pytest.mark.parametrize('extra', [['--sha256', '0' * 64], ['--out', 'must-not-create']])
def test_cli_accepts_no_supplied_control_or_output_path(tmp_path, monkeypatch, extra):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as error:
        main(['workflows', 'verify-workbook-archive', 'download.zip', *extra])
    assert error.value.code == 2
    assert not list(tmp_path.iterdir())
