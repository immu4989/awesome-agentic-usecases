#!/usr/bin/env python3
"""Verify a fixed teaching ZIP, then rebuild it from this trusted checkout; never extract it."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys


SOURCE = Path(__file__).resolve().parents[1] / 'src'
MAX_FILE = 2_000_000
MAX_TOTAL = 64_000_000
ERROR = ('Workbook not received. Keep the original ZIP; use a trusted matching checkout, '
         'check the expected hash, and choose a new output under an existing unlinked directory. '
         'Do not open any incomplete output.')


def _require(condition):
    if not condition:
        raise ValueError('workbook_receive_rejected')


def _pin(value):
    return isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value) is not None


def _unlinked(info):
    return not stat.S_ISLNK(info.st_mode) and not (getattr(info, 'st_file_attributes', 0)
                                                & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400))


def _parents(path):
    for parent in (path.parent, *path.parent.parents):
        info = parent.lstat()
        _require(stat.S_ISDIR(info.st_mode) and _unlinked(info))


def _new_output(path):
    path = Path(path).absolute()
    _parents(path)
    try:
        path.lstat()
    except FileNotFoundError:
        return path.parent.resolve(strict=True) / path.name
    raise ValueError('new_output_required')


def _read(path, maximum=MAX_FILE):
    before = path.lstat()
    _require(stat.S_ISREG(before.st_mode) and _unlinked(before) and before.st_nlink == 1
             and 0 <= before.st_size <= maximum)
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0)
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        opened = os.fstat(stream.fileno())
        _require(stat.S_ISREG(opened.st_mode) and _unlinked(opened) and os.path.samestat(before, opened))
        raw = stream.read(maximum + 1)
    _require(len(raw) <= maximum)
    return raw


def _native():
    _require(sys.version_info >= (3, 11))
    previous = sys.path[:]
    sys.dont_write_bytecode = True
    try:
        sys.path.insert(0, str(SOURCE))
        from aau_harness import evaluator_workbook, workbook_archive
    finally:
        sys.path[:] = previous
    for name, module in tuple(sys.modules.items()):
        if name == 'aau_harness' or name.startswith('aau_harness.'):
            _require(getattr(module, '__file__', None) is not None
                     and Path(module.__file__).resolve().is_relative_to(SOURCE / 'aau_harness'))
    return workbook_archive, evaluator_workbook


def _relative(name):
    _require(isinstance(name, str) and '\\' not in name and ':' not in name and '\x00' not in name)
    path = PurePosixPath(name)
    _require(not path.is_absolute() and path.parts and name == path.as_posix()
             and all(part not in ('.', '..') for part in path.parts))
    return path


def _check_snapshot(files, directories, manifest_pin):
    """Validate the local reconstruction before reserving any destination."""
    raw = files['manifest.json']
    _require(type(raw) is bytes and len(raw) <= MAX_FILE and sha256(raw).hexdigest() == manifest_pin)
    manifest = json.loads(raw)
    _require(isinstance(manifest, dict) and set(manifest) == {
        'manifest_version', 'files_sha256', 'packet_directories',
    } and manifest['manifest_version'] == 'aau-evaluator-workbook-manifest/1.0')
    pins = manifest['files_sha256']
    _require(isinstance(pins, dict) and 0 < len(pins) <= 1200 and 'manifest.json' not in pins
             and set(files) == set(pins) | {'manifest.json'})
    packets = manifest['packet_directories']
    _require(isinstance(packets, dict) and len(packets) == 18)
    # A files-only walk would silently lose the empty missing-history directory.
    folders = set()
    for packet, children in packets.items():
        path = _relative(packet)
        _require(len(path.parts) == 2 and isinstance(children, list) and children == sorted(set(children)))
        folders.update((str(path.parent), packet))
        folders.update(str(path / _relative(child)) for child in children)
    _require(len(folders) <= 350 and folders == directories and folders.isdisjoint(files))
    parents = folders | {'.'}
    _require(all(str(_relative(name).parent) in parents for name in folders))
    total = len(raw)
    for name, pin in pins.items():
        _require(str(_relative(name).parent) in parents)
        data = files[name]
        _require(type(data) is bytes and len(data) <= MAX_FILE)
        total += len(data)
        _require(total <= MAX_TOTAL and _pin(pin) and sha256(data).hexdigest() == pin)


def _same(path, identity):
    current = path.lstat()
    _require(_unlinked(current) and os.path.samestat(current, identity))


def _guard_parents(path, identities):
    for parent in (path.parent, *path.parent.parents):
        if parent in identities:
            _same(parent, identities[parent])


def _publish(directory, files, folders, verify):
    # Python has no portable atomic no-replace directory rename. Reserve with mkdir,
    # use exclusive file creation, and roll back only identities that we created.
    parent = directory.parent
    identities = {parent: parent.lstat()}
    created_files, created_dirs = [], []
    try:
        for path in (directory, *(directory / name for name in sorted(folders, key=lambda s: (s.count('/'), s)))):
            _guard_parents(path, identities)
            path.mkdir()
            identity = path.lstat()
            _require(stat.S_ISDIR(identity.st_mode) and _unlinked(identity))
            identities[path] = identity
            created_dirs.append((path, identity))
        for name, raw in sorted(files.items()):
            path = directory / name
            _guard_parents(path, identities)
            with path.open('xb') as stream:
                created_files.append((path, os.fstat(stream.fileno())))
                stream.write(raw)
        verify(directory)
    except BaseException:
        for path, identity in reversed(created_files):
            try:
                _guard_parents(path, identities)
                _same(path, identity)
                path.unlink()
            except (OSError, ValueError):
                pass
        for path, identity in reversed(created_dirs):
            try:
                _guard_parents(path, identities)
                _same(path, identity)
                path.rmdir()  # Never recursively remove unexpected or colliding content.
            except (OSError, ValueError):
                pass
        raise


def receive(archive, directory, *, expected_sha256=None):
    _require(expected_sha256 is None or _pin(expected_sha256))
    directory = _new_output(directory)
    archive = Path(archive).absolute()
    _parents(archive)
    _require(_unlinked(archive.lstat()))
    archive_module, workbook_module = _native()
    # This is the only capture of the received archive. Its receipt binds that capture;
    # supplied sidecars, member names and archive contents are never opened or extracted.
    verified, workbook, files, folders = archive_module._verified_snapshot(archive)
    _require(expected_sha256 is None or verified['archive_sha256'] == expected_sha256)
    _require(verified['synthetic'] is True and verified['examples'] == 18
             and verified['native_exit_counts'] == {'0': 3, '1': 15}
             and _pin(verified['archive_sha256']) and _pin(verified['workbook_manifest_sha256'])
             and type(verified['archive_bytes']) is int and 0 < verified['archive_bytes'] <= MAX_TOTAL)
    _check_snapshot(files, folders, verified['workbook_manifest_sha256'])

    def readback(target):
        # Independently regenerate the full workbook again and verify the final disk inventory.
        _require(workbook_module.verify_workbook(target) == workbook
                 and sha256(_read(target / 'manifest.json')).hexdigest() == verified['workbook_manifest_sha256'])

    _publish(directory, files, folders, readback)
    return {'schema': 'aau-workbook-receive/1.0',
            **{key: verified[key] for key in ('archive_sha256', 'archive_bytes', 'workbook_manifest_sha256',
                                             'examples', 'native_exit_counts', 'synthetic')},
            'supplied_pin': 'matched' if expected_sha256 is not None else 'not_supplied',
            'publication': 'rebuilt_from_trusted_source', 'evidence_acceptance': 'not_assessed',
            'publisher_authentication': 'not_assessed'}


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError('invalid_invocation')


def main(argv=None):
    parser = _Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--out', type=Path, action='append', required=True)
    parser.add_argument('--expected-sha256', action='append')
    parser.add_argument('--json', action='count', default=0)
    try:
        args = parser.parse_args(argv)
        _require(len(args.out) == 1 and args.json <= 1
                 and (args.expected_sha256 is None or len(args.expected_sha256) == 1))
        pin = args.expected_sha256[0] if args.expected_sha256 else None
        report = receive(args.archive, args.out[0], expected_sha256=pin)
        if args.json:
            print(json.dumps(report, sort_keys=True, allow_nan=False))
        else:
            print('Verified ZIP and rebuilt 18 synthetic examples: 3 clean, 15 flagged. '
                  'Open index.html in the new output. No evidence acceptance or publisher authentication assessed.')
        return 0
    except (ValueError, OSError, UnicodeError, TypeError, KeyError, RecursionError, OverflowError):
        print(ERROR, file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
