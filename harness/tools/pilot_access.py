"""Compare first-try submissions, recoveries and assistance on the original paired cases."""
from pathlib import Path
import sys


TOOLS = Path(__file__).resolve().parent
sys.path[:0] = [str(TOOLS), str(TOOLS.parent / 'src')]
from aau_harness.agent_bom import MAX_JSON_BYTES, digest, rendered  # noqa: E402
from aau_harness.burden_review import review_burden  # noqa: E402
from aau_harness.referral_review import _exact, _pinned  # noqa: E402
from pilot_access_inputs import SCENARIOS, demo_inputs as example  # noqa: E402
from pilot_access_html import EXAMPLES, render  # noqa: E402
from pilot_review_cli import require, run  # noqa: E402


ARMS = ('baseline', 'candidate')
SOURCES = ('plan', *ARMS, 'attempts')
BOUNDARY = ('Submission is not approval or receipt of a service. These are declared attempt boundaries, '
            'not inferred from channel changes. Neither assistance nor a handoff is a failure. '
            'The comparison cannot identify people outside the plan or explain why a retry occurred.')


def _records(register, arm, ledger_pin, cases):
    side = register[arm]
    _exact(side, {'arm', 'ledger_sha256', 'records'}, 'side')
    records = side['records']
    require(side['arm'] == arm and side['ledger_sha256'] == ledger_pin
            and isinstance(records, list) and len(records) == len(cases))
    by_case = {}
    for record in records:
        _exact(record, {'case_id', 'attempts'}, 'history')
        key = record['case_id']
        require(key in cases and key not in by_case)
        by_case[key] = record['attempts']
    return by_case


def _history(journey, attempts):
    """Each declared attempt consumes a nonempty block of consecutive contacts."""
    state = journey['state']
    completed = state == 'completed'
    if attempts is None:
        # Missing partition evidence cannot cancel a recorded noncompletion.
        first = None if completed or state == 'missing' else False
    else:
        require(state != 'missing' and isinstance(attempts, list) and (not completed or attempts))
        end = 0
        for n, item in enumerate(attempts, 1):
            _exact(item, {'end_contact', 'assisted', 'outcome'}, 'attempt')
            expected = 'completed' if completed and n == len(attempts) else 'not_completed'
            require(type(item['end_contact']) is int and end < item['end_contact'] <= journey['contacts']
                    and type(item['assisted']) is bool and item['outcome'] == expected)
            end = item['end_contact']
        require(end == journey['contacts'])
        first = completed and len(attempts) == 1
    # Keep the full partition in the independently pinned input, not twice in a large report.
    return {'state': state, 'attempts': None if attempts is None else len(attempts),
            'assisted_attempts': None if attempts is None else sum(a['assisted'] for a in attempts),
            'assisted_completion': None if attempts is None else completed and attempts[-1]['assisted'],
            'first_completed': first, 'contacts': journey['contacts'],
            'active_min_s': journey['active_min_s'], 'active_max_s': journey['active_max_s']}


def _pair(row, records):
    case = row['case_id']
    sides = {arm: _history(row[arm], records[arm][case]) for arm in ARMS}
    before, after = (sides[arm]['first_completed'] for arm in ARMS)
    change = ('unresolved' if None in (before, after) else 'same' if before == after
              else 'loss' if before else 'gain')
    old, new = (sides[arm]['attempts'] for arm in ARMS)
    flags = list(row['flags'])
    if old is None or new is None:
        flags.append('unknown_attempt_history')
    elif new > max(1, old):
        flags.append('more_retries')
    if change == 'loss':
        flags.append('first_completion_loss')
    return {'case_id': case, **sides, 'first_change': change, 'flags': flags}


