"""Package a fixed trusted coordinator runtime; never discover or execute source code.

The publication builder must independently check these exact source bytes against
its approved clean revision. This helper does not authenticate a checkout or ZIP.
"""

from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path, PurePosixPath
import stat
from zipfile import ZIP_STORED, ZipFile, ZipInfo


# Frozen from an isolated Python -I -B -S import/materials probe. Additions require
# deliberate review and a clean starter execution test, never automatic discovery.
MEMBERS = (
    'LICENSE',
    'docs/PILOT_EXERCISE.md',
    'docs/PILOT_EXERCISE_METHOD.md',
    'docs/PILOT_WINDOW.md',
    'docs/PILOT_FLOW.md',
    'docs/PILOT_STARTER.md',
    'harness/tools/pilot_exercise.py',
    'harness/tools/pilot_exercise_agreement.py',
    'harness/tools/pilot_exercise_cases.py',
    'harness/tools/pilot_exercise_html.py',
    'harness/tools/pilot_exercise_scoring.py',
    'harness/tools/receive_workbook.py',
    'harness/src/aau_harness/__init__.py',
    'harness/src/aau_harness/agent_bom.py',
    'harness/src/aau_harness/agent_loop.py',
    'harness/src/aau_harness/authority_html.py',
    'harness/src/aau_harness/contract_runtime.py',
    'harness/src/aau_harness/cost.py',
    'harness/src/aau_harness/decision_gate.py',
    'harness/src/aau_harness/delegation.py',
    'harness/src/aau_harness/eval_audit.py',
    'harness/src/aau_harness/eval_budget.py',
    'harness/src/aau_harness/eval_budget_gate.py',
    'harness/src/aau_harness/eval_compare.py',
    'harness/src/aau_harness/eval_csv.py',
    'harness/src/aau_harness/eval_csv_review.py',
    'harness/src/aau_harness/eval_diagnostics.py',
    'harness/src/aau_harness/eval_failure_bound.py',
    'harness/src/aau_harness/eval_failure_pack.py',
    'harness/src/aau_harness/eval_import.py',
    'harness/src/aau_harness/eval_operations.py',
    'harness/src/aau_harness/eval_otlp.py',
    'harness/src/aau_harness/eval_otlp_review.py',
    'harness/src/aau_harness/eval_pack.py',
    'harness/src/aau_harness/eval_policy.py',
    'harness/src/aau_harness/eval_repeatability.py',
    'harness/src/aau_harness/eval_retries.py',
    'harness/src/aau_harness/eval_retry_review.py',
    'harness/src/aau_harness/eval_routing.py',
    'harness/src/aau_harness/eval_service_contract_diff.py',
    'harness/src/aau_harness/eval_service_review.py',
    'harness/src/aau_harness/eval_service_traces.py',
    'harness/src/aau_harness/evaluation_context.py',
    'harness/src/aau_harness/inspect_pack.py',
    'harness/src/aau_harness/intake_review.py',
    'harness/src/aau_harness/pilot_window_analysis.py',
    'harness/src/aau_harness/public_value.py',
    'harness/src/aau_harness/public_value_review.py',
    'harness/src/aau_harness/referral_review.py',
    'harness/src/aau_harness/report.py',
    'harness/src/aau_harness/report_html.py',
    'harness/src/aau_harness/reporting.py',
    'harness/src/aau_harness/runner.py',
    'harness/src/aau_harness/service_challenge.py',
    'harness/src/aau_harness/service_reproducer.py',
)
MAX_FILE_BYTES = 2_000_000
MAX_TOTAL_BYTES = 64_000_000
PREFIX = 'pilot-starter/'
STAMP = (1980, 1, 1, 0, 0, 0)


def _require(condition):
    if not condition:
        raise ValueError('pilot_starter_archive_rejected')


def _unlinked(info):
    return not stat.S_ISLNK(info.st_mode) and not (getattr(info, 'st_file_attributes', 0)
                                                & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400))


def _directory(path):
    info = path.lstat()
    _require(stat.S_ISDIR(info.st_mode) and _unlinked(info))


def _read(path):
    for parent in path.parents:
        _directory(parent)
    before = path.lstat()
    _require(stat.S_ISREG(before.st_mode) and _unlinked(before) and 0 < before.st_size <= MAX_FILE_BYTES)
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0)
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        opened = os.fstat(stream.fileno())
        _require(stat.S_ISREG(opened.st_mode) and _unlinked(opened) and os.path.samestat(before, opened))
        raw = stream.read(MAX_FILE_BYTES + 1)
        after = os.fstat(stream.fileno())
    _require(len(raw) == before.st_size == opened.st_size == after.st_size
             and before.st_mtime_ns == opened.st_mtime_ns == after.st_mtime_ns
             and before.st_ctime_ns == opened.st_ctime_ns == after.st_ctime_ns)
    return raw


def archive_bytes(root: Path) -> bytes:
    """Return a canonical ZIP of only MEMBERS plus their internal SHA256SUMS.

    Unlisted checkout files are neither opened nor included. No Git, imports from
    the supplied root, subprocesses, archive extraction or output writes occur.
    """
    root = Path(root).absolute()
    _directory(root)
    files, total = {}, 0
    _require(len(MEMBERS) == len(set(MEMBERS)))
    for name in MEMBERS:
        relative = PurePosixPath(name)
        _require(relative.parts and not relative.is_absolute() and relative.as_posix() == name
                 and '\\' not in name and ':' not in name and '..' not in relative.parts)
        target = 'START_HERE.md' if name == 'docs/PILOT_STARTER.md' else name
        _require(target not in files and target != 'SHA256SUMS')
        raw = _read(root / name)
        total += len(raw)
        _require(total <= MAX_TOTAL_BYTES)
        files[target] = raw
    files['SHA256SUMS'] = ''.join(f'{sha256(raw).hexdigest()}  {name}\n'
                                for name, raw in sorted(files.items())).encode('ascii')
    directories = {PREFIX}
    for name in files:
        directories.update(PREFIX + parent.as_posix() + '/' for parent in PurePosixPath(name).parents
                           if parent.as_posix() != '.')
    entries = {**{name: b'' for name in directories}, **{PREFIX + name: raw for name, raw in files.items()}}
    buffer = BytesIO()
    with ZipFile(buffer, 'w', compression=ZIP_STORED, allowZip64=False) as archive:
        for name, raw in sorted(entries.items()):
            info = ZipInfo(name, date_time=STAMP)
            info.create_system = 3
            info.create_version = info.extract_version = 20
            info.compress_type = ZIP_STORED
            info.external_attr = (0o40755 << 16) | 0x10 if name.endswith('/') else 0o100644 << 16
            info.internal_attr = 0
            info.extra = info.comment = b''
            archive.writestr(info, raw)
    raw = buffer.getvalue()
    _require(len(raw) <= MAX_TOTAL_BYTES)
    with ZipFile(BytesIO(raw)) as archive:
        _require(archive.namelist() == sorted(entries) and archive.comment == b'')
        for info in archive.infolist():
            _require(info.compress_type == ZIP_STORED and info.date_time == STAMP
                     and not info.flag_bits and info.extra == info.comment == b''
                     and archive.read(info) == entries[info.filename])
    return raw
