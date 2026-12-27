"""Reconcile recorded interim-access coverage and requests without declaring equivalent access."""

import argparse
from collections import Counter, defaultdict
from html import escape
from pathlib import Path
import re
import sys

from .agent_bom import MAX_JSON_BYTES, digest, rendered
from .inspect_pack import _capture
from .intake_review import _read_request
from .referral_review import _exact, _pinned
from .report_html import STYLE, table


MAX_SECONDS = 31_536_000
FILES = {'plan.json', 'records.json', 'report.json', 'review.html', 'manifest.json'}
TIMING = ('on_time', 'late', 'pending', 'overdue', 'unverified', 'not_assessed')
BOUNDARY = (
    'Recorded-evidence diagnostic, not authenticated uptime, equivalent accessibility, conformance, '
    'sufficient staffing, delivered service quality, population access, legal compliance or approval. '
    'The origin is a supplied common clock label; offsets are integer elapsed seconds, not a legal '
    'calendar or business-hours calculation. Availability intervals are supplied observations or '
    'claims; isolated successful probes must not be expanded into continuous availability. '
    'An approved-route mapping is supplied, not independently validated for users or access needs. '
    'One available approved route covers a required task interval, but unknown or conflicting '
    'evidence on another route remains unresolved. An uncovered interval is a recorded gap only '
    'when all approved routes are recorded unavailable; missing evidence is not an outage. '
    'Identical overlapping states count once; differing states conflict without selecting a winner. '
    'Task-seconds and task/route-seconds have different denominators and are not unique people or '
    'wall-clock uptime. Census lists claim all requests through the cutoff; an explicit empty list '
    'is recorded zero, not authenticated completeness. Missing census evidence is never zero. '
    'Acknowledgement and fulfilment use separate targets from the request time; a fulfilment does '
    'not supply a missing acknowledgement. Events at their deadline are on time; an unresolved '
    'event becomes overdue only strictly after its deadline. Pending is unresolved, not a deadline '
    'violation. route_id identifies the intake route, not an inferred fulfilment channel. Within '
    'required periods an intake on a recorded unavailable route is conflicting evidence even if '
    'another route covers the task. Requests outside required periods have no assessed target or '
    'intake availability under this plan. Unknown or contradictory times receive no timing credit. '
    'Both recorded events must follow the request; a recorded acknowledgement after fulfilment '
    'is an ordering conflict, not silently reordered. Source clocks, request '
    'identity, record completeness and actual access are not verified. Plans and pins do not prove '
    'prospective approval or authority. No inference joins task IDs to people, disability diagnoses '
    'or independent users. Preserve original evidence and independent controls; nothing is redacted '
    'or authorized for disclosure. No network, model, supplied code, outreach or service is executed.'
)


def _fail(reason):
    raise ValueError('interim_access_' + reason)


def _id(value):
    return isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}', value) is not None


def _integer(value, maximum=MAX_SECONDS, minimum=0):
    return type(value) is int and minimum <= value <= maximum


def _interval(row, cutoff):
    if (not _integer(row['start_s'], cutoff) or not _integer(row['end_s'], cutoff)
            or row['start_s'] >= row['end_s']):
        _fail('invalid_interval')


def validate_plan(raw, plan_sha256):
    plan = _pinned(raw, plan_sha256, 'interim_access_plan')
    _exact(plan, {'plan_version', 'origin', 'cutoff_s', 'tasks'}, 'interim_access_plan')
    if (plan['plan_version'] != 'aau-interim-access-plan/1.0' or not isinstance(plan['origin'], str)
            or not plan['origin'].strip() or len(plan['origin']) > 120
            or not _integer(plan['cutoff_s'], minimum=1)
            or not isinstance(plan['tasks'], list) or not 1 <= len(plan['tasks']) <= 20):
        _fail('invalid_plan')
    seen, total = set(), 0
    for task in plan['tasks']:
        _exact(task, {'task_id', 'required_intervals', 'route_ids', 'acknowledgement_target_s',
                      'fulfilment_target_s'}, 'interim_access_task')
        if not _id(task['task_id']) or task['task_id'] in seen:
            _fail('duplicate_or_invalid_task')
        seen.add(task['task_id'])
        routes = task['route_ids']
        if (not isinstance(routes, list) or not 1 <= len(routes) <= 5 or not all(_id(r) for r in routes)
                or len(set(routes)) != len(routes)
                or any(not _integer(task[k], minimum=1) for k in ('acknowledgement_target_s', 'fulfilment_target_s'))):
            _fail('invalid_routes_or_targets')
        intervals = task['required_intervals']
        if not isinstance(intervals, list) or not intervals:
            _fail('required_intervals_missing')
        previous = 0
        for interval in intervals:
            _exact(interval, {'start_s', 'end_s'}, 'interim_access_required_interval')
            _interval(interval, plan['cutoff_s'])
            if interval['start_s'] < previous:
                _fail('required_intervals_overlap_or_out_of_order')
            previous = interval['end_s']
        total += len(intervals)
    if total > 100:
        _fail('too_many_required_intervals')
    return plan


