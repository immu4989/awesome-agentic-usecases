"""Shared local source controls for checkout-only pilot reviews."""
import argparse
from pathlib import Path
import sys

from aau_harness.agent_bom import digest, rendered
from aau_harness.pilot_flow import _Once
from receive_workbook import _new_output, _parents, _read, _unlinked


def require(condition):
    if not condition:
        raise ValueError('invalid_pilot_review')


def write(folder, files):
    target = _new_output(folder)
    target.mkdir(mode=0o700)
    for name, data in files.items():
        with (target / name).open('xb') as stream:
            stream.write(data)


def verify(folder, files, subdirs=()):
    _parents(folder.absolute())
    require(_unlinked(folder.lstat()) and folder.is_dir()
            and {p.name for p in folder.iterdir()} == set(files) | set(subdirs))
    for name, raw in files.items():
        require(_read(folder / name) == raw)


def fixture(name, example, build, validate):
    """Regenerate one synthetic case in memory, never from a delivered report."""
    raw = example(name)
    pins = {key: digest(value) for key, value in raw.items()}
    result, files = build(raw, pins)
    validate(name, result)
    sources = {key + '.json': value for key, value in raw.items()}
    sources['pins.json'] = rendered(pins)
    return result, sources, files


def examples(folder, mode, names, example, build, validate, render):
    replay = mode == 'verify-demo'
    target = folder.absolute() if replay else _new_output(folder)
    pages = {}
    findings = []
    if replay:
        verify(target, {}, names)
    elif mode == 'demo':
        target.mkdir(mode=0o700)
    for name in names:
        result, sources, files = fixture(name, example, build, validate)
        if mode == 'preview':
            pages[name + '.html'] = render(result, name)
        else:
            sample = target / name
            if not replay:
                write(sample, sources)
                write(sample / 'review', files)
            # Derive every expected byte from trusted fixtures, never from the delivered pins.
            verify(sample, sources, ('review',))
            verify(sample / 'review', files)
            if replay:
                findings.append(f"{name}: review exit {result['exit_code']}")
    if replay:
        print(*findings, sep='\n')
    if mode == 'preview':
        write(target, pages)
        verify(target, pages)


def run(description, sources, names, example, build, validate, render, argv=None):
    parser = argparse.ArgumentParser(description=description, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('demo', 'verify-demo', 'preview', 'create', 'verify'):
        command = commands.add_parser(name, allow_abbrev=False)
        if name == 'verify-demo':
            command.add_argument('directory', type=Path, help='unchanged synthetic demo directory')
            continue
        if name in ('create', 'verify'):
            for source in sources:
                command.add_argument(source, type=Path)
                command.add_argument(f'--{source}-sha256', required=True, action=_Once)
        command.add_argument('--report' if name == 'verify' else '--out', type=Path, required=True, action=_Once)
    args = parser.parse_args(argv)
    try:
        if args.command == 'verify-demo':
            examples(args.directory, args.command, names, example, build, validate, render)
            print(f'Replayed {len(names)} fixed synthetic examples. Findings are not approvals.')
            return 0
        if args.command in ('demo', 'preview'):
            preview = args.command == 'preview'
            examples(args.out, args.command, names, example, build, validate, render)
            first = next(iter(names))
            print('Synthetic examples only. Start with ' + first + ('.html' if preview else '/review/review.html'))
            if not preview:
                print('Replay all fixed examples: use verify-demo DIRECTORY instead of demo --out DIRECTORY.')
            return 0
        inputs = {}
        for source in sources:
            path = getattr(args, source).absolute()
            _parents(path)
            inputs[source] = _read(path)
        pins = {source: getattr(args, source + '_sha256') for source in sources}
        report, files = build(inputs, pins)
        if args.command == 'create':
            write(args.out, files)
        verify(args.report if args.command == 'verify' else args.out, files)
        print('Review required.' if report['exit_code'] else 'No configured flags.',
              'Read review.html; descriptive comparison only, never approval.')
        return report['exit_code']
    except (ValueError, TypeError, KeyError, OSError, OverflowError, RecursionError):
        print('Review rejected. Check the original inputs, separate pins, exact census '
              'and output location. Do not use partial output.', file=sys.stderr)
        return 2
