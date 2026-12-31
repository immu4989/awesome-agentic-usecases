"""Receive only a regenerated trusted workbook, without installing or unpacking a download."""

from hashlib import sha256
from io import BytesIO
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import zipfile

import pytest

from aau_harness import evaluator_workbook, workbook_archive
from aau_harness.evaluator_workbook import create_workbook, verify_workbook


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / 'harness/tools/receive_workbook.py'
PRODUCER = ROOT / 'docs/evaluator_workbook_archive.py'
pytestmark = pytest.mark.skipif(sys.version_info < (3, 11) or not SCRIPT.is_file() or not PRODUCER.is_file(),
                                reason='the checkout-only receiver requires Python 3.11 or newer')
ENV = {key: os.environ[key] for key in ('SYSTEMROOT',) if key in os.environ}


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def deny(*args, **kwargs):
    raise AssertionError('receiving attempted network, external execution, or archive extraction')


def inventory(directory):
    return {path.relative_to(directory).as_posix(): sha256(path.read_bytes()).hexdigest()
            if path.is_file() else None for path in directory.rglob('*')}


@pytest.fixture(scope='module')
def publication(tmp_path_factory):
    directory = tmp_path_factory.mktemp('trusted-workbook-source')
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(socket.socket, 'connect', deny)
        patch.setattr(subprocess, 'Popen', deny)
        create_workbook(directory / 'workbook')
        load(PRODUCER, 'receiver_test_producer').write_archive(directory / 'workbook', directory / 'source.zip')
    return directory


@pytest.fixture(scope='module')
def published(publication):
    return (publication / 'source.zip').read_bytes(), inventory(publication / 'workbook')


@pytest.fixture
def replay_lesson_files(publication, monkeypatch):
    # Only fault-injection tests use this shortcut. Replay local, natively generated
    # lesson inputs, not ZIP members; keep the actual workbook builder and reader.
    def replay(folder):
        shutil.copytree(publication / 'workbook' / folder.name, folder)

    for _, generator, *_ in evaluator_workbook.LESSONS:
        monkeypatch.setattr(generator, 'create_demo', replay)


@pytest.fixture
def delivery(published, tmp_path):
    archive = tmp_path / 'private download é.zip'
    archive.write_bytes(published[0])
    return archive


def execute(archive, directory, *, extra=(), guard=False):
    prefix = []
    if guard:
        prefix = ['-c', (
            "import runpy, sys, zipfile; "
            "sys.addaudithook(lambda event,args: (_ for _ in ()).throw(RuntimeError('offline guard')) "
            "if event.startswith('socket.') or event in ('subprocess.Popen','os.system') else None); "
            "zipfile.ZipFile.extract = zipfile.ZipFile.extractall = "
            "lambda *a,**k: (_ for _ in ()).throw(RuntimeError('extraction guard')); "
            "sys.argv=sys.argv[1:]; runpy.run_path(sys.argv[0],run_name='__main__')"
        )]
    return subprocess.run([sys.executable, '-I', '-B', '-S', *prefix, str(SCRIPT), str(archive),
                           '--out', str(directory), *extra], cwd=archive.parent, env=ENV,
                          capture_output=True, text=True, encoding='utf-8', timeout=60)


def assert_refused(result, archive, directory):
    assert result.returncode == 2 and result.stdout == ''
    assert 'Traceback' not in result.stderr
    assert all(secret not in result.stderr for secret in (str(archive), archive.name, str(directory)))
    assert not directory.exists() and not directory.is_symlink()


@pytest.mark.parametrize('pinned', [False, True])
def test_real_isolated_receive_preserves_full_native_workbook(published, delivery, tmp_path, pinned):
    output = tmp_path / 'local workbook Ω'
    raw, expected = published
    pin = sha256(raw).hexdigest()
    # Adjacent sender claims cannot replace the trusted native comparison or its counts.
    (tmp_path / 'SHA256SUMS').write_text('0' * 64 + '  private download é.zip\n', encoding='utf-8')
    (tmp_path / 'build.json').write_text('{"native_exit_counts":{"0":18,"1":0}}', encoding='utf-8')
    (tmp_path / 'aau_harness.py').write_text('raise RuntimeError("untrusted cwd code")', encoding='utf-8')
    options = ['--json', *(['--expected-sha256', pin] if pinned else [])]
    result = execute(delivery, output, extra=options, guard=pinned)
    assert result.returncode == 0, (result.stdout, result.stderr)
    receipt = json.loads(result.stdout)
    assert receipt == {
        'schema': 'aau-workbook-receive/1.0', 'archive_sha256': pin, 'archive_bytes': len(raw),
        'workbook_manifest_sha256': expected['manifest.json'], 'examples': 18,
        'native_exit_counts': {'0': 3, '1': 15}, 'synthetic': True,
        'supplied_pin': 'matched' if pinned else 'not_supplied',
        'publication': 'rebuilt_from_trusted_source', 'evidence_acceptance': 'not_assessed',
        'publisher_authentication': 'not_assessed',
    }
    assert not any(secret in result.stdout for secret in (str(tmp_path), delivery.name, output.name))
    assert inventory(output) == expected and delivery.read_bytes() == raw
    assert (output / 'grader-exposure/missing-history/exposure/history').is_dir()
    assert not list((output / 'grader-exposure/missing-history/exposure/history').iterdir())
    workbook = verify_workbook(output)
    exits = [example['exit_code'] for lesson in workbook['lessons'] for example in lesson['examples']]
    assert exits.count(0) == 3 and exits.count(1) == 15


