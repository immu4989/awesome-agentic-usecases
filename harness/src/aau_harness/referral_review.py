"""Reconcile a pinned recorded referral census with supplied lifecycle events, offline."""

from collections import Counter, defaultdict
import json
from pathlib import Path

from .agent_bom import MAX_JSON_BYTES, _parse_json, digest, rendered
from .eval_routing import _probability, _route, review_routing, validate_plan as validate_routing_plan
from .intake_review import _sha


MAX_OBSERVATIONS = 500
MAX_EVENTS = 3000
MAX_SECONDS = 253402300799
KINDS = {'referred', 'review_started', 'decision_upheld', 'decision_corrected',
         'service_completed', 'abandoned'}
BOUNDARY = (
    'Offline reconciliation of supplied recorded lifecycle events against a separately pinned census '
    'derived from the complete routing evaluation at one declared threshold. No threshold is searched '
    'or selected from outcomes. The routing review remains hypothetical; this ledger does not establish '
    'that a real router referred these observations. Events, clocks, deadlines, reviewer identity, '
    'authority, authenticity, and actual service delivery are not independently verified. Completion '
    'means only the complete valid recorded sequence, not correct human judgment, restored rights, '
    'remedied harm, measured human accuracy, causal benefit, compliance, or deployment approval. '
    'A recorded decision is not service completion. All original routing failures remain visible, '
    'including automated observations and subsequently corrected referrals. Routing limits remain '
    'separate diagnostics and do not determine closure status. Missing, abandoned, invalid, and '
    'unresolved referrals are not removed from the expected census. Repeated event IDs invalidate '
    'every affected referral; per-referral supplied order is retained, never repaired by sorting. '
    'Wait timing includes all valid recorded starts, even unresolved or abandoned referrals; '
    'completion timing includes only valid completed referrals. Each denominator is explicit, and '
    'neither includes invalid lifecycles or imputes missing times. Unknown deadlines are gaps, not '
    'timeliness successes; completion at the deadline is on time, and unfinished work is overdue '
    'only strictly after its deadline. Counts describe supplied scenario-repeat observations, not '
    'independent people, service traffic, or population rates. Declared group scopes can overlap; '
    'their counts must not be pooled. Empty group scopes remain explicit without a success score. '
    'Zero expected referrals is not a '
    'successful closure test. Pins identify bytes, not preregistration or reviewer authority; protect '
    'the expected plan pin independently and retain all sources. IDs, events, times, and hashes are '
    'not sanitized or authorized for sharing. No person is contacted, workflow executed, subprocess '
    'started, or network request made.'
)


def _json(raw, label):
    if not isinstance(raw, bytes) or not raw or len(raw) > MAX_JSON_BYTES:
        raise ValueError(f'{label}_bytes_invalid_or_oversized')
    try:
        # Decode explicitly: json.loads(bytes) also accepts UTF-16/32, outside this profile.
        value = _parse_json(raw.decode('utf-8'))
        json.dumps(value, ensure_ascii=False, allow_nan=False).encode('utf-8')
    except (ValueError, TypeError, UnicodeError, OverflowError, RecursionError) as exc:
        raise ValueError(f'{label}_must_be_finite_utf8_json') from exc
    if not isinstance(value, dict):
        raise ValueError(f'{label}_must_be_object')
    return value


def _exact(value, fields, label):
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError(f'{label}_fields_invalid')


def _time(value):
    return type(value) is int and 0 <= value <= MAX_SECONDS


def _key(row, label):
    scenario, repeat = row['scenario_id'], row['repeat']
    if (not isinstance(scenario, str) or not scenario.strip() or len(scenario) > 200
            or type(repeat) is not int or repeat < 0):
        raise ValueError(f'{label}_observation_key_invalid')
    return scenario, repeat


