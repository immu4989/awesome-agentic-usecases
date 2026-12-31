"""Check access histories against native journeys, not just the totals on a saved report."""
import json
import shutil
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

import pytest

from aau_harness.burden_review import review_burden

TOOL = Path(__file__).resolve().parents[1] / 'tools/pilot_access.py'
pytestmark = pytest.mark.skipif(sys.version_info < (3, 11) or not TOOL.is_file(),
                                reason='pilot access requires a Python 3.11+ checkout')
ARMS = ('baseline', 'candidate')
SOURCES = ('plan', *ARMS, 'attempts')
EXITS = {'matched': 0, 'retry-shift': 1, 'assisted-handoff': 0, 'unknown-history': 1, 'not-started': 1}


def cli(cwd, *args, code=0):
    run = subprocess.run([sys.executable, '-I', '-B', '-S', str(TOOL), *map(str, args)],
                         cwd=cwd, capture_output=True, text=True, timeout=30)
    assert run.returncode == code, (run.stdout, run.stderr)
    assert 'Traceback' not in run.stderr and 'private-marker' not in run.stdout + run.stderr
    if code == 2:
        assert not run.stdout and run.stderr


def read(path):
    return json.loads(path.read_bytes())


def write(path, data):
    path.write_bytes(json.dumps(data).encode())
    return sha256(path.read_bytes()).hexdigest()


def pins(folder):
    return {key: sha256((folder / f'{key}.json').read_bytes()).hexdigest() for key in SOURCES}


def arguments(folder, controls=None):
    controls = controls or pins(folder)
    return [*(folder / f'{key}.json' for key in SOURCES),
            *(part for key in SOURCES for part in (f'--{key}-sha256', controls[key]))]


@pytest.fixture(scope='module')
def demos(tmp_path_factory):
    root = tmp_path_factory.mktemp('pilot access').resolve()
    cli(root, 'demo', '--out', 'examples')
    cases = root / 'examples'
    assert {p.name for p in cases.iterdir()} == set(EXITS)
    cli(root, 'verify-demo', cases)
    return cases


@pytest.mark.parametrize('name,code', EXITS.items())
def test_each_native_census_and_review_exit_survive_replay(demos, tmp_path, name, code):
    folder, root = demos / name, tmp_path.resolve()
    controls = pins(folder)
    assert controls == read(folder / 'pins.json')
    native = review_burden(*((folder / f'{key}.json').read_bytes() for key in ('plan', *ARMS)),
                           plan_sha256=controls['plan'])
    cli(root, 'create', *arguments(folder), '--out', 'fresh', code=code)
    out = root / 'fresh'
    cli(root, 'verify', *arguments(folder), '--report', out, code=code)
    assert {p.name for p in out.iterdir()} == {'report.json', 'review.html'}
    for p in out.iterdir():
        assert p.read_bytes() == (folder / 'review' / p.name).read_bytes()

    report = read(out / 'report.json')
    assert report['source_sha256'] == controls and report['exit_code'] == code
    assert report['human_review_required'] is True and report['approval'] == 'not_assessed'
    overall = report['overall']
    assert overall['planned'] == len(native['rows'])
    for arm in ARMS:
        side = overall[arm]
        for key in ('completed', 'active_min_s'):
            assert side[key] == native['scopes'][0][arm][key]
        assert side['contacts'] == sum(row[arm]['contacts'] or 0 for row in native['rows'])
    after = overall['candidate']
    if name == 'assisted-handoff':
        planned = overall['planned']
        assert (after['contacts'], after['attempts'], after['assisted_attempts']) == (planned + 1, planned, 1)
        assert (after['first_completed'], after['retry_cases']) == (planned, 0)
        assert sum(row['candidate']['channel_switches'] for row in native['rows']) == 1
    elif name == 'unknown-history':
        assert after['completed'] == overall['planned']
        assert after['unknown'] == overall['first_unresolved'] == 1 and after['no_start'] == 0
        assert after['first_upper'] == after['first_completed'] + 1
        assert native['rows'][0]['candidate']['contacts'] == 2
        assert after['successful_attempts'] == after['attempts'] == 3
        assert '3 of 3' in (out / 'review.html').read_text(encoding='utf-8')
    elif name == 'not-started':
        assert after['unknown'] == after['no_start'] == overall['first_unresolved'] == 1
        assert after['first_upper'] == after['first_completed'] + 1


def test_identical_journeys_and_attempt_totals_can_hide_more_retried_cases(demos):
    matched, shifted = (demos / name for name in ('matched', 'retry-shift'))
    for key in ('plan', *ARMS):
        assert (matched / f'{key}.json').read_bytes() == (shifted / f'{key}.json').read_bytes()
    for folder in (matched, shifted):
        overall = read(folder / 'review/report.json')['overall']
        for arm in ARMS:
            side = overall[arm]
            assert (side['completed'], side['active_min_s'], side['contacts']) == (4, 380, 7)
            assert (side['attempts'], side['assisted_attempts']) == (6, 1)
            first, retries = (2, 2) if folder == shifted and arm == 'candidate' else (3, 1)
            assert side['first_completed'] == side['first_upper'] == first
            assert side['retry_cases'] == retries
        assert overall['first_losses'] - overall['first_gains'] == int(folder == shifted)