@pytest.mark.parametrize('extra', [
    ['--expected-sha256', '0' * 64], ['--expected-sha256', 'g' * 64],
    ['--expected-sha256', 'a' * 63], ['--expected-sha256'],
    ['--expected-sha256', 'a' * 64, '--expected-sha256', 'a' * 64],
])
def test_wrong_malformed_or_ambiguous_pin_never_publishes(delivery, tmp_path, extra):
    output = tmp_path / 'private output'
    assert_refused(execute(delivery, output, extra=extra), delivery, output)


@pytest.mark.parametrize('defect', ['payload', 'metadata'])
def test_modified_download_rejects_even_with_matching_pin_and_sidecar(published, delivery, tmp_path, defect):
    raw = published[0]
    if defect == 'metadata':
        assert raw[-22:-18] == b'PK\x05\x06' and raw[-2:] == b'\0\0'
        changed = raw[:-2] + b'\x01\x00x'  # ZIP comment only; file payloads are unchanged.
    else:
        changed = raw.replace(b'Evaluator workbook', b'Evaluator workboox', 1)
    assert changed != raw
    delivery.write_bytes(changed)
    pin = sha256(changed).hexdigest()
    (tmp_path / 'SHA256SUMS').write_text(pin + '  ' + delivery.name, encoding='utf-8')
    output = tmp_path / 'private output'
    assert_refused(execute(delivery, output, extra=['--json', '--expected-sha256', pin]), delivery, output)
    assert delivery.read_bytes() == changed


@pytest.mark.parametrize('kind', ['empty-directory', 'directory', 'file'])
def test_existing_output_is_never_overwritten(delivery, tmp_path, kind):
    output = tmp_path / 'existing workbook'
    if kind == 'file':
        output.write_bytes(b'existing private bytes')
    else:
        output.mkdir()
        if kind == 'directory':
            (output / 'keep.txt').write_bytes(b'existing private bytes')
    before = output.read_bytes() if output.is_file() else inventory(output)
    result = execute(delivery, output, extra=['--json'])
    assert result.returncode == 2 and result.stdout == ''
    assert (output.read_bytes() if output.is_file() else inventory(output)) == before
    assert 'existing private bytes' not in result.stderr


def test_missing_archive_and_missing_output_parent_refuse_cleanly(delivery, tmp_path):
    output = tmp_path / 'private output'
    missing = tmp_path / 'private missing archive.zip'
    assert_refused(execute(missing, output, extra=['--json']), missing, output)
    nested = tmp_path / 'missing parent' / 'private output'
    assert_refused(execute(delivery, nested, extra=['--json']), delivery, nested)
    assert not nested.parent.exists()


@pytest.mark.parametrize('kind', ['archive', 'archive-parent', 'output', 'output-parent'])
def test_links_do_not_redirect_reads_or_publication(delivery, tmp_path, kind):
    archive, output = delivery, tmp_path / 'new workbook'
    actual = tmp_path / 'real directory'
    actual.mkdir()
    link = tmp_path / 'private link'
    target = delivery if kind == 'archive' else actual
    try:
        link.symlink_to(target, target_is_directory=target.is_dir())
    except (OSError, NotImplementedError):
        pytest.skip('symlinks unavailable')
    if kind == 'archive':
        archive = link
    elif kind == 'archive-parent':
        (actual / 'download.zip').write_bytes(delivery.read_bytes())
        archive = link / 'download.zip'
    elif kind == 'output':
        output = link
    else:
        output = link / 'new workbook'
    result = execute(archive, output, extra=['--json'])
    assert result.returncode == 2 and result.stdout == ''
    assert link.is_symlink() and not (actual / 'new workbook').exists()
    assert set(path.name for path in actual.iterdir()) == ({'download.zip'} if kind == 'archive-parent' else set())


