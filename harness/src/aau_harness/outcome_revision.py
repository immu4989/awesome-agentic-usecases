"""Compare recorded outcome histories at fixed cutoffs, replaying both complete packets."""

import argparse
from collections import Counter, defaultdict
from html import escape
from pathlib import Path
import sys

from .agent_bom import AgentBomError, MAX_JSON_BYTES, canonical, digest, rendered
from .inspect_pack import _capture
from .intake_review import _read_request, _sha
from .outcome_monitor import _bounds_label, _fraction, _payloads as monitor_payloads
from .referral_review import _exact, _json, _pinned, _time
from .report_html import STYLE, table


BOUNDARY = (
    'Recorded availability is a claim, not an authenticated timestamp. A change may be a legitimate '
    'correction or backfill; inspect both originals before drawing conclusions. Reordering entries '
    'or changing JSON formatting does not revise history. A later arrival is not visible at an '
    'earlier cutoff. Counts are snapshots, not additive across time. The complete native reviews '
    'retain every checkpoint, even beyond this comparison. Conditional error counts assume supplied '
    'judgments are meaningful and all unknowns can be right or wrong; they are not confidence '
    'intervals. These records do not establish prospective planning, authenticity, completeness, '
    'misconduct, actual accuracy, a delivered remedy or approval. The packet retains both sets of '
    'potentially sensitive data. It is not anonymized or cleared for sharing. No service is contacted.'
)
SIDES = ('before', 'after')


def _fail(reason):
    raise AgentBomError('outcome_revision_' + reason)


def _replay(files, request, side):
    if not {'plan.json', 'outcomes.json'} <= files.keys():
        _fail('incomplete_source')
    report, expected = monitor_payloads(files['plan.json'], files['outcomes.json'],
                                        plan_sha256=request['plan_sha256'],
                                        outcomes_sha256=request[side + '_sha256'])
    if files != expected:
        _fail('native_packet_does_not_recompute')
    # Parse the same captured bytes the native replay validated, not the mutable paths.
    return report, _json(files['outcomes.json'], 'outcome_ledger')['events']


def _visible(events, cutoff):
    # All six validated fields participate. Unlinked events and repeated copies count too.
    return Counter((e['decision_id'], e['decision_sha256'], e['evidence_sha256'],
                    e['outcome'], e['occurred_s'], e['available_s'])
                   for e in events if e['available_s'] <= cutoff)


def _explain(removed, added):
    if not removed and not added:
        return 'indirect'
    if not removed or not added:
        return 'added' if added else 'removed'
    # Cancel exact copies before explaining a single substitution. Never invent a
    # pairing for two or more unmatched events on either side of a decision.
    if len(removed) != 1 or len(added) != 1:
        return 'multiple entries'
    names = ('decision fingerprint', 'evidence fingerprint', 'outcome', 'occurrence time', 'availability time')
    changed = [label for label, a, b in zip(names, removed[0][1:], added[0][1:]) if a != b]
    return changed[0] if len(changed) == 1 else 'multiple fields'


def _compare(ordinals, earlier, later, original, revised):
    cutoff = earlier['cutoff_s']
    left, right = _visible(original, cutoff), _visible(revised, cutoff)
    removed, added = left - right, right - left
    edits = defaultdict(lambda: ([], []))
    for side, changes in enumerate((removed, added)):
        for event in changes.elements():
            edits[event[0]][side].append(event)
    changed = []
    for old, new in zip(earlier['rows'], later['rows']):
        ordinal = old['ordinal']
        identity = ordinals[ordinal - 1]
        affected = identity in edits
        # Reusing another row's evidence can invalidate that row without editing its event.
        if affected or old != new:
            changed.append({'ordinal': ordinal, 'direct_event_change': affected,
                            'change': _explain(*edits[identity]),
                            'before': old, 'after': new})

    def unlinked(changes):
        return sum(n for event, n in changes.items() if event[0] not in known)

    known = set(ordinals)
    return {'cutoff_s': cutoff, 'history_exit_code': int(bool(added or removed)),
            'added_events': sum(added.values()), 'removed_events': sum(removed.values()),
            'added_unlinked': unlinked(added), 'removed_unlinked': unlinked(removed),
            'changed_rows': changed, 'before': {k: v for k, v in earlier.items() if k != 'rows'},
            'after': {k: v for k, v in later.items() if k != 'rows'}}


