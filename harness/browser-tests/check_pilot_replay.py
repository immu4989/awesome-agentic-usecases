"""End-to-end check: use actual browser-returned bytes, not regenerated scoring fixtures."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / 'tools/pilot_exercise.py'


def cli(*args):
    text = subprocess.check_output([sys.executable, '-I', '-B', '-S', TOOL, *args], text=True, timeout=60)
    return dict(row.split('=', 1) for row in text.splitlines() if '=' in row)


def check(work):
    kit = work / 'kit'
    output = work / 'received'
    result = work / 'scored'
    controls = cli('prepare', '--out', kit)
    pin = controls['control_sha256']
    cli('verify-sheet', kit / 'participant', '--sheet-sha256', controls['sheet_sha256'])
    subprocess.run(['node', HERE / 'check-pilot-exercise.cjs', kit, output], check=True, timeout=120)
    first, second = (output / f'round-{i}.json' for i in (1, 2))
    receipt = cli('score', kit, '--control-sha256', pin, '--round', first, '--round', second, '--out', result)
    cli('verify-result', kit, result, '--control-sha256', pin, '--result-sha256', receipt['result_sha256'])
    report = json.loads((result / 'report.json').read_bytes())
    if (report['round_sha256'] != [sha256(p.read_bytes()).hexdigest() for p in (first, second)]
            or report['rows'][0]['rounds'] != ['supported', 'abandoned']
            or report['rows'][1]['rounds'] != ['unknown', None]
            or report['first']['not_attempted'] != 18 or report['latest']['unresolved'] != 20
            or report['retry_attempts'] != 1 or report['attempt_count'] != 3):
        raise ValueError('browser_response_history_mismatch')
    print('Two browser downloads replayed: 20 planned, 18 unattempted, one retry, no answers overwritten.')


if __name__ == '__main__':
    with TemporaryDirectory(prefix='aau-pilot-browser-') as scratch:
        check(Path(scratch).resolve())
