"""Replay a closed decision census at fixed cutoffs as recorded reviews become available."""

import argparse
from collections import Counter, defaultdict
from html import escape
from pathlib import Path
import sys

from .agent_bom import AgentBomError, MAX_JSON_BYTES, digest, rendered
from .grader_review import _id
from .inspect_pack import _capture
from .intake_review import _read_request, _sha
from .referral_review import MAX_SECONDS, _exact, _pinned, _time
from .report_html import STYLE, table


BOUNDARY = (
    'Retrospective, descriptive replay of supplied review records. Treating an overturn as an error '
    'and an upheld decision as correct is conditional on the supplied judgments and their meaning. '
    'The range allows every unknown to be either correct or erroneous; it is not a confidence interval '
    'or a population estimate. Reviews can be selective. Silence is never evidence of correctness. '
    'Neither a review nor an overturn proves actual correctness, a delivered remedy or restored rights. '
    'A single recorded clock is assumed; the completeness of decisions, historical availability, '
    'chronology, build, evidence, reviewer authority and prospective planning are not authenticated. '
    'A previously counted review can become uncertain if conflicting or reused evidence arrives. '
    'Full inputs are retained. IDs, hashes and timing can be sensitive; this is not anonymization or '
    'permission to share. No contact, monitoring service, eligibility action, model or network call '
    'occurs. This is not a compliance decision, acceptance or permission to deploy.'
)


def _fail(reason):
    raise AgentBomError('outcome_monitor_' + reason)


def _inputs(plan_raw, outcomes_raw, plan_pin, outcomes_pin):
    plan = _pinned(plan_raw, plan_pin, 'outcome_plan')
    _exact(plan, {'plan_version', 'build_sha256', 'cohort_start_s', 'cohort_end_s', 'followup_s',
                  'cutoffs_s', 'decisions'}, 'outcome_plan')
    start, end, horizon = (plan[k] for k in ('cohort_start_s', 'cohort_end_s', 'followup_s'))
    cutoffs, decisions = plan['cutoffs_s'], plan['decisions']
    if (plan['plan_version'] != 'aau-outcome-plan/1.0' or not _sha(plan['build_sha256'])
            or not all(_time(t) for t in (start, end, horizon)) or start >= end or not horizon
            or not isinstance(cutoffs, list) or not 1 <= len(cutoffs) <= 10
            or not all(_time(t) and t >= end for t in cutoffs) or sorted(set(cutoffs)) != cutoffs
            or not isinstance(decisions, list) or not 1 <= len(decisions) <= 500):
        _fail('invalid_plan')
    identities, fingerprints = set(), set()
    for row in decisions:
        _exact(row, {'decision_id', 'decision_sha256', 'decided_s'}, 'outcome_decision')
        identity, pin, when = row['decision_id'], row['decision_sha256'], row['decided_s']
        if (not _id(identity) or identity in identities or not _sha(pin) or pin in fingerprints
                or not _time(when) or not start <= when < end or when + horizon > MAX_SECONDS):
            _fail('invalid_or_duplicate_decision')
        identities.add(identity)
        fingerprints.add(pin)
    data = _pinned(outcomes_raw, outcomes_pin, 'outcome_ledger')
    _exact(data, {'format_version', 'events'}, 'outcome_ledger')
    events = data['events']
    if data['format_version'] != 'aau-outcomes/1.0' or not isinstance(events, list) or len(events) > 3000:
        _fail('invalid_ledger')
    for event in events:
        _exact(event, {'decision_id', 'decision_sha256', 'evidence_sha256', 'occurred_s', 'available_s',
                       'outcome'}, 'outcome_event')
        if (not _id(event['decision_id']) or not _sha(event['decision_sha256']) or not _sha(event['evidence_sha256'])
                or event['outcome'] not in ('upheld', 'overturned')
                or not _time(event['occurred_s']) or not _time(event['available_s'])
                or event['occurred_s'] > event['available_s']):
            _fail('invalid_event')
    return plan, events


