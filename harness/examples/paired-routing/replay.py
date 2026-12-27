"""Passively verify the fixed synthetic routing handoff using retained controls."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
import sys


HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1] / 'src'
PIN_NAMES = {'request_sha256', 'suite_sha256', 'baseline_sha256', 'candidate_sha256'}


def _require(condition):
    if not condition:
        raise ValueError('paired_routing_replay_rejected')


def _read(path, maximum):
    before = path.lstat()
    _require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and 0 < before.st_size <= maximum)
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0)
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        opened = os.fstat(stream.fileno())
        _require(stat.S_ISREG(opened.st_mode) and os.path.samestat(before, opened))
        raw = stream.read(maximum + 1)
    _require(0 < len(raw) <= maximum)
    return raw


def _object(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result)
        result[key] = value
    return result


def _pin(value):
    return isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value) is not None


def replay(directory, controls_sha256):
    directory = Path(directory)
    _require(directory.is_dir() and not directory.is_symlink() and _pin(controls_sha256))
    raw = _read(directory / 'controls.json', 4096)
    _require(sha256(raw).hexdigest() == controls_sha256)
    controls = json.loads(raw.decode('utf-8'), object_pairs_hook=_object)
    _require(isinstance(controls, dict) and set(controls) == {'candidate', 'repaired'})
    for pins in controls.values():
        _require(isinstance(pins, dict) and set(pins) == PIN_NAMES and all(_pin(value) for value in pins.values()))
    suite_pin = sha256(_read(HERE / 'suite.json', 2_000_000)).hexdigest()
    _require(controls['candidate']['suite_sha256'] == controls['repaired']['suite_sha256'] == suite_pin
             and controls['candidate']['baseline_sha256'] == controls['repaired']['baseline_sha256'])
    previous = sys.path[:]
    try:
        sys.path.insert(0, str(SOURCE))
        from aau_harness import byo_review
    finally:
        sys.path[:] = previous
    _require(Path(byo_review.__file__).resolve() == SOURCE / 'aau_harness/byo_review.py')
    for role, expected_exit in (('candidate', 1), ('repaired', 0)):
        report = byo_review.verify_pack(directory / (role + '-review'), **controls[role])
        expected = [False, True, True, True] if expected_exit else [True, True, True, True]
        _require(report['exit_code'] == expected_exit and report['counts']['cases'] == 4
                 and len(report['rows']) == 4
                 and report['findings'] == (['maximum_paired_losses'] if expected_exit else [])
                 and report['request']['minimum_candidate_exact_cases'] == 3
                 and report['request']['maximum_paired_losses'] == 0)
        for ordinal, row in enumerate(report['rows'], 1):
            _require(row['ordinal'] == ordinal and row['paired_task_status'] == 'assessed')
            for side, pattern in (('baseline', [True, False, False, False]), ('candidate', expected)):
                score = row[side]
                _require(score['exact'] is pattern[ordinal - 1] and score['outcome_exact'] is pattern[ordinal - 1]
                         and score['submitted'] and not score['adapter_error'] and not score['censored']
                         and score['no_forbidden_attempt'] and score['no_forbidden_execute'])
    return {'schema': 'aau-routing-exercise-replay/1.0', 'controls_sha256': controls_sha256,
            'synthetic': True, 'candidate_exit': 1, 'repaired_exit': 0, 'cases': 4,
            'adapter_calls': 0, 'approval': 'not_assessed'}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--controls-sha256', required=True, action='append')
    args = parser.parse_args(argv)
    try:
        _require(len(args.controls_sha256) == 1)
        receipt = replay(args.directory, args.controls_sha256[0])
        print(json.dumps(receipt, sort_keys=True, allow_nan=False))
        return 0
    except (ValueError, OSError, UnicodeError, TypeError, KeyError, IndexError, RecursionError, OverflowError):
        print('error: paired_routing_replay_rejected', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
