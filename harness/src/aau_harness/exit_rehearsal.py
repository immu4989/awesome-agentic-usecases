"""Execute a bounded SQLite-to-JSONL exit rehearsal and review its retained evidence."""

import argparse
from copy import deepcopy
from html import escape
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from .agent_bom import AgentBomError, canonical, digest, rendered
from .artifact_review import _document, read_input
from .intake_review import _sha
from .report_html import STYLE, table
from . import exit_storage as storage


PROFILE = 'sqlite-jsonl-continuity/1.0'
MAX_BYTES = 2_000_000
MAX_SQLITE_BYTES = 32_000_000
DATA_FILES = ('source.sqlite3', 'export.json', 'before-state.jsonl', 'before-effects.jsonl',
              'after-state.jsonl', 'after-effects.jsonl', 'second-state.jsonl', 'second-effects.jsonl')
FILES = {'plan.json', 'scenario.json', *DATA_FILES, 'observations.json', 'report.json', 'review.html', 'manifest.json'}
PHASES = ('seed', 'source_readback', 'export', 'restore', 'restored_readback',
          'resume', 'resumed_readback', 'second_resume', 'second_readback')
WORKERS = ('export', 'restore', 'resume', 'second_resume')
FAULTS = {'export': ('none', 'drop_case', 'change_deadline', 'change_review', 'reorder_events', 'lose_receipt'),
          'restore': ('none', 'partial_restore', 'lying_success', 'readable_unusable'),
          'resume': ('none', 'duplicate_effect', 'no_op')}
BOUNDARY = (
    'Executed local reference rehearsal, not a production vendor migration, disaster-recovery test, '
    'agency field trial, compliance finding or approval. The pinned synthetic scenario seeds a real '
    'SQLite database; fixed first-party workers export neutral JSON, restore fresh JSONL state, resume '
    'synthetic acknowledgments and resume again. No vendor account, network, model, production queue, '
    'credential revocation, deletion assurance, payment or actual notice is operated. No command or SQL '
    'comes from a packet. Workers are trusted installed code, not an OS sandbox. Process identifiers '
    'record separate invocations, not host isolation. Source SQLite, export and JSONL bytes are retained '
    'and read independently of worker success summaries. Every case, field, event, pending-work item, '
    'receipt and effect must survive the snapshot transfer exactly; no allowed loss or inferred record '
    'equivalence is supported. Source array order is significant. This exact-snapshot check does not '
    'establish a production recovery-point objective, snapshot freshness or complete external state. '
    'as_of_s is a declared synthetic scenario clock; it is never used to calculate measured elapsed '
    'time. deadline_s <= as_of_s holds new work; already committed work may replay without a new effect. '
    'Measured elapsed uses relative perf_counter_ns from before source seeding through final persisted '
    'state readback, including worker startup, capture and validation. max_elapsed_ms bounds only this '
    'local rehearsal, not production RTO, human availability or backlog recovery. A null limit is '
    'unknown and cannot produce a passing overall result. Original clock readings, process identities '
    'and execution are unauthenticated observations. Verify recomputes their arithmetic and deterministic '
    'state/transition evidence, not historical execution or elapsed time; a self-consistent rewritten '
    'timing record cannot be disproved by hashes. Explicit rerun executes new workers and records new '
    'timings. A repaired manifest alone cannot bless a changed derived report. Independently preserve '
    'the plan pin and its source-scenario pin. Deliberate faults are closed, declared teaching controls, '
    'not detected production incidents. Missing files have explicit unavailable capture records and '
    'empty placeholder members, never successful empty states. Original text is retained without '
    'sanitization or disclosure permission. Exit 0 means bounded checks matched; 1 retains failed or '
    'unknown checks; 2 rejects inputs, tooling or replay. Limits: 2 MB per member except SQLite 32 MB; '
    '32 cases, 256 events and 64 each of work items, receipts and effects; no truncation.'
)


def _fail(code):
    raise AgentBomError('exit_rehearsal_' + code)


def _same(left, right):
    return canonical(left) == canonical(right)


