"""Replay the native queue and challenge proposed schedules without trusting saved verdicts."""
import json
import shutil
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

import pytest

from aau_harness.agent_bom import rendered
from aau_harness.review_queue import review_queue

TOOL = Path(__file__).resolve().parents[1] / 'tools/pilot_capacity.py'
pytestmark = pytest.mark.skipif(sys.version_info < (3, 11) or not TOOL.is_file(),
                                reason='pilot capacity requires a Python 3.11+ checkout')
NATIVE = ('queue', 'routing', 'evaluation', 'items')
SOURCES = (*NATIVE, 'proposal')
STATES = {'pressure': 'shortage_proved', 'order': 'alternative_meets_deadlines',
          'fits': 'fifo_meets_deadlines', 'fragmented': 'shortage_proved',
          'packing': 'unresolved', 'unknown': 'incomplete_deadlines'}


def cli(cwd, *args, code=0):
    run = subprocess.run([sys.executable, '-I', '-B', '-S', str(TOOL), *map(str, args)],
                         cwd=cwd, capture_output=True, text=True, timeout=30)
    assert run.returncode == code, (run.stdout, run.stderr)
    assert 'Traceback' not in run.stderr and 'private-marker' not in run.stdout + run.stderr
    if code == 2:
        assert not run.stdout and run.stderr


def read(path):
    return json.loads(path.read_bytes())


def pins(folder, sources=SOURCES):
    return {name: sha256((folder / f'{name}.json').read_bytes()).hexdigest() for name in sources}


def arguments(folder, controls=None):
    controls = pins(folder) if controls is None else controls
    return [*(folder / f'{name}.json' for name in SOURCES),
            *(part for name in SOURCES for part in (f'--{name}-sha256', controls[name]))]


@pytest.fixture(scope='module')
def demos(tmp_path_factory):
    root = tmp_path_factory.mktemp('capacity checks').resolve()
    cli(root, 'demo', '--out', 'demos')
    cases = root / 'demos'
    assert {p.name for p in cases.iterdir()} == set(STATES)
    cli(root, 'verify-demo', cases)
    return cases


@pytest.mark.parametrize('name,state', STATES.items())
def test_native_queue_is_preserved_even_if_an_alternative_works(demos, tmp_path, name, state):
    folder, root = demos / name, tmp_path.resolve()
    code = int(name != 'fits')
    controls = pins(folder)
    assert controls == read(folder / 'pins.json')
    cli(root, 'create', *arguments(folder), '--out', 'fresh', code=code)
    out = root / 'fresh'
    cli(root, 'verify', *arguments(folder), '--report', out, code=code)
    assert {p.name for p in out.iterdir()} == {'report.json', 'review.html'}
    for p in out.iterdir():
        assert p.read_bytes() == (folder / 'review' / p.name).read_bytes()

    report = read(out / 'report.json')
    native = review_queue((folder / 'queue.json').read_bytes(), (folder / 'routing.json').read_bytes(),
                          read(folder / 'evaluation.json'), read(folder / 'items.json'),
                          queue_plan_sha256=controls['queue'])
    assert report['state'] == state and report['exit_code'] == code
    assert report['human_review_required'] is True and report['approval'] == 'not_assessed'
    assert report['native_report_sha256'] == sha256(rendered(native)).hexdigest()
    assert report['native_counts'] == native['counts'] and report['jobs'] == native['jobs']
    assert report['source_sha256'] == controls
    diagnosis = report['diagnosis']
    proposal = read(folder / 'proposal.json')
    assert proposal['source_sha256'] == pins(folder, NATIVE)
    if proposal['assignments'] is None:
        assert report['alternative'] is None
    if name in ('pressure', 'order'):
        missed = [i for i, job in enumerate(native['jobs'], 1)
                  if job['deadline_status'] in ('after_declared_deadline', 'not_completed_by_declared_deadline')]
        assert missed == [3]
        assert len(report['alternative']['schedule']) == len(native['jobs'])
        assert report['alternative']['missed_rows'] == ([1] if name == 'pressure' else [])
        assert (diagnosis['bottleneck'] is not None) == (name == 'pressure')
    elif name == 'fragmented':
        assert diagnosis['unfit_rows']
    elif name == 'packing':
        assert not diagnosis['unfit_rows'] and diagnosis['bottleneck'] is None
        assert native['counts']['known_deadline_failures'] > 0
    elif name == 'unknown':
        assert diagnosis['unknown_rows'] == [3] and diagnosis['later_rows'] == [4]


