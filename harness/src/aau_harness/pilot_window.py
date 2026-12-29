"""Rebuild a fixed service endpoint from a pinned assignment, observation window and event export."""

import argparse
from collections import Counter
from pathlib import Path
import sys

from .agent_bom import MAX_JSON_BYTES, digest, rendered
from .inspect_pack import _capture
from .intake_review import _read_request
from . import pilot_flow
from .pilot_window_analysis import classify
from .referral_review import _exact, _pinned, _time
from .report_html import STYLE, table


DAY = 86_400
BOUNDARY = (
    'The endpoint is recorded fulfillment still in effect at the follow-up deadline, not administration '
    'closing a ticket. Coverage includes all relevant channels by declaration, not independent observation. '
    'A missing outcome is not a service failure. No claim about log authenticity, actual service quality, '
    'causal benefit, compliance with a deadline or deployment approval. This packet retains sensitive source '
    'records. Keep it local and review disclosure risk before sharing.'
)


def _derive(plan_raw, window_raw, records_raw, *, plan_sha256, window_sha256, records_sha256):
    plan = _pinned(plan_raw, plan_sha256, 'pilot_plan')
    window = _pinned(window_raw, window_sha256, 'pilot_window')
    records = _pinned(records_raw, records_sha256, 'pilot_records')
    _exact(plan, {'plan_version', 'outcome_definition_sha256', 'follow_up_days', 'assignments'}, 'pilot_plan')
    _exact(window, {'window_version', 'plan_sha256', 'endpoint', 'cutoff_s', 'starts'}, 'pilot_window')
    _exact(records, {'records_version', 'window_sha256', 'records'}, 'pilot_records')
    cutoff, days = window['cutoff_s'], plan['follow_up_days']
    if (window['window_version'] != 'aau-pilot-window/1.0' or window['plan_sha256'] != plan_sha256
            or window['endpoint'] != 'fulfilled_not_reopened' or not _time(cutoff)
            or records['records_version'] != 'aau-pilot-records/1.0' or records['window_sha256'] != window_sha256
            or type(days) is not int or not 1 <= days <= 3650):
        raise ValueError('pilot_window_scope_mismatch')
    people = pilot_flow._index(plan['assignments'], ('assigned',))
    starts = pilot_flow._index(window['starts'], ('start_s',))
    history = pilot_flow._index(records['records'], ('received', 'coverage', 'through_s', 'available_s', 'events'))
    if (not 2 <= len(people) <= 500 or starts.keys() != people.keys() or history.keys() - people.keys()
            or any(not isinstance(row['events'], list) for row in history.values())
            or sum(len(row['events']) for row in history.values()) > 3000):
        raise ValueError('invalid_window_census')
    rows, observations = [], []
    for index, (unit, assignment) in enumerate(people.items(), 1):
        start = starts[unit]['start_s']
        if not _time(start):
            raise ValueError('invalid_window_start')
        due = start + days * DAY
        result = classify(start, due, cutoff, history.get(unit))
        rows.append({'plan_row': index, 'assigned': assignment['assigned'], 'due_s': due, **result})
        # Preserve a missing source row as an omission, not a new reported observation.
        if unit in history:
            observations.append({'unit_id': unit, 'received': result['received'], 'outcome': result['outcome']})
    ledger = rendered({'ledger_version': 'aau-pilot-ledger/1.0', 'plan_sha256': plan_sha256,
                       'outcome_definition_sha256': plan['outcome_definition_sha256'], 'follow_up_days': days,
                       'observations': observations})
    return ledger, rows, cutoff


def _render(report):
    reasons = table('Why outcomes were assigned or left missing', ['Reason', 'Units'],
                    [(reason.replace('_', ' '), n) for reason, n in report['reason_counts'].items()])
    outcomes = table('Follow-up in original plan order',
                     ['Plan row', 'Assigned', 'Received', 'Due (seconds)', 'Endpoint', 'Reason'],
                     [(row['plan_row'], row['assigned'], row['received'], row['due_s'],
                       row['outcome'], row['reason'].replace('_', ' ')) for row in report['rows']])
    contrast = pilot_flow._range(report['contrast'], difference=True)
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
            f'<title>Service at the follow-up deadline</title><style>{STYLE}</style></head><body><main>'
            f'<p class="eyebrow">Original assignments · {report["follow_up_days"]}-day endpoint</p>'
            '<h1>Service at the follow-up deadline</h1>'
            f'<div class="notice"><strong>Candidate minus comparator: {contrast} percentage points.</strong>'
            f'<p>Unknown outcomes: {report["missing_outcomes"]} of {len(report["rows"])}. '
            f'Status: {report["status"].replace("_", " ")}.</p>'
            '<a href="comparison/review.html">Review the original arms and missing-outcome bounds</a></div>'
            '<nav class="report-nav" aria-label="Report sections"><a href="#reasons">Outcome reasons</a>'
            '<a href="#trace">Case timeline results</a><a href="#limits">Limits</a></nav>'
            '<section><h2 id="reasons" tabindex="-1">Outcome reasons</h2>'
            '<p>Only fulfillment still in effect at the deadline counts. An administrative closure or transfer '
            'is not fulfillment. Reopening by the deadline reverses fulfillment unless fulfilled again by then. '
            f'Only a complete window can establish either result.</p>{reasons}</section>'
            '<section><h2 id="trace" tabindex="-1">Case timeline results</h2>'
            f'<p>Information cutoff: {report["cutoff_s"]} seconds. The deadline includes its last instant. '
            'Event occurrence determines the state; availability determines what can be used. '
            f'Row numbers refer to the original plan, starting at one.</p>{outcomes}</section>'
            f'<section><h2 id="limits" tabindex="-1">Limits</h2><p>{BOUNDARY}</p></section></main></body></html>')