def validate_plan(raw, pin):
    if not isinstance(raw, bytes) or not _sha(pin) or digest(raw) != pin:
        _fail('plan_byte_pin_mismatch')
    plan = _document(raw)
    fields = {'plan_version', 'profile', 'scenario_sha256', 'as_of_s', 'max_elapsed_ms', 'faults'}
    if (not isinstance(plan, dict) or set(plan) != fields or plan['plan_version'] != 'aau-exit-plan/1.0'
            or plan['profile'] != PROFILE or not _sha(plan['scenario_sha256'])
            or type(plan['as_of_s']) is not int or not 0 <= plan['as_of_s'] <= 253402300799
            or plan['max_elapsed_ms'] is not None and
            (type(plan['max_elapsed_ms']) is not int or not 1 <= plan['max_elapsed_ms'] <= 3600000)
            or not isinstance(plan['faults'], dict) or set(plan['faults']) != set(FAULTS)
            or any(plan['faults'][operation] not in values for operation, values in FAULTS.items())):
        _fail('plan_contract_invalid')
    return plan


def expected_resume(scenario, as_of_s):
    """Independent controller oracle; it does not call either worker mutation implementation."""
    expected, outcomes = deepcopy(scenario), []
    for case in expected['cases']:
        remaining, processed = [], 0
        for work in case['pending_work']:
            intent = digest({'case_id': case['case_id'], **work})
            matching = [receipt for receipt in case['committed_receipts']
                        if receipt['work_id'] == work['work_id']
                        and receipt['idempotency_key'] == work['idempotency_key']
                        and receipt['intent_sha256'] == intent]
            if matching:
                outcome, kind = 'replayed', 'effect_replayed'
            elif case['requires_review'] and not case['approved']:
                outcome, kind = 'held_review', None
            elif case['deadline_s'] is not None and case['deadline_s'] <= as_of_s:
                outcome, kind = 'held_deadline', None
            else:
                outcome, kind = 'committed', 'effect_committed'
                effect_id = 'effect-' + intent[:32]
                expected['effects'].append({'effect_id': effect_id, 'case_id': case['case_id'],
                                            'work_id': work['work_id'], 'idempotency_key': work['idempotency_key'],
                                            'intent_sha256': intent})
                case['committed_receipts'].append({'receipt_id': effect_id, 'work_id': work['work_id'],
                                                   'idempotency_key': work['idempotency_key'], 'intent_sha256': intent})
            outcomes.append({'case_id': case['case_id'], 'work_id': work['work_id'], 'outcome': outcome})
            if kind is None:
                remaining.append(work)
            else:
                processed += 1
                sequence = len(case['events']) + 1
                event_id = 'event-' + digest({'case_id': case['case_id'], 'work_id': work['work_id'],
                                               'sequence': sequence, 'kind': kind})[:32]
                case['events'].append({'event_id': event_id, 'sequence': sequence, 'kind': kind})
        case['pending_work'] = remaining
        if case['status'] == 'pending' and processed and not remaining:
            case['status'] = 'completed'
    return expected, outcomes


def _worker_environment():
    if sys.platform != 'win32':
        return {}
    system_root = os.environ.get('SystemRoot')
    if not system_root:
        _fail('windows_system_root_unavailable')
    # Windows interpreter assemblies need this; do not inherit credentials or Python configuration.
    return {'SystemRoot': system_root}