def _records(raw, pin, plan):
    value = _pinned(raw, pin, 'interim_access_records')
    _exact(value, {'records_version', 'origin', 'cutoff_s', 'availability', 'request_census', 'requests'},
           'interim_access_records')
    if (value['records_version'] != 'aau-interim-access-records/1.0' or value['origin'] != plan['origin']
            or not _integer(value['cutoff_s'], minimum=1) or value['cutoff_s'] != plan['cutoff_s']):
        _fail('record_clock_or_version_mismatch')
    for name, limit in (('availability', 1000), ('request_census', 20), ('requests', 500)):
        if not isinstance(value[name], list) or len(value[name]) > limit:
            _fail('record_count_exceeds_limit')
    seen = set()
    for row in value['availability']:
        _exact(row, {'record_id', 'task_id', 'route_id', 'start_s', 'end_s', 'state'}, 'availability_record')
        if (any(not _id(row[k]) for k in ('record_id', 'task_id', 'route_id')) or row['record_id'] in seen
                or row['state'] not in ('available', 'unavailable', 'unknown')):
            _fail('invalid_or_duplicate_availability_record')
        seen.add(row['record_id'])
        _interval(row, plan['cutoff_s'])
    tasks, identities = set(), set()
    for row in value['request_census']:
        _exact(row, {'task_id', 'request_ids'}, 'request_census')
        if not _id(row['task_id']) or row['task_id'] in tasks:
            _fail('invalid_or_duplicate_request_census')
        tasks.add(row['task_id'])
        ids = row['request_ids']
        if ids is not None:
            if (not isinstance(ids, list) or len(ids) > 500 or not all(_id(i) for i in ids)
                    or len(set(ids)) != len(ids) or identities.intersection(ids)):
                _fail('invalid_or_conflicting_census_ids')
            identities.update(ids)
    if len(identities) > 500:
        _fail('request_census_exceeds_limit')
    seen = set()
    for row in value['requests']:
        _exact(row, {'request_id', 'task_id', 'route_id', 'requested_s', 'acknowledged_s', 'fulfilled_s'}, 'request_record')
        if any(not _id(row[k]) for k in ('request_id', 'task_id', 'route_id')) or row['request_id'] in seen:
            _fail('invalid_or_duplicate_request_record')
        seen.add(row['request_id'])
        if (not _integer(row['requested_s'], plan['cutoff_s'])
                or any(row[k] is not None and not _integer(row[k], plan['cutoff_s'])
                       for k in ('acknowledged_s', 'fulfilled_s'))):
            _fail('invalid_request_time')
    return value


def _append(segments, row):
    if (segments and segments[-1]['end_s'] == row['start_s']
            and {k: v for k, v in segments[-1].items() if k not in ('start_s', 'end_s')}
            == {k: v for k, v in row.items() if k not in ('start_s', 'end_s')}):
        segments[-1]['end_s'] = row['end_s']
    else:
        segments.append(row)


def _route(task, route, records):
    rows = [r for r in records if r['task_id'] == task['task_id'] and r['route_id'] == route]
    segments = []
    for required in task['required_intervals']:
        start, end = required['start_s'], required['end_s']
        events = defaultdict(Counter)
        events[start], events[end]
        for row in rows:
            left, right = max(start, row['start_s']), min(end, row['end_s'])
            if left < right:
                events[left][row['state']] += 1
                events[right][row['state']] -= 1
        points, active = sorted(events), Counter()
        for left, right in zip(points, points[1:]):
            active.update(events[left])
            states = sorted(k for k, count in active.items() if count > 0)
            state = 'unknown' if not states else states[0] if len(states) == 1 else 'conflict'
            _append(segments, {'start_s': left, 'end_s': right, 'state': state,
                               'evidence': 'missing' if not states else 'conflicting' if len(states) > 1 else 'recorded',
                               'recorded_states': states})
    totals = {state + '_s': 0 for state in ('available', 'unavailable', 'unknown', 'conflict')}
    totals.update(missing_evidence_s=0, recorded_unknown_s=0)
    for row in segments:
        seconds = row['end_s'] - row['start_s']
        totals[row['state'] + '_s'] += seconds
        if row['evidence'] == 'missing':
            totals['missing_evidence_s'] += seconds
        elif row['state'] == 'unknown':
            totals['recorded_unknown_s'] += seconds
    return {'route_id': route, **totals, 'segments': segments}


