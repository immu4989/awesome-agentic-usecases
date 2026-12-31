"""Synthetic contact histories paired with the native burden-review examples."""

from copy import deepcopy

from aau_harness import burden_demo
from aau_harness.agent_bom import digest, rendered


SCENARIOS = ('matched', 'retry-shift', 'assisted-handoff', 'unknown-history', 'not-started')


def _split_contact(journey, channels):
    """Partition the existing interval without changing any effort or elapsed time."""
    activities = journey['activities']
    index, = [i for i, activity in enumerate(activities) if activity['kind'] == 'contact']
    contact = activities[index]
    start, duration = contact['start_s'], contact['end_s'] - contact['start_s']
    activities[index:index + 1] = [
        {'kind': 'contact', 'channel': channel, 'start_s': start + duration * i // len(channels),
         'end_s': start + duration * (i + 1) // len(channels)}
        for i, channel in enumerate(channels)
    ]


def _attempt(end, *, assisted=False, outcome='completed'):
    return {'end_contact': end, 'assisted': assisted, 'outcome': outcome}


def _history(scenario, arm, case):
    shifted = scenario == 'retry-shift' and arm == 'candidate'
    if scenario in ('matched', 'retry-shift'):
        # Only the partition changes. Neither the contact count nor the channel
        # switch tells us which cases required a second attempt.
        if case == 'assisted-channel':
            return ([_attempt(1, outcome='not_completed')] if shifted else []) + [_attempt(2)]
        if case == 'complex-case':
            failures = (2,) if shifted else (1, 2)
            return [_attempt(end, outcome='not_completed') for end in failures] + [_attempt(3, assisted=True)]
    if scenario == 'assisted-handoff' and case == 'assisted-channel':
        return [_attempt(2, assisted=True)]
    if scenario == 'unknown-history' and case == 'routine':
        return None if arm == 'candidate' else [_attempt(2)]
    if arm == 'candidate':
        if scenario == 'not-started':
            if case == 'assisted-channel':
                return []  # Learning was recorded, but no attempt started.
            if case == 'complex-case':
                return None  # No journey record: not evidence of zero attempts.
    return [_attempt(1)]


def demo_inputs(scenario):
    """Return four pinned source byte strings; only the attempt register adds new evidence."""
    if scenario not in SCENARIOS:
        raise ValueError('pilot_access_scenario_invalid')
    variant = {'not-started': 'survivor-bias', 'assisted-handoff': 'channel-handoff'}.get(scenario, 'complete')
    plan, baseline, candidate = burden_demo.demo_inputs(variant)
    if scenario in ('matched', 'retry-shift'):
        for ledger in (baseline, candidate):
            cases = {row['case_id']: row for row in ledger['journeys']}
            _split_contact(cases['assisted-channel'], ('web', 'web'))
            _split_contact(cases['complex-case'], ('web', 'web', 'phone'))
    elif scenario == 'assisted-handoff':
        baseline['journeys'] = deepcopy(candidate['journeys'])
    elif scenario == 'unknown-history':
        for ledger in (baseline, candidate):
            routine, = [j for j in ledger['journeys'] if j['case_id'] == 'routine']
            _split_contact(routine, ('web', 'web'))

    ledgers = {'baseline': rendered(baseline), 'candidate': rendered(candidate)}
    attempts = {'attempts_version': 'aau-pilot-access/1.0'}
    for arm, raw in ledgers.items():
        plan[arm + '_sha256'] = digest(raw)
        records = [{'case_id': case, 'attempts': _history(scenario, arm, case)} for case in plan['case_ids']]
        attempts[arm] = {'arm': arm, 'ledger_sha256': plan[arm + '_sha256'], 'records': records}
    plan_raw = rendered(plan)
    attempts['plan_sha256'] = digest(plan_raw)
    return {'plan': plan_raw, **ledgers, 'attempts': rendered(attempts)}
