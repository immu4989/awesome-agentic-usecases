"""Can a different review order meet the same deadlines? Check the complete pinned queue offline."""
from pathlib import Path
from runpy import run_path
import sys


TOOLS = Path(__file__).resolve().parent
sys.path[:0] = [str(TOOLS), str(TOOLS.parent / 'src')]
from aau_harness.agent_bom import MAX_JSON_BYTES, digest, rendered  # noqa: E402
from aau_harness.referral_review import _exact, _pinned  # noqa: E402
from aau_harness.review_queue import review_queue  # noqa: E402
from pilot_capacity_html import EXAMPLES, render  # noqa: E402
from pilot_capacity_math import diagnose  # noqa: E402
from pilot_review_cli import require, run  # noqa: E402


SOURCES = ('queue', 'routing', 'evaluation', 'items', 'proposal')
BOUNDARY = ('A timing diagnostic, not a scheduling policy, staffing recommendation or approval. '
            'No service is assigned. Review the assumptions, incomplete clocks and original routing failures '
            'separately. An on-time finish does not establish a correct decision or delivered remedy.')


def example(name):
    fixture = TOOLS.parent / 'examples/evaluation-review/review_queue.py'
    queue, routing, evaluation, items = run_path(str(fixture))['example_inputs']()['one-slot']
    rows = sorted(items['items'], key=lambda row: (row['scenario_id'], row['repeat']))
    deadlines = {'pressure': [6, 6, 6, 12], 'order': [12, 6, 6, 12], 'fits': [3, 6, 9, 12],
                 'fragmented': [4, 12, 12, 12], 'packing': [6] * 4, 'unknown': [3, 6, None, 15]}
    for row, deadline in zip(rows, deadlines[name]):
        row['deadline_s'] = deadline
    slot = queue['workers'][0]
    assignments = None
    if name in ('pressure', 'order'):
        assignments = [{'job_row': n, 'worker_id': slot['worker_id'], 'start_s': start}
                       for n, start in enumerate((6, 0, 3, 9), 1)]
    if name == 'fragmented':
        slot['windows'] = [{'start_s': a, 'end_s': b} for a, b in [(0, 2), (2, 4), (4, 12)]]
        for row in rows[1:]:
            row['service_s'] = 2
    if name == 'packing':
        slot['windows'][0]['end_s'] = 6
        queue['workers'].append({'worker_id': 'review-slot-b', 'windows': [{'start_s': 0, 'end_s': 6}]})
        for row, service in zip(rows, (4, 4, 3, 1)):
            row['service_s'] = service
    if name == 'unknown':
        slot['windows'][0]['end_s'] = 6
    raw = {'queue': rendered(queue), 'routing': routing, 'evaluation': rendered(evaluation), 'items': rendered(items)}
    raw['proposal'] = rendered({'proposal_version': 'aau-capacity-proposal/1.0', 'assignments': assignments,
                                'source_sha256': {key: digest(value) for key, value in raw.items()}})
    return raw


def _alternative(proposal, jobs, workers, pins):
    """Check a supplied witness, never search for or recommend an ordering."""
    _exact(proposal, {'proposal_version', 'source_sha256', 'assignments'}, 'proposal')
    require(proposal['proposal_version'] == 'aau-capacity-proposal/1.0'
            and proposal['source_sha256'] == {key: pins[key] for key in SOURCES[:-1]})
    rows = proposal['assignments']
    if rows is None:
        return None
    require(type(rows) is list and len(rows) == len(jobs))
    windows = {w['worker_id']: w['windows'] for w in workers}
    schedule, occupied, missed = {}, {}, []
    for row in rows:
        _exact(row, {'job_row', 'start_s', 'worker_id'}, 'assignment')
        n, start, slot = row['job_row'], row['start_s'], row['worker_id']
        require(type(n) is int and 1 <= n <= len(jobs) and n not in schedule)
        job = jobs[n - 1]
        require(type(start) is int and start >= job['arrival_s'] and slot in windows)
        end = start + job['service_s']
        require(any(w['start_s'] <= start and end <= w['end_s'] for w in windows[slot]))
        occupied.setdefault(slot, []).append((start, end))
        schedule[n] = {**row, 'finish_s': end}
        if job['deadline_s'] is not None and end > job['deadline_s']:
            missed.append(n)
    for spans in occupied.values():
        spans.sort()
        require(all(prev[1] <= curr[0] for prev, curr in zip(spans, spans[1:])))
    return {'schedule': [schedule[n] for n in sorted(schedule)], 'missed_rows': sorted(missed)}


