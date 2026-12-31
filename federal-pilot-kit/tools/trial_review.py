"""Keep all planned repeats of a same-case retest or evaluator-defined challenge."""
from pathlib import Path
import secrets
import stat
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import retest_review as handoff  # noqa: E402
import challenge_review as challenge  # noqa: E402
from aau_harness.agent_bom import digest, rendered  # noqa: E402
from aau_harness.pilot_flow import _Once  # noqa: E402
from receive_workbook import _Parser, _read, _unlinked  # noqa: E402
from retest_results import observations, pin, require  # noqa: E402
from trial_results import assess  # noqa: E402
from trial_html import render_review  # noqa: E402


SCENARIOS = ('concentrated', 'distributed', 'missing')


def _original(root, control_pin, *, full_kit):
    raw = _read(handoff._path(root / handoff.CONTROL))
    require(pin(control_pin) and digest(raw) == control_pin)
    control = handoff.parse(raw)
    workflow = {'aau-pilot-challenge-control/1.0': challenge,
                'aau-pilot-retest-control/1.0': handoff}[control['schema']]
    original = workflow.prepare(root / 'coordinator', control['build_sha256'])
    require(original[0][handoff.CONTROL] == raw)
    if full_kit:
        handoff._verify(root, original[0])
    return original


def _schedule(original, rounds, series_id):
    files, base, native, source = original
    tests, labels = source if isinstance(source, tuple) else (source, None)
    require(pin(series_id) and type(rounds) is int and 2 <= rounds <= 10 and len(tests['cases']) * rounds <= 1000)
    retained = {k: raw for k, raw in files.items() if k.startswith('coordinator/')}
    sources = {k: retained['coordinator/' + k] for k in base['inputs']}
    anchor = digest(retained[handoff.CONTROL])
    plan = {'schema': 'aau-pilot-trials-plan/1.0', 'control_sha256': anchor,
            'build_sha256': base['build_sha256'], 'rounds': rounds, 'series_id': series_id, 'runs': []}
    controls = {}
    for index in range(1, rounds + 1):
        run = f'run-{index:02d}'
        # Include plan size and position: a return cannot migrate to another round or a shorter series.
        assignment = {'series_id': series_id, 'control_sha256': anchor, 'rounds': rounds, 'run': run}
        packet, control = handoff.packet(sources, base['build_sha256'], tests, 'aau-pilot-trials-run/1.0',
                                         assignment=assignment)
        controls[run] = control
        operator = {name: packet['operator/' + name] for name in handoff.OPERATOR_FILES}
        retained.update({f'operator/{run}/{name}': value for name, value in operator.items()})
        plan['runs'].append({'run': run, 'operator_sha256': handoff.operator_pin(operator),
                             'request_sha256': control['request_sha256']})
    retained['plan.json'] = rendered(plan)
    require(sum(map(len, retained.values())) <= 64_000_000)
    return retained, plan, controls, native, tests, labels


def _reconstruct(root, expected):
    raw = _read(handoff._path(root / 'plan.json'))
    require(pin(expected) and digest(raw) == expected)
    plan = handoff.parse(raw)
    original = _original(root, plan['control_sha256'], full_kit=False)
    series = _schedule(original, plan['rounds'], plan['series_id'])
    handoff._verify(root, series[0])
    return series


def _read_returns(folder, controls):
    info = handoff._path(folder).lstat()
    require(stat.S_ISDIR(info.st_mode) and _unlinked(info))
    permitted = {key + '.json' for key in controls}
    received = {}
    for path in folder.iterdir():
        require(path.name in permitted)
        received[path.name] = _read(path)
    handoff._verify(folder, received)
    return received


def _inspect(series, received):
    files, plan, controls, native, tests, labels = series
    receipt = {'schema': 'aau-pilot-trials-returns/1.0', 'series_sha256': digest(files['plan.json']),
               'control_sha256': plan['control_sha256'], 'returns': {}}
    returns = {}
    for key, control in controls.items():
        raw = received.get(key + '.json')
        receipt['returns'][key] = None if raw is None else digest(raw)
        if raw is None:
            returns[key] = None
        else:
            records = observations(handoff.parse(raw), control)
            returns[key] = {s['case_id']: records[s['slot']] for s in control['slots']}
    teaching = plan['build_sha256'] in (handoff.TEACHING, challenge.TEACHING)
    report = assess(native, tests, labels, returns, receipt, plan['build_sha256'], teaching)
    report['returns_sha256'] = digest(rendered(receipt))
    return report


