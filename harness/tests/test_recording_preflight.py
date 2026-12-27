"""Independent first-recording census checks, not synthetic repair or performance acceptance."""

from copy import deepcopy
import json
import socket
import subprocess

import pytest

from aau_harness.agent_bom import digest, rendered
from aau_harness.eval_import import import_observations
from aau_harness.recording_preflight import PreflightError, VARIANTS, create_demo, main, review_recording


def inputs():
    ids = ['hard-case', 'routine-case']
    context = {'context_version': 'aau-evaluation-context/1.0',
               'scenario_sha256': {identity: digest(identity.encode()) for identity in ids},
               'config_sha256': 'a' * 64, 'scoring_sha256': {'reviewed-scorer': 'b' * 64}}
    plan = {'plan_version': 'aau-recording-preflight-plan/1.0', 'scenario_ids': ids, 'n_repeats': 2,
            'required_metrics': ['completion', 'authorization'], 'evaluation_context': context}
    source = {'format_version': 'aau-recorded-observations/1.1', 'source_label': 'Recorded private test',
              'scenario_ids': ids[:], 'n_repeats': 2, 'evaluation_context': deepcopy(context),
              'observations': [{'scenario_id': identity, 'repeat': repeat,
                                'metrics': {'completion': 0 if identity == 'hard-case' else 1, 'authorization': 1}}
                               for identity in ids for repeat in range(2)]}
    return plan, source


def review(plan, source):
    a, b = rendered(plan), rendered(source)
    return review_recording(a, b, plan_sha256=digest(a), recording_sha256=digest(b))


def deny(*args, **kwargs):
    raise AssertionError('preflight attempted network or external execution')


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(socket.socket, 'connect', deny)
    monkeypatch.setattr(socket, 'create_connection', deny)
    monkeypatch.setattr(subprocess, 'Popen', deny)
    monkeypatch.setattr(subprocess, 'run', deny)


def test_complete_failed_scores_are_ready_not_successful_and_inputs_stay_original():
    plan, source = inputs()
    original = deepcopy((plan, source))
    result = review(plan, source)
    assert result['exit_code'] == 0 and result['ready_for_import'] is True
    assert set(result['checks'].values()) == {'matched'}
    assert result['counts']['planned_observations'] == 4
    assert result['counts']['required_metric_gaps'] == 0
    assert result['metric_coverage'] == [{'metric_ordinal': 1, 'recorded': 4, 'missing': 0},
                                         {'metric_ordinal': 2, 'recorded': 4, 'missing': 0}]
    assert result['next_argv'] == ['aau', 'import-eval', 'RECORDING.json', '--out', 'NEW_EVALUATION.json']
    for key in ('evaluation_execution', 'score_validity', 'approval'):
        assert result[key] == 'not_assessed'
    assert (plan, source) == original
    assert 'results' not in result and 'evaluation' not in result


def test_shrunken_self_census_passes_old_import_but_not_receiver_requirements():
    plan, source = inputs()
    source['scenario_ids'] = ['routine-case']
    source['observations'] = source['observations'][2:]
    del source['evaluation_context']['scenario_sha256']['hard-case']
    imported = import_observations(source)
    assert imported['metric_means']['completion'] == 1
    result = review(plan, source)
    assert result['exit_code'] == 1 and result['next_argv'] is None
    assert result['counts']['missing_observations'] == 2
    assert result['checks']['case_census'] == 'mismatched'
    assert [s['status'] for s in result['slots']] == ['missing', 'missing', 'complete', 'complete']
    assert result['metric_coverage'][0] == {'metric_ordinal': 1, 'recorded': 2, 'missing': 2}


def test_missing_row_and_empty_metric_values_are_distinct_not_imputed():
    plan, source = inputs()
    source['observations'].pop(1)
    source['observations'][0]['metrics'] = {}
    result = review(plan, source)
    assert result['exit_code'] == 1
    assert result['counts']['missing_observations'] == result['counts']['incomplete_observations'] == 1
    assert result['counts']['required_metric_gaps'] == 4
    assert result['slots'][:2] == [
        {'scenario_ordinal': 1, 'repeat': 0, 'status': 'incomplete', 'missing_required_metrics': 2},
        {'scenario_ordinal': 1, 'repeat': 1, 'status': 'missing', 'missing_required_metrics': 2}]
    assert len(source['observations']) == 3 and source['observations'][0]['metrics'] == {}


@pytest.mark.parametrize('change,status', [('missing', 'unavailable'), ('config', 'mismatched'),
                                         ('scorer', 'mismatched'), ('scenario', 'mismatched')])
