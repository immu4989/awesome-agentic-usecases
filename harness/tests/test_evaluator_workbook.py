"""A fixed offline workbook is reproducible learning material, not evidence acceptance."""

from collections import Counter
from html.parser import HTMLParser
import json
from pathlib import PurePosixPath
import shlex
import shutil
import socket
import subprocess
from urllib.parse import unquote, urlsplit

import pytest

from aau_harness.agent_bom import digest, rendered
from aau_harness.catalog_cli import main
from aau_harness.evaluator_workbook import create_workbook, verify_workbook
from aau_harness import evaluator_workbook
from aau_harness.outcome_monitor import create_pack as create_monitor
from aau_harness.outcome_revision import create_pack as create_revision, verify_pack as verify_revision


VARIANTS = {
    'outcome-revision': ('later-arrivals', 'changed-evidence', 'offsetting-changes',
                         'removed-overturn', 'backfilled', 'reordered'),
    'grader-exposure': ('selective-exclusion', 'exposed-correct', 'missing-history',
                        'unknown-family', 'reordered-plan', 'complete-separated'),
    'case-mix': ('reversal', 'masked-regression', 'missing-cell', 'unclassified', 'incomplete', 'stable-mix'),
}
PASSING = {'reordered', 'complete-separated', 'stable-mix'}


def deny(*args, **kwargs):
    raise AssertionError('workbook attempted network or external execution')


@pytest.fixture(scope='module')
def prepared(tmp_path_factory):
    directory = tmp_path_factory.mktemp('evaluator-workbook') / 'workbook'
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(socket.socket, 'connect', deny)
        patch.setattr(socket, 'create_connection', deny)
        patch.setattr(subprocess, 'Popen', deny)
        patch.setattr(subprocess, 'run', deny)
        created = create_workbook(directory)
        assert verify_workbook(directory) == created
    assert json.loads((directory / 'workbook.json').read_bytes()) == created
    return directory, created


@pytest.fixture
def copied(prepared, tmp_path):
    return shutil.copytree(prepared[0], tmp_path / 'workbook')


def rehash(directory):
    path = directory / 'manifest.json'
    manifest = json.loads(path.read_bytes())
    manifest['files_sha256'] = {p.relative_to(directory).as_posix(): digest(p.read_bytes())
                               for p in sorted(directory.rglob('*')) if p.is_file() and p != path}
    path.write_bytes(rendered(manifest))


def test_exact_lessons_relative_commands_and_native_outcomes(prepared, monkeypatch):
    directory, workbook = prepared
    monkeypatch.setattr(socket.socket, 'connect', deny)
    monkeypatch.setattr(subprocess, 'Popen', deny)
    monkeypatch.chdir(directory)
    assert workbook['profile'] == 'evaluator-start'
    assert workbook['evidence_acceptance'] == 'not_assessed'
    assert [lesson['id'] for lesson in workbook['lessons']] == list(VARIANTS)
    assert {p.name for p in directory.iterdir()} == {'index.html', 'workbook.json', 'manifest.json', *VARIANTS}
    exits = []
    for lesson in workbook['lessons']:
        family = lesson['id']
        assert all(isinstance(lesson[key], str) and lesson[key].strip() for key in ('question', 'observation', 'caution'))
        assert [e['variant'] for e in lesson['examples']] == list(VARIANTS[family])
        for example in lesson['examples']:
            variant = example['variant']
            assert isinstance(example['description'], str) and example['description'].strip()
            relative = f'{family}/{variant}'
            assert example['report_path'] == relative + '/review.html'
            assert (directory / example['report_path']).is_file()
            expected = int(variant not in PASSING)
            assert type(example['exit_code']) is int and example['exit_code'] == expected
            assert isinstance(example['command'], str)
            command = shlex.split(example['command'])
            expected_command = ['aau', family, 'verify', relative]
            pins = ((('--exposure-plan-sha256', 'exposure/plan.json'),
                     ('--judgments-sha256', 'grader/judgments.json')) if family == 'grader-exposure'
                    else (('--request-sha256', 'request.json'),))
            for option, member in pins:
                expected_command.extend((option, digest((directory / relative / member).read_bytes())))
            assert command == expected_command
            assert main(command[1:]) == expected
            exits.append(expected)
    assert Counter(exits) == {0: 3, 1: 15}
    assert str(directory) not in (directory / 'workbook.json').read_text(encoding='utf-8')
    manifest = json.loads((directory / 'manifest.json').read_bytes())
    files = {p.relative_to(directory).as_posix(): digest(p.read_bytes())
             for p in directory.rglob('*') if p.is_file() and p != directory / 'manifest.json'}
    assert manifest['files_sha256'] == files


