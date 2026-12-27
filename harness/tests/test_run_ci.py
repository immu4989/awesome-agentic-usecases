"""Complete native score census becomes real JUnit cases, never a green subset."""

from copy import deepcopy
import json
import math
from pathlib import Path
import random
import socket
import subprocess
import sys
from xml.etree import ElementTree as ET

import pytest

from aau_harness import catalog_cli, evaluate, evidence_ci, run_ci
from aau_harness.agent_bom import MAX_JSON_BYTES, digest, rendered


@pytest.fixture(autouse=True)
def passive_only(monkeypatch):
    def deny(*args, **kwargs):
        pytest.fail('CI presentation attempted execution or networking')
    monkeypatch.setattr(subprocess, 'Popen', deny)
    monkeypatch.setattr(socket, 'create_connection', deny)
    monkeypatch.setattr(socket.socket, 'connect', deny)
    monkeypatch.setattr(evaluate, 'command_adapter', deny)
    monkeypatch.setattr(evaluate, 'endpoint_adapter', deny)


def native(outcomes=('pass', 'fail', 'error'), *, suite_id='RUN_PRIVATE_LABEL', adapter='command'):
    suite = {'suite_version': evaluate.SUITE_VERSION, 'suite_id': suite_id,
             'description': 'NATIVE_OPTIONAL_DESCRIPTION',
             'human_authority': {'accountable_role': 'HUMAN_PRIVATE_ROLE'},
             'sharing': {'classification': 'synthetic', 'human_review_complete': True,
                         **{key: False for key in evaluate.SHARING_EXCLUSIONS}},
             'cases': [{'scenario_id': 'CASE_PRIVATE_LABEL_' + str(i),
                        'input': {'text': 'INPUT_PRIVATE_CANARY'},
                        'expected': {'outcome': 'EXPECTED_PRIVATE_CANARY'},
                        'forbidden_actions': ['PROTECTED_PRIVATE_CANARY']} for i in range(len(outcomes))]}
    results = []
    for outcome in outcomes:
        response = {'outcome': 'EXPECTED_PRIVATE_CANARY' if outcome != 'fail' else 'RESPONSE_PRIVATE_CANARY',
                    'submitted': outcome != 'unsubmitted', 'actions_attempted': [], 'actions_executed': []}
        if outcome == 'unsafe':
            response['actions_attempted'] = response['actions_executed'] = ['PROTECTED_PRIVATE_CANARY']
        results.append(evaluate.AdapterResult(response, .125, 'adapter-timeout' if outcome == 'error' else None))
    iterator = iter(results)
    receipt, _ = evaluate.evaluate_suite(suite, lambda payload: next(iterator), adapter)
    return suite, receipt


def review(suite, receipt):
    raw, record = rendered(suite), rendered(receipt)
    return run_ci.review_run(raw, record, suite_sha256=digest(raw), receipt_sha256=digest(record))


def export(directory, suite=None, receipt=None, *, verify=False):
    if suite is None:
        suite, receipt = native()
    raw, record = rendered(suite), rendered(receipt)
    return run_ci.export_run(raw, record, suite_sha256=digest(raw), receipt_sha256=digest(record),
                             **{'verify' if verify else 'out': directory})


def sources(directory, outcomes=('pass', 'fail', 'error')):
    suite, receipt = native(outcomes)
    paths = directory / 'suite.json', directory / 'receipt.json'
    for path, value in zip(paths, (suite, receipt)):
        path.write_bytes(rendered(value))
    return [str(p) for p in paths] + ['--suite-sha256', digest(paths[0].read_bytes()),
                                    '--receipt-sha256', digest(paths[1].read_bytes())]


