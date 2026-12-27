"""Test the synthetic handoff across explicitly trusted local Python interpreters."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
PROBE = "import platform; print(platform.python_implementation() + ' ' + platform.python_version())"


def _execute(python, arguments, cwd):
    try:
        result = subprocess.run([str(python), '-I', '-B', '-S', *arguments], cwd=cwd,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                timeout=60, check=False, shell=False)
        return result.stdout.decode('utf-8') if result.returncode == 0 and len(result.stdout) <= 64000 else None
    except (OSError, UnicodeError, subprocess.TimeoutExpired):
        return None


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate_key')
        result[key] = value
    return result


def run(pythons):
    versions, cells = [], []
    with TemporaryDirectory(prefix='aau-routing-matrix-') as scratch:
        root = Path(scratch)
        for python in pythons:
            text = _execute(python, ['-c', PROBE], root)
            label = text.strip() if text else ''
            versions.append(label if re.fullmatch(r'[A-Za-z][A-Za-z0-9._-]{0,31} [0-9][A-Za-z0-9.+_-]{0,63}', label)
                            else 'unavailable')
        for sender, python in enumerate(pythons, 1):
            directory, pin = root / ('sender-' + str(sender)), None
            text = (_execute(python, [str(HERE / 'run.py'), '--out', str(directory)], root)
                    if versions[sender - 1] != 'unavailable' else None)
            if text is not None:
                try:
                    lines = [line for line in text.splitlines() if line.startswith('controls_sha256:')]
                    match = re.fullmatch(r'controls_sha256: ([0-9a-f]{64})', lines[0]) if len(lines) == 1 else None
                    controls = directory / 'controls.json'
                    if match and controls.is_file() and not controls.is_symlink() and controls.stat().st_size <= 4096:
                        with controls.open('rb') as stream:
                            raw = stream.read(4097)
                        if 0 < len(raw) <= 4096 and sha256(raw).hexdigest() == match[1]:
                            pin = match[1]
                except OSError:
                    pass
            for receiver, receiver_python in enumerate(pythons, 1):
                status = 'unavailable'
                if pin is not None and versions[receiver - 1] != 'unavailable':
                    status = 'failed'
                    text = _execute(receiver_python, [str(HERE / 'replay.py'), str(directory), '--controls-sha256', pin], root)
                    expected = {'schema': 'aau-routing-exercise-replay/1.0', 'controls_sha256': pin,
                                'synthetic': True, 'candidate_exit': 1, 'repaired_exit': 0, 'cases': 4,
                                'adapter_calls': 0, 'approval': 'not_assessed'}
                    try:
                        receipt = json.loads(text, object_pairs_hook=_object) if text is not None else None
                        if json.dumps(receipt, sort_keys=True, allow_nan=False) == json.dumps(expected, sort_keys=True):
                            status = 'verified'
                    except (ValueError, TypeError, RecursionError):
                        pass
                cells.append({'sender': sender, 'receiver': receiver, 'status': status})
    return {'schema': 'aau-routing-matrix/1.0', 'synthetic': True, 'versions': versions,
            'cells': cells, 'approval': 'not_assessed'}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--python', type=Path, required=True, action='append')
    args = parser.parse_args(argv)
    try:
        if not 1 <= len(args.python) <= 5 or any(not p.is_absolute() or not p.is_file()
                                                or not os.access(p, os.X_OK) for p in args.python):
            raise ValueError('explicit_executable_required')
        pythons = [path.resolve(strict=True) for path in args.python]
        if len(set(pythons)) != len(pythons):
            raise ValueError('duplicate_executable')
        report = run(pythons)
        print(json.dumps(report, sort_keys=True, allow_nan=False))
        return int(any(cell['status'] != 'verified' for cell in report['cells']))
    except (OSError, ValueError, RuntimeError):
        print('error: paired_routing_matrix_rejected', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