class LocalPage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.links, self.ids, self.csp = [], [], set(), []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append(tag)
        assert not any(key.lower().startswith('on') for key in attrs), 'inline event handler'
        if 'id' in attrs:
            assert attrs['id'] not in self.ids, 'duplicate local anchor'
            self.ids.add(attrs['id'])
        if 'href' in attrs:
            self.links.append(attrs['href'])
        assert not any(key in attrs for key in ('src', 'srcset', 'action', 'formaction', 'data'))
        if tag == 'meta' and attrs.get('http-equiv', '').lower() == 'content-security-policy':
            self.csp.append(attrs.get('content', ''))


def test_index_links_are_local_complete_and_script_free(prepared):
    directory, workbook = prepared
    page = LocalPage()
    page.feed((directory / 'index.html').read_text(encoding='utf-8'))
    assert not {'script', 'iframe', 'object', 'embed', 'form', 'img', 'video', 'audio', 'link'} & set(page.tags)
    assert page.tags.count('h1') == 1 and page.tags.count('main') == 1
    assert page.csp and any("default-src 'none'" in item for item in page.csp)
    references = set()
    for href in page.links:
        target = urlsplit(href)
        assert not target.scheme and not target.netloc and not target.query
        relative = PurePosixPath(unquote(target.path))
        assert not relative.is_absolute() and '..' not in relative.parts and '\\' not in target.path
        if target.path:
            assert (directory / relative).is_file()
            assert directory.resolve() in (directory / relative).resolve().parents
            references.add(target.path)
        else:
            assert target.fragment in page.ids
    expected = {e['report_path'] for lesson in workbook['lessons'] for e in lesson['examples']}
    assert expected <= references


@pytest.mark.parametrize('defect', ['no-arrivals', 'seven-arrivals', 'wrong-availability'])
def test_lesson_rejects_valid_native_revision_with_false_later_arrival_facts(prepared, tmp_path, monkeypatch, defect):
    family = prepared[0] / 'outcome-revision'
    original = family / 'later-arrivals'
    plan_raw = (original / 'before/plan.json').read_bytes()
    ledger = json.loads((original / 'after/outcomes.json').read_bytes())
    if defect == 'no-arrivals':
        ledger['events'] = ledger['events'][:2]
    elif defect == 'seven-arrivals':
        ledger['events'].pop()
    else:
        for event in ledger['events'][2:]:
            event['available_s'] = 201
    ledger_raw = rendered(ledger)
    after = tmp_path / 'valid-after'
    native = create_monitor(plan_raw, ledger_raw, after,
                            plan_sha256=digest(plan_raw), outcomes_sha256=digest(ledger_raw))
    assert native['exit_code'] == 1
    if defect == 'wrong-availability':
        assert native['checkpoints'] == json.loads((original / 'after/report.json').read_bytes())['checkpoints']
    request = json.loads((original / 'request.json').read_bytes())
    request['after_sha256'] = digest(ledger_raw)
    request_raw = rendered(request)
    incorrect = tmp_path / 'valid-revision'
    report = create_revision(request_raw, original / 'before', after, incorrect,
                             request_sha256=digest(request_raw))
    assert verify_revision(incorrect, request_sha256=digest(request_raw)) == report
    assert report['exit_code'] == report['before_exit_code'] == report['after_exit_code'] == 1
    assert report['history_exit_code'] == 0 and report['through_s'] == 150
    assert report['checkpoints'] == json.loads((original / 'report.json').read_bytes())['checkpoints']

    def faulty_generator(directory):
        directory.mkdir()
        shutil.copyfile(family / 'README.txt', directory / 'README.txt')
        for variant in VARIANTS['outcome-revision']:
            source = incorrect if variant == 'later-arrivals' else family / variant
            shutil.copytree(source, directory / variant)
    monkeypatch.setattr(evaluator_workbook.outcome_revision_demo, 'create_demo', faulty_generator)
    output = tmp_path / 'incorrect-workbook'
    with pytest.raises(ValueError, match='workbook_contrast_or_inventory_mismatch'):
        create_workbook(output)
    assert not output.exists()