def _pinned(raw, pin, label):
    if not isinstance(raw, bytes) or not raw or len(raw) > MAX_JSON_BYTES:
        raise ValueError(f'{label}_bytes_invalid_or_oversized')
    if not _sha(pin) or digest(raw) != pin:
        raise ValueError(f'{label}_byte_pin_mismatch')
    return _json(raw, label)


def validate_plan(raw, expected_sha256):
    """Validate the receiving controls without trusting any ledger-supplied census."""
    plan = _pinned(raw, expected_sha256, 'referral_plan')
    _exact(plan, {'plan_version', 'routing_plan_sha256', 'evaluation_sha256', 'events_sha256',
                  'threshold', 'as_of_s', 'referrals'}, 'referral_plan')
    if (plan['plan_version'] != 'aau-referral-plan/1.0'
            or any(not _sha(plan[name]) for name in ('routing_plan_sha256', 'evaluation_sha256', 'events_sha256'))
            or not _probability(plan['threshold']) or not _time(plan['as_of_s'])):
        raise ValueError('referral_plan_controls_invalid')
    if not isinstance(plan['referrals'], list) or len(plan['referrals']) > MAX_OBSERVATIONS:
        raise ValueError('referral_plan_census_invalid_or_oversized')
    keys = set()
    for row in plan['referrals']:
        _exact(row, {'scenario_id', 'repeat', 'expected_at_s', 'deadline_s'}, 'referral_expectation')
        key = _key(row, 'referral_expectation')
        if key in keys:
            raise ValueError('referral_plan_duplicate_observation')
        keys.add(key)
        if (not _time(row['expected_at_s']) or row['expected_at_s'] > plan['as_of_s']
                or (row['deadline_s'] is not None
                    and (not _time(row['deadline_s']) or row['deadline_s'] < row['expected_at_s']))):
            raise ValueError('referral_expectation_times_invalid')
    return plan


def _events(raw, pin):
    source = _pinned(raw, pin, 'referral_events')
    _exact(source, {'events_version', 'events'}, 'referral_events')
    if (source['events_version'] != 'aau-referral-events/1.0'
            or not isinstance(source['events'], list) or len(source['events']) > MAX_EVENTS):
        raise ValueError('referral_events_profile_or_count_invalid')
    for event in source['events']:
        _exact(event, {'scenario_id', 'repeat', 'event_id', 'kind', 'at_s'}, 'referral_event')
        _key(event, 'referral_event')
        if (not isinstance(event['event_id'], str) or not event['event_id'].strip()
                or len(event['event_id']) > 128 or not isinstance(event['kind'], str)
                or event['kind'] not in KINDS or not _time(event['at_s'])):
            raise ValueError('referral_event_values_invalid')
    return source['events']


