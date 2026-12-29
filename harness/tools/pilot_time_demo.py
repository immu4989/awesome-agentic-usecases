"""Same deadline comparison, very different recorded time without fulfillment."""
import json

from aau_harness.agent_bom import rendered
from aau_harness.pilot_window import DAY
from aau_harness.pilot_window_demo import inputs


EXAMPLES = {
    'reopened': 'Fulfilled again on day 29',
    'continuous': 'No reopening',
    'partial': 'Incomplete history',
    'at-deadline': 'Reopened exactly at day 30',
    'after-deadline': 'Reopened one second later',
}


def event(kind, second):
    return {'kind': kind, 'occurred_s': second, 'available_s': second}


def example(name):
    plan, window, snapshot = inputs('complete')
    records = json.loads(snapshot)
    for row, day in zip(records['records'], (2, 2, 2, 30, 4, 4, 4, None)):
        row['events'] = [event('fulfilled', day * DAY)] if day else [event('closed', DAY)]
    first = records['records'][0]
    if name in ('reopened', 'partial'):
        first['events'].extend([event('reopened', 3 * DAY), event('fulfilled', 29 * DAY)])
        if name == 'partial':
            first.update(coverage='partial')
    if name in ('at-deadline', 'after-deadline'):
        first['events'].append(event('reopened', 30 * DAY + int(name == 'after-deadline')))
    return {'plan': plan, 'window': window, 'records': rendered(records)}
