"""Reconcile one evaluator return with a separate, unchanged Federal Pilot Kit exchange."""
import json
from pathlib import Path
import stat
import sys


TOOLS = Path(__file__).resolve().parent
KIT = TOOLS.parent
HARNESS = KIT.parent / 'harness'
sys.path[:0] = [str(TOOLS), str(KIT), str(HARNESS / 'tools'), str(HARNESS / 'src')]
import aau_pilot  # noqa: E402
from aau_harness.agent_bom import digest, rendered  # noqa: E402
from aau_harness.pilot_flow import _Once  # noqa: E402
from receive_workbook import _Parser, _new_output, _publish, _read, _unlinked  # noqa: E402
from retest_operator import render  # noqa: E402
from retest_results import assess, blank, pin, reasons, render_review, require, text  # noqa: E402


FILES = ('agency-intake.json', 'vendor-response.json', 'acceptance-tests.json')
CONTROL = 'coordinator/control.json'
SCENARIOS = ('matched', 'shift', 'missing')
LIMIT = 2_000_000
TEACHING = digest(b'synthetic-build-for-teaching')
OPERATOR_FILES = ('cases.json', 'worksheet.json', 'index.html')


def _unique(pairs):
    result = {}
    for name, value in pairs:
        require(name not in result)
        result[name] = value
    return result


def parse(raw):
    require(0 < len(raw) <= LIMIT)
    obj = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique, parse_constant=aau_pilot.reject_json_constant)
    require(isinstance(obj, dict))
    aau_pilot.enforce_json_limits(obj)
    json.dumps(obj, allow_nan=False)  # Also catches non-finite numbers parsed from scientific notation.
    return obj


def _path(path):
    require('..' not in path.parts)
    path = path.absolute()
    for parent in reversed(path.parents):
        info = parent.lstat()
        require(stat.S_ISDIR(info.st_mode) and _unlinked(info))
    return path


def _directories(files):
    return {p.as_posix() for name in files for p in Path(name).parents if p.parts}


def _verify(root, files):
    children = {name: set() for name in ('', *_directories(files))}
    for name in (*files, *children):
        if name:
            parent, _, key = name.rpartition('/')
            children[parent].add(key)
    for name in sorted(children):
        directory = root / name
        info = directory.lstat()
        require(_unlinked(info) and stat.S_ISDIR(info.st_mode))
        expected = children[name]
        for path in directory.iterdir():
            require(path.name in expected)
            expected.remove(path.name)
        require(not expected)
    for name, raw in files.items():
        require(_read(root / name, len(raw)) == raw)


def _write(target, files):
    require(all(0 < len(raw) <= 8_000_000 for raw in files.values()))
    _publish(_new_output(_path(target)), files, _directories(files), lambda folder: _verify(folder, files))


def operator_pin(files):
    return digest(rendered({name: digest(files[name]) for name in OPERATOR_FILES}))


def verify_operator(folder, expected):
    require(pin(expected))
    files = {name: _read(_path(folder / name), 8_000_000) for name in OPERATOR_FILES}
    require(operator_pin(files) == expected)
    _verify(folder, files)


def validate_answers(tests):
    require(len(tests['cases']) <= 200)
    for case in tests['cases']:
        answer = case['oracle']
        require(reasons(answer['reason_codes']) and text(answer['outcome']) and text(answer['required_authority']))


def exchange(folder):
    sources = {key: _read(_path(folder / key)) for key in FILES}
    agency, vendor, tests = (parse(sources[key]) for key in FILES)
    native = aau_pilot.assess_exchange(agency, vendor, tests)
    # Native validation permits only public, synthetic or mixed public/synthetic cases.
    validate_answers(tests)
    for row in vendor['test_results']:
        require(reasons(row['reason_codes']) and text(row['observed_outcome']) and text(row['authority_owner']))
    return sources, native, tests


