"""Independent passive cohort fixtures; no kit or installer is ever exercised."""

import copy
import hashlib
import importlib
import json
from pathlib import Path
import socket
import subprocess
import sys

import pytest


TOOLS = Path(__file__).resolve().parents[1] / 'tools'
STAGES = ('python', 'kit', 'environment', 'pip', 'install', 'dependencies', 'runtime', 'self_check', 'replay')
SECRET = 'PRIVATE-COHORT-PATH-OR-CREDENTIAL-74213'


def encoded(value):
    return (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + '\n').encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


@pytest.fixture
def cohort():
    sys.path.insert(0, str(TOOLS))
    try:
        return importlib.import_module('offline_cohort')
    finally:
        sys.path.pop(0)


@pytest.fixture
def passive(cohort, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('passive cohort review must not execute or contact anything')
    for owner, name in ((subprocess, 'run'), (subprocess, 'Popen'), (socket, 'create_connection'),
                        (cohort.trial, 'run_trial'), (cohort.trial.steps, 'execute'),
                        (cohort.trial.evidence, 'stage_kit')):
        monkeypatch.setattr(owner, name, forbidden)
    return cohort


def receipt(cohort, serial=1, status='passed'):
    """Construct the public trial format independently of trial/demo producers."""
    checks = {'runtime_sha256': 'd' * 64, 'checks_sha256': 'e' * 64,
              'check_ids': list(cohort.trial.evidence.CHECK_IDS)}
    evidence = {
        'kit': {'wheel_sha256': 'b' * 64, 'expected_runtime_sha256': 'c' * 64,
                'source_tree_sha256': 'a' * 64},
        'runtime': {'runtime_sha256': 'd' * 64, 'source_tree_sha256': 'a' * 64,
                    'expected_runtime_sha256': 'c' * 64},
        'self_check': checks, 'replay': checks,
    }
    record = {
        'trial_version': 'aau-offline-trial/1.0', 'manifest_sha256': '1' * 64,
        'verifier_sha256': '2' * 64, 'python_version': [3, 12, 7], 'platform': 'linux',
        'status': status, 'exit_code': int(status != 'passed'),
        'cleanup': 'pending' if status == 'incomplete' else 'removed',
        'stages': [], 'boundary': cohort.trial.BOUNDARY,
    }
    for index, name in enumerate(STAGES):
        stage = {'name': name, 'status': 'not_run', 'elapsed_ms': None, 'reason': None, 'evidence': {}}
        if status == 'passed' or index < 4:
            stage.update(status='passed', elapsed_ms=serial * 10 + index,
                         evidence=copy.deepcopy(evidence.get(name, {})))
        elif index == 4 and status == 'failed':
            stage.update(status='failed', elapsed_ms=serial * 10 + index, reason='command_failed')
        elif index == 4:
            stage['status'] = 'running'
        record['stages'].append(stage)
    return record


def controls(root, attempts):
    root.mkdir()
    (root / 'trials').mkdir()
    plan = {'plan_version': 'aau-offline-cohort-plan/1.0', 'manifest_sha256': '1' * 64,
            'verifier_sha256': '2' * 64,
            'slots': [{'slot': f'slot-{n:03d}', 'platform': 'linux', 'python': [3, 12]}
                      for n in range(1, len(attempts) + 1)]}
    register = {'register_version': 'aau-offline-cohort-register/1.0', 'plan_sha256': None, 'entries': []}
    for slot, pair in zip(plan['slots'], attempts):
        entry = {'slot': slot['slot'], 'first_sha256': None, 'retry_sha256': None}
        for name, value in zip(('first', 'retry'), pair):
            if value is not None:
                raw = value if isinstance(value, bytes) else encoded(value)
                target = root / 'trials' / slot['slot'] / name / 'trial.json'
                target.parent.mkdir(parents=True)
                target.write_bytes(raw)
                entry[name + '_sha256'] = sha(raw)
        register['entries'].append(entry)
    case = {'root': root, 'plan': plan, 'register': register}
    refresh(case)
    return case


def refresh(case):
    raw = encoded(case['plan'])
    case['pins'] = {'plan_sha256': sha(raw)}
    (case['root'] / 'plan.json').write_bytes(raw)
    case['register']['plan_sha256'] = sha(raw)
    raw = encoded(case['register'])
    case['pins']['register_sha256'] = sha(raw)
    (case['root'] / 'register.json').write_bytes(raw)


def paths(case):
    return [case['root'] / name for name in ('plan.json', 'register.json', 'trials')]


def review(cohort, case):
    return cohort.review(*paths(case), **case['pins'])


def argv(case, command, output):
    return [command, *map(str, paths(case)), '--plan-sha256', case['pins']['plan_sha256'],
            '--register-sha256', case['pins']['register_sha256'],
            '--out' if command == 'review' else '--report', str(output)]


def test_independent_first_pass_census_is_passive_and_read_only(passive, tmp_path):
    case = controls(tmp_path / 'cohort', [(receipt(passive, n), None) for n in (1, 2, 3)])
    before = {p.relative_to(case['root']): p.read_bytes() for p in case['root'].rglob('*') if p.is_file()}
    report = review(passive, case)
    assert report['exit_code'] == 0
    assert report['planned'] == report['first_counts']['passed'] == report['eligible_first_records'] == 3
    assert sum(report['first_counts'].values()) == sum(report['retry_counts'].values()) == 3
    assert report['retry_counts']['not_requested'] == 3
    assert report['recovered'] == 0
    assert report['kit_evidence'] == 'consistent'
    assert report['approval'] == report['independence'] == 'not_assessed'
    assert [row['slot'] for row in report['rows']] == ['slot-001', 'slot-002', 'slot-003']
    assert {p.relative_to(case['root']): p.read_bytes() for p in case['root'].rglob('*') if p.is_file()} == before


def test_retries_never_replace_first_denominator_or_first_stage_timings(passive, tmp_path):
    case = controls(tmp_path / 'cohort', [(receipt(passive, 1, 'failed'), receipt(passive, 80)),
                                        (receipt(passive, 2, 'incomplete'), receipt(passive, 90)), (None, None)])
    report = review(passive, case)
    assert report['exit_code'] == 1 and report['planned'] == 3
    assert {k: v for k, v in report['first_counts'].items() if v} == {'failed': 1, 'incomplete': 1, 'missing': 1}
    assert report['retry_counts']['passed'] == 2 and report['retry_counts']['not_requested'] == 1
    assert report['recovered'] == 1 and report['eligible_first_records'] == 2
    assert report['rows'][0]['first']['stopped_at'] == report['rows'][1]['first']['stopped_at'] == 'install'
    stages = {row['stage']: row for row in report['first_stages']}
    assert stages['python'] == {'stage': 'python', 'passed': 2, 'failed': 0, 'running': 0,
                                'not_run': 0, 'timed': 2, 'observed_ms': 30}
    assert stages['install'] == {'stage': 'install', 'passed': 0, 'failed': 1, 'running': 1,
                                 'not_run': 0, 'timed': 1, 'observed_ms': 14}
    assert stages['replay']['timed'] == 0 and stages['replay']['observed_ms'] is None
    assert stages['replay']['not_run'] == 2


@pytest.mark.parametrize('status', ['failed', 'incomplete'])
def test_adverse_retry_keeps_first_pass_but_prevents_overall_pass(passive, tmp_path, status):
    case = controls(tmp_path / 'cohort', [(receipt(passive), receipt(passive, 2, status))])
    report = review(passive, case)
    assert report['first_counts']['passed'] == 1 and report['retry_counts'][status] == 1
    assert report['exit_code'] == 1 and report['recovered'] == 0


def test_missing_first_with_successful_retry_is_not_recovered(passive, tmp_path):
    case = controls(tmp_path / 'cohort', [(None, receipt(passive))])
    report = review(passive, case)
    assert report['first_counts']['missing'] == report['retry_counts']['passed'] == 1
    assert report['recovered'] == report['eligible_first_records'] == 0 and report['exit_code'] == 1
    assert all(row['timed'] == 0 and row['observed_ms'] is None for row in report['first_stages'])


@pytest.mark.parametrize('attempt', ['first', 'retry'])
def test_registered_but_absent_receipt_stays_missing(passive, tmp_path, attempt):
    case = controls(tmp_path / 'cohort', [(receipt(passive), receipt(passive, 2))])
    (case['root'] / 'trials/slot-001' / attempt / 'trial.json').unlink()
    report = review(passive, case)
    assert report['rows'][0][attempt]['status'] == 'missing' and report['exit_code'] == 1


def test_repeated_receipt_excludes_all_copies_across_slots_and_attempts(passive, tmp_path):
    shared = receipt(passive)
    case = controls(tmp_path / 'cohort', [(shared, None), (receipt(passive, 2), shared), (shared, None)])
    report = review(passive, case)
    assert report['first_counts']['duplicate'] == 2 and report['retry_counts']['duplicate'] == 1
    assert report['first_counts']['passed'] == report['eligible_first_records'] == 1
    assert report['first_stages'][0]['observed_ms'] == 20 and report['exit_code'] == 1


@pytest.mark.parametrize('field,value', [('platform', 'win32'), ('python_version', [3, 13, 0])])
def test_wrong_runtime_is_not_an_eligible_pass(passive, tmp_path, field, value):
    record = receipt(passive)
    record[field] = value
    case = controls(tmp_path / 'cohort', [(record, None)])
    report = review(passive, case)
    assert report['first_counts']['wrong_runtime'] == 1 and report['eligible_first_records'] == 0
    assert report['exit_code'] == 1


def test_conflicting_kit_evidence_rejects_otherwise_valid_individual_passes(passive, tmp_path):
    different = receipt(passive, 2)
    different['stages'][1]['evidence']['wheel_sha256'] = 'f' * 64
    case = controls(tmp_path / 'cohort', [(receipt(passive), None), (different, None)])
    report = review(passive, case)
    assert report['first_counts']['passed'] == 2
    assert report['kit_evidence'] == 'conflicting' and report['exit_code'] == 1


@pytest.mark.parametrize('corruption', ['stage_order', 'runtime_relation', 'bool_elapsed', 'extra_secret', 'malformed'])
def test_registered_invalid_receipt_is_retained_as_diagnostic_not_control_error(passive, tmp_path, corruption):
    record = receipt(passive)
    if corruption == 'stage_order':
        record['stages'][2], record['stages'][3] = record['stages'][3], record['stages'][2]
    elif corruption == 'runtime_relation':
        record['stages'][6]['evidence']['source_tree_sha256'] = 'f' * 64
    elif corruption == 'bool_elapsed':
        record['stages'][0]['elapsed_ms'] = True
    elif corruption == 'extra_secret':
        record['message'] = SECRET
    else:
        record = ('{"private": "' + SECRET).encode()
    case = controls(tmp_path / 'cohort', [(record, None)])
    report = review(passive, case)
    assert report['first_counts']['invalid'] == 1 and report['exit_code'] == 1
    assert report['eligible_first_records'] == 0 and SECRET not in json.dumps(report)


def test_changed_receipt_is_invalid_until_independent_register_is_updated(passive, tmp_path):
    case = controls(tmp_path / 'cohort', [(receipt(passive), None)])
    target = case['root'] / 'trials/slot-001/first/trial.json'
    target.write_bytes(encoded(receipt(passive, 2)))
    assert review(passive, case)['first_counts']['invalid'] == 1
    case['register']['entries'][0]['first_sha256'] = sha(target.read_bytes())
    refresh(case)
    assert review(passive, case)['exit_code'] == 0


@pytest.mark.parametrize('mutation', ['extra_plan', 'zero_slots', 'too_many_slots', 'slot_order',
                                    'unsafe_slot', 'bool_python', 'unknown_platform', 'manifest_pin',
                                    'extra_register', 'missing_entry', 'entry_order', 'uppercase_receipt_pin'])
def test_closed_control_schema_and_limits(passive, tmp_path, mutation):
    case = controls(tmp_path / 'cohort', [(receipt(passive, 1), None), (receipt(passive, 2), None)])
    plan, register = case['plan'], case['register']
    if mutation == 'extra_plan':
        plan['instructions'] = SECRET
    elif mutation == 'zero_slots':
        plan['slots'] = []
    elif mutation == 'too_many_slots':
        plan['slots'] = [{'slot': f'slot-{i:03d}', 'platform': 'linux', 'python': [3, 12]} for i in range(1, 102)]
    elif mutation == 'slot_order':
        plan['slots'].reverse()
    elif mutation == 'unsafe_slot':
        plan['slots'][0]['slot'] = '../outside'
    elif mutation == 'bool_python':
        plan['slots'][0]['python'] = [3, True]
    elif mutation == 'unknown_platform':
        plan['slots'][0]['platform'] = SECRET
    elif mutation == 'manifest_pin':
        plan['manifest_sha256'] = 'A' * 64
    elif mutation == 'extra_register':
        register['instructions'] = SECRET
    elif mutation == 'missing_entry':
        register['entries'].pop()
    elif mutation == 'entry_order':
        register['entries'].reverse()
    else:
        register['entries'][0]['first_sha256'] = 'A' * 64
    refresh(case)
    with pytest.raises(ValueError):
        review(passive, case)


def test_full_hundred_missing_slots_preserve_declared_denominator(passive, tmp_path):
    case = controls(tmp_path / 'cohort', [(None, None)] * 100)
    report = review(passive, case)
    assert report['planned'] == report['first_counts']['missing'] == report['retry_counts']['not_requested'] == 100
    assert report['exit_code'] == 1 and report['kit_evidence'] == 'unavailable'


@pytest.mark.parametrize('control', ['plan', 'register'])
@pytest.mark.parametrize('mutation', ['wrong_pin', 'byte_change', 'oversized', 'duplicate_key'])
def test_controls_require_exact_independent_pins_and_bounded_unambiguous_json(passive, tmp_path, control, mutation):
    case = controls(tmp_path / 'cohort', [(receipt(passive), None)])
    target = case['root'] / (control + '.json')
    if mutation == 'wrong_pin':
        case['pins'][control + '_sha256'] = '0' * 64
    else:
        raw = target.read_bytes()
        if mutation == 'byte_change':
            raw += b' '
        elif mutation == 'oversized':
            raw += b' ' * 128_001
        else:
            key = control + '_version'
            raw = raw.replace(b'{', ('{"' + key + '": "duplicate",').encode(), 1)
        target.write_bytes(raw)
        if mutation != 'byte_change':
            case['pins'][control + '_sha256'] = sha(raw)
    with pytest.raises(ValueError):
        review(passive, case)


def test_register_cannot_reference_a_different_plan_even_when_both_byte_pins_match(passive, tmp_path):
    case = controls(tmp_path / 'cohort', [(receipt(passive), None)])
    case['register']['plan_sha256'] = '0' * 64
    raw = encoded(case['register'])
    (case['root'] / 'register.json').write_bytes(raw)
    case['pins']['register_sha256'] = sha(raw)
    with pytest.raises(ValueError):
        review(passive, case)


@pytest.mark.parametrize('extra', ['slot-004/first/trial.json', 'slot-001/retry/trial.json',
                                 'slot-001/first/notes.txt', 'notes.txt'])
def test_extra_layout_members_are_not_silently_ignored(passive, tmp_path, extra):
    case = controls(tmp_path / 'cohort', [(receipt(passive), None)])
    target = case['root'] / 'trials' / extra
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b'not admissible')
    with pytest.raises(ValueError):
        review(passive, case)


