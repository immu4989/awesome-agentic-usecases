"""Build-only workbook ZIP retains exact native bytes and meaningful empty folders."""

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
import stat
import subprocess
import zipfile

import pytest

from aau_harness.evaluator_workbook import create_workbook, verify_workbook


BUILDER = Path(__file__).resolve().parents[2] / 'docs/evaluator_workbook_archive.py'
if not BUILDER.is_file():
    pytest.skip('build-only archive helper is not part of an installed wheel', allow_module_level=True)
SPEC = importlib.util.spec_from_file_location('evaluator_workbook_archive', BUILDER)
archive_builder = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(archive_builder)


def deny(*args, **kwargs):
    raise AssertionError('archive creation attempted network or external execution')


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(socket.socket, 'connect', deny)
    monkeypatch.setattr(socket, 'create_connection', deny)
    monkeypatch.setattr(subprocess, 'Popen', deny)
    monkeypatch.setattr(subprocess, 'run', deny)


@pytest.fixture(scope='module')
def prepared(tmp_path_factory):
    directory = tmp_path_factory.mktemp('archive-source') / 'workbook'
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(socket.socket, 'connect', deny)
        patch.setattr(subprocess, 'Popen', deny)
        create_workbook(directory)
    return directory


@pytest.fixture
def copied(prepared, tmp_path):
    return shutil.copytree(prepared, tmp_path / 'workbook')


def test_repeatable_exact_inventory_empty_directory_and_native_extract_replay(prepared, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    first, second = tmp_path / 'first.zip', tmp_path / 'second.zip'
    first_hash = archive_builder.write_archive(prepared, first)
    changed_metadata = shutil.copytree(prepared, tmp_path / 'different-source-path')
    for path in changed_metadata.rglob('*'):
        os.utime(path, (1_600_000_001, 1_600_000_001))
        path.chmod(0o700 if path.is_dir() else 0o600)
    assert archive_builder.write_archive(changed_metadata, second) == first_hash
    assert first.read_bytes() == second.read_bytes()
    assert hashlib.sha256(first.read_bytes()).hexdigest() == first_hash
    prefix = 'evaluator-start/'
    files = {prefix + p.relative_to(prepared).as_posix(): p.read_bytes()
             for p in prepared.rglob('*') if p.is_file()}
    folders = {prefix, *(prefix + p.relative_to(prepared).as_posix() + '/'
                        for p in prepared.rglob('*') if p.is_dir())}
    with zipfile.ZipFile(first) as archive:
        assert archive.namelist() == sorted(set(files) | folders)
        assert archive.comment == b'' and archive.testzip() is None
        for info in archive.infolist():
            assert info.date_time == (1980, 1, 1, 0, 0, 0)
            assert info.compress_type == zipfile.ZIP_STORED and info.create_system == 3
            assert info.extra == info.comment == b'' and info.flag_bits == 0
            assert stat.S_IFMT(info.external_attr >> 16) == (stat.S_IFDIR if info.is_dir() else stat.S_IFREG)
            assert archive.read(info) == (b'' if info.is_dir() else files[info.filename])
        missing = prefix + 'grader-exposure/missing-history/exposure/history/'
        assert missing in folders and archive.getinfo(missing).is_dir()
        archive.extractall(tmp_path / 'extracted')  # Only the inspected, locally generated archive.
    extracted = tmp_path / 'extracted/evaluator-start'
    assert not list((extracted / 'grader-exposure/missing-history/exposure/history').iterdir())
    workbook = verify_workbook(extracted)
    codes = [e['exit_code'] for lesson in workbook['lessons'] for e in lesson['examples']]
    assert (codes.count(0), codes.count(1)) == (3, 15)


@pytest.mark.parametrize('defect', ['index', 'rehashed-index', 'extra-file', 'extra-directory', 'missing-directory'])
def test_tamper_and_inventory_refused_before_output(copied, tmp_path, defect):
    if defect in ('index', 'rehashed-index'):
        path = copied / 'index.html'
        path.write_bytes(path.read_bytes() + b'\n<!-- tampered -->\n')
        if defect == 'rehashed-index':
            manifest = copied / 'manifest.json'
            value = json.loads(manifest.read_bytes())
            value['files_sha256']['index.html'] = hashlib.sha256(path.read_bytes()).hexdigest()
            manifest.write_text(json.dumps(value), encoding='utf-8')
    elif defect == 'extra-file':
        (copied / 'case-mix/reversal/supplied.py').write_text('raise RuntimeError("must never run")')
    elif defect == 'extra-directory':
        (copied / 'case-mix/reversal/unrequested').mkdir()
    else:
        (copied / 'grader-exposure/missing-history/exposure/history').rmdir()
    target = tmp_path / 'rejected.zip'
    with pytest.raises((ValueError, OSError)):
        archive_builder.write_archive(copied, target)
    assert not target.exists()


@pytest.mark.parametrize('member', ['index.html', 'case-mix', 'grader-exposure/missing-history/exposure/history'])
def test_member_links_are_refused(copied, tmp_path, member):
    path = copied / member
    destination = tmp_path / 'displaced'
    path.rename(destination)
    try:
        path.symlink_to(destination, target_is_directory=destination.is_dir())
    except (OSError, NotImplementedError):
        pytest.skip('symlinks unavailable')
    with pytest.raises((ValueError, OSError)):
        archive_builder.write_archive(copied, tmp_path / 'linked.zip')
    assert not (tmp_path / 'linked.zip').exists()


@pytest.mark.skipif(not hasattr(os, 'mkfifo'), reason='FIFO unavailable')
def test_special_member_refused_without_opening(copied, tmp_path):
    path = copied / 'index.html'
    path.unlink()
    os.mkfifo(path)
    with pytest.raises((ValueError, OSError)):
        archive_builder.write_archive(copied, tmp_path / 'fifo.zip')
    assert not (tmp_path / 'fifo.zip').exists()


def test_existing_nested_and_symlink_targets_refused(prepared, tmp_path):
    target = tmp_path / 'existing.zip'
    target.write_bytes(b'preserve existing output')
    with pytest.raises((ValueError, OSError)):
        archive_builder.write_archive(prepared, target)
    assert target.read_bytes() == b'preserve existing output'
    with pytest.raises((ValueError, OSError)):
        archive_builder.write_archive(prepared, prepared / 'nested.zip')
    assert not (prepared / 'nested.zip').exists()
    link = tmp_path / 'output-link.zip'
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip('symlinks unavailable')
    with pytest.raises((ValueError, OSError)):
        archive_builder.write_archive(prepared, link)
    assert target.read_bytes() == b'preserve existing output'