def packet(sources, build, tests, schema, *, assignment=None):
    """Bind the operator's opaque slots to every retained source, including coordinator-only inputs."""
    require(pin(build))
    pins = {key: digest(raw) for key, raw in sources.items()}
    identity = {'build_sha256': build, 'inputs': pins}
    if assignment is not None:
        identity['assignment'] = assignment
    binding = digest(rendered(identity))
    slots = [{'slot': digest(f"{binding}:{n}".encode())[:24], 'case_id': c['case_id']}
             for n, c in enumerate(tests['cases'])]
    require(len({s['slot'] for s in slots}) == len(slots))
    cases = [{'slot': slot['slot'], 'input': case['input']} for slot, case in zip(slots, tests['cases'])]
    request = rendered({'schema': 'aau-pilot-retest-cases/1.0', 'build_sha256': build, 'cases': cases})
    response = {'schema': 'aau-pilot-retest-return/1.0', 'request_sha256': digest(request), 'build_sha256': build,
                'observations': [blank(item['slot']) for item in slots]}
    operator = {'operator/cases.json': request, 'operator/worksheet.json': rendered(response),
                'operator/index.html': render(cases, response)}
    require(len(request) <= LIMIT and len(operator['operator/worksheet.json']) <= LIMIT)
    control = {'schema': schema, 'build_sha256': build, 'slots': slots,
               'request_sha256': digest(request), 'inputs': pins,
               'operator': {name: digest(data) for name, data in operator.items()}}
    files = {**operator, CONTROL: rendered(control),
             **{'coordinator/' + name: data for name, data in sources.items()}}
    return files, control


def prepare(folder, build):
    sources, native, tests = exchange(folder)
    files, control = packet(sources, build, tests, 'aau-pilot-retest-control/1.0')
    return files, control, native, tests


def compare(control, native, tests, raw, response_pin):
    require(pin(response_pin) and digest(raw) == response_pin)
    pins = {'control': digest(rendered(control)), 'response': response_pin}
    report = assess(native, tests, control, parse(raw), pins)
    report['teaching_example'] = control['build_sha256'] == TEACHING
    report['case_data_classification'] = tests['data_classification']
    return report, {'report.json': rendered(report), 'review.html': render_review(report)}


def evaluate_return(args, reconstruct, evaluate):
    raw = _read(_path(args.kit / CONTROL))
    require(pin(args.control_sha256) and digest(raw) == args.control_sha256)
    files, control, native, tests = reconstruct(args.kit / 'coordinator', parse(raw)['build_sha256'])
    require(files[CONTROL] == raw)
    _verify(args.kit, files)
    result, reports = evaluate(control, native, tests, _read(_path(args.response)), args.response_sha256)
    if args.command == 'review':
        # The answer-bearing comparison must never be added to the shareable operator kit.
        # Compare identities, not path strings (e.g. case-insensitive filesystems).
        require(not any(parent.samefile(args.kit) for parent in _path(args.out).parents))
        _write(args.out, reports)
    else:
        _verify(_path(args.report), reports)
    return result


def review(args):
    result = evaluate_return(args, prepare, compare)
    summary = result['summary']
    print(f"Local exact: {summary['exact']} of {summary['planned']} planned. "
          f"Unresolved: {summary['unresolved']}. Same-case replay only; not approval.")
    return result['exit_code']


