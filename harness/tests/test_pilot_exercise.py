"""Exercise the exact no-install handoff across fresh processes, including invalid deliveries."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


TOOL = Path(__file__).resolve().parents[1] / 'tools/pilot_exercise.py'
pytestmark = pytest.mark.skipif(sys.version_info < (3, 11) or not TOOL.is_file(),
                                reason='the exercise requires Python 3.11+ and a checkout')


def invoke(*args, code=0):
    cwd = Path(args[2] if args[0] == 'prepare' else args[1]).parent
    done = subprocess.run([sys.executable, '-I', '-B', '-S', str(TOOL), *args], cwd=cwd,
                          text=True, capture_output=True, timeout=45)
    assert done.returncode == code, (done.stdout, done.stderr)
    assert 'untrusted-secret' not in done.stdout + done.stderr
    return dict(row.split('=', 1) for row in done.stdout.splitlines() if '=' in row)


def pack(path):
    made = invoke('prepare', '--out', path)
    control = (path / 'evaluator/control.json').read_bytes()
    assert made['control_sha256'] == sha256(control).hexdigest()
    return path, made, json.loads(control)['key']


@pytest.fixture(scope='module')
def setup(tmp_path_factory):
    return pack(tmp_path_factory.mktemp('exercise') / 'kit')


def sheet(kit):
    return json.loads((kit / 'participant/worksheet.json').read_bytes())


def submit(kit, pins, output, rounds, code=0):
    args = ['score', kit, '--control-sha256', pins['control_sha256'], '--out', output]
    for item in rounds:
        args.extend(['--round', item])
    return invoke(*args, code=code)


def replay(kit, pins, result, receipt, code=0):
    invoke('verify-result', kit, result, '--control-sha256', pins['control_sha256'],
           '--result-sha256', receipt['result_sha256'], code=code)


def test_receiver_needs_only_the_three_files_and_an_independent_pin(setup, tmp_path):
    kit, pins, _ = setup
    only = shutil.copytree(kit / 'participant', tmp_path / 'only')
    invoke('verify-sheet', only, '--sheet-sha256', pins['sheet_sha256'])
    invoke('verify-sheet', only, '--sheet-sha256', pins['control_sha256'], code=2)
    (only / 'index.html').write_bytes(b'<script>untrusted-secret</script>')
    invoke('verify-sheet', only, '--sheet-sha256', pins['sheet_sha256'], code=2)


@pytest.mark.parametrize('subdirectory', ['.', 'participant', 'evaluator'])
def test_scoring_cannot_damage_the_source_kit_or_disclose_answers(tmp_path, subdirectory):
    kit, pins, _ = pack(tmp_path / 'kit')
    target = kit / subdirectory / 'results'
    submit(kit, pins, target, [kit / 'participant/worksheet.json'], code=2)
    assert not target.exists()
    invoke('verify', kit, '--control-sha256', pins['control_sha256'])


def test_original_round_earliest_answer_and_latest_are_different_views(setup, tmp_path):
    kit, pins, key = setup
    first = sheet(kit)
    ids = list(first['judgments'])
    a, b, c, d = ids[:4]
    first['judgments'].update({a: key[a], b: 'unknown', c: 'abandoned'})
    later = sheet(kit)
    later['round'] = 2
    later['judgments'].update({a: 'unknown', b: key[b], d: key[d]})
    files = [tmp_path / 'one', tmp_path / 'two']
    for path, data in zip(files, (first, later)):
        path.write_bytes(json.dumps(data, indent=1).encode())
    result = tmp_path / 'receipt'
    retained = submit(kit, pins, result, files)
    raw = (result / 'report.json').read_bytes()
    assert retained['result_sha256'] == sha256(raw).hexdigest()
    report = json.loads(raw)
    assert (result / 'round-1.json').read_bytes() == files[0].read_bytes()
    assert (result / 'round-2.json').read_bytes() == files[1].read_bytes()
    assert [report[k]['correct'] for k in ('initial_round', 'first', 'latest')] == [1, 2, 2]
    assert report['initial_round']['not_attempted'] == 17
    assert report['initial_round']['unknown'] == report['initial_round']['abandoned'] == 1
    assert report['entry_recovery'] == {'numerator': 2, 'denominator': 19}
    assert report['recoveries'] == report['regressions'] == 1
    assert report['rows'][2]['rounds'] == ['abandoned', None]
    assert report['rows'][2]['latest'] == 'abandoned'
    assert report['attempt_count'] == 6 and report['retried_cases'] == 2
    replay(kit, pins, result, retained)
    submit(kit, pins, result, files, code=2)
    replay(kit, pins, result, retained)


def test_perfect_reference_then_bad_retry_does_not_rewrite_first_round(setup, tmp_path):
    kit, pins, key = setup
    files = []
    for n in range(1, 6):
        data = sheet(kit)
        data['round'] = n
        data['judgments'] = key if n != 5 else dict.fromkeys(key, 'supported')
        files.append(tmp_path / f'r{n}')
        files[-1].write_text(json.dumps(data))
    out = tmp_path / 'score'
    receipt = submit(kit, pins, out, files)
    replay(kit, pins, out, receipt)
    report = json.loads((out / 'report.json').read_bytes())
    assert report['initial_round']['correct'] == 20 and report['entry_recovery'] is None
    assert report['latest']['correct'] == 10 and report['regressions'] == 10
    assert report['latest']['by_reference']['wrong_source'] == {'numerator': 0, 'denominator': 2}
    assert report['attempt_count'] == 100
    submit(kit, pins, tmp_path / 'extra', [*files, files[0]], code=2)
    assert not (tmp_path / 'extra').exists()


@pytest.mark.parametrize('target', ['round-1.json', 'review.html', 'report.json', 'extra.json'])
def test_replay_never_silently_replaces_a_corrupt_result(setup, tmp_path, target):
    kit, pins, _ = setup
    result = tmp_path / 'scored'
    receipt = submit(kit, pins, result, [kit / 'participant/worksheet.json'])
    obj = json.loads((result / 'report.json').read_bytes())
    assert obj['initial_round']['not_attempted'] == 20 and obj['latest']['correct'] == 0
    if target == 'report.json':
        obj['latest']['correct'] = 20
        changed = json.dumps(obj).encode()
        receipt['result_sha256'] = sha256(changed).hexdigest()
    else:
        changed = b'untrusted-secret'
    (result / target).write_bytes(changed)
    replay(kit, pins, result, receipt, code=2)
    assert (result / target).read_bytes() == changed


@pytest.mark.parametrize('error', ['wrong-form', 'bool', 'gap', 'duplicate', 'extra', 'missing', 'bad-choice',
                                    'repeat', 'oversized', 'unknown-id', 'encoding', 'link'])
def test_reject_invalid_submission_before_output(setup, tmp_path, error):
    kit, pins, _ = setup
    data = sheet(kit)
    choices = data['judgments']
    case = next(iter(choices))
    if error == 'wrong-form':
        data = sheet(pack(tmp_path / 'other')[0])
    if error == 'bool':
        data['round'] = True
    if error == 'gap':
        data['round'] = 2
    if error == 'extra':
        data['notes'] = 'untrusted-secret'
    if error == 'missing':
        choices.pop(case)
    if error == 'bad-choice':
        choices[case] = 'untrusted-secret'
    if error == 'unknown-id':
        choices['untrusted-secret'] = choices.pop(case)
    raw = json.dumps(data).encode('utf-16' if error == 'encoding' else 'utf-8')
    if error == 'duplicate':
        raw = b'{"round":1,' + raw[1:]
    if error == 'oversized':
        raw += b' ' * 128_001
    path = tmp_path / 'answer.json'
    if error == 'link':
        try:
            path.symlink_to(kit / 'participant/worksheet.json')
        except OSError:
            pytest.skip('symlink unavailable')
    else:
        path.write_bytes(raw)
    submit(kit, pins, tmp_path / 'out', [path, path] if error == 'repeat' else [path], code=2)
    assert not (tmp_path / 'out').exists()