def test_oversized_receipt_is_a_structural_rejection(passive, tmp_path):
    case = controls(tmp_path / 'cohort', [(b' ' * 64_001, None)])
    with pytest.raises(ValueError):
        review(passive, case)


@pytest.mark.parametrize('member', ['plan.json', 'register.json', 'trials', 'trials/slot-001',
                                  'trials/slot-001/first', 'trials/slot-001/first/trial.json'])
def test_linked_controls_and_evidence_are_rejected(passive, tmp_path, member):
    case = controls(tmp_path / 'cohort', [(receipt(passive), None)])
    target = case['root'] / member
    moved = tmp_path / 'original'
    target.rename(moved)
    try:
        target.symlink_to(moved, target_is_directory=moved.is_dir())
    except OSError as exc:
        pytest.skip(f'symlink unavailable: {exc}')
    with pytest.raises(ValueError):
        review(passive, case)


def test_saved_review_replays_exactly_and_does_not_leak_invalid_receipt_messages(passive, tmp_path, capsys):
    case = controls(tmp_path / SECRET, [(('invalid-' + SECRET).encode(), None)])
    output = tmp_path / 'report.json'
    assert passive.main(argv(case, 'review', output)) == 1
    saved = output.read_bytes()
    assert passive.main(argv(case, 'verify', output)) == 1
    assert output.read_bytes() == saved
    assert SECRET not in saved.decode()
    report = json.loads(saved)
    report['exit_code'] = 0
    output.write_bytes(encoded(report))
    assert passive.main(argv(case, 'verify', output)) == 2
    captured = capsys.readouterr()
    assert SECRET not in captured.out + captured.err