def _checkpoint(plan, events, cutoff):
    # Filter FIRST, including for collision detection. Later evidence cannot disqualify a
    # review at a prior cutoff, and an early occurrence is not an early available result.
    visible = [event for event in events if event['available_s'] <= cutoff]
    reuse = Counter(event['evidence_sha256'] for event in visible)
    by_id = defaultdict(list)
    for event in visible:
        by_id[event['decision_id']].append(event)
    rows = []
    for ordinal, decision in enumerate(plan['decisions'], 1):
        due = decision['decided_s'] + plan['followup_s']
        records = by_id.pop(decision['decision_id'], [])
        flags = []
        if len(records) > 1:
            flags.append('conflicting' if len({r['outcome'] for r in records}) > 1 else 'repeated')
        if any(r['decision_sha256'] != decision['decision_sha256'] for r in records):
            flags.append('wrong_decision')
        if any(r['occurred_s'] < decision['decided_s'] for r in records):
            flags.append('predates_decision')
        if any(reuse[r['evidence_sha256']] > 1 for r in records):
            flags.append('reused_evidence')
        accepted = bool(records) and not flags
        status = records[0]['outcome'] if accepted else ('overdue' if cutoff >= due else 'pending')
        rows.append({'ordinal': ordinal, 'status': status, 'flags': flags,
                     'late': accepted and records[0]['available_s'] > due})
    counts = Counter(row['status'] for row in rows)
    late = sum(row['late'] for row in rows)
    unlinked = sum(len(records) for records in by_id.values())
    reviewed = counts['upheld'] + counts['overturned']
    unknown = len(rows) - reviewed
    errors = counts['overturned']
    return {'cutoff_s': cutoff, 'reviewed': reviewed, 'upheld': counts['upheld'], 'overturned': errors,
            'unknown': unknown, 'overdue': counts['overdue'], 'pending': counts['pending'], 'late': late,
            'unlinked_events': unlinked, 'available_events': len(visible),
            'observed_error_fraction': {'numerator': errors, 'denominator': reviewed,
                                        'value': errors / reviewed if reviewed else None},
            'error_count_bounds': {'lower': errors, 'upper': errors + unknown, 'denominator': len(rows)},
            'exit_code': int(bool(unknown or errors or late or unlinked)), 'rows': rows}


def _fraction(check):
    fraction = check['observed_error_fraction']
    return f"{fraction['numerator']} / {fraction['denominator']}" if fraction['denominator'] else 'Undefined (0 reviewed)'


def _bounds_label(check):
    bounds = check['error_count_bounds']
    lo, hi = bounds['lower'], bounds['upper']
    count = str(lo) if lo == hi else f'{lo} to {hi}'
    return f"{count} of {bounds['denominator']}"


def render_review(report):
    checkpoints = report['checkpoints']
    latest = checkpoints[-1]
    cohort = report['decision_count']
    flagged = sum(c['exit_code'] for c in checkpoints)
    meaning = ('The lower end assumes every unknown was correct. The upper end assumes every unknown '
               'was wrong. This is not a confidence interval.' if latest['unknown'] else
               'No unknown outcomes remain at this cutoff. The count treats each recorded overturn as an error.')

    def cell(row):
        return '; '.join([row['status'], *row['flags'], *(['late'] if row['late'] else [])])

    evidence = table('As known at each cutoff, not as known today',
                     ['Cutoff (s)', 'Overturned / reviewed', 'Possible errors in cohort', 'Unknown',
                      'Pending', 'Overdue', 'Late reviews', 'Unlinked events'],
                     [(c['cutoff_s'], _fraction(c),
                       _bounds_label(c),
                       c['unknown'], c['pending'], c['overdue'], c['late'], c['unlinked_events']) for c in checkpoints])
    trace = table('All planned decisions in original order',
                  ['Decision row', *(f"At {c['cutoff_s']} s" for c in checkpoints)],
                  [(i + 1, *(cell(c['rows'][i]) for c in checkpoints)) for i in range(cohort)])
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f'<title>Delayed outcome review</title><style>{STYLE}</style></head><body><main>'
            '<h1>Delayed outcome review</h1>'
            f'<p><strong>Latest cutoff: {latest["cutoff_s"]} seconds.</strong> '
            f'{latest["reviewed"]} of {cohort} decisions have a usable recorded review. '
            f'{latest["overturned"]} overturned; {latest["unknown"]} still unknown.</p>'
            f'<p>Possible errors in the cohort: <strong>{_bounds_label(latest)}</strong>. {meaning}</p>'
            f'<p>Checkpoints with flags: <strong>{flagged} of {len(checkpoints)}</strong>. '
            'An unknown outcome, overturn, late review or unlinked event counts even at an earlier cutoff.</p>'
            '<nav class="report-nav" aria-label="Report sections"><a href="#cutoffs">Cutoff history</a>'
            '<a href="#decisions">Decision history</a></nav>'
            f'<details><summary>Interpretation and handling limits</summary><p>{escape(BOUNDARY)}</p></details>'
            f'<section><h2 id="cutoffs" tabindex="-1">Cutoff history</h2>{evidence}</section>'
            '<section><h2 id="decisions" tabindex="-1">Decision history</h2>'
            '<p>Row numbers start at 1 in the pinned decision list. Late means the result became available '
            'after its follow-up deadline. Repeated, conflicting or incorrectly bound evidence leaves the row '
            f'unknown, even when a previous checkpoint had a usable review.</p>{trace}</section></main></body></html>')