def _lifecycle(expected, observation, indexed, repeated_ids, as_of, threshold):
    key_fields = {'scenario_id': expected['scenario_id'], 'repeat': expected['repeat']}
    findings, invalid_codes = [], set()

    def invalid(code, index):
        invalid_codes.add(code)
        findings.append({'code': code, **key_fields, 'event_index': index})

    phase, terminal = 0, False
    previous = None
    seen_kinds = Counter()
    started, completed, referred, decision = None, None, None, None
    for index, event in indexed:
        kind, at = event['kind'], event['at_s']
        if event['event_id'] in repeated_ids:
            invalid('duplicate_event_id', index)
        if at < expected['expected_at_s']:
            invalid('event_before_expected_referral', index)
        if at > as_of:
            invalid('event_after_cutoff', index)
        if previous is not None and at < previous:
            invalid('event_time_reversed', index)
        previous = at
        if seen_kinds[kind]:
            invalid('repeated_lifecycle_event', index)
        if kind.startswith('decision_') and any(seen_kinds[name] for name in
                                               ('decision_upheld', 'decision_corrected') if name != kind):
            invalid('conflicting_decisions', index)
        seen_kinds[kind] += 1
        if terminal:
            invalid('event_after_terminal', index)
        elif kind == 'abandoned' and phase in (1, 2, 3):
            terminal, phase = True, -1
        elif phase == 0 and kind == 'referred':
            referred, phase = at, 1
        elif phase == 1 and kind == 'review_started':
            started, phase = at, 2
        elif phase == 2 and kind in ('decision_upheld', 'decision_corrected'):
            decision, phase = kind.removeprefix('decision_'), 3
        elif phase == 3 and kind == 'service_completed':
            completed, phase, terminal = at, 4, True
        else:
            invalid('unexpected_lifecycle_event', index)

    state = ('invalid' if invalid_codes else 'missing' if not indexed else 'completed' if phase == 4
             else 'abandoned' if phase == -1 else 'unresolved')
    if state in ('missing', 'unresolved', 'abandoned'):
        findings.append({'code': f'referral_{state}', **key_fields})
    deadline = expected['deadline_s']
    if deadline is None:
        findings.append({'code': 'unknown_deadline', **key_fields})
    if state == 'invalid':
        deadline_status = 'indeterminate'
        started, completed, referred, decision = None, None, None, None
    elif deadline is None:
        deadline_status = 'unknown'
    elif state == 'completed':
        deadline_status = 'on_time' if completed <= deadline else 'late'
    else:
        deadline_status = 'overdue' if as_of > deadline else 'pending'
    if deadline_status in ('overdue', 'late'):
        findings.append({'code': f'referral_{deadline_status}', **key_fields})
    return {
        **key_fields, 'reason': _route(observation, threshold), 'state': state, 'decision': decision,
        'deadline_status': deadline_status, 'original_joint_failure': not observation['jointly_passed'],
        'original_failed_criteria': observation['failed_criteria'],
        'expected_at_s': expected['expected_at_s'], 'deadline_s': deadline,
        'referred_at_s': referred, 'review_started_at_s': started, 'service_completed_at_s': completed,
        'wait_s': started - expected['expected_at_s'] if started is not None else None,
        'completion_s': completed - expected['expected_at_s'] if completed is not None else None,
        'unresolved_age_s': as_of - expected['expected_at_s'] if state in ('missing', 'unresolved') else None,
        'event_indices': [index for index, _ in indexed], 'invalid_codes': sorted(invalid_codes),
    }, findings


def _timing(values):
    return {'count': len(values), 'total': sum(values) if values else None,
            'maximum': max(values) if values else None}


def _timings(rows):
    return {name: _timing([row[name] for row in rows if row[name] is not None])
            for name in ('wait_s', 'completion_s')}


def _counts(rows, orphan_events, original_failures):
    return {'expected': len(rows),
            **{state: sum(row['state'] == state for row in rows)
               for state in ('missing', 'unresolved', 'abandoned', 'completed', 'invalid')},
            'orphan_events': orphan_events,
            'overdue': sum(row['deadline_status'] == 'overdue' for row in rows),
            'late': sum(row['deadline_status'] == 'late' for row in rows),
            'unknown_deadline': sum(row['deadline_s'] is None for row in rows),
            'original_joint_failures': original_failures}


