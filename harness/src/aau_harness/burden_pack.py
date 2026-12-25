"""Reconcile baseline and candidate service journeys without discarding unfinished cases."""

import argparse
from pathlib import Path
import sys

from .agent_bom import MAX_JSON_BYTES, digest, rendered
from .artifact_review import read_input
from .burden_review import review_burden, validate_plan
from .inspect_pack import _capture


INPUTS = ('plan.json', 'baseline.json', 'candidate.json')
FILES = {*INPUTS, 'report.json', 'review.html', 'manifest.json'}


def _payloads(plan_raw, baseline_raw, candidate_raw, pin):
    from .burden_html import render_review

    report = review_burden(plan_raw, baseline_raw, candidate_raw, plan_sha256=pin)
    files = dict(zip(INPUTS, (plan_raw, baseline_raw, candidate_raw)))
    files['report.json'] = rendered(report)
    files['review.html'] = render_review(report).encode('utf-8')
    files['manifest.json'] = rendered({'pack_version': 'aau-burden-pack/1.0',
                                      'files_sha256': {name: digest(data) for name, data in sorted(files.items())}})
    if any(len(raw) > MAX_JSON_BYTES for raw in files.values()):
        raise ValueError('burden packet member exceeds size limit')
    return report, files


def create_pack(plan_raw, baseline_raw, candidate_raw, directory, *, plan_sha256):
    directory = Path(directory)
    if directory.exists() or directory.is_symlink():
        raise ValueError('new destination required')
    report, files = _payloads(plan_raw, baseline_raw, candidate_raw, plan_sha256)
    directory.mkdir(parents=True, exist_ok=False)
    for name, raw in files.items():
        with (directory / name).open('xb') as stream:
            stream.write(raw)
    return report


def verify_pack(directory, *, plan_sha256):
    directory = Path(directory)
    files, dirs = _capture(directory)
    if dirs or set(files) != FILES:
        raise ValueError('expected the exact six-file inventory')
    report, expected = _payloads(*(files[k] for k in INPUTS), plan_sha256)
    if expected != files or _capture(directory) != (files, []):
        raise ValueError('burden packet does not recompute')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau burden-review', description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    demo = commands.add_parser('demo', help='create paired examples including abandoned journeys and unknown effort')
    demo.add_argument('--out', type=Path, required=True)
    create = commands.add_parser('create', help='compare two supplied ledgers using one complete case list')
    for name in ('plan', 'baseline', 'candidate'):
        create.add_argument(name, type=Path)
    create.add_argument('--out', type=Path, required=True)
    verify = commands.add_parser('verify', help='recompute all six members offline without executing supplied code')
    verify.add_argument('directory', type=Path)
    for command in (create, verify):
        command.add_argument('--plan-sha256', required=True, help='independently retained review-plan byte hash')
    args = parser.parse_args(argv)
    try:
        if args.command == 'demo':
            from .burden_demo import create_demo
            create_demo(args.out)
            print('Synthetic service journeys created. No actual applicants or service outcomes were measured.')
            return 0
        if args.command == 'create':
            plan = read_input(args.plan, MAX_JSON_BYTES)
            validate_plan(plan, args.plan_sha256)
            report = create_pack(plan, read_input(args.baseline, MAX_JSON_BYTES),
                                 read_input(args.candidate, MAX_JSON_BYTES), args.out, plan_sha256=args.plan_sha256)
        else:
            report = verify_pack(args.directory, plan_sha256=args.plan_sha256)
        scope = report['scopes'][0]
        paired = scope['paired']
        print(f"{report['status']}: completed {scope['baseline']['completed']} vs "
              f"{scope['candidate']['completed']} of {scope['planned']}. "
              f"Planned active-time change: [{paired['active_delta_min_s']}, {paired['active_delta_max_s']}] "
              "seconds. Not a savings estimate.")
        return report['exit_code']
    except (ValueError, OSError, TypeError, KeyError, RecursionError, OverflowError):
        print('error: burden inputs, controls, output or replay rejected. No verified result.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
