"""Necessary capacity checks on an already validated review queue, independent of its schedule."""
from collections import defaultdict


def _overlap(a, b, start, end):
    return max(0, min(b, end) - max(a, start))


def _worst_interval(jobs, slots):
    """Sweep deadlines with a maximum-suffix tree over actual event times.

    At b, credit the service of every job due by b to its arrival, and debit
    worker-seconds elapsed up to b at the start of each constant-staffing span.
    A suffix from a then sums precisely the contained demand minus capacity
    in [a, b). Future positions are zero. The shortest positive maximum starts
    at a positive entry, necessarily an arrival. Only query at deadlines.
    Each arrival, deadline or slot boundary costs O(log N), with O(N) space.
    """
    due = defaultdict(list)
    shifts = defaultdict(int)
    for _, arrival, service, deadline in jobs:
        due[deadline].append((arrival, service))
    for start, end in slots:
        shifts[start] += 1
        shifts[end] -= 1
    times = sorted(set(shifts) | set(due) | {row[1] for row in jobs})
    size = 1 << (len(times) - 1).bit_length()
    position = {t: size + i for i, t in enumerate(times)}
    totals = [0] * (2 * size)
    # Each node stores the best (positive suffix sum, latest start) or an empty suffix.
    suffix = [(0, -1)] * (2 * size)

    def add(t, delta):
        node = position[t]
        totals[node] += delta
        suffix[node] = (totals[node], t) if totals[node] > 0 else (0, -1)
        while node > 1:
            node //= 2
            left, right = 2 * node, 2 * node + 1
            totals[node] = totals[left] + totals[right]
            value, start = suffix[left]
            suffix[node] = max(suffix[right], (value + totals[right], start))

    previous, staff = times[0], 0
    best_rank, winner = (0, 0, 0), None
    for end in times:
        if staff:
            add(previous, -staff * (end - previous))
        previous = end
        staff += shifts.get(end, 0)
        if end not in due:
            continue
        for arrival, service in due[end]:
            add(arrival, service)
        gap, start = suffix[1]
        rank = (gap, start - end, -start)  # Largest gap, shortest duration, earliest start.
        if gap > 0 and rank > best_rank:
            best_rank, winner = rank, (start, end, gap)
    return winner


def diagnose(jobs, workers, horizon):
    """Identify forced deadline misses, not a schedule or a proof of feasibility.

    Rows refer to the supplied job order, starting at one. The aggregate check
    deliberately pools worker time; it never counts an individually unfit job
    twice by adding the separate unfit list to the aggregate lower bound.
    """
    slots = [(w['start_s'], w['end_s']) for worker in workers for w in worker['windows']]
    unknown, later, unfit, eligible = [], [], [], []
    for row, job in enumerate(jobs, 1):
        arrival, service, deadline = job['arrival_s'], job['service_s'], job['deadline_s']
        if deadline is None:
            unknown.append(row)
        elif deadline > horizon:
            later.append(row)
        else:
            if deadline - arrival < service or not any(
                    _overlap(arrival, deadline, start, end) >= service for start, end in slots):
                unfit.append(row)
            if arrival < deadline:
                eligible.append((row, arrival, service, deadline))

    result = {'unknown_rows': unknown, 'later_rows': later, 'unfit_rows': unfit, 'bottleneck': None}
    window = _worst_interval(eligible, slots) if eligible else None
    if window is None:
        return result
    a, b, gap = window
    contained = [(row, service) for row, arrival, service, deadline in eligible
                 if a <= arrival and deadline <= b]
    required = sum(service for _, service in contained)
    available = sum(_overlap(a, b, start, end) for start, end in slots)
    if required - available != gap:
        raise ValueError('pilot_capacity_inconsistent_interval')
    # Even missing the longest jobs first must remove at least the shortfall.
    removed = 0
    for misses, service in enumerate(sorted((s for _, s in contained), reverse=True), 1):
        removed += service
        if removed >= gap:
            break
    result['bottleneck'] = {
        'start_s': a, 'end_s': b, 'required_s': required, 'available_s': available,
        'shortfall_s': gap, 'rows': [row for row, _ in contained], 'minimum_misses': misses,
    }
    return result