def _payloads(plan_raw, outcomes_raw, *, plan_sha256, outcomes_sha256):
    plan, events = _inputs(plan_raw, outcomes_raw, plan_sha256, outcomes_sha256)
    checkpoints = [_checkpoint(plan, events, cutoff) for cutoff in plan['cutoffs_s']]
    flagged = any(c['exit_code'] for c in checkpoints)
    report = {'report_version': 'aau-outcome-monitor/1.0', 'plan_sha256': plan_sha256,
              'outcomes_sha256': outcomes_sha256, 'decision_count': len(plan['decisions']),
              'checkpoints': checkpoints, 'status': 'review_required' if flagged else 'no_recorded_tripwires',
              'exit_code': int(flagged), 'actual_correctness': 'not_assessed', 'approval': 'not_assessed',
              'human_review_required': True, 'boundary': BOUNDARY,
              'implementation_sha256': {n: digest(Path(__file__).with_name(n).read_bytes()) for n in (
                  'outcome_monitor.py', 'referral_review.py', 'grader_review.py', 'agent_bom.py', 'intake_review.py')}}
    files = {'plan.json': plan_raw, 'outcomes.json': outcomes_raw, 'report.json': rendered(report),
             'review.html': render_review(report).encode()}
    files['manifest.json'] = rendered({'pack_version': 'aau-outcome-monitor-pack/1.0',
                                      'files_sha256': {n: digest(b) for n, b in sorted(files.items())}})
    if any(len(data) > MAX_JSON_BYTES for data in files.values()):
        _fail('output_exceeds_limit')
    return report, files


def create_pack(plan_raw, outcomes_raw, directory, *, plan_sha256, outcomes_sha256):
    if directory.exists() or directory.is_symlink():
        _fail('output_already_exists')
    report, files = _payloads(plan_raw, outcomes_raw, plan_sha256=plan_sha256, outcomes_sha256=outcomes_sha256)
    directory.mkdir(parents=True, exist_ok=False)
    for name, data in files.items():
        with (directory / name).open('xb') as stream:
            stream.write(data)
    return report


def verify_pack(directory, *, plan_sha256, outcomes_sha256):
    files, dirs = _capture(directory)
    if dirs or not {'plan.json', 'outcomes.json'} <= files.keys():
        _fail('invalid_packet')
    report, expected = _payloads(files['plan.json'], files['outcomes.json'],
                                 plan_sha256=plan_sha256, outcomes_sha256=outcomes_sha256)
    if files != expected:
        _fail('packet_does_not_recompute')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau outcome-monitor', description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('create', help='reconstruct a cohort from separately pinned plan and review records')
    create.add_argument('plan', type=Path)
    create.add_argument('outcomes', type=Path)
    create.add_argument('--out', type=Path, required=True)
    verify = commands.add_parser('verify', help='recompute the complete history, including adverse checkpoints')
    verify.add_argument('directory', type=Path)
    for command in (create, verify):
        command.add_argument('--plan-sha256', required=True, help='independent prospective cohort plan pin')
        command.add_argument('--outcomes-sha256', required=True, help='independent retrospective ledger pin')
    demo = commands.add_parser('demo', help='create seven fixed synthetic cohorts')
    demo.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'demo':
            from .outcome_demo import create_demo
            create_demo(args.out)
            print('Created seven constructed outcome histories. Start with README.txt. No actual users monitored.')
            return 0
        pins = {'plan_sha256': args.plan_sha256, 'outcomes_sha256': args.outcomes_sha256}
        if args.command == 'create':
            create_pack(_read_request(args.plan), _read_request(args.outcomes), args.out, **pins)
        report = verify_pack(args.out if args.command == 'create' else args.directory, **pins)
        latest = report['checkpoints'][-1]
        print(f"{report['status']}: at latest cutoff, overturned / reviewed: {_fraction(latest)}; "
              f"conditional errors: {_bounds_label(latest)}. "
              "Actual correctness not assessed.")
        return report['exit_code']
    except (ValueError, OSError, TypeError, KeyError, RecursionError, OverflowError):
        print('error: outcome_monitor_rejected; no verified outcome history produced.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
