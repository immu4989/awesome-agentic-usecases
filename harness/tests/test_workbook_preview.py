"""Preview provenance and link closure for a fixed, reproducible synthetic download."""

from hashlib import sha256
from html.parser import HTMLParser
import importlib.util
import json
from pathlib import Path
import subprocess
from zipfile import ZipFile

import pytest


DOCS = Path(__file__).resolve().parents[2] / 'docs'
SCRIPT = DOCS / 'build_evaluator_workbook.py'
if not SCRIPT.is_file():
    pytest.skip('Pages build is checkout-only', allow_module_level=True)
SPEC = importlib.util.spec_from_file_location('build_evaluator_workbook', SCRIPT)
preview = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(preview)


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs = []

    def handle_starttag(self, tag, attrs):
        assert tag not in {'script', 'form', 'iframe', 'object', 'embed', 'link', 'base'}
        if tag == 'a':
            self.hrefs.append(dict(attrs)['href'])


def test_public_pilot_previews_have_only_six_crosslinked_synthetic_reports(tmp_path):
    target = tmp_path / 'pilot'
    preview.build_pilot_previews(target)
    names = {'attrition', 'complete', 'crossover', 'no-follow-up', 'reversal', 'unequal'}
    assert set(target.iterdir()) == {target / f'{name}.html' for name in names}
    titles = set()
    for page in target.iterdir():
        html = page.read_text(encoding='utf-8')
        assert 'Synthetic exercise' in html and 'unit-' not in html and 'https:' not in html
        titles.add(html.split('<title>', 1)[1].split('</title>', 1)[0])
        assert f'{page.stem}/report.json' in html and 'aau pilot-flow demo' in html
        links = Links()
        links.feed(html)
        assert sorted(href for href in links.hrefs if not href.startswith('#')) == sorted(
            name + '.html' for name in names if name != page.stem)
    assert len(titles) == len(names)
    assert '−20 to +30 percentage points' in (target / 'attrition.html').read_text(encoding='utf-8')
    assert 'comparator: +20 percentage points' in (target / 'complete.html').read_text(encoding='utf-8')
    with pytest.raises(ValueError, match='new_pilot'):
        preview.build_pilot_previews(target)


def test_service_preview_exposes_only_crosslinked_synthetic_html(tmp_path):
    target = tmp_path / 'service'
    preview.build_service_previews(target)
    names = {'complete', 'late-completion', 'partial', 'not-due', 'closed-only',
             'reopened-before', 'reopened-after', 'late-record'}
    outputs = {target / name / leaf for name in names for leaf in ('review.html', 'comparison/review.html')}
    assert {p for p in target.rglob('*') if p.is_file()} == outputs
    for page in outputs:
        html = page.read_text(encoding='utf-8')
        assert 'Synthetic exercise' in html and 'service-00' not in html and 'https:' not in html
        links = Links()
        links.feed(html)
        targets = [(page.parent / x).resolve() for x in links.hrefs if not x.startswith('#')]
        if page.parent.name == 'comparison':
            assert targets == [page.parent.parent / 'review.html']
        else:
            assert set(targets) == {target / other / 'review.html' for other in names if other != page.parent.name} | {
                page.parent / 'comparison/review.html'}
    assert '−25 percentage points' in (target / 'late-completion/review.html').read_text(encoding='utf-8')
    with pytest.raises(ValueError, match='new_service'):
        preview.build_service_previews(target)


def test_every_byte_bound_source_survives_autocrlf_checkout(tmp_path):
    def git(*args):
        return subprocess.check_output(['git', '-c', 'core.autocrlf=true', *args], cwd=tmp_path)

    git('init', '-q')
    (tmp_path / '.gitattributes').write_bytes((DOCS.parent / '.gitattributes').read_bytes())
    sources = [*preview.BUILDERS, preview.PACKAGE + '/__init__.py']
    for name in sources:
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(b'# bound source\n')
    git('add', '--', '.gitattributes', *sources)
    git('checkout-index', '--all', '--prefix=checkout/')
    for name in sources:
        assert (tmp_path / 'checkout' / name).read_bytes() == b'# bound source\n', name