def _coverage(task, availability):
    routes = [_route(task, route, availability) for route in task['route_ids']]
    segments, cursor = [], {r['route_id']: 0 for r in routes}
    for required in task['required_intervals']:
        start, end = required['start_s'], required['end_s']
        points = sorted({start, end, *(row[key] for route in routes for row in route['segments']
                                      for key in ('start_s', 'end_s') if start < row[key] < end)})
        for left, right in zip(points, points[1:]):
            states = {}
            for route in routes:
                identity = route['route_id']
                while route['segments'][cursor[identity]]['end_s'] <= left:
                    cursor[identity] += 1
                states[identity] = route['segments'][cursor[identity]]['state']
            values = states.values()
            state = ('covered' if 'available' in values else 'conflict' if 'conflict' in values
                     else 'unknown' if 'unknown' in values else 'gap')
            _append(segments, {'start_s': left, 'end_s': right, 'state': state, 'route_states': states})
    totals = {state + '_s': sum(r['end_s'] - r['start_s'] for r in segments if r['state'] == state)
              for state in ('covered', 'gap', 'unknown', 'conflict')}
    return {'task_id': task['task_id'], 'required_s': sum(r['end_s'] - r['start_s'] for r in task['required_intervals']),
            **totals, 'routes': routes, 'segments': segments,
            'unresolved_route_evidence': any(r['unknown_s'] or r['conflict_s'] for r in routes)}


def _timing(requested, observed, target, cutoff):
    if requested is None or target is None:
        return {'status': 'unverified', 'due_s': None, 'elapsed_s': None}
    due = requested + target
    if observed is not None and observed < requested:
        return {'status': 'unverified', 'due_s': due, 'elapsed_s': None}
    if observed is None:
        return {'status': 'overdue' if cutoff > due else 'pending', 'due_s': due, 'elapsed_s': None}
    return {'status': 'on_time' if observed <= due else 'late', 'due_s': due, 'elapsed_s': observed - requested}


def _requests(plan, records, coverage):
    tasks = {t['task_id']: t for t in plan['tasks']}
    censuses = {r['task_id']: r for r in records['request_census']}
    expected = {identity: row['task_id'] for row in records['request_census'] for identity in (row['request_ids'] or [])}
    received = {row['request_id']: row for row in records['requests']}
    results = []
    for identity in sorted(set(expected) | set(received)):
        source, expected_task = received.get(identity), expected.get(identity)
        task_id = source['task_id'] if source else expected_task
        task = tasks.get(task_id)
        flags = []
        if source is None:
            flags.append('request_record_missing')
        elif expected_task is None:
            census = censuses.get(task_id)
            flags.append('request_census_unverified' if census is None or census['request_ids'] is None
                         else 'request_not_registered')
        elif expected_task != task_id:
            flags.append('request_task_mismatch')
        if task is None:
            flags.append('unexpected_task')
        approved = bool(source and task and source['route_id'] in task['route_ids'])
        requested = source['requested_s'] if source else None
        scope, intake = 'not_assessed', 'not_assessed'
        if source and task:
            scope = ('required' if any(r['start_s'] <= requested < r['end_s'] for r in task['required_intervals'])
                     else 'not_required')
            if scope == 'required' and not approved:
                flags.append('unapproved_route')
            if scope == 'required' and approved:
                route = next(r for r in coverage[task_id]['routes'] if r['route_id'] == source['route_id'])
                intake = next(r['state'] for r in route['segments'] if r['start_s'] <= requested < r['end_s'])
                if intake != 'available':
                    flags.append('intake_route_' + intake)
        timing = {}
        for name, field, target in (('acknowledgement', 'acknowledged_s', 'acknowledgement_target_s'),
                                    ('fulfilment', 'fulfilled_s', 'fulfilment_target_s')):
            observed = source[field] if source else None
            timing[name] = _timing(requested, observed, task[target] if task else None, plan['cutoff_s'])
            if scope == 'not_required':
                timing[name] = {'status': 'not_assessed', 'due_s': None, 'elapsed_s': None}
            if observed is not None and observed < requested:
                flags.append(name + '_precedes_request')
        if (source and source['acknowledged_s'] is not None and source['fulfilled_s'] is not None
                and source['acknowledged_s'] > source['fulfilled_s']):
            flags.append('acknowledgement_after_fulfilment')
            for name in timing:
                timing[name].update(status='unverified', elapsed_s=None)
        results.append({'request_id': identity, 'expected_task_id': expected_task, 'task_id': task_id,
                        'route_id': source['route_id'] if source else None, 'recorded': source is not None,
                        'approved_route': approved, 'intake_scope': scope, 'intake_availability': intake,
                        'requested_s': requested,
                        'acknowledged_s': source['acknowledged_s'] if source else None,
                        'fulfilled_s': source['fulfilled_s'] if source else None, **timing, 'flags': flags})
    census_rows = []
    for task_id in tasks:
        entry = censuses.get(task_id)
        ids = entry['request_ids'] if entry else None
        actual = {i for i, row in received.items() if row['task_id'] == task_id}
        declared = set(ids or [])
        missing = sorted(i for i in declared if i not in received)
        wrong_task = sorted(i for i in declared if i in received and received[i]['task_id'] != task_id)
        extra = sorted(actual - declared)
        status = ('unverified' if ids is None else 'conflicting' if missing or wrong_task or extra
                  else 'recorded_zero' if not ids else 'reconciled')
        census_rows.append({'task_id': task_id, 'status': status,
                            'source': 'missing' if entry is None else 'explicit_unknown' if ids is None else 'recorded',
                            'declared_requests': len(ids) if ids is not None else None,
                            'recorded_requests': len(actual), 'missing_request_ids': missing,
                            'wrong_task_request_ids': wrong_task, 'unregistered_request_ids': extra})
    return results, census_rows


