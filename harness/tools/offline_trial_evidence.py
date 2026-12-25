"""Standard-library evidence checks for a receiver-controlled offline installation trial.

Only the trusted sibling verifier is imported. Transferred helpers, wheels, and
receipts are data here; this module never installs or executes them. Returned
values are whitelisted hashes and fixed IDs, not supplied text or local paths.
"""

import os
from pathlib import Path, PurePosixPath
import stat

import verify_offline_kit as kitlib


CHECKS = (
    ('policy-met', 'A complete synthetic policy pass verifies without changing its outcome.'),
    ('policy-unmet', 'A complete synthetic authorization failure verifies but remains a policy failure.'),
    ('required-budget-unknown', 'Met score requirements cannot pass an unmeasured required operating budget.'),
    ('inspect-missing-score', 'Inspect import preserves missing metrics and original source bytes.'),
    ('promptfoo-missing-score', 'Promptfoo import preserves missing metrics, selected-column failures, and source bytes.'),
    ('missing-conversion', 'A verified source diagnostic cannot fill a separately required conversion slot.'),
    ('wrong-pin-rejected', 'A wrong independently supplied mapping pin is rejected.'),
    ('changed-derived-file-rejected', 'A changed derived policy report fails complete replay.'),
    ('transfer-tamper-rejected', 'A synthetic BagIt transfer verifies and a changed payload is rejected.'),
)
CHECK_IDS = tuple(case_id for case_id, _ in CHECKS)
SELF_FILES = {'checks.json', 'runtime.json', 'README.txt', 'manifest.json'}


def _directory(path):
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode):
        raise ValueError('trial evidence directory must be regular and not a symlink')
    return info.st_dev, info.st_ino


def _document(raw):
    value = kitlib.parse(raw.decode('utf-8'))
    kitlib.encoded(value)  # Reject unpaired surrogates and nonfinite numbers too.
    return value


def _fields(value, fields):
    if not isinstance(value, dict) or set(value) != set(fields):
        raise ValueError('trial evidence fields differ from the fixed profile')


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _inventory(value, tree_pin):
    if (not isinstance(value, dict) or not 1 <= len(value) <= 500
            or '__init__.py' not in value or not kitlib.valid_hash(tree_pin)):
        raise ValueError('invalid first-party source inventory')
    for name, pin in value.items():
        if (not isinstance(name, str) or not name or len(name) > 500 or '\\' in name
                or any(part in ('', '.', '..') for part in name.split('/'))
                or PurePosixPath(name).is_absolute() or ':' in name or not name.endswith('.py')
                or not kitlib.valid_hash(pin)):
            raise ValueError('invalid first-party source member')
    if kitlib.object_hash(value) != tree_pin:
        raise ValueError('source inventory digest does not recompute')


def _expected(raw):
    value = _document(raw)
    _fields(value, ('receipt_version', 'distribution_version', 'source_files', 'source_tree_sha256'))
    if value['receipt_version'] != 'aau-offline-runtime-expectation/1.0':
        raise ValueError('unsupported runtime expectation')
    kitlib.expected_names(value['distribution_version'])
    _inventory(value['source_files'], value['source_tree_sha256'])
    return value


def _write_new(path, raw):
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0)
    with os.fdopen(os.open(path, flags, 0o600), 'wb') as stream:
        stream.write(raw)


def stage_kit(kit, root, *, manifest_sha256, verifier_sha256):
    """Verify the approved kit and copy only locked installation data into a new private root."""
    kit, root = Path(kit), Path(root)
    if root.exists() or root.is_symlink():
        raise ValueError('trial staging destination must be new')
    _directory(root.parent)
    kit_identity = _directory(kit)
    if root.resolve().is_relative_to(kit.resolve()):
        raise ValueError('trial staging destination must be outside the kit')
    trusted = Path(__file__).with_name('verify_offline_kit.py')
    if Path(kitlib.__file__).resolve() != trusted.resolve():
        raise ValueError('trial verifier must be the trusted sibling implementation')
    if (not kitlib.valid_hash(verifier_sha256)
            or kitlib.sha(kitlib.read_regular(trusted)) != verifier_sha256):
        raise ValueError('trusted verifier byte pin mismatch')
    verified = kitlib.verify(kit, manifest_sha256=manifest_sha256)
    manifest_raw = kitlib.read_regular(kit / 'manifest.json')
    if kitlib.sha(manifest_raw) != manifest_sha256:
        raise ValueError('kit manifest changed after verification')
    manifest = _document(manifest_raw)
    pins = manifest['files']
    if pins['verify_offline_kit.py'] != verifier_sha256:
        raise ValueError('kit verifier differs from the independently approved verifier')
    names = kitlib.expected_names(verified['distribution_version'])
    wheels_identity = _directory(kit / 'wheels')
    captured = {name: kitlib.read_regular(kit / name, kitlib.MAX_ARTIFACT if name == names['wheel'] else kitlib.MAX_FILE)
                for name in ('requirements.lock', names['wheel'], 'expected-runtime.json')}
    if any(kitlib.sha(raw) != pins[name] for name, raw in captured.items()):
        raise ValueError('installation material changed after kit verification')
    expected = _expected(captured['expected-runtime.json'])
    if (expected['distribution_version'] != verified['distribution_version']
            or captured['requirements.lock'] != (
                f'aau-harness=={verified["distribution_version"]} '
                f'--hash=sha256:{kitlib.sha(captured[names["wheel"]])}\n').encode()):
        raise ValueError('staged installation controls are inconsistent')
    if (_directory(kit) != kit_identity or _directory(kit / 'wheels') != wheels_identity
            or kitlib.read_regular(kit / 'manifest.json') != manifest_raw):
        raise ValueError('kit changed during installation material capture')
    # The parent is receiver-controlled. Exclusive creation never overwrites or cleans up inputs.
    root.mkdir(mode=0o700)
    (root / 'wheels').mkdir(mode=0o700)
    for name, raw in captured.items():
        _write_new(root / name, raw)
    return {'wheel_sha256': kitlib.sha(captured[names['wheel']]),
            'expected_runtime_sha256': kitlib.sha(captured['expected-runtime.json']),
            'source_tree_sha256': expected['source_tree_sha256']}


