"""Test the paired receiver from a clean working directory and challenge the full inventory."""

from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / 'tools/replay_pilot_pair.py'
EMPTY = 'workbook/grader-exposure/missing-history/exposure/history'
pytestmark = pytest.mark.skipif(sys.version_info < (3, 11) or not SCRIPT.is_file(),
                                reason='trusted pilot replay source and Python 3.11+ required')


def command(root, out='meeting'):
    return ['receive', '--guide', str(root / 'guide.zip'), '--workbook', str(root / 'workbook.zip'),
            '--out', str(root / out)]


def isolated(root, args):
    guard = """
import runpy, sys, zipfile
def deny(*args, **kwargs):
    raise AssertionError('unexpected extraction, network or process')
def audit(event, args):
    if event.startswith('socket.') or event in ('subprocess.Popen', 'os.system'):
        deny()
sys.addaudithook(audit)
zipfile.ZipFile.extract = zipfile.ZipFile.extractall = deny
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name='__main__')
"""
    result = subprocess.run([sys.executable, '-I', '-B', '-S', '-c', guard, str(SCRIPT), *args],
                            capture_output=True, text=True, timeout=90, cwd=root)
    assert result.returncode == 0 and not result.stderr, (result.stdout, result.stderr)
    assert '30 guide' in result.stdout and '18 workbook' in result.stdout
    assert str(root) not in result.stdout


@pytest.fixture(scope='module')
def delivery(tmp_path_factory):
    root = tmp_path_factory.mktemp('private-marker').resolve()
    spec = importlib.util.spec_from_file_location('pair_receiver', SCRIPT)
    receiver = importlib.util.module_from_spec(spec)
    previous = sys.path[:]
    try:
        spec.loader.exec_module(receiver)
        snapshot = receiver._expected()
        from aau_harness.workbook_archive import verify_archive
    finally:
        sys.path[:] = previous
    for key, data in snapshot[3].items():
        (root / f'{key}.zip').write_bytes(data)
    # Both standalone native verifiers must recognize the originals as well.
    assert receiver.pilot_field_guide.main(['verify', str(root / 'guide.zip')]) == 0
    assert verify_archive(root / 'workbook.zip')['examples'] == 18
    (root / 'pilot_field_guide.py').write_bytes(b'raise RuntimeError("private-marker")')
    isolated(root, command(root))
    isolated(root, ['verify-folder', 'meeting'])
    return root, receiver, snapshot


@pytest.fixture
def replay(delivery, monkeypatch):
    # The real isolated receive and verification above both regenerated from source.
    # Reuse those trusted expectations only to exercise filesystem failures cheaply.
    root, receiver, snapshot = delivery
    monkeypatch.setattr(receiver, '_expected', lambda: snapshot)
    return root, receiver


def refuse(receiver, args, capsys):
    assert receiver.main(args) == 2
    result = capsys.readouterr()
    assert not result.out and result.err == receiver.ERROR + '\n'


def test_rebuilt_pair_is_deterministic_and_preserves_flagged_examples(replay, tmp_path):
    root, receiver = replay
    first, second = root / 'meeting', tmp_path.resolve() / 'another'
    assert receiver.main(command(root, second)) == 0

    def inventory(folder):
        return {p.relative_to(folder): p.read_bytes() if p.is_file() else None for p in folder.rglob('*')}

    assert inventory(first) == inventory(second)
    assert {p.name for p in first.iterdir()} == {'guide', 'workbook', 'receipt.json'}
    assert (first / 'guide/START_HERE.html').is_file() and (first / 'workbook/index.html').is_file()
    assert not list((first / EMPTY).iterdir())
    receipt = json.loads((first / 'receipt.json').read_bytes())
    assert receipt['synthetic'] is True and receipt['schema'] == 'aau-pilot-pair/1.0'
    assert receipt['publisher_authentication'] == receipt['evidence_acceptance'] == 'not_assessed'
    for key, count, clean in (('guide', 30, 8), ('workbook', 18, 3)):
        data = (root / f'{key}.zip').read_bytes()
        assert receipt[key] == {'archive_sha256': sha256(data).hexdigest(), 'archive_bytes': len(data),
                                'examples': count, 'native_exit_counts': {'0': clean, '1': count - clean}}


