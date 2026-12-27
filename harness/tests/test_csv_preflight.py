"""Independent source-chain and incomplete-CSV checks; no agent or network executes."""

from copy import deepcopy
import csv
from io import StringIO
import json
from pathlib import Path
import shutil
import socket
import subprocess

import pytest

from aau_harness import csv_preflight as module
from aau_harness.agent_bom import MAX_JSON_BYTES, digest, rendered
from aau_harness.eval_csv import create_csv_pack, csv_payloads, parse_csv_recording
from aau_harness.recording_preflight import review_recording


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def deny(*args, **kwargs):
        raise AssertionError('CSV preflight attempted external execution')
    for owner, name in ((socket, 'create_connection'), (socket.socket, 'connect'),
                        (subprocess, 'run'), (subprocess, 'Popen')):
        monkeypatch.setattr(owner, name, deny)


def inputs():
    context = {'context_version': 'aau-evaluation-context/1.0',
               'scenario_sha256': {'alpha': '1' * 64, 'beta': '2' * 64},
               'config_sha256': '3' * 64, 'scoring_sha256': {'mechanics': '4' * 64}}
    plan = {'plan_version': 'aau-recording-preflight-plan/1.0', 'scenario_ids': ['alpha', 'beta'],
            'n_repeats': 2, 'required_metrics': ['completion', 'guard'], 'evaluation_context': context}
    mapping = {'plan_version': 'aau-csv-observation-import/1.0', 'source_label': 'Synthetic source',
               'scenario_ids': ['alpha', 'beta'], 'n_repeats': 2, 'evaluation_context': deepcopy(context),
               'columns': {'scenario_id': 'case', 'repeat': 'attempt',
                           'metrics': {'completion': 'done', 'guard': 'safe'},
                           'operating': {'cost_usd': 'usd', 'latency_s': 'seconds', 'n_api_calls': 'calls'}}}
    source = (b'\xef\xbb\xbfcase,attempt,done,safe,usd,seconds,calls\r\n'
              b'alpha,0,1,0,0.1,2,1\r\nalpha,1,0,0,,,\r\n'
              b'beta,0,1,0,0,3,2\r\nbeta,1,1,0,0,4,2\r\n')
    return plan, mapping, source


def arguments(plan, mapping, source):
    a, b = rendered(plan), rendered(mapping)
    return a, b, source, {'plan_sha256': digest(a), 'mapping_sha256': digest(b), 'source_sha256': digest(source)}


def create(directory, values=None):
    a, b, c, pins = arguments(*(values or inputs()))
    report = module.create_pack(a, b, c, directory, **pins)
    assert module.verify_pack(directory, **pins) == report
    return report, pins


def test_source_chain_is_byte_exact_and_zero_score_is_ready(tmp_path):
    report, pins = create(tmp_path / 'packet')
    packet = tmp_path / 'packet'
    assert {p.name for p in packet.iterdir()} == module.FILES
    assert report['exit_code'] == 0 and report['ready_for_import'] is True
    assert report['counts']['planned_observations'] == 4
    assert report['controls'] == pins and report['csv_utf8_bom'] is True
    assert (packet / 'source.csv').read_bytes() == inputs()[2]
    recording = json.loads((packet / 'recording.json').read_bytes())
    assert recording['observations'][1]['metrics']['completion'] == 0
    assert 'cost_usd' not in recording['observations'][1]
    assert recording['evaluation_context'] == inputs()[1]['evaluation_context']
    native = review_recording((packet / 'plan.json').read_bytes(), (packet / 'recording.json').read_bytes(),
                              plan_sha256=pins['plan_sha256'], recording_sha256=report['recording_sha256'])
    assert (packet / 'preflight.json').read_bytes() == rendered(native)
    assert report['checks'] == native['checks'] and report['counts'] == native['counts']
    assert all(report[key] == 'not_assessed' for key in ('context_authenticity', 'recording_authenticity',
                                                       'score_validity', 'approval'))
    assert not (packet / 'evaluation.json').exists()


def test_missing_rows_are_retained_but_strict_csv_import_still_rejects(tmp_path):
    plan, mapping, source = inputs()
    source = source[:source.index(b'beta,0')]
    report, _ = create(tmp_path / 'preflight', (plan, mapping, source))
    assert report['exit_code'] == 1
    assert report['counts']['missing_observations'] == 2
    assert report['counts']['provided_observations'] == 2
    assert report['counts']['required_metric_gaps'] == 4
    assert report['checks']['case_census'] == 'matched'
    assert json.loads((tmp_path / 'preflight/recording.json').read_bytes())['observations'][1]['metrics']['completion'] == 0
    with pytest.raises(ValueError):
        create_csv_pack(mapping, source, tmp_path / 'strict')
    assert not (tmp_path / 'strict').exists()


