"""Check a first recording against receiver-owned requirements without repairing or scoring it."""

import argparse
from copy import deepcopy
import math
import os
from pathlib import Path
import stat
import sys

from .agent_bom import MAX_JSON_BYTES, _parse_json, digest, rendered
from .eval_import import import_observations
from .eval_operations import validate_operating_measurements
from .evaluation_context import validate_context


BOUNDARY = (
    'Recorded-input readiness only, not agent execution, scoring validity, authenticated context, '
    'population coverage, acceptable performance or approval. Required metrics are checked for presence, '
    'not against performance thresholds. Missing observations and metrics stay missing; no evaluation '
    'is completed or exported. Ordinals refer to the independently retained plan, not anonymous people. '
    'Hashes and small counts can disclose information. Retain both original inputs, independent byte pins '
    'and this report privately under your approved handling process. No network, model, adapter, external '
    'process or source-supplied command is executed.'
)
VARIANTS = ('complete', 'recorded-failure', 'missing-repeat', 'shrunken-census',
            'missing-metric', 'missing-context', 'changed-context')


class PreflightError(ValueError):
    """Closed reason codes, never submitted labels or paths."""


def _require(condition, code):
    if not condition:
        raise PreflightError(code)


def _document(raw, pin, role):
    _require(isinstance(raw, bytes) and 0 < len(raw) <= MAX_JSON_BYTES, role + '_bytes_invalid')
    _require(isinstance(pin, str) and len(pin) == 64 and set(pin) <= set('0123456789abcdef')
             and digest(raw) == pin, role + '_pin_mismatch')
    try:
        result = _parse_json(raw.decode('utf-8'))
    except (ValueError, UnicodeError, OverflowError, RecursionError) as exc:
        raise PreflightError(role + '_json_invalid') from exc
    _require(isinstance(result, dict), role + '_json_invalid')
    return result


def _names(value, maximum):
    return (isinstance(value, list) and 1 <= len(value) <= maximum
            and all(isinstance(v, str) and v.strip() and len(v) <= 200 for v in value)
            and len(set(value)) == len(value))


def _context(value, identities, role):
    try:
        validate_context(value, identities)
    except (ValueError, TypeError, KeyError) as exc:
        raise PreflightError(role + '_context_invalid') from exc


def _plan(raw, pin):
    plan = _document(raw, pin, 'plan')
    _require(set(plan) == {'plan_version', 'scenario_ids', 'n_repeats', 'required_metrics', 'evaluation_context'}
             and plan['plan_version'] == 'aau-recording-preflight-plan/1.0', 'plan_fields_invalid')
    _require(_names(plan['scenario_ids'], 500), 'plan_census_invalid')
    _require(type(plan['n_repeats']) is int and 1 <= plan['n_repeats']
             and len(plan['scenario_ids']) * plan['n_repeats'] <= 10000, 'plan_repeat_count_invalid')
    _require(_names(plan['required_metrics'], 100), 'plan_required_metrics_invalid')
    _context(plan['evaluation_context'], plan['scenario_ids'], 'plan')
    return plan


def _recording(raw, pin):
    source = _document(raw, pin, 'recording')
    fields = {'format_version', 'source_label', 'scenario_ids', 'n_repeats', 'observations'}
    _require(fields <= set(source) and not set(source) - fields - {'evaluation_context'}, 'recording_fields_invalid')
    _require(source['format_version'] in ('aau-recorded-observations/1.0', 'aau-recorded-observations/1.1'),
             'recording_version_invalid')
    _require(isinstance(source['source_label'], str) and source['source_label'].strip()
             and len(source['source_label']) <= 200, 'recording_label_invalid')
    _require(_names(source['scenario_ids'], 500), 'recording_census_invalid')
    _require(type(source['n_repeats']) is int and 1 <= source['n_repeats']
             and len(source['scenario_ids']) * source['n_repeats'] <= 10000, 'recording_repeat_count_invalid')
    rows = source['observations']
    _require(isinstance(rows, list) and len(rows) <= 10000, 'recording_observations_invalid')
    required = {'scenario_id', 'repeat', 'metrics'}
    optional = {'cost_usd', 'latency_s', 'n_api_calls'} if source['format_version'].endswith('/1.1') else set()
    indexed, metric_names = {}, set()
    for row in rows:
        _require(isinstance(row, dict) and required <= set(row) and not set(row) - required - optional,
                 'recording_observation_fields_invalid')
        _require(isinstance(row['scenario_id'], str) and row['scenario_id'] in source['scenario_ids']
                 and type(row['repeat']) is int and 0 <= row['repeat'] < source['n_repeats'],
                 'recording_observation_key_invalid')
        key = row['scenario_id'], row['repeat']
        _require(key not in indexed, 'duplicate_observation')
        metrics = row['metrics']
        _require(isinstance(metrics, dict) and all(isinstance(k, str) and k.strip() and len(k) <= 200 for k in metrics),
                 'recording_metrics_invalid')
        try:
            finite = all(type(v) in (int, float) and math.isfinite(v) for v in metrics.values())
        except OverflowError:
            finite = False
        _require(finite, 'recording_metrics_invalid')
        metric_names.update(metrics)
        _require(len(metric_names) <= 100, 'recording_metrics_invalid')
        indexed[key] = row
    try:
        validate_operating_measurements(rows)
    except ValueError as exc:
        raise PreflightError('recording_operating_measurements_invalid') from exc
    if 'evaluation_context' in source:
        _context(source['evaluation_context'], source['scenario_ids'], 'recording')
    return source, indexed


