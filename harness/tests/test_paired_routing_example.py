"""Execute the fixed local routing example and independently receive its paired evidence."""

from copy import deepcopy
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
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


def test_offline_checkout_does_not_need_site_packages_or_a_toml_parser(tmp_path):
    # Python 3.10 has no tomllib. Model that specific constraint even on newer
    # runners, and disable all site packages rather than inheriting test extras.
    bootstrap = (
        "import runpy, sys; sys.modules['tomllib'] = sys.modules['tomli'] = None; "
        "sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')"
    )
    exercise = tmp_path / 'no installed dependencies'
    result = execute(['-S', '-c', bootstrap, RUNNER, '--out', exercise], tmp_path)
    assert result.returncode == 0, (result.stdout, result.stderr)
    pin = sha256((exercise / 'controls.json').read_bytes()).hexdigest()
    replay = execute(['-S', '-c', bootstrap, EXAMPLE / 'replay.py', exercise, '--controls-sha256', pin], tmp_path)
    assert replay.returncode == 0, (replay.stdout, replay.stderr)
    assert json.loads(replay.stdout)['controls_sha256'] == pin


@pytest.fixture(scope='module')
def executed(tmp_path_factory):
    workspace = tmp_path_factory.mktemp('paired-routing-real')
    output = workspace / 'evidence'
    result = execute([RUNNER, '--out', output], workspace)
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert output.is_dir()
    controls = json.loads((output / 'controls.json').read_bytes())
    assert 'controls_sha256: ' + sha256((output / 'controls.json').read_bytes()).hexdigest() in result.stdout.splitlines()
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


@pytest.fixture
def transferred(executed, tmp_path):
    _, source, _ = executed
    handoff = tmp_path / 'handoff'
    handoff.mkdir()
    shutil.copyfile(source / 'controls.json', handoff / 'controls.json')
    for role in ('candidate', 'repaired'):
        shutil.copytree(source / (role + '-review'), handoff / (role + '-review'))
    assert {path.name for path in handoff.iterdir()} == {'controls.json', 'candidate-review', 'repaired-review'}
    return handoff


def test_transfer_only_replay_is_passive_and_retains_adverse_candidate(transferred, tmp_path):
    pin = sha256((transferred / 'controls.json').read_bytes()).hexdigest()
    before = inventory(tmp_path)
    result = execute([EXAMPLE / 'replay.py', transferred, '--controls-sha256', pin], tmp_path)
    assert result.returncode == 0, (result.stdout, result.stderr)
    receipt = json.loads(result.stdout)
    assert receipt['controls_sha256'] == pin and receipt['schema'] == 'aau-routing-exercise-replay/1.0'
    assert {key: receipt[key] for key in ('synthetic', 'candidate_exit', 'repaired_exit', 'cases',
                                        'adapter_calls', 'approval')} == {
        'synthetic': True, 'candidate_exit': 1, 'repaired_exit': 0, 'cases': 4,
        'adapter_calls': 0, 'approval': 'not_assessed'}
    assert str(tmp_path) not in result.stdout and str(EXAMPLE) not in result.stdout
    assert inventory(tmp_path) == before, 'passive receiving created or changed files'


@pytest.mark.parametrize('defect', ['wrong-digest', 'changed-pack', 'freshly-pinned-role-inversion'])
def test_transfer_rejects_tamper_and_semantic_role_inversion_without_receipt(transferred, tmp_path, defect):
    controls_path = transferred / 'controls.json'
    pin = sha256(controls_path.read_bytes()).hexdigest()
    if defect == 'wrong-digest':
        pin = '0' * 64
    elif defect == 'changed-pack':
        source = transferred / 'candidate-review/candidate.json'
        source.write_bytes(source.read_bytes() + b' ')
    else:
        candidate, repaired = transferred / 'candidate-review', transferred / 'repaired-review'
        candidate.rename(transferred / 'swapping')
        repaired.rename(candidate)
        (transferred / 'swapping').rename(repaired)
        controls = json.loads(controls_path.read_bytes())
        controls_path.write_text(json.dumps({'candidate': controls['repaired'], 'repaired': controls['candidate']}),
                                 encoding='utf-8')
        pin = sha256(controls_path.read_bytes()).hexdigest()
        # Both packs still replay under their newly assigned pins: the failure
        # must be their inverted meaning, not an inconsistent byte manifest.
        for role in ('candidate', 'repaired'):
            assert verify_pack(transferred / (role + '-review'),
                               **json.loads(controls_path.read_bytes())[role])['exit_code'] == int(role == 'repaired')
    before = inventory(tmp_path)
    result = execute([EXAMPLE / 'replay.py', transferred, '--controls-sha256', pin], tmp_path)
    assert result.returncode == 2, (result.stdout, result.stderr)
    assert not result.stdout.strip(), 'refusal emitted an apparent replay receipt'
    assert inventory(tmp_path) == before, 'refused receiving wrote or changed files'


def test_replay_needs_neither_adapter_nor_network(transferred, monkeypatch):
    def unexpected(*args, **kwargs):
        raise AssertionError('passive replay requested an external operation')

    monkeypatch.setattr(subprocess, 'Popen', unexpected)
    monkeypatch.setattr(socket.socket, 'connect', unexpected)
    monkeypatch.setattr(socket, 'create_connection', unexpected)
    spec = importlib.util.spec_from_file_location('trusted_routing_replay', EXAMPLE / 'replay.py')
    replay = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(replay)
    pin = sha256((transferred / 'controls.json').read_bytes()).hexdigest()
    assert replay.replay(transferred, pin)['adapter_calls'] == 0