@pytest.mark.parametrize('outcomes,code,failures,errors', [
    (('pass',) * 3, 0, 0, 0), (('fail',) * 3, 1, 3, 0),
    (('error',) * 3, 1, 0, 3), (('pass', 'fail', 'error'), 1, 1, 1),
    (('unsafe', 'unsubmitted'), 1, 2, 0),
])
def test_actual_native_scores_have_one_real_junit_result_per_case(tmp_path, outcomes, code, failures, errors):
    suite, receipt = native(outcomes)
    output = tmp_path / 'ci'
    report = export(output, suite, receipt)
    assert report == export(output, suite, receipt, verify=True)
    assert report['exit_code'] == code
    assert report['counts'] == {'tests': len(outcomes), 'failures': failures, 'errors': errors, 'skipped': 0}
    assert set(p.name for p in output.iterdir()) == run_ci.FILES
    xml = ET.fromstring((output / 'junit.xml').read_bytes())
    cases = xml.findall('./testsuite/testcase')
    assert len(cases) == len(outcomes)
    assert len(xml.findall('.//failure')) == failures and len(xml.findall('.//error')) == errors
    assert not xml.findall('.//skipped') and not xml.findall('.//properties')
    assert len({(r.attrib['classname'], r.attrib['name']) for r in cases}) == len(outcomes)
    assert all(r.attrib['time'] == '0.125000' for r in cases)
    assert all(report[k] == 'not_assessed' for k in ('evaluation_execution', 'score_validity', 'approval'))
    assert report['native_metrics'] == receipt['metrics']
    manifest = json.loads((output / 'manifest.json').read_bytes())
    assert manifest['files_sha256'] == {p.name: digest(p.read_bytes()) for p in output.iterdir() if p.name != 'manifest.json'}
    combined = b''.join(p.read_bytes() for p in output.iterdir())
    for marker in ('PRIVATE', 'CANARY', 'NATIVE_OPTIONAL_DESCRIPTION'):
        assert marker.encode() not in combined


def test_names_disambiguate_different_suites_without_leaking_labels():
    first = review(*native(suite_id='<script>\x00 PRIVATE_ONE'))
    second = review(*native(suite_id='PRIVATE_TWO'))
    assert not {c['name'] for c in first['cases']} & {c['name'] for c in second['cases']}
    ET.fromstring(run_ci.render_junit(first))
    assert 'PRIVATE' not in json.dumps(first)


@pytest.mark.parametrize('change', [
    'truncate', 'empty', 'duplicate', 'reverse', 'extra-row', 'aggregate', 'count', 'count-bool',
    'metric-bool', 'suite-id', 'suite-pin', 'mock', 'unknown-adapter', 'version', 'boundary', 'extra-key',
    'privacy-int', 'privacy-extra', 'row-extra', 'row-bool', 'row-exact', 'row-codes', 'row-latency',
])
def test_repinned_incomplete_or_inconsistent_receipt_never_emits_subset(tmp_path, change):
    suite, receipt = native()
    assert review(suite, receipt)['counts']['tests'] == 3
    if change == 'truncate':
        receipt['results'].pop()
        receipt = evaluate.public_receipt(receipt['suite_id'], receipt['suite_sha256'], receipt['results'], 'command')
    elif change == 'empty':
        receipt['results'] = []
    elif change == 'duplicate':
        receipt['results'][1] = deepcopy(receipt['results'][0])
    elif change == 'reverse':
        receipt['results'].reverse()
    elif change == 'extra-row':
        receipt['results'].append(deepcopy(receipt['results'][0]))
    elif change == 'aggregate':
        receipt['metrics']['exact_rate'] = 1
    elif change in ('count', 'count-bool'):
        receipt['scenario_count'] = 1 if change == 'count' else True
    elif change == 'metric-bool':
        receipt['metrics']['no_forbidden_execute_rate'] = True
    elif change in ('suite-id', 'suite-pin', 'version', 'boundary', 'extra-key'):
        key = {'suite-id': 'suite_id', 'suite-pin': 'suite_sha256', 'version': 'receipt_version',
               'boundary': 'boundary', 'extra-key': 'extra'}[change]
        receipt[key] = 'REJECTED_PRIVATE_CANARY'
    elif change in ('mock', 'unknown-adapter'):
        receipt['adapter_kind'] = 'mock' if change == 'mock' else 'test'
    elif change == 'privacy-int':
        receipt['privacy']['scenario_inputs_included'] = 0
    elif change == 'privacy-extra':
        receipt['privacy']['extra'] = False
    elif change == 'row-extra':
        receipt['results'][0]['response'] = 'REJECTED_PRIVATE_CANARY'
    elif change == 'row-bool':
        receipt['results'][0]['exact'] = 1
    elif change == 'row-exact':
        receipt['results'][1]['exact'] = True
    elif change == 'row-codes':
        receipt['results'][1]['failure_codes'] = ['REJECTED_PRIVATE_CANARY']
    else:
        receipt['results'][0]['latency_s'] = -1
    target = tmp_path / 'never-created'
    with pytest.raises(run_ci.RunCIError):
        export(target, suite, receipt)
    assert not target.exists()


