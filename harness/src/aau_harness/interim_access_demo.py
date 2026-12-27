"""A synthetic forty-hour service window with distinct access and request evidence."""

from pathlib import Path

from .agent_bom import digest, rendered


HOUR = 3600
TASK = 'submit-application'
ORIGIN = 'Synthetic service window; elapsed seconds from start'
END = 40 * HOUR
EXAMPLES = {
    'eight-of-forty': 'One request completed on time. Overlapping records cover 8 hours, not 10. '
                      'Both routes were recorded unavailable for the other 32 hours.',
    'unobserved': 'Same request and 8 hours covered. The remaining 32 hours lack evidence for '
                  'one route. Do not turn missing evidence into an outage.',
    'handoff': 'The second route covers the 32 hours after the first. No gap is recorded; '
               'this does not prove equivalent access.',
    'late-fulfilment': 'The routes cover the window. The request was acknowledged on time, '
                        'but fulfilled after its separate four-hour target.',
    'missing-census': 'Full recorded route coverage and no request rows, but no request census. '
                      'An empty export is not evidence of zero requests.',
    'contradiction': 'The second route has conflicting records for two hours. Investigate '
                     'rather than picking a favorable record.',
    'intake-mismatch': 'Both routes together cover all 40 hours. But a request was logged at '
                       'the assisted desk while that desk was recorded unavailable.',
}


def _inputs(name):
    plan = {'plan_version': 'aau-interim-access-plan/1.0', 'origin': ORIGIN, 'cutoff_s': END,
            'tasks': [{'task_id': TASK, 'required_intervals': [{'start_s': 0, 'end_s': END}],
                       'route_ids': ['phone', 'assisted-desk'], 'acknowledgement_target_s': HOUR,
                       'fulfilment_target_s': 4 * HOUR}]}
    availability = []

    def span(route, start, end, state):
        availability.append({'record_id': f'span-{len(availability) + 1}', 'task_id': TASK, 'route_id': route,
                             'start_s': start * HOUR, 'end_s': end * HOUR, 'state': state})

    span('phone', 0, 6, 'available')
    span('phone', 4, 8, 'available')
    span('phone', 8, 40, 'unavailable')
    span('assisted-desk', 0, 8, 'unavailable')
    if name != 'unobserved':
        span('assisted-desk', 8, 40, 'unavailable' if name == 'eight-of-forty' else 'available')
    if name == 'contradiction':
        span('assisted-desk', 20, 22, 'unavailable')
    # Even the late request finishes while the phone is available.
    request = {'request_id': 'request-1', 'task_id': TASK, 'route_id': 'phone', 'requested_s': HOUR,
               'acknowledged_s': HOUR + 60, 'fulfilled_s': (7 if name == 'late-fulfilment' else 2) * HOUR}
    if name == 'intake-mismatch':
        request['route_id'] = 'assisted-desk'
    missing = name == 'missing-census'
    records = {'records_version': 'aau-interim-access-records/1.0', 'origin': ORIGIN, 'cutoff_s': END,
               'availability': availability,
               'request_census': [] if missing else [{'task_id': TASK, 'request_ids': ['request-1']}],
               'requests': [] if missing else [request]}
    return rendered(plan), rendered(records)


def create_demo(directory):
    from .interim_access import create_pack, verify_pack

    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    guide = [
        'The one recorded request was fulfilled. Was the service available for all forty hours?', '',
        'Open eight-of-forty/review.html and compare unobserved, then handoff.',
        'The same approved task and required window apply to every synthetic example.',
        'The targets are chosen for this exercise, not government requirements. No people,',
        'services, agency records, access needs or live availability were measured.', '',
        'Verify from this directory. For real records, retain independent plan and evidence pins,',
        'not values copied from a delivered folder. A verified result is not approval.', '',
    ]
    for name, explanation in EXAMPLES.items():
        plan, records = _inputs(name)
        pins = {'plan_sha256': digest(plan), 'records_sha256': digest(records)}
        target = directory / name
        report = create_pack(plan, records, target, **pins)
        expected = int(name != 'handoff')
        if report['exit_code'] != expected or verify_pack(target, **pins) != report:
            raise ValueError('interim_access_demo_replay_failed')
        guide.extend([f'{name}: {explanation}',
                      f'aau interim-access verify {name} --plan-sha256 {digest(plan)} '
                      f'--records-sha256 {digest(records)}  # expected exit {expected}', ''])
    with (directory / 'README.txt').open('x', encoding='utf-8', newline='\n') as stream:
        stream.write('\n'.join(guide))
