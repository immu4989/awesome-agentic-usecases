"""A ready claim or repaired manifest cannot substitute for the captured receiving chain."""

from copy import deepcopy
import json
import shutil
import socket
import subprocess

import pytest

from aau_harness import checked_import as checked, csv_preflight
from aau_harness.agent_bom import digest, rendered
from aau_harness.eval_import import import_observations


def deny(*args, **kwargs):
    raise AssertionError('checked import attempted network or external execution')


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(socket.socket, 'connect', deny)
    monkeypatch.setattr(socket, 'create_connection', deny)
    monkeypatch.setattr(subprocess, 'Popen', deny)
    monkeypatch.setattr(subprocess, 'run', deny)


def json_inputs(omitted=False):
    ids = ['hard-case', 'routine-case']
    context = {'context_version': 'aau-evaluation-context/1.0',
               'scenario_sha256': {name: digest(name.encode()) for name in ids},
               'config_sha256': 'a' * 64, 'scoring_sha256': {'reviewed': 'b' * 64}}
    plan = {'plan_version': 'aau-recording-preflight-plan/1.0', 'scenario_ids': ids, 'n_repeats': 2,
            'required_metrics': ['completion'], 'evaluation_context': context}
    source = {'format_version': 'aau-recorded-observations/1.1', 'source_label': 'PRIVATE_SOURCE_LABEL',
              'scenario_ids': ids[:], 'n_repeats': 2, 'evaluation_context': deepcopy(context),
              'observations': [{'scenario_id': name, 'repeat': repeat, 'metrics': {'completion': int(name != 'hard-case')}}
                               for name in ids for repeat in range(2)]}
    source['observations'][0]['cost_usd'] = 0.125
    if omitted:
        source['scenario_ids'] = ids[1:]
        source['observations'] = source['observations'][2:]
        del source['evaluation_context']['scenario_sha256']['hard-case']
    files = {'plan.json': b'\n' + rendered(plan), 'recording.json': b' \n' + rendered(source)}
    return files, {'plan_sha256': digest(files['plan.json']), 'recording_sha256': digest(files['recording.json'])}


def csv_inputs(variant='recorded-failure'):
    plan, mapping, source = csv_preflight.demo_inputs(variant)
    a, b = rendered(plan), rendered(mapping)
    controls = {'plan_sha256': digest(a), 'mapping_sha256': digest(b), 'source_sha256': digest(source)}
    _, files = csv_preflight._payloads(a, b, source, **controls)
    return files, controls


def write_files(folder, files):
    folder.mkdir()
    for name, raw in files.items():
        (folder / name).write_bytes(raw)


def options(controls):
    return [part for key, value in controls.items() for part in ('--' + key.replace('_', '-'), value)]


@pytest.mark.parametrize('input_format', ['json', 'csv'])
def test_native_normalization_original_bytes_and_replay_in_another_workspace(tmp_path, input_format):
    files, controls = json_inputs() if input_format == 'json' else csv_inputs()
    original = dict(files)
    output = tmp_path / 'handoff'
    report = checked.create_pack(files, output, input_format=input_format, controls=controls)
    assert report == checked.verify_pack(output, input_format=input_format, controls=controls)
    expected = rendered(import_observations(json.loads(files['recording.json'])))
    assert (output / 'evaluation.json').read_bytes() == expected
    assert all((output / 'source' / name).read_bytes() == raw for name, raw in files.items())
    assert report['evaluation_sha256'] == digest(expected)
    assert report['report_version'] == 'aau-checked-import/1.0' and report['exit_code'] == 0
    assert report['ready_for_import'] is True
    assert all(report[key] == 'not_assessed' for key in ('approval', 'score_validity', 'evaluation_execution'))
    normalized = json.loads(expected)
    assert any(row['metrics']['completion'] == 0 for row in normalized['results'])
    if input_format == 'json':
        assert normalized['results'][0]['cost_usd'] == 0.125
        assert 'cost_usd' not in normalized['results'][1]
        assert 'PRIVATE_SOURCE_LABEL' not in (output / 'report.json').read_text()
    else:
        assert (output / 'source/source.csv').read_bytes().startswith(b'\xef\xbb\xbf')
        assert b'\r\n' in (output / 'source/source.csv').read_bytes()
    transferred = shutil.copytree(output, tmp_path / 'different workspace')
    assert checked.verify_pack(transferred, input_format=input_format, controls=controls) == report
    assert files == original