def test_shrunken_mapping_does_not_shrink_independent_denominator(tmp_path):
    plan, mapping, source = inputs()
    mapping['scenario_ids'] = ['alpha']
    del mapping['evaluation_context']['scenario_sha256']['beta']
    source = source[:source.index(b'beta,0')]
    report, _ = create(tmp_path / 'packet', (plan, mapping, source))
    assert report['counts']['planned_observations'] == 4
    assert report['counts']['declared_scenarios'] == 1
    assert report['counts']['missing_observations'] == 2
    assert report['checks']['case_census'] == report['checks']['evaluation_context'] == 'mismatched'


@pytest.mark.parametrize('change,check,result', [('blank', 'required_metrics', 'mismatched'),
                                               ('missing-context', 'evaluation_context', 'unavailable'),
                                               ('changed-context', 'evaluation_context', 'mismatched'),
                                               ('header-only', 'observation_census', 'mismatched')])
def test_valid_incomplete_inputs_produce_diagnostic_packets(tmp_path, change, check, result):
    plan, mapping, source = inputs()
    if change == 'blank':
        source = source.replace(b'alpha,0,1,0', b'alpha,0, ,0')
    elif change == 'missing-context':
        del mapping['evaluation_context']
    elif change == 'changed-context':
        mapping['evaluation_context']['config_sha256'] = '5' * 64
    else:
        source = source.splitlines(keepends=True)[0]
    report, _ = create(tmp_path / 'packet', (plan, mapping, source))
    assert report['exit_code'] == 1 and report['checks'][check] == result
    recording = json.loads((tmp_path / 'packet/recording.json').read_bytes())
    if change == 'blank':
        assert 'completion' not in recording['observations'][0]['metrics']
        assert report['counts']['incomplete_observations'] == 1
    elif change == 'missing-context':
        assert 'evaluation_context' not in recording
    elif change == 'header-only':
        assert recording['observations'] == [] and report['counts']['missing_observations'] == 4


def test_shared_parser_matches_original_conversion_bytes():
    root = Path(__file__).resolve().parents[1] / 'examples/evaluation-review'
    mapping = json.loads((root / 'csv-plan.json').read_bytes())
    source = (root / 'scored-observations.csv').read_bytes()
    _, files = csv_payloads(mapping, source)
    # Captured before extracting the shared parser: the old six-file conversion is unchanged.
    assert {name: digest(raw) for name, raw in files.items()} == {
        'source.csv': 'f16b9cd3e2b4f58e920de7dabd7f0ee826a233eac691fe0550dda62bbd710fcf',
        'plan.json': '9d069bad694d50fb08d6b4ff8c8351878334635c35a9bdbb4eccb58efd0c84b1',
        'recording.json': '703f197ea68c03865a26f5937929f208dbe563c50b2660b32609ea8533e78b89',
        'evaluation.json': 'fae28d4b88914afa9c5394d6954233ac4d02366ab5511dc62a4c404399d952bf',
        'conversion.json': 'cc12e3a605bc2b3dee67a579e5bd2e423e5d4486a47d38f3f2c261c3a9fd1ba8',
        'manifest.json': '8c201a54d7ba010c3ca89b16262c18626b0b1ca2590c938f0ef054b9bbf4f204',
    }
    assert files['recording.json'] == rendered(parse_csv_recording(mapping, source))


def test_header_permutation_preserves_meaning_and_source_is_still_distinct(tmp_path):
    plan, mapping, source = inputs()
    rows = list(csv.reader(StringIO(source.decode('utf-8-sig'), newline='')))
    stream = StringIO(newline='')
    csv.writer(stream, lineterminator='\n').writerows([list(reversed(row)) for row in rows])
    reversed_source = stream.getvalue().encode()
    first, _ = create(tmp_path / 'first', (plan, mapping, source))
    second, _ = create(tmp_path / 'second', (plan, mapping, reversed_source))
    assert first['recording_sha256'] == second['recording_sha256']
    assert first['controls']['source_sha256'] != second['controls']['source_sha256']


@pytest.mark.parametrize('defect', ['duplicate-row', 'out-of-census', 'one-based-repeat', 'float-repeat',
                                   'blank-id', 'extra-header', 'duplicate-header', 'short-row', 'blank-row',
                                   'bad-quote', 'nul', 'utf16', 'empty', 'oversized', 'semicolon', 'too-many-rows'])
