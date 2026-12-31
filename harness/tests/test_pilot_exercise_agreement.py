"""Compare actual scored histories without trusting their headline counts."""
import json
import shutil
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parents[1] / 'tools/pilot_exercise.py'
pytestmark = pytest.mark.skipif(sys.version_info < (3, 11) or not TOOL.is_file(),
                                reason='exercise requires a Python 3.11+ checkout')


def cli(cwd, *args, code=0):
    result = subprocess.run([sys.executable, '-I', '-B', '-S', str(TOOL), *map(str, args)],
                            cwd=cwd, text=True, capture_output=True, timeout=45)
    assert result.returncode == code, (result.stdout, result.stderr)
    if code:
        assert not result.stdout and result.stderr
        assert 'Traceback' not in result.stderr and 'untrusted-secret' not in result.stderr


def pin(path):
    return sha256(path.read_bytes()).hexdigest()


def score(kit, out, *history):
    args = ['score', kit, '--control-sha256', pin(kit / 'evaluator/control.json'), '--out', out]
    for index, judgments in enumerate(history, 1):
        sheet = json.loads((kit / 'participant/worksheet.json').read_bytes())
        sheet['round'] = index
        sheet['judgments'].update(judgments)
        source = out.with_name(f'{out.name}-{index}.json')
        source.write_bytes(json.dumps(sheet).encode())
        args.extend(['--round', source])
    cli(out.parent, *args)
    return out


@pytest.fixture(scope='module')
def exercise(tmp_path_factory):
    root = tmp_path_factory.mktemp('independent agreement').resolve()
    kit = root / 'kit'
    cli(root, 'prepare', '--public-practice', '--out', kit)
    key = json.loads((kit / 'evaluator/control.json').read_bytes())['key']
    supported = score(kit, root / 'supported', dict.fromkeys(key, 'supported'))
    correct = score(kit, root / 'correct', key)
    return kit, key, supported, correct


def pins(kit, left, right):
    return ['--control-sha256', pin(kit / 'evaluator/control.json'),
            '--left-sha256', pin(left / 'report.json'), '--right-sha256', pin(right / 'report.json')]


def compare(root, kit, left, right):
    out = root / 'review'
    controls = pins(kit, left, right)
    cli(root, 'compare', kit, left, right, *controls, '--out', out)
    assert {p.name for p in out.iterdir()} == {'review.html', 'report.json'}
    cli(root, 'verify-comparison', kit, left, right, out, *controls)
    report = json.loads((out / 'report.json').read_bytes())
    assert report['schema'] == 'aau-pilot-agreement/1.0' and report['synthetic'] is True
    assert report['form_sha256'] == pin(kit / 'participant/cases.json')
    assert [report[k] for k in ('control_sha256', 'left_sha256', 'right_sha256')] == controls[1::2]
    html = (out / 'review.html').read_text(encoding='utf-8')
    assert all(value in html for value in controls[1::2]) and report['form_sha256'] in html
    return report


def census(view, correct, wrong, different, one, both, missed=0, alerts=0):
    decided = correct + wrong + different
    assert view['planned'] == decided + one + both == 20
    expected = dict(both_decided=decided, agree_correct=correct, agree_wrong=wrong,
                    disagree=different, one_unresolved=one, both_unresolved=both,
                    joint_missed_defects=missed, joint_false_alerts=alerts)
    for field, value in expected.items():
        assert type(view[field]) is int and view[field] == value, field
    ratio = {'numerator': correct + wrong, 'denominator': decided} if decided else None
    assert view['agreement_among_decided'] == ratio


def test_complete_agreement_can_miss_every_defect(exercise, tmp_path):
    kit, _, left, _ = exercise
    right = shutil.copytree(left, tmp_path / 'copy')
    report = compare(tmp_path, kit, left, right)
    assert report['identical_responses'] is True
    for name in ('initial_round', 'latest'):
        census(report[name], 10, 10, 0, 0, 0, missed=10)


def test_late_decisions_do_not_replace_an_unresolved_first_round(exercise, tmp_path):
    kit, key, _, _ = exercise
    left = score(kit, tmp_path / 'left', {}, key)
    right = score(kit, tmp_path / 'right', dict.fromkeys(key, 'unknown'), key)
    report = compare(tmp_path, kit, left, right)
    assert report['identical_responses'] is False
    census(report['initial_round'], 0, 0, 0, 0, 20)
    census(report['latest'], 20, 0, 0, 0, 0)


