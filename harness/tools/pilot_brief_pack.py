"""Build, verify or receive the fixed synthetic pilot brief without extracting a download."""
from pathlib import Path, PurePosixPath
import re
import sys


TOOLS = Path(__file__).resolve().parent
sys.path[:0] = [str(TOOLS), str(TOOLS.parent / 'src')]
from aau_harness.agent_bom import digest  # noqa: E402
from aau_harness.pilot_flow import _Once  # noqa: E402
from aau_harness.workbook_archive import canonical_bytes  # noqa: E402
import pilot_brief as brief  # noqa: E402
from pilot_brief_pack_html import landing  # noqa: E402
from pilot_review_cli import fixture, require, verify  # noqa: E402
from receive_workbook import _Parser, _new_output, _parents, _publish, _read  # noqa: E402


ARCHIVE = 'pilot-brief.zip'


def _flat(tree):
    return {(PurePosixPath(folder) / name).as_posix(): raw
            for folder, members in tree.items() for name, raw in members.items()}


def _rebuild():
    pages, findings = {}, []
    tree = {'': {'START_HERE.html': landing()}, 'evidence': {}}
    for name in brief.EXAMPLES:
        report, sources, files = fixture(name, brief.example, brief.build, brief.validate)
        require(set(sources) == {key + '.json' for key in brief.SOURCES} | {'pins.json'}
                and set(files) == {'review.html', 'report.json'})
        tree['evidence/' + name] = sources
        tree['evidence/' + name + '/review'] = files
        pages[name + '.html'] = brief.render(report, name)
        findings.append(f"{name}: review exit {report['exit_code']}")
    tree[''].update(pages)
    archive = canonical_bytes(_flat(tree), set(tree) - {''}, root='pilot-brief/')
    return archive, tree, pages, findings


def _save(directory, tree):
    require('..' not in directory.parts)
    folders = set(tree) - {''}

    def readback(target):
        for folder, files in tree.items():
            children = [p.name for p in map(PurePosixPath, folders) if p.parent == PurePosixPath(folder)]
            verify(target / folder, files, children)

    # Reserve a fresh destination and roll back only identities this publication created.
    _publish(_new_output(directory), _flat(tree), folders, readback)


def main(argv=None):
    parser = _Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('build', 'verify', 'receive'):
        command = commands.add_parser(name, allow_abbrev=False)
        if name == 'build':
            command.add_argument('--source-commit', action=_Once, help='publisher-supplied revision for the site only')
        if name != 'build':
            command.add_argument('archive', type=Path)
        if name != 'verify':
            command.add_argument('--out', type=Path, action=_Once, required=True)
    try:
        args = parser.parse_args(argv)
        archive, tree, pages, findings = _rebuild()
        checksum = digest(archive)
        if args.command == 'build':
            require(args.source_commit is None or re.fullmatch(r'[a-f0-9]{40}', args.source_commit))
            site = {**pages, 'index.html': landing(checksum, len(archive), args.source_commit), ARCHIVE: archive,
                    'SHA256SUMS': f'{checksum}  {ARCHIVE}\n'.encode('ascii')}
            _save(args.out, {'': site})
        else:
            # Capture once, with an exact size ceiling. Never parse received members
            # or use adjacent checksums, supplied filenames or content for publishing.
            require('..' not in args.archive.parts)
            path = args.archive.absolute()
            _parents(path)
            require(_read(path, len(archive)) == archive)
            if args.command == 'receive':
                _save(args.out, tree)
        print(f'{ARCHIVE} sha256={checksum}')
        print(*findings, sep='\n')
        print('Synthetic examples only. Findings are not approvals.')
        return 0
    except (ValueError, TypeError, KeyError, OSError, OverflowError, RecursionError):
        print('Pilot brief pack rejected. Check the original ZIP, matching trusted checkout '
              'and new output location. Do not open partial output.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