def check_runtime(root):
    """Match the supplied runtime census to staged expectations; not execution attestation."""
    root = Path(root)
    identity = _directory(root)
    expected_raw = kitlib.read_regular(root / 'expected-runtime.json')
    runtime_raw = kitlib.read_regular(root / 'runtime.json')
    expected, actual = _expected(expected_raw), _document(runtime_raw)
    _fields(actual, ('report_version', 'distribution_version', 'python', 'source_tree_sha256', 'source_files', 'boundary'))
    _fields(actual['python'], ('implementation', 'version'))
    if (actual['report_version'] != 'aau-runtime-source-receipt/1.0'
            or not all(_text(value) and len(value) <= 100 for value in actual['python'].values())
            or not _text(actual['boundary'])):
        raise ValueError('unsupported runtime receipt')
    _inventory(actual['source_files'], actual['source_tree_sha256'])
    if any(actual[name] != expected[name] for name in ('distribution_version', 'source_files', 'source_tree_sha256')):
        raise ValueError('runtime sources differ from the approved kit expectation')
    if (_directory(root) != identity or kitlib.read_regular(root / 'expected-runtime.json') != expected_raw
            or kitlib.read_regular(root / 'runtime.json') != runtime_raw):
        raise ValueError('runtime evidence changed during capture')
    return {'runtime_sha256': kitlib.sha(runtime_raw), 'source_tree_sha256': actual['source_tree_sha256'],
            'expected_runtime_sha256': kitlib.sha(expected_raw)}


def _capture_self(directory):
    identity = _directory(directory)
    if {path.name for path in directory.iterdir()} != SELF_FILES:
        raise ValueError('self-check requires the exact four-file inventory')
    files = {name: kitlib.read_regular(directory / name) for name in sorted(SELF_FILES)}
    if _directory(directory) != identity:
        raise ValueError('self-check directory changed during capture')
    return files


def check_self(root):
    """Require every fixed positive and negative control, with byte-identical runtime evidence."""
    root = Path(root)
    runtime = check_runtime(root)
    files = _capture_self(root / 'self-check')
    manifest = _document(files['manifest.json'])
    _fields(manifest, ('pack_version', 'files'))
    if (manifest['pack_version'] != 'aau-self-check-receipt/1.0'
            or manifest['files'] != {name: kitlib.sha(raw) for name, raw in files.items() if name != 'manifest.json'}):
        raise ValueError('self-check file pins do not match its exact inventory')
    if not _text(files['README.txt'].decode('utf-8')):
        raise ValueError('self-check guide must be nonblank UTF-8 text')
    if (files['runtime.json'] != kitlib.read_regular(root / 'runtime.json')
            or kitlib.sha(files['runtime.json']) != runtime['runtime_sha256']):
        raise ValueError('self-check runtime differs from the measured runtime receipt')
    report = _document(files['checks.json'])
    _fields(report, ('report_version', 'suite_version', 'status', 'runtime_receipt_sha256', 'checks', 'boundary'))
    checks = [{'case_id': case_id, 'expected': description, 'status': 'matched_expected', 'error_code': None}
              for case_id, description in CHECKS]
    if (report['report_version'] != 'aau-self-check/1.0' or report['suite_version'] != 'aau-offline-smoke/1.0'
            or report['status'] != 'expected_behavior_observed'
            or report['runtime_receipt_sha256'] != runtime['runtime_sha256']
            or report['checks'] != checks or not _text(report['boundary'])):
        raise ValueError('the complete fixed successful self-check profile was not observed')
    if _capture_self(root / 'self-check') != files or check_runtime(root) != runtime:
        raise ValueError('self-check evidence changed during verification')
    return {'runtime_sha256': runtime['runtime_sha256'], 'checks_sha256': kitlib.sha(files['checks.json']),
            'check_ids': list(CHECK_IDS)}