def schedule(demos, root, change=None):
    """One worker, two touching shifts. Every task takes exactly two seconds."""
    folder = root / 'inputs'
    folder.mkdir()
    for name in ('evaluation', 'routing'):
        shutil.copyfile(demos / 'order' / f'{name}.json', folder / f'{name}.json')
    queue, items = (read(demos / 'order' / f'{name}.json') for name in ('queue', 'items'))
    n = len(items['items'])
    worker = 'review-slot-a'
    boundary = 1 if change == 'straddle' else 2
    queue.update(horizon_s=2 * n, workers=[{'worker_id': worker, 'windows': [
        {'start_s': 0, 'end_s': boundary}, {'start_s': boundary, 'end_s': 2 * n}]}])
    for item in items['items']:
        item.update(arrival_s=1 if change == 'early' else 0, service_s=2, deadline_s=2 * n)
    if change == 'omitted_job':
        items['items'].pop()
    for name, rows in [('queue', queue), ('items', items)]:
        (folder / f'{name}.json').write_bytes(rendered(rows))
    slots = [dict(worker_id=worker, job_row=i + 1, start_s=2 * i) for i in range(n)]
    proposal = dict(proposal_version='aau-capacity-proposal/1.0', source_sha256=pins(folder, NATIVE),
                    assignments=slots)
    if change == 'omitted':
        slots.pop()
    elif change == 'duplicate':
        slots[-1]['job_row'] = 1
    elif change == 'overlap':
        slots[-1]['start_s'] -= 1
    elif change == 'invented':
        slots[-1]['worker_id'] = 'private-marker'
    elif change == 'outside':
        slots[-1]['start_s'] += 1
    elif change == 'boolean':
        slots[0]['job_row'] = True
    elif change == 'claimed_finish':
        slots[-1]['finish_s'] = 2 * n
    elif change == 'fractional':
        slots[0]['start_s'] = 0.0
    elif change in NATIVE:
        proposal['source_sha256'][change] = '0' * 64
    (folder / 'proposal.json').write_bytes(rendered(proposal))
    return folder


def test_touching_shifts_allow_a_handoff_and_finishing_at_the_deadline(demos, tmp_path):
    root = tmp_path.resolve()
    case = schedule(demos, root)
    cli(root, 'create', *arguments(case), '--out', 'review')
    report = read(root / 'review/report.json')
    assert report['native_counts']['known_deadline_failures'] == 0
    assert report['alternative']['missed_rows'] == []


def test_without_the_proposal_an_ordering_fix_is_not_established(demos, tmp_path):
    root = tmp_path.resolve()
    source = shutil.copytree(demos / 'order', root / 'source')
    proposal = read(source / 'proposal.json')
    proposal['assignments'] = None
    (source / 'proposal.json').write_bytes(rendered(proposal))
    cli(root, 'create', *arguments(source), '--out', 'new', code=1)
    result = read(root / 'new/report.json')
    assert result['alternative'] is None and result['state'] == 'unresolved'
    assert result['native_counts']['known_deadline_failures'] == 1


def test_simultaneous_service_by_different_workers_is_valid(demos, tmp_path):
    root = tmp_path.resolve()
    folder = schedule(demos, root)
    queue, proposal = (read(folder / f'{name}.json') for name in ('queue', 'proposal'))
    queue['workers'].append({'worker_id': 'second', 'windows': [{'start_s': 0, 'end_s': 2}]})
    (folder / 'queue.json').write_bytes(rendered(queue))
    proposal['source_sha256'] = pins(folder, NATIVE)
    proposal['assignments'][1].update(worker_id='second', start_s=0)
    proposal['assignments'].reverse()
    (folder / 'proposal.json').write_bytes(rendered(proposal))
    cli(root, 'create', *arguments(folder), '--out', 'new')
    alternate = read(root / 'new/report.json')['alternative']
    assert alternate['missed_rows'] == []
    assert [(row['job_row'], row['finish_s']) for row in alternate['schedule'][:2]] == [(1, 2), (2, 2)]


@pytest.mark.parametrize('change', [*NATIVE, 'straddle', 'early', 'omitted_job', 'omitted', 'duplicate',
                                    'overlap', 'invented', 'outside', 'boolean', 'claimed_finish', 'fractional'])
def test_repinning_cannot_conceal_bad_join_or_infeasible_assignment(demos, tmp_path, change):
    root = tmp_path.resolve()
    case = schedule(demos, root, change)
    cli(root, 'create', *arguments(case), '--out', 'rejected', code=2)
    assert not (root / 'rejected').exists()


@pytest.mark.parametrize('source', SOURCES)
def test_external_control_for_every_input_is_enforced(demos, tmp_path, source):
    folder = demos / 'order'
    controls = pins(folder)
    controls[source] = '0' * 64
    cli(tmp_path, 'create', *arguments(folder, controls), '--out', 'rejected', code=2)
    assert not (tmp_path / 'rejected').exists()


@pytest.mark.parametrize('member', ['report.json', 'review.html', 'extra.txt'])
def test_replay_refuses_a_surrogate_finding_or_extra_file_without_repair(demos, tmp_path, member):
    root = tmp_path.resolve()
    out = shutil.copytree(demos / 'pressure/review', root / 'review')
    replacement = b'private-marker' if member == 'extra.txt' else (demos / 'order/review' / member).read_bytes()
    (out / member).write_bytes(replacement)
    cli(root, 'verify', *arguments(demos / 'pressure'), '--report', out, code=2)
    cli(root, 'create', *arguments(demos / 'pressure'), '--out', out, code=2)
    assert (out / member).read_bytes() == replacement
