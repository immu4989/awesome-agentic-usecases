"""Compare native endpoint and timing evidence across isolated checkout-tool runs."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


TOOL = Path(__file__).resolve().parents[1] / 'tools/pilot_time.py'
pytestmark = pytest.mark.skipif(sys.version_info < (3, 11) or not TOOL.is_file(),
                                reason='checkout tool requires Python 3.11+')
NAMES = ('plan', 'window', 'records')
DAY = 86400


def invoke(*args, expected=0):
    done = subprocess.run([sys.executable, '-I', '-B', '-S', TOOL, *args],
                          cwd=TOOL.parent.parent, capture_output=True, timeout=30)
    assert done.returncode == expected, (done.stdout, done.stderr)
    assert b'service-00' not in done.stdout + done.stderr
    assert b'Traceback' not in done.stderr


@pytest.fixture(scope='module')
def examples(tmp_path_factory):
    root = tmp_path_factory.mktemp('times').resolve() / 'comparisons'
    invoke('demo', '--out', root)
    return root


def args(case, pins=None):
    if pins is None:
        pins = json.loads((case / 'pins.json').read_bytes())
    return [*(case / f'{k}.json' for k in NAMES), *(part for k in NAMES for part in (f'--{k}-sha256', pins[k]))]


def report(case):
    return json.loads((case / 'review/report.json').read_bytes())


@pytest.mark.parametrize('name, day_bounds, code', [
    ('continuous', (-1.5, -1.5), 0), ('reopened', (5, 5), 1), ('partial', (-2, 5.5), 1),
    ('at-deadline', (-1.5, -1.5), 1), ('after-deadline', (-1.5, -1.5), 0),
])
def test_rebuild_and_refuse_modified_outputs(examples, tmp_path, name, day_bounds, code):
    case = examples / name
    folder = tmp_path.resolve() / 'review'
    invoke('create', *args(case), '--out', folder, expected=code)
    invoke('verify', *args(case), '--report', folder, expected=code)
    invoke('create', *args(case), '--out', folder, expected=2)
    result = report(case)
    assert result['exit_code'] == code and result['approval'] == 'not_assessed'
    assert result['human_review_required'] and len(result['rows']) == 8
    assert {p.name for p in folder.iterdir()} == {'review.html', 'report.json'}
    for path in folder.iterdir():
        assert path.read_bytes() == (case / 'review' / path.name).read_bytes()
        assert b'service-00' not in path.read_bytes()
    for key, value in zip(('lower_s', 'upper_s'), day_bounds):
        assert result['analysis']['contrast'][key] == {'numerator': int(value * DAY), 'denominator': 1}
    for name in ('review.html', 'report.json'):
        path = folder / name
        original = path.read_bytes()
        path.write_bytes(original + b' ')
        invoke('verify', *args(case), '--report', folder, expected=2)
        path.write_bytes(original)


def test_native_success_does_not_suppress_longer_unfulfilled_time(examples):
    continuous = report(examples / 'continuous')
    reopened = report(examples / 'reopened')
    assert reopened['endpoint_flags'] == continuous['endpoint_flags'] == []
    assert reopened['endpoint_contrast'] == continuous['endpoint_contrast']
    assert [r['rows'][0]['lower_s'] for r in (continuous, reopened)] == [2 * DAY, 28 * DAY]
    assert 'deadline_gain_with_longer_time' in reopened['flags']
    at, after = (report(examples / key) for key in ('at-deadline', 'after-deadline'))
    assert at['analysis'] == after['analysis']
    assert at['rows'][0]['outcome'] == 'failure' and after['rows'][0]['outcome'] == 'success'
    assert at['endpoint_flags'] == ['positive_difference_not_established']


@pytest.mark.parametrize('source', NAMES)
def test_retained_source_controls(examples, source):
    folder = examples / 'continuous'
    values = args(folder)
    idx = values.index(f'--{source}-sha256')
    invoke('verify', *values, *values[idx:idx + 2], '--report', folder / 'review', expected=2)
    values[idx + 1] = 'b' * 64
    invoke('verify', *values, '--report', folder / 'review', expected=2)


def test_omission_and_crossovers_keep_original_assignment_even_with_new_pin(examples, tmp_path):
    case = shutil.copytree(examples / 'continuous', tmp_path.resolve() / 'case')
    records = case / 'records.json'
    raw = json.loads(records.read_bytes())
    raw['records'].pop(0)
    raw['records'][0]['received'] = 'comparator'
    raw['records'].reverse()
    records.write_bytes(json.dumps(raw).encode())
    pins = json.loads((case / 'pins.json').read_bytes())
    pins['records'] = sha256(records.read_bytes()).hexdigest()
    invoke('create', *args(case, pins), '--out', case / 'new', expected=1)
    result = json.loads((case / 'new/report.json').read_bytes())
    assert result['rows'][0]['reason'] == 'omitted_row'
    assert result['rows'][1]['assigned'] == 'candidate'
    assert 'service_crossover' in result['flags']
    assert result['analysis']['arms']['candidate']['assigned'] == 4
    assert result['analysis']['arms']['candidate']['unknown'] == 1
    raw['records'].append(raw['records'][0])
    records.write_bytes(json.dumps(raw).encode())
    pins['records'] = sha256(records.read_bytes()).hexdigest()
    invoke('create', *args(case, pins), '--out', case / 'never', expected=2)
    assert not (case / 'never').exists()
