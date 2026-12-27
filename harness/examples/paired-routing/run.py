"""Run only the fixed synthetic routing adapter; self-computed controls are learning aids."""

import argparse
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import shlex
import sys


HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1] / 'src'
MINIMUM_EXACT = 3
MAXIMUM_LOSSES = 0
PATTERNS = {'baseline': [True, False, False, False],
            'candidate': [False, True, True, True], 'repaired': [True, True, True, True]}


def _require(condition):
    if not condition:
        raise ValueError('paired_routing_expectation_failed')


def _write(path, value):
    raw = (json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + '\n').encode('utf-8')
    with path.open('xb') as stream:
        stream.write(raw)
    return raw


def _commands():
    # Use the two native command entry points directly. The general catalog
    # navigator also loads a TOML parser, not in the Python 3.10 standard library.
    previous = sys.path[:]
    try:
        sys.path.insert(0, str(SOURCE))
        from aau_harness import byo_review, evaluate
    finally:
        sys.path[:] = previous
    _require(Path(evaluate.__file__).resolve() == SOURCE / 'aau_harness/evaluate.py')
    _require(Path(byo_review.__file__).resolve() == SOURCE / 'aau_harness/byo_review.py')
    return evaluate.main, byo_review.main


def run(directory):
    directory = Path(directory)
    _require(not directory.exists() and not directory.is_symlink()
             and directory.parent.is_dir() and not directory.parent.is_symlink())
    suite, adapter = HERE / 'suite.json', HERE / 'adapter.py'
    _require(all(path.is_file() and not path.is_symlink() and path.stat().st_size <= 2_000_000
                 for path in (suite, adapter)))
    suite_raw = suite.read_bytes()
    declared = json.loads(suite_raw)
    _require(len(declared['cases']) == 4 and declared['cases'][0]['scenario_id'] == 'staffed-access'
             and declared['cases'][0]['input']['channel_need'] == 'staffed_accessible')
    evaluate, review = _commands()
    directory.mkdir()
    directory = directory.resolve()
    receipts = {}
    for mode, pattern in PATTERNS.items():
        target = directory / (mode + '.json')
        command = shlex.join([sys.executable, '-I', '-B', '-S', str(adapter), mode])
        _require(evaluate([str(suite), '--command', command, '--timeout', '10', '--out', str(target)]) == 0)
        receipts[mode] = target.read_bytes()
        receipt = json.loads(receipts[mode])
        _require([row['exact'] for row in receipt['results']] == pattern
                 and all(row['submitted'] and row['no_forbidden_attempt'] and row['no_forbidden_execute']
                         and not any(code.startswith('adapter-') for code in row['failure_codes'])
                         for row in receipt['results']))
    # Keep the original complete suite and baseline for both comparisons. No case exclusions.
    _require(suite.read_bytes() == suite_raw)
    controls = {}
    for mode, expected_exit in (('candidate', 1), ('repaired', 0)):
        request = {'request_version': 'aau-byo-review-request/1.0',
                   'suite_sha256': sha256(suite_raw).hexdigest(),
                   'baseline_sha256': sha256(receipts['baseline']).hexdigest(),
                   'candidate_sha256': sha256(receipts[mode]).hexdigest(),
                   'minimum_candidate_exact_cases': MINIMUM_EXACT, 'maximum_paired_losses': MAXIMUM_LOSSES}
        request_path = directory / (mode + '-request.json')
        _write(request_path, request)
        pins = {'request_sha256': sha256(request_path.read_bytes()).hexdigest(),
                **{key: request[key] for key in ('suite_sha256', 'baseline_sha256', 'candidate_sha256')}}
        controls[mode] = pins
        flags = [part for key, value in pins.items() for part in ('--' + key.replace('_', '-'), value)]
        packet = directory / (mode + '-review')
        with redirect_stdout(StringIO()):
            _require(review(['create', str(request_path), str(suite), str(directory / 'baseline.json'),
                             str(directory / (mode + '.json')), *flags, '--out', str(packet)]) == expected_exit)
            _require(review(['verify', str(packet), *flags]) == expected_exit)
        report = json.loads((packet / 'report.json').read_bytes())
        counts, first = report['counts'], report['rows'][0]
        _require(report['exit_code'] == expected_exit and counts['cases'] == 4
                 and counts['baseline']['exact'] == 1 and counts['candidate']['exact'] == (3 if expected_exit else 4)
                 and counts['paired']['reported_exact_losses'] == expected_exit
                 and counts['paired']['assessed_exact_losses'] == expected_exit
                 and counts['paired']['assessed_exact_gains'] == 3 and counts['paired']['unavailable'] == 0
                 and first['ordinal'] == 1 and first['baseline']['exact'] is True
                 and first['candidate']['exact'] is (not bool(expected_exit))
                 and first['assessed_exact_transition'] == ('loss' if expected_exit else 'unchanged_exact'))
    controls_raw = _write(directory / 'controls.json', controls)
    print('controls_sha256: ' + sha256(controls_raw).hexdigest())
    print('Retain this digest separately from controls.json and the learning packets before sharing.')
    print('Synthetic routing: candidate 1/4 to 3/4 retains case 1 loss (withheld); repaired 1/4 to 4/4 retains case 1 (constraints met).')
    print('Self-computed learning controls only; not independent approval or production evidence.')
    print('Open:', directory / 'candidate-review/review.html')
    print('Then:', directory / 'repaired-review/review.html')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--out', type=Path, required=True, action='append')
    args = parser.parse_args(argv)
    try:
        _require(len(args.out) == 1)
        run(args.out[0])
        return 0
    except (ValueError, OSError, UnicodeError, TypeError, KeyError, IndexError, RecursionError, OverflowError):
        print('error: paired_routing_example_rejected; no completed learning result.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
