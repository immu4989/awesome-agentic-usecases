"""Compare binary outcomes by original assignment, including unobserved follow-up."""

import argparse
from pathlib import Path
import re
import sys

from .agent_bom import digest, rendered
from .inspect_pack import _capture
from .intake_review import _read_request, _sha
from .pilot_flow_analysis import analyze
from .referral_review import _exact, _pinned
from .report_html import STYLE, table


BOUNDARY = (
    'Descriptive bounds for this supplied assignment list and binary endpoint only. Not a confidence '
    'interval, causal effect, randomization check, representativeness finding or deployment approval. '
    'Pins bind bytes, not the truth, timing or completeness of the original roster, received services, '
    'follow-up or adjudication. The full packet retains both supplied files. Even aggregate counts can '
    'identify small groups; review disclosure risk before sharing.'
)


def _index(rows, fields):
    if not isinstance(rows, list) or len(rows) > 10_000:
        raise ValueError('invalid_pilot_census')
    indexed = {}
    for row in rows:
        _exact(row, {'unit_id', *fields}, 'pilot_unit')
        unit = row['unit_id']
        if (not isinstance(unit, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', unit)
                or unit in indexed):
            raise ValueError('invalid_or_duplicate_pilot_unit')
        indexed[unit] = {key: row[key] for key in fields}
    return indexed


def _inputs(plan_raw, ledger_raw, plan_sha256, ledger_sha256):
    # Freeze allocation before follow-up; an independently retained second pin locks the later export.
    plan = _pinned(plan_raw, plan_sha256, 'pilot_plan')
    ledger = _pinned(ledger_raw, ledger_sha256, 'pilot_ledger')
    common = {'outcome_definition_sha256', 'follow_up_days'}
    _exact(plan, {'plan_version', 'assignments', *common}, 'pilot_plan')
    _exact(ledger, {'ledger_version', 'plan_sha256', 'observations', *common}, 'pilot_ledger')
    if (plan['plan_version'] != 'aau-pilot-plan/1.0' or ledger['ledger_version'] != 'aau-pilot-ledger/1.0'
            or not _sha(plan['outcome_definition_sha256']) or ledger['plan_sha256'] != plan_sha256
            or any(type(item['follow_up_days']) is not int for item in (plan, ledger))
            or not 1 <= plan['follow_up_days'] <= 3650
            or any(plan[key] != ledger[key] for key in common)):
        raise ValueError('pilot_scope_mismatch')
    enrolled = _index(plan['assignments'], ('assigned',))
    observations = _index(ledger['observations'], ('received', 'outcome'))
    return plan, analyze({unit: row['assigned'] for unit, row in enrolled.items()}, observations)


def _percent(value, *, difference=False):
    if value is None:
        return 'Unavailable'
    points = 100 * value['numerator'] / value['denominator']
    sign = '−' if points < 0 else '+' if difference and points > 0 else ''
    return f'{sign}{abs(points):.7g}' + ('' if difference else '%')


def _range(row, *, difference=False):
    low, high = (_percent(row[key], difference=difference) for key in ('lower', 'upper'))
    return low if row['lower'] == row['upper'] else f'{low} to {high}'


def _tipping(arms):
    """Minimum additional candidate successes for a strict lead at both comparator extremes."""
    candidate, comparator = arms['candidate'], arms['comparator']
    result = []
    for additional in sorted({0, comparator['missing']}):
        # Cross-multiply before dividing. A tie at the threshold is not a lead.
        scaled = (comparator['successes'] + additional) * candidate['assigned']
        needed = max(0, scaled // comparator['assigned'] + 1 - candidate['successes'])
        result.append({'additional_comparator_successes': additional,
                       'minimum_additional_candidate_successes': needed if needed <= candidate['missing'] else None})
    return result


def _tipping_text(report):
    arms = report['analysis']['arms']
    if not report['missing_outcomes']:
        return ''
    lines = []
    for scenario in report['strict_lead_scenarios']:
        extra = scenario['additional_comparator_successes']
        needed = scenario['minimum_additional_candidate_successes']
        condition = (f"With {extra} of {arms['comparator']['missing']} missing comparator outcomes "
                     "counted as successes" if arms['comparator']['missing'] else 'With comparator outcomes fixed')
        if needed is None:
            result = 'a strict candidate lead is impossible.'
        elif needed == 0:
            result = 'the candidate leads even with no additional successes.'
        else:
            result = (f"at least {needed} of {arms['candidate']['missing']} missing candidate outcomes "
                      "must be successes for a strict lead.")
        lines.append(f'<li>{condition}, {result}</li>')
    return ('<h3>What would it take to finish ahead?</h3><ul>' + ''.join(lines)
            + '</ul><p>These are hypothetical completions, not predictions. A tie is not a lead.</p>')


def _render(report):
    analysis = report['analysis']
    arms, contrast = analysis['arms'], analysis['contrast']
    assigned, uptake = [], []
    for name in ('candidate', 'comparator'):
        arm = arms[name]
        assigned.append((name.title(), arm['assigned'], arm['successes'], arm['failures'], arm['missing'],
                         _percent(arm['observed_rate']), _range(arm)))
        received = arm['received']
        uptake.append((name.title(), received['candidate'], received['comparator'], received['none'],
                       received['unknown'], arm['omitted_rows']))
    outcomes = table('Outcomes by original assignment',
                     ['Arm', 'Assigned', 'Successes', 'Failures', 'Missing', 'Observed only', 'All assigned'], assigned)
    routes = table('Receipt of service, kept in the original arm',
                   ['Assigned to', 'Used candidate', 'Used comparator', 'Used neither', 'Unknown', 'No row'], uptake)
    comparison = _range(contrast, difference=True)
    observed = contrast['observed_difference']
    known = ('No observed-only comparison is available because an arm has no recorded outcomes.'
             if observed is None else
             f'Among recorded outcomes only, the difference is {_percent(observed, difference=True)} percentage points.')
    status = 'Review required' if report['exit_code'] else 'No configured flags'
    reasons = '; '.join(reason.replace('_', ' ') for reason in report['flags']) or 'none'
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
            f'<title>Pilot outcomes by original assignment</title><style>{STYLE}</style></head><body><main>'
            f'<p class="eyebrow">Pilot review · {report["follow_up_days"]}-day follow-up</p>'
            '<h1>Pilot outcomes by original assignment</h1>'
            f'<div class="notice"><strong>Candidate minus comparator: {comparison} percentage points.</strong>'
            f'<p>{known} Missing outcomes: {report["missing_outcomes"]} of {report["assigned_units"]} assigned.</p>'
            f'<p><strong>{status}.</strong> Review flags: {reasons}.</p></div>'
            '<nav class="report-nav" aria-label="Report sections"><a href="#bounds">Success bounds</a>'
            '<a href="#uptake">Service uptake</a><a href="#limits">Interpretation</a></nav>'
            '<section><h2 id="bounds" tabindex="-1">Success bounds</h2>'
            '<p>Observed rates exclude unknown outcomes. All-assigned ranges count each person once. '
            'Their endpoints treat every missing outcome as failure or every missing outcome as success. '
            'For the lowest difference, pair the lowest candidate rate with the highest comparator rate; '
            f'reverse those choices for the highest difference.</p>{outcomes}'
            '<p>Percentages are rounded. The comparison uses exact fractions, available in report.json.</p>'
            f'{_tipping_text(report)}</section>'
            '<section><h2 id="uptake" tabindex="-1">Service uptake</h2>'
            '<p>Switches and nonuse do not change assignment. A person may have a known outcome even when '
            f'they did not use the service. No row means no ledger entry was supplied.</p>{routes}</section>'
            f'<section><h2 id="limits" tabindex="-1">Interpretation</h2><p>{BOUNDARY}</p></section>'
            '</main></body></html>')


def _payloads(plan_raw, ledger_raw, plan_sha256, ledger_sha256):
    plan, analysis = _inputs(plan_raw, ledger_raw, plan_sha256, ledger_sha256)
    arms = analysis['arms']
    missing = sum(row['missing'] for row in arms.values())
    flags = []
    if missing:
        flags.append('missing_outcomes')
    if arms['candidate']['received']['comparator'] or arms['comparator']['received']['candidate']:
        flags.append('service_crossover')
    if any(row['received']['none'] for row in arms.values()):
        flags.append('service_not_used')
    if any(row['received']['unknown'] or row['omitted_rows'] for row in arms.values()):
        flags.append('unknown_receipt')
    if analysis['contrast']['lower']['numerator'] <= 0:
        flags.append('positive_difference_not_established')
    report = {
        'report_version': 'aau-pilot-flow/1.0', 'plan_sha256': plan_sha256, 'ledger_sha256': ledger_sha256,
        'outcome_definition_sha256': plan['outcome_definition_sha256'], 'follow_up_days': plan['follow_up_days'],
        'assigned_units': len(plan['assignments']), 'missing_outcomes': missing, 'analysis': analysis,
        'strict_lead_scenarios': _tipping(arms),
        'flags': flags, 'exit_code': int(bool(flags)), 'status': 'review_required' if flags else 'no_configured_flags',
        'causal_effect': 'not_assessed', 'approval': 'not_assessed', 'human_review_required': True,
        'boundary': BOUNDARY, 'implementation_sha256': {
            name: digest(Path(__file__).with_name(name).read_bytes())
            for name in ('pilot_flow.py', 'pilot_flow_analysis.py')}}
    files = {'plan.json': plan_raw, 'ledger.json': ledger_raw, 'report.json': rendered(report),
             'review.html': _render(report).encode()}
    files['manifest.json'] = rendered({'pack_version': 'aau-pilot-flow-pack/1.0',
                                       'files_sha256': {key: digest(value) for key, value in sorted(files.items())}})
    return report, files


def create_pack(plan_raw, ledger_raw, directory, *, plan_sha256, ledger_sha256):
    if directory.exists() or directory.is_symlink():
        raise ValueError('output_already_exists')
    report, files = _payloads(plan_raw, ledger_raw, plan_sha256, ledger_sha256)
    directory.mkdir(parents=True, exist_ok=False)
    for name, raw in files.items():
        with (directory / name).open('xb') as stream:
            stream.write(raw)
    return report


def verify_pack(directory, *, plan_sha256, ledger_sha256):
    files, folders = _capture(directory)
    if folders or set(files) != {'plan.json', 'ledger.json', 'report.json', 'review.html', 'manifest.json'}:
        raise ValueError('invalid_pilot_layout')
    report, expected = _payloads(files['plan.json'], files['ledger.json'], plan_sha256, ledger_sha256)
    if files != expected:
        raise ValueError('pilot_packet_does_not_recompute')
    return report


class _Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            parser.error('supply each output and digest exactly once')
        setattr(namespace, self.dest, values)


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau pilot-flow', description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    demo = commands.add_parser('demo', help='build six synthetic comparisons', allow_abbrev=False)
    create = commands.add_parser('create', help='retain the assigned census and replay both files', allow_abbrev=False)
    verify = commands.add_parser('verify', help='recompute a complete local packet', allow_abbrev=False)
    create.add_argument('plan', type=Path)
    create.add_argument('ledger', type=Path)
    verify.add_argument('directory', type=Path)
    for command in (create, verify):
        command.add_argument('--plan-sha256', action=_Once, required=True, help='pre-outcome assignment plan pin')
        command.add_argument('--ledger-sha256', action=_Once, required=True, help='independent outcome export pin')
    for command in (create, demo):
        command.add_argument('--out', type=Path, action=_Once, required=True, help='new directory')
    args = parser.parse_args(argv)
    try:
        if args.command == 'demo':
            from .pilot_flow_demo import create_demo
            create_demo(args.out)
            print('Created six synthetic pilots. Open attrition/review.html first. No service was evaluated.')
            return 0
        pins = {'plan_sha256': args.plan_sha256, 'ledger_sha256': args.ledger_sha256}
        if args.command == 'create':
            create_pack(_read_request(args.plan), _read_request(args.ledger), args.out, **pins)
        report = verify_pack(args.out if args.command == 'create' else args.directory, **pins)
        print(f"{report['status']}: {report['assigned_units']} original assignments, "
              f"{report['missing_outcomes']} missing outcomes. Descriptive only; not approval.")
        return report['exit_code']
    except (ValueError, OSError, TypeError, KeyError, OverflowError, RecursionError):
        print('error: pilot_flow_rejected; check both independent pins, shared scope, '
              'unit census and file layout. Do not use unverified output.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