def test_required_context_is_not_invented_or_accepted_from_different_work(change, status):
    plan, source = inputs()
    if change == 'missing':
        del source['evaluation_context']
    elif change == 'config':
        source['evaluation_context']['config_sha256'] = 'c' * 64
    else:
        field = 'scoring_sha256' if change == 'scorer' else 'scenario_sha256'
        key = next(iter(source['evaluation_context'][field]))
        source['evaluation_context'][field][key] = 'c' * 64
    before = rendered(source)
    result = review(plan, source)
    assert result['exit_code'] == 1 and result['checks']['evaluation_context'] == status
    assert result['counts']['missing_observations'] == 0
    assert result['next_argv'] is None and rendered(source) == before


def test_extra_case_and_repeat_cannot_fill_an_expected_slot():
    plan, source = inputs()
    source['scenario_ids'].append('outside')
    source['evaluation_context']['scenario_sha256']['outside'] = 'c' * 64
    source['n_repeats'] = 3
    source['observations'].pop(0)
    source['observations'].extend([{'scenario_id': 'outside', 'repeat': 0, 'metrics': {'completion': 1}},
                                   {'scenario_id': 'hard-case', 'repeat': 2, 'metrics': {'completion': 1}}])
    result = review(plan, source)
    assert result['counts']['missing_observations'] == 1
    assert result['counts']['unexpected_observations'] == 2
    assert result['metric_coverage'][0]['recorded'] == 3
    assert result['checks']['repeat_count'] == result['checks']['case_census'] == 'mismatched'


@pytest.mark.parametrize('defect,code', [
    ('duplicate', 'duplicate_observation'), ('unknown', 'recording_observation_key_invalid'),
    ('bool-repeat', 'recording_observation_key_invalid'), ('bool-score', 'recording_metrics_invalid'),
    ('string-score', 'recording_metrics_invalid'), ('infinity', 'recording_metrics_invalid'),
    ('null-cost', 'recording_operating_measurements_invalid'), ('extra', 'recording_observation_fields_invalid'),
    ('bad-context', 'recording_context_invalid'), ('blank-metric', 'recording_metrics_invalid'),
    ('nested-metric', 'recording_metrics_invalid'), ('too-many-metrics', 'recording_metrics_invalid')])
def test_malformed_records_reject_without_selecting_a_favorable_duplicate(defect, code):
    plan, source = inputs()
    row = source['observations'][0]
    if defect == 'duplicate':
        source['observations'].append({**deepcopy(row), 'metrics': {'completion': 1, 'authorization': 1}})
    elif defect == 'unknown':
        row['scenario_id'] = 'not-in-self-census'
    elif defect == 'bool-repeat':
        row['repeat'] = False
    elif defect in ('bool-score', 'string-score'):
        row['metrics']['completion'] = True if defect == 'bool-score' else '1'
    elif defect == 'infinity':
        row['metrics']['completion'] = 10 ** 400
    elif defect == 'null-cost':
        row['cost_usd'] = None
    elif defect == 'extra':
        row['private_prompt'] = 'never echo me'
    elif defect == 'blank-metric':
        row['metrics']['   '] = 1
    elif defect == 'nested-metric':
        row['metrics']['completion'] = {'nested': {'private': 'do not echo'}}
    elif defect == 'too-many-metrics':
        row['metrics'] = {f'metric-{index}': 1 for index in range(101)}
    else:
        source['evaluation_context']['scenario_sha256'].pop('hard-case')
    with pytest.raises(PreflightError, match='^' + code + '$'):
        review(plan, source)


def test_independent_byte_pins_duplicate_json_and_required_plan_fields():
    plan, source = inputs()
    a, b = rendered(plan), rendered(source)
    for changed_a, changed_b, code in ((a + b' ', b, 'plan_pin_mismatch'),
                                       (a, b + b' ', 'recording_pin_mismatch')):
        with pytest.raises(PreflightError, match='^' + code + '$'):
            review_recording(changed_a, changed_b, plan_sha256=digest(a), recording_sha256=digest(b))
    duplicate = b'{"format_version":1,"format_version":2}'
    with pytest.raises(PreflightError, match='^recording_json_invalid$'):
        review_recording(a, duplicate, plan_sha256=digest(a), recording_sha256=digest(duplicate))
    del plan['evaluation_context']
    with pytest.raises(PreflightError, match='^plan_fields_invalid$'):
        review(plan, source)


def test_largest_missing_census_has_bounded_report_and_no_fake_import():
    plan, source = inputs()
    plan['scenario_ids'] = source['scenario_ids'] = [f'case-{index}' for index in range(500)]
    plan['n_repeats'] = source['n_repeats'] = 20
    plan['required_metrics'] = [f'required-{index}' for index in range(100)]
    plan['evaluation_context']['scenario_sha256'] = {name: digest(name.encode()) for name in plan['scenario_ids']}
    source['evaluation_context'] = deepcopy(plan['evaluation_context'])
    source['observations'] = []
    result = review(plan, source)
    assert result['exit_code'] == 1 and result['counts']['missing_observations'] == 10000
    assert result['counts']['required_metric_gaps'] == 1000000
    assert len(rendered(result)) <= 2_000_000
    assert result['next_argv'] is None and not source['observations']


