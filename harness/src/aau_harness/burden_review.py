"""Bounded descriptive review of supplied administrative journeys, including missing journeys."""

import json
import re

from .agent_bom import MAX_JSON_BYTES, _parse_json, digest, rendered


MAX_CASES = 200
MAX_ACTIVITIES = 10000
MAX_HORIZON_S = 31536000
ACTIVE_KINDS = ('learn', 'gather', 'form', 'travel', 'contact')
KINDS = (*ACTIVE_KINDS, 'wait', 'off_task')
CHANNELS = ('web', 'phone', 'in_person', 'mail')
STATES = ('completed', 'abandoned', 'ongoing', 'missing')
BOUNDARY = (
    'Descriptive accounting of supplied journeys under a pinned common census and horizon, not '
    'authenticated activity logs, a randomized comparison, an estimate of population burden, causal '
    'savings, legal compliance, service quality, or deployment approval. The basis is a declaration. '
    'Case IDs pair supplied baseline and candidate records, not authenticated people or equivalent '
    'circumstances. Time zero must include the intended journey scope, including pre-application '
    'learning; omitted earlier activity is not recovered. Learning is counted wherever recorded, '
    'without inferring whether it occurred before an application. Positive half-open activity '
    'intervals must remain in supplied nonoverlapping order; concurrent activities, travel effort '
    'attribution, contact episodes, and channel choices are supplied definitions, not measurements '
    'this review independently verifies. Active effort comprises learning, gathering, form work, '
    'travel, and contact time. Waiting and off-task time are separate, not automatically effort. '
    'All unclassified observed seconds could be active or inactive: effort bounds allocate them '
    'both ways without assigning a probability. Missing journeys retain effort bounds zero through '
    'the full horizon, never a zero-burden point estimate. Observed unfinished journeys cover only '
    'their stated observation window; no future effort to eventual completion is estimated. '
    'Recorded contact counts and channel switches can be incomplete when time is unclassified; '
    'switches compare consecutive recorded contact channels, ignoring intervening noncontact '
    'activity. Contacts are recorded intervals, not deduplicated people or verified interactions. '
    'Outlays are supplied integer cents in one common accounting unit; currency, prices, '
    'reimbursements, invoices, opportunity costs, and missing outlays are not inferred or converted. '
    'Observed outlay sums include known abandoned and ongoing journeys, not only completions, but '
    'are not full-census totals when coverage is incomplete. Full-census effort-change bounds retain '
    'every case; completed-only elapsed, exact-effort, and outlay deltas have separate explicit '
    'denominators and cannot establish whole-census improvement. Completion gains and losses mean '
    'changes in recorded completed status, including missing records, not proof of delivered or '
    'lost service. Positive deltas mean greater candidate values. Observed-increase flags compare '
    'available components even when journey states differ; gaps may hide additional work, contacts, '
    'or waits. Flags do not remove that uncertainty or establish comparable completed outcomes. '
    'Baseline gaps and abandonment remain visible after candidate changes. Overlapping groups must '
    'not be pooled; no overall winner is selected. Pins bind exact bytes, not approval, preregistration, '
    'independence, authenticity, or authority. Retain the independent plan pin and all sources. IDs, '
    'timings, outlays, and hashes require disclosure review; this is not sanitization. No service, '
    'network, model, or subprocess is run.'
)


def _json(raw, label):
    if not isinstance(raw, bytes) or not raw or len(raw) > MAX_JSON_BYTES:
        raise ValueError(f'burden_{label}_bytes_invalid_or_oversized')
    try:
        value = _parse_json(raw.decode('utf-8'))
        json.dumps(value, allow_nan=False, ensure_ascii=False).encode('utf-8')
    except (ValueError, TypeError, UnicodeError, OverflowError, RecursionError) as exc:
        raise ValueError(f'burden_{label}_must_be_finite_utf8_json') from exc
    if not isinstance(value, dict):
        raise ValueError(f'burden_{label}_must_be_object')
    return value


def _exact(value, fields, label):
    if not isinstance(value, dict) or set(value) != set(fields):
        raise ValueError(f'burden_{label}_fields_invalid')


def _id(value):
    return isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,119}', value) is not None


def _ids(value):
    if (not isinstance(value, list) or not 1 <= len(value) <= MAX_CASES
            or not all(_id(item) for item in value) or len(set(value)) != len(value)):
        raise ValueError('burden_case_census_invalid')
    return set(value)


def _sha(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) is not None


def _pinned(raw, expected, label):
    if not isinstance(raw, bytes) or not raw or len(raw) > MAX_JSON_BYTES:
        raise ValueError(f'burden_{label}_bytes_invalid_or_oversized')
    if not _sha(expected) or digest(raw) != expected:
        raise ValueError(f'burden_{label}_byte_pin_mismatch')
    return _json(raw, label)


def _integer(value, maximum, minimum=0):
    return type(value) is int and minimum <= value <= maximum


