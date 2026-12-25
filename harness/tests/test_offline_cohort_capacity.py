"""Check the receiver's documented 100-slot ceiling with both attempts populated."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys


SCRIPT = Path(__file__).resolve().parents[1] / 'tools' / 'offline_cohort.py'


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def test_maximum_planned_delivery_preserves_every_missing_duration_and_classification(tmp_path):
    command = [sys.executable, '-I', '-S', str(SCRIPT)]
    root = tmp_path / 'demo'
    subprocess.run([*command, 'demo', '--out', root], check=True, timeout=30)
    original = root / 'recovered-with-missing'
    plan = json.loads((original / 'plan.json').read_bytes())
    plan['slots'] = [dict(plan['slots'][0], slot=f'slot-{n:03d}') for n in range(1, 101)]
    plan_bytes = json.dumps(plan).encode()
    (tmp_path / 'plan.json').write_bytes(plan_bytes)
    entries = []
    for n, slot in enumerate(plan['slots'], 1):
        entry = {'slot': slot['slot']}
        for role in ('first', 'retry'):
            # Alternate recorded failures with open checkpoints, each followed by a pass.
            source = original / 'trials' / ('slot-001' if n % 2 else 'slot-002') / role / 'trial.json'
            record = json.loads(source.read_bytes())
            record['stages'][0]['elapsed_ms'] = n + (100 if role == 'retry' else 0)
            data = (json.dumps(record, indent=2, ensure_ascii=False) + '\n').encode()
            entry[role + '_sha256'] = _sha(data)
            target = tmp_path / 'trials' / slot['slot'] / role
            target.mkdir(parents=True)
            (target / 'trial.json').write_bytes(data)
        entries.append(entry)
    register_bytes = json.dumps({'register_version': 'aau-offline-cohort-register/1.0',
                                 'plan_sha256': _sha(plan_bytes), 'entries': entries}).encode()
    (tmp_path / 'register.json').write_bytes(register_bytes)
    args = ['plan.json', 'register.json', 'trials', '--plan-sha256', _sha(plan_bytes),
            '--register-sha256', _sha(register_bytes)]
    for verb, flag in (('review', '--out'), ('verify', '--report')):
        result = subprocess.run([*command, verb, *args, flag, 'report.json'], cwd=tmp_path, timeout=30)
        assert result.returncode == 1
    report = json.loads((tmp_path / 'report.json').read_bytes())
    assert report['planned'] == report['eligible_first_records'] == report['retry_counts']['passed'] == 100
    assert report['first_counts']['failed'] == report['first_counts']['incomplete'] == report['recovered'] == 50
    assert report['first_counts']['passed'] == 0
    stages = {stage['stage']: stage for stage in report['first_stages']}
    assert stages['python']['observed_ms'] == 5050
    assert stages['install']['timed'] == stages['install']['running'] == 50
    assert stages['replay']['not_run'] == 100 and stages['replay']['observed_ms'] is None