@pytest.mark.parametrize('input_format', ['json', 'csv'])
def test_self_census_importability_cannot_hide_receiver_omissions(tmp_path, input_format):
    files, controls = json_inputs(omitted=True) if input_format == 'json' else csv_inputs('shrunken-census')
    assert import_observations(json.loads(files['recording.json']))['results']
    with pytest.raises(checked.NotReadyError, match='^preflight_not_ready$'):
        checked.create_pack(files, tmp_path / 'must-not-exist', input_format=input_format, controls=controls)
    assert not (tmp_path / 'must-not-exist').exists()


def test_json_cli_checks_and_normalizes_the_same_two_reads(tmp_path, monkeypatch, capsys):
    files, controls = json_inputs()
    source = tmp_path / 'inputs'
    write_files(source, files)
    output = tmp_path / 'handoff'
    original_read, calls = checked._read, []

    def changed_after_read(path):
        raw = original_read(path)
        calls.append(path.name)
        if path.name == 'recording.json':
            path.write_bytes(b'{}')
        return raw

    monkeypatch.setattr(checked, '_read', changed_after_read)
    assert checked.main(['create-json', str(source / 'plan.json'), str(source / 'recording.json'),
                         *options(controls), '--out', str(output)]) == 0
    assert calls == ['plan.json', 'recording.json']
    assert (source / 'recording.json').read_bytes() == b'{}'
    assert (output / 'source/recording.json').read_bytes() == files['recording.json']
    assert (output / 'evaluation.json').read_bytes() == rendered(import_observations(json.loads(files['recording.json'])))
    assert 'PRIVATE_SOURCE_LABEL' not in capsys.readouterr().out


def test_csv_cli_uses_one_capture_even_if_original_is_moved_afterward(tmp_path, monkeypatch):
    files, controls = csv_inputs()
    source = tmp_path / 'preflight'
    write_files(source, files)
    capture, calls = checked._capture, []

    def captured_then_moved(path):
        result = capture(path)
        calls.append(path)
        source.rename(tmp_path / 'original-moved')
        return result

    monkeypatch.setattr(checked, '_capture', captured_then_moved)
    output = tmp_path / 'handoff'
    assert checked.main(['create-csv', str(source), *options(controls), '--out', str(output)]) == 0
    assert calls == [source] and not source.exists()
    assert (output / 'source/source.csv').read_bytes() == files['source.csv']
    assert (output / 'evaluation.json').read_bytes() == rendered(import_observations(json.loads(files['recording.json'])))


def test_verification_uses_one_capture_not_later_reads(tmp_path, monkeypatch):
    files, controls = json_inputs()
    output = tmp_path / 'handoff'
    report = checked.create_pack(files, output, input_format='json', controls=controls)
    capture, calls = checked._capture, []

    def captured_then_moved(path):
        result = capture(path)
        calls.append(path)
        path.rename(tmp_path / 'moved-packet')
        return result

    monkeypatch.setattr(checked, '_capture', captured_then_moved)
    assert checked.verify_pack(output, input_format='json', controls=controls) == report
    assert calls == [output] and not output.exists()


def rehash(folder):
    manifest = {'pack_version': 'aau-checked-import-pack/1.0',
                'files_sha256': {path.relative_to(folder).as_posix(): digest(path.read_bytes())
                                 for path in sorted(folder.rglob('*')) if path.is_file() and path.name != 'manifest.json'}}
    # Native source/manifest.json is itself a required outer-manifest member.
    if (folder / 'source/manifest.json').is_file():
        manifest['files_sha256']['source/manifest.json'] = digest((folder / 'source/manifest.json').read_bytes())
    (folder / 'manifest.json').write_bytes(rendered(manifest))


@pytest.mark.parametrize('member', ['evaluation.json', 'preflight.json', 'report.json', 'README.txt',
                                   'source/recording.json', 'extra.txt', 'missing', 'empty-directory'])
def test_repaired_manifest_does_not_authorize_changed_or_incomplete_handoff(tmp_path, member):
    files, controls = json_inputs()
    output = tmp_path / 'handoff'
    checked.create_pack(files, output, input_format='json', controls=controls)
    if member == 'missing':
        (output / 'preflight.json').unlink()
    elif member == 'empty-directory':
        (output / 'unrequested').mkdir()
    else:
        (output / member).write_bytes(b'{"ready_for_import":true,"approval":"approved"}\n')
    rehash(output)
    with pytest.raises(checked.CheckedImportError):
        checked.verify_pack(output, input_format='json', controls=controls)