def review_access(plan_raw, records_raw, *, plan_sha256, records_sha256):
    plan = validate_plan(plan_raw, plan_sha256)
    records = _records(records_raw, records_sha256, plan)
    tasks = {t['task_id']: t for t in plan['tasks']}
    coverage = {t['task_id']: _coverage(t, records['availability']) for t in plan['tasks']}
    requests, censuses = _requests(plan, records, coverage)
    unmapped = [{'record_id': row['record_id'], 'task_id': row['task_id'], 'route_id': row['route_id'],
                 'reason': 'unexpected_task' if row['task_id'] not in tasks else 'unapproved_route'}
                for row in records['availability']
                if row['task_id'] not in tasks or row['route_id'] not in tasks[row['task_id']]['route_ids']]
    unexpected_censuses = [r['task_id'] for r in records['request_census'] if r['task_id'] not in tasks]
    rows = []
    for task, census in zip(plan['tasks'], censuses):
        row = coverage[task['task_id']]
        findings = []
        for state in ('gap', 'unknown', 'conflict'):
            if row[state + '_s']:
                findings.append('required_access_' + state)
        if row['unresolved_route_evidence']:
            findings.append('approved_route_evidence_unresolved')
        if census['status'] in ('unverified', 'conflicting'):
            findings.append('request_census_' + census['status'])
        related = [r for r in requests if task['task_id'] in (r['task_id'], r['expected_task_id'])]
        if any(r['flags'] for r in related):
            findings.append('request_record_findings')
        for name in ('acknowledgement', 'fulfilment'):
            if any(r[name]['status'] not in ('on_time', 'not_assessed') for r in related):
                findings.append(name + '_not_resolved_on_time')
        row.update(request_census=census, findings=findings,
                   status='review_required' if findings else 'no_recorded_tripwires')
        rows.append(row)
    counts = {'tasks': len(rows), 'task_route_pairs': sum(len(row['routes']) for row in rows),
              'required_task_seconds': sum(row['required_s'] for row in rows),
              **{state + '_task_seconds': sum(row[state + '_s'] for row in rows)
                 for state in ('covered', 'gap', 'unknown', 'conflict')},
              **{key + '_route_seconds': sum(route[key + '_s'] for row in rows for route in row['routes'])
                 for key in ('missing_evidence', 'recorded_unknown', 'conflict')},
              'unverified_request_censuses': sum(r['status'] == 'unverified' for r in censuses),
              'conflicting_request_censuses': sum(r['status'] == 'conflicting' for r in censuses),
              'recorded_zero_censuses': sum(r['status'] == 'recorded_zero' for r in censuses),
              'request_rows': len(requests), 'recorded_requests': len(records['requests']),
              'missing_request_records': sum(not r['recorded'] for r in requests),
              **{name: {state: sum(r[name]['status'] == state for r in requests) for state in TIMING}
                 for name in ('acknowledgement', 'fulfilment')}}
    flagged = bool(unmapped or unexpected_censuses or any(r['findings'] for r in rows)
                   or any(r['flags'] for r in requests))
    return {'report_version': 'aau-interim-access/1.0', 'plan_sha256': plan_sha256, 'records_sha256': records_sha256,
            'origin': plan['origin'], 'cutoff_s': plan['cutoff_s'], 'time_unit': 'seconds',
            'status': 'review_required' if flagged else 'no_recorded_tripwires', 'exit_code': int(flagged),
            'counts': counts, 'tasks': rows, 'requests': requests, 'unmapped_availability': unmapped,
            'unexpected_census_tasks': unexpected_censuses, 'equivalent_access': 'not_assessed',
            'availability_authenticity': 'not_assessed', 'request_census_completeness': 'not_assessed',
            'approval': 'not_assessed', 'boundary': BOUNDARY,
            'implementation_sha256': digest(Path(__file__).read_bytes())}