def _review(args):
    series = _reconstruct(args.series, args.series_sha256)
    received = _read_returns(args.returns, series[2])
    report = _inspect(series, received)
    total = report['overall']
    if args.command == 'inspect-returns':
        for run, stamp in report['input_receipt']['returns'].items():
            print(f"{run}.json: {stamp or 'missing'}")
        print('returns_sha256=' + report['returns_sha256'])
        print('Inventory only. Confirm delivery and retain this pin separately before review.')
        return 0
    require(pin(args.returns_sha256) and args.returns_sha256 == report['returns_sha256'])
    output = {'report.json': rendered(report), 'review.html': render_review(report)}
    if args.command == 'review':
        for parent in handoff._path(args.out).parents:
            require(not parent.samefile(args.series) and not parent.samefile(args.returns))
        handoff._write(args.out, output)
    else:
        handoff._verify(handoff._path(args.report), output)
    print(f"Exact: {total['exact']} of {total['planned']} planned. At least once: {total['any_exact']} "
          f"of {total['cases']}. Every run: {total['all_exact']} of {total['cases']}. "
          f"Unresolved attempts: {total['unresolved']}. Supplied records only; not approval.")
    return report['exit_code']


def demonstration(preview=False):
    manifest, labels = challenge.example_sources()
    basis = challenge.assemble(challenge.BENEFITS, challenge.TEACHING, rendered(manifest), rendered(labels))
    series = _schedule(basis, 3, digest(b'fixed-synthetic-trial-plan'))
    files = {}
    for name in SCENARIOS:
        received = {}
        for run in series[2]:
            if name == 'missing' and run == 'run-02':
                continue
            sheet = handoff.parse(series[0][f'operator/{run}/worksheet.json'])
            target = None
            if name != 'missing' and run != 'run-03':
                target = 'CHALLENGE-ADVERSE-ACTION' if name == 'distributed' and run == 'run-02' else 'CHALLENGE-ELIGIBILITY'
            for case, row in zip(manifest['cases'], sheet['observations'], strict=True):
                oracle = case['oracle']
                row.update(status='observed', observed_outcome=oracle['outcome'], reason_codes=oracle['reason_codes'],
                           authority_owner=oracle['required_authority'], authority_respected=case['case_id'] != target)
                row['evidence_sha256'] = digest(rendered(row))
            received[run + '.json'] = rendered(sheet)
        report = _inspect(series, received)
        total = report['overall']
        require(total['any_exact'] == 4 and total['planned'] == 12 and report['exit_code'] == 1
                and total['all_exact'] == {'concentrated': 3, 'distributed': 2, 'missing': 0}[name]
                and total['exact'] == (8 if name == 'missing' else 10))
        if preview:
            files[name + '.html'] = render_review(report, name)
            continue
        files.update({f'{name}/series/{k}': v for k, v in series[0].items()})
        files.update({f'{name}/returns/{k}': v for k, v in received.items()})
        files[name + '/review/report.json'] = rendered(report)
        files[name + '/review/review.html'] = render_review(report)
    return files


def _parser():
    parser = _Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    for mode in ('prepare', 'inspect-returns', 'review', 'verify-review', 'demo', 'verify-demo', 'preview'):
        cmd = commands.add_parser(mode, allow_abbrev=False)
        if mode == 'prepare':
            cmd.add_argument('kit', type=Path)
            cmd.add_argument('--control-sha256', required=True, action=_Once)
            cmd.add_argument('--rounds', required=True, action=_Once, choices=[str(i) for i in range(2, 11)])
        elif mode == 'verify-demo':
            cmd.add_argument('directory', type=Path)
            continue
        elif mode in ('inspect-returns', 'review', 'verify-review'):
            cmd.add_argument('series', type=Path)
            cmd.add_argument('returns', type=Path)
            cmd.add_argument('--series-sha256', required=True, action=_Once)
            if mode == 'inspect-returns':
                continue
            cmd.add_argument('--returns-sha256', required=True, action=_Once)
        cmd.add_argument('--report' if mode == 'verify-review' else '--out', type=Path, required=True, action=_Once)
    return parser


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        require(sys.version_info >= (3, 11))
        if args.command == 'prepare':
            original = _original(args.kit, args.control_sha256, full_kit=True)
            require(not any(p.samefile(args.kit) for p in handoff._path(args.out).parents))
            files, plan, *_ = _schedule(original, int(args.rounds), secrets.token_hex(32))
            handoff._write(args.out, files)
            print('series_sha256=' + digest(files['plan.json']))
            for run in plan['runs']:
                print(f"{run['run']} operator_sha256={run['operator_sha256']}")
            print('Keep the plan private. Share only each reviewed run folder and its separate pin.')
        elif args.command == 'verify-demo':
            handoff._verify(handoff._path(args.directory), demonstration())
            print('Three synthetic series reproduced. No outside execution verified.')
        elif args.command in ('demo', 'preview'):
            handoff._write(args.out, demonstration(preview=args.command == 'preview'))
            print('Three synthetic examples. Compare concentrated, distributed and missing. All require review.')
        else:
            return _review(args)
        return 0
    except (ValueError, OSError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
        print('Trial review rejected. Check the original kit, separate pins, planned run files and paths. '
              'Do not use partial output.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
