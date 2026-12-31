"""Exercise the passive pilot handoff outside the checkout, without package installs."""
import json
import re
import runpy
import socket
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

import pytest

TOOLS = Path(__file__).resolve().parents[1] / 'tools'
BRIEF = TOOLS / 'pilot_brief.py'
PACK = TOOLS / 'pilot_brief_pack.py'
pytestmark = pytest.mark.skipif(sys.version_info < (3, 11) or not BRIEF.is_file(),
                                reason='standalone pilot brief requires a Python 3.11+ checkout')
CASES = {'tradeoff': 1, 'partial': 1, 'placement': 1, 'consistent': 0}
PAGES = {name + '.html' for name in CASES}
ARCHIVE = 'pilot-brief.zip'


def run(cwd, *args, tool=PACK, expect=0):
    result = subprocess.run([sys.executable, '-I', '-B', '-S', str(tool), *map(str, args)],
                            cwd=cwd, capture_output=True, text=True, timeout=60)
    assert result.returncode == expect, (result.stdout, result.stderr)
    if expect == 2:
        assert not result.stdout and result.stderr
        assert not any(word in result.stderr for word in ('Traceback', str(cwd), 'private-marker'))
    elif tool == PACK or args[0] == 'verify-demo':
        for name, code in CASES.items():
            assert re.search(rf'(?m)^\b{name}\b[^\n]*\b{code}\b', result.stdout)


def files(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob('*') if p.is_file()}


@pytest.fixture(scope='module')
def site(tmp_path_factory):
    root = tmp_path_factory.mktemp('pilot delivery').resolve()
    run(root, 'build', '--out', 'public')
    return root / 'public'


def test_revision_labels_the_site_without_changing_the_archive(site, tmp_path):
    root = tmp_path.resolve()
    revision = 'ab' * 20
    run(root, 'build', '--source-commit', revision, '--out', 'marked')
    before, after = files(site), files(root / 'marked')
    assert revision.encode() in after.pop('index.html')
    assert revision.encode() not in before.pop('index.html')
    assert before == after
    run(root, 'build', '--source-commit', '<invalid>', '--out', 'bad', expect=2)
    assert not (root / 'bad').exists()


def test_reproducible_archive_matches_independent_cli_and_received_folder(site, tmp_path):
    root = tmp_path.resolve()
    run(root, 'build', '--out', 'second build')
    public = files(site)
    assert files(root / 'second build') == public
    assert public.keys() == PAGES | {'index.html', ARCHIVE, 'SHA256SUMS'}
    checksum = sha256(public[ARCHIVE]).hexdigest()
    assert public['SHA256SUMS'] == f'{checksum}  {ARCHIVE}\n'.encode()
    assert checksum.encode() in public['index.html']
    run(root, 'demo', '--out', 'reference', tool=BRIEF)
    run(root, 'preview', '--out', 'pages', tool=BRIEF)
    pages = files(root / 'pages')
    assert pages == {name: public[name] for name in PAGES}

    # Deliver only the ZIP, renamed. Neither a neighboring checksum nor a known filename is needed.
    delivery = root / 'received copy.zip'
    delivery.write_bytes(public[ARCHIVE])
    run(root, 'verify', delivery)
    assert {p.name for p in root.iterdir()} == {'second build', 'reference', 'pages', delivery.name}
    run(root, 'receive', delivery, '--out', 'meeting')
    received = files(root / 'meeting')
    evidence = {'evidence/' + name: data for name, data in files(root / 'reference').items()}
    assert received == {'START_HERE.html': received['START_HERE.html'], **pages, **evidence}
    run(root, 'verify-demo', 'meeting/evidence', tool=BRIEF)
    assert files(root / 'meeting') == received
    with ZipFile(delivery) as archive:
        members = {'pilot-brief/' + name: raw for name, raw in received.items()}
        folders = {'pilot-brief/', 'pilot-brief/evidence/'}
        folders.update(f'pilot-brief/evidence/{case}/{tail}' for case in CASES for tail in ('', 'review/'))
        assert archive.namelist() == sorted(members.keys() | folders)
        assert all(archive.read(name) == raw for name, raw in members.items())
    for name, raw in received.items():
        if name.endswith('.html'):
            assert not re.search(rb'<(?:script|iframe|form|object)\b|\bsrc\s*=|javascript:', raw, re.I)
    for page in PAGES:
        assert f'href="{page}"'.encode() in received['START_HERE.html']