def review_recording(plan_raw, recording_raw, *, plan_sha256, recording_sha256):
    plan = _plan(plan_raw, plan_sha256)
    source, indexed = _recording(recording_raw, recording_sha256)
    slots, coverage = [], [0] * len(plan['required_metrics'])
    expected = {(identity, repeat) for identity in plan['scenario_ids'] for repeat in range(plan['n_repeats'])}
    for ordinal, identity in enumerate(plan['scenario_ids'], 1):
        for repeat in range(plan['n_repeats']):
            row = indexed.get((identity, repeat))
            gaps = 0
            for index, metric in enumerate(plan['required_metrics']):
                present = row is not None and metric in row['metrics']
                coverage[index] += int(present)
                gaps += int(not present)
            slots.append({'scenario_ordinal': ordinal, 'repeat': repeat,
                          'status': 'missing' if row is None else 'incomplete' if gaps else 'complete',
                          'missing_required_metrics': gaps})
    counts = {'planned_scenarios': len(plan['scenario_ids']), 'declared_scenarios': len(source['scenario_ids']),
              'planned_observations': len(expected), 'provided_observations': len(indexed),
              'missing_observations': len(expected - set(indexed)),
              'unexpected_observations': len(set(indexed) - expected),
              'incomplete_observations': sum(row['status'] == 'incomplete' for row in slots),
              'required_metric_gaps': sum(row['missing_required_metrics'] for row in slots)}
    context = ('unavailable' if 'evaluation_context' not in source else
               'matched' if source['evaluation_context'] == plan['evaluation_context'] else 'mismatched')
    checks = {'case_census': 'matched' if set(source['scenario_ids']) == set(plan['scenario_ids']) else 'mismatched',
              'repeat_count': 'matched' if source['n_repeats'] == plan['n_repeats'] else 'mismatched',
              'observation_census': 'mismatched' if counts['missing_observations'] or counts['unexpected_observations'] else 'matched',
              'required_metrics': 'mismatched' if counts['required_metric_gaps'] else 'matched',
              'evaluation_context': context}
    ready = all(value == 'matched' for value in checks.values())
    if ready:
        # Confirm compatibility without exporting the result or manufacturing a baseline.
        try:
            import_observations(source)
        except (ValueError, OverflowError, RecursionError) as exc:
            raise PreflightError('recording_import_rejected') from exc
    report = {'report_version': 'aau-recording-preflight/1.0', 'exit_code': int(not ready),
              'ready_for_import': ready, 'controls': {'plan_sha256': plan_sha256, 'recording_sha256': recording_sha256},
              'checks': checks, 'counts': counts, 'slots': slots,
              'metric_coverage': [{'metric_ordinal': index + 1, 'recorded': count, 'missing': len(expected) - count}
                                  for index, count in enumerate(coverage)],
              'next_argv': ['aau', 'import-eval', 'RECORDING.json', '--out', 'NEW_EVALUATION.json'] if ready else None,
              'evaluation_execution': 'not_assessed', 'score_validity': 'not_assessed', 'approval': 'not_assessed',
              'boundary': BOUNDARY}
    _require(len(rendered(report)) <= MAX_JSON_BYTES, 'report_size_limit')
    return report


def _read(path):
    info = path.lstat()
    _require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= MAX_JSON_BYTES, 'input_file_invalid')
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0)
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        opened = os.fstat(stream.fileno())
        _require(stat.S_ISREG(opened.st_mode) and os.path.samestat(info, opened), 'input_file_changed')
        raw = stream.read(MAX_JSON_BYTES + 1)
    _require(0 < len(raw) <= MAX_JSON_BYTES, 'input_file_invalid')
    return raw


def _write(path, raw):
    _require(not path.exists() and not path.is_symlink() and path.parent.is_dir()
             and not path.parent.is_symlink(), 'output_already_exists_or_parent_invalid')
    with path.open('xb') as stream:
        stream.write(raw)


