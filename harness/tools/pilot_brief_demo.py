"""One fixed roster and service log for all three descriptive comparisons."""
import json

from aau_harness.agent_bom import digest, rendered
from aau_harness.pilot_window import DAY
from pilot_strata_demo import example as workload_example


EXAMPLES = {'tradeoff': 'Conflicting findings', 'partial': 'Five incomplete histories',
            'consistent': 'Consistent gains'}


def example(name):
    if name not in EXAMPLES:
        raise ValueError('unknown_brief')
    clean = name == 'consistent'
    sample = workload_example('consistent' if clean else 'reversal')
    plan, strata = sample['plan'], sample['strata']
    groups = {r['unit_id']: r['group'] for r in json.loads(strata)['membership']}
    days = {'candidate': 2 if clean else 29, 'comparator': 8 if clean else 3}
    cutoff = 40 * DAY
    starts, records = [], []
    to_mask = 5 if name == 'partial' else 0
    for row in json.loads(sample['ledger'])['observations']:
        unit, arm, success = row['unit_id'], row['received'], row['outcome'] == 'success'
        coverage = 'complete'
        if to_mask and not success and arm == 'candidate' and groups[unit] == 'complex':
            coverage = 'partial'
            to_mask -= 1
        starts.append({'unit_id': unit, 'start_s': 0})
        when = days[arm] * DAY if success else DAY
        event = {'kind': 'fulfilled' if success else 'closed', 'occurred_s': when, 'available_s': when}
        records.append({'unit_id': unit, 'received': arm, 'coverage': coverage,
                        'through_s': cutoff, 'available_s': cutoff, 'events': [event]})
    window = rendered({'window_version': 'aau-pilot-window/1.0', 'plan_sha256': digest(plan),
                       'endpoint': 'fulfilled_not_reopened', 'cutoff_s': cutoff, 'starts': starts})
    history = rendered({'records_version': 'aau-pilot-records/1.0', 'window_sha256': digest(window),
                        'records': records})
    return {'plan': plan, 'window': window, 'records': history, 'strata': strata}