@pytest.mark.parametrize('member', ['index.html', 'workbook.json', 'case-mix/reversal/review.html'])
def test_rehashed_content_tampering_is_not_regeneration(copied, member):
    path = copied / member
    path.write_bytes(path.read_bytes() + b'\n<!-- altered synthetic workbook -->\n')
    rehash(copied)
    with pytest.raises(ValueError):
        verify_workbook(copied)


def test_forged_acceptance_and_expected_exits_rejected_with_repaired_manifest(copied):
    path = copied / 'workbook.json'
    workbook = json.loads(path.read_bytes())
    workbook['evidence_acceptance'] = 'approved'
    workbook['lessons'][0]['examples'][1]['exit_code'] = 0
    path.write_bytes(rendered(workbook))
    rehash(copied)
    with pytest.raises(ValueError):
        verify_workbook(copied)


def test_missing_example_rejected_even_when_remaining_inventory_is_rehashed(copied, tmp_path):
    (copied / 'outcome-revision/removed-overturn').rename(tmp_path / 'removed-example')
    rehash(copied)
    with pytest.raises(ValueError):
        verify_workbook(copied)


def test_internally_valid_favorable_substitute_cannot_replace_required_example(copied, tmp_path):
    destination = copied / 'case-mix/reversal'
    destination.rename(tmp_path / 'original-reversal')
    shutil.copytree(copied / 'case-mix/stable-mix', destination)
    pin = digest((destination / 'request.json').read_bytes())
    assert main(['case-mix', 'verify', str(destination), '--request-sha256', pin]) == 0
    rehash(copied)
    with pytest.raises(ValueError):
        verify_workbook(copied)


@pytest.mark.parametrize('relative', ['extra.txt', 'empty', 'grader-exposure/missing-history/empty'])
def test_stray_files_and_empty_directories_are_not_silently_ignored(copied, relative):
    extra = copied / relative
    if extra.suffix:
        extra.write_bytes(b'synthetic extra')
    else:
        extra.mkdir()
    rehash(copied)
    with pytest.raises(ValueError):
        verify_workbook(copied)


def test_missing_history_still_requires_its_empty_native_directory(copied):
    empty = copied / 'grader-exposure/missing-history/exposure/history'
    assert not list(empty.iterdir())
    empty.rmdir()
    with pytest.raises(ValueError):
        verify_workbook(copied)


@pytest.mark.parametrize('relative', ['index.html', 'case-mix'])
def test_file_and_directory_links_are_rejected(copied, tmp_path, relative):
    link = copied / relative
    original = tmp_path / 'retained-original'
    link.rename(original)
    try:
        link.symlink_to(original, target_is_directory=original.is_dir())
    except OSError:
        pytest.skip('platform does not permit creating test symlinks')
    with pytest.raises(ValueError):
        verify_workbook(copied)


def test_linked_root_and_dangling_output_are_rejected(prepared, tmp_path):
    link = tmp_path / 'alias'
    dangling = tmp_path / 'dangling'
    try:
        link.symlink_to(prepared[0], target_is_directory=True)
        dangling.symlink_to(tmp_path / 'absent', target_is_directory=True)
    except OSError:
        pytest.skip('platform does not permit creating test symlinks')
    with pytest.raises(ValueError):
        verify_workbook(link)
    with pytest.raises(ValueError):
        create_workbook(dangling)
    assert not (tmp_path / 'absent').exists()


@pytest.mark.parametrize('profile', ['other', '', None, ['evaluator-start']])
def test_malformed_profile_is_rejected_without_output(tmp_path, profile):
    output = tmp_path / 'workbook'
    with pytest.raises(ValueError):
        create_workbook(output, profile=profile)
    assert not output.exists()


def test_existing_destination_is_unchanged(prepared):
    directory, _ = prepared
    before = (directory / 'manifest.json').read_bytes()
    with pytest.raises(ValueError):
        create_workbook(directory)
    assert (directory / 'manifest.json').read_bytes() == before


def test_catalog_cli_create_verify_and_invalid_input(tmp_path, monkeypatch):
    monkeypatch.setattr(socket.socket, 'connect', deny)
    monkeypatch.setattr(subprocess, 'Popen', deny)
    output = tmp_path / 'workbook'
    command = ['workflows', 'workbook', '--profile', 'evaluator-start', '--out', str(output)]
    assert main(command) == 0
    assert main(['workflows', 'verify-workbook', str(output)]) == 0
    assert main(command) == 2
    assert main(['workflows', 'verify-workbook', str(tmp_path / 'missing')]) == 2
    (output / 'index.html').write_bytes(b'broken')
    assert main(['workflows', 'verify-workbook', str(output)]) == 2