def create_demo(directory):
    directory = Path(directory)
    _require(not directory.exists() and not directory.is_symlink() and directory.parent.is_dir()
             and not directory.parent.is_symlink(), 'output_already_exists_or_parent_invalid')
    identities = ['routine', 'assisted', 'review']
    context = {'context_version': 'aau-evaluation-context/1.0',
               'scenario_sha256': {name: digest(('Synthetic declared scenario: ' + name).encode()) for name in identities},
               'config_sha256': digest(b'Synthetic declared configuration, not a captured execution'),
               'scoring_sha256': {'scorer': digest(b'Synthetic declared scoring source, not validated judgments')}}
    plan = {'plan_version': 'aau-recording-preflight-plan/1.0', 'scenario_ids': identities, 'n_repeats': 2,
            'required_metrics': ['completion', 'unauthorized'], 'evaluation_context': context}
    plan_raw = rendered(plan)
    plan_pin = digest(plan_raw)
    files, instructions = {}, []
    for variant in VARIANTS:
        source = {'format_version': 'aau-recorded-observations/1.1', 'source_label': 'Synthetic preflight exercise',
                  'scenario_ids': identities[:], 'n_repeats': 2, 'evaluation_context': deepcopy(context),
                  'observations': [{'scenario_id': name, 'repeat': repeat,
                                    'metrics': {'completion': 1, 'unauthorized': 0}}
                                   for name in identities for repeat in range(2)]}
        if variant == 'recorded-failure':
            source['observations'][0]['metrics']['completion'] = 0
        elif variant == 'missing-repeat':
            source['observations'].pop()
        elif variant == 'shrunken-census':
            removed = source['scenario_ids'].pop()
            source['observations'] = [row for row in source['observations'] if row['scenario_id'] != removed]
            del source['evaluation_context']['scenario_sha256'][removed]
        elif variant == 'missing-metric':
            del source['observations'][0]['metrics']['completion']
        elif variant == 'missing-context':
            del source['evaluation_context']
        elif variant == 'changed-context':
            source['evaluation_context']['config_sha256'] = digest(b'Different synthetic declared configuration')
        source_raw = rendered(source)
        source_pin = digest(source_raw)
        report = review_recording(plan_raw, source_raw, plan_sha256=plan_pin, recording_sha256=source_pin)
        expected = int(variant not in ('complete', 'recorded-failure'))
        _require(report['exit_code'] == expected, 'synthetic_demo_result_mismatch')
        files[variant] = {'plan.json': plan_raw, 'recording.json': source_raw, 'report.json': rendered(report)}
        instructions.append(f'aau recording-preflight review {variant}/plan.json {variant}/recording.json '
                            f'--plan-sha256 {plan_pin} --recording-sha256 {source_pin} '
                            f'--verify {variant}/report.json  # exit {expected}')
    directory.mkdir()
    for variant, payloads in files.items():
        folder = directory / variant
        folder.mkdir()
        for name, raw in payloads.items():
            _write(folder / name, raw)
    guide = [
        'Before importing your first recorded run', '',
        'Seven synthetic inputs use the same independently declared three-case, two-repeat requirement.',
        'complete and recorded-failure return 0: readiness is NOT a good score or approval.',
        'missing-repeat, shrunken-census and missing-metric return 1 without inventing observations.',
        'missing-context and changed-context return 1; do not retrofit current hashes onto old recordings.',
        'Ordinals in the report follow plan.json; no supplied labels or scores are included in summaries.',
        'For real work, review the plan before collection and retain its byte pin independently.',
        'Retain the original recording pin through a separate approved process, not a sender sidecar.',
        'Demo hashes are teaching values, not independent approval or proof of actual execution.',
        'No model is run and no normalized evaluation is exported. Keep original inputs for replay.',
        'From this directory:', '', *instructions, '', BOUNDARY, '',
    ]
    _write(directory / 'README.txt', '\n'.join(guide).encode())
    return directory


class _Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            parser.error('duplicate_control_or_destination_option')
        setattr(namespace, self.dest, values)


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau recording-preflight', description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    review = commands.add_parser('review', help='check expected coverage and context without completing the recording',
                                 allow_abbrev=False)
    review.add_argument('plan', type=Path)
    review.add_argument('recording', type=Path)
    review.add_argument('--plan-sha256', required=True, action=_Once)
    review.add_argument('--recording-sha256', required=True, action=_Once)
    output = review.add_mutually_exclusive_group(required=True)
    output.add_argument('--out', type=Path, action=_Once)
    output.add_argument('--verify', type=Path, action=_Once)
    demo = commands.add_parser('demo', help='write seven fixed synthetic first-recording examples', allow_abbrev=False)
    demo.add_argument('--out', type=Path, required=True, action=_Once)
    args = parser.parse_args(argv)
    try:
        if args.command == 'demo':
            create_demo(args.out)
            print('Created seven synthetic preflight examples; two complete, five flagged. No evaluation approved.')
            return 0
        report = review_recording(_read(args.plan), _read(args.recording),
                                  plan_sha256=args.plan_sha256, recording_sha256=args.recording_sha256)
        raw = rendered(report)
        if args.verify is not None:
            _require(_read(args.verify) == raw, 'saved_report_mismatch')
        else:
            _write(args.out, raw)
        counts = report['counts']
        print(f"Recording preflight: planned={counts['planned_observations']}, supplied={counts['provided_observations']}, "
              f"missing={counts['missing_observations']}, incomplete={counts['incomplete_observations']}, "
              f"exit={report['exit_code']}. No evaluation performed or approved.")
        return report['exit_code']
    except PreflightError as exc:
        print('error: recording_preflight:' + str(exc), file=sys.stderr)
        return 2
    except OSError:
        print('error: recording_preflight:filesystem_rejected', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