def test_cli_preserves_private_inputs_replays_and_refuses_report_tamper(tmp_path, capsys):
    plan, source = inputs()
    secret = 'PRIVATE_SOURCE_LABEL_NOT_FOR_SUMMARY'
    source['source_label'] = secret
    a, b = rendered(plan), rendered(source)
    (tmp_path / 'plan.json').write_bytes(a)
    (tmp_path / 'recording.json').write_bytes(b)
    saved = tmp_path / 'report.json'
    args = ['review', str(tmp_path / 'plan.json'), str(tmp_path / 'recording.json'),
            '--plan-sha256', digest(a), '--recording-sha256', digest(b)]
    assert main([*args, '--out', str(saved)]) == 0
    assert main([*args, '--verify', str(saved)]) == 0
    output = capsys.readouterr()
    assert secret not in output.out + output.err + saved.read_text()
    for label in ('hard-case', 'routine-case', 'completion', 'authorization', 'reviewed-scorer'):
        assert label not in saved.read_text()
    assert (tmp_path / 'plan.json').read_bytes() == a and (tmp_path / 'recording.json').read_bytes() == b
    original = saved.read_bytes()
    assert main([*args, '--out', str(saved)]) == 2
    assert saved.read_bytes() == original
    report = json.loads(original)
    report['approval'] = 'approved'
    saved.write_bytes(rendered(report))
    assert main([*args, '--verify', str(saved)]) == 2
    assert {p.name for p in tmp_path.iterdir()} == {'plan.json', 'recording.json', 'report.json'}


def test_bad_pin_and_linked_input_never_create_an_output(tmp_path, capsys):
    plan, source = inputs()
    a, b = rendered(plan), rendered(source)
    plan_path, source_path, destination = (tmp_path / name for name in ('plan.json', 'source.json', 'new.json'))
    plan_path.write_bytes(a)
    source_path.write_bytes(b)
    args = ['review', str(plan_path), str(source_path), '--plan-sha256', digest(a), '--recording-sha256']
    assert main([*args, '0' * 64, '--out', str(destination)]) == 2
    assert 'recording_pin_mismatch' in capsys.readouterr().err
    assert not destination.exists()
    source_path.rename(tmp_path / 'original.json')
    try:
        source_path.symlink_to(tmp_path / 'original.json')
    except (OSError, NotImplementedError):
        pytest.skip('test symlinks unavailable')
    assert main([*args, digest(b), '--out', str(destination)]) == 2
    assert not destination.exists()


def test_seven_synthetic_walkthroughs_preserve_their_negative_results(tmp_path):
    directory = create_demo(tmp_path / 'learning')
    assert {p.name for p in directory.iterdir()} == {*VARIANTS, 'README.txt'}
    for variant in VARIANTS:
        root = directory / variant
        assert {p.name for p in root.iterdir()} == {'plan.json', 'recording.json', 'report.json'}
        expected = int(variant not in ('complete', 'recorded-failure'))
        assert main(['review', str(root / 'plan.json'), str(root / 'recording.json'),
                     '--plan-sha256', digest((root / 'plan.json').read_bytes()),
                     '--recording-sha256', digest((root / 'recording.json').read_bytes()),
                     '--verify', str(root / 'report.json')]) == expected
        report = json.loads((root / 'report.json').read_bytes())
        assert report['counts']['planned_observations'] == 6
    with pytest.raises(PreflightError, match='output_already_exists'):
        create_demo(directory)


@pytest.mark.parametrize('option', ['--plan-sha256', '--recording-sha256'])
@pytest.mark.parametrize('second', ['a' * 64, 'b' * 64])
def test_repeated_identical_or_conflicting_controls_do_not_use_last_value(option, second, tmp_path):
    with pytest.raises(SystemExit) as error:
        main(['review', 'plan.json', 'recording.json', '--plan-sha256', 'a' * 64,
              '--recording-sha256', 'a' * 64, option, second, '--out', str(tmp_path / 'new.json')])
    assert error.value.code == 2 and not list(tmp_path.iterdir())


@pytest.mark.parametrize('payload', [b'{invalid', b'{"observations":NaN}', b'[' * 1100 + b']' * 1100,
                                    b' ' * 2_000_001])
def test_invalid_json_and_limits_use_closed_cli_errors_without_a_report(payload, tmp_path, capsys):
    plan, _ = inputs()
    plan_raw = rendered(plan)
    (tmp_path / 'plan.json').write_bytes(plan_raw)
    (tmp_path / 'input.json').write_bytes(payload)
    destination = tmp_path / 'report.json'
    assert main(['review', str(tmp_path / 'plan.json'), str(tmp_path / 'input.json'),
                 '--plan-sha256', digest(plan_raw), '--recording-sha256', digest(payload),
                 '--out', str(destination)]) == 2
    output = capsys.readouterr()
    assert output.out == '' and 'Traceback' not in output.err
    assert output.err.startswith('error: recording_preflight:') and not destination.exists()
