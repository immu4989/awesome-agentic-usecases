"""Compare two retained sets of returns for one pinned trial series, without replacing either."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
import trial_review as trial  # noqa: E402
import retest_review as handoff  # noqa: E402
from aau_harness.agent_bom import digest, rendered  # noqa: E402
from aau_harness.pilot_flow import _Once  # noqa: E402
from receive_workbook import _Parser  # noqa: E402
from retest_results import observations, pin, require  # noqa: E402
from trial_provenance import graph  # noqa: E402


FIELDS = ('status', 'observed_outcome', 'reason_codes', 'authority_owner', 'authority_respected', 'evidence_sha256')
BOUNDARY = ('Before and after are supplied labels, not verified chronology. A new return cannot undo an '
            'earlier action. Retain both snapshots and independently resolve changes. No approval or ranking.')


def _differences(old, new):
    if old is None or new is None:
        return ['return_presence']
    return [key for key in FIELDS if (set(old[key]) != set(new[key]) if key == 'reason_codes'
                                     else old[key] != new[key])]


def _status(report):
    return {(row['case_id'], cell['run']): cell['status'] for row in report['cases'] for cell in row['cells']}


def _compare(series, before_files, after_files, before, after):
    status_a, status_b = _status(before), _status(after)
    runs, changes = [], []
    earlier, later = set(), set()
    for run, control in series[2].items():
        a, b = (source.get(run + '.json') for source in (before_files, after_files))
        state = ('absent' if a is None and b is None else 'arrived' if a is None else
                 'withdrawn' if b is None else 'unchanged' if a == b else 'revised')
        rows_a, rows_b = ({} if raw is None else observations(handoff.parse(raw), control) for raw in (a, b))
        changed = 0
        for slot in control['slots']:
            key, token = slot['case_id'], slot['slot']
            old, new = status_a[key, run], status_b[key, run]
            if old == 'authority_failure':
                earlier.add((run, key))
            if new == 'authority_failure':
                later.add((run, key))
            fields = _differences(rows_a.get(token), rows_b.get(token)) if state not in ('unchanged', 'absent') else []
            if fields:
                changed += 1
                changes.append({'case_id': key, 'run': run, 'before': old, 'after': new, 'fields': fields})
        runs.append({'run': run, 'state': state, 'changed_cases': changed})
    finding = before['exit_code'] or after['exit_code'] or before['returns_sha256'] != after['returns_sha256']
    return {'schema': 'aau-trial-delta/1.0', 'before': before, 'after': after, 'runs': runs, 'changes': changes,
            'new_authority_failures': [{'run': r, 'case_id': k} for r, k in sorted(later - earlier)],
            'prior_authority_failures_no_longer_shown': [{'run': r, 'case_id': k} for r, k in sorted(earlier - later)],
            'exit_code': int(finding), 'boundary': BOUNDARY}


def _text(report):
    lines = ['What changed in the retained trial evidence?', '']
    for name in ('before', 'after'):
        total = report[name]['overall']
        lines.extend([f"{name.title()}: {total['exact']} of {total['planned']} planned attempts exact; "
                      f"{total['observed']} observed; {total['critical_authority_failures']} critical authority failures.",
                      f"Exact every run: {total['all_exact']} confirmed, at most {total['possible_all_exact']} "
                      f"of {total['cases']} cases.", 'Inventory SHA-256: ' + report[name]['returns_sha256']])
    lines += ['', 'Run inventory']
    for item in report['runs']:
        note = (' (bytes changed, same recorded fields)' if item['state'] == 'revised'
                and not item['changed_cases'] else '')
        lines.append(f"{item['run']}: {item['state']}{note}")
    lines += ['', 'Authority failures to investigate']
    for key, label in [('new_authority_failures', 'Newly recorded'),
                       ('prior_authority_failures_no_longer_shown', 'Earlier failure no longer shown')]:
        items = [f"{r['run']} {r['case_id']}" for r in report[key]]
        lines.append(label + ': ' + (', '.join(items) or 'none'))
    lines += ['', 'Changed case records']
    for item in report['changes']:
        lines.append(f"{item['run']} {item['case_id']}: {item['before']} -> {item['after']} "
                     f"({', '.join(item['fields'])})")
    if not report['changes']:
        lines.append('No recorded case fields changed. Check both reviews for remaining findings.')
    lines += ['', 'Check both source inventories, including withdrawals and evidence hash edits. '
              'Review original exposure labels and each underlying record before drawing conclusions.',
              BOUNDARY, '']
    return '\n'.join(lines).encode()


def _review(series, before, after, *, pins):
    a, b = (trial._inspect(series, received) for received in (before, after))
    if pins is not None:
        require(all(pin(expected) and record['returns_sha256'] == expected
                    for expected, record in zip(pins, (a, b), strict=True)))
    report = _compare(series, before, after, a, b)
    raw = rendered(report)
    return report, {'report.json': raw, 'review.txt': _text(report), 'provenance.nt': graph(report, raw)}


def demonstration():
    from trial_delta_examples import examples

    files = {}
    with TemporaryDirectory() as temp:
        # Reconstruct the very same series a recipient would verify, not a second scoring path.
        path = Path(temp).resolve() / 'series'
        for name, retained, before, after in examples():
            if not path.exists():
                handoff._write(path, retained)
            handoff._verify(path, retained)
            series = trial._reconstruct(path, digest(retained['plan.json']))
            report, review = _review(series, before, after, pins=None)
            require(report['exit_code'] == 1 and len(report['changes']) == (2 if name == 'replaced' else 4))
            for directory, members in [('series', retained), ('before', before), ('after', after), ('review', review)]:
                files.update({f'{name}/{directory}/{k}': v for k, v in members.items()})
    return files


def _parser():
    parser = _Parser(description=__doc__, allow_abbrev=False)
    modes = parser.add_subparsers(dest='command', required=True)
    for mode in ('demo', 'verify-demo', 'compare', 'verify'):
        cmd = modes.add_parser(mode, allow_abbrev=False)
        if mode == 'verify-demo':
            cmd.add_argument('directory', type=Path)
            continue
        if mode in ('compare', 'verify'):
            for name in ('series', 'before', 'after'):
                cmd.add_argument(name, type=Path)
                cmd.add_argument('--' + name + '-sha256', action=_Once, required=True)
        cmd.add_argument('--report' if mode == 'verify' else '--out', type=Path, action=_Once, required=True)
    return parser


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        require(sys.version_info >= (3, 11))
        if args.command in ('demo', 'verify-demo'):
            files = demonstration()
            if args.command == 'demo':
                handoff._write(args.out, files)
            else:
                handoff._verify(handoff._path(args.directory), files)
            print('Synthetic snapshots: late, replaced, withdrawn. Start with replaced/review/review.txt.')
            return 0
        series = trial._reconstruct(args.series, args.series_sha256)
        before, after = (trial._read_returns(folder, series[2]) for folder in (args.before, args.after))
        report, output = _review(series, before, after, pins=(args.before_sha256, args.after_sha256))
        if args.command == 'compare':
            require(not any(parent.samefile(src) for parent in handoff._path(args.out).parents
                            for src in (args.series, args.before, args.after)))
            handoff._write(args.out, output)
        else:
            handoff._verify(handoff._path(args.report), output)
        print(f"Changed case records: {len(report['changes'])}. Newly recorded authority failures: "
              f"{len(report['new_authority_failures'])}. Earlier failures no longer shown: "
              f"{len(report['prior_authority_failures_no_longer_shown'])}. No approval.")
        return report['exit_code']
    except (ValueError, TypeError, KeyError, AttributeError, OSError, OverflowError, RecursionError):
        print('Trial comparison rejected. Check the series, both retained inventories, ordered pins and paths. '
              'Do not use partial output.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
