"""Exercise public-form boundaries without publishing or touching the working tree."""

from base64 import b64encode
from hashlib import sha256
import importlib.util
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
import tarfile

import pytest


ROOT = Path(__file__).resolve().parents[2]
PRODUCER = ROOT / 'docs/build_pilot_starter.py'
if sys.version_info < (3, 11) or not PRODUCER.is_file():
    pytest.skip('checkout-only practice site needs Python 3.11+', allow_module_level=True)
REV = 'a' * 40


@pytest.fixture(scope='module')
def builder():
    spec = importlib.util.spec_from_file_location('tested_preview', PRODUCER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_only_participant_files_published_and_replayable_across_revisions(builder, tmp_path):
    practice = {'practice/index.html', 'practice/cases.json', 'practice/worksheet.json'}
    first, other = tmp_path / 'one', tmp_path / 'two'
    data = builder.build(first, REV)
    later = builder.build(other, 'f' * 40, 'demo/fork')
    assert later['source_url'] == 'https://github.com/demo/fork/commit/' + 'f' * 40
    assert later['source_url'] in (other / 'index.html').read_text(encoding='utf-8')
    assert data == json.loads((first / 'build.json').read_bytes())
    assert data['source_commit'] == REV and data['synthetic'] is True
    assert {p.relative_to(first).as_posix() for p in first.rglob('*') if p.is_file()} == (
        {'index.html', 'build.json', 'self-check.html', 'agreement.html', 'compare.html',
         'pilot-starter.zip', 'SHA256SUMS'} | practice)
    assert data['practice_files'] == {
        name: sha256((first / name).read_bytes()).hexdigest() for name in practice}
    feedback = (first / 'self-check.html').read_bytes()
    assert data['self_check_sha256'] == sha256(feedback).hexdigest()
    assert feedback.count(b'<script') == feedback.count(b'</script>') == 1
    script = feedback.split(b'<script>')[1].split(b'</script>')[0]
    assert b"script-src 'sha256-" + b64encode(sha256(script).digest()) + b"'" in feedback
    assert b'const teaching = ' in script and b'Administrative closure' in script
    assert b'self-check.html' in (first / 'index.html').read_bytes()
    assert b'agreement.html' in (first / 'index.html').read_bytes()
    paired = (first / 'agreement.html').read_bytes()
    assert b'<script' not in paired and sha256(paired).hexdigest() == data['agreement_sha256']
    interactive = (first / 'compare.html').read_bytes()
    assert b'href="compare.html"' in (first / 'index.html').read_bytes()
    assert sha256(interactive).hexdigest() == data['compare_sha256']
    assert interactive.count(b'<script') == interactive.count(b'</script>') == 1
    payload = interactive.split(b'<script>')[1].split(b'</script>')[0]
    assert b"script-src 'sha256-" + b64encode(sha256(payload).digest()) + b"'" in interactive
    assert b'const teaching = ' in payload and b'function comparePractice' in payload
    assert b'function comparePractice' not in feedback
    for name in practice:
        payload = (first / name).read_bytes()
        for marker in (b'self-check.html', b'agreement.html', b'compare.html', b'const teaching = ',
                       b'Administrative closure', b'scorePractice', b'comparePractice'):
            assert marker not in payload
    for name in practice | {'pilot-starter.zip', 'SHA256SUMS', 'self-check.html', 'agreement.html', 'compare.html'}:
        assert (first / name).read_bytes() == (other / name).read_bytes()
    assert later['sheet_sha256'] == data['sheet_sha256']
    payload = (first / 'pilot-starter.zip').read_bytes()
    digest = sha256(payload).hexdigest()
    assert data['zip_sha256'] == digest and data['zip_bytes'] == len(payload)
    assert (first / 'SHA256SUMS').read_bytes() == f'{digest}  pilot-starter.zip\n'.encode()
    blank = json.loads((first / 'practice/worksheet.json').read_bytes())
    assert blank['form_sha256'] == data['practice_files']['practice/cases.json']
    assert len(blank['judgments']) == 20 and set(blank['judgments'].values()) == {None}
    with pytest.raises(ValueError):
        builder.build(first, REV)
    assert (first / 'pilot-starter.zip').read_bytes() == payload


@pytest.mark.parametrize('revision, repository', [
    ('a' * 39, 'org/repo'), ('x' * 40, 'org/repo'), (REV, 'org/../repo'), (REV, 'org/repo"'),
])
def test_bad_source_links_have_no_output(builder, tmp_path, revision, repository):
    site = tmp_path / 'never'
    with pytest.raises(ValueError):
        builder.build(site, revision, repository)
    assert not site.exists()


@pytest.mark.parametrize('change', ['none', 'changed_bytes', 'absent_template', 'changed_scorer', 'wrong_revision',
                                    'pilot-compare.html.in', 'pilot-compare-score.js', 'pilot-compare-view.js'])
def test_commit_check_matches_raw_inputs_not_just_file_names(builder, monkeypatch, change):
    fake = BytesIO()
    with tarfile.open(fileobj=fake, mode='w') as archive:
        for name in (*builder.MEMBERS, *builder.BUILDERS):
            if change == 'absent_template' and name.endswith('.html.in'):
                continue
            raw = (ROOT / name).read_bytes()
            if change == 'changed_bytes' and name == 'harness/tools/pilot_exercise.py':
                raw = raw.replace(b'PUBLIC_SEED', b'WRONG__SEED')
            if change == 'changed_scorer' and name.endswith('pilot-self-score.js'):
                raw += b'\n'
            if name == 'docs/templates/' + change:
                raw += b'\n'
            entry = tarfile.TarInfo(name)
            entry.size = len(raw)
            archive.addfile(entry, BytesIO(raw))

    def git(command, cwd):
        assert cwd == ROOT
        if command == ['git', 'rev-parse', 'HEAD']:
            return (REV + '\n').encode()
        assert command[:5] == ['git', 'archive', '--format=tar', REV, '--']
        assert set(command[5:]) == set(builder.MEMBERS) | set(builder.BUILDERS)
        return fake.getvalue()

    monkeypatch.setattr(subprocess, 'check_output', git)
    if change == 'none':
        assert builder.committed(ROOT, REV) == REV
    else:
        with pytest.raises(ValueError):
            builder.committed(ROOT, 'd' * 40 if change == 'wrong_revision' else REV)
