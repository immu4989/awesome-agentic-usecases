"""Real isolated CLI joins and rejection checks for the synthetic pilot brief."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from aau_harness.pilot_flow import _payloads
from aau_harness.pilot_window import _derive


SCRIPT = Path(__file__).resolve().parents[2] / 'harness/tools/pilot_brief.py'
pytestmark = pytest.mark.skipif(sys.version_info < (3, 11) or not SCRIPT.is_file(),
                                reason='standalone pilot brief requires a Python 3.11+ checkout')
SOURCES = ('plan', 'window', 'records', 'strata')


def call(args, cwd):
    return subprocess.run([sys.executable, '-I', '-B', '-S', str(SCRIPT), *map(str, args)],
                          cwd=cwd, capture_output=True, text=True, timeout=60)


def command(sample, task, output, pins=None):
    pins = json.loads((sample / 'pins.json').read_bytes()) if pins is None else pins
    return [task, *(sample / (name + '.json') for name in SOURCES),
            *(value for name in SOURCES for value in (f'--{name}-sha256', pins[name])),
            '--report' if task == 'verify' else '--out', output]


@pytest.fixture(scope='module')
def demo(tmp_path_factory):
    workspace = tmp_path_factory.mktemp('independent-pilot-brief').resolve()
    result = call(['demo', '--out', workspace / 'demo'], workspace)
    assert result.returncode == 0, result.stderr
    assert {p.name for p in (workspace / 'demo').iterdir()} == {'tradeoff', 'partial', 'consistent'}
    return workspace / 'demo'


@pytest.mark.parametrize('name,code,unknown', [('tradeoff', 1, 0), ('partial', 1, 5), ('consistent', 0, 0)])
def test_real_cli_preserves_native_derivation_censuses_and_warnings(demo, tmp_path, name, code, unknown):
    sample, out = demo / name, tmp_path / 'review'
    raw = {key: (sample / (key + '.json')).read_bytes() for key in SOURCES}
    pins = {key: sha256(value).hexdigest() for key, value in raw.items()}
    assert json.loads((sample / 'pins.json').read_bytes()) == pins
    result = call(command(sample, 'create', out, pins), tmp_path)
    assert result.returncode == code, result.stderr
    assert {p.name for p in out.iterdir()} == {'report.json', 'review.html'}
    report = json.loads((out / 'report.json').read_bytes())
    assert report['exit_code'] == code and report['source_sha256'] == pins
    assert report['approval'] == 'not_assessed' and report['human_review_required'] is True
    ledger, _, _ = _derive(*(raw[key] for key in SOURCES[:3]),
                           **{key + '_sha256': pins[key] for key in SOURCES[:3]})
    ledger_pin = sha256(ledger).hexdigest()
    native, _ = _payloads(raw['plan'], ledger, pins['plan'], ledger_pin)
    assert report['derived_ledger_sha256'] == ledger_pin
    assert report['workload']['overall'] == native['analysis']
    assert report['endpoint_contrast'] == native['analysis']['contrast']
    for arm, counts in native['analysis']['arms'].items():
        assert report['time']['arms'][arm]['assigned'] == counts['assigned']
        assert report['time']['arms'][arm]['unknown'] == counts['missing']
    assert report['time']['arms']['candidate']['unknown'] == unknown
    assert report['time']['contrast']['direction'] == ('shorter' if code == 0 else 'longer')
    assert bool(report['flags']) == bool(code) and set(native['flags']) <= set(report['flags'])
    if name != 'consistent':
        arms = native['analysis']['arms']
        assert (arms['candidate']['successes'], arms['comparator']['successes']) == (76, 43)
        standardized = report['workload']['standardized']
        assert standardized['lower'] == {'numerator': -3, 'denominator': 40}
        assert standardized['upper'] == ({'numerator': 1, 'denominator': 20} if unknown else standardized['lower'])
        assert 'deadline_gain_with_longer_time' in report['flags']
    assert call(command(sample, 'verify', out), tmp_path).returncode == code
    assert (out / 'report.json').read_bytes() == (sample / 'review/report.json').read_bytes()
    published = (out / 'report.json').read_bytes() + (out / 'review.html').read_bytes()
    assert all(row['unit_id'].encode() not in published for row in json.loads(raw['plan'])['assignments'])
    assert b'"events"' not in published and not {'assignments', 'records', 'membership'} & report.keys()


@pytest.mark.parametrize('member', ['report.json', 'review.html'])
def test_changed_output_is_rejected_under_original_source_controls(demo, tmp_path, member):
    out = tmp_path / 'changed'
    shutil.copytree(demo / 'tradeoff/review', out)
    (out / member).write_bytes((out / member).read_bytes() + b'\n')
    assert call(command(demo / 'tradeoff', 'verify', out), tmp_path).returncode == 2


@pytest.mark.parametrize('source', SOURCES)
def test_each_independent_pin_is_required_to_match_before_output(demo, tmp_path, source):
    sample, out = demo / 'tradeoff', tmp_path / 'rejected'
    pins = json.loads((sample / 'pins.json').read_bytes())
    pins[source] = '0' * 64
    result = call(command(sample, 'create', out, pins), tmp_path)
    assert result.returncode == 2 and not out.exists()


def test_repinning_mismatched_cross_source_binding_does_not_make_a_valid_join(demo, tmp_path):
    sample, out = tmp_path / 'mismatch', tmp_path / 'rejected'
    shutil.copytree(demo / 'tradeoff', sample)
    records = json.loads((sample / 'records.json').read_bytes())
    records['window_sha256'] = '0' * 64
    (sample / 'records.json').write_text(json.dumps(records), encoding='utf-8')
    pins = {key: sha256((sample / (key + '.json')).read_bytes()).hexdigest() for key in SOURCES}
    result = call(command(sample, 'create', out, pins), tmp_path)
    assert result.returncode == 2 and not out.exists() and 'Traceback' not in result.stderr
