"""Rebuild the pilot guide and evaluator workbook together from separately trusted source."""

from collections import Counter
import json
import os
from pathlib import Path
import stat
import sys


TOOLS = Path(__file__).resolve().parent
sys.path[:0] = [str(TOOLS), str(TOOLS.parent / 'src')]
from aau_harness.agent_bom import digest, rendered  # noqa: E402
from aau_harness import evaluator_workbook  # noqa: E402
from aau_harness.pilot_flow import _Once  # noqa: E402
from aau_harness.workbook_archive import canonical_bytes  # noqa: E402
import pilot_field_guide  # noqa: E402
from pilot_review_cli import require  # noqa: E402
from receive_workbook import (  # noqa: E402
    MAX_FILE, _Parser, _check_snapshot, _new_output, _publish, _read, _relative, _same, _unlinked,
)


BOUNDARY = ('Synthetic examples only. Matching files do not authenticate a publisher, '
            'clear flagged findings or approve an evaluation. Use a private, idle directory. '
            'Publication uses exclusive creation and rollback, not an atomic directory rename. '
            'Never rely on a partial or interrupted run.')
ERROR = ('Pilot pair rejected. Check both original downloads or the entire folder against '
         'matching trusted source. Use unlinked paths without parent traversal and a fresh '
         'output directory. Do not use partial results.')


def _path(path):
    """Check ancestors from the top down, before looking below any supplied link."""
    require('..' not in path.parts)
    path = path.absolute()
    for parent in reversed(path.parents):
        info = parent.lstat()
        require(_unlinked(info) and stat.S_ISDIR(info.st_mode))
    return path


def _summary(archive, codes):
    counts = Counter(str(code) for code in codes)
    require(counts and set(counts) <= {'0', '1'})
    return {'archive_sha256': digest(archive), 'archive_bytes': len(archive),
            'examples': sum(counts.values()), 'native_exit_counts': dict(sorted(counts.items()))}


def _expected():
    """Construct both canonical ZIPs and the complete tree without inspecting either delivery."""
    guide, inventory = pilot_field_guide._rebuild()
    guide_dirs = pilot_field_guide._folders(guide)
    guide_zip = canonical_bytes(guide, guide_dirs, root='pilot-field-guide/')
    guide_codes = (json.loads(guide[f'evidence/{family}/{name}/review/report.json'])['exit_code']
                   for family, names in inventory.items() for name in names)

    workbook, pages, packets = evaluator_workbook._build()
    # Include named empty folders (notably missing-history), not just parents of files.
    book_dirs = pilot_field_guide._folders(pages)
    book_dirs.update(f'{packet}/{name}' for packet, children in packets.items() for name in children)
    _check_snapshot(pages, book_dirs, digest(pages['manifest.json']))
    book_zip = canonical_bytes(pages, book_dirs)
    book_codes = (case['exit_code'] for lesson in workbook['lessons'] for case in lesson['examples'])

    receipt = {'schema': 'aau-pilot-pair/1.0', 'synthetic': True,
               'guide': _summary(guide_zip, guide_codes), 'workbook': _summary(book_zip, book_codes),
               'publisher_authentication': 'not_assessed', 'evidence_acceptance': 'not_assessed',
               'boundary': BOUNDARY}
    files, folders = {}, {'guide', 'workbook'}
    for prefix, source, dirs in (('guide', guide, guide_dirs), ('workbook', pages, book_dirs)):
        for name, raw in source.items():
            require(type(raw) is bytes and len(raw) <= MAX_FILE)
            files[f'{prefix}/{_relative(name)}'] = raw
        folders.update(f'{prefix}/{_relative(name)}' for name in dirs)
    return files, folders, receipt, {'guide': guide_zip, 'workbook': book_zip}


def _check(root, files, folders):
    """Check the exact regenerated inventory, including empty folders, before reading any file."""
    children = {name: set() for name in ('', *folders)}
    for name in (*files, *folders):
        parent, _, child = name.rpartition('/')
        children[parent].add(child)
    for name in sorted(children):
        folder = root / name
        info = folder.lstat()
        require(_unlinked(info) and stat.S_ISDIR(info.st_mode))
        expected = children[name]
        with os.scandir(folder) as entries:
            for entry in entries:
                require(entry.name in expected)
                expected.remove(entry.name)
        require(not expected)
    for name, raw in files.items():
        require(_read(root / name, len(raw)) == raw)


def _finish(root, files, folders, raw):
    # _publish rolls back the two trees on failure. Commit the receipt only after
    # readback, and only remove our own receipt if this last step fails.
    _check(root, files, folders)
    path = root / 'receipt.json'
    identity = None
    try:
        with path.open('xb') as stream:
            identity = os.fstat(stream.fileno())
            stream.write(raw)
        require(_read(path, len(raw)) == raw)
    except BaseException:
        if identity is not None:
            try:
                _same(path, identity)
                path.unlink()
            except (OSError, ValueError):
                pass
        raise


def main(argv=None):
    parser = _Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    receive = commands.add_parser('receive', allow_abbrev=False)
    for option in ('--guide', '--workbook', '--out'):
        receive.add_argument(option, type=Path, action=_Once, required=True)
    commands.add_parser('verify-folder', allow_abbrev=False).add_argument('directory', type=Path)
    try:
        args = parser.parse_args(argv)
        require(sys.version_info >= (3, 11))
        if args.command == 'receive':
            target = _new_output(_path(args.out))
            sources = {'guide': _path(args.guide), 'workbook': _path(args.workbook)}
        else:
            target = _path(args.directory)
        files, folders, receipt, archives = _expected()
        raw = rendered(receipt)
        if args.command == 'receive':
            # One bounded capture per archive. Never parse a received ZIP or its sidecars.
            for key, data in archives.items():
                require(_read(sources[key], len(data)) == data)
            _publish(target, files, folders, lambda root: _finish(root, files, folders, raw))
        else:
            _check(target, {**files, 'receipt.json': raw}, folders)
        print(f"Verified {receipt['guide']['examples']} guide and {receipt['workbook']['examples']} "
              "workbook examples. Open guide/START_HERE.html or workbook/index.html. See receipt.json.")
        print(BOUNDARY)
        return 0
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        print(ERROR, file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