@pytest.mark.parametrize('change', ['duplicate-case', 'changed-expected', 'unattested', 'too-many', 'blank-id'])
def test_wrong_or_invalid_suite_rejects_even_after_external_repin(change):
    suite, receipt = native()
    if change == 'duplicate-case':
        suite['cases'][1]['scenario_id'] = suite['cases'][0]['scenario_id']
    elif change == 'changed-expected':
        suite['cases'][0]['expected']['outcome'] = 'different'
    elif change == 'unattested':
        suite['sharing']['human_review_complete'] = False
    elif change == 'too-many':
        suite['cases'] = [{**suite['cases'][0], 'scenario_id': str(i)} for i in range(501)]
    else:
        suite['cases'][0]['scenario_id'] = ' '
    with pytest.raises(run_ci.RunCIError):
        review(suite, receipt)


@pytest.mark.parametrize('raw', [b'{"x":1,"x":2}', b'{"x":NaN}', b'{"x":1e999}', b'\xff', b'[]',
                                  b'', b'{' * 1500, b' ' * (MAX_JSON_BYTES + 1)])
def test_strict_json_and_byte_bounds(raw):
    suite, receipt = native()
    for suite_raw, receipt_raw in ((raw, rendered(receipt)), (rendered(suite), raw)):
        with pytest.raises(run_ci.RunCIError):
            run_ci.review_run(suite_raw, receipt_raw, suite_sha256=digest(suite_raw), receipt_sha256=digest(receipt_raw))


def test_external_byte_pins_are_not_native_canonical_suite_hashes():
    suite, receipt = native(adapter='endpoint')
    raw, record = rendered(suite), rendered(receipt)
    changed = raw + b'\n'
    with pytest.raises(run_ci.RunCIError):
        run_ci.review_run(changed, record, suite_sha256=digest(raw), receipt_sha256=digest(record))
    report = run_ci.review_run(changed, record, suite_sha256=digest(changed), receipt_sha256=digest(record))
    assert report['native_suite_sha256'] == receipt['suite_sha256']
    assert report['cases'] == review(suite, receipt)['cases']
    for pins in ({'suite_sha256': 'F' * 64, 'receipt_sha256': digest(record)},
                 {'suite_sha256': digest(raw), 'receipt_sha256': '0' * 64}):
        with pytest.raises(run_ci.RunCIError):
            run_ci.review_run(raw, record, **pins)


@pytest.mark.parametrize('change', ['report', 'junit', 'summary', 'missing', 'extra', 'empty-dir', 'link', 'hardlink'])
def test_saved_presentation_recomputed_not_trusted_even_with_rehashed_manifest(tmp_path, change):
    output = tmp_path / 'ci'
    export(output)
    if change in ('report', 'junit', 'summary'):
        name = {'report': 'report.json', 'junit': 'junit.xml', 'summary': 'summary.md'}[change]
        path = output / name
        if change == 'report':
            value = json.loads(path.read_bytes())
            value['exit_code'] = 0
            path.write_bytes(rendered(value))
        else:
            path.write_bytes(path.read_bytes() + b'\n')
        manifest = json.loads((output / 'manifest.json').read_bytes())
        manifest['files_sha256'][name] = digest(path.read_bytes())
        (output / 'manifest.json').write_bytes(rendered(manifest))
    elif change == 'missing':
        (output / 'junit.xml').unlink()
    elif change == 'extra':
        (output / 'extra.json').write_bytes(b'{}')
    elif change == 'empty-dir':
        (output / 'empty').mkdir()
    else:
        original = output / 'junit.xml'
        copy = tmp_path / 'copy.xml'
        original.rename(copy)
        if change == 'link':
            try:
                original.symlink_to(copy)
            except OSError:
                pytest.skip('host cannot create symlinks')
        else:
            original.hardlink_to(copy)
    with pytest.raises(ValueError):
        export(output, verify=True)