def test_forged_csv_preflight_is_rejected_before_import_even_with_repaired_native_manifest(tmp_path):
    files, controls = csv_inputs('shrunken-census')
    preflight = json.loads(files['preflight.json'])
    preflight.update(exit_code=0, ready_for_import=True)
    files['preflight.json'] = rendered(preflight)
    manifest = json.loads(files['manifest.json'])
    manifest['files_sha256']['preflight.json'] = digest(files['preflight.json'])
    files['manifest.json'] = rendered(manifest)
    with pytest.raises(checked.CheckedImportError, match='csv_preflight_packet_does_not_recompute'):
        checked.create_pack(files, tmp_path / 'new', input_format='csv', controls=controls)
    assert not (tmp_path / 'new').exists()


@pytest.mark.parametrize('input_format', ['json', 'csv'])
def test_all_control_roles_are_exact_independent_and_required(tmp_path, input_format):
    files, controls = json_inputs() if input_format == 'json' else csv_inputs()
    for key in controls:
        for invalid in ({k: v for k, v in controls.items() if k != key}, {**controls, key: '0' * 64}):
            with pytest.raises(checked.CheckedImportError):
                checked.create_pack(files, tmp_path / 'new', input_format=input_format, controls=invalid)
            assert not (tmp_path / 'new').exists()
    with pytest.raises(checked.CheckedImportError, match='exact_controls_required'):
        checked.create_pack(files, tmp_path / 'new', input_format=input_format, controls={**controls, 'unexpected_sha256': 'a' * 64})


def test_cli_omissions_are_one_invalid_or_forged_inputs_two_and_neither_writes(tmp_path, capsys):
    files, controls = json_inputs(omitted=True)
    write_files(tmp_path / 'inputs', files)
    output = tmp_path / 'new'
    args = ['create-json', str(tmp_path / 'inputs/plan.json'), str(tmp_path / 'inputs/recording.json'),
            *options(controls), '--out', str(output)]
    assert checked.main(args) == 1 and not output.exists()
    assert 'preflight_not_ready' in capsys.readouterr().err
    (tmp_path / 'inputs/recording.json').write_bytes(b'not valid JSON')
    assert checked.main(args) == 2 and not output.exists()
    assert 'not valid JSON' not in capsys.readouterr().err


@pytest.mark.parametrize('key', ['plan_sha256', 'recording_sha256', 'mapping_sha256', 'source_sha256'])
def test_repeated_control_options_are_not_last_wins(key, tmp_path):
    mode = 'json' if key == 'recording_sha256' else 'csv'
    controls = {name: 'a' * 64 for name in checked.PINS[mode]}
    args = (['create-json', 'plan.json', 'recording.json'] if mode == 'json' else ['create-csv', 'source'])
    assert checked.main([*args, *options(controls), '--' + key.replace('_', '-'), 'b' * 64,
                         '--out', str(tmp_path / 'new')]) == 2
    assert not list(tmp_path.iterdir())


def test_existing_outputs_links_extra_source_files_and_format_switch_reject(tmp_path):
    files, controls = json_inputs()
    output = tmp_path / 'handoff'
    checked.create_pack(files, output, input_format='json', controls=controls)
    original = (output / 'evaluation.json').read_bytes()
    with pytest.raises(checked.CheckedImportError):
        checked.create_pack(files, output, input_format='json', controls=controls)
    assert (output / 'evaluation.json').read_bytes() == original
    with pytest.raises(checked.CheckedImportError):
        checked.verify_pack(output, input_format='csv', controls={key: 'a' * 64 for key in checked.PINS['csv']})
    with pytest.raises(checked.CheckedImportError):
        checked.create_pack({**files, 'extra.json': b'{}'}, tmp_path / 'extra', input_format='json', controls=controls)
    linked = tmp_path / 'link'
    try:
        linked.symlink_to(output, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip('test symlinks unavailable')
    with pytest.raises(checked.CheckedImportError):
        checked.verify_pack(linked, input_format='json', controls=controls)


def test_demo_has_two_real_normalized_zero_score_examples_and_no_omitted_outputs(tmp_path):
    root = checked.create_demo(tmp_path / 'learning')
    assert {p.name for p in root.iterdir()} == {'json-recorded-failure', 'csv-recorded-failure',
                                               'json-omitted-input', 'csv-omitted-input', 'README.txt'}
    for mode in ('json', 'csv'):
        packet = root / (mode + '-recorded-failure')
        report = json.loads((packet / 'report.json').read_bytes())
        assert report == checked.verify_pack(packet, input_format=mode, controls=report['controls'])
        assert report['counts']['planned_observations'] == report['counts']['provided_observations'] == 12
        evaluation = json.loads((packet / 'evaluation.json').read_bytes())
        assert sum(row['metrics']['completion'] == 0 for row in evaluation['results']) == 1
        assert not (root / (mode + '-must-not-exist')).exists()
