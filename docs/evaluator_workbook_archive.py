"""Build-only deterministic ZIP for a trusted, freshly generated evaluator workbook.

No CLI, received-code execution, arbitrary payload option or archive extraction is
provided. The build must make its trusted first-party harness importable.
"""

from hashlib import sha256
import json
import os
from pathlib import Path
import stat
import tempfile

from aau_harness.evaluator_workbook import LESSONS, _inventory, verify_workbook
from aau_harness.inspect_pack import _capture
from aau_harness.workbook_archive import canonical_bytes


MAX_FILE = 2_000_000
MAX_TOTAL = 64_000_000


def _require(condition):
    if not condition:
        raise ValueError('workbook_archive_input_or_readback_rejected')


def _read(path):
    before = path.lstat()
    _require(stat.S_ISREG(before.st_mode) and before.st_size <= MAX_FILE)
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0)
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        opened = os.fstat(stream.fileno())
        _require(stat.S_ISREG(opened.st_mode)
                 and (opened.st_dev, opened.st_ino) == (before.st_dev, before.st_ino))
        raw = stream.read(MAX_FILE + 1)
    _require(len(raw) <= MAX_FILE)
    return raw


def _snapshot(workbook):
    top = {'index.html', 'workbook.json', 'manifest.json'}
    _inventory(workbook, top, {row[0] for row in LESSONS})
    files, directories = {name: _read(workbook / name) for name in top}, set()
    packet_directories = {}
    for family, *_, cases in LESSONS:
        _inventory(workbook / family, {'README.txt'}, {row[0] for row in cases})
        directories.add(family)
        files[f'{family}/README.txt'] = _read(workbook / family / 'README.txt')
        for variant, _, _ in cases:
            prefix = f'{family}/{variant}'
            packet, folders = _capture(workbook / prefix)
            packet_directories[prefix] = sorted(folders)
            directories.update({prefix, *(f'{prefix}/{folder}' for folder in folders)})
            files.update({f'{prefix}/{name}': raw for name, raw in packet.items()})
            _require(len(files) <= 1200 and len(directories) <= 350
                     and sum(map(len, files.values())) <= MAX_TOTAL)
    _require(json.loads(files['manifest.json']) == {
        'manifest_version': 'aau-evaluator-workbook-manifest/1.0',
        'packet_directories': packet_directories,
        'files_sha256': {name: sha256(raw).hexdigest() for name, raw in files.items() if name != 'manifest.json'},
    })
    # Verify captured bytes, not mutable paths reread after verification. Supplied
    # commands remain inert data; native replay invokes only installed trusted code.
    with tempfile.TemporaryDirectory(prefix='aau-workbook-archive-') as temporary:
        captured = Path(temporary) / 'workbook'
        captured.mkdir()
        for name in sorted(directories):
            (captured / name).mkdir(parents=True, exist_ok=True)
        for name, raw in files.items():
            with (captured / name).open('xb') as stream:
                stream.write(raw)
        verify_workbook(captured)
    return files, directories


def write_archive(workbook: Path, target: Path) -> str:
    """Write one new ZIP outside the workbook and return its exact SHA-256."""
    workbook, target = Path(workbook), Path(target)
    _require(not target.exists() and not target.is_symlink() and target.suffix == '.zip'
             and target.parent.is_dir() and not target.parent.is_symlink()
             and workbook.resolve() not in target.resolve().parents)
    files, directories = _snapshot(workbook)
    raw = canonical_bytes(files, directories)
    with target.open('xb') as stream:
        stream.write(raw)
    return sha256(raw).hexdigest()