def review_referrals(plan_raw, routing_raw, evaluation_raw, events_raw, *, plan_sha256):
    """Return a deterministic diagnostic (0/1); reject invalid schemas or controls with ValueError."""
    plan = validate_plan(plan_raw, plan_sha256)
    _pinned(routing_raw, plan['routing_plan_sha256'], 'referral_routing_plan')
    routing_plan, _ = validate_routing_plan(routing_raw, plan['routing_plan_sha256'])
    if len(routing_plan['scenario_ids']) * routing_plan['n_repeats'] > MAX_OBSERVATIONS:
        raise ValueError('referral_observation_limit_exceeded')
    if plan['threshold'] not in routing_plan['thresholds']:
        raise ValueError('referral_threshold_not_declared_by_routing_plan')
    evaluation = _pinned(evaluation_raw, plan['evaluation_sha256'], 'referral_evaluation')
    if not isinstance(evaluation.get('results'), list) or len(evaluation['results']) > MAX_OBSERVATIONS:
        raise ValueError('referral_evaluation_observation_limit_exceeded')
    routing = review_routing(routing_raw, evaluation, plan_sha256=plan['routing_plan_sha256'])
    observations = {(row['scenario_id'], row['repeat']): row for row in routing['observations']}
    deferred = {key: row for key, row in observations.items() if _route(row, plan['threshold']) != 'automated'}
    expected = {(row['scenario_id'], row['repeat']): row for row in plan['referrals']}
    if set(expected) != set(deferred):
        raise ValueError('referral_plan_must_match_complete_derived_deferral_census')
    events = _events(events_raw, plan['events_sha256'])
    by_id, by_key = defaultdict(list), defaultdict(list)
    for index, event in enumerate(events):
        by_id[event['event_id']].append(index)
        by_key[event['scenario_id'], event['repeat']].append((index, event))
    repeated_ids = {event_id for event_id, indices in by_id.items() if len(indices) > 1}
    findings = [{'code': 'duplicate_event_id', 'event_id': event_id, 'event_indices': indices}
                for event_id, indices in by_id.items() if event_id in repeated_ids]
    orphans = 0
    for index, event in enumerate(events):
        key = event['scenario_id'], event['repeat']
        if key not in deferred:
            orphans += 1
            findings.append({'code': 'orphan_event', 'event_index': index, 'event': event,
                             'reason': 'automated_observation' if key in observations else 'outside_observation_census'})
    if not expected:
        findings.append({'code': 'no_expected_referrals'})
    if routing['source_audit']['status'] != 'consistent':
        findings.append({'code': 'source_summary_inconsistent'})
    for key, row in observations.items():
        if not row['jointly_passed']:
            findings.append({'code': 'original_joint_failure', 'scenario_id': key[0], 'repeat': key[1],
                             'route': _route(row, plan['threshold']), 'failed_criteria': row['failed_criteria']})
    rows = []
    for key, expected_row in expected.items():
        row, row_findings = _lifecycle(expected_row, deferred[key], by_key[key], repeated_ids,
                                       plan['as_of_s'], plan['threshold'])
        rows.append(row)
        findings.extend(row_findings)
    counts = _counts(rows, orphans, routing['recorded_joint_failures'])
    scopes = [{'scope_id': 'overall', 'observation_count': len(observations),
               **counts, 'timing': _timings(rows)}]
    for group in routing_plan['groups']:
        ids = set(group['scenario_ids'])
        group_rows = [row for row in rows if row['scenario_id'] in ids]
        group_observations = [row for row in observations.values() if row['scenario_id'] in ids]
        group_orphans = sum(event['scenario_id'] in ids and (event['scenario_id'], event['repeat']) not in deferred
                            for event in events)
        scopes.append({'scope_id': group['group_id'], 'observation_count': len(group_observations),
                       **_counts(group_rows, group_orphans,
                                 sum(not row['jointly_passed'] for row in group_observations)),
                       'timing': _timings(group_rows)})
    exit_code = int(bool(findings))
    report = {
        'report_version': 'aau-referral-review/1.0',
        'status': 'review_required' if exit_code else 'no_diagnostic_tripwires', 'exit_code': exit_code,
        'plan_sha256': plan_sha256, 'routing_plan_sha256': plan['routing_plan_sha256'],
        'evaluation_sha256': plan['evaluation_sha256'], 'events_sha256': plan['events_sha256'],
        'threshold': plan['threshold'], 'as_of_s': plan['as_of_s'], 'routing_review': routing,
        'counts': counts, 'rows': rows, 'findings': findings, 'scopes': scopes,
        'timing': _timings(rows),
        'human_correctness': 'not_assessed', 'approval': 'not_assessed', 'boundary': BOUNDARY,
        'implementation_sha256': digest(Path(__file__).read_bytes()),
    }
    if len(rendered(report)) > MAX_JSON_BYTES:
        raise ValueError('referral_report_exceeds_member_limit')
    return report
