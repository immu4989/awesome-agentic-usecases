#!/usr/bin/env python3
"""Review a planned set of first attempts and retries without installing or running AAU."""

import argparse
from collections import Counter
from pathlib import Path
import sys

# Under -I -S the only additional import root is the trusted receiver tools folder.
TOOLS = str(Path(__file__).resolve().parent)
sys.path.insert(0, TOOLS)
try:
    import offline_trial as trial
    from verify_offline_kit import encoded, parse, read_regular, sha, valid_hash
finally:
    sys.path.pop(0)


ATTEMPTS = ('first', 'retry')
OUTCOMES = ('passed', 'failed', 'incomplete', 'missing', 'invalid', 'duplicate', 'wrong_runtime')
LIMIT = 128_000
BOUNDARY = (
    'A private review of supplied records, not a user study or an estimate of installation reliability. '
    'The plan fixes expected slots; the register assigns attempt order and byte pins. Keep both controls '
    'independently. The tool cannot authenticate a team, timing, first-attempt order, completeness of the '
    'register, kit or execution. A different file hash is not an independent participant. Exact repeats '
    'are withheld, even when identical bytes could have arisen independently. A retry never replaces a first '
    'attempt. Stage totals include only known durations from eligible first records, not retries, waiting '
    'between attempts, pending stages or total setup time. Pins and small cell counts can be sensitive. '
    'Conflicting kit evidence requires review even when individual records report success. '
    'No kit, subprocess, network, upload, external code or approval is involved.'
)


def _control(path, pin):
    if not valid_hash(pin):
        raise ValueError('invalid control pin')
    data = read_regular(Path(path), LIMIT)
    if sha(data) != pin:
        raise ValueError('control pin mismatch')
    return parse(data.decode('utf-8'))


def _controls(plan_path, register_path, plan_pin, register_pin):
    plan = _control(plan_path, plan_pin)
    if (set(plan) != {'plan_version', 'manifest_sha256', 'verifier_sha256', 'slots'}
            or plan['plan_version'] != 'aau-offline-cohort-plan/1.0'
            or not valid_hash(plan['manifest_sha256']) or not valid_hash(plan['verifier_sha256'])
            or not isinstance(plan['slots'], list) or not 1 <= len(plan['slots']) <= 100):
        raise ValueError('invalid plan')
    for number, slot in enumerate(plan['slots'], 1):
        if (not isinstance(slot, dict) or set(slot) != {'slot', 'platform', 'python'}
                or slot['slot'] != f'slot-{number:03d}'
                or slot['platform'] not in ('linux', 'win32', 'darwin', 'other')
                or not isinstance(slot['python'], list) or len(slot['python']) != 2
                or any(type(n) is not int or not 0 <= n <= 9999 for n in slot['python'])):
            raise ValueError('invalid target')
    register = _control(register_path, register_pin)
    if (set(register) != {'register_version', 'plan_sha256', 'entries'}
            or register['register_version'] != 'aau-offline-cohort-register/1.0'
            or register['plan_sha256'] != plan_pin or not isinstance(register['entries'], list)
            or len(register['entries']) != len(plan['slots'])):
        raise ValueError('invalid register')
    for slot, entry in zip(plan['slots'], register['entries']):
        if (not isinstance(entry, dict) or set(entry) != {'slot', 'first_sha256', 'retry_sha256'}
                or entry['slot'] != slot['slot']
                or any(entry[k] is not None and not valid_hash(entry[k]) for k in ('first_sha256', 'retry_sha256'))):
            raise ValueError('invalid entry')
    return plan, register['entries']


def _children(root, allowed):
    if root.is_symlink() or not root.is_dir():
        raise ValueError('ordinary directory required')
    present = set()
    for member in root.iterdir():
        if member.name not in allowed or member.is_symlink():
            raise ValueError('unexpected or linked evidence')
        present.add(member.name)
    return present


def _inventory(root, entries):
    expected = {entry['slot']: entry for entry in entries}
    present = {}
    for name in _children(root, expected):
        attempts = {key for key in ATTEMPTS if expected[name][key + '_sha256'] is not None}
        for attempt in _children(root / name, attempts):
            folder = root / name / attempt
            if _children(folder, {'trial.json'}):
                if not (folder / 'trial.json').is_file():
                    raise ValueError('ordinary receipt required')
                present[name, attempt] = sha(read_regular(folder / 'trial.json', 64_000))
    return present


def _attempt(root, plan, slot, attempt, pin, occurrences, present):
    if pin is None and attempt == 'retry':
        return {'status': 'not_requested'}, None
    if (slot['slot'], attempt) not in present:
        return {'status': 'missing'}, None
    if present[slot['slot'], attempt] != pin:
        return {'status': 'invalid', 'received_sha256': present[slot['slot'], attempt]}, None
    try:
        record = trial.verify_trial(root / slot['slot'] / attempt, manifest_sha256=plan['manifest_sha256'],
                                    verifier_sha256=plan['verifier_sha256'], trial_sha256=pin)
    except (ValueError, OSError, TypeError, OverflowError, RecursionError, KeyError):
        return {'status': 'invalid'}, None
    if occurrences[pin] > 1:
        return {'status': 'duplicate'}, None
    if record['platform'] != slot['platform'] or record['python_version'][:2] != slot['python']:
        return {'status': 'wrong_runtime'}, None
    stop = next((stage for stage in record['stages'] if stage['status'] != 'passed'), None)
    return {'status': record['status'], 'cleanup': record['cleanup'],
            'stopped_at': stop['name'] if stop else None, 'reason': stop['reason'] if stop else None}, record