def build(raw, pins):
    queue, _, evaluation, items, proposal = (_pinned(raw[key], pins[key], key) for key in SOURCES)
    native = review_queue(raw['queue'], raw['routing'], evaluation, items, queue_plan_sha256=pins['queue'])
    jobs, workers = native['jobs'], queue['workers']
    alt = _alternative(proposal, jobs, workers, pins)
    check = diagnose(jobs, workers, queue['horizon_s'])
    counts = native['counts']
    flags = []
    for condition, flag in ((not jobs, 'no_referrals'), (counts['known_deadline_failures'], 'fifo_misses'),
                            (counts['not_scheduled'], 'fifo_unscheduled'), (check['unknown_rows'], 'unknown_deadlines'),
                            (check['later_rows'], 'beyond_horizon'), (alt and alt['missed_rows'], 'alternative_misses')):
        if condition:
            flags.append(flag)
    if check['bottleneck'] or check['unfit_rows']:
        state = 'shortage_proved'
        require(counts['known_deadline_failures'] and (not alt or alt['missed_rows']))
    elif not jobs:
        state = 'no_referrals'
    elif check['unknown_rows'] or check['later_rows']:
        state = 'incomplete_deadlines'
    elif not counts['known_deadline_failures']:
        state = 'fifo_meets_deadlines'
    elif alt and not alt['missed_rows']:
        state = 'alternative_meets_deadlines'
    else:
        state = 'unresolved'
    threshold = next(t for t in native['routing_review']['thresholds'] if t['threshold'] == queue['threshold'])
    report = {'schema': 'aau-pilot-capacity-review/1.0', 'source_sha256': pins,
              'native_report_sha256': digest(rendered(native)), 'native_counts': counts,
              'routing_status': threshold['status'], 'queue': queue, 'jobs': jobs, 'diagnosis': check,
              'alternative': alt, 'state': state, 'flags': flags, 'exit_code': int(bool(flags)),
              'human_review_required': True, 'approval': 'not_assessed', 'boundary': BOUNDARY}
    files = {'report.json': rendered(report), 'review.html': render(report)}
    require(all(len(data) <= MAX_JSON_BYTES for data in files.values()))
    return report, files


def validate(name, result):
    state, misses = {'pressure': ('shortage_proved', 1), 'order': ('alternative_meets_deadlines', 1),
                     'fits': ('fifo_meets_deadlines', 0), 'fragmented': ('shortage_proved', 2),
                     'packing': ('unresolved', 2), 'unknown': ('incomplete_deadlines', 0)}[name]
    require(result['state'] == state and result['native_counts']['known_deadline_failures'] == misses)
    require(result['exit_code'] == int(name != 'fits'))
    if name in ('pressure', 'order'):
        require(result['alternative']['missed_rows'] == ([1] if name == 'pressure' else []))
    if name == 'pressure':
        require(result['diagnosis']['bottleneck'] == {
            'start_s': 0, 'end_s': 6, 'required_s': 9, 'available_s': 6, 'shortfall_s': 3,
            'minimum_misses': 1, 'rows': [1, 2, 3]})


def main(argv=None):
    return run(__doc__, SOURCES, EXAMPLES, example, build, validate, render, argv)


if __name__ == '__main__':
    raise SystemExit(main())