@pytest.mark.parametrize('location', ['existing', 'inside_trials', 'linked'])
def test_report_output_never_overwrites_or_contaminates_inputs(passive, tmp_path, location):
    case = controls(tmp_path / 'cohort', [(receipt(passive), None)])
    output = tmp_path / 'report.json'
    original = b'preserve this output'
    if location == 'existing':
        output.write_bytes(original)
    elif location == 'inside_trials':
        output = case['root'] / 'trials/report.json'
    else:
        source = tmp_path / 'existing.json'
        source.write_bytes(original)
        try:
            output.symlink_to(source)
        except OSError as exc:
            pytest.skip(f'symlink unavailable: {exc}')
    assert passive.main(argv(case, 'review', output)) == 2
    if location == 'inside_trials':
        assert not output.exists()
    else:
        assert output.read_bytes() == original


def test_isolated_standard_library_demo_review_and_saved_replay(tmp_path):
    tool = TOOLS / 'offline_cohort.py'
    demo = tmp_path / 'demo'

    def run(*args):
        return subprocess.run([sys.executable, '-I', '-S', str(tool), *map(str, args)],
                              capture_output=True, text=True, timeout=30, check=False)

    result = run('demo', '--out', demo)
    assert result.returncode == 0, result.stderr
    expected = {'all-first-passed': 0, 'recovered-with-missing': 1, 'repeated-receipt': 1}
    for name, code in expected.items():
        root = demo / name
        case = {'root': root, 'pins': {key + '_sha256': sha((root / (key + '.json')).read_bytes())
                                      for key in ('plan', 'register')}}
        report = json.loads((root / 'report.json').read_bytes())
        assert report['exit_code'] == code and report['planned'] == 3
        assert run(*argv(case, 'verify', root / 'report.json')).returncode == code
        output = root / 'fresh-report.json'
        assert run(*argv(case, 'review', output)).returncode == code
        assert output.read_bytes() == (root / 'report.json').read_bytes()
    before = (demo / 'all-first-passed/report.json').read_bytes()
    assert run('demo', '--out', demo).returncode == 2
    assert (demo / 'all-first-passed/report.json').read_bytes() == before