def validate_plan(raw, expected_sha256):
    """Check the independent controls before any arm is read or interpreted."""
    plan = _pinned(raw, expected_sha256, 'plan')
    _exact(plan, ('plan_version', 'basis', 'horizon_s', 'baseline_sha256', 'candidate_sha256', 'case_ids', 'groups'), 'plan')
    if (plan['plan_version'] != 'aau-burden-plan/1.0' or plan['basis'] not in ('synthetic', 'recorded_replay')
            or not _integer(plan['horizon_s'], MAX_HORIZON_S, 1)
            or not _sha(plan['baseline_sha256']) or not _sha(plan['candidate_sha256'])):
        raise ValueError('burden_plan_controls_invalid')
    census = _ids(plan['case_ids'])
    if not isinstance(plan['groups'], list) or len(plan['groups']) > 9:
        raise ValueError('burden_groups_invalid')
    seen = {'overall'}
    for group in plan['groups']:
        _exact(group, ('group_id', 'case_ids'), 'group')
        name = group['group_id']
        if not _id(name) or name in seen or not _ids(group['case_ids']) <= census:
            raise ValueError('burden_group_identity_or_census_invalid')
        seen.add(name)
    return plan


def _ledger(raw, plan, arm):
    value = _pinned(raw, plan[arm + '_sha256'], arm)
    _exact(value, ('format_version', 'arm', 'journeys'), 'ledger')
    if (value['format_version'] != 'aau-burden-ledger/1.0' or value['arm'] != arm
            or not isinstance(value['journeys'], list) or len(value['journeys']) > MAX_CASES):
        raise ValueError('burden_ledger_profile_or_count_invalid')
    census, indexed, activity_count = set(plan['case_ids']), {}, 0
    for journey in value['journeys']:
        _exact(journey, ('case_id', 'state', 'observed_until_s', 'outlay_cents', 'activities'), 'journey')
        case = journey['case_id']
        if not _id(case) or case not in census or case in indexed:
            raise ValueError('burden_duplicate_or_unplanned_journey')
        end, state = journey['observed_until_s'], journey['state']
        if (state not in STATES[:-1] or not _integer(end, plan['horizon_s'])
                or (state == 'ongoing' and end != plan['horizon_s'])
                or (journey['outlay_cents'] is not None and not _integer(journey['outlay_cents'], 10**9))):
            raise ValueError('burden_journey_values_invalid')
        activities = journey['activities']
        if not isinstance(activities, list):
            raise ValueError('burden_activities_must_be_list')
        activity_count += len(activities)
        if activity_count > MAX_ACTIVITIES:
            raise ValueError('burden_arm_activity_limit_exceeded')
        previous = 0
        for activity in activities:
            if not isinstance(activity, dict) or activity.get('kind') not in KINDS:
                raise ValueError('burden_activity_kind_invalid')
            fields = {'kind', 'start_s', 'end_s'} | ({'channel'} if activity['kind'] == 'contact' else set())
            _exact(activity, fields, 'activity')
            start, finish = activity['start_s'], activity['end_s']
            if (not _integer(start, end) or not _integer(finish, end)
                    or start >= finish or start < previous
                    or (activity['kind'] == 'contact' and activity['channel'] not in CHANNELS)):
                raise ValueError('burden_activity_interval_or_channel_invalid')
            previous = finish
        indexed[case] = journey
    return indexed


def _side(journey, horizon):
    if journey is None:
        return {'state': 'missing', 'observed_until_s': None, 'active_min_s': 0, 'active_max_s': horizon,
                'unclassified_s': None, **{kind + '_s': None for kind in KINDS},
                'contacts': None, 'channel_switches': None, 'outlay_cents': None}
    seconds = {kind: 0 for kind in KINDS}
    contacts = []
    for activity in journey['activities']:
        seconds[activity['kind']] += activity['end_s'] - activity['start_s']
        if activity['kind'] == 'contact':
            contacts.append(activity['channel'])
    active = sum(seconds[kind] for kind in ACTIVE_KINDS)
    gap = journey['observed_until_s'] - sum(seconds.values())
    return {'state': journey['state'], 'observed_until_s': journey['observed_until_s'],
            'active_min_s': active, 'active_max_s': active + gap, 'unclassified_s': gap,
            **{kind + '_s': seconds[kind] for kind in KINDS}, 'contacts': len(contacts),
            'channel_switches': sum(before != after for before, after in zip(contacts, contacts[1:])),
            'outlay_cents': journey['outlay_cents']}


