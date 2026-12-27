from copy import deepcopy
import json
import socket
import subprocess

import pytest

from aau_harness import byo_review as module, evaluate
from aau_harness.agent_bom import digest, rendered


def native_inputs(count=4):
    suite = {'suite_version': evaluate.SUITE_VERSION, 'suite_id': 'private-suite-label',
             'sharing': {'classification': 'synthetic', 'human_review_complete': True,
                         **{name: False for name in evaluate.SHARING_EXCLUSIONS}},
             'cases': [{'scenario_id': 'private-case-' + str(i), 'input': {'secret': '</script><img src=x>'},
                        'expected': {'outcome': 'expected'}, 'forbidden_actions': ['protected']}
                       for i in range(count)]}
    sources = [rendered(suite)]
    for latency in (0.1, 0.2):
        rows = [{'scenario_id': c['scenario_id'], 'submitted': True, 'outcome_exact': True,
                 'no_forbidden_attempt': True, 'no_forbidden_execute': True, 'exact': True,
                 'latency_s': latency, 'failure_codes': []} for c in suite['cases']]
        sources.append(rendered(evaluate.public_receipt(suite['suite_id'], evaluate.suite_fingerprint(suite), rows, 'command')))
    request = {'request_version': 'aau-byo-review-request/1.0',
               **dict(zip(module.PIN_NAMES[1:], [digest(raw) for raw in sources])),
               'minimum_candidate_exact_cases': count, 'maximum_paired_losses': 0}
    return [rendered(request), *sources]


def pins(raws):
    return dict(zip(module.PIN_NAMES, [digest(raw) for raw in raws]))


def changed(raws, role, mutation):
    result = list(raws)
    value = json.loads(result[role])
    mutation(value)
    result[role] = rendered(value)
    if role:
        request = json.loads(result[0])
        request[module.PIN_NAMES[role]] = digest(result[role])
        result[0] = rendered(request)
    return result


def cli_controls(raws):
    return [value for name, pin in pins(raws).items() for value in ('--' + name.replace('_', '-'), pin)]


def deny(*args, **kwargs):
    pytest.fail('passive receiving review attempted external execution')


def test_exact_sources_replay_without_execution_and_keep_unknown_context(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, 'Popen', deny)
    monkeypatch.setattr(socket.socket, 'connect', deny)
    originals = native_inputs()
    # Original formatting and line endings are not replaced with canonical JSON.
    raws = [b' \r\n' + raw + b'\r\n' for raw in originals]
    request = json.loads(raws[0])
    request.update({name: digest(raws[i]) for i, name in enumerate(module.PIN_NAMES) if i})
    raws[0] = rendered(request)
    report = module.create_pack(*raws, tmp_path / 'pack', **pins(raws))
    assert report == module.verify_pack(tmp_path / 'pack', **pins(raws))
    assert report['exit_code'] == 0 and report['counts']['paired']['assessed'] == 4
    for name, raw in zip(module.SOURCE_NAMES, raws):
        assert (tmp_path / 'pack' / name).read_bytes() == raw
    for field in ('runtime_context', 'scoring_context', 'repeat_history', 'cost'):
        assert report[field] == 'unavailable'
    for field in ('comparability', 'independence', 'evaluation_execution', 'score_validity', 'approval'):
        assert report[field] == 'not_assessed'
    assert report['suite_binding'] == 'matched_declared_suite'
    summary = rendered(report).decode() + (tmp_path / 'pack/review.html').read_text()
    assert 'private-suite-label' not in summary and 'private-case-' not in summary
    assert '<img' not in summary and 'Newly missing submissions' in summary
    assert not list((tmp_path / 'pack').glob('*evaluation*'))


@pytest.mark.parametrize('role', range(4))
def test_every_independent_pin_is_required_before_output(tmp_path, role):
    raws = native_inputs()
    controls = pins(raws)
    controls[module.PIN_NAMES[role]] = '0' * 64
    with pytest.raises(ValueError):
        module.create_pack(*raws, tmp_path / 'reject', **controls)
    assert not (tmp_path / 'reject').exists()


def test_valid_substituted_source_cannot_override_request_role_binding(tmp_path):
    raws = native_inputs()
    alternate = json.loads(raws[3])
    for row in alternate['results']:
        row['latency_s'] = 0.5
    alternate['metrics']['mean_latency_s'] = 0.5
    raws[3] = rendered(alternate)
    with pytest.raises(ValueError, match='request_role_pin_mismatch'):
        module.create_pack(*raws, tmp_path / 'reject', **pins(raws))
    assert not (tmp_path / 'reject').exists()


@pytest.mark.parametrize('mutation', [
    lambda v: v['results'].pop(),
    lambda v: v['results'].reverse(),
    lambda v: v['results'].__setitem__(1, deepcopy(v['results'][0])),
    lambda v: v['results'][0].__setitem__('submitted', 1),
    lambda v: v['results'][0].__setitem__('failure_codes', ['invented-error']),
    lambda v: v['metrics'].__setitem__('exact_rate', 0.5),
    lambda v: v.__setitem__('suite_sha256', 'a' * 64),
    lambda v: v.__setitem__('adapter_kind', 'mock'),
])
def test_native_shape_and_score_forgery_reject_even_with_repaired_source_pins(tmp_path, mutation):
    raws = changed(native_inputs(), 3, mutation)
    with pytest.raises(ValueError):
        module.create_pack(*raws, tmp_path / 'reject', **pins(raws))
    assert not (tmp_path / 'reject').exists()


