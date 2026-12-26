"""Reconcile two pinned SCRT inventories without equating a reported pass to a verified fix."""

import argparse
from collections import Counter
from html import escape
from pathlib import Path
import sys

from . import scrt_review
from .agent_bom import AgentBomError, MAX_JSON_BYTES, digest, rendered
from .grader_review import _document, _object
from .inspect_pack import _capture
from .intake_review import _read_request, _sha
from .report_html import STYLE, table


SIDES = ('before', 'after')
BOUNDARY = (
    'Recorded row reconciliation only. Not qualified testing, verified remediation, conformance, '
    'acceptance, or authorization to close a defect. The independently pinned crosswalk identifies '
    'two specific reports and mappings; it cannot authenticate identity, chronology, testing, '
    'deployment environment, or whether the same defect was actually retested. Test IDs can repeat. '
    'Issue numbers, row order and summary labels are not evidence of a match. A human must check '
    'original reproduction steps, environment and tools, supporting evidence, remaining barriers '
    'and related regression tests before making a decision. Both complete original packets are retained '
    'and may contain personal data or internal URLs. Keep private unless cleared for disclosure. '
    'No supplied code, browser, scanner or network request is run. Bounded capture is not atomic.'
)


def _fail(reason):
    raise AgentBomError('scrt_retest_' + reason)


def validate_plan(raw, pin):
    if not isinstance(raw, bytes) or not _sha(pin) or digest(raw) != pin:
        _fail('plan_pin_mismatch')
    plan = _document(raw)
    _object(plan, ('plan_version', *SIDES, 'matches'))
    if (plan['plan_version'] != 'aau-scrt-retest-plan/1.0' or not isinstance(plan['matches'], list)
            or len(plan['matches']) > 1000):
        _fail('plan_invalid')
    for side in SIDES:
        _object(plan[side], ('plan_sha256', 'source_sha256'))
        if not all(_sha(pin) for pin in plan[side].values()):
            _fail('control_pin_invalid')
    used = {'before_row': set(), 'after_row': set()}
    for pair in plan['matches']:
        _object(pair, used)
        for field, seen in used.items():
            index = pair[field]
            if type(index) is not int or not 0 <= index < 1000 or index in seen:
                _fail('invalid_or_reused_row')
            seen.add(index)
    return plan


def _replay(files, controls):
    if set(files) != scrt_review.FILES or digest(files['source.json']) != controls['source_sha256']:
        _fail('native_inventory_or_source_mismatch')
    report, expected = scrt_review.payloads(files['plan.json'], files['source.json'],
                                           plan_sha256=controls['plan_sha256'])
    if files != expected:
        _fail('native_replay_failed')
    return report, _document(files['plan.json'])


def _key(row):
    return row['criterion_id'], row['test_id']


def _check_context(plans, reports):
    changes = []
    for key in ('product_name', 'scope_sha256'):
        if plans['before'][key] != plans['after'][key]:
            changes.append('changed_' + key)
    if reports['before']['source_sha256'] == reports['after']['source_sha256']:
        changes.append('identical_source_bytes')
    for side, report in reports.items():
        for finding in report['findings']:
            if finding['code'] in {'product_P_Name_mismatch', 'product_P_Version_mismatch',
                                   'method_profile_mismatch', 'declared_scope_mismatch_or_missing'}:
                changes.append(side + '_' + finding['code'])
    return changes


def _status(before, after, tests, context_changed):
    if before is None:
        return 'unmapped_after'
    if after is None:
        return 'unmapped_before'
    if context_changed:
        return 'context_not_comparable'
    key = _key(before)
    if key != _key(after) or not before['planned'] or not after['planned']:
        return 'test_not_comparable'
    if (before['condition_sha256'] != after['condition_sha256']
            or any(tests[side][key]['condition_sha256'] != before['condition_sha256'] for side in SIDES)):
        return 'condition_not_comparable'
    if tests['before'][key] != tests['after'][key]:
        return 'requirements_changed'
    old, new = before['outcome'], after['outcome']
    if old == 'reported_fail':
        return 'recorded_retest_pass' if new == 'reported_pass' else 'failure_unresolved'
    if old == 'reported_pass':
        if new == 'reported_fail':
            return 'recorded_regression'
        return 'control_pass_retained' if new == 'reported_pass' else 'control_pass_lost'
    if old == new == 'reported_not_applicable' and tests['before'][key]['allow_not_applicable']:
        return 'unchanged_not_applicable'
    return 'baseline_or_followup_uncertain'