def test_one_captured_download_no_second_read_or_received_zip_parse(delivery, published, tmp_path, monkeypatch):
    receiver = load(SCRIPT, 'trusted_test_workbook_receiver')
    original_download, original_zip = workbook_archive._download, zipfile.ZipFile.__init__
    captured = []

    def changed_after_capture(path):
        raw = original_download(path)
        captured.append(raw)
        path.write_bytes(b'changed after the one approved capture')
        return raw

    def no_incoming_zip(self, file, *args, **kwargs):
        assert not isinstance(file, (str, Path)) or Path(file) != delivery
        assert not isinstance(file, BytesIO) or file.getvalue() != b'changed after the one approved capture'
        return original_zip(self, file, *args, **kwargs)

    monkeypatch.setattr(workbook_archive, '_download', changed_after_capture)
    monkeypatch.setattr(zipfile.ZipFile, '__init__', no_incoming_zip)
    monkeypatch.setattr(zipfile.ZipFile, 'extract', deny)
    monkeypatch.setattr(zipfile.ZipFile, 'extractall', deny)
    monkeypatch.setattr(socket.socket, 'connect', deny)
    monkeypatch.setattr(subprocess, 'Popen', deny)
    output = tmp_path / 'captured workbook'
    render = evaluator_workbook.render_index
    generations = []

    def observe(workbook):
        generations.append((output / 'index.html').is_file())
        return render(workbook)

    monkeypatch.setattr(evaluator_workbook, 'render_index', observe)
    receipt = receiver.receive(delivery, output, expected_sha256=sha256(published[0]).hexdigest())
    # One generation before publication, one independent regeneration on readback.
    assert generations == [False, True]
    assert captured == [published[0]]
    assert receipt['archive_sha256'] == sha256(published[0]).hexdigest()
    assert inventory(output) == published[1]


def test_same_download_rechecked_against_current_source(delivery, tmp_path, monkeypatch, replay_lesson_files):
    receiver = load(SCRIPT, 'receiver_source_changed')
    first, second = tmp_path / 'first', tmp_path / 'second'
    receiver.receive(delivery, first)
    before = inventory(first)
    render = evaluator_workbook.render_index

    def revised(workbook):
        assert not second.exists()  # A stale match must not reach publication.
        return render(workbook) + ' revised'

    monkeypatch.setattr(evaluator_workbook, 'render_index', revised)
    with pytest.raises(ValueError):
        receiver.receive(delivery, second)
    assert not second.exists() and inventory(first) == before


@pytest.mark.parametrize('fault', ['changed-page', 'extra-file', 'missing-history'])
def test_reference_drift_after_encoding_stops_before_publication(
        delivery, tmp_path, monkeypatch, replay_lesson_files, fault):
    receiver = load(SCRIPT, 'receiver_reference_drift')
    encode = workbook_archive.canonical_bytes
    attempts = []

    def drift(files, directories):
        original = encode(files, directories)
        if fault == 'changed-page':
            files['index.html'] += b' '
        elif fault == 'extra-file':
            files['unlisted.json'] = b'{}'
        else:
            directories.remove('grader-exposure/missing-history/exposure/history')
        attempts.append(fault)
        return original

    def refuse_publication(*args, **kwargs):
        raise AssertionError('a changed reconstruction reached publication')

    monkeypatch.setattr(workbook_archive, 'canonical_bytes', drift)
    monkeypatch.setattr(receiver, '_publish', refuse_publication)
    with pytest.raises(ValueError):
        receiver.receive(delivery, tmp_path / 'new')
    assert attempts == [fault] and not (tmp_path / 'new').exists()


@pytest.mark.parametrize('fault', ['changed-reference', 'missing-history', 'replaced-index'])
def test_native_readback_rejects_drift_and_preserves_others(
        delivery, tmp_path, monkeypatch, replay_lesson_files, fault):
    receiver = load(SCRIPT, 'receiver_native_readback')
    output = tmp_path / 'received'
    sibling = tmp_path / 'unrelated.txt'
    sibling.write_bytes(b'keep')
    render = evaluator_workbook.render_index
    injected = []

    def during_readback(workbook):
        index = output / 'index.html'
        html = render(workbook)
        if index.is_file():
            injected.append(fault)
            if fault == 'changed-reference':
                return html + ' revised'
            if fault == 'missing-history':
                (output / 'grader-exposure/missing-history/exposure/history').rmdir()
            else:
                replacement = tmp_path / 'replacement'
                replacement.write_bytes(b'another writer')
                replacement.replace(index)
        return html

    monkeypatch.setattr(evaluator_workbook, 'render_index', during_readback)
    with pytest.raises(ValueError):
        receiver.receive(delivery, output)
    assert injected == [fault] and sibling.read_bytes() == b'keep'
    if fault == 'replaced-index':
        assert inventory(output) == {'index.html': sha256(b'another writer').hexdigest()}
    else:
        assert not output.exists()


@pytest.mark.parametrize('collision', [False, True])
def test_failed_publication_readback_rolls_back_only_owned_files(tmp_path, collision):
    receiver = load(SCRIPT, 'receiver_publication_failure')
    output, sibling = tmp_path / 'new workbook', tmp_path / 'keep.txt'
    sibling.write_bytes(b'untouched sibling')

    def rejected(target):
        assert (target / 'nested/member.json').read_bytes() == b'{}'
        if collision:
            (target / 'unexpected.txt').write_bytes(b'not owned by publication')
        raise OSError('synthetic readback failure')

    with pytest.raises(OSError, match='synthetic readback failure'):
        receiver._publish(output, {'nested/member.json': b'{}'}, {'nested'}, rejected)
    assert sibling.read_bytes() == b'untouched sibling'
    if collision:
        assert inventory(output) == {'unexpected.txt': sha256(b'not owned by publication').hexdigest()}
    else:
        assert not output.exists()
