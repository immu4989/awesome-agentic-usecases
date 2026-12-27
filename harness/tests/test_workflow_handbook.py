import hashlib
from html.parser import HTMLParser
import importlib.util
import json
from pathlib import Path
import re
import shlex
import shutil
import socket
import subprocess

import pytest

from aau_harness.catalog_cli import main
from aau_harness import workflow_handbook as handbook
from aau_harness.workflow_handbook_data import DOCUMENTS, SOURCE_SHA256
from aau_harness.workflows import create_workspace


ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('build_workflow_handbook', ROOT / 'harness/tools/build_workflow_handbook.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.ids, self.tags = [], set(), []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        for key, value in attrs:
            assert not key.startswith('on')
            if key == 'href':
                self.links.append(value)
            if key == 'id':
                assert value not in self.ids
                self.ids.add(value)


def deny(*args, **kwargs):
    pytest.fail('offline walkthrough attempted network or child execution')


def test_committed_snapshot_matches_current_guides_and_complete_local_references():
    assert builder.generated(ROOT) == (ROOT / builder.OUTPUT).read_bytes()
    for name in builder.DOCUMENTS:
        source = (ROOT / 'docs' / name).read_text(encoding='utf-8').encode('utf-8')
        assert SOURCE_SHA256['docs/' + name] == hashlib.sha256(source).hexdigest()
    assert 'aau checked-import create-json' in DOCUMENTS['RECORDING_PREFLIGHT.md']
    assert 'aau checked-import create-csv' in DOCUMENTS['CSV_PREFLIGHT.md']
    for text in DOCUMENTS.values():
        for href in re.findall(r'\]\(([^)]+)\)', text):
            name, _, anchor = href.partition('#')
            assert name in DOCUMENTS
            assert not anchor or anchor in builder._anchors(DOCUMENTS[name])


@pytest.fixture
def sources(tmp_path):
    (tmp_path / 'docs').mkdir()
    (tmp_path / 'harness').mkdir()
    for name in builder.DOCUMENTS:
        shutil.copyfile(ROOT / 'docs' / name, tmp_path / 'docs' / name)
    shutil.copyfile(ROOT / 'harness/README.md', tmp_path / 'harness/README.md')
    (tmp_path / builder.OUTPUT).parent.mkdir(parents=True)
    (tmp_path / builder.OUTPUT).write_bytes(builder.generated(tmp_path))
    return tmp_path


def test_stale_guard_requires_explicit_regeneration(sources, monkeypatch):
    monkeypatch.setattr(builder, 'ROOT', sources)
    assert builder.main(['--check']) == 0
    guide = sources / 'docs/CHECKED_IMPORT.md'
    guide.write_bytes(guide.read_bytes() + b'\nA changed documentation requirement.\n')
    saved = (sources / builder.OUTPUT).read_bytes()
    assert builder.main(['--check']) == 2
    assert (sources / builder.OUTPUT).read_bytes() == saved
    assert builder.main([]) == 0
    assert builder.main(['--check']) == 0


@pytest.mark.parametrize('link', ['../not-bundled.md', 'https://example.test/remote', 'CHECKED_IMPORT.md#absent'])
def test_added_unbundled_or_broken_reference_rejects(sources, link):
    guide = sources / 'docs/CHECKED_IMPORT.md'
    guide.write_text(guide.read_text() + '\n[New reference](' + link + ')\n')
    with pytest.raises(ValueError, match='reference_not_bundled'):
        builder.generated(sources)


def test_contract_excerpt_boundaries_and_scope_are_explicit(sources):
    source = sources / 'harness/README.md'
    original = source.read_text()
    expected = builder.generated(sources)
    source.write_text(original + '\nUnrelated guidance outside the selected contract.\n')
    assert builder.generated(sources) == expected
    source.write_text(original.replace(builder.CONTRACT_START, 'Changed section boundary', 1))
    with pytest.raises(ValueError, match='contract_boundaries_changed'):
        builder.generated(sources)


def test_checkout_crlf_documentation_is_portable_without_normalizing_evidence(sources):
    expected = builder.generated(sources)
    for path in [sources / 'docs' / name for name in builder.DOCUMENTS] + [sources / 'harness/README.md']:
        path.write_bytes(path.read_text(encoding='utf-8').replace('\n', '\r\n').encode('utf-8'))
    assert builder.generated(sources) == expected


@pytest.mark.parametrize('identity,exits', [
    ('recording-preflight', [0, 0, 1, 1, 1, 1, 1]),
    ('csv-preflight', [0, 0, 1, 1, 1, 1, 1]),
    ('checked-import', [0, 1, 0, 1]),
])
def test_outside_checkout_local_guide_and_every_actual_replay(tmp_path, monkeypatch, identity, exits):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(socket.socket, 'connect', deny)
    monkeypatch.setattr(subprocess, 'Popen', deny)
    directory = tmp_path / identity
    assert main(['workflows', 'demo', identity, '--out', str(directory)]) == 0
    readme = (directory / 'README.md').read_text()
    assert '[Build-matched offline handbook](handbook/index.html)' in readme
    assert 'blob/main' not in readme
    index = directory / 'handbook/index.html'
    text = index.read_text()
    page = Page()
    page.feed(text)
    assert not {'script', 'form', 'iframe', 'img'} & set(page.tags)
    assert {'examples', 'replay', 'real-evidence', 'limits'} <= page.ids
    assert 'table' in page.tags and 'caption' in page.tags
    assert "workspace's <code>example/</code>" in text
    for href in page.links:
        name, _, anchor = href.partition('#')
        target = (index.parent / name).resolve() if name else index
        assert target.is_relative_to(directory) and target.is_file()
        if not name:
            assert anchor in page.ids
    manifest = json.loads((directory / 'handbook/manifest.json').read_bytes())
    assert manifest['format'] == 'aau-workflow-handbook/1.0'
    assert manifest['source_text_normalization'] == 'utf8_lf'
    assert manifest['source_sha256'] == SOURCE_SHA256
    assert str(tmp_path) not in json.dumps(manifest)
    for name, expected in manifest['document_sha256'].items():
        assert hashlib.sha256((index.parent / name).read_bytes()).hexdigest() == expected
    monkeypatch.chdir(directory / 'example')
    commands = [line for line in Path('README.txt').read_text().splitlines() if line.startswith('aau ')]
    actual = [main(shlex.split(command.split('#')[0])[1:]) for command in commands]
    assert actual == exits
    assert not Path('json-must-not-exist').exists() and not Path('csv-must-not-exist').exists()
    assert (directory / 'workflow.json').is_file()
    with pytest.raises(ValueError, match='output_already_exists'):
        create_workspace(identity, directory)


def test_reference_text_is_escaped_not_executable(tmp_path, monkeypatch):
    hostile = '</pre><img src=x onerror="alert(1)"><script>alert(1)</script>'
    monkeypatch.setitem(handbook.DOCUMENTS, 'CHECKED_IMPORT.md', DOCUMENTS['CHECKED_IMPORT.md'] + hostile)
    directory = tmp_path / 'learning'
    create_workspace('checked-import', directory)
    text = (directory / 'handbook/index.html').read_text()
    page = Page()
    page.feed(text)
    assert not {'img', 'script'} & set(page.tags)
    assert '&lt;script&gt;alert(1)&lt;/script&gt;' in text


def test_missing_native_example_never_creates_handbook(tmp_path):
    with pytest.raises(ValueError, match='example_missing'):
        handbook.export('checked-import', tmp_path)
    assert not (tmp_path / 'handbook').exists()
    with pytest.raises(ValueError, match='workflow_not_supported'):
        handbook.export('not-supported', tmp_path)


def test_existing_or_linked_handbook_is_preserved(tmp_path):
    directory = tmp_path / 'learning'
    create_workspace('checked-import', directory)
    original = (directory / 'handbook/index.html').read_bytes()
    with pytest.raises(ValueError, match='output_already_exists'):
        handbook.export('checked-import', directory)
    assert (directory / 'handbook/index.html').read_bytes() == original
    moved = directory / 'retained-handbook'
    (directory / 'handbook').rename(moved)
    (directory / 'handbook').symlink_to(moved, target_is_directory=True)
    with pytest.raises(ValueError, match='output_already_exists'):
        handbook.export('checked-import', directory)
    assert (moved / 'index.html').read_bytes() == original


def test_other_workflow_preserves_existing_guide_contract(tmp_path):
    directory = tmp_path / 'learning'
    assert create_workspace('outcome-revision', directory) == 0
    assert not (directory / 'handbook').exists()
    assert 'blob/main/' in (directory / 'README.md').read_text()
    assert (directory / 'example/README.txt').is_file()