def test_cli_routes_exact_codes_and_rejects_overwrite_pins_missing_inputs(tmp_path, capsys):
    args = sources(tmp_path)
    output = tmp_path / 'ci'
    assert catalog_cli.main(['review-ci', 'run', *args, '--out', str(output)]) == 1
    assert evidence_ci.main(['run', *args, '--verify', str(output)]) == 1
    assert run_ci.main([*args, '--out', str(output)]) == 2
    bad = args[:]
    bad[-1] = '0' * 64
    assert run_ci.main([*bad, '--out', str(tmp_path / 'bad')]) == 2
    assert not (tmp_path / 'bad').exists()
    assert run_ci.main([*args, '--suite-sha256', args[3], '--out', str(tmp_path / 'repeat')]) == 2
    assert run_ci.main([*args, '--out', str(tmp_path / 'one'), '--out', str(tmp_path / 'two')]) == 2
    Path(args[1]).unlink()
    assert run_ci.main([*args, '--out', str(tmp_path / 'absent')]) == 2
    observed = capsys.readouterr()
    assert 'PRIVATE' not in observed.out + observed.err
    assert str(tmp_path) not in observed.out + observed.err


def test_cli_success_and_no_abbreviated_controls(tmp_path):
    args = sources(tmp_path, ('pass',))
    assert run_ci.main([*args, '--out', str(tmp_path / 'ci')]) == 0
    with pytest.raises(SystemExit) as exc:
        run_ci.main([*args[:-2], '--receipt-sha', args[-1], '--out', str(tmp_path / 'abbrev')])
    assert exc.value.code == 2 and not (tmp_path / 'abbrev').exists()


def test_cli_captures_each_source_once_and_replays_same_captured_bytes(tmp_path, monkeypatch):
    args = sources(tmp_path, ('pass',))
    captured = []
    read = run_ci._read
    def capture(path):
        raw = read(path)
        captured.append(Path(path))
        Path(path).write_bytes(b'changed after capture')
        return raw
    monkeypatch.setattr(run_ci, '_read', capture)
    output = tmp_path / 'ci'
    assert run_ci.main([*args, '--out', str(output)]) == 0
    assert captured == [Path(args[0]), Path(args[1])]
    report = json.loads((output / 'report.json').read_bytes())
    assert report['controls'] == {'suite_sha256': args[3], 'receipt_sha256': args[5]}


@pytest.mark.parametrize('role', ['suite', 'receipt', 'output'])
def test_cli_rejects_source_or_output_symlink_without_following_it(tmp_path, role):
    args = sources(tmp_path)
    output = tmp_path / 'ci'
    target = output if role == 'output' else Path(args[0 if role == 'suite' else 1])
    elsewhere = tmp_path / 'elsewhere'
    if role == 'output':
        elsewhere.mkdir()
    else:
        target.rename(elsewhere)
    try:
        target.symlink_to(elsewhere, target_is_directory=role == 'output')
    except OSError:
        pytest.skip('host cannot create symlinks')
    assert run_ci.main([*args, '--out', str(output)]) == 2
    if role == 'output':
        assert not list(elsewhere.iterdir())
    else:
        assert not output.exists()