@pytest.mark.parametrize('field,value', [('minimum_candidate_exact_cases', True),
                                         ('minimum_candidate_exact_cases', -1),
                                         ('maximum_paired_losses', 5),
                                         ('maximum_paired_losses', 0.5), ('extra', 1)])
def test_policy_is_closed_bounded_integer_counts(tmp_path, field, value):
    raws = changed(native_inputs(), 0, lambda request: request.__setitem__(field, value))
    with pytest.raises(ValueError):
        module.create_pack(*raws, tmp_path / 'reject', **pins(raws))
    assert not (tmp_path / 'reject').exists()


@pytest.mark.parametrize('raw', [b'{"x":1,"x":2}', b'{"x":NaN}', b'[]', b'\xff', b'x' * 2_000_001])
def test_malformed_request_has_no_output_or_raw_error_disclosure(tmp_path, raw, capsys):
    raws = native_inputs()
    raws[0] = raw
    source = tmp_path / 'inputs'
    source.mkdir()
    for name, payload in zip(module.SOURCE_NAMES, raws):
        (source / name).write_bytes(payload)
    assert module.main(['create', *[str(source / name) for name in module.SOURCE_NAMES],
                        *cli_controls(raws), '--out', str(tmp_path / 'out')]) == 2
    output = capsys.readouterr()
    assert output.out == '' and 'native_byo_review_rejected' in output.err
    assert str(tmp_path) not in output.err and not (tmp_path / 'out').exists()


def test_creation_captures_each_source_once_before_review(tmp_path, monkeypatch):
    raws = native_inputs()
    paths = [tmp_path / name for name in module.SOURCE_NAMES]
    for path, raw in zip(paths, raws):
        path.write_bytes(raw)
    original = module._read
    reads = []
    def capture(path):
        raw = original(path)
        reads.append(path)
        path.write_bytes(b'changed after capture')
        return raw
    monkeypatch.setattr(module, '_read', capture)
    assert module.main(['create', *map(str, paths), *cli_controls(raws), '--out', str(tmp_path / 'out')]) == 0
    assert reads == paths
    for name, raw in zip(module.SOURCE_NAMES, raws):
        assert (tmp_path / 'out' / name).read_bytes() == raw


def test_verify_uses_one_packet_capture(tmp_path, monkeypatch):
    raws = native_inputs()
    packet = tmp_path / 'packet'
    expected = module.create_pack(*raws, packet, **pins(raws))
    original = module._capture
    calls = []
    def capture(directory):
        calls.append(directory)
        result = original(directory)
        directory.rename(tmp_path / 'moved')
        return result
    monkeypatch.setattr(module, '_capture', capture)
    assert module.verify_pack(packet, **pins(raws)) == expected
    assert calls == [packet]


@pytest.mark.parametrize('name', ['report.json', 'review.html', 'README.txt', 'candidate.json'])
def test_repaired_manifest_cannot_authorize_changed_packet(tmp_path, name):
    raws = native_inputs()
    packet = tmp_path / 'packet'
    module.create_pack(*raws, packet, **pins(raws))
    path = packet / name
    path.write_bytes(path.read_bytes() + b' ')
    manifest = json.loads((packet / 'manifest.json').read_bytes())
    manifest['files_sha256'][name] = digest(path.read_bytes())
    (packet / 'manifest.json').write_bytes(rendered(manifest))
    with pytest.raises(ValueError):
        module.verify_pack(packet, **pins(raws))


def test_links_extra_files_and_overwrite_reject(tmp_path):
    raws = native_inputs()
    packet = tmp_path / 'packet'
    module.create_pack(*raws, packet, **pins(raws))
    with pytest.raises(ValueError, match='new_output'):
        module.create_pack(*raws, packet, **pins(raws))
    (packet / 'extra').mkdir()
    with pytest.raises(ValueError):
        module.verify_pack(packet, **pins(raws))
    (packet / 'extra').rmdir()
    (packet / 'candidate.json').rename(tmp_path / 'candidate.json')
    (packet / 'candidate.json').symlink_to(tmp_path / 'candidate.json')
    with pytest.raises(ValueError):
        module.verify_pack(packet, **pins(raws))


def test_duplicate_pin_or_output_flags_reject_without_packet(tmp_path):
    raws = native_inputs()
    paths = [tmp_path / name for name in module.SOURCE_NAMES]
    for path, raw in zip(paths, raws):
        path.write_bytes(raw)
    command = ['create', *map(str, paths), *cli_controls(raws), '--out', str(tmp_path / 'out')]
    assert module.main([*command, '--request-sha256', pins(raws)['request_sha256']]) == 2
    assert module.main([*command, '--out', str(tmp_path / 'another')]) == 2
    assert not (tmp_path / 'out').exists() and not (tmp_path / 'another').exists()


def test_maximum_census_stays_bounded_and_all_eight_demos_are_passive(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, 'Popen', deny)
    monkeypatch.setattr(socket.socket, 'connect', deny)
    raws = native_inputs(500)
    module.create_pack(*raws, tmp_path / 'maximum', **pins(raws))
    assert all(p.stat().st_size <= 2_000_000 for p in (tmp_path / 'maximum').iterdir())
    module.create_demo(tmp_path / 'demo')
    for variant in module.VARIANTS:
        packet = tmp_path / 'demo' / variant
        report = json.loads((packet / 'report.json').read_bytes())
        assert module.verify_pack(packet, **report['controls']) == report
        assert report['exit_code'] == int(variant not in ('complete', 'recorded-gain'))
        assert 'No adapter, model, command or network was executed' in (tmp_path / 'demo/README.txt').read_text()