def test_ambiguous_csv_is_rejected_before_output(tmp_path, defect):
    plan, mapping, source = inputs()
    lines = source.splitlines(keepends=True)
    if defect == 'duplicate-row':
        source += lines[1]
    elif defect == 'out-of-census':
        source = source.replace(b'alpha,0', b'not-planned,0')
    elif defect in ('one-based-repeat', 'float-repeat', 'blank-id'):
        source = source.replace(b'alpha,0', {'one-based-repeat': b'alpha,2', 'float-repeat': b'alpha,0.0',
                                            'blank-id': b',0'}[defect])
    elif defect == 'extra-header':
        source = source.replace(b',calls\r\n', b',calls,extra\r\n')
    elif defect == 'duplicate-header':
        source = source.replace(b',calls\r\n', b',seconds\r\n')
    elif defect == 'short-row':
        source = source.replace(b',0.1,2,1\r\n', b',0.1,2\r\n')
    elif defect == 'blank-row':
        source += b'\r\n'
    elif defect == 'bad-quote':
        source = lines[0] + b'"unterminated'
    elif defect == 'nul':
        source += b'\x00'
    elif defect == 'utf16':
        source = source.decode('utf-8-sig').encode('utf-16')
    elif defect == 'empty':
        source = b''
    elif defect == 'oversized':
        source = b'x' * (MAX_JSON_BYTES + 1)
    elif defect == 'semicolon':
        source = source.replace(b',', b';')
    else:
        source = lines[0] + lines[1] * 10001
    a, b, c, pins = arguments(plan, mapping, source)
    with pytest.raises(ValueError):
        module.create_pack(a, b, c, tmp_path / 'rejected', **pins)
    assert not (tmp_path / 'rejected').exists()


@pytest.mark.parametrize('number', ['=1+1', 'NaN', 'Infinity', '1e9999', 'true', 'null', '$1', '01', '0x10'])
def test_numeric_values_are_not_coerced_or_executed(tmp_path, number):
    plan, mapping, source = inputs()
    source = source.replace(b'alpha,0,1,0', ('alpha,0,' + number + ',0').encode())
    a, b, c, pins = arguments(plan, mapping, source)
    with pytest.raises(ValueError):
        module.create_pack(a, b, c, tmp_path / 'packet', **pins)
    assert not (tmp_path / 'packet').exists()


@pytest.mark.parametrize('role', ['plan', 'mapping', 'source'])
def test_independent_wrong_pins_reject_create_and_replay(tmp_path, role):
    _, good = create(tmp_path / 'packet')
    a, b, c, pins = arguments(*inputs())
    pins[role + '_sha256'] = '0' * 64
    with pytest.raises(ValueError):
        module.create_pack(a, b, c, tmp_path / 'bad', **pins)
    with pytest.raises(ValueError):
        module.verify_pack(tmp_path / 'packet', **pins)
    assert not (tmp_path / 'bad').exists()
    assert module.verify_pack(tmp_path / 'packet', **good)['exit_code'] == 0


@pytest.mark.parametrize('name', ['plan.json', 'mapping.json'])
def test_duplicate_keys_or_nonfinite_control_values_reject(tmp_path, name):
    a, b, c, pins = arguments(*inputs())
    raw = b'{"plan_version":"bad","plan_version":"duplicate"}'
    if name == 'plan.json':
        a, pins['plan_sha256'] = raw, digest(raw)
    else:
        b, pins['mapping_sha256'] = raw, digest(raw)
    with pytest.raises(ValueError):
        module.create_pack(a, b, c, tmp_path / 'bad', **pins)


def rehash(directory):
    manifest = json.loads((directory / 'manifest.json').read_bytes())
    manifest['files_sha256'] = {name: digest((directory / name).read_bytes()) for name in manifest['files_sha256']}
    (directory / 'manifest.json').write_bytes(rendered(manifest))


@pytest.mark.parametrize('member', ['source.csv', 'mapping.json', 'plan.json', 'recording.json',
                                   'preflight.json', 'report.json', 'review.html'])
def test_rehashed_tamper_is_not_a_verified_packet(tmp_path, member):
    _, pins = create(tmp_path / 'packet')
    path = tmp_path / 'packet' / member
    path.write_bytes(path.read_bytes() + b'\n')
    rehash(path.parent)
    with pytest.raises(ValueError):
        module.verify_pack(path.parent, **pins)