def _flags(baseline, candidate):
    flags = []
    for arm, row in (('baseline', baseline), ('candidate', candidate)):
        if row['state'] != 'completed':
            flags.append(arm + '_' + row['state'])
        if row['state'] == 'missing' or row['unclassified_s']:
            flags.append(arm + '_unknown_effort')
        if row['outlay_cents'] is None:
            flags.append(arm + '_unknown_outlay')
    if baseline['state'] != 'missing' and candidate['state'] != 'missing':
        comparisons = {'active': 'active_min_s', 'elapsed': 'observed_until_s',
                       **{kind: kind + '_s' for kind in KINDS}, 'contacts': 'contacts',
                       'channel_switches': 'channel_switches', 'outlay': 'outlay_cents'}
        for name, field in comparisons.items():
            before, after = baseline[field], candidate[field]
            if before is not None and after is not None and after > before:
                flags.append('observed_' + name + '_increase')
    return flags


def _sum_or_none(values):
    return sum(values) if values else None


def _arm_scope(rows):
    observed = [row for row in rows if row['state'] != 'missing']
    elapsed = [row['observed_until_s'] for row in rows if row['state'] == 'completed']
    outlays = [row['outlay_cents'] for row in rows if row['outlay_cents'] is not None]
    return {'observed': len(observed), **{state: sum(row['state'] == state for row in rows) for state in STATES},
            'active_min_s': sum(row['active_min_s'] for row in rows),
            'active_max_s': sum(row['active_max_s'] for row in rows),
            'unclassified_s': _sum_or_none([row['unclassified_s'] for row in observed]),
            'unknown_effort_journeys': sum(row['state'] == 'missing' or bool(row['unclassified_s']) for row in rows),
            'completed_elapsed_count': len(elapsed), 'completed_elapsed_sum_s': _sum_or_none(elapsed),
            'outlay_observed_count': len(outlays), 'outlay_observed_cents': _sum_or_none(outlays)}


def _scope(scope_id, ids, rows):
    selected = [row for row in rows if row['case_id'] in ids]
    common = [row for row in selected if row['baseline']['state'] == row['candidate']['state'] == 'completed']
    exact = [row for row in common if row['baseline']['unclassified_s'] == row['candidate']['unclassified_s'] == 0]
    outlays = [row for row in common if row['baseline']['outlay_cents'] is not None and row['candidate']['outlay_cents'] is not None]
    paired = {
        'completion_losses': sum(row['baseline']['state'] == 'completed' and row['candidate']['state'] != 'completed'
                                 for row in selected),
        'completion_gains': sum(row['baseline']['state'] != 'completed' and row['candidate']['state'] == 'completed'
                                for row in selected),
        'active_delta_min_s': sum(row['candidate']['active_min_s'] - row['baseline']['active_max_s'] for row in selected),
        'active_delta_max_s': sum(row['candidate']['active_max_s'] - row['baseline']['active_min_s'] for row in selected),
        'common_completed': len(common),
        'common_elapsed_delta_s': _sum_or_none([row['candidate']['observed_until_s'] - row['baseline']['observed_until_s']
                                              for row in common]),
        'exact_active_pairs': len(exact),
        'exact_active_delta_s': _sum_or_none([row['candidate']['active_min_s'] - row['baseline']['active_min_s'] for row in exact]),
        'outlay_pairs': len(outlays),
        'outlay_delta_cents': _sum_or_none([row['candidate']['outlay_cents'] - row['baseline']['outlay_cents'] for row in outlays]),
    }
    return {'scope_id': scope_id, 'planned': len(selected),
            'baseline': _arm_scope([row['baseline'] for row in selected]),
            'candidate': _arm_scope([row['candidate'] for row in selected]), 'paired': paired}


def review_burden(plan_raw, baseline_raw, candidate_raw, *, plan_sha256):
    """Review every planned pair; malformed contracts reject, incomplete evidence remains visible."""
    plan = validate_plan(plan_raw, plan_sha256)
    baseline, candidate = _ledger(baseline_raw, plan, 'baseline'), _ledger(candidate_raw, plan, 'candidate')
    rows = []
    for case in plan['case_ids']:
        before, after = _side(baseline.get(case), plan['horizon_s']), _side(candidate.get(case), plan['horizon_s'])
        rows.append({'case_id': case, 'baseline': before, 'candidate': after, 'flags': _flags(before, after)})
    exit_code = int(any(row['flags'] for row in rows))
    report = {'report_version': 'aau-burden-review/1.0',
              'status': 'review_required' if exit_code else 'no_diagnostic_tripwires', 'exit_code': exit_code,
              'plan_sha256': plan_sha256, 'baseline_sha256': plan['baseline_sha256'], 'candidate_sha256': plan['candidate_sha256'],
              'basis': plan['basis'], 'horizon_s': plan['horizon_s'], 'rows': rows,
              'scopes': [_scope('overall', set(plan['case_ids']), rows),
                         *[_scope(group['group_id'], set(group['case_ids']), rows) for group in plan['groups']]],
              'approval': 'not_assessed', 'boundary': BOUNDARY}
    if len(rendered(report)) > MAX_JSON_BYTES:
        raise ValueError('burden_report_exceeds_output_limit')
    return report