def _payloads(plan_raw, window_raw, records_raw, **pins):
    ledger, rows, cutoff = _derive(plan_raw, window_raw, records_raw, **pins)
    # Use the exact native comparison, including its input checks, rather than recalculate rates here.
    native, pack = pilot_flow._payloads(plan_raw, ledger, pins['plan_sha256'], digest(ledger))
    report = {'report_version': 'aau-pilot-window-report/1.0',
              'plan_sha256': pins['plan_sha256'], 'window_sha256': pins['window_sha256'],
              'records_sha256': pins['records_sha256'], 'derived_ledger_sha256': digest(ledger),
              'follow_up_days': native['follow_up_days'], 'cutoff_s': cutoff,
              'reason_counts': dict(sorted(Counter(row['reason'] for row in rows).items())),
              'rows': rows, 'missing_outcomes': native['missing_outcomes'], 'contrast': native['analysis']['contrast'],
              'flags': native['flags'], 'status': native['status'], 'exit_code': native['exit_code'],
              'approval': 'not_assessed', 'human_review_required': True, 'boundary': BOUNDARY,
              'implementation_sha256': {n: digest(Path(__file__).with_name(n).read_bytes())
                                        for n in ('pilot_window.py', 'pilot_window_analysis.py')}}
    files = {'window.json': window_raw, 'records.json': records_raw, 'report.json': rendered(report),
             'review.html': _render(report).encode(), **{'comparison/' + path: raw for path, raw in pack.items()}}
    files['manifest.json'] = rendered({'pack_version': 'aau-pilot-window-pack/1.0',
                                       'files_sha256': {key: digest(value) for key, value in sorted(files.items())}})
    if any(len(raw) > MAX_JSON_BYTES for raw in files.values()):
        raise ValueError('oversized_window_output')
    return report, files


def create_pack(plan_raw, window_raw, records_raw, directory, **pins):
    if directory.exists() or directory.is_symlink():
        raise ValueError('output_already_exists')
    report, files = _payloads(plan_raw, window_raw, records_raw, **pins)
    directory.mkdir(parents=True, exist_ok=False)
    (directory / 'comparison').mkdir()
    for name, raw in files.items():
        with (directory / name).open('xb') as stream:
            stream.write(raw)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau pilot-window', description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    demo = commands.add_parser('demo', help='generate eight synthetic follow-up timelines', allow_abbrev=False)
    create = commands.add_parser('create', help='prepare and compare assigned outcomes', allow_abbrev=False)
    verify = commands.add_parser('verify', help='rederive the whole comparison from source', allow_abbrev=False)
    for name in ('plan', 'window', 'records'):
        create.add_argument(name, type=Path)
        for command in (create, verify):
            command.add_argument(f'--{name}-sha256', action=pilot_flow._Once, required=True,
                                 help=f'independently retained exact {name} file digest')
    verify.add_argument('directory', type=Path)
    for command in (demo, create):
        command.add_argument('--out', type=Path, action=pilot_flow._Once, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'demo':
            from .pilot_window_demo import create_demo
            create_demo(args.out)
            print('Created eight synthetic examples. Start with late-completion/review.html.')
            return 0
        pins = {'plan_sha256': args.plan_sha256, 'window_sha256': args.window_sha256,
                'records_sha256': args.records_sha256}
        if args.command == 'create':
            create_pack(_read_request(args.plan), _read_request(args.window), _read_request(args.records),
                        args.out, **pins)
        report = verify_pack(args.out if args.command == 'create' else args.directory, **pins)
        print(f"{report['status']}: {report['missing_outcomes']} unknown of {len(report['rows'])} assigned. "
              'Recorded endpoint only, not proof of delivery.')
        return report['exit_code']
    except (ValueError, OSError, TypeError, KeyError, OverflowError, RecursionError):
        print('error: pilot_window_rejected; check the three independent pins, roster, timing, '
              'inputs and output location. Do not use unverified output.', file=sys.stderr)
        return 2


def verify_pack(directory, **pins):
    files, dirs = _capture(directory)
    sources = ('comparison/plan.json', 'window.json', 'records.json')
    if set(dirs) != {'comparison'} or not set(sources) <= files.keys():
        raise ValueError('unexpected_window_layout')
    report, expected = _payloads(*(files[name] for name in sources), **pins)
    if files != expected:
        raise ValueError('window_replay_mismatch')
    return report


if __name__ == '__main__':
    raise SystemExit(main())
