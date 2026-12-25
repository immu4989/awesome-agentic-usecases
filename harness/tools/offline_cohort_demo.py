"""Build synthetic offline-cohort inputs without installing or exercising any kit."""

from pathlib import Path
import sys

# Only the approved sibling tools are imported, never code from a supplied directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import offline_trial as trial
finally:
    sys.path.pop(0)


VARIANTS = {'all-first-passed': 0, 'recovered-with-missing': 1, 'repeated-receipt': 1}
MANIFEST_PIN = trial.sha(b'AAU synthetic cohort manifest; no actual kit')
VERIFIER_PIN = trial.sha(b'AAU synthetic cohort verifier; no actual verifier build')


def _receipt(kind, serial):
    """Fabricate a closed valid receipt; durations distinguish examples, not executions."""
    record = trial._initial(MANIFEST_PIN, VERIFIER_PIN)
    record.update(platform='linux', python_version=[3, 12, 0])
    source = trial.sha(b'AAU synthetic first-party source tree')
    expected = trial.sha(b'AAU synthetic expected runtime')
    runtime = trial.sha(b'AAU synthetic observed runtime')
    checks = {'runtime_sha256': runtime, 'checks_sha256': trial.sha(b'AAU synthetic self-checks'),
              'check_ids': list(trial.evidence.CHECK_IDS)}
    evidence = {
        'kit': {'wheel_sha256': trial.sha(b'AAU synthetic wheel'),
                'expected_runtime_sha256': expected, 'source_tree_sha256': source},
        'runtime': {'runtime_sha256': runtime, 'source_tree_sha256': source,
                    'expected_runtime_sha256': expected},
        'self_check': checks,
        'replay': checks,
    }
    for index, stage in enumerate(record['stages']):
        if stage['name'] == 'install' and kind != 'passed':
            if kind == 'failed':
                stage.update(status='failed', elapsed_ms=serial * 100 + index, reason='command_failed')
                record.update(status='failed', cleanup='removed')
            elif kind == 'running':
                stage['status'] = 'running'
                record['cleanup'] = 'pending'
            else:
                raise ValueError('unknown synthetic receipt kind')
            break
        stage.update(status='passed', elapsed_ms=serial * 100 + index,
                     evidence=evidence.get(stage['name'], {}))
    else:
        record.update(status='passed', exit_code=0, cleanup='removed')
    return trial.encoded(record)


def create_demo(directory):
    """Write only plans, registers, trial receipts, and their synthetic-input guide."""
    root = Path(directory)
    if root.exists() or root.is_symlink():
        raise ValueError('new output directory required')
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    plan = {'plan_version': 'aau-offline-cohort-plan/1.0',
            'manifest_sha256': MANIFEST_PIN, 'verifier_sha256': VERIFIER_PIN,
            'slots': [{'slot': f'slot-{index:03d}', 'platform': 'linux', 'python': [3, 12]}
                      for index in range(1, 4)]}
    plan_raw = trial.encoded(plan)
    plan_pin = trial.sha(plan_raw)
    repeated = _receipt('passed', 8)
    scenarios = {
        'all-first-passed': [(_receipt('passed', n), None) for n in (1, 2, 3)],
        'recovered-with-missing': [(_receipt('failed', 4), _receipt('passed', 5)),
                                   (_receipt('running', 6), _receipt('passed', 7)), (None, None)],
        'repeated-receipt': [(repeated, None), (repeated, None), (_receipt('passed', 9), None)],
    }
    guide = [
        '# Synthetic offline cohort examples', '',
        'These are fabricated teaching inputs, not installation or adoption evidence. No kit is',
        'installed, no workers run, and no network calls occur. Kit, verifier, runtime and check',
        'hashes are fabricated; durations are invented. A distinct receipt is not proof of an',
        'independent execution, person or machine. Passive verification cannot authenticate execution.', '',
        'Each plan declares three Linux / Python 3.12 slots before results are counted. All receipts',
        'retain the same synthetic kit evidence. Missing slots remain in the planned denominator;',
        'successful retries do not rewrite first attempts. A running checkpoint is incomplete and',
        'does not establish that a process is currently running. No result establishes approval,',
        'production readiness, compliance or agency adoption.', '',
        '- **all-first-passed**: three byte-distinct first-pass receipts; expected cohort exit 0.',
        '- **recovered-with-missing**: an install failure and an incomplete install checkpoint each',
        '  have a passed retry; the third slot has no receipt. Expected cohort exit 1.',
        '- **repeated-receipt**: slots 1 and 2 reuse the exact same first receipt; neither receives',
        '  credit. Slot 3 has a distinct passed receipt. Expected cohort exit 1.', '',
        'Run the commands below from this demo directory, using a separately trusted tools copy.',
        'The parent demo command generates the reports; this fixture builder does not derive reports.',
        'The printed plan and register pins are computed independently from their exact fixture bytes.',
        'For real reviews, pin the plan first and the register after collection; never adopt these',
        'synthetic pins as controls for an actual kit. Review records before sharing.', '',
    ]
    for variant, attempts in scenarios.items():
        folder = root / variant
        (folder / 'trials').mkdir(parents=True)
        with (folder / 'plan.json').open('xb') as stream:
            stream.write(plan_raw)
        entries = []
        for slot, pair in zip(plan['slots'], attempts):
            entry = {'slot': slot['slot'], 'first_sha256': None, 'retry_sha256': None}
            for attempt, raw in zip(('first', 'retry'), pair):
                if raw is None:
                    continue
                destination = folder / 'trials' / slot['slot'] / attempt
                destination.mkdir(parents=True)
                with (destination / 'trial.json').open('xb') as stream:
                    stream.write(raw)
                pin = trial.sha(raw)
                trial.verify_trial(destination, manifest_sha256=MANIFEST_PIN,
                                   verifier_sha256=VERIFIER_PIN, trial_sha256=pin)
                entry[attempt + '_sha256'] = pin
            entries.append(entry)
        register = {'register_version': 'aau-offline-cohort-register/1.0',
                    'plan_sha256': plan_pin, 'entries': entries}
        register_raw = trial.encoded(register)
        with (folder / 'register.json').open('xb') as stream:
            stream.write(register_raw)
        guide.extend([
            f'## {variant}', '', f'Expected cohort exit: {VARIANTS[variant]}.', '', '```sh',
            f'python -I -S /trusted/offline_cohort.py verify {variant}/plan.json '
            f'{variant}/register.json {variant}/trials --plan-sha256 {plan_pin} '
            f'--register-sha256 {trial.sha(register_raw)} --report {variant}/report.json',
            '```', '',
        ])
    with (root / 'README.md').open('x', encoding='utf-8') as stream:
        stream.write('\n'.join(guide))
