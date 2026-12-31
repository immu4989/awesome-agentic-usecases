"""Rebuild the public pilot field guide and all its evidence from a trusted checkout."""
from pathlib import Path, PurePosixPath
import re
import sys


TOOLS = Path(__file__).resolve().parent
sys.path[:0] = [str(TOOLS), str(TOOLS.parent / 'src')]
from aau_harness.agent_bom import digest  # noqa: E402
from aau_harness.pilot_flow import _Once  # noqa: E402
from aau_harness.workbook_archive import canonical_bytes  # noqa: E402
import pilot_access  # noqa: E402
import pilot_brief  # noqa: E402
import pilot_capacity  # noqa: E402
import pilot_pricing  # noqa: E402
import pilot_strata  # noqa: E402
import pilot_time  # noqa: E402
from pilot_field_guide_html import landing, worksheet  # noqa: E402
from pilot_review_cli import fixture, require  # noqa: E402
from receive_workbook import _Parser, _new_output, _parents, _publish, _read, _unlinked  # noqa: E402


FAMILIES = {'brief': pilot_brief, 'strata': pilot_strata, 'time': pilot_time,
            'pricing': pilot_pricing, 'capacity': pilot_capacity, 'access': pilot_access}
ARCHIVE = 'pilot-field-guide.zip'


def _rebuild():
    """No filesystem discovery. Use the very same sources and validation as each family's demo."""
    files, inventory = {}, {}
    for family, tool in FAMILIES.items():
        inventory[family] = {}
        for name, entry in tool.EXAMPLES.items():
            require(re.fullmatch('[a-z][a-z0-9-]*', name))
            inventory[family][name] = entry[0] if family == 'strata' else entry
            report, sources, reviews = fixture(name, tool.example, tool.build, tool.validate)
            require(set(sources) == {s + '.json' for s in tool.SOURCES} | {'pins.json'}
                    and set(reviews) == {'review.html', 'report.json'})
            prefix = f'evidence/{family}/{name}/'
            files.update({prefix + key: raw for key, raw in sources.items()})
            files.update({prefix + 'review/' + key: raw for key, raw in reviews.items()})
            files[f'reports/{family}/{name}.html'] = tool.render(report, name)
    files['START_HERE.html'] = landing(inventory)
    files['worksheet.html'] = worksheet(inventory)
    return files, inventory


def _folders(files):
    return {parent.as_posix() for path in files for parent in PurePosixPath(path).parents if parent.parts}


def _check(root, files):
    """Require the whole original tree, including directory membership; never repair a delivery."""
    require('..' not in root.parts)
    _parents(root.absolute())
    children = {'': set()}
    for path in files:
        parent = ''
        for part in path.split('/'):
            children.setdefault(parent, set()).add(part)
            parent = parent + '/' + part if parent else part
    # Parents precede their children. Never enumerate a supplied name below an unchecked directory.
    for parent, names in children.items():
        folder = root / parent
        require(_unlinked(folder.lstat()) and folder.is_dir() and {p.name for p in folder.iterdir()} == names)
    for name, raw in files.items():
        require(_read(root / name, len(raw)) == raw)


def _save(directory, files):
    require('..' not in directory.parts)
    _publish(_new_output(directory), files, _folders(files), lambda root: _check(root, files))


def main(argv=None):
    parser = _Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    for mode in ('build', 'verify', 'receive', 'verify-folder'):
        cmd = commands.add_parser(mode, allow_abbrev=False)
        if mode == 'build':
            cmd.add_argument('--source-commit', action=_Once, help='displayed on the public site only')
            cmd.add_argument('--shared-previews', action='store_true',
                             help='require and reuse exact sibling pilot-* previews instead of local copies')
        else:
            cmd.add_argument('directory' if mode == 'verify-folder' else 'archive', type=Path)
        if mode in ('build', 'receive'):
            cmd.add_argument('--out', type=Path, action=_Once, required=True)
    try:
        args = parser.parse_args(argv)
        files, inventory = _rebuild()
        archive = canonical_bytes(files, _folders(files), root='pilot-field-guide/')
        checksum = digest(archive)
        if args.command == 'build':
            require(args.source_commit is None or re.fullmatch('[0-9a-f]{40}', args.source_commit))
            site = {'index.html': landing(inventory, checksum, len(archive), args.source_commit,
                                         shared=args.shared_previews),
                    'worksheet.html': files['worksheet.html'], ARCHIVE: archive,
                    'SHA256SUMS': f'{checksum}  {ARCHIVE}\n'.encode('ascii')}
            # A standalone build must work without any other generator. Pages already builds
            # each family; refuse to publish a link to an absent or different report.
            for family, names in inventory.items():
                for name in names:
                    key = f'reports/{family}/{name}.html'
                    if args.shared_previews:
                        path = args.out.absolute().parent / f'pilot-{family}/{name}.html'
                        _parents(path)
                        require(_read(path) == files[key])
                    else:
                        site[key] = files[key]
            _save(args.out, site)
        elif args.command == 'verify-folder':
            _check(args.directory, files)
        else:
            # Never parse or unpack the received ZIP. Compare it once with the trusted reconstruction.
            require('..' not in args.archive.parts)
            path = args.archive.absolute()
            _parents(path)
            require(_read(path, len(archive)) == archive)
            if args.command == 'receive':
                _save(args.out, files)
        print(f'{ARCHIVE} sha256={checksum}')
        print(f'{sum(map(len, inventory.values()))} synthetic examples across {len(inventory)} questions. '
              'Reproduction is not approval.')
        return 0
    except (ValueError, TypeError, KeyError, OSError, OverflowError, RecursionError):
        print('Field guide rejected. Check the exact download or folder, matching trusted checkout '
              'and fresh destination. Never rely on partial output.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