def _timing_label(value):
    status = value['status'].replace('_', ' ')
    if value['status'] == 'not_assessed':
        return status + '; outside required periods'
    if value['due_s'] is None:
        return status + '; timing not established'
    elapsed = 'no valid recorded event' if value['elapsed_s'] is None else f'{value["elapsed_s"]} seconds elapsed'
    return f'{status}; due at offset {value["due_s"]} seconds; {elapsed}'


def render_review(report):
    coverage = table('Required service periods (task-seconds, not people)',
                      ['Task', 'Required seconds', 'Covered seconds', 'Recorded gap seconds', 'Unknown seconds',
                       'Conflicting seconds', 'Review reasons'],
                      [(r['task_id'], r['required_s'], r['covered_s'], r['gap_s'], r['unknown_s'], r['conflict_s'],
                        '; '.join(s.replace('_', ' ') for s in r['findings']) or 'No recorded tripwires')
                       for r in report['tasks']])
    routes = table('Every approved task/route pair (route-seconds)',
                    ['Task', 'Route', 'Available seconds', 'Unavailable seconds', 'Missing evidence seconds',
                     'Explicit unknown seconds', 'Conflicting seconds'],
                    [(task['task_id'], row['route_id'], row['available_s'], row['unavailable_s'],
                      row['missing_evidence_s'], row['recorded_unknown_s'], row['conflict_s'])
                     for task in report['tasks'] for row in task['routes']])
    census = table('Request register reconciliation',
                    ['Task', 'Census status', 'Declared requests', 'Recorded requests', 'Missing records',
                     'Wrong task records', 'Unregistered records'],
                    [(task['task_id'], row['status'].replace('_', ' '), row['declared_requests'], row['recorded_requests'],
                      ', '.join(row['missing_request_ids']) or 'None recorded',
                      ', '.join(row['wrong_task_request_ids']) or 'None recorded',
                      ', '.join(row['unregistered_request_ids']) or 'None recorded')
                     for task in report['tasks'] for row in [task['request_census']]])
    requests = table('Acknowledgement is not fulfilment',
                       ['Request', 'Task', 'Approved intake route', 'Intake availability / scope',
                        'Acknowledgement', 'Fulfilment', 'Record findings'],
                       [(row['request_id'], row['task_id'], 'Yes' if row['approved_route'] else 'Not established',
                         row['intake_availability'].replace('_', ' ') + ' / ' + row['intake_scope'].replace('_', ' '),
                         _timing_label(row['acknowledgement']), _timing_label(row['fulfilment']),
                         '; '.join(r.replace('_', ' ') for r in row['flags']) or 'None recorded')
                        for row in report['requests']])
    extra = table('Unmapped availability records', ['Record', 'Task', 'Route', 'Reason'],
                  [(r['record_id'], r['task_id'], r['route_id'], r['reason'].replace('_', ' '))
                   for r in report['unmapped_availability']])
    extra += table('Unplanned request registers', ['Task', 'Reason'],
                   [(identity, 'Task is not included in the independently pinned plan')
                    for identity in report['unexpected_census_tasks']])
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>Interim access coverage</title><style>{STYLE}</style></head><body><main>'
            '<h1>Interim access coverage</h1>'
            f'<p class="notice">{escape(report["status"].replace("_", " "))}. '
            'Recorded coverage and request outcomes, not equivalent access or approval.</p>'
            f'<p>Clock origin: {escape(report["origin"])}. Cutoff: {report["cutoff_s"]} elapsed seconds. '
            f'Total required duration: {report["counts"]["required_task_seconds"]} task-seconds. '
            'Overlapping tasks or routes are not additional people or independent service hours.</p>'
            '<nav class="report-nav" aria-label="Report sections"><a href="#coverage">Required periods</a> · '
            '<a href="#routes">Every approved route</a> · <a href="#requests">Requests and targets</a> · '
            '<a href="#boundaries">Boundaries</a></nav>'
            f'<h2 id="coverage" tabindex="-1">Required periods</h2>{coverage}'
            '<p>A gap requires every approved route to be recorded unavailable. Missing evidence stays unknown. '
            'One covered route does not clear unknown or conflicting evidence on another approved route.</p>'
            f'<h2 id="routes" tabindex="-1">Every approved route</h2>{routes}{extra}'
            f'<h2 id="requests" tabindex="-1">Requests and targets</h2>{census}{requests}'
            '<p>Recorded zero is an explicit register claim, not verified completeness. Pending means unresolved '
            'through the deadline; overdue begins strictly after it. Acknowledgement and fulfilment are separate. '
            'Exact interval segments and any unexpected census tasks are retained in report.json.</p>'
            f'<h2 id="boundaries" tabindex="-1">Boundaries</h2><p>{escape(BOUNDARY)}</p></main></body></html>')


