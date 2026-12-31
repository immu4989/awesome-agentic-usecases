"""End-to-end check: use actual browser-returned bytes, not regenerated scoring fixtures."""
from hashlib import sha256
import json
from pathlib import Path
from random import Random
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


def cross_check(work, kit, pin):
    """Compare the pure JS function against actual Python CLI reports, not a second JS fixture."""
    key = json.loads((kit / 'evaluator/control.json').read_bytes())['key']
    blank = json.loads((kit / 'participant/worksheet.json').read_bytes())
    ids = list(blank['judgments'])
    model = {'form_sha256': blank['form_sha256'], 'ids': ids, 'key': key}
    score_file = HERE.parents[1] / 'docs/templates/pilot-self-score.js'
    probe = score_file.read_text(encoding='utf-8') + """
const samples = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(samples.map(sample => scorePractice(sample.model, sample.texts))));
"""
    rng = Random(31028)
    choices = (None, None, 'supported', 'contradicted', 'wrong_source', 'insufficient', 'unknown', 'abandoned')
    exact = {i: key[i] for i in ids}
    empty = blank['judgments']
    trials = [[empty], [exact], [empty, exact, empty], [exact, dict.fromkeys(ids, 'unknown')],
              [dict.fromkeys(ids, 'supported')], [dict.fromkeys(ids, 'contradicted')]]
    trials.extend([[{i: rng.choice(choices) for i in ids} for _ in range(n)]
                   for n in range(1, 6) for _ in range(3)])
    expected, samples, sources = [], [], []
    for index, rounds in enumerate(trials):
        sample = work / f'comparison-{index}'
        sample.mkdir()
        paths, texts = [], []
        for n, judgments in enumerate(rounds, 1):
            raw = json.dumps(dict(blank, round=n, judgments=judgments), indent=2)
            path = sample / f'round-{n}.json'
            path.write_bytes(raw.encode())
            paths.extend(['--round', path])
            texts.append(raw)
        result = sample / 'result'
        receipt = cli('score', kit, '--control-sha256', pin, *paths, '--out', result)
        sources.append((result, receipt['result_sha256']))
        report = json.loads((result / 'report.json').read_bytes())
        fields = ('initial_round', 'first', 'latest', 'entry_recovery', 'attempt_count', 'retried_cases',
                  'retry_attempts', 'recoveries', 'regressions', 'ever_correct')
        rows = [{k: row[k] for k in ('case_id', 'expected', 'rounds', 'transition')} for row in report['rows']]
        expected.append(dict({k: report[k] for k in fields}, rows=rows))
        samples.append({'model': model, 'texts': texts[::-1]})
    actual = json.loads(subprocess.check_output(['node', '-e', probe], input=json.dumps(samples).encode(),
                                                timeout=30))
    if json.dumps(actual, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError('browser_score_differs_from_cli')
    print(f'Browser scoring matches Python on {len(samples)} synthetic histories, one to five rounds.')
    paired_cross_check(work, kit, pin, sources, samples)


def paired_cross_check(work, kit, pin, sources, samples):
    """Check both 20-row views and every count, not just the two headline ratios."""
    fixtures = HERE.parents[1] / 'docs/templates'
    probe = '\n'.join((fixtures / name).read_text(encoding='utf-8') for name in
                      ('pilot-self-score.js', 'pilot-compare-score.js')) + """
const samples = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(samples.map(s => comparePractice(s.model, s.left, s.right))));
"""
    # Pairs with no decisions, duplicate histories, joint misses and incompatible retry lengths.
    pairs = [(0, 0), (0, 1), (1, 1), (1, 2), (3, 0), (4, 4), (4, 5)]
    pairs.extend((i, len(samples) - 1 - i) for i in range(6, len(samples)))
    trials, expected = [], []
    for index, (a, b) in enumerate(pairs):
        left, left_pin = sources[a]
        right, right_pin = sources[b]
        out = work / f'paired-{index}'
        cli('compare', kit, left, right, '--control-sha256', pin, '--left-sha256', left_pin,
            '--right-sha256', right_pin, '--out', out)
        report = json.loads((out / 'report.json').read_bytes())
        fields = ('left_rounds', 'right_rounds', 'identical_responses', 'initial_round', 'latest')
        expected.append({name: report[name] for name in fields})
        trials.append({'model': samples[a]['model'], 'left': samples[a]['texts'], 'right': samples[b]['texts'][::-1]})
    actual = json.loads(subprocess.check_output(['node', '-e', probe], input=json.dumps(trials).encode(), timeout=30))
    if json.dumps(actual, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError('browser_agreement_differs_from_verified_comparison')
    print(f'Browser comparison matches both native checkpoints for {len(pairs)} paired histories.')


def public_form(work, site):
    """Score real public-form bytes and refuse the same file on a newly randomized kit."""
    destination = work / 'public-return'
    subprocess.run(['node', HERE / 'check-pilot-starter.cjs', site, destination], check=True, timeout=120)
    kit, result = work / 'public-kit', work / 'public-score'
    controls = cli('prepare', '--public-practice', '--out', kit)
    cross_check(work, kit, controls['control_sha256'])
    metadata = json.loads((site / 'build.json').read_bytes())
    if metadata['sheet_sha256'] != controls['sheet_sha256']:
        raise ValueError('unexpected_practice_version')
    cli('verify-sheet', site / 'practice', '--sheet-sha256', controls['sheet_sha256'])
    answer = destination / 'round-1.json'
    subprocess.run(['node', HERE / 'check-pilot-self.cjs', site, answer], check=True, timeout=120)
    subprocess.run(['node', HERE / 'check-pilot-compare.cjs', site, answer], check=True, timeout=120)
    receipt = cli('score', kit, '--control-sha256', controls['control_sha256'], '--round', answer, '--out', result)
    cli('verify-result', kit, result, '--control-sha256', controls['control_sha256'],
        '--result-sha256', receipt['result_sha256'])
    report = json.loads((result / 'report.json').read_bytes())
    if report['attempt_count'] != 1 or report['initial_round']['not_attempted'] != 19:
        raise ValueError('lost_public_response')
    other = work / 'fresh'
    fresh = cli('prepare', '--out', other)
    rejected = subprocess.run([sys.executable, '-I', '-B', '-S', TOOL, 'score', other, '--control-sha256',
                               fresh['control_sha256'], '--round', answer, '--out', work / 'wrong'],
                              capture_output=True, timeout=60)
    if rejected.returncode != 2 or (work / 'wrong').exists() or b'Exercise rejected' not in rejected.stderr:
        raise ValueError('wrong_form_not_rejected')
    print('Public form response replayed. A fresh assignment refused the same response.')


if __name__ == '__main__':
    with TemporaryDirectory(prefix='aau-pilot-browser-') as scratch:
        if len(sys.argv) == 2:
            public_form(Path(scratch).resolve(), Path(sys.argv[1]).resolve())
        elif len(sys.argv) != 1:
            raise SystemExit('Expected an optional trusted preview directory')
        check(Path(scratch).resolve())