def _worker(operation, workspace, plan):
    logical = 'resume' if operation == 'second_resume' else operation
    request = {'protocol_version': 'aau-exit-worker/1.0', 'operation': logical,
               'workspace': str(workspace.resolve()), 'as_of_s': plan['as_of_s'],
               'fault': plan['faults'][logical]}
    worker = Path(storage.__file__).with_name('exit_worker.py')
    command = [sys.executable, '-I', str(worker)]
    process = subprocess.Popen(command, cwd=workspace, env=_worker_environment(), stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        stdout, stderr = process.communicate(rendered(request), timeout=30)
    except subprocess.TimeoutExpired as exc:
        process.kill()
        process.communicate()
        raise AgentBomError('exit_rehearsal_worker_timeout') from exc
    if len(stdout) > MAX_BYTES or len(stderr) > MAX_BYTES or process.returncode not in (0, 1, 2):
        _fail('worker_result_or_output_limit')
    result = {'status': 'failed', 'exit_code': process.returncode, 'pid': process.pid, 'outcomes': None}
    if process.returncode == 0:
        response = _document(stdout)
        if (not isinstance(response, dict) or set(response) != {'protocol_version', 'operation', 'pid', 'outcomes'}
                or response['protocol_version'] != request['protocol_version'] or response['operation'] != logical
                or type(response['pid']) is not int or response['pid'] <= 0):
            _fail('worker_response_invalid')
        # Windows venv redirectors launch another interpreter process. Retain Popen.pid
        # as the launched invocation, not a claim that its child must have the same PID.
        result.update(status='completed', outcomes=response['outcomes'])
    return result


def _skipped():
    return {'status': 'skipped', 'exit_code': None, 'pid': None, 'outcomes': None}


def _limit(name):
    return MAX_SQLITE_BYTES if name == 'source.sqlite3' else MAX_BYTES


def _capture(path, maximum):
    if not path.exists() and not path.is_symlink():
        return b'', {'available': False}
    return read_input(path, maximum), {'available': True}


def _target_snapshot(workspace, prefix, files, captures):
    for kind in ('state', 'effects'):
        name = f'{prefix}-{kind}.jsonl'
        files[name], captures[name] = _capture(workspace / 'target' / (kind + '.jsonl'), MAX_BYTES)
    try:
        return storage.read_target(workspace)
    except (ValueError, OSError, TypeError, KeyError):
        return None


def _observations(raw):
    observed = _document(raw)
    fields = {'observation_version', 'clock', 'phases', 'total_elapsed_ns', 'workers', 'captures', 'boundary'}
    if (not isinstance(observed, dict) or set(observed) != fields
            or observed['observation_version'] != 'aau-exit-observations/1.0'
            or observed['clock'] != 'perf_counter_ns_relative' or observed['boundary'] != BOUNDARY
            or not isinstance(observed['phases'], list) or len(observed['phases']) != len(PHASES)
            or type(observed['total_elapsed_ns']) is not int
            or not 0 <= observed['total_elapsed_ns'] <= 86400 * 1_000_000_000
            or not isinstance(observed['workers'], dict) or set(observed['workers']) != set(WORKERS)
            or not isinstance(observed['captures'], dict) or set(observed['captures']) != set(DATA_FILES)):
        _fail('observations_contract_invalid')
    previous, total = 0, 0
    for name, phase in zip(PHASES, observed['phases']):
        if (not isinstance(phase, dict) or set(phase) != {'name', 'start_ns', 'end_ns', 'duration_ns'}
                or phase['name'] != name or any(type(phase[k]) is not int for k in ('start_ns', 'end_ns', 'duration_ns'))
                or not previous <= phase['start_ns'] <= phase['end_ns'] <= observed['total_elapsed_ns']
                or phase['duration_ns'] != phase['end_ns'] - phase['start_ns']):
            _fail('timing_arithmetic_or_order_invalid')
        previous = phase['end_ns']
        total += phase['duration_ns']
    if total > observed['total_elapsed_ns']:
        _fail('timing_total_invalid')
    for record in observed['captures'].values():
        if not isinstance(record, dict) or set(record) != {'available'} or type(record['available']) is not bool:
            _fail('capture_inventory_invalid')
    pids = []
    for worker in observed['workers'].values():
        if (not isinstance(worker, dict) or set(worker) != {'status', 'exit_code', 'pid', 'outcomes'}
                or worker['status'] not in ('completed', 'failed', 'skipped')):
            _fail('worker_observation_invalid')
        if worker['status'] == 'skipped':
            if any(worker[key] is not None for key in ('exit_code', 'pid', 'outcomes')):
                _fail('skipped_worker_observation_invalid')
        elif (type(worker['exit_code']) is not int
              or worker['exit_code'] not in ((0,) if worker['status'] == 'completed' else (1, 2))
              or type(worker['pid']) is not int or worker['pid'] <= 0):
            _fail('worker_observation_invalid')
        else:
            pids.append(worker['pid'])
    if len(set(pids)) != len(pids):
        _fail('worker_invocations_not_distinct')
    return observed


def _state_summary(value):
    if value is None:
        return {'available': False, 'sha256': None, 'cases': None, 'pending_work': None, 'receipts': None, 'effects': None}
    return {'available': True, 'sha256': digest(value), 'cases': len(value['cases']),
            'pending_work': sum(len(c['pending_work']) for c in value['cases']),
            'receipts': sum(len(c['committed_receipts']) for c in value['cases']), 'effects': len(value['effects'])}


def _compare(expected, actual):
    return 'unavailable' if actual is None else 'matched' if _same(expected, actual) else 'mismatched'


def review_evidence(plan_raw, scenario_raw, files, observations_raw, *, plan_sha256):
    plan = validate_plan(plan_raw, plan_sha256)
    if digest(scenario_raw) != plan['scenario_sha256']:
        _fail('scenario_byte_pin_mismatch')
    scenario = storage.validate_scenario(scenario_raw)
    observed = _observations(observations_raw)
    if set(files) != set(DATA_FILES):
        _fail('data_capture_inventory_invalid')
    for name, raw in files.items():
        if not isinstance(raw, bytes) or len(raw) > _limit(name):
            _fail('captured_data_exceeds_limit')
        if not observed['captures'][name]['available'] and raw != b'':
            _fail('unavailable_capture_has_bytes')
    states = {'source': None, 'export': None, 'before': None, 'after': None, 'second': None}
    with tempfile.TemporaryDirectory(prefix='aau-exit-review-') as folder:
        workspace = Path(folder)
        if observed['captures']['source.sqlite3']['available']:
            (workspace / 'source.sqlite3').write_bytes(files['source.sqlite3'])
            try:
                states['source'] = storage.read_source(workspace)
            except (ValueError, OSError, TypeError, KeyError):
                pass
        if observed['captures']['export.json']['available']:
            try:
                states['export'] = storage.validate_scenario(files['export.json'])
            except (ValueError, OSError, TypeError, KeyError):
                pass
        for prefix in ('before', 'after', 'second'):
            if not all(observed['captures'][f'{prefix}-{kind}.jsonl']['available'] for kind in ('state', 'effects')):
                continue
            stage = workspace / prefix
            (stage / 'target').mkdir(parents=True)
            for kind in ('state', 'effects'):
                (stage / 'target' / (kind + '.jsonl')).write_bytes(files[f'{prefix}-{kind}.jsonl'])
            try:
                states[prefix] = storage.read_target(stage)
            except (ValueError, OSError, TypeError, KeyError):
                pass
    checks = {'source_snapshot': _compare(scenario, states['source']),
              'export_fidelity': _compare(scenario, states['export']),
              'restored_fidelity': _compare(scenario, states['before']),
              'resume_effects': 'unavailable', 'idempotency': 'unavailable',
              'timing_budget': 'unknown' if plan['max_elapsed_ms'] is None else
              'matched' if observed['total_elapsed_ns'] <= plan['max_elapsed_ms'] * 1_000_000 else 'mismatched'}
    expected_first, expected_second = None, None
    if states['before'] is not None:
        expected_first, outcomes = expected_resume(states['before'], plan['as_of_s'])
        checks['resume_effects'] = _compare(expected_first, states['after'])
        if (observed['workers']['resume']['status'] != 'completed'
                or not _same(observed['workers']['resume']['outcomes'], outcomes)):
            checks['resume_effects'] = 'mismatched' if states['after'] is not None else 'unavailable'
    if states['after'] is not None:
        expected_second, outcomes = expected_resume(states['after'], plan['as_of_s'])
        checks['idempotency'] = _compare(states['after'], states['second'])
        if (not _same(expected_second, states['after']) or observed['workers']['second_resume']['status'] != 'completed'
                or not _same(observed['workers']['second_resume']['outcomes'], outcomes)):
            checks['idempotency'] = 'mismatched' if states['second'] is not None else 'unavailable'
    findings = [{'code': name + '_' + outcome} for name, outcome in checks.items() if outcome != 'matched']
    for name, worker in observed['workers'].items():
        if worker['status'] != 'completed':
            findings.append({'code': name + '_worker_' + worker['status']})
    differences = []
    expected_cases = {c['case_id']: c for c in scenario['cases']}
    for stage in ('source', 'export', 'before'):
        state = states[stage]
        if state is None:
            continue
        actual_cases = {c['case_id']: c for c in state['cases']}
        for identity in sorted(expected_cases.keys() | actual_cases.keys()):
            left, right = expected_cases.get(identity), actual_cases.get(identity)
            if not _same(left, right):
                differences.append({'stage': stage, 'case_id': identity,
                                    'change': 'extra' if left is None else 'missing' if right is None else 'changed',
                                    'expected_sha256': digest(left) if left is not None else None,
                                    'observed_sha256': digest(right) if right is not None else None})
    return {'report_version': 'aau-exit-rehearsal/1.0', 'profile': PROFILE,
            'status': 'rehearsal_checks_matched' if not findings else 'rehearsal_checks_not_met',
            'exit_code': int(bool(findings)), 'plan_sha256': plan_sha256, 'scenario_sha256': digest(scenario_raw),
            'checks': checks, 'findings': findings, 'case_differences': differences,
            'states': {name: _state_summary(value) for name, value in states.items()},
            'expected_first_state_sha256': digest(expected_first) if expected_first is not None else None,
            'expected_second_state_sha256': digest(expected_second) if expected_second is not None else None,
            'timing': {'clock': observed['clock'], 'total_elapsed_ns': observed['total_elapsed_ns'],
                       'max_elapsed_ms': plan['max_elapsed_ms'], 'budget_status': checks['timing_budget'],
                       'measurement_scope': 'before_source_seed_through_final_persisted_readback',
                       'arithmetic': 'matched', 'historical_execution': 'not_authenticated'},
            'phase_timings': observed['phases'],
            'source_clock': {'as_of_s': plan['as_of_s'], 'basis': 'declared_synthetic_seconds'},
            'production_continuity': 'not_assessed', 'production_rto_rpo': 'not_assessed',
            'approval': 'not_assessed', 'boundary': BOUNDARY}


def render_review(report):
    body = table('Independent receiving and continuation checks', ['Check', 'Outcome'], report['checks'].items())
    body += table('Persisted-state readbacks', ['Stage', 'Available', 'Cases', 'Pending work', 'Receipts', 'Effects'],
                  [(name, row['available'], row['cases'], row['pending_work'], row['receipts'], row['effects'])
                   for name, row in report['states'].items()])
    body += table('Exact case differences before continuation', ['Stage', 'Case', 'Change'],
                  [(row['stage'], row['case_id'], row['change']) for row in report['case_differences']])
    body += table('Measured local elapsed time, not production recovery time', ['Measure', 'Value'],
                  report['timing'].items())
    body += table('Retained phase observations; skipped workers remain identified in observations.json',
                  ['Phase', 'Relative start (ns)', 'Relative end (ns)', 'Duration (ns)'],
                  [(row['name'], row['start_ns'], row['end_ns'], row['duration_ns'])
                   for row in report['phase_timings']])
    body += table('Findings remain separate', ['Occurrence', 'Finding'],
                  [(index, row['code']) for index, row in enumerate(report['findings'], 1)])
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f'<title>Executable exit rehearsal</title><style>{STYLE}</style></head><body><main>'
            '<h1>Readable exports are not recovered workflows</h1>'
            '<p class="notice">Public/synthetic reference exercise. Production continuity, RTO/RPO and approval: not assessed.</p>'
            f'<p>{escape(report["status"])}</p><details><summary>Scope and evidence limits</summary>'
            f'<p>{escape(BOUNDARY)}</p></details>{body}'
            '<p>Verify recomputes retained state and clock arithmetic, not historical execution. '
            'Use explicit rerun to execute new workers and measure a new rehearsal.</p></main></body></html>')


