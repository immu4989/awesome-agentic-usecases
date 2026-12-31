"""Trusted starter packaging and real isolated use; never extract a received ZIP."""

from hashlib import sha256
from io import BytesIO
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import socket
import subprocess
import sys
import zipfile

import pytest


ROOT = Path(__file__).resolve().parents[2]
PRODUCER = ROOT / 'docs/pilot_starter_archive.py'
if sys.version_info < (3, 11) or not PRODUCER.is_file():
    pytest.skip('the isolated starter is checkout-only and requires Python 3.11+', allow_module_level=True)

# Independently reviewed runtime closure, not discovery from the producer's list.
MODULES = '''__init__ agent_bom agent_loop authority_html contract_runtime cost decision_gate delegation
eval_audit eval_budget eval_budget_gate eval_compare eval_csv eval_csv_review eval_diagnostics
eval_failure_bound eval_failure_pack eval_import eval_operations eval_otlp eval_otlp_review eval_pack
eval_policy eval_repeatability eval_retries eval_retry_review eval_routing eval_service_contract_diff
eval_service_review eval_service_traces evaluation_context inspect_pack intake_review pilot_window_analysis
public_value public_value_review referral_review report report_html reporting runner service_challenge
service_reproducer'''.split()
TOOLS = ('pilot_exercise', 'pilot_exercise_agreement', 'pilot_exercise_cases', 'pilot_exercise_html',
         'pilot_exercise_scoring', 'receive_workbook')
DOCS = ('PILOT_EXERCISE', 'PILOT_EXERCISE_METHOD', 'PILOT_WINDOW', 'PILOT_FLOW', 'PILOT_STARTER')
APPROVED = {'LICENSE', *(f'docs/{name}.md' for name in DOCS),
            *(f'harness/tools/{name}.py' for name in TOOLS),
            *(f'harness/src/aau_harness/{name}.py' for name in MODULES)}
DIRECTORIES = {'pilot-starter/', 'pilot-starter/docs/', 'pilot-starter/harness/',
               'pilot-starter/harness/tools/', 'pilot-starter/harness/src/',
               'pilot-starter/harness/src/aau_harness/'}


def target(name):
    return 'START_HERE.md' if name == 'docs/PILOT_STARTER.md' else name


@pytest.fixture(scope='module')
def producer():
    spec = importlib.util.spec_from_file_location('independent_pilot_starter_producer', PRODUCER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope='module')
def sources():
    return {name: (ROOT / name).read_bytes() for name in APPROVED}


@pytest.fixture
def source_root(tmp_path, sources):
    root = tmp_path.resolve() / 'trusted-source'
    for name, raw in sources.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    return root


@pytest.fixture(scope='module')
def archive(producer, sources, tmp_path_factory):
    root = tmp_path_factory.mktemp('starter-source').resolve()
    for name, raw in sources.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    return producer.archive_bytes(root)


def inventory(raw):
    # This parses only bytes our trusted producer just built, not arbitrary delivery.
    assert len(raw) <= 64_000_000
    expected = {'pilot-starter/' + target(name) for name in APPROVED} | {'pilot-starter/SHA256SUMS'}
    with zipfile.ZipFile(BytesIO(raw)) as bundle:
        entries = bundle.infolist()
        assert len(entries) == 62 and bundle.namelist() == sorted(expected | DIRECTORIES)
        assert bundle.comment == b'' and sum(entry.file_size for entry in entries) <= 64_000_000
        payload = {}
        for entry in entries:
            assert entry.compress_type == zipfile.ZIP_STORED and entry.flag_bits == 0
            assert entry.date_time == (1980, 1, 1, 0, 0, 0) and entry.create_system == 3
            assert entry.extra == entry.comment == b''
            assert entry.external_attr >> 16 == (0o40755 if entry.is_dir() else 0o100644)
            assert not PurePosixPath(entry.filename).is_absolute()
            assert '..' not in PurePosixPath(entry.filename).parts and '\\' not in entry.filename
            assert entry.file_size <= 2_000_000
            if entry.is_dir():
                assert entry.file_size == 0
            else:
                payload[entry.filename.removeprefix('pilot-starter/')] = bundle.read(entry)
    return payload


def test_fixed_inventory_bytes_checksums_and_metadata(producer, archive, sources):
    assert len(producer.MEMBERS) == len(set(producer.MEMBERS)) == len(APPROVED) == 55
    assert set(producer.MEMBERS) == APPROVED
    files = inventory(archive)
    assert {name: raw for name, raw in files.items() if name != 'SHA256SUMS'} == {
        target(name): raw for name, raw in sources.items()}
    expected = ''.join(f'{sha256(raw).hexdigest()}  {name}\n' for name, raw in
                       sorted((name, raw) for name, raw in files.items() if name != 'SHA256SUMS'))
    assert files['SHA256SUMS'] == expected.encode('ascii')
    assert len(expected.splitlines()) == 55 and 'docs/PILOT_STARTER.md' not in files


