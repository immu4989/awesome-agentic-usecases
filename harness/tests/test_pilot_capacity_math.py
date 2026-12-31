"""Check capacity witnesses against individual seconds, job subsets and legal schedules."""
from itertools import combinations, product
from pathlib import Path
from runpy import run_path

import pytest

TOOL = Path(__file__).resolve().parents[1] / 'tools/pilot_capacity_math.py'
pytestmark = pytest.mark.skipif(not TOOL.is_file(), reason='checkout-only pilot capacity diagnostic')


@pytest.fixture(scope='module')
def diagnose():
    return run_path(str(TOOL))['diagnose']


def inputs(rows, shifts):
    jobs = [dict(arrival_s=a, service_s=s, deadline_s=d) for a, s, d in rows]
    workers = [dict(worker_id=f'w{i}', windows=[dict(start_s=a, end_s=b) for a, b in windows])
               for i, windows in enumerate(shifts)]
    return jobs, workers


def placements(row, shifts):
    """Each possible nonpreemptive assignment as the worker-seconds it occupies."""
    arrival, duration, deadline = row
    return [frozenset((worker, t) for t in range(start, start + duration))
            for worker, windows in enumerate(shifts) for a, b in windows
            for start in range(a, b - duration + 1)
            if arrival <= start and start + duration <= deadline]


def best_misses(choices):
    # Explore all service orders, including not completing a job. No FIFO restriction.
    return min(schedule.count(None) for schedule in product(*([None, *slots] for slots in choices))
               if all(a.isdisjoint(b) for a, b in combinations(filter(None, schedule), 2)))


def witness(rows, shifts, horizon):
    capacity = [sum(a <= t < b for windows in shifts for a, b in windows) for t in range(horizon)]
    best = None
    for start, end in combinations(range(horizon + 1), 2):
        inside = {i: s for i, (a, s, d) in enumerate(rows, 1) if d is not None and start <= a < d <= end}
        need, available = sum(inside.values()), sum(capacity[start:end])
        gap = need - available
        if gap <= 0:
            continue
        # Try every set of missed jobs, not just the largest jobs first.
        misses = min(n for n in range(1, len(inside) + 1)
                     if any(sum(subset) >= gap for subset in combinations(inside.values(), n)))
        rank = (-gap, end - start, start)
        if best is None or rank < best[0]:
            best = rank, dict(start_s=start, end_s=end, required_s=need, available_s=available,
                              shortfall_s=gap, rows=list(inside), minimum_misses=misses)
    return None if best is None else best[1]


def check(diagnose, rows, shifts, horizon):
    slots = {i: placements(row, shifts) for i, row in enumerate(rows, 1)
             if row[2] is not None and row[2] <= horizon}
    result = diagnose(*inputs(rows, shifts), horizon)
    assert result == {
        'unknown_rows': [i for i, row in enumerate(rows, 1) if row[2] is None],
        'later_rows': [i for i, row in enumerate(rows, 1) if row[2] is not None and row[2] > horizon],
        'unfit_rows': [i for i, options in slots.items() if not options],
        'bottleneck': witness(rows, shifts, horizon),
    }, (rows, shifts)
    optimal = best_misses(slots.values())
    assert len(result['unfit_rows']) <= optimal
    bound = result['bottleneck']
    if bound:
        assert bound['minimum_misses'] <= best_misses([slots[i] for i in bound['rows']]) <= optimal
    return result, optimal


def test_every_pair_over_three_seconds_with_single_split_and_parallel_workers(diagnose):
    jobs = [(a, s, d) for a, d in combinations(range(4), 2) for s in (1, 2, 3)]
    windows = list(combinations(range(4), 2))
    rosters = [[], *[[[window]] for window in windows], [[(0, 1), (1, 3)]],
               [[(0, 1), (2, 3)]], [[(0, 2)], [(1, 3)]]]
    for rows, shifts in product(product(jobs, repeat=2), rosters):
        check(diagnose, rows, shifts, 3)


def test_fragmentation_can_force_a_miss_without_an_individual_or_aggregate_witness(diagnose):
    rows = [(0, 2, 7)] * 3
    split, misses = check(diagnose, rows, [[(0, 3), (4, 7)]], 7)
    continuous, control = check(diagnose, rows, [[(0, 6)]], 7)
    assert split == continuous == dict(unknown_rows=[], later_rows=[], unfit_rows=[], bottleneck=None)
    assert (misses, control) == (1, 0)


def test_unknown_later_and_impossible_deadlines_keep_original_row_numbers(diagnose):
    rows = [(2, 2, 3), (0, 99, None), (1, 4, 5), (1, 1, 1), (2, 1, 0), (0, 4, 4)]
    result, _ = check(diagnose, rows, [[(0, 4)]], 4)
    assert result['unknown_rows'] == [2] and result['later_rows'] == [3]
    assert result['unfit_rows'] == [1, 4, 5] and result['bottleneck']['rows'] == [1, 6]
    check(diagnose, [], [], 4)
    check(diagnose, [(0, 1, None), (0, 1, 5)], [], 4)


@pytest.mark.parametrize('rows,start', [
    ([(0, 3, 2), (4, 2, 5)], 4),  # Shorter interval wins despite starting later.
    ([(4, 2, 5), (0, 2, 1)], 0),  # Equal lengths: earliest, not the first input.
])
def test_equal_shortfalls_have_stable_witnesses(diagnose, rows, start):
    result, _ = check(diagnose, rows, [[(0, 5)]], 5)
    assert result['bottleneck']['start_s'] == start


@pytest.mark.parametrize('seconds,expected', [(4, 2), (3, 2), (2, 3)])
def test_minimum_misses_counts_jobs_not_seconds(diagnose, seconds, expected):
    rows = [(0, duration, 4) for duration in (1, 2, 3, 3)]
    result, _ = check(diagnose, rows, [[(0, seconds)]], 4)
    assert result['bottleneck']['minimum_misses'] == expected


def test_sparse_native_limits_every_job_fits_alone_but_only_one_can_finish(diagnose):
    horizon = 31_536_000
    rows = [(i * 3000, 1, horizon) for i in range(10_000)]
    result = diagnose(*inputs(rows, [[(horizon - 1, horizon)]]), horizon)
    assert not result['unfit_rows']
    assert result['bottleneck'] == dict(start_s=0, end_s=horizon, required_s=10_000,
                                        available_s=1, shortfall_s=9999, rows=list(range(1, 10_001)),
                                        minimum_misses=9999)