def render_review(report):
    checks = report['checkpoints']
    flagged = sum(c['history_exit_code'] for c in checks)
    native = ['flags recorded' if report[side + '_exit_code'] else 'no recorded flags' for side in SIDES]

    def result(c):
        return f"{_fraction(c)}; {_bounds_label(c)}"

    def cell(row):
        return '; '.join([row['status'], *row['flags'], *(['late'] if row['late'] else [])])

    summary = table('Visible records at each selected cutoff',
                    ['Cutoff (s)', 'Added', 'Removed', 'Unlinked added', 'Unlinked removed', 'Affected decisions',
                     'Before: overturned / reviewed; possible errors', 'After: overturned / reviewed; possible errors'],
                    [(c['cutoff_s'], c['added_events'], c['removed_events'], c['added_unlinked'],
                      c['removed_unlinked'], len(c['changed_rows']), result(c['before']), result(c['after']))
                     for c in checks])
    events = table('Affected rows in the original decision list',
                   ['Cutoff (s) / decision row', 'Source of change', 'Before', 'After'],
                   [(f"{c['cutoff_s']} / {r['ordinal']}", r['change'].capitalize(),
                     cell(r['before']), cell(r['after'])) for c in checks for r in c['changed_rows']])
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f'<title>Outcome history comparison</title><style>{STYLE}</style></head><body><main>'
            '<h1>Outcome history comparison</h1>'
            f'<p>Through {report["through_s"]} seconds, visible records changed at <strong>{flagged} of '
            f'{len(checks)} checkpoints</strong>. Counts can stay the same while individual decisions change.</p>'
            f'<p>Full monitoring results, including later checkpoints: before — {native[0]}; after — {native[1]}. '
            'An unchanged comparison does not clear those flags.</p>'
            '<nav class="report-nav" aria-label="Report sections"><a href="#cutoffs">Cutoff comparison</a>'
            '<a href="#decisions">Decision changes</a></nav>'
            f'<details><summary>Interpretation and handling limits</summary><p>{escape(BOUNDARY)}</p></details>'
            '<section><h2 id="cutoffs" tabindex="-1">Cutoff comparison</h2>'
            '<p>Replacing a record counts as a removal and an addition. Unlinked records are included in totals. '
            f'Each row is a snapshot; do not sum across cutoffs.</p>{summary}</section>'
            '<section><h2 id="decisions" tabindex="-1">Decision changes</h2>'
            '<p>Row numbers start at 1. A field name shows what differed in a single replacement, even if the '
            'outcome did not. Multiple entries are not paired up. Indirect means another record affected this row by reusing '
            f'its evidence. Unlinked changes may affect no planned row.</p>{events}</section></main></body></html>')