def _reconcile(plan, reports, plans):
    before, after = (reports[side]['records'] for side in SIDES)
    matches = {m['before_row']: m['after_row'] for m in plan['matches']}
    if any(i >= len(before) or j >= len(after) for i, j in matches.items()):
        _fail('mapped_row_not_in_source')
    tests = {side: {_key(test): test for test in plans[side]['tests']} for side in SIDES}
    context = _check_context(plans, reports)
    paired = set(matches.values())
    pairs = [(row, after[matches[i]] if i in matches else None) for i, row in enumerate(before)]
    pairs.extend((None, row) for j, row in enumerate(after) if j not in paired)
    rows = [{'before_row': old['source_row'] if old else None, 'after_row': new['source_row'] if new else None,
             'before_outcome': old['outcome'] if old else None, 'after_outcome': new['outcome'] if new else None,
             'status': _status(old, new, tests, bool(context))} for old, new in pairs]
    tally = Counter(row['status'] for row in rows)
    failures = reports['before']['record_counts']['reported_fail']
    counts = {'baseline_failures': failures, 'recorded_retest_passes': tally['recorded_retest_pass'],
              'unresolved_failures': failures - tally['recorded_retest_pass'],
              'regressions': tally['recorded_regression'], 'unmapped_before': tally['unmapped_before'],
              'unmapped_after': tally['unmapped_after'], 'after_failures': reports['after']['record_counts']['reported_fail']}
    findings = list(context)
    if not failures:
        findings.append('no_baseline_failure_to_retest')
    if tests['before'] != tests['after']:
        findings.append('planned_test_requirements_changed')
    if reports['before']['findings']:
        findings.append('baseline_intake_findings')
    if reports['after']['exit_code']:
        findings.append('followup_intake_requires_review')
    findings.extend(sorted(set(tally) - {'recorded_retest_pass', 'control_pass_retained', 'unchanged_not_applicable'}))
    return rows, counts, findings


def render_review(report):
    counts = report['counts']
    sections = [('rows', 'Defects and controls', table(
        'All rows, in baseline order followed by unmatched follow-up records',
        ['Pair', 'Before row', 'Before result', 'After row', 'After result', 'Comparison'],
        [(i, row['before_row'], row['before_outcome'], row['after_row'], row['after_outcome'], row['status'])
         for i, row in enumerate(report['rows'], 1)], missing_text='Unmapped')),
        ('findings', 'Review flags', table('Reasons to inspect retained evidence', ['Number', 'Reason'],
                                          list(enumerate(report['findings'], 1)))),
        ('intake', 'Source checks', table('Diagnostics retained in the two native packets',
                                        ['Packet', 'Recorded failures', 'Other findings', 'Native exit'],
                                        [(name, report[name]['record_counts']['reported_fail'],
                                          report[name]['finding_count'], report[name]['exit_code']) for name in SIDES]))]
    nav = ''.join(f'<a href="#{key}">{title}</a>' for key, title, _ in sections)
    body = ''.join(f'<section><h2 id="{key}" tabindex="-1">{title}</h2>{content}</section>'
                   for key, title, content in sections)
    outcome = 'Review required' if report['exit_code'] else 'No gaps found in the recorded retest'
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f'<title>SCRT retest review</title><style>{STYLE}</style></head><body><main><h1>SCRT retest review</h1>'
            f'<p><strong>{outcome}.</strong> Remediation and conformance are not assessed.</p>'
            f'<p>Of {counts["baseline_failures"]} earlier failures, {counts["recorded_retest_passes"]} have a '
            f'comparable recorded pass and {counts["unresolved_failures"]} remain unresolved. '
            f'Follow-up failures: {counts["after_failures"]}, including {counts["regressions"]} matched regressions.</p>'
            '<p>Row numbers start at zero in each original Criteria list. See before/review.html and after/review.html '
            'for native checks. A reported pass is not permission to close a defect.</p>'
            f'<nav class="report-nav" aria-label="Report sections">{nav}</nav>'
            f'<details><summary>Scope and handling restrictions</summary><p>{escape(BOUNDARY)}</p></details>{body}'
            '</main></body></html>')