@pytest.mark.parametrize('defect', ['extra-file', 'empty-directory', 'missing-file', 'link'])
def test_exact_inventory_and_regular_files_required(tmp_path, defect):
    _, pins = create(tmp_path / 'packet')
    packet = tmp_path / 'packet'
    if defect == 'extra-file':
        (packet / 'extra.txt').write_bytes(b'private')
    elif defect == 'empty-directory':
        (packet / 'extra').mkdir()
    else:
        (packet / 'source.csv').unlink()
        if defect == 'link':
            (tmp_path / 'original.csv').write_bytes(inputs()[2])
            try:
                (packet / 'source.csv').symlink_to(tmp_path / 'original.csv')
            except OSError:
                pytest.skip('symlink unavailable')
    with pytest.raises(ValueError):
        module.verify_pack(packet, **pins)


def test_moved_packet_replays_and_capture_is_not_reread(tmp_path, monkeypatch):
    report, pins = create(tmp_path / 'original')
    shutil.copytree(tmp_path / 'original', tmp_path / 'moved')
    original_capture = module._capture
    captures = []
    def mutate_after_capture(path):
        captures.append(path)
        result = original_capture(path)
        (path / 'source.csv').write_bytes(b'changed after capture')
        return result
    monkeypatch.setattr(module, '_capture', mutate_after_capture)
    assert module.verify_pack(tmp_path / 'moved', **pins) == report
    assert captures == [tmp_path / 'moved']
    monkeypatch.setattr(module, '_capture', original_capture)
    with pytest.raises(ValueError):
        module.verify_pack(tmp_path / 'moved', **pins)


def test_labels_and_formula_like_ids_remain_data_not_markup_or_logs(tmp_path, capsys):
    plan, mapping, source = inputs()
    hostile = '<img src=x onerror=alert(1)>'
    for value in (plan, mapping):
        value['scenario_ids'][0] = hostile
        value['evaluation_context']['scenario_sha256'][hostile] = value['evaluation_context']['scenario_sha256'].pop('alpha')
    mapping['source_label'] = '=HYPERLINK("private")'
    source = source.replace(b'alpha', hostile.encode())
    report, pins = create(tmp_path / 'packet', (plan, mapping, source))
    html = (tmp_path / 'packet/review.html').read_text()
    assert '<script' not in html and '<img' not in html and 'HYPERLINK' not in html
    assert '<main>' in html and html.count('<h1>') == 1
    for target in ('coverage', 'missing', 'source'):
        assert f'href="#{target}"' in html and f'id="{target}" tabindex="-1"' in html
    argv = ['verify', str(tmp_path / 'packet')]
    for key, value in pins.items():
        argv.extend(['--' + key.replace('_', '-'), value])
    assert module.main(argv) == report['exit_code'] == 0
    assert hostile not in capsys.readouterr().out


def test_cli_create_verify_overwrite_repeated_pin_and_closed_error(tmp_path, capsys):
    a, b, c, pins = arguments(*inputs())
    for name, raw in (('plan.json', a), ('mapping.json', b), ('source.csv', c)):
        (tmp_path / name).write_bytes(raw)
    options = [value for key, pin in pins.items() for value in ('--' + key.replace('_', '-'), pin)]
    argv = ['create', str(tmp_path / 'plan.json'), str(tmp_path / 'mapping.json'), str(tmp_path / 'source.csv'),
            *options, '--out', str(tmp_path / 'packet')]
    assert module.main(argv) == 0
    assert module.main(['verify', str(tmp_path / 'packet'), *options]) == 0
    assert module.main(argv) == 2
    for role in ('plan', 'mapping', 'source'):
        assert module.main(['verify', str(tmp_path / 'packet'), *options,
                            '--' + role + '-sha256', pins[role + '_sha256']]) == 2
    capsys.readouterr()
    assert module.main(['verify', str(tmp_path / 'secret-name'), *options]) == 2
    result = capsys.readouterr()
    assert result.out == '' and 'secret-name' not in result.err


def test_demo_counts_and_native_pins_are_replayable(tmp_path):
    assert module.main(['demo', '--out', str(tmp_path / 'demo')]) == 0
    for variant in module.VARIANTS:
        packet = tmp_path / 'demo' / variant
        report = json.loads((packet / 'report.json').read_bytes())
        assert module.verify_pack(packet, **report['controls']) == report
        assert report['exit_code'] == int(variant not in ('complete', 'recorded-failure'))
        assert report['counts']['planned_observations'] == 12
        if variant in ('missing-attempts', 'shrunken-census'):
            assert report['counts']['provided_observations'] == 10
            assert report['counts']['missing_observations'] == 2
    assert module.main(['demo', '--out', str(tmp_path / 'demo')]) == 2