def _summary(rows):
    histories = [r for r in rows if r['attempts'] is not None]
    return {
        'completed': sum(r['state'] == 'completed' for r in rows),
        'contacts': sum(r['contacts'] for r in rows if r['contacts'] is not None),
        'missing_journeys': sum(r['state'] == 'missing' for r in rows),
        'active_min_s': sum(r['active_min_s'] for r in rows),
        'active_max_s': sum(r['active_max_s'] for r in rows),
        'known_histories': len(histories), 'unknown': len(rows) - len(histories),
        'no_start': sum(r['attempts'] == 0 for r in histories),
        'attempts': sum(r['attempts'] for r in histories),
        'successful_attempts': sum(r['state'] == 'completed' for r in histories),
        'assisted_attempts': sum(r['assisted_attempts'] for r in histories),
        'assisted_completions': sum(r['assisted_completion'] for r in histories),
        'first_completed': sum(r['first_completed'] is True for r in rows),
        'first_upper': sum(r['first_completed'] is not False for r in rows),
        'retry_cases': sum(r['attempts'] > 1 for r in histories),
        'recovered': sum(r['attempts'] > 1 and r['state'] == 'completed' for r in histories),
    }


def _scope(rows):
    changes = [r['first_change'] for r in rows]
    return {'planned': len(rows), **{arm: _summary([r[arm] for r in rows]) for arm in ARMS},
            'first_losses': changes.count('loss'), 'first_gains': changes.count('gain'),
            'first_unresolved': changes.count('unresolved')}


def build(raw, pins):
    plan, _, _, register = (_pinned(raw[k], pins[k], k) for k in SOURCES)
    native = review_burden(raw['plan'], raw['baseline'], raw['candidate'], plan_sha256=pins['plan'])
    _exact(register, {'attempts_version', 'plan_sha256', *ARMS}, 'register')
    require(register['attempts_version'] == 'aau-pilot-access/1.0' and register['plan_sha256'] == pins['plan'])
    records = {arm: _records(register, arm, pins[arm], set(plan['case_ids'])) for arm in ARMS}
    rows = [_pair(row, records) for row in native['rows']]
    groups = [{'group_id': g['group_id'], **_scope([r for r in rows if r['case_id'] in g['case_ids']])}
              for g in plan['groups']]
    flags = sorted({flag for row in rows for flag in row['flags']})
    result = {'schema': 'aau-pilot-access-review/1.0', 'source_sha256': pins,
              'native_report_sha256': digest(rendered(native)), 'basis': native['basis'],
              'horizon_s': native['horizon_s'], 'rows': rows, 'overall': _scope(rows), 'groups': groups,
              'flags': flags, 'exit_code': int(bool(flags)), 'human_review_required': True,
              'approval': 'not_assessed', 'boundary': BOUNDARY}
    files = {'report.json': rendered(result), 'review.html': render(result)}
    require(all(len(data) <= MAX_JSON_BYTES for data in files.values()))
    return result, files


def validate(name, result):
    require(tuple(EXAMPLES) == SCENARIOS)
    total = result['overall']
    require(total['planned'] == 4 and result['exit_code'] == int(name not in ('matched', 'assisted-handoff')))
    candidate = total['candidate']
    if name in ('matched', 'retry-shift'):
        for arm in ARMS:
            r = total[arm]
            require((r['completed'], r['attempts'], r['contacts'], r['active_min_s'], r['assisted_attempts'])
                    == (4, 6, 7, 380, 1))
        require(total['baseline']['first_completed'] == 3 and total['baseline']['retry_cases'] == 1)
        require(candidate['first_completed'] == (2 if name == 'retry-shift' else 3)
                and candidate['retry_cases'] == (2 if name == 'retry-shift' else 1))
    elif name == 'assisted-handoff':
        require(candidate['contacts'] == 5 and candidate['first_completed'] == 4
                and candidate['assisted_completions'] == 1 and candidate['retry_cases'] == 0)
    else:
        low = 2 if name == 'not-started' else 3
        require(candidate['first_completed'] == low and candidate['first_upper'] == low + 1
                and candidate['unknown'] == 1 and candidate['no_start'] == int(name == 'not-started'))


if __name__ == '__main__':
    raise SystemExit(run(__doc__, SOURCES, EXAMPLES, example, build, validate, render))