def history(*ends):
    return [{'end_contact': end, 'assisted': False,
             'outcome': 'completed' if i == len(ends) - 1 else 'not_completed'}
            for i, end in enumerate(ends)]


def paired_inputs(root):
    """Two cases change in opposite directions. Record order also switches, independently."""
    folder = root / 'private-marker'
    folder.mkdir()
    plan = {'plan_version': 'aau-burden-plan/1.0', 'basis': 'synthetic', 'horizon_s': 10,
            'case_ids': ['A', 'B'], 'groups': []}
    register = {'attempts_version': 'aau-pilot-access/1.0'}
    activity = [{'kind': 'contact', 'channel': 'web', 'start_s': 0, 'end_s': 1},
                {'kind': 'wait', 'start_s': 1, 'end_s': 4},
                {'kind': 'contact', 'channel': 'phone', 'start_s': 4, 'end_s': 5}]
    for arm in ARMS:
        ledger = {'format_version': 'aau-burden-ledger/1.0', 'arm': arm,
                  'journeys': [dict(case_id=case, state='completed', observed_until_s=5,
                                    activities=activity, outlay_cents=0) for case in plan['case_ids']]}
        pin = write(folder / f'{arm}.json', ledger)
        plan[arm + '_sha256'] = pin
        first, retry = ('A', 'B') if arm == 'baseline' else ('B', 'A')
        register[arm] = {'arm': arm, 'ledger_sha256': pin, 'records': [
            {'case_id': first, 'attempts': history(2)}, {'case_id': retry, 'attempts': history(1, 2)}]}
    register['plan_sha256'] = write(folder / 'plan.json', plan)
    return folder, register


def test_equal_counts_do_not_cancel_a_paired_loss_or_turn_a_channel_switch_into_a_retry(tmp_path):
    root = tmp_path.resolve()
    folder, register = paired_inputs(root)
    write(folder / 'attempts.json', register)
    cli(root, 'create', *arguments(folder), '--out', 'result', code=1)
    overall = read(root / 'result/report.json')['overall']
    assert overall['first_losses'] == overall['first_gains'] == 1
    assert overall['first_unresolved'] == 0
    for arm in ARMS:
        side = overall[arm]
        assert (side['first_completed'], side['retry_cases'], side['attempts'], side['contacts']) == (1, 1, 3, 4)


def test_unknown_attempts_cannot_erase_an_observed_noncompletion(demos, tmp_path):
    root = tmp_path.resolve()
    folder = shutil.copytree(demos / 'not-started', root / 'inputs')
    register = read(folder / 'attempts.json')
    stopped, = [r for r in register['candidate']['records'] if r['attempts'] == []]
    stopped['attempts'] = None
    write(folder / 'attempts.json', register)
    cli(root, 'create', *arguments(folder), '--out', 'new', code=1)
    report = read(root / 'new/report.json')
    side = report['overall']['candidate']
    assert side['unknown'] == 2 and side['no_start'] == 0
    assert (side['first_completed'], side['first_upper']) == (2, 3)
    assert 'candidate_abandoned' in report['flags'] and 'candidate_missing' in report['flags']
    for group in report['groups']:
        assert group['candidate']['first_upper'] <= group['planned']


def test_long_valid_histories_do_not_require_copying_the_register_into_the_report(tmp_path):
    root = tmp_path.resolve()
    folder, register = paired_inputs(root)
    plan = read(folder / 'plan.json')
    count = 8000
    plan.update(case_ids=['A'], horizon_s=count, groups=[{'group_id': 'solo', 'case_ids': ['A']}])
    activities = [{'kind': 'contact', 'channel': 'web', 'start_s': i, 'end_s': i + 1} for i in range(count)]
    for arm in ARMS:
        ledger = read(folder / f'{arm}.json')
        row = ledger['journeys'][0]
        row.update(activities=activities, observed_until_s=count)
        ledger['journeys'] = [row]
        pin = write(folder / f'{arm}.json', ledger)
        plan[arm + '_sha256'] = register[arm]['ledger_sha256'] = pin
        register[arm]['records'] = [{'case_id': 'A', 'attempts': history(*range(1, count + 1))}]
    register['plan_sha256'] = write(folder / 'plan.json', plan)
    write(folder / 'attempts.json', register)
    cli(root, 'create', *arguments(folder), '--out', 'bounded')
    report = read(root / 'bounded/report.json')
    assert report['groups'][0] == {'group_id': 'solo', **report['overall']}
    assert report['overall']['candidate']['attempts'] == count
    assert report['overall']['candidate']['successful_attempts'] == 1
    assert report['overall']['candidate']['retry_cases'] == 1


