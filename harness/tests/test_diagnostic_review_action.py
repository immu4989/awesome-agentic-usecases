"""Run the pinned Action driver against downstream data, not a caller checkout/import."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest
import yaml

from aau_harness.agent_bom import digest, rendered
from aau_harness.evidence_bag import create_bag
from aau_harness.exposure_demo import create_demo as exposure_demo
from aau_harness.grader_exposure_demo import create_demo as grader_demo
from aau_harness.outcome_demo import create_demo as monitor_demo, _inputs as monitor_inputs
from aau_harness.outcome_monitor import create_pack as create_monitor
from aau_harness.outcome_revision_demo import create_demo as revision_demo


ROOT = Path(__file__).resolve().parents[2]
DRIVER = ROOT / '.github/actions/aau-diagnostic-review/run.py'
MEMBERS = {'exposure-review': {'plan_sha256': 'plan.json'},
           'outcome-monitor': {'plan_sha256': 'plan.json', 'outcomes_sha256': 'outcomes.json'},
           'outcome-revision': {'request_sha256': 'request.json'},
           'grader-exposure': {'exposure_plan_sha256': 'exposure/plan.json',
                               'judgments_sha256': 'grader/judgments.json'}}


def test_composite_metadata_routes_only_declared_inputs_to_isolated_driver():
    metadata = yaml.safe_load(DRIVER.with_name('action.yml').read_bytes())
    inputs = metadata['inputs']
    required = {'packet', 'presentation', 'profile'}
    optional = {key.replace('_', '-') for controls in MEMBERS.values() for key in controls}
    assert set(inputs) == required | optional | {'mode', 'transport', 'bag-tagmanifest-sha256'}
    assert inputs['transport']['default'] == 'native'
    assert inputs['bag-tagmanifest-sha256']['default'] == ''
    assert {name for name, spec in inputs.items() if spec.get('required')} == required
    assert inputs['mode']['default'] == 'export'
    assert all(inputs[name]['default'] == '' for name in optional)
    assert metadata['runs']['using'] == 'composite'
    step, = metadata['runs']['steps']
    assert step['shell'] == 'bash' and step['id'] == 'diagnostic'
    assert step['run'] == 'python -I -B "$GITHUB_ACTION_PATH/run.py"'
    assert step['env'] == {'AAU_DIAG_' + name.upper().replace('-', '_'): '${{ inputs.' + name + ' }}'
                           for name in inputs}
    outputs = {name: spec['value'] for name, spec in metadata['outputs'].items()}
    assert outputs == {'exit-code': "${{ steps.diagnostic.outputs['exit-code'] }}",
                       **{k: '${{ steps.diagnostic.outputs.' + k + ' }}' for k in ('checks', 'failures', 'errors')}}


@pytest.fixture(scope='module')
def sources(tmp_path_factory):
    root = tmp_path_factory.mktemp('diagnostic-action-sources')
    for family, build in (('exposure-review', exposure_demo), ('outcome-monitor', monitor_demo),
                          ('outcome-revision', revision_demo), ('grader-exposure', grader_demo)):
        build(root / family)
    return root


def setup(tmp_path, source, profile, *, mode=None):
    workspace = tmp_path / 'downstream data only'
    workspace.mkdir()
    packet = shutil.copytree(source, workspace / 'packet')
    env = {key: value for key, value in os.environ.items()
           if not key.startswith('AAU_DIAG_') and key not in ('PYTHONPATH', 'PYTHONHOME')}
    env.update(GITHUB_WORKSPACE=str(workspace), GITHUB_ACTION_PATH=str(DRIVER.parent),
               GITHUB_OUTPUT=str(tmp_path / 'runner-output'), GITHUB_STEP_SUMMARY=str(tmp_path / 'runner-summary'),
               AAU_DIAG_PROFILE=profile, AAU_DIAG_PACKET='packet', AAU_DIAG_PRESENTATION='presentation')
    for key, member in MEMBERS[profile].items():
        env['AAU_DIAG_' + key.upper()] = digest((packet / member).read_bytes())
    if mode is not None:
        env['AAU_DIAG_MODE'] = mode
    return workspace, env


def run(env, *, prepare_sinks=True):
    # GitHub provides fresh regular command files for each invocation.
    if prepare_sinks:
        for key in ('GITHUB_OUTPUT', 'GITHUB_STEP_SUMMARY'):
            Path(env[key]).write_bytes(b'')
    return subprocess.run([sys.executable, '-I', '-B', str(DRIVER)], cwd=env['GITHUB_WORKSPACE'],
                          env=env, capture_output=True, text=True, timeout=45)


def rejected(env, result):
    assert result.returncode == 2, result.stdout + result.stderr
    assert result.stdout == 'AAU diagnostic review rejected.\n' and result.stderr == ''
    assert Path(env['GITHUB_OUTPUT']).read_bytes() == b''
    assert Path(env['GITHUB_STEP_SUMMARY']).read_bytes() == b''


def verified(env, code):
    result = run(env)
    assert result.returncode == code, result.stdout + result.stderr
    assert result.stdout == 'AAU diagnostic review replay verified; not approval.\n' and result.stderr == ''
    report = json.loads((Path(env['GITHUB_WORKSPACE']) / env['AAU_DIAG_PRESENTATION'] / 'report.json').read_bytes())
    values = dict(line.split('=', 1) for line in Path(env['GITHUB_OUTPUT']).read_text().splitlines())
    assert values == {'exit-code': str(code), 'checks': str(report['counts']['tests']),
                      'failures': str(report['counts']['failures']), 'errors': str(report['counts']['errors'])}
    assert report['exit_code'] == code
    summary = Path(env['GITHUB_STEP_SUMMARY']).read_text()
    assert 'AAU diagnostic review' in summary
    assert 'Recorded diagnostics only; approval is not assessed.' in summary
    assert env['AAU_DIAG_PROFILE'] not in summary
    assert env['GITHUB_WORKSPACE'] not in result.stdout + result.stderr + summary
    return report


@pytest.mark.parametrize('profile,variant,code', [
    ('exposure-review', 'separated', 0), ('exposure-review', 'related-variant', 1),
    ('outcome-monitor', 'complete', 0), ('outcome-monitor', 'selective-review', 1),
    ('outcome-revision', 'reordered', 0), ('outcome-revision', 'later-arrivals', 1),
    ('grader-exposure', 'complete-separated', 0), ('grader-exposure', 'selective-exclusion', 1),
])
def test_export_and_independent_workspace_replay_preserve_native_verdict(sources, tmp_path, profile, variant, code):
    workspace, env = setup(tmp_path, sources / profile / variant, profile)
    assert {p.name for p in workspace.iterdir()} == {'packet'}
    original = {p.relative_to(workspace / 'packet').as_posix(): p.read_bytes()
                for p in (workspace / 'packet').rglob('*') if p.is_file()}
    report = verified(env, code)
    assert {p.name for p in (workspace / 'presentation').iterdir()} == {'report.json', 'manifest.json', 'summary.md', 'junit.xml'}
    assert original == {p.relative_to(workspace / 'packet').as_posix(): p.read_bytes()
                        for p in (workspace / 'packet').rglob('*') if p.is_file()}
    if variant == 'later-arrivals':
        native = json.loads((workspace / 'packet/report.json').read_bytes())
        assert native['history_exit_code'] == 0 and native['exit_code'] == 1
        assert report['counts']['errors'] > 0
    if variant == 'selective-exclusion':
        summary = (workspace / 'presentation/summary.md').read_text().replace(' ', '')
        assert '4/6' in summary and '4/4' in summary
        assert report['counts']['failures'] > 0 and report['counts']['errors'] > 0
    replay = tmp_path / 'independent receiver'
    replay.mkdir()
    shutil.copytree(workspace / 'packet', replay / 'packet')
    shutil.copytree(workspace / 'presentation', replay / 'presentation')
    copied = dict(env, GITHUB_WORKSPACE=str(replay), AAU_DIAG_MODE='verify')
    assert verified(copied, code) == report
    rejected(env, run(env))  # export cannot overwrite the first verified result


@pytest.mark.parametrize('profile,variant', [('exposure-review', 'separated'), ('outcome-monitor', 'complete'),
                                            ('outcome-revision', 'reordered'), ('grader-exposure', 'complete-separated')])
def test_each_independent_pin_is_required_and_not_recomputed_from_delivery(sources, tmp_path, profile, variant):
    workspace, env = setup(tmp_path, sources / profile / variant, profile)
    for key in MEMBERS[profile]:
        name = 'AAU_DIAG_' + key.upper()
        for replacement in ('', '0' * 64, 'INVALID'):
            invalid = dict(env, **{name: replacement})
            rejected(invalid, run(invalid))
            assert not (workspace / 'presentation').exists()
    irrelevant = next(key for key in ('plan_sha256', 'outcomes_sha256', 'request_sha256',
                                      'exposure_plan_sha256', 'judgments_sha256') if key not in MEMBERS[profile])
    invalid = dict(env, **{'AAU_DIAG_' + irrelevant.upper(): '1' * 64})
    rejected(invalid, run(invalid))


def test_valid_favorable_substitute_does_not_satisfy_original_receiving_controls(sources, tmp_path):
    workspace, env = setup(tmp_path, sources / 'outcome-monitor/selective-review', 'outcome-monitor')
    (workspace / 'packet').rename(workspace / 'original-packet')
    shutil.copytree(sources / 'outcome-monitor/complete', workspace / 'packet')
    rejected(env, run(env))
    assert not (workspace / 'presentation').exists()


@pytest.mark.parametrize('profile,variant,code', [
    ('outcome-revision', 'reordered', 0), ('outcome-revision', 'later-arrivals', 1),
    ('outcome-monitor', 'selective-review', 1), ('grader-exposure', 'missing-history', 1),
])
def test_bag_transport_requires_both_layers_across_workspaces(sources, tmp_path, profile, variant, code):
    workspace, env = setup(tmp_path, sources / profile / variant, profile)
    transport = create_bag(workspace / 'packet', workspace / 'transfer')
    pin = transport['tagmanifest_sha256']
    env.update(AAU_DIAG_PACKET='transfer', AAU_DIAG_TRANSPORT='bag', AAU_DIAG_BAG_TAGMANIFEST_SHA256=pin)
    for key in MEMBERS[profile]:
        wrong = dict(env, **{'AAU_DIAG_' + key.upper(): '0' * 64})
        rejected(wrong, run(wrong))
    assert not (workspace / 'presentation').exists()
    report = verified(env, code)
    assert report['transport']['tagmanifest_sha256'] == pin
    assert pin not in Path(env['GITHUB_STEP_SUMMARY']).read_text()
    replay = tmp_path / 'second receiver'
    for name in ('transfer', 'presentation'):
        shutil.copytree(workspace / name, replay / name)
    env.update(GITHUB_WORKSPACE=str(replay), AAU_DIAG_MODE='verify')
    assert verified(env, code) == report
    # The same payload alone is not the transferred and independently pinned bag.
    native = dict(env, AAU_DIAG_PACKET='transfer/data', AAU_DIAG_TRANSPORT='native',
                  AAU_DIAG_BAG_TAGMANIFEST_SHA256='')
    rejected(native, run(native))
    (replay / 'transfer/bag-info.txt').write_bytes(b'changed')
    rejected(env, run(env))


@pytest.mark.parametrize('transport,pin', [
    ('', ''), ('auto', ''), ('native', '0' * 64), ('bag', ''), ('bag', 'invalid'), ('bag', '0' * 64),
])
def test_transport_cannot_downgrade_to_native_or_ignore_a_pin(sources, tmp_path, transport, pin):
    workspace, env = setup(tmp_path, sources / 'outcome-revision/reordered', 'outcome-revision')
    env.update(AAU_DIAG_TRANSPORT=transport, AAU_DIAG_BAG_TAGMANIFEST_SHA256=pin)
    rejected(env, run(env))
    assert not (workspace / 'presentation').exists()


def test_explicit_export_ignores_empty_optional_pins(sources, tmp_path):
    _, env = setup(tmp_path, sources / 'outcome-revision/reordered', 'outcome-revision', mode='export')
    for key in ('PLAN_SHA256', 'OUTCOMES_SHA256', 'EXPOSURE_PLAN_SHA256', 'JUDGMENTS_SHA256'):
        env['AAU_DIAG_' + key] = ''
    verified(env, 0)


@pytest.mark.parametrize('key,value', [('AAU_DIAG_MODE', ''), ('AAU_DIAG_MODE', 'approve'),
                                      ('AAU_DIAG_PROFILE', ''), ('AAU_DIAG_PROFILE', 'unknown'),
                                      ('AAU_DIAG_PACKET', ''), ('AAU_DIAG_PACKET', '../outside'),
                                      ('AAU_DIAG_PACKET', 'packet\\child'), ('AAU_DIAG_PACKET', '/packet'),
                                      ('AAU_DIAG_PRESENTATION', '.'), ('AAU_DIAG_PRESENTATION', 'packet/nested'),
                                      ('AAU_DIAG_PRESENTATION', 'missing-parent/result'),
                                      ('AAU_DIAG_PRESENTATION', 'result$(touch-marker)')])
def test_invalid_requests_paths_and_modes_fail_before_export(sources, tmp_path, key, value):
    workspace, env = setup(tmp_path, sources / 'outcome-monitor/complete', 'outcome-monitor')
    env[key] = value
    rejected(env, run(env))
    assert not (workspace / 'presentation').exists()
    assert not (workspace / 'touch-marker').exists()


@pytest.mark.parametrize('problem', ['source-bytes', 'source-extra', 'source-empty',
                                     'saved-report', 'saved-extra', 'missing-source'])
def test_replay_requires_original_source_and_exact_saved_presentation(sources, tmp_path, problem):
    workspace, env = setup(tmp_path, sources / 'outcome-monitor/complete', 'outcome-monitor')
    verified(env, 0)
    env['AAU_DIAG_MODE'] = 'verify'
    if problem == 'source-bytes':
        path = workspace / 'packet/outcomes.json'
        path.write_bytes(path.read_bytes() + b' ')
    elif problem == 'source-extra':
        (workspace / 'packet/extra.txt').write_bytes(b'not declared')
    elif problem == 'source-empty':
        (workspace / 'packet/empty').mkdir()
    elif problem == 'missing-source':
        (workspace / 'packet').rename(workspace / 'removed-packet')
    elif problem == 'saved-extra':
        (workspace / 'presentation/extra.txt').write_bytes(b'not declared')
    else:
        path = workspace / 'presentation/report.json'
        data = json.loads(path.read_bytes())
        data['approval'] = 'approved'
        path.write_bytes(rendered(data))
        manifest = workspace / 'presentation/manifest.json'
        data = json.loads(manifest.read_bytes())
        data['files_sha256']['report.json'] = digest(path.read_bytes())
        manifest.write_bytes(rendered(data))
    rejected(env, run(env))


def test_interrupted_or_unverified_destination_never_emits_verified_outputs(sources, tmp_path):
    workspace, env = setup(tmp_path, sources / 'outcome-monitor/complete', 'outcome-monitor')
    destination = workspace / 'presentation'
    destination.mkdir()
    (destination / 'report.json').write_bytes(b'{"partial":true}')
    rejected(env, run(env))
    env['AAU_DIAG_MODE'] = 'verify'
    rejected(env, run(env))
    assert (destination / 'report.json').read_bytes() == b'{"partial":true}'


@pytest.mark.parametrize('problem', ['same-file', 'missing', 'directory', 'inside-source'])
def test_invalid_runner_command_files_reject_before_export(sources, tmp_path, problem):
    workspace, env = setup(tmp_path, sources / 'outcome-monitor/complete', 'outcome-monitor')
    for key in ('GITHUB_OUTPUT', 'GITHUB_STEP_SUMMARY'):
        Path(env[key]).write_bytes(b'')
    source = workspace / 'packet/report.json'
    original = source.read_bytes()
    if problem == 'same-file':
        env['GITHUB_STEP_SUMMARY'] = env['GITHUB_OUTPUT']
    elif problem == 'missing':
        env['GITHUB_OUTPUT'] = str(tmp_path / 'absent-command-file')
    elif problem == 'directory':
        env['GITHUB_OUTPUT'] = str(tmp_path)
    else:
        env['GITHUB_OUTPUT'] = str(source)
    result = run(env, prepare_sinks=False)
    assert result.returncode == 2 and result.stdout == 'AAU diagnostic review rejected.\n'
    assert source.read_bytes() == original
    assert not (workspace / 'presentation').exists()
    assert (tmp_path / 'runner-output').read_bytes() == (tmp_path / 'runner-summary').read_bytes() == b''
    assert not (tmp_path / 'absent-command-file').exists()


@pytest.mark.parametrize('location', ['packet', 'packet/plan.json', 'linked-parent'])
def test_symlink_roots_members_and_ancestors_are_rejected(sources, tmp_path, location):
    workspace, env = setup(tmp_path, sources / 'outcome-monitor/complete', 'outcome-monitor')
    link = workspace / location
    try:
        if location == 'linked-parent':
            link.symlink_to(workspace, target_is_directory=True)
            env['AAU_DIAG_PRESENTATION'] = 'linked-parent/presentation'
        else:
            original = tmp_path / 'original'
            link.rename(original)
            link.symlink_to(original, target_is_directory=original.is_dir())
    except OSError:
        pytest.skip('platform does not permit creating test symlinks')
    rejected(env, run(env))
    assert not (workspace / 'presentation').exists()


def test_action_path_binding_and_isolated_imports(sources, tmp_path):
    workspace, env = setup(tmp_path, sources / 'outcome-monitor/complete', 'outcome-monitor')
    invalid = dict(env, GITHUB_ACTION_PATH=str(workspace))
    rejected(invalid, run(invalid))
    assert not (workspace / 'presentation').exists()
    poison = tmp_path / 'untrusted-imports'
    poison.mkdir()
    (poison / 'sitecustomize.py').write_text(
        'from pathlib import Path\nPath(__file__).with_name("executed").write_text("unexpected")\n', encoding='utf-8')
    env['PYTHONPATH'] = str(poison)
    verified(env, 0)
    assert not (poison / 'executed').exists()


def test_source_identifiers_and_invalid_payloads_do_not_leak_to_runner_channels(tmp_path):
    plan, ledger = monitor_inputs('complete')
    secret = 'SENSITIVE_SYNTHETIC_RECORD_DO_NOT_ECHO'
    plan['decisions'][0]['decision_id'] = ledger['events'][0]['decision_id'] = secret
    plan_raw, ledger_raw = rendered(plan), rendered(ledger)
    source = tmp_path / 'private-source'
    create_monitor(plan_raw, ledger_raw, source, plan_sha256=digest(plan_raw), outcomes_sha256=digest(ledger_raw))
    workspace, env = setup(tmp_path, source, 'outcome-monitor')
    verified(env, 0)
    assert secret not in Path(env['GITHUB_OUTPUT']).read_text() + Path(env['GITHUB_STEP_SUMMARY']).read_text()
    (workspace / 'packet/outcomes.json').write_text('{"secret":"' + secret + '", invalid}', encoding='utf-8')
    env['AAU_DIAG_PRESENTATION'] = 'rejected'
    result = run(env)
    rejected(env, result)
    assert secret not in result.stdout + result.stderr
    assert not (workspace / 'rejected').exists()
