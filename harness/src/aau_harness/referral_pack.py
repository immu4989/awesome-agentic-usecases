"""Create and replay a bounded, source-retaining review of recorded human follow-up."""

import argparse
from html import escape
from pathlib import Path
import sys

from .agent_bom import MAX_JSON_BYTES, digest, rendered
from .artifact_review import read_input
from .inspect_pack import InspectionError
from .referral_review import review_referrals, validate_plan
from .report_html import STYLE, table


INPUTS = ('plan.json', 'routing-plan.json', 'evaluation.json', 'events.json')
FILES = {*INPUTS, 'report.json', 'review.html', 'manifest.json'}
REPORT_STYLE = STYLE + """
.measures{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,13rem),1fr));gap:1rem}
.measures div{padding:1rem;background:white;border-top:3px solid #355c70}
.measures dt{margin:0;font-weight:500}.measures dd{font-size:1.7rem;font-weight:650}
.attention{border-left-color:#995c26}summary{cursor:pointer;font-weight:600}
@media print{.measures{display:flex;flex-wrap:wrap}details{display:block}}
"""


def _readable(code):
    return code.replace('_', ' ') if code is not None else None


def render_review(report):
    counts = report['counts']
    routing = report['routing_review']
    selected = next(item for item in routing['thresholds'] if item['threshold'] == report['threshold'])
    summary = 'Follow-up needs review' if report['exit_code'] else 'No follow-up gaps flagged'
    measures = ''.join(f'<div><dt>{label}</dt><dd>{counts[key]}</dd></div>' for key, label in (
        ('expected', 'Expected referrals'), ('completed', 'Recorded completions'),
        ('overdue', 'Overdue without completion'), ('original_joint_failures', 'Original failures, all routes')))
    states = table('Every expected referral has one state', ['State', 'Count', 'How to interpret it'], [
        ('Missing', counts['missing'], 'No matching event. Check for an omitted handoff or missing records.'),
        ('Unresolved', counts['unresolved'], 'A recorded step is not evidence that service was completed.'),
        ('Abandoned', counts['abandoned'], 'An explicit stop, not a completed service.'),
        ('Invalid', counts['invalid'], 'Resolve inconsistent events before interpreting timing.'),
        ('Completed', counts['completed'], 'A full recorded sequence, not proof of a correct outcome.')])
    dispositions = table('Recorded outcomes by scenario and repeat',
                         ['Scenario', 'Repeat', 'Deferral reason', 'State', 'Decision', 'Deadline', 'Original failure'],
                         [(row['scenario_id'], row['repeat'], _readable(row['reason']), row['state'],
                           row['decision'], _readable(row['deadline_status']), 'Yes' if row['original_joint_failure'] else 'No')
                          for row in report['rows']], missing_text='Not established')
    timing = table('Elapsed seconds from the planned start, with separate denominators',
                   ['Interval', 'Samples', 'Total seconds', 'Longest (s)'],
                   [(label, report['timing'][key]['count'], report['timing'][key]['total'],
                     report['timing'][key]['maximum']) for key, label in (
                         ('wait_s', 'Until review started'), ('completion_s', 'Until service completed'))],
                   missing_text='No samples')
    clocks = table('Timing for each expected referral, in seconds',
                   ['Scenario', 'Repeat', 'Expected at', 'Due at', 'To review', 'To completion', 'Open age at cutoff'],
                   [(row['scenario_id'], row['repeat'], row['expected_at_s'], row['deadline_s'],
                     row['wait_s'], row['completion_s'], row['unresolved_age_s']) for row in report['rows']],
                   missing_text='Not available')
    follow_up = table('Follow-up by declared group, including groups with no expected referrals',
                      ['Scope', 'Expected', 'Completed', 'Missing', 'Unresolved', 'Abandoned', 'Invalid'],
                      [(row['scope_id'], row['expected'], row['completed'], row['missing'], row['unresolved'],
                        row['abandoned'], row['invalid']) for row in report['scopes']])
    deadlines = table('Deadline flags by group',
                      ['Scope', 'Expected', 'Overdue', 'Completed late', 'Unknown deadline'],
                      [(row['scope_id'], row['expected'], row['overdue'], row['late'], row['unknown_deadline'])
                       for row in report['scopes']])
    scopes = table('Routing limits at the selected threshold, separate from follow-up',
                   ['Scope', 'Automated', 'Deferred', 'Original failures', 'Routing limits'],
                   [(row['scope_id'], row['automated_observations'], row['deferred_observations'],
                     row['recorded_joint_failures'], _readable(row['status'])) for row in selected['scopes']])
    findings = table('Findings to reconcile with the retained records', ['Item', 'Finding', 'Scenario', 'Repeat'],
                     [(index, _readable(finding['code']), finding.get('event', finding).get('scenario_id'),
                       finding.get('event', finding).get('repeat')) for index, finding in enumerate(report['findings'], 1)],
                     missing_text='See report')
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Human referral follow-up</title><style>{REPORT_STYLE}</style></head><body><main>
<p class="eyebrow">Recorded evidence · human referrals</p>
<h1>Did service follow the handoff?</h1>
<p class="notice{' attention' if report['exit_code'] else ''}"><strong>{summary}.</strong>
A recorded decision alone does not close a referral. Correctness and approval are not assessed.</p>
<dl class="measures">{measures}</dl>
<p>Threshold: {report['threshold']} · Cutoff: {report['as_of_s']} seconds · Late completions: {counts['late']}
· Unknown deadlines: {counts['unknown_deadline']} · Unmatched events: {counts['orphan_events']}</p>
<nav class="report-nav" aria-label="Review sections"><a href="#cases">Case records</a>
<a href="#time">Waiting time</a><a href="#routing">Original routing</a></nav>
<h2 id="cases" tabindex="-1">Case records</h2>{states}
<p>Groups may overlap. Do not add their counts. Deadline flags describe the same cases, not extra referrals.</p>
{follow_up}{deadlines}{findings}{dispositions}
<h2 id="time" tabindex="-1">Waiting time</h2>
<p>All valid starts count toward waiting time, including unfinished reviews. Only valid completions
count toward completion time. Neither sample represents all expected referrals by default.</p>
{timing}<details><summary>Inspect case clocks</summary>{clocks}</details>
<h2 id="routing" tabindex="-1">Original routing</h2>
<p>Corrections cannot erase earlier failures. Groups may overlap. An unverified routing limit
stays unverified even when every expected referral has a completion record.</p>{scopes}
<details><summary>Scope, evidence and limitations</summary><p>{escape(report['boundary'])}</p></details>
<p>Keep all seven files. Check <code>report.json</code> for event references and the complete routing
review. Verify the packet using an independently retained plan hash before relying on this page.</p>
</main></body></html>
"""


def _payloads(plan_raw, routing_raw, evaluation_raw, events_raw, *, plan_sha256):
    inputs = (plan_raw, routing_raw, evaluation_raw, events_raw)
    report = review_referrals(*inputs, plan_sha256=plan_sha256)
    files = dict(zip(INPUTS, inputs))
    files['report.json'] = rendered(report)
    files['review.html'] = render_review(report).encode('utf-8')
    files['manifest.json'] = rendered({'pack_version': 'aau-referral-pack/1.0',
                                      'files_sha256': {k: digest(v) for k, v in sorted(files.items())}})
    if any(len(raw) > MAX_JSON_BYTES for raw in files.values()):
        raise InspectionError('referral_pack_member_exceeds_limit')
    return report, files


def create_pack(plan_raw, routing_raw, evaluation_raw, events_raw, directory, *, plan_sha256):
    directory = Path(directory)
    if directory.exists() or directory.is_symlink():
        raise InspectionError('referral_output_already_exists')
    report, files = _payloads(plan_raw, routing_raw, evaluation_raw, events_raw, plan_sha256=plan_sha256)
    directory.mkdir(parents=True, exist_ok=False)
    for name, raw in files.items():
        with (directory / name).open('xb') as stream:
            stream.write(raw)
    return report


def _capture(directory):
    if directory.is_symlink() or not directory.is_dir() or any(p.name not in FILES for p in directory.iterdir()):
        raise InspectionError('referral_packet_inventory_invalid')
    return {name: read_input(directory / name, MAX_JSON_BYTES) for name in sorted(FILES)}


def verify_pack(directory, *, plan_sha256):
    directory = Path(directory)
    files = _capture(directory)
    report, expected = _payloads(*(files[name] for name in INPUTS), plan_sha256=plan_sha256)
    if files != expected or _capture(directory) != files:
        raise InspectionError('referral_packet_does_not_recompute')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau referral-review', description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('create', help='reconcile recorded events against the planned referrals')
    for name in ('plan', 'routing_plan', 'evaluation', 'events'):
        create.add_argument(name, type=Path)
    create.add_argument('--out', required=True, type=Path)
    verify = commands.add_parser('verify', help='recompute every packet member without executing supplied code')
    verify.add_argument('directory', type=Path)
    for command in (create, verify):
        command.add_argument('--plan-sha256', required=True, help='independently retained referral plan SHA-256')
    demo = commands.add_parser('demo', help='write fixed synthetic follow-up examples')
    demo.add_argument('--out', required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == 'demo':
            from .referral_demo import create_demo
            create_demo(args.out)
            print('Created synthetic referral examples. No service or human review was performed.')
            return 0
        if args.command == 'create':
            plan = read_input(args.plan, MAX_JSON_BYTES)
            validate_plan(plan, args.plan_sha256)
            sources = (read_input(path, MAX_JSON_BYTES) for path in (args.routing_plan, args.evaluation, args.events))
            report = create_pack(plan, *sources, args.out, plan_sha256=args.plan_sha256)
        else:
            report = verify_pack(args.directory, plan_sha256=args.plan_sha256)
        counts = report['counts']
        print(f"{report['status']}: {counts['completed']} recorded completions for {counts['expected']} "
              f"expected referrals; {counts['original_joint_failures']} original failures. Not approval.")
        return report['exit_code']
    except (ValueError, OSError, KeyError, TypeError, RecursionError, OverflowError):
        print('error: referral inputs, controls, output or replay rejected; no verified result.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