@pytest.mark.parametrize('key,other', [('guide', 'workbook'), ('workbook', 'guide')])
@pytest.mark.parametrize('change', ['flip', 'substitute'])
def test_both_archives_must_match_before_creating_anything(replay, tmp_path, key, other, change, capsys, monkeypatch):
    root, receiver = replay
    base = tmp_path.resolve()
    bad = base / 'private-marker.zip'
    payload = bytearray((root / f'{key}.zip').read_bytes())
    payload[len(payload) // 2] ^= 1
    bad.write_bytes(payload if change == 'flip' else (root / f'{other}.zip').read_bytes())
    (base / 'SHA256SUMS').write_text(sha256(bad.read_bytes()).hexdigest() + '  private-marker.zip\n')
    args = command(root, base / 'meeting')
    args[args.index('--' + key) + 1] = str(bad)
    monkeypatch.setattr(receiver, '_publish', lambda *a: pytest.fail('invalid pair reached publication'))
    refuse(receiver, args, capsys)
    assert not (base / 'meeting').exists()


@pytest.mark.parametrize('member', ['receipt.json', 'guide/evidence/access/retry-shift/review/report.json',
                                    'workbook/case-mix/reversal/review.html', EMPTY, 'extra'])
def test_folder_replay_requires_exact_members_and_bytes_without_repair(replay, tmp_path, member, capsys):
    root, receiver = replay
    folder = shutil.copytree(root / 'meeting', tmp_path.resolve() / 'private-marker')
    target = folder / member
    if member == EMPTY:
        target.rmdir()
    elif member == 'extra':
        target.mkdir()
    else:
        target.write_bytes(target.read_bytes() + b' ')
    refuse(receiver, ['verify-folder', str(folder)], capsys)
    if member == EMPTY:
        assert not target.exists()
    elif member == 'extra':
        assert target.is_dir()
    else:
        assert target.read_bytes().endswith(b' ')


def test_overwrite_traversal_and_repeated_options_refused(replay, tmp_path, capsys):
    root, receiver = replay
    base = tmp_path.resolve()
    occupied = base / 'occupied'
    occupied.mkdir()
    refuse(receiver, command(root, occupied), capsys)
    assert not list(occupied.iterdir())
    args = command(root, base / 'meeting')
    for index in (2, 4, 6):
        changed = args.copy()
        path = Path(args[index])
        changed[index] = str(path.parent / 'meeting' / '..' / path.name)
        refuse(receiver, changed, capsys)
        refuse(receiver, [*args, args[index - 1], args[index]], capsys)
    refuse(receiver, ['verify-folder', str(root / 'meeting/../meeting')], capsys)
    assert not (base / 'meeting').exists()


def test_links_cannot_substitute_for_either_archive_or_verified_content(replay, tmp_path, capsys):
    root, receiver = replay
    base = tmp_path.resolve()
    try:
        (base / 'private-marker').symlink_to(root, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip('directory symlinks unavailable')
    refuse(receiver, command(base / 'private-marker', base / 'meeting'), capsys)
    refuse(receiver, command(root, base / 'private-marker' / 'fresh'), capsys)
    assert not (root / 'fresh').exists()
    for key in ('guide', 'workbook'):
        link = base / key
        link.symlink_to(root / (key + '.zip'))
        args = command(root, base / 'meeting')
        args[args.index('--' + key) + 1] = str(link)
        refuse(receiver, args, capsys)
    folder = shutil.copytree(root / 'meeting', base / 'meeting')
    (folder / EMPTY).rmdir()
    (folder / EMPTY).symlink_to(root / 'meeting' / EMPTY, target_is_directory=True)
    refuse(receiver, ['verify-folder', str(folder)], capsys)
    assert (folder / EMPTY).is_symlink()


def test_even_identical_hardlinked_download_is_not_a_standalone_file(replay, tmp_path, capsys):
    root, receiver = replay
    base = tmp_path.resolve()
    source = shutil.copyfile(root / 'workbook.zip', base / 'private-marker.zip')
    try:
        os.link(source, base / 'workbook.zip')
    except (OSError, NotImplementedError):
        pytest.skip('file hardlinks unavailable')
    args = command(root, base / 'meeting')
    args[4] = str(base / 'workbook.zip')
    refuse(receiver, args, capsys)
    assert not (base / 'meeting').exists()


@pytest.mark.parametrize('step', ['report', 'receipt', 'collision'])
def test_failed_readback_rolls_back_only_its_own_files(replay, tmp_path, monkeypatch, step, capsys):
    root, receiver = replay
    output = tmp_path.resolve() / 'private-marker'
    receipt = output / 'receipt.json'
    original = receiver._read
    reached = []

    def fault(path, maximum):
        if path == output / 'workbook/index.html':
            assert not receipt.exists() and (output / 'guide/START_HERE.html').is_file()
            if step == 'report':
                reached.append(step)
                raise OSError('private-marker')
            if step == 'collision':
                reached.append(step)
                receipt.write_bytes(b'another writer')
        if path == receipt and step == 'receipt':
            reached.append(step)
            raise OSError('private-marker')
        return original(path, maximum)

    monkeypatch.setattr(receiver, '_read', fault)
    refuse(receiver, command(root, output), capsys)
    assert reached == [step]
    if step == 'collision':
        assert list(output.iterdir()) == [receipt] and receipt.read_bytes() == b'another writer'
    else:
        assert not output.exists()
