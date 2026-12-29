"""Check whether a pilot lead survives a common workload mix. Local synthetic use only."""
import argparse
from pathlib import Path
import sys


TOOLS = Path(__file__).resolve().parent
sys.path[:0] = [str(TOOLS), str(TOOLS.parent / 'src')]
from aau_harness.agent_bom import digest, rendered  # noqa: E402
from aau_harness.pilot_flow import _index, _Once, _payloads  # noqa: E402
from aau_harness.referral_review import _exact, _pinned  # noqa: E402
from pilot_strata_demo import EXAMPLES, example  # noqa: E402
from pilot_strata_html import render  # noqa: E402
from pilot_strata_math import compare  # noqa: E402
from receive_workbook import _new_output, _parents, _read, _unlinked  # noqa: E402


SOURCES = ('plan', 'ledger', 'strata')
BOUNDARY = ('Descriptive comparison at the supplied workload mix. Neither a causal estimate nor '
            'a confidence interval. Membership, timing, overlap quality, service outcomes, '
            'disclosure safety and approval require separate review. Even counts and labels can '
            'identify small groups. Keep the original inputs and trusted pins separately.')


def require(condition):
    if not condition:
        raise ValueError('invalid_strata_review')


def build(raw, pins, *, demo=None):
    # Reproduce native pilot-flow validation/flags; do not accept a derived report as a source.
    native, _ = _payloads(raw['plan'], raw['ledger'], pins['plan'], pins['ledger'])
    plan, ledger, strata = (_pinned(raw[name], pins[name], name) for name in SOURCES)
    _exact(strata, {'strata_version', 'plan_sha256', 'groups', 'membership'}, 'strata')
    require(strata['strata_version'] == 'aau-pilot-strata/1.0' and strata['plan_sha256'] == pins['plan'])
    roster = {row['unit_id']: row['assigned'] for row in plan['assignments']}
    observations = _index(ledger['observations'], ('received', 'outcome'))
    mapping = _index(strata['membership'], ('group',))
    analysis = compare(roster, observations, {unit: row['group'] for unit, row in mapping.items()})
    groups = analysis['groups']
    require(strata['groups'] == [group['name'] for group in groups] and analysis['overall'] == native['analysis'])
    standardized = analysis['standardized']
    flags = list(native['flags'])
    if standardized is None:
        flags.append('missing_arm')
    elif standardized['direction'] != 'increase':
        flags.append('common_mix_lead_not_established')
    if analysis['reversal']:
        flags.append('direction_reversal')
    if any(g['contrast'] and g['contrast']['direction'] == 'decrease' for g in groups):
        flags.append('within_group_loss')
    if any(g['contrast'] and g['contrast']['direction'] in ('uncertain', 'unchanged') for g in groups):
        flags.append('within_group_lead_not_established')
    result = {'schema': 'aau-pilot-strata-review/1.0', 'source_sha256': pins,
              'weights': 'pooled_original_assignments', 'analysis': analysis, 'flags': flags,
              'exit_code': int(bool(flags)), 'native_flags': native['flags'],
              'human_review_required': True, 'approval': 'not_assessed', 'boundary': BOUNDARY}
    return result, {'report.json': rendered(result), 'review.html': render(result, demo)}


def write(folder, files):
    target = _new_output(folder)
    target.mkdir(mode=0o700)
    for name, data in files.items():
        with (target / name).open('xb') as stream:
            stream.write(data)


def verify(folder, files):
    _parents(folder.absolute())
    require(_unlinked(folder.lstat()) and folder.is_dir() and {p.name for p in folder.iterdir()} == set(files))
    for name, raw in files.items():
        require(_read(folder / name) == raw)


def examples(folder, preview):
    target = _new_output(folder)
    pages = {}
    if not preview:
        target.mkdir(mode=0o700)
    for name in EXAMPLES:
        raw = example(name)
        pins = {key: digest(value) for key, value in raw.items()}
        result, files = build(raw, pins)
        require(result['exit_code'] == int(name != 'consistent'))
        require(result['analysis']['reversal'] == (name == 'reversal'))
        if preview:
            pages[name + '.html'] = render(result, name)
        else:
            sample = target / name
            write(sample, {**{key + '.json': value for key, value in raw.items()}, 'pins.json': rendered(pins)})
            write(sample / 'review', files)
            verify(sample / 'review', files)
    if preview:
        write(target, pages)
        verify(target, pages)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('demo', 'preview', 'create', 'verify'):
        command = commands.add_parser(name, allow_abbrev=False)
        if name in ('create', 'verify'):
            for source in SOURCES:
                command.add_argument(source, type=Path)
                command.add_argument(f'--{source}-sha256', required=True, action=_Once)
        command.add_argument('--report' if name == 'verify' else '--out', type=Path, required=True, action=_Once)
    args = parser.parse_args(argv)
    try:
        if args.command in ('demo', 'preview'):
            preview = args.command == 'preview'
            examples(args.out, preview)
            print('Synthetic examples only. Start with ' + ('reversal.html' if preview else 'reversal/review/review.html'))
            return 0
        inputs = {}
        for source in SOURCES:
            path = getattr(args, source).absolute()
            _parents(path)
            inputs[source] = _read(path)
        pins = {source: getattr(args, source + '_sha256') for source in SOURCES}
        report, files = build(inputs, pins)
        if args.command == 'create':
            write(args.out, files)
        verify(args.report if args.command == 'verify' else args.out, files)
        print('Review required.' if report['exit_code'] else 'No configured flags.',
              'Read review.html; descriptive comparison only, never approval.')
        return report['exit_code']
    except (ValueError, TypeError, KeyError, OSError, OverflowError, RecursionError):
        print('Review rejected. Check the three original inputs, separate pins, exact group census '
              'and output location. Do not use partial output.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