def test_metadata_and_unlisted_files_cannot_change_archive(producer, source_root):
    original = producer.archive_bytes(source_root)
    for name in APPROVED:
        path = source_root / name
        os.utime(path, (1_000_000_000, 1_000_000_000))
        path.chmod(0o700)
    # Synthetic unlisted files only; no real user asset directory is visited.
    for name in ('harness/tests/private-fixture.json', 'harness/src/aau_harness/unapproved.py', 'personal-notes.txt'):
        path = source_root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'not an approved starter member')
    assert producer.archive_bytes(source_root) == original


def test_packaging_never_imports_sources_executes_commands_or_uses_network(producer, source_root, monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError('packaging must only read approved local bytes')

    for owner, name in ((subprocess, 'Popen'), (subprocess, 'run'), (socket, 'create_connection'),
                        (socket.socket, 'connect'), (zipfile.ZipFile, 'extract'), (zipfile.ZipFile, 'extractall')):
        monkeypatch.setattr(owner, name, denied)
    entry = source_root / 'harness/tools/pilot_exercise.py'
    entry.write_bytes(b'raise AssertionError("source must not execute while packaging")\n')
    assert inventory(producer.archive_bytes(source_root))['harness/tools/pilot_exercise.py'] == entry.read_bytes()


@pytest.mark.parametrize('defect', ['missing', 'empty', 'directory', 'oversized'])
def test_invalid_allowlisted_member_is_refused(producer, source_root, defect):
    path = source_root / 'LICENSE'
    path.unlink()
    if defect == 'empty':
        path.touch()
    elif defect == 'directory':
        path.mkdir()
    elif defect == 'oversized':
        with path.open('wb') as stream:
            stream.truncate(2_000_001)
    with pytest.raises((ValueError, OSError)):
        producer.archive_bytes(source_root)


@pytest.mark.parametrize('location', ['member', 'parent', 'root'])
def test_linked_sources_are_refused(producer, source_root, location):
    if location == 'member':
        path = source_root / 'LICENSE'
    elif location == 'parent':
        path = source_root / 'harness/tools'
    else:
        path = source_root
    original = path.with_name(path.name + '-actual')
    path.rename(original)
    try:
        path.symlink_to(original, target_is_directory=original.is_dir())
    except OSError:
        pytest.skip('creating symbolic links is unavailable on this host')
    with pytest.raises((ValueError, OSError)):
        producer.archive_bytes(source_root)


def test_special_file_and_total_budget_are_refused(producer, source_root, monkeypatch):
    monkeypatch.setattr(producer, 'MAX_TOTAL_BYTES', 1)
    with pytest.raises(ValueError):
        producer.archive_bytes(source_root)
    monkeypatch.setattr(producer, 'MAX_TOTAL_BYTES', 64_000_000)
    if hasattr(os, 'mkfifo'):
        path = source_root / 'LICENSE'
        path.unlink()
        os.mkfifo(path)
        with pytest.raises(ValueError):
            producer.archive_bytes(source_root)


@pytest.fixture(scope='module')
def isolated(archive, tmp_path_factory):
    workspace = tmp_path_factory.mktemp('unpacked-starter').resolve()
    starter = workspace / 'pilot-starter'
    # Bounded allowlist checks precede any writes; deliberately no extract/extractall.
    files = inventory(archive)
    for name, raw in files.items():
        path = starter / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('xb') as stream:
            stream.write(raw)
    cwd = workspace / 'unrelated-working-directory'
    cwd.mkdir()
    (cwd / 'pilot_exercise_cases.py').write_text('raise AssertionError("untrusted cwd import")\n', encoding='utf-8')
    return starter, cwd, workspace, files


def launch(isolated, *args):
    starter, cwd, _, _ = isolated
    env = {name: value for name, value in os.environ.items() if name in {'SystemRoot', 'SYSTEMROOT', 'TEMP', 'TMP', 'TMPDIR'}}
    env.update(PATH='', PYTHONPATH=str(cwd))
    return subprocess.run([sys.executable, '-I', '-B', '-S', str(starter / 'harness/tools/pilot_exercise.py'),
                           *map(str, args)], cwd=cwd, env=env, capture_output=True, text=True, timeout=60)


def test_isolated_starter_prepares_scores_and_replays_without_git_or_site_packages(isolated):
    starter, _, workspace, original = isolated
    kit, result = workspace / 'exercise', workspace / 'score'
    prepared = launch(isolated, 'prepare', '--public-practice', '--out', kit)
    assert prepared.returncode == 0, prepared.stderr
    control_raw = (kit / 'evaluator/control.json').read_bytes()
    control_pin, key = sha256(control_raw).hexdigest(), json.loads(control_raw)['key']
    assert f'control_sha256={control_pin}' in prepared.stdout
    assert launch(isolated, 'verify', kit, '--control-sha256', control_pin).returncode == 0
    sheet = json.loads((kit / 'participant/worksheet.json').read_bytes())
    sheet['judgments'] = dict(key)
    supported = [case for case, answer in key.items() if answer == 'supported']
    sheet['judgments'][supported[0]], sheet['judgments'][supported[1]] = 'contradicted', 'unknown'
    first, second = workspace / 'first.json', workspace / 'second.json'
    first.write_text(json.dumps(sheet), encoding='utf-8')
    sheet.update(round=2, judgments=key)
    second.write_text(json.dumps(sheet), encoding='utf-8')
    scored = launch(isolated, 'score', kit, '--control-sha256', control_pin, '--round', first,
                    '--round', second, '--out', result)
    assert scored.returncode == 0, scored.stderr
    raw = (result / 'report.json').read_bytes()
    report = json.loads(raw)
    assert report['synthetic'] is True and report['attempt_count'] == 40
    assert report['initial_round']['exact_match'] == report['first']['exact_match'] == {'numerator': 18, 'denominator': 20}
    assert report['initial_round']['unknown'] == 1 and report['initial_round']['incorrect'] == 1
    assert report['initial_round']['false_alerts'] == {'numerator': 1, 'denominator': 10}
    assert report['latest']['exact_match'] == {'numerator': 20, 'denominator': 20}
    assert report['entry_recovery'] == {'numerator': 2, 'denominator': 2} and report['recoveries'] == 2
    assert (result / 'round-1.json').read_bytes() == first.read_bytes()
    assert (result / 'round-2.json').read_bytes() == second.read_bytes()
    replay = launch(isolated, 'verify-result', kit, result, '--control-sha256', control_pin,
                    '--result-sha256', sha256(raw).hexdigest())
    assert replay.returncode == 0, replay.stderr
    assert 'First round: 18/20' in replay.stdout and 'latest: 20/20' in replay.stdout
    assert {path.relative_to(starter).as_posix(): path.read_bytes() for path in starter.rglob('*')
            if path.is_file()} == original
    assert not list(starter.rglob('__pycache__')) and not (starter / '.git').exists()


def test_isolated_comparison_replays_both_histories_and_refuses_edited_evidence(isolated):
    _, _, workspace, _ = isolated
    demo = workspace / 'agreement example'
    run = launch(isolated, 'agreement-demo', '--out', demo)
    assert run.returncode == 0, run.stderr
    pins = dict(row.split('=', 1) for row in run.stdout.splitlines() if '=' in row)
    check = ['verify-comparison', demo / 'kit', demo / 'left', demo / 'right', demo / 'comparison',
             '--control-sha256', pins['control_sha256'], '--left-sha256', pins['left_sha256'],
             '--right-sha256', pins['right_sha256']]
    assert launch(isolated, *check).returncode == 0
    report = json.loads((demo / 'comparison/report.json').read_bytes())
    for view in ('initial_round', 'latest'):
        assert report[view]['agreement_among_decided'] == {'numerator': 20, 'denominator': 20}
    assert report['initial_round']['joint_missed_defects'] == report['initial_round']['agree_wrong'] == 10
    assert report['latest']['joint_missed_defects'] == 0 and report['latest']['agree_correct'] == 20
    assert report['left_sha256'] != report['right_sha256']
    assert launch(isolated, 'agreement-demo', '--out', demo).returncode == 2
    original = demo / 'left/round-1.json'
    original.write_bytes(original.read_bytes() + b' ')
    assert launch(isolated, *check).returncode == 2


def test_another_forms_worksheet_is_not_accepted_by_isolated_starter(isolated):
    _, _, workspace, _ = isolated
    kits = [workspace / 'binding-a', workspace / 'binding-b']
    for kit in kits:
        prepared = launch(isolated, 'prepare', '--out', kit)
        assert prepared.returncode == 0, prepared.stderr
    left = json.loads((kits[0] / 'participant/worksheet.json').read_bytes())
    right = json.loads((kits[1] / 'participant/worksheet.json').read_bytes())
    assert left['form_sha256'] != right['form_sha256']
    pin = sha256((kits[0] / 'evaluator/control.json').read_bytes()).hexdigest()
    out = workspace / 'wrong-form-score'
    rejected = launch(isolated, 'score', kits[0], '--control-sha256', pin,
                      '--round', kits[1] / 'participant/worksheet.json', '--out', out)
    assert rejected.returncode == 2 and not out.exists() and rejected.stdout == ''