def _payloads(request_raw, before, after, *, request_sha256):
    request = _pinned(request_raw, request_sha256, 'outcome_revision_request')
    _exact(request, {'request_version', 'plan_sha256', 'before_sha256', 'after_sha256', 'through_s'},
           'outcome_revision_request')
    through = request['through_s']
    if (request['request_version'] != 'aau-outcome-revision-request/1.0' or not _time(through)
            or not all(_sha(request[name + '_sha256']) for name in ('plan', *SIDES))):
        _fail('invalid_request')
    old, original = _replay(before, request, 'before')
    new, revised = _replay(after, request, 'after')
    plan = _json(before['plan.json'], 'outcome_plan')
    if before['plan.json'] != after['plan.json'] or through not in plan['cutoffs_s']:
        _fail('plan_or_cutoff_mismatch')
    ordinals = [d['decision_id'] for d in plan['decisions']]
    checks = [_compare(ordinals, a, b, original, revised)
              for a, b in zip(old['checkpoints'], new['checkpoints']) if a['cutoff_s'] <= through]
    history = int(any(c['history_exit_code'] for c in checks))
    code = history or old['exit_code'] or new['exit_code']
    report = {'report_version': 'aau-outcome-revision/1.0', 'request_sha256': request_sha256,
              'through_s': through, 'checkpoints': checks, 'decision_count': len(ordinals),
              'history_exit_code': history, 'before_exit_code': old['exit_code'], 'after_exit_code': new['exit_code'],
              'exit_code': code, 'status': 'review_required' if code else 'no_recorded_tripwires',
              'actual_correctness': 'not_assessed', 'approval': 'not_assessed', 'human_review_required': True,
              'boundary': BOUNDARY, 'implementation_sha256': digest(Path(__file__).read_bytes())}
    # Compact encoding keeps even ten snapshots of 500 affected decisions under the member limit.
    files = {'request.json': request_raw, 'report.json': canonical(report) + b'\n',
             'review.html': render_review(report).encode()}
    for side, native in zip(SIDES, (before, after)):
        files.update({f'{side}/{name}': data for name, data in native.items()})
    files['manifest.json'] = rendered({'pack_version': 'aau-outcome-revision-pack/1.0',
                                      'files_sha256': {n: digest(b) for n, b in sorted(files.items())}})
    if any(len(data) > MAX_JSON_BYTES for data in files.values()):
        _fail('output_exceeds_limit')
    return report, files


def create_pack(request_raw, before, after, directory, *, request_sha256):
    if directory.exists() or directory.is_symlink():
        _fail('output_already_exists')
    sources = []
    for source in (before, after):
        if source.resolve() in directory.resolve().parents:
            _fail('nested_output')
        files, dirs = _capture(source)
        if dirs:
            _fail('unexpected_native_directory')
        sources.append(files)
    report, payloads = _payloads(request_raw, *sources, request_sha256=request_sha256)
    directory.mkdir(parents=True, exist_ok=False)
    for side in SIDES:
        (directory / side).mkdir()
    for name, data in payloads.items():
        with (directory / name).open('xb') as stream:
            stream.write(data)
    return report


def verify_pack(directory, *, request_sha256):
    files, dirs = _capture(directory)
    if set(dirs) != set(SIDES) or 'request.json' not in files:
        _fail('invalid_layout')
    sources = [{name.split('/', 1)[1]: data for name, data in files.items() if name.startswith(side + '/')}
               for side in SIDES]
    report, expected = _payloads(files['request.json'], *sources, request_sha256=request_sha256)
    if files != expected:
        _fail('packet_does_not_recompute')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau outcome-revision', description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('create', help='compare complete before/after packets under a shared pinned plan')
    create.add_argument('request', type=Path)
    create.add_argument('before', type=Path)
    create.add_argument('after', type=Path)
    create.add_argument('--out', type=Path, required=True)
    verify = commands.add_parser('verify', help='replay both retained packets and recompute every change')
    verify.add_argument('directory', type=Path)
    for command in (create, verify):
        command.add_argument('--request-sha256', required=True, help='independent pin for both ledgers, plan and cutoff')
    demo = commands.add_parser('demo', help='construct six synthetic comparisons')
    demo.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'demo':
            from .outcome_revision_demo import create_demo
            create_demo(args.out)
            print('Created six synthetic outcome comparisons. Start with README.txt. No actual users monitored.')
            return 0
        if args.command == 'create':
            create_pack(_read_request(args.request), args.before, args.after, args.out,
                        request_sha256=args.request_sha256)
        report = verify_pack(args.out if args.command == 'create' else args.directory,
                             request_sha256=args.request_sha256)
        changed = sum(c['history_exit_code'] for c in report['checkpoints'])
        print(f"{report['status']}: visible records changed at {changed} of {len(report['checkpoints'])} "
              f"selected checkpoints. Full monitor exits: before {report['before_exit_code']}, "
              f"after {report['after_exit_code']}. Authenticity and correctness not assessed.")
        return report['exit_code']
    except (ValueError, OSError, TypeError, KeyError, RecursionError, OverflowError):
        print('error: outcome_revision_rejected; no verified comparison produced.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