def _payloads(raw, packets, pin):
    plan = validate_plan(raw, pin)
    reports, plans = {}, {}
    for side in SIDES:
        reports[side], plans[side] = _replay(packets[side], plan[side])
    rows, counts, findings = _reconcile(plan, reports, plans)
    report = {'report_version': 'aau-scrt-retest/1.0', 'plan_sha256': pin,
              'status': 'review_required' if findings else 'no_retest_gaps', 'exit_code': int(bool(findings)),
              'conformance_decision': 'not_assessed', 'remediation_decision': 'not_assessed',
              'human_review_required': True, 'counts': counts, 'rows': rows, 'findings': findings,
              'implementation_sha256': digest(Path(__file__).read_bytes()), 'boundary': BOUNDARY}
    for side in SIDES:
        native = reports[side]
        report[side] = {**plan[side], 'record_counts': native['record_counts'], 'exit_code': native['exit_code'],
                        'finding_count': len(native['findings']), 'report_sha256': digest(packets[side]['report.json'])}
    files = {'plan.json': raw, 'report.json': rendered(report), 'review.html': render_review(report).encode(),
             **{f'{side}/{name}': data for side in SIDES for name, data in packets[side].items()}}
    files['manifest.json'] = rendered({'pack_version': 'aau-scrt-retest-pack/1.0',
                                      'files_sha256': {n: digest(b) for n, b in sorted(files.items())}})
    if any(len(data) > MAX_JSON_BYTES for data in files.values()):
        _fail('output_exceeds_limit')
    return report, files


def create_pack(plan_raw, before, after, directory, *, plan_sha256):
    if directory.exists() or directory.is_symlink():
        _fail('output_already_exists')
    validate_plan(plan_raw, plan_sha256)
    packets = {}
    for side, path in zip(SIDES, (before, after)):
        if directory.resolve().is_relative_to(path.resolve()):
            _fail('output_inside_native_packet')
        packets[side], dirs = _capture(path)
        if dirs:
            _fail('unexpected_native_directory')
    report, files = _payloads(plan_raw, packets, plan_sha256)
    directory.mkdir(parents=True, exist_ok=False)
    for side in SIDES:
        (directory / side).mkdir()
    for name, content in files.items():
        with (directory / name).open('xb') as stream:
            stream.write(content)
    return report


def verify_pack(directory, *, plan_sha256):
    files, dirs = _capture(directory)
    if set(dirs) != set(SIDES) or 'plan.json' not in files:
        _fail('packet_inventory_invalid')
    packets = {side: {name.removeprefix(side + '/'): data for name, data in files.items()
                      if name.startswith(side + '/')} for side in SIDES}
    report, expected = _payloads(files['plan.json'], packets, plan_sha256)
    if files != expected:
        _fail('packet_does_not_recompute')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau scrt-retest', description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('create', help='reconcile two complete SCRT packets with a pinned row map')
    create.add_argument('plan', type=Path)
    create.add_argument('before', type=Path)
    create.add_argument('after', type=Path)
    create.add_argument('--out', type=Path, required=True)
    verify = commands.add_parser('verify', help='recompute both packets and every comparison')
    verify.add_argument('directory', type=Path)
    for command in (create, verify):
        command.add_argument('--plan-sha256', required=True, help='independently retained retest-plan byte pin')
    demo = commands.add_parser('demo', help='create six synthetic retest handoffs')
    demo.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'demo':
            from .scrt_retest_demo import create_demo
            create_demo(args.out)
            print('Created synthetic retests. Start with README.txt. No human tests or verified fixes.')
            return 0
        if args.command == 'create':
            create_pack(_read_request(args.plan), args.before, args.after, args.out, plan_sha256=args.plan_sha256)
        report = verify_pack(args.out if args.command == 'create' else args.directory, plan_sha256=args.plan_sha256)
        counts = report['counts']
        print(f"{report['status']}: {counts['unresolved_failures']} unresolved baseline failures; "
              f"{counts['after_failures']} follow-up failures. Remediation and conformance not assessed.")
        return report['exit_code']
    except (ValueError, OSError, TypeError, KeyError, RecursionError, OverflowError):
        print('error: scrt_retest_input_or_replay_rejected; no verified comparison produced.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
