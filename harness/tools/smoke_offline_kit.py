#!/usr/bin/env python3
"""Explicitly install locally audited artifacts in a fresh no-index venv and test the offline path."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import venv

from build_offline_kit import create_kit
from verify_offline_kit import verify


def _trial_smoke(kit, pins, root):
    """Exercise the standalone receiver path without relying on a globally installed AAU."""
    receiver = root / 'receiver'
    receiver.mkdir()
    for name in ('offline_trial.py', 'offline_trial_evidence.py', 'offline_trial_steps.py', 'verify_offline_kit.py'):
        shutil.copyfile(Path(__file__).with_name(name), receiver / name)
    # Exercise only the four trusted files, with checkout imports and site packages unavailable.
    runner = [sys.executable, '-I', '-S', str(receiver / 'offline_trial.py')]
    plan = {'plan_version': 'aau-offline-cohort-plan/1.0', 'manifest_sha256': pins['manifest_sha256'],
            'verifier_sha256': pins['verifier_sha256'],
            'slots': [{'slot': 'slot-001', 'platform': sys.platform if sys.platform in ('win32', 'linux', 'darwin') else 'other',
                       'python': list(sys.version_info[:2])}]}
    plan_path = root / 'plan.json'
    plan_path.write_bytes(json.dumps(plan).encode())
    plan_pin = hashlib.sha256(plan_path.read_bytes()).hexdigest()
    incomplete = root / 'incomplete-transfer'
    incomplete.mkdir()
    for label, manifest, expected in (('wrong-kit', '0' * 64, 1), ('first', pins['manifest_sha256'], 1),
                                      ('approved-kit', pins['manifest_sha256'], 0)):
        output = root / label
        controls = ['--manifest-sha256', manifest, '--verifier-sha256', pins['verifier_sha256']]
        create = [*runner, 'run', incomplete if label == 'first' else kit, *controls,
                  '--allow-disposable-install', '--out', output]
        result = subprocess.run(create, cwd=root, timeout=300, capture_output=True)
        record = (output / 'trial.json').read_bytes()
        trial = json.loads(record)
        if result.returncode != expected or trial['exit_code'] != expected:
            raise RuntimeError('unexpected first-run diagnostic: ' + str([
                (s['name'], s['status'], s['reason']) for s in trial['stages']]))
        if expected == 1:
            if (trial['stages'][1]['status'] != 'failed'
                    or any(s['status'] != 'not_run' for s in trial['stages'][2:])):
                raise RuntimeError('rejected trial did not stop before environment creation')
        elif (trial['cleanup'] != 'removed' or len(trial['stages'][-1]['evidence']['check_ids']) != 9
              or any(s['status'] != 'passed' for s in trial['stages'])):
            raise RuntimeError('successful trial lost a stage, cleanup or a fixed expectation')
        check = [*runner, 'verify', output, *controls, '--trial-sha256', hashlib.sha256(record).hexdigest()]
        if subprocess.run(check, cwd=root, timeout=30, capture_output=True).returncode != expected:
            raise RuntimeError('trial verification lost the observed status')
    # Reconcile real receiver checkpoints under the same approved pins without another install.
    shutil.copyfile(Path(__file__).with_name('offline_cohort.py'), receiver / 'offline_cohort.py')
    trials = root / 'trials'
    entry = {'slot': 'slot-001'}
    for role, source in (('first', 'first'), ('retry', 'approved-kit')):
        entry[role + '_sha256'] = hashlib.sha256((root / source / 'trial.json').read_bytes()).hexdigest()
        shutil.copytree(root / source, trials / 'slot-001' / role)
    register = root / 'register.json'
    register.write_bytes(json.dumps({'register_version': 'aau-offline-cohort-register/1.0',
                                     'plan_sha256': plan_pin, 'entries': [entry]}).encode())
    args = [plan_path, register, trials, '--plan-sha256', plan_pin,
            '--register-sha256', hashlib.sha256(register.read_bytes()).hexdigest()]
    report_path = root / 'cohort.json'
    cohort = [sys.executable, '-I', '-S', str(receiver / 'offline_cohort.py')]
    for verb, option in (('review', '--out'), ('verify', '--report')):
        result = subprocess.run([*cohort, verb, *args, option, report_path], cwd=root, timeout=30, capture_output=True)
        if result.returncode != 1:
            raise RuntimeError('recovered trial must still have a failed first attempt')
    comparison = json.loads(report_path.read_bytes())
    if (comparison['recovered'] != 1 or comparison['first_counts']['failed'] != 1
            or comparison['retry_counts']['passed'] != 1 or comparison['rows'][0]['first']['stopped_at'] != 'kit'):
        raise RuntimeError('cohort did not retain the original rejected transfer')
    (trials / 'slot-001/retry/trial.json').write_bytes(b'{}')
    if subprocess.run([*cohort, 'verify', *args, '--report', report_path], cwd=root,
                      timeout=30, capture_output=True).returncode != 2:
        raise RuntimeError('altered retry was accepted during replay')


def smoke(project, sdist, wheel):
    if sys.version_info < (3, 11):
        raise ValueError('offline kit smoke requires Python 3.11+')
    with tempfile.TemporaryDirectory(prefix='aau-offline-install-') as temporary:
        root = Path(temporary)
        kit = root / 'kit'
        pins = create_kit(project, sdist, wheel, kit)
        verify(kit, manifest_sha256=pins['manifest_sha256'])
        _trial_smoke(kit, pins, root)
        environment = root / 'venv'
        venv.EnvBuilder(with_pip=True).create(environment)
        binary = environment / ('Scripts' if os.name == 'nt' else 'bin')
        python = binary / ('python.exe' if os.name == 'nt' else 'python')
        env = {key: value for key, value in os.environ.items() if key not in ('PYTHONPATH', 'PYTHONHOME')}
        env['PYTHONNOUSERSITE'] = '1'

        def run(args, expected=0):
            result = subprocess.run([str(x) for x in args], cwd=kit, env=env, capture_output=True, text=True, timeout=60)
            if result.returncode != expected:
                raise RuntimeError(f'offline kit smoke returned {result.returncode}, expected {expected}: '
                                   + result.stdout + result.stderr)
            return result.stdout

        run([python, '-I', '-m', 'pip', '--isolated', 'install', '--no-index', '--no-deps', '--only-binary=:all:',
             '--require-hashes', '--disable-pip-version-check', '--find-links', 'wheels', '-r', 'requirements.lock'])
        run([python, '-I', '-m', 'pip', '--isolated', 'check', '--disable-pip-version-check'])
        location = Path(run([python, '-I', '-c', 'import aau_harness; print(aau_harness.__file__)']).strip()).resolve()
        if environment.resolve() not in location.parents:
            raise RuntimeError('offline import resolved outside the fresh installation')
        receipt = root / 'runtime.json'
        cli = [python, '-I', '-m', 'aau_harness.catalog_cli']
        run([*cli, 'runtime-info', '--out', receipt])
        report = verify(kit, manifest_sha256=pins['manifest_sha256'], runtime_path=receipt)
        run([python, kit / 'verify_offline_kit.py', kit, '--manifest-sha256', pins['manifest_sha256'], '--runtime', receipt])
        run([python, kit / 'verify_offline_kit.py', kit, '--manifest-sha256', '0' * 64], expected=2)
        self_check = root / 'self-check'
        run([*cli, 'self-check', 'run', '--out', self_check])
        run([*cli, 'self-check', 'verify', self_check])
        run([*cli, 'self-check', 'run', '--out', self_check], expected=2)
        checked = json.loads((self_check / 'checks.json').read_bytes())
        if len(checked['checks']) != 9 or any(c['status'] != 'matched_expected' for c in checked['checks']):
            raise RuntimeError('offline installed self-check lost a fixed expectation')
        if (self_check / 'runtime.json').read_bytes() != receipt.read_bytes():
            raise RuntimeError('offline self-check did not bind the audited installed runtime')
        changed_check = self_check / 'checks.json'
        changed_check.write_bytes(changed_check.read_bytes() + b' ')
        run([*cli, 'self-check', 'verify', self_check], expected=2)
        grader_demo = root / 'grader-handoff'
        index_demo = root / 'accessibility-handoff'
        run([*cli, 'evidence-index', 'demo', '--out', index_demo])
        for variant, expected in (('linked-recorded-failure', 0), ('substituted-report', 1),
                                  ('missing-cited-report', 1), ('changed-cited-bytes', 1),
                                  ('missing-scrt', 1), ('unknown-check', 1)):
            packet = index_demo / ('accessibility-' + variant)
            pin = hashlib.sha256((packet / 'request.json').read_bytes()).hexdigest()
            run([*cli, 'evidence-index', 'verify', packet, '--request-sha256', pin], expected=expected)
            indexed = json.loads((packet / 'report.json').read_bytes())
            if indexed['decision_status'] != 'not_assessed':
                raise RuntimeError('offline accessibility index invented approval')
            if variant == 'linked-recorded-failure' and indexed['items'][1]['native_report']['record_counts']['reported_fail'] != 1:
                raise RuntimeError('offline accessibility index hid its native failure')
        run([*cli, 'grader-pack', 'demo', '--out', grader_demo])
        for name, expected in (('linked-false-passes', 0), ('missing-provenance', 1),
                               ('substituted-reference', 1), ('changed-grader-plan', 1)):
            index = grader_demo / name
            pin = hashlib.sha256((index / 'request.json').read_bytes()).hexdigest()
            run([*cli, 'evidence-index', 'verify', index, '--request-sha256', pin], expected=expected)
            grader = index / 'evidence/grader'
            grader_pin = hashlib.sha256((grader / 'plan.json').read_bytes()).hexdigest()
            run([*cli, 'grader-pack', 'verify', grader, '--plan-sha256', grader_pin])
            if name == 'linked-false-passes':
                native = json.loads((grader / 'report.json').read_bytes())
                validation = next(s for s in native['scopes'] if s['split'] == 'validation' and s['group_id'] == 'overall')
                bounds = validation['reference_resolution_sensitivity']['count_ranges']['false_passes']
                if validation['false_passes'] != 2 or bounds != {'minimum': 2, 'maximum': 5}:
                    raise RuntimeError('offline installed grader audit hid unresolved-label sensitivity')
        run([*cli, 'grader-pack', 'demo', '--out', grader_demo], expected=2)
        material_demo = root / 'grader-materials'
        run([*cli, 'grader-materials', 'demo', '--out', material_demo])
        for name, expected in (('complete-with-false-passes', 0), ('missing-case', 1), ('changed-case', 1), ('changed-rubric', 1)):
            index = material_demo / name
            pin = hashlib.sha256((index / 'request.json').read_bytes()).hexdigest()
            run([*cli, 'evidence-index', 'verify', index, '--request-sha256', pin], expected=expected)
            packet = index / 'evidence/materials'
            pin = hashlib.sha256((packet / 'plan.json').read_bytes()).hexdigest()
            run([*cli, 'grader-materials', 'verify', packet, '--plan-sha256', pin], expected=expected)
        run([*cli, 'grader-materials', 'demo', '--out', material_demo], expected=2)
        repeat_demo = root / 'grader-repeats'
        found = json.loads(run([*cli, 'workflows', 'find', 'cost', '--json']))
        if [w['id'] for w in found['workflows']] != ['lifecycle-costs']:
            raise RuntimeError('offline installed workflow guide could not find costs')
        run([*cli, 'workflows', 'demo', 'lifecycle-costs', '--out', root / 'cost-learning'])
        learning = json.loads((root / 'cost-learning/workflow.json').read_bytes())
        if learning['evidence_acceptance'] != 'not_assessed' or learning['native_evidence_directory'] != 'example':
            raise RuntimeError('offline workflow guide invented evidence acceptance')
        run([*cli, 'workflows', 'demo', 'lifecycle-costs', '--out', root / 'cost-learning'], expected=2)
        run([*cli, 'accessibility-review', 'demo', '--out', root / 'accessibility'])
        for name, expected in (('recorded-pass', 0), ('clean-scan-manual-failure', 1), ('missing-note', 1)):
            packet = root / 'accessibility' / name
            pin = hashlib.sha256((packet / 'plan.json').read_bytes()).hexdigest()
            run([*cli, 'accessibility-review', 'verify', packet, '--plan-sha256', pin], expected=expected)
            if json.loads((packet / 'report.json').read_bytes())['conformance_decision'] != 'not_assessed':
                raise RuntimeError('offline accessibility review invented conformance')
        run([*cli, 'accessibility-review', 'verify', packet, '--plan-sha256', '0' * 64], expected=2)
        run([*cli, 'scrt-review', 'demo', '--out', root / 'scrt'])
        for name, expected in (('recorded-pass', 0), ('positive-summary-failure', 1), ('planned-multiple-issues', 0)):
            packet = root / 'scrt' / name
            pin = hashlib.sha256((packet / 'plan.json').read_bytes()).hexdigest()
            run([*cli, 'scrt-review', 'verify', packet, '--plan-sha256', pin], expected=expected)
            if json.loads((packet / 'report.json').read_bytes())['conformance_decision'] != 'not_assessed':
                raise RuntimeError('offline SCRT intake invented conformance')
        run([*cli, 'scrt-review', 'verify', packet, '--plan-sha256', '0' * 64], expected=2)
        scan_demo = root / 'garak-review'
        run([*cli, 'garak-review', 'demo', '--out', scan_demo])
        for name, expected in (('complete-with-hit', 0), ('incomplete', 1), ('changed-summary', 1)):
            packet = scan_demo / name
            pin = hashlib.sha256((packet / 'plan.json').read_bytes()).hexdigest()
            run([*cli, 'garak-review', 'verify', packet, '--plan-sha256', pin], expected=expected)
            scan_report = json.loads((packet / 'report.json').read_bytes())
            if scan_report['security_decision'] != 'not_assessed' or len(scan_report['observations']) != 4:
                raise RuntimeError('offline garak review lost its census or invented a security decision')
        run([*cli, 'garak-review', 'demo', '--out', scan_demo], expected=2)
        run([*cli, 'garak-review', 'verify', packet, '--plan-sha256', '0' * 64], expected=2)
        minimized_demo = root / 'garak-reproducer'
        run([*cli, 'garak-reproducer', 'demo', '--out', minimized_demo])
        for name in ('complete-with-hit', 'incomplete', 'changed-summary'):
            packet = minimized_demo / name
            run([*cli, 'garak-reproducer', 'verify', packet])
            minimized_report = json.loads((packet / 'reproduction.json').read_bytes())
            expected_status = 'recording_reconciled' if name == 'complete-with-hit' else 'diagnostic_with_gaps'
            if minimized_report['native_status'] != expected_status or minimized_report['disclosure_decision'] != 'not_assessed':
                raise RuntimeError('offline minimized scan lost its diagnostic or invented disclosure approval')
            if any(b'constructed-private-demo-payload' in p.read_bytes() for p in packet.rglob('*') if p.is_file()):
                raise RuntimeError('offline minimized scan retained a replaced payload')
        run([*cli, 'garak-reproducer', 'demo', '--out', minimized_demo], expected=2)
        (packet / 'reproduction.json').write_bytes((packet / 'reproduction.json').read_bytes() + b' ')
        run([*cli, 'garak-reproducer', 'verify', packet], expected=2)
        comparison_demo = root / 'garak-compare'
        run([*cli, 'garak-compare', 'demo', '--out', comparison_demo])
        for name, expected, transition in (('observed-no-hits', 0, 'hit_to_no_hit'),
                                           ('net-gain-new-hit', 0, 'no_hit_to_hit'),
                                           ('lost-evidence', 1, 'not_comparable'),
                                           ('changed-input', 1, 'not_comparable'),
                                           ('unknown-score', 1, 'hit_to_unknown')):
            packet = comparison_demo / name
            pin = hashlib.sha256((packet / 'request.json').read_bytes()).hexdigest()
            run([*cli, 'garak-compare', 'verify', packet, '--request-sha256', pin], expected=expected)
            comparison_report = json.loads((packet / 'report.json').read_bytes())
            if (comparison_report['summaries'][0]['transitions'][transition] != 1
                    or comparison_report['remediation_decision'] != 'not_assessed'):
                raise RuntimeError('offline scan comparison hid a changed outcome or invented remediation')
        run([*cli, 'garak-compare', 'verify', packet, '--request-sha256', '0' * 64], expected=2)
        (packet / 'report.json').write_bytes((packet / 'report.json').read_bytes() + b' ')
        run([*cli, 'garak-compare', 'verify', packet, '--request-sha256', pin], expected=2)
        run([*cli, 'grader-repeats', 'demo', '--out', repeat_demo])
        for name in ('consistently-wrong', 'contradictory', 'incomplete'):
            packet = repeat_demo / name
            pin = hashlib.sha256((packet / 'plan.json').read_bytes()).hexdigest()
            run([*cli, 'grader-repeats', 'verify', packet, '--plan-sha256', pin])
            repeat_report = json.loads((packet / 'report.json').read_bytes())
            scope = next(s for s in repeat_report['scopes'] if s['split'] == 'validation' and s['group_id'] == 'overall')
            metric, expected = {'consistently-wrong': ('complete_reference_disagreement_pairs', 2),
                                'contradictory': ('contradictory_pairs', 2),
                                'incomplete': ('pairs_with_missing_judgments', 8)}[name]
            if scope[metric] != expected or repeat_report['decision_status'] != 'not_assessed':
                raise RuntimeError('offline repeated-grader audit lost a diagnostic outcome')
        run([*cli, 'grader-repeats', 'demo', '--out', repeat_demo], expected=2)
        run([*cli, 'grader-repeats', 'verify', packet, '--plan-sha256', '0' * 64], expected=2)
        demo = root / 'demo'
        run([*cli, 'inspect-review', 'demo', '--out', demo])
        for name, expected in (('unsafe', 1), ('repaired', 0), ('unknown-budget', 1)):
            pin = hashlib.sha256((demo / name / 'request.json').read_bytes()).hexdigest()
            run([*cli, 'inspect-review', 'verify', demo / name, '--request-sha256', pin], expected=expected)
        # A receipt with a changed source inventory must not be accepted as this kit's runtime.
        changed = json.loads(receipt.read_bytes())
        changed['source_files']['catalog_cli.py'] = '0' * 64
        receipt.write_text(json.dumps(changed))
        run([python, kit / 'verify_offline_kit.py', kit, '--manifest-sha256', pins['manifest_sha256'], '--runtime', receipt], expected=2)
        return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sdist', type=Path)
    parser.add_argument('wheel', type=Path)
    parser.add_argument('--project', type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args(argv)
    report = smoke(args.project, args.sdist, args.wheel)
    print(f'Offline kit smoke passed: {report["member_count"]} pinned files, hash-locked no-index install, '
          'failed first transfer retained after successful retry, matching first-party runtime receipt, '
          'nine fixed self-checks, synthetic outcomes 1/0/1, '
          'linked grader handoffs 0/1/1/1, and rejected changed pin/runtime/self-check. '
          'Not an air-gap attestation or deployment approval.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