def test_source_revision_matches_raw_checkout_and_refuses_shadow_code(tmp_path):
    def git(*args):
        return subprocess.check_output(['git', '-c', 'core.autocrlf=false', *args], cwd=tmp_path)

    git('init', '-q')
    module = tmp_path / preview.PACKAGE / '__init__.py'
    for path in [module, *(tmp_path / name for name in preview.BUILDERS)]:
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(b'# synthetic fixture\n')
    git('add', '--', preview.PACKAGE, *preview.BUILDERS)
    git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
        '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=disabled-hooks', 'commit', '-qm', 'fixture')
    revision = git('rev-parse', 'HEAD').decode().strip()
    assert preview._source_revision(tmp_path, revision) == revision
    with pytest.raises(ValueError, match='revision'):
        preview._source_revision(tmp_path, '0' * 40)
    receiver = tmp_path / 'harness/tools/receive_workbook.py'
    receiver.write_bytes(b'# changed receiver\n')
    with pytest.raises(ValueError, match='does_not_match'):
        preview._source_revision(tmp_path, revision)
    receiver.write_bytes(b'# synthetic fixture\n')
    module.write_bytes(b'# synthetic fixture\r\n')
    with pytest.raises(ValueError, match='does_not_match'):
        preview._source_revision(tmp_path, revision)
    module.write_bytes(b'# synthetic fixture\n')
    module.with_name('extra.py').write_bytes(b'# extra\n')
    with pytest.raises(ValueError, match='inventory'):
        preview._source_revision(tmp_path, revision)


def test_preview_only_links_verified_reports_and_build_sidecars(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(DOCS))
    target = tmp_path / 'preview'
    (tmp_path / 'private.txt').write_bytes(b'not part of the workbook')
    metadata = preview.build(target, 'a' * 40, 'review-team/fork')
    assert json.loads((target / 'build.json').read_bytes()) == metadata
    assert metadata['source_url'] == 'https://github.com/review-team/fork/commit/' + 'a' * 40
    assert metadata['native_exit_counts'] == {'0': 3, '1': 15}
    assert metadata['evidence_acceptance'] == 'not_assessed'
    bundle = target / 'evaluator-start.zip'
    checksum = sha256(bundle.read_bytes()).hexdigest()
    assert metadata['zip_bytes'] == bundle.stat().st_size
    assert metadata['zip_sha256'] == checksum
    assert (target / 'SHA256SUMS').read_bytes() == f'{checksum}  evaluator-start.zip\n'.encode()
    index = Links()
    html = (target / 'index.html').read_text(encoding='utf-8')
    index.feed(html)
    command = 'python -I -B -S harness/tools/receive_workbook.py evaluator-start.zip --out evaluator-start'
    assert html.count(f'<pre><code>{command}</code></pre>') == 1
    assert html.index(command) < html.index('aau workflows verify-workbook-archive')
    assert 'separately trusted checkout' in html and 'Do not extract the ZIP' in html
    with ZipFile(bundle) as archive:
        assert metadata['workbook_manifest_sha256'] == sha256(archive.read('evaluator-start/manifest.json')).hexdigest()
        guide = json.loads(archive.read('evaluator-start/workbook.json'))
        reports = [e['report_path'] for lesson in guide['lessons'] for e in lesson['examples']]
        assert len(set(reports)) == 18
        for report in reports:
            assert (target / report).read_bytes() == archive.read('evaluator-start/' + report)
    links = [href for href in index.hrefs if not href.startswith('#')]
    resources = [*reports, 'evaluator-start.zip', 'SHA256SUMS', 'build.json']
    assert sorted(links) == sorted([*resources, metadata['source_url']])
    files = {item.relative_to(target).as_posix() for item in target.rglob('*') if item.is_file()}
    assert files == {*resources, 'index.html'}
    with pytest.raises(ValueError, match='new_preview'):
        preview.build(target, 'a' * 40)
    assert sha256(bundle.read_bytes()).hexdigest() == checksum


@pytest.mark.parametrize('sha,repo', [('main', 'team/repo'), ('a' * 40, 'owner/repo"'), ('a' * 40, '../repo')])
def test_bad_public_provenance_never_creates_output(tmp_path, sha, repo):
    with pytest.raises(ValueError, match='invalid_workbook_source'):
        preview.build(tmp_path / 'new', sha, repo)
    assert not (tmp_path / 'new').exists()