def _stage_counts(first_records):
    results = []
    for index, name in enumerate(trial.STAGES):
        stages = [record['stages'][index] for record in first_records]
        counts = Counter(stage['status'] for stage in stages)
        elapsed = [stage['elapsed_ms'] for stage in stages if stage['elapsed_ms'] is not None]
        results.append({'stage': name, **{key: counts[key] for key in ('passed', 'failed', 'running', 'not_run')},
                        'timed': len(elapsed), 'observed_ms': sum(elapsed) if elapsed else None})
    return results


def review(plan_path, register_path, trials_path, *, plan_sha256, register_sha256):
    plan, entries = _controls(plan_path, register_path, plan_sha256, register_sha256)
    root = Path(trials_path)
    present = _inventory(root, entries)
    occurrences = Counter(entry[key + '_sha256'] for entry in entries for key in ATTEMPTS
                          if entry[key + '_sha256'] is not None)
    rows, first_records, kits = [], [], set()
    for slot, entry in zip(plan['slots'], entries):
        row = {'slot': slot['slot']}
        for name in ATTEMPTS:
            pin = entry[name + '_sha256']
            attempt, record = _attempt(root, plan, slot, name, pin, occurrences, present)
            if record is not None:
                if name == 'first':
                    first_records.append(record)
                kit = record['stages'][1]
                if kit['status'] == 'passed':
                    kits.add(tuple(sorted(kit['evidence'].items())))
            row[name] = attempt
        rows.append(row)
    if _inventory(root, entries) != present:
        raise ValueError('trial inventory changed')
    counts = {}
    for key in ATTEMPTS:
        observed = Counter(row[key]['status'] for row in rows)
        keys = OUTCOMES + (('not_requested',) if key == 'retry' else ())
        counts[key + '_counts'] = {state: observed[state] for state in keys}
    conflict = len(kits) > 1
    exit_code = int(conflict or any(row['first']['status'] != 'passed'
                                    or row['retry']['status'] not in ('passed', 'not_requested') for row in rows))
    return {
        'report_version': 'aau-offline-cohort/1.0', 'plan_sha256': plan_sha256, 'register_sha256': register_sha256,
        'exit_code': exit_code, 'planned': len(rows), **counts,
        'recovered': sum(row['first']['status'] == 'failed' and row['retry']['status'] == 'passed' for row in rows),
        'kit_evidence': 'conflicting' if conflict else 'consistent' if kits else 'unavailable',
        'eligible_first_records': len(first_records), 'first_stages': _stage_counts(first_records),
        'rows': rows, 'independence': 'not_assessed', 'approval': 'not_assessed', 'boundary': BOUNDARY,
    }


def _write(path, report, root):
    payload = encoded(report)
    if len(payload) > LIMIT or path.is_symlink() or path.resolve().is_relative_to(root.resolve()):
        raise ValueError('select a new report outside trials')
    with path.open('xb') as stream:
        stream.write(payload)


def _demo(root):
    sys.path.insert(0, TOOLS)
    try:
        from offline_cohort_demo import create_demo
    finally:
        sys.path.pop(0)
    create_demo(root)
    for variant, expected in [('all-first-passed', 0), ('recovered-with-missing', 1), ('repeated-receipt', 1)]:
        folder = root / variant
        plan, register, trials = folder / 'plan.json', folder / 'register.json', folder / 'trials'
        # Demo controls only. Real inputs always require the two independently supplied pins.
        report = review(plan, register, trials, plan_sha256=sha(read_regular(plan, LIMIT)),
                        register_sha256=sha(read_regular(register, LIMIT)))
        if report['exit_code'] != expected:
            raise ValueError('demo result differs')
        _write(folder / 'report.json', report, trials)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    demo = commands.add_parser('demo', allow_abbrev=False)
    demo.add_argument('--out', type=Path, required=True)
    for verb in ('review', 'verify'):
        cmd = commands.add_parser(verb, allow_abbrev=False)
        for key in ('plan', 'register', 'trials'):
            cmd.add_argument(key, type=Path)
        cmd.add_argument('--plan-sha256', required=True)
        cmd.add_argument('--register-sha256', required=True)
        cmd.add_argument('--out' if verb == 'review' else '--report', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'demo':
            _demo(args.out)
            print('Synthetic receipt reviews created. No installation or user study performed.')
            return 0
        report = review(args.plan, args.register, args.trials,
                        plan_sha256=args.plan_sha256, register_sha256=args.register_sha256)
        if args.command == 'review':
            _write(args.out, report, args.trials)
        elif read_regular(args.report, LIMIT) != encoded(report):
            raise ValueError('report changed')
        print(f"First attempts passed: {report['first_counts']['passed']} of {report['planned']}. "
              f"Failed then passed: {report['recovered']}. Kit evidence: {report['kit_evidence']}. "
              "Not independent reproduction or approval.")
        return report['exit_code']
    except (ValueError, OSError, TypeError, KeyError, OverflowError, RecursionError):
        print('error: cohort controls, layout, output or replay rejected. No verified review.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
