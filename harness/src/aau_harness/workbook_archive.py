"""Reproduce the fixed teaching ZIP; never parse or extract the incoming archive."""

from collections import Counter
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import stat
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from .evaluator_workbook import _build


ROOT = 'evaluator-start/'
STAMP = (1980, 1, 1, 0, 0, 0)
MAX_ARCHIVE_BYTES = 64_000_000


def _require(condition):
    if not condition:
        raise ValueError('workbook_archive_mismatch')


def canonical_bytes(files, directories, *, root=ROOT):
    """Encode only trusted, already regenerated first-party files. Never take received ZIP members."""
    _require(root in (ROOT, 'pilot-brief/', 'pilot-field-guide/'))
    members = {root: b'', **{root + name + '/': b'' for name in directories},
               **{root + name: raw for name, raw in files.items()}}
    buffer = BytesIO()
    with ZipFile(buffer, 'w', compression=ZIP_STORED, allowZip64=False) as archive:
        for name, raw in sorted(members.items()):
            info = ZipInfo(name, date_time=STAMP)
            info.compress_type = ZIP_STORED
            info.create_system = 3
            info.create_version = info.extract_version = 20
            info.external_attr = ((0o40755 << 16) | 0x10) if name.endswith('/') else (0o100644 << 16)
            info.internal_attr = 0
            info.extra = info.comment = b''
            archive.writestr(info, raw)
    raw = buffer.getvalue()
    with ZipFile(BytesIO(raw)) as archive:
        _require(archive.namelist() == sorted(members) and archive.comment == b'')
        for info in archive.infolist():
            expected_mode = ((0o40755 << 16) | 0x10) if info.filename.endswith('/') else (0o100644 << 16)
            _require(info.date_time == STAMP and info.compress_type == ZIP_STORED
                     and info.create_system == 3 and info.external_attr == expected_mode
                     and info.extra == info.comment == b'' and not info.flag_bits
                     and archive.read(info) == members[info.filename])
    _require(len(raw) <= MAX_ARCHIVE_BYTES)
    return raw


def _download(path):
    info = path.lstat()
    _require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= MAX_ARCHIVE_BYTES)
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0)
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        opened = os.fstat(stream.fileno())
        _require(stat.S_ISREG(opened.st_mode) and os.path.samestat(info, opened))
        received = stream.read(info.st_size)
        _require(len(received) == info.st_size == os.fstat(stream.fileno()).st_size)
    return received


def _verified_snapshot(path: Path):
    """Bind one capture to freshly generated files, including meaningful empty folders."""
    received = _download(path)
    workbook, files, packets = _build()
    directories = {lesson['id'] for lesson in workbook['lessons']} | set(packets)
    for packet, folders in packets.items():
        directories.update(f'{packet}/{name}' for name in folders)
    _require(received == canonical_bytes(files, directories))
    # Use the same captured archive and exact regenerated manifest, not a second
    # read of a possibly changed input or a digest from a supplied sidecar.
    counts = Counter(str(example['exit_code']) for lesson in workbook['lessons']
                     for example in lesson['examples'])
    receipt = {
        'format': 'aau-workbook-archive-receipt/1.0',
        'profile': workbook['profile'], 'synthetic': True,
        'archive_sha256': sha256(received).hexdigest(), 'archive_bytes': len(received),
        'workbook_manifest_sha256': sha256(files['manifest.json']).hexdigest(),
        'examples': sum(counts.values()), 'native_exit_counts': dict(counts),
        'evidence_acceptance': 'not_assessed', 'publisher_authentication': 'not_assessed',
    }
    # Only the trusted reconstruction can be passed to the offline receiver.
    return receipt, workbook, files, directories


def verify_archive(path: Path):
    """Require exact canonical bytes, not similar contents or a sender-provided sidecar."""
    return _verified_snapshot(path)[0]