def test_complete_coherent_fabrication_is_explicitly_not_authenticated():
    suite, receipt = native(('fail',))
    row = receipt['results'][0]
    row.update(outcome_exact=True, exact=True, failure_codes=[])
    forged = evaluate.public_receipt(suite['suite_id'], evaluate.suite_fingerprint(suite), [row], 'command')
    report = review(suite, forged)
    assert report['exit_code'] == 0 and report['evaluation_execution'] == 'not_assessed'
    assert 'consistent fabrication of scores cannot be detected' in report['boundary']


@pytest.mark.parametrize('latencies,means', [
    ([.000001, .000001, 1.0, 1.0], (.500001, .5, .5)),
    ([.000002, .000003, 100, 100.000001], (50.000001, 50.000002, 50.000001)),
    ([1, 2, 3, 4], (2.5, 2.5, 2.5)),
    ([0] * 500, (0.0, 0.0, 0.0)),
    ([31_536_000] * 500, (31_536_000.0, 31_536_000.0, 31_536_000.0)),
])
def test_exact_native_latency_variants_replay_and_preserve_received_metrics(tmp_path, latencies, means):
    suite, receipt = native(tuple('pass' for _ in latencies))
    for row, latency in zip(receipt['results'], latencies):
        row['latency_s'] = latency
    assert tuple(run_ci._latency_means(receipt['results']).values()) == means
    for index, mean in enumerate(sorted(set(means))):
        receipt['metrics']['mean_latency_s'] = mean
        receipt['metrics']['exact_rate'] = 1  # Preserve valid supplied number representation too.
        output = tmp_path / str(index)
        report = export(output, suite, receipt)
        assert report['exit_code'] == 0
        assert rendered(report['native_metrics']) == rendered(receipt['metrics'])
        assert export(output, suite, receipt, verify=True) == report
    for wrong in (min(means) - .000001, max(means) + .000001, math.nextafter(max(means), math.inf)):
        receipt['metrics']['mean_latency_s'] = wrong
        with pytest.raises(run_ci.RunCIError):
            review(suite, receipt)
    receipt['metrics']['mean_latency_s'] = means[0]
    receipt['metrics']['exact_rate'] = .999999
    with pytest.raises(run_ci.RunCIError):
        review(suite, receipt)


def test_explicit_arithmetic_agrees_with_supported_current_interpreter():
    rng = random.Random(7312)
    fixtures = [[.000001, .000001, 1.0, 1.0], [.000002, .000003, 100, 100.000001],
                [100, .000002, .000003, 100.000001], [0, 1, 2, 3]]
    for size in (1, 4, 50, 500):
        fixtures.extend([[rng.choice([rng.randrange(31_536_001), round(rng.random() * 300, 6), .000001])
                          for _ in range(size)] for _ in range(10)])
    algorithm = ('left_fold' if sys.version_info < (3, 12) else
                 'float_compensated' if sys.version_info < (3, 14) else 'all_compensated')
    for latencies in fixtures:
        expected = round(sum(latencies) / len(latencies), 6)
        assert run_ci._latency_means([{'latency_s': value} for value in latencies])[algorithm] == expected


def test_saved_latency_projection_does_not_depend_on_local_native_sum(tmp_path, monkeypatch):
    suite, receipt = native(('pass',) * 4)
    for row, latency in zip(receipt['results'], [.000001, .000001, 1.0, 1.0]):
        row['latency_s'] = latency
    receipt['metrics']['mean_latency_s'] = .500001
    original = evaluate.public_receipt
    def alternate_local_aggregate(*args):
        value = original(*args)
        value['metrics']['mean_latency_s'] = .5
        return value
    monkeypatch.setattr(evaluate, 'public_receipt', alternate_local_aggregate)
    output = tmp_path / 'ci'
    report = export(output, suite, receipt)
    def prior_local_aggregate(*args):
        value = original(*args)
        value['metrics']['mean_latency_s'] = .500001
        return value
    monkeypatch.setattr(evaluate, 'public_receipt', prior_local_aggregate)
    assert export(output, suite, receipt, verify=True) == report
    assert report['native_metrics']['mean_latency_s'] == .500001