def test_retry_can_turn_a_valid_negative_into_a_disagreement(exercise, tmp_path):
    kit, key, _, right = exercise
    defect = next(k for k, v in key.items() if v == 'wrong_source')
    # Blanks on the second sheet must not erase the other nineteen judgments.
    left = score(kit, tmp_path / 'left', key, {defect: 'supported'})
    report = compare(tmp_path, kit, left, right)
    assert (report['left_rounds'], report['right_rounds']) == (2, 1)
    census(report['initial_round'], 20, 0, 0, 0, 0)
    census(report['latest'], 19, 0, 1, 0, 0)


def test_disagreement_can_still_raise_a_joint_false_alert(exercise, tmp_path):
    kit, key, _, _ = exercise
    a, b, c, d = [k for k, v in key.items() if v == 'supported'][:4]
    e, f, g, h = [k for k, v in key.items() if v != 'supported'][:4]
    left = score(kit, tmp_path / 'left', {**key, a: 'wrong_source', b: 'insufficient',
                                        c: None, d: 'unknown', e: 'supported', f: 'unknown', g: None})
    right = score(kit, tmp_path / 'right', {**key, a: 'contradicted', b: 'insufficient',
                                           d: 'abandoned', e: 'supported', g: 'abandoned', h: 'supported'})
    report = compare(tmp_path, kit, left, right)
    for name in ('initial_round', 'latest'):
        view = report[name]
        census(view, 12, 2, 2, 2, 2, missed=1, alerts=2)
        rows = {row['case_id']: row for row in view['rows']}
        assert len(view['rows']) == 20 and rows.keys() == key.keys()
        assert rows[a]['outcome'] == 'disagree' and rows[a]['joint_false_alert'] is True
        assert rows[e]['outcome'] == 'agree_wrong' and rows[e]['joint_missed_defect'] is True


@pytest.mark.parametrize('side', ['control', 'left', 'right'])
def test_each_supplied_pin_is_required(exercise, tmp_path, side):
    kit, _, left, right = exercise
    args = pins(kit, left, right)
    args[args.index('--' + side + '-sha256') + 1] = '0' * 64
    out = tmp_path / 'review'
    cli(tmp_path, 'compare', kit, left, right, *args, '--out', out, code=2)
    assert not out.exists()


def test_valid_results_from_different_forms_do_not_pair(exercise, tmp_path):
    kit, _, left, _ = exercise
    other = tmp_path / 'other-kit'
    cli(tmp_path, 'prepare', '--out', other)
    right = score(other, tmp_path / 'foreign', {})
    out = tmp_path / 'review'
    cli(tmp_path, 'compare', kit, left, right, *pins(kit, left, right), '--out', out, code=2)
    assert not out.exists()


@pytest.mark.parametrize('member', ['round-1.json', 'review.html', 'report.json', 'extra.txt'])
def test_replays_the_source_even_with_a_recomputed_report_pin(exercise, tmp_path, member):
    kit, _, left, correct = exercise
    right = shutil.copytree(correct, tmp_path / 'right')
    compare(tmp_path, kit, left, right)
    if member == 'report.json':
        data = json.loads((right / member).read_bytes())
        data['latest']['correct'] = 19
        (right / member).write_bytes(json.dumps(data).encode())
    else:
        (right / member).write_bytes(b'untrusted-secret')
    controls = pins(kit, left, right)
    cli(tmp_path, 'compare', kit, left, right, *controls, '--out', 'new', code=2)
    assert not (tmp_path / 'new').exists()
    cli(tmp_path, 'verify-comparison', kit, left, right, 'review', *controls, code=2)


@pytest.mark.parametrize('target', ['report.json', 'review.html', 'extra.txt'])
def test_replay_refuses_changed_comparison_without_repair(exercise, tmp_path, target):
    kit, _, left, right = exercise
    compare(tmp_path, kit, left, right)
    path = tmp_path / 'review' / target
    path.write_bytes(b'untrusted-secret')
    cli(tmp_path, 'verify-comparison', kit, left, right, 'review', *pins(kit, left, right), code=2)
    assert path.read_bytes() == b'untrusted-secret'


def test_comparison_cannot_publish_into_the_inputs(exercise, tmp_path):
    kit, _, left, right = exercise
    sources = [shutil.copytree(folder, tmp_path / folder.name) for folder in (kit, left, right)]
    for root in (*sources, sources[0] / 'participant'):
        out = root / 'review'
        cli(tmp_path, 'compare', *sources, *pins(*sources), '--out', out, code=2)
        assert not out.exists()