@pytest.mark.parametrize('change', ['report', 'extra', 'invalid', 'trailing'])
def test_repaired_delivery_checksum_is_not_a_trust_anchor(site, tmp_path, change):
    root = tmp_path.resolve()
    incoming = root / 'private-marker.zip'
    if change in ('report', 'extra'):
        with ZipFile(site / ARCHIVE) as source, ZipFile(incoming, 'w') as altered:
            for item in source.infolist():
                data = source.read(item)
                if change == 'report' and item.filename.endswith('placement/review/report.json'):
                    assert json.loads(data)['exit_code'] == 1
                    data = re.sub(rb'("exit_code":\s*)1', rb'\g<1>0', data, count=1)
                    assert json.loads(data)['exit_code'] == 0
                altered.writestr(item, data)
            if change == 'extra':
                altered.writestr('pilot-brief/unexpected.txt', b'not in the agreed inventory')
        with ZipFile(incoming) as valid_zip:
            assert valid_zip.testzip() is None
        if change == 'report':
            assert incoming.stat().st_size == (site / ARCHIVE).stat().st_size
    else:
        incoming.write_bytes(b'invalid zip' if change == 'invalid' else (site / ARCHIVE).read_bytes() + b'x')
    digest = sha256(incoming.read_bytes()).hexdigest()
    (root / 'SHA256SUMS').write_bytes(f'{digest}  {incoming.name}\n'.encode())
    before = files(root)
    run(root, 'verify', incoming, expect=2)
    run(root, 'receive', incoming, '--out', 'private-marker-out', expect=2)
    assert files(root) == before and not (root / 'private-marker-out').exists()


def test_existing_destinations_are_never_reused(site, tmp_path):
    root = tmp_path.resolve()
    existing = root / 'private-marker-existing'
    existing.mkdir()
    (existing / 'keep').write_bytes(b'untouched')
    for args in [('build',), ('receive', site / ARCHIVE)]:
        run(root, *args, '--out', existing, expect=2)
    assert files(existing) == {'keep': b'untouched'}


def test_receiver_only_opens_locally_generated_archives(site, tmp_path, monkeypatch):
    from io import BytesIO

    # Keep the checkout-only entry point's import path local to this test.
    monkeypatch.setattr(sys, 'path', sys.path.copy())
    receive = runpy.run_path(str(PACK))['main']
    original = ZipFile.__init__
    trusted = (site / ARCHIVE).read_bytes()
    unexpected = tmp_path.resolve() / 'wrong.zip'
    unexpected.write_bytes(trusted[:-1] + bytes([trusted[-1] ^ 1]))

    def deny(*args, **kwargs):
        raise AssertionError('unexpected extraction, subprocess or network request')

    def check(self, file, mode='r', *args, **kwargs):
        # The canonical writer checks its own generated bytes in memory. A
        # received filename, file stream or changed byte buffer is never parsed.
        assert isinstance(file, BytesIO)
        if mode == 'r':
            assert file.getvalue() == trusted
        return original(self, file, mode, *args, **kwargs)

    monkeypatch.setattr(ZipFile, '__init__', check)
    monkeypatch.setattr(ZipFile, 'extract', deny)
    monkeypatch.setattr(ZipFile, 'extractall', deny)
    monkeypatch.setattr(socket.socket, 'connect', deny)
    monkeypatch.setattr(socket, 'create_connection', deny)
    monkeypatch.setattr(subprocess, 'Popen', deny)
    target = tmp_path.resolve() / 'fresh'
    assert receive(['receive', str(unexpected), '--out', str(target)]) == 2
    assert not target.exists()
    assert receive(['receive', str(site / ARCHIVE), '--out', str(target)]) == 0
    assert (target / 'START_HERE.html').is_file()


def test_no_symlinked_input_or_output_parent(site, tmp_path):
    root = tmp_path.resolve()
    linked = root / 'private-marker-link.zip'
    folder = root / 'private-marker-folder'
    try:
        linked.symlink_to(site / ARCHIVE)
        folder.symlink_to(root, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip('symlink creation unavailable')
    run(root, 'verify', linked, expect=2)
    run(root, 'receive', site / ARCHIVE, '--out', folder / 'new', expect=2)
    assert not (root / 'new').exists()
