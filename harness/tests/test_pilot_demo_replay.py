"""A fixed demo can be replayed with one path, without trusting the delivery."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


TOOLS = Path(__file__).resolve().parents[1] / 'tools'
pytestmark = pytest.mark.skipif(sys.version_info < (3, 11) or not (TOOLS / 'pilot_review_cli.py').is_file(),
                                reason='requires Python 3.11+ checkout')


def run(tool, folder, mode, code=0):
    args = ['demo', '--out'] if mode == 'demo' else ['verify-demo']
    result = subprocess.run([sys.executable, '-I', '-B', '-S', TOOLS / f'pilot_{tool}.py', *args, folder],
                            capture_output=True, text=True, timeout=45, cwd=folder.parent)
    assert result.returncode == code, (result.stdout, result.stderr)
    if code == 2:
        assert 'Review rejected.' in result.stderr and not result.stdout
    return result.stdout


def snapshot(folder):
    return {p.relative_to(folder): (p.stat().st_mtime_ns, sha256(p.read_bytes()).digest())
            for p in folder.rglob('*') if p.is_file()}


@pytest.mark.parametrize('tool, expected', [('brief', [1, 1, 1, 0]), ('strata', [1, 1, 1, 1, 0]),
                                            ('time', [1, 0, 1, 1, 0])])
def test_whole_demo_replays_without_writes(tmp_path, tool, expected):
    folder = tmp_path.resolve() / 'my saved review'
    run(tool, folder, 'demo')
    before = snapshot(folder)
    text = run(tool, folder, 'verify-demo')
    assert [int(line[-1]) for line in text.splitlines() if ': review exit ' in line] == expected
    assert before == snapshot(folder)


@pytest.fixture(scope='module')
def reference(tmp_path_factory):
    folder = tmp_path_factory.mktemp('original').resolve() / 'demo'
    run('brief', folder, 'demo')
    return folder


@pytest.mark.parametrize('change', ['repin', 'page', 'missing', 'extra', 'report', 'pin'])
def test_refuses_changed_or_mixed_delivery_without_early_success(tmp_path, reference, change):
    folder = shutil.copytree(reference, tmp_path.resolve() / 'copy')
    case = folder / 'consistent'
    if change == 'repin':
        data = case / 'records.json'
        data.write_bytes(data.read_bytes() + b' ')
        pins = case / 'pins.json'
        values = json.loads(pins.read_bytes())
        values['records'] = sha256(data.read_bytes()).hexdigest()
        pins.write_text(json.dumps(values, indent=2) + '\n', encoding='utf-8')
    elif change == 'page':
        shutil.copyfile(folder / 'tradeoff/review/review.html', case / 'review/review.html')
    elif change == 'missing':
        (case / 'window.json').rename(tmp_path / 'withheld')
    elif change == 'extra':
        (folder / 'other').mkdir()
    elif change == 'report':
        (case / 'review/report.json').write_bytes(b'{}')
    else:
        (case / 'pins.json').write_bytes(b'{}')
    before = snapshot(folder)
    run('brief', folder, 'verify-demo', 2)
    assert before == snapshot(folder)
