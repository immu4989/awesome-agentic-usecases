"""Eight fixed, synthetic service timelines with independently replayable source controls."""

from .agent_bom import digest, rendered
from .pilot_window import DAY, create_pack, verify_pack


EXAMPLES = {
    'complete': 'Three of four versus two of four recorded fulfilled at day 30.',
    'late-completion': 'Three eventually, but only one by day 30. Compare with complete.',
    'reopened-before': 'Reopening on day 29 reverses an earlier fulfillment.',
    'reopened-after': 'Move only the reopening to day 31. The earlier endpoint stands.',
    'partial': 'An early positive record cannot rule out a later reopening.',
    'not-due': 'One later start has not had a full window yet.',
    'closed-only': 'Administrative closure is not recorded fulfillment.',
    'late-record': 'A day-29 reopening became available after the day-40 cutoff.',
}


def _event(kind, day, available=None):
    return {'kind': kind, 'occurred_s': day * DAY, 'available_s': (available or day) * DAY}


def inputs(name):
    if name not in EXAMPLES:
        raise ValueError('unknown_service_example')
    assignments, starts, rows = [], [], []
    cutoff = (60 if name == 'late-completion' else 40) * DAY
    candidate = (10, 45, 60, None) if name == 'late-completion' else (10, 15, 25, None)
    for index, day in enumerate((*candidate, 15, 25, None, None)):
        unit = f'service-{index:02d}'
        arm = 'candidate' if index < 4 else 'comparator'
        start = 20 if name == 'not-due' and index == 0 else 0
        assignments.append({'unit_id': unit, 'assigned': arm})
        starts.append({'unit_id': unit, 'start_s': start * DAY})
        events = [_event('fulfilled', day + start)] if day is not None else []
        row = {'unit_id': unit, 'received': arm, 'coverage': 'complete',
               'through_s': cutoff, 'available_s': cutoff, 'events': events}
        if index == 0:
            if name in ('reopened-before', 'reopened-after', 'late-record'):
                events.append(_event('reopened', 31 if name == 'reopened-after' else 29,
                                     45 if name == 'late-record' else 35))
            elif name == 'partial':
                row.update(coverage='partial', through_s=12 * DAY)
            elif name == 'closed-only':
                row.update(coverage='unknown', through_s=None, events=[_event('closed', 10)])
        rows.append(row)
    plan = rendered({'plan_version': 'aau-pilot-plan/1.0', 'follow_up_days': 30, 'assignments': assignments,
                     'outcome_definition_sha256': digest(b'Synthetic task fulfilled and not reopened at day 30')})
    window = rendered({'window_version': 'aau-pilot-window/1.0', 'plan_sha256': digest(plan),
                       'endpoint': 'fulfilled_not_reopened', 'cutoff_s': cutoff, 'starts': starts})
    records = rendered({'records_version': 'aau-pilot-records/1.0', 'window_sha256': digest(window), 'records': rows})
    return plan, window, records


def create_demo(directory):
    if directory.exists() or directory.is_symlink():
        raise ValueError('output_already_exists')
    directory.mkdir(parents=True, exist_ok=False)
    controls = {}
    guide = ['Synthetic service endpoints: inspect review.html, then comparison/review.html.',
             'Replay inside this directory. Demo pins are not independent receiving controls.', '']
    for name, lesson in EXAMPLES.items():
        raw = inputs(name)
        pins = {key + '_sha256': digest(data) for key, data in zip(('plan', 'window', 'records'), raw)}
        controls[name] = pins
        packet = directory / name
        create_pack(*raw, packet, **pins)
        report = verify_pack(packet, **pins)
        if report['exit_code'] != int(name not in ('complete', 'reopened-after')):
            raise ValueError('unexpected_endpoint_demo_outcome')
        guide.extend([f"{name}/review.html (exit {report['exit_code']}) | {lesson}",
                      f'aau pilot-window verify {name} ' +
                      ' '.join(f"--{k.replace('_', '-')} {v}" for k, v in pins.items()), ''])
    for key, data in [('controls.json', rendered(controls)), ('README.txt', '\n'.join(guide).encode())]:
        with (directory / key).open('xb') as stream:
            stream.write(data)