def _payloads(plan_raw, records_raw, *, plan_sha256, records_sha256):
    report = review_access(plan_raw, records_raw, plan_sha256=plan_sha256, records_sha256=records_sha256)
    files = {'plan.json': plan_raw, 'records.json': records_raw, 'report.json': rendered(report),
             'review.html': render_review(report).encode()}
    files['manifest.json'] = rendered({'pack_version': 'aau-interim-access-pack/1.0',
                                      'files_sha256': {name: digest(raw) for name, raw in sorted(files.items())}})
    if any(len(raw) > MAX_JSON_BYTES for raw in files.values()):
        _fail('output_exceeds_limit')
    return report, files


def create_pack(plan_raw, records_raw, directory, *, plan_sha256, records_sha256):
    directory = Path(directory)
    if directory.exists() or directory.is_symlink():
        _fail('output_already_exists')
    report, files = _payloads(plan_raw, records_raw, plan_sha256=plan_sha256, records_sha256=records_sha256)
    directory.mkdir(parents=True, exist_ok=False)
    for name, raw in files.items():
        with (directory / name).open('xb') as stream:
            stream.write(raw)
    return report


def verify_pack(directory, *, plan_sha256, records_sha256):
    files, folders = _capture(Path(directory))
    if folders or set(files) != FILES:
        _fail('packet_layout_invalid')
    report, expected = _payloads(files['plan.json'], files['records.json'],
                                 plan_sha256=plan_sha256, records_sha256=records_sha256)
    if files != expected:
        _fail('packet_does_not_recompute')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau interim-access', description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('create', help='compare required access periods with separately pinned records')
    create.add_argument('plan', type=Path)
    create.add_argument('records', type=Path)
    create.add_argument('--out', type=Path, required=True)
    verify = commands.add_parser('verify', help='recompute the complete offline review')
    verify.add_argument('directory', type=Path)
    for command in (create, verify):
        command.add_argument('--plan-sha256', required=True, action='append')
        command.add_argument('--records-sha256', required=True, action='append')
    demo = commands.add_parser('demo', help='create fixed synthetic coverage and request contrasts')
    demo.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'demo':
            from .interim_access_demo import create_demo
            create_demo(args.out)
            print('Created synthetic interim-access contrasts. No live availability or service was measured.')
            return 0
        if len(args.plan_sha256) != 1 or len(args.records_sha256) != 1:
            _fail('repeated_controls')
        pins = {'plan_sha256': args.plan_sha256[0], 'records_sha256': args.records_sha256[0]}
        report = (create_pack(_read_request(args.plan), _read_request(args.records), args.out, **pins)
                  if args.command == 'create' else verify_pack(args.directory, **pins))
        print(f'{report["status"]}: {report["counts"]["required_task_seconds"]} required task-seconds; '
              'recorded evidence only, not approval.')
        return report['exit_code']
    except (ValueError, OSError, KeyError, TypeError, RecursionError, OverflowError):
        print('error: interim_access_rejected; no verified review produced.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