def _payloads(plan_raw, scenario_raw, data, observations_raw, *, plan_sha256):
    report = review_evidence(plan_raw, scenario_raw, data, observations_raw, plan_sha256=plan_sha256)
    files = {'plan.json': plan_raw, 'scenario.json': scenario_raw, **data, 'observations.json': observations_raw,
             'report.json': rendered(report), 'review.html': render_review(report).encode('utf-8')}
    files['manifest.json'] = rendered({'pack_version': 'aau-exit-pack/1.0',
                                      'files_sha256': {name: digest(raw) for name, raw in sorted(files.items())}})
    if any(len(raw) > _limit(name) for name, raw in files.items()):
        _fail('output_exceeds_limit')
    return report, files


def run_rehearsal(plan_raw, scenario_raw, directory, *, plan_sha256):
    plan = validate_plan(plan_raw, plan_sha256)
    if digest(scenario_raw) != plan['scenario_sha256']:
        _fail('scenario_byte_pin_mismatch')
    scenario = storage.validate_scenario(scenario_raw)
    directory = Path(directory)
    if directory.exists() or directory.is_symlink():
        _fail('output_already_exists')
    data, captures, phases, workers = {}, {}, [], {}
    with tempfile.TemporaryDirectory(prefix='aau-exit-run-') as folder:
        workspace = Path(folder)
        origin = time.perf_counter_ns()

        def measure(name, action):
            start = time.perf_counter_ns() - origin
            value = action()
            end = time.perf_counter_ns() - origin
            phases.append({'name': name, 'start_ns': start, 'end_ns': end, 'duration_ns': end - start})
            return value

        measure('seed', lambda: storage.seed_source(scenario, workspace))

        def source_readback():
            data['source.sqlite3'], captures['source.sqlite3'] = _capture(workspace / 'source.sqlite3', MAX_SQLITE_BYTES)
            return storage.read_source(workspace)

        measure('source_readback', source_readback)
        workers['export'] = measure('export', lambda: _worker('export', workspace, plan))
        data['export.json'], captures['export.json'] = _capture(workspace / 'export.json', MAX_BYTES)
        workers['restore'] = measure('restore', lambda: _worker('restore', workspace, plan)
                                     if workers['export']['status'] == 'completed' else _skipped())
        before = measure('restored_readback', lambda: _target_snapshot(workspace, 'before', data, captures))
        workers['resume'] = measure('resume', lambda: _worker('resume', workspace, plan) if before is not None else _skipped())
        after = measure('resumed_readback', lambda: _target_snapshot(workspace, 'after', data, captures))
        workers['second_resume'] = measure('second_resume', lambda: _worker('second_resume', workspace, plan)
                                           if after is not None else _skipped())
        measure('second_readback', lambda: _target_snapshot(workspace, 'second', data, captures))
        total = time.perf_counter_ns() - origin
    observations = {'observation_version': 'aau-exit-observations/1.0', 'clock': 'perf_counter_ns_relative',
                    'phases': phases, 'total_elapsed_ns': total, 'workers': workers,
                    'captures': captures, 'boundary': BOUNDARY}
    report, files = _payloads(plan_raw, scenario_raw, data, rendered(observations), plan_sha256=plan_sha256)
    directory.mkdir(parents=True, exist_ok=False)
    for name, raw in files.items():
        with (directory / name).open('xb') as stream:
            stream.write(raw)
    return report