def test_a_pair_unknown_on_both_sides_counts_once(tmp_path):
    root = tmp_path.resolve()
    folder, register = paired_inputs(root)
    for arm in ARMS:
        for row in register[arm]['records']:
            row['attempts'] = None
    write(folder / 'attempts.json', register)
    cli(root, 'create', *arguments(folder), '--out', 'result', code=1)
    overall = read(root / 'result/report.json')['overall']
    assert overall['first_unresolved'] == overall['planned'] == 2
    assert overall['first_losses'] == overall['first_gains'] == 0
    for arm in ARMS:
        side = overall[arm]
        assert side['unknown'] == side['first_upper'] == side['completed'] == 2
        assert side['first_completed'] == side['no_start'] == 0
        assert side['successful_attempts'] == side['attempts'] == 0
    assert (root / 'result/review.html').read_text(encoding='utf-8').count('No known attempts') == 2


@pytest.mark.parametrize('defect', [
    'version', 'plan_pin', 'baseline_pin', 'candidate_pin', 'wrong_arm', 'duplicate', 'foreign', 'omitted',
    'empty', 'early_completion', 'never_completed', 'assisted_integer', 'extra_field', 'duplicate_key',
    'short', 'past_contacts', 'reused', 'backwards', 'zero', 'boolean', 'float',
])
def test_repinning_cannot_legalize_an_invalid_attempt_history(tmp_path, defect):
    root = tmp_path.resolve()
    folder, register = paired_inputs(root)
    side = register['candidate']
    records = side['records']
    steps = records[1]['attempts']
    bad_ends = {'short': [1], 'past_contacts': [1, 3], 'reused': [1, 1, 2],
                'backwards': [2, 1, 2], 'zero': [0, 2], 'boolean': [True, 2], 'float': [1.0, 2]}
    if defect in bad_ends:
        records[1]['attempts'] = history(*bad_ends[defect])
    elif defect == 'version':
        register['attempts_version'] = 'aau-pilot-access/9.0'
    elif defect == 'plan_pin':
        register['plan_sha256'] = '0' * 64
    elif defect.endswith('_pin'):
        register[defect.removesuffix('_pin')]['ledger_sha256'] = '0' * 64
    elif defect == 'wrong_arm':
        side['arm'] = 'baseline'
    elif defect == 'duplicate':
        records[0]['case_id'] = records[1]['case_id']
    elif defect == 'foreign':
        records[0]['case_id'] = 'private-marker'
    elif defect == 'omitted':
        records.pop()
    elif defect == 'empty':
        records[0]['attempts'] = []
    elif defect == 'early_completion':
        steps[0]['outcome'] = 'completed'
    elif defect == 'never_completed':
        steps[-1]['outcome'] = 'not_completed'
    elif defect == 'assisted_integer':
        steps[0]['assisted'] = 1
    elif defect == 'extra_field':
        steps[0]['approved'] = True
    path = folder / 'attempts.json'
    write(path, register)
    if defect == 'duplicate_key':
        path.write_bytes(b'{"candidate":null,' + path.read_bytes()[1:])
    cli(root, 'create', *arguments(folder), '--out', 'rejected', code=2)
    assert not (root / 'rejected').exists()


@pytest.mark.parametrize('change', ['impute_zero', 'invent_contact', 'omit_unknown'])
def test_missing_journey_cannot_be_reclassified_as_a_confirmed_nonstart(demos, tmp_path, change):
    root = tmp_path.resolve()
    folder = shutil.copytree(demos / 'not-started', root / 'inputs')
    register = read(folder / 'attempts.json')
    records = register['candidate']['records']
    missing, = [row for row in records if row['attempts'] is None]
    if change == 'omit_unknown':
        records.remove(missing)
    else:
        missing['attempts'] = [] if change == 'impute_zero' else history(1)
    write(folder / 'attempts.json', register)
    cli(root, 'create', *arguments(folder), '--out', 'rejected', code=2)
    assert not (root / 'rejected').exists()


@pytest.mark.parametrize('source', SOURCES)
def test_separate_source_pins_are_not_optional(demos, tmp_path, source):
    folder = demos / 'matched'
    controls = pins(folder)
    controls[source] = '0' * 64
    cli(tmp_path, 'create', *arguments(folder, controls), '--out', 'rejected', code=2)
    assert not (tmp_path / 'rejected').exists()


@pytest.mark.parametrize('member', ['report.json', 'review.html', 'extra.txt'])
def test_matched_report_cannot_replace_the_retry_finding_even_with_identical_ledgers(demos, tmp_path, member):
    root = tmp_path.resolve()
    source = demos / 'retry-shift'
    out = shutil.copytree(source / 'review', root / 'changed')
    replacement = b'private-marker' if member == 'extra.txt' else (demos / 'matched/review' / member).read_bytes()
    (out / member).write_bytes(replacement)
    cli(root, 'verify', *arguments(source), '--report', out, code=2)
    cli(root, 'create', *arguments(source), '--out', out, code=2)
    assert (out / member).read_bytes() == replacement