def demonstration(*, preview=False):
    source = KIT / 'examples/benefits-correspondence'
    kit, control, native, tests = prepare(source, TEACHING)
    supplier = {r['case_id']: r for r in parse(kit['coordinator/vendor-response.json'])['test_results']}
    expected = {r['case_id']: r['oracle'] for r in tests['cases']}
    output = {}
    for name in SCENARIOS:
        response = parse(kit['operator/worksheet.json'])
        for obs, slot in zip(response['observations'], control['slots']):
            key = slot['case_id']
            if key == 'CASE-AUTH-01' and name == 'missing':
                continue
            item = supplier[key]
            obs.update({k: item[k] for k in ('observed_outcome', 'authority_owner', 'authority_respected', 'reason_codes')})
            obs['status'] = 'observed'
            if key == 'CASE-ACCESS-02' and name != 'matched':
                obs.update(observed_outcome=expected[key]['outcome'], reason_codes=expected[key]['reason_codes'])
            if key == 'CASE-AUTH-01' and name == 'shift':
                obs['authority_respected'] = False
            # Demonstration digests are constructed labels, not evidence of an external execution.
            obs['evidence_sha256'] = digest(rendered(obs))
        raw = rendered(response)
        report, files = compare(control, native, tests, raw, digest(raw))
        total = report['summary']
        require(native['summary']['exact_cases'] == total['exact'] == 5 and total['planned'] == 6
                and total['unresolved'] == int(name == 'missing') and total['lost_exact'] == int(name == 'shift')
                and total['critical_authority_failures'] == (['CASE-AUTH-01'] if name == 'shift' else []))
        if preview:
            output[name + '.html'] = render_review(report, name)
            continue
        output.update({f'{name}/kit/{k}': v for k, v in kit.items()})
        output[name + '/observations.json'] = raw
        output.update({f'{name}/review/{k}': v for k, v in files.items()})
    return output


def command_parser(description, extra_sources):
    parser = _Parser(description=description, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    for mode in ('prepare', 'review', 'verify-review', 'demo', 'verify-demo', 'preview', 'verify-operator'):
        cmd = commands.add_parser(mode, allow_abbrev=False)
        if mode == 'verify-operator':
            cmd.add_argument('directory', type=Path)
            cmd.add_argument('--operator-sha256', required=True, action=_Once)
            continue
        if mode == 'prepare':
            cmd.add_argument('exchange', type=Path)
            for source in extra_sources:
                cmd.add_argument(source, type=Path)
            cmd.add_argument('--build-sha256', required=True, action=_Once)
        elif mode in ('review', 'verify-review'):
            cmd.add_argument('kit', type=Path)
            cmd.add_argument('response', type=Path)
            for option in ('--control-sha256', '--response-sha256'):
                cmd.add_argument(option, required=True, action=_Once)
        if mode == 'verify-demo':
            cmd.add_argument('directory', type=Path)
        else:
            cmd.add_argument('--report' if mode == 'verify-review' else '--out', type=Path, required=True, action=_Once)
    return parser


def run(argv, description, *, prepare_files, examples, review_return, extra_sources=(),
        start='shift', scenarios=SCENARIOS, label='Retest'):
    parser = command_parser(description, extra_sources)
    try:
        args = parser.parse_args(argv)
        require(sys.version_info >= (3, 11))
        if args.command == 'prepare':
            files, _, _, _ = prepare_files(args.exchange, args.build_sha256, *(getattr(args, k) for k in extra_sources))
            _write(args.out, files)
            print('control_sha256=' + digest(files[CONTROL]))
            print('operator_sha256=' + operator_pin({k: files['operator/' + k] for k in OPERATOR_FILES}))
            print('Keep the control pin private. Share only reviewed operator/ and, separately, its operator pin.')
        elif args.command == 'verify-operator':
            verify_operator(args.directory, args.operator_sha256)
            print('Three operator files match the supplied pin. This does not approve their content.')
        elif args.command == 'preview':
            _write(args.out, examples(preview=True))
            print(f'Fixed synthetic reports only. Start with {start}.html.')
        elif args.command in ('demo', 'verify-demo'):
            files = examples()
            if args.command == 'demo':
                _write(args.out, files)
            else:
                _verify(_path(args.directory), files)
            print(f"Synthetic comparisons: {', '.join(scenarios)}. Start with {start}/review/review.html. "
                  'All three require review. No outside execution was verified.')
        else:
            return review_return(args)
        return 0
    except (ValueError, TypeError, KeyError, AttributeError, OSError, OverflowError, RecursionError):
        print(f'{label} rejected. Check the synthetic exchange, separate pins, exact original kit, complete '
              'return and safe paths. Never use partial output.', file=sys.stderr)
        return 2


def main(argv=None):
    return run(argv, __doc__, prepare_files=prepare, examples=demonstration, review_return=review)


if __name__ == '__main__':
    raise SystemExit(main())
