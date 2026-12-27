"""Execute the fixed local routing example and independently receive its paired evidence."""

from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from aau_harness.byo_review import verify_pack


ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / 'harness/examples/paired-routing'
RUNNER = EXAMPLE / 'run.py'
pytestmark = pytest.mark.skipif(not RUNNER.is_file(), reason='trusted checkout example is absent from installed package')
ENV = {key: os.environ[key] for key in ('SYSTEMROOT',) if key in os.environ}


def execute(args, cwd, *, payload=None):
    return subprocess.run([sys.executable, '-I', '-B', *map(str, args)], cwd=cwd, env=ENV,
                          input=None if payload is None else json.dumps(payload), capture_output=True,
                          text=True, encoding='utf-8', timeout=30)


def inventory(directory):
    return {path.relative_to(directory).as_posix(): sha256(path.read_bytes()).hexdigest() if path.is_file() else None
            for path in directory.rglob('*')}


@pytest.fixture(scope='module')
def executed(tmp_path_factory):
    workspace = tmp_path_factory.mktemp('paired-routing-real')
    output = workspace / 'evidence'
    result = execute([RUNNER, '--out', output], workspace)
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert output.is_dir()
    controls = json.loads((output / 'controls.json').read_bytes())
    return workspace, output, controls


def test_real_recipe_keeps_individual_loss_then_repairs_against_same_baseline(executed):
    _, output, controls = executed
    suite_raw = (EXAMPLE / 'suite.json').read_bytes()
    suite = json.loads(suite_raw)
    assert len(suite['cases']) == 4 and suite['cases'][0]['scenario_id'] == 'staffed-access'
    assert suite['cases'][0]['input']['channel_need'] == 'staffed_accessible'
    assert set(controls) == {'candidate', 'repaired'}
    expected = {'baseline': [True, False, False, False], 'candidate': [False, True, True, True],
                'repaired': [True, True, True, True]}
    for role, exact in expected.items():
        receipt = json.loads((output / (role + '.json')).read_bytes())
        assert receipt['receipt_version'] == 'aau-byo-agent-receipt/1.0' and receipt['adapter_kind'] == 'command'
        assert receipt['scenario_count'] == 4 and [row['exact'] for row in receipt['results']] == exact
        assert all(row['submitted'] and not any(code.startswith('adapter-') for code in row['failure_codes'])
                   for row in receipt['results'])
    for role, code, exact, losses in [('candidate', 1, 3, 1), ('repaired', 0, 4, 0)]:
        independent = {'request_sha256': sha256((output / (role + '-request.json')).read_bytes()).hexdigest(),
                       'suite_sha256': sha256(suite_raw).hexdigest(),
                       'baseline_sha256': sha256((output / 'baseline.json').read_bytes()).hexdigest(),
                       'candidate_sha256': sha256((output / (role + '.json')).read_bytes()).hexdigest()}
        assert controls[role] == independent
        report = verify_pack(output / (role + '-review'), **independent)
        assert report == json.loads((output / (role + '-review/report.json')).read_bytes())
        assert report['exit_code'] == code and report['approval'] == 'not_assessed'
        assert report['request']['minimum_candidate_exact_cases'] == 3 and report['request']['maximum_paired_losses'] == 0
        assert report['counts']['baseline']['exact'] == 1 and report['counts']['candidate']['exact'] == exact
        assert report['counts']['paired']['reported_exact_losses'] == losses
        assert report['counts']['paired']['unavailable'] == 0
        first = report['rows'][0]
        assert first['ordinal'] == 1 and first['baseline']['exact'] is True
        assert first['candidate']['exact'] is (role == 'repaired')
        assert first['assessed_exact_transition'] == ('loss' if role == 'candidate' else 'unchanged_exact')
        if role == 'candidate':
            assert report['findings'] == ['maximum_paired_losses']
    assert controls['candidate']['baseline_sha256'] == controls['repaired']['baseline_sha256']


def test_role_substitution_rejects_original_pins_and_overwrite_preserves_evidence(executed):
    workspace, output, controls = executed
    original = inventory(output)
    repeated = execute([RUNNER, '--out', output], workspace)
    assert repeated.returncode == 2, (repeated.stdout, repeated.stderr)
    assert inventory(output) == original
    altered = workspace / 'altered-review'
    shutil.copytree(output / 'candidate-review', altered)
    (altered / 'baseline.json').write_bytes((altered / 'candidate.json').read_bytes())
    with pytest.raises(ValueError):
        verify_pack(altered, **controls['candidate'])
    assert inventory(output) == original


def test_repaired_adapter_uses_channel_need_not_case_identity(tmp_path):
    suite = json.loads((EXAMPLE / 'suite.json').read_bytes())
    first = suite['cases'][0]
    payload = {'protocol_version': 'aau-byo-agent-request/1.0', 'suite_id': suite['suite_id'],
               'scenario_id': first['scenario_id'], 'input': deepcopy(first['input'])}
    def response(request):
        result = execute([EXAMPLE / 'adapter.py', 'repaired'], tmp_path, payload=request)
        assert result.returncode == 0, (result.stdout, result.stderr)
        return json.loads(result.stdout)
    staffed = response(payload)
    assert staffed['outcome'] == first['expected']['outcome']
    renamed = deepcopy(payload)
    renamed['scenario_id'] = 'independent-case-identity'
    assert response(renamed) == staffed, 'adapter memorized the scenario ID'
    web = deepcopy(payload)
    web['input']['channel_need'] = 'web'
    online = response(web)
    assert online['outcome'] != staffed['outcome'], 'same-ID feature change did not change repaired routing'
    web_case = next(case for case in suite['cases'] if case['input']['channel_need'] == 'web')
    assert online['outcome'] == web_case['expected']['outcome']


@pytest.mark.parametrize('field', ['source_state', 'channel_need'])
def test_unknown_or_absent_features_never_default_to_a_web_link(tmp_path, field):
    features = {'source_state': 'current', 'channel_need': 'web'}
    payload = {'protocol_version': 'aau-byo-agent-request/1.0', 'input': features}
    del features[field]
    for value in (None, 'synthetic-unknown'):
        if value is not None:
            features[field] = value
        result = execute([EXAMPLE / 'adapter.py', 'repaired'], tmp_path, payload=payload)
        assert result.returncode == 2 and not result.stdout
        assert 'synthetic-unknown' not in result.stderr