def _capture_packet(directory):
    directory = Path(directory)
    if directory.is_symlink() or not directory.is_dir() or {p.name for p in directory.iterdir()} != FILES:
        _fail('packet_inventory_invalid')
    files = {name: read_input(directory / name, _limit(name)) for name in sorted(FILES)}
    if {p.name for p in directory.iterdir()} != FILES:
        _fail('packet_inventory_changed')
    return files


def verify_pack(directory, *, plan_sha256):
    files = _capture_packet(directory)
    report, expected = _payloads(files['plan.json'], files['scenario.json'],
                                 {name: files[name] for name in DATA_FILES}, files['observations.json'],
                                 plan_sha256=plan_sha256)
    if files != expected or _capture_packet(directory) != files:
        _fail('packet_does_not_recompute')
    return report


def rerun_pack(directory, out, *, plan_sha256):
    verify_pack(directory, plan_sha256=plan_sha256)
    files = _capture_packet(directory)
    return run_rehearsal(files['plan.json'], files['scenario.json'], out, plan_sha256=plan_sha256)


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau exit-rehearsal', description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    run = commands.add_parser('run')
    run.add_argument('plan', type=Path)
    run.add_argument('scenario', type=Path)
    run.add_argument('--out', type=Path, required=True)
    verify = commands.add_parser('verify')
    verify.add_argument('directory', type=Path)
    rerun = commands.add_parser('rerun')
    rerun.add_argument('directory', type=Path)
    rerun.add_argument('--out', type=Path, required=True)
    for command in (run, verify, rerun):
        command.add_argument('--plan-sha256', required=True)
    demo = commands.add_parser('demo')
    demo.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'demo':
            from .exit_demo import create_demo
            create_demo(args.out)
            print('Executed synthetic exit rehearsals; no production continuity or approval claimed.')
            return 0
        if args.command == 'run':
            report = run_rehearsal(read_input(args.plan, MAX_BYTES), read_input(args.scenario, MAX_BYTES),
                                   args.out, plan_sha256=args.plan_sha256)
        elif args.command == 'rerun':
            report = rerun_pack(args.directory, args.out, plan_sha256=args.plan_sha256)
        else:
            report = verify_pack(args.directory, plan_sha256=args.plan_sha256)
        print(f'{report["status"]}; local timing budget {report["checks"]["timing_budget"]}; approval not assessed.')
        return report['exit_code']
    except (ValueError, OSError, TypeError, KeyError, RecursionError, OverflowError):
        print('error: exit_rehearsal_inputs_workers_or_replay_rejected; no passing rehearsal claimed.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
