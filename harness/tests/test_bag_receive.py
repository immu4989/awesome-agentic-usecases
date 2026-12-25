"""Receiving checks compose transport and native replay without approving either."""

from copy import deepcopy
import json
import os
import socket
import subprocess
import webbrowser

import pytest

from aau_harness import evidence_bag as bag
from aau_harness.agent_bom import digest, rendered
from aau_harness.catalog_cli import main
from aau_harness.coverage_review import coverage_payloads
from aau_harness.evidence_index import create_index
from aau_harness.evidence_index_demo import build_inputs
from aau_harness.inspect_pack import _capture, inspect_pack
from aau_harness.sarif_demo import demo_inputs
from aau_harness.sarif_review import create_pack
from aau_harness.source_index_demo import build_inputs as source_inputs


PRIVATE = 'PRIVATE-RECEIVING-LABEL-63182'


@pytest.fixture(autouse=True)
def passive_only(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('receiving must not run a process, open a browser, or use a network')
    for owner, name in ((subprocess, 'run'), (subprocess, 'Popen'), (os, 'system'),
                        (socket, 'create_connection'), (webbrowser, 'open')):
        monkeypatch.setattr(owner, name, forbidden)


def transferred(source, target, expect, **controls):
    transport = bag.create_bag(source, target)
    return {'directory': target, 'tagmanifest_sha256': transport['tagmanifest_sha256'],
            'expect': expect, **controls}


def sarif(root, variant='empty-recorded-success', source_prefix=b''):
    plan, source = demo_inputs(variant)
    if source['runs'][0]['results']:
        source['runs'][0]['results'][0]['message']['text'] = PRIVATE + '<script>not executed</script>'
    plan_raw, source_raw = rendered(plan), source_prefix + rendered(source)
    controls = {'plan_sha256': digest(plan_raw), 'source_sha256': digest(source_raw)}
    packet = root / 'packet'
    create_pack(plan_raw, source_raw, packet, plan_sha256=controls['plan_sha256'])
    return packet, transferred(packet, root / 'bag', 'sarif-review', **controls)


@pytest.fixture
def single(tmp_path):
    return sarif(tmp_path)


def materialize(root, files, directories):
    root.mkdir(parents=True)
    for name in sorted(directories):
        (root / name).mkdir(parents=True, exist_ok=True)
    for name, raw in files.items():
        (root / name).write_bytes(raw)


def indexed(root, mode='failed-policy'):
    request, delivery, *_ = build_inputs(root / 'builder')
    files, directories = _capture(delivery)
    if mode == 'coverage-gap':
        request['items'] = [request['items'][2]]
        request['bindings'] = []
        directories = ['coverage']
        files = {name: raw for name, raw in files.items() if name.startswith('coverage/')}
        plan = json.loads(files['coverage/plan.json'])
        plan['dimensions']['channel'].append('unobserved')
        raw = rendered(plan)
        request['items'][0]['controls']['plan_sha256'] = digest(raw)
        _, changed = coverage_payloads(raw, files['coverage/inventory.json'], files['coverage/evaluation.json'],
                                       plan_sha256=digest(raw))
        files = {'coverage/' + name: data for name, data in changed.items()}
    elif mode == 'missing':
        files, directories = {}, []
    elif mode == 'invalid-child':
        files['comparison/report.json'] += b' '
    # Request labels and item IDs are retained in the native index, never in the receipt.
    mapping = {item['item_id']: PRIVATE + '-' + str(i) for i, item in enumerate(request['items'])}
    request['purpose'] = PRIVATE
    for item in request['items']:
        item['item_id'], item['purpose'] = mapping[item['item_id']], PRIVATE
    for binding in request['bindings']:
        for point in binding.values():
            point['item_id'] = mapping[point['item_id']]
    files = {mapping[name.split('/')[0]] + '/' + name.split('/', 1)[1]: raw for name, raw in files.items()}
    materialize(root / 'delivery', files, [mapping[name] for name in directories])
    raw = rendered(request)
    native = create_index(raw, root / 'delivery', root / 'index', request_sha256=digest(raw))
    controls = transferred(root / 'index', root / 'bag', 'evidence-index', request_sha256=digest(raw))
    return native, controls


def command(controls, *extra):
    result = ['evidence-bag', 'receive', str(controls['directory'])]
    for name, value in controls.items():
        if name != 'directory':
            result.extend(['--' + name.replace('_', '-'), value])
    return [*result, *map(str, extra)]


def assert_boundary(receipt, profile, native_code, combined_code):
    assert receipt['report_version'] == 'aau-bag-receipt/1.0'
    assert receipt['profile'] == profile and receipt['transport_status'] == 'transport_fixity_verified'
    assert receipt['native_exit_code'] == native_code and receipt['exit_code'] == combined_code
    assert receipt['decision_status'] == 'not_assessed' and receipt['human_review_required'] is True
    assert PRIVATE not in json.dumps(receipt)


@pytest.mark.parametrize('variant,code', [('empty-recorded-success', 0), ('suppressed-failure', 1)])
def test_single_pack_preserves_exact_assessment_without_exposing_raw_findings(tmp_path, variant, code):
    packet, controls = sarif(tmp_path, variant)
    native = inspect_pack(packet, expect='sarif-review', plan_sha256=controls['plan_sha256'],
                          source_sha256=controls['source_sha256'])
    before = _capture(controls['directory'])
    receipt = bag.receive_bag(**controls)
    assert_boundary(receipt, 'sarif-review', code, code)
    assert receipt['assessment'] == native['assessment']
    assert receipt['native_report_sha256'] == digest(native)
    assert receipt['requirements'] == {'request_sha256': None, 'require_budget': False,
                                       'plan_sha256': controls['plan_sha256'], 'source_sha256': controls['source_sha256']}
    assert receipt['assessment']['security_decision'] == 'not_assessed'
    assert _capture(controls['directory']) == before


def test_index_delivery_success_never_hides_a_failed_policy_or_invents_missing_native_codes(tmp_path):
    native, controls = indexed(tmp_path)
    assert native['exit_code'] == 0 and all(row['native_exit_code'] is None for row in native['items'])
    receipt = bag.receive_bag(**controls)
    assert_boundary(receipt, 'evidence-index', 0, 1)
    assert receipt['native_report_sha256'] == digest(native)
    assert receipt['delivery_status'] == 'declared_evidence_verified_and_bound'
    assert receipt['binding_statuses'] == ['matched', 'matched']
    assert [row['ordinal'] for row in receipt['items']] == [1, 2, 3]
    assert [row['profile'] for row in receipt['items']] == ['policy-review', 'paired-review', 'coverage-review']
    assert [row['native_exit_code'] for row in receipt['items']] == [1, None, 0]
    assert all(row['verification_status'] == 'verified' for row in receipt['items'])
    assert all(not {'item_id', 'purpose', 'native_report', 'captured_files_sha256'} & row.keys()
               for row in receipt['items'])


@pytest.mark.parametrize('mode', ['coverage-gap', 'missing', 'invalid-child'])
def test_index_incomplete_evidence_and_valid_native_gap_remain_distinct(tmp_path, mode):
    native, controls = indexed(tmp_path, mode)
    receipt = bag.receive_bag(**controls)
    assert_boundary(receipt, 'evidence-index', 0 if mode == 'coverage-gap' else 1, 1)
    if mode == 'coverage-gap':
        assert native['items'][0]['native_exit_code'] is None
        assert receipt['items'][0]['native_exit_code'] == 1
        assert receipt['items'][0]['verification_status'] == 'verified'
    elif mode == 'missing':
        assert [row['verification_status'] for row in receipt['items']] == ['missing'] * 3
        assert all(row['native_exit_code'] is None for row in receipt['items'])
    else:
        assert receipt['items'][1]['verification_status'] == 'verification_failed'
        assert receipt['items'][1]['native_exit_code'] is None


@pytest.mark.parametrize('exporter', ['inspect', 'promptfoo'])
@pytest.mark.parametrize('variant,code', [('linked-source', 0), ('rejected-conversion', 1)])
def test_source_diagnostic_native_status_is_derived_not_assumed_passed(tmp_path, exporter, variant, code):
    request, delivery = source_inputs(tmp_path / 'builder', exporter, variant)
    # Isolate the diagnostic: a missing conversion is not needed to cause the adverse result.
    request['items'] = [item for item in request['items'] if item['profile'].endswith('-diagnostic')]
    request['bindings'] = []
    files, _ = _capture(delivery)
    materialize(tmp_path / 'delivery', {name: raw for name, raw in files.items() if name.startswith('diagnostic/')},
                ['diagnostic'])
    raw = rendered(request)
    native = create_index(raw, tmp_path / 'delivery', tmp_path / 'index', request_sha256=digest(raw))
    assert native['exit_code'] == 0 and native['items'][0]['native_exit_code'] is None
    controls = transferred(tmp_path / 'index', tmp_path / 'bag', 'evidence-index', request_sha256=digest(raw))
    receipt = bag.receive_bag(**controls)
    assert_boundary(receipt, 'evidence-index', 0, code)
    assert receipt['items'][0]['profile'] == exporter + '-diagnostic'
    assert receipt['items'][0]['native_exit_code'] == code


@pytest.mark.parametrize('profile', ['single', 'index'])
def test_original_bag_is_captured_once_and_not_reread_after_transfer_checks(tmp_path, monkeypatch, profile):
    _, controls = sarif(tmp_path) if profile == 'single' else indexed(tmp_path)
    expected = bag.receive_bag(**controls)
    original_capture = bag._capture
    calls = []

    def capture_then_remove_original_payload(directory):
        calls.append(directory)
        assert directory == controls['directory'] and len(calls) == 1
        captured = original_capture(directory)
        (directory / 'data').rename(directory / 'unavailable-after-capture')
        return captured

    monkeypatch.setattr(bag, '_capture', capture_then_remove_original_payload)
    assert bag.receive_bag(**controls) == expected
    assert calls == [controls['directory']]


def test_temporary_native_snapshot_is_removed_without_changing_the_bag(single, monkeypatch):
    _, controls = single
    before = _capture(controls['directory'])
    original = bag.inspect_pack
    snapshots = []

    def observe(directory, **kwargs):
        assert directory != controls['directory'] / 'data'
        snapshots.append(directory)
        return original(directory, **kwargs)

    monkeypatch.setattr(bag, 'inspect_pack', observe)
    assert bag.receive_bag(**controls)['exit_code'] == 0
    assert len(snapshots) == 1 and not snapshots[0].exists()
    assert _capture(controls['directory']) == before


@pytest.mark.parametrize('change', [{'plan_sha256': None}, {'source_sha256': None},
                                   {'plan_sha256': '0' * 64}, {'source_sha256': '0' * 64},
                                   {'request_sha256': '0' * 64}, {'expect': 'openvex-review'},
                                   {'require_budget': True}, {'require_budget': 1}])
def test_single_pack_controls_cannot_be_dropped_substituted_or_added(single, change):
    _, controls = single
    with pytest.raises(ValueError):
        bag.receive_bag(**{**controls, **change})


@pytest.mark.parametrize('change', [{'request_sha256': None}, {'request_sha256': '0' * 64},
                                   {'plan_sha256': '0' * 64}, {'source_sha256': '0' * 64},
                                   {'require_budget': True}])
def test_index_requires_only_its_independent_request_control(tmp_path, change):
    _, controls = indexed(tmp_path, 'missing')
    with pytest.raises(ValueError):
        bag.receive_bag(**{**controls, **change})


def test_valid_replacement_source_cannot_borrow_original_source_pin_under_same_plan(tmp_path):
    _, original = sarif(tmp_path / 'original')
    _, replacement = sarif(tmp_path / 'replacement', source_prefix=b'\n')
    assert original['plan_sha256'] == replacement['plan_sha256']
    assert bag.receive_bag(**replacement)['exit_code'] == 0
    with pytest.raises(ValueError):
        bag.receive_bag(**{**replacement, 'source_sha256': original['source_sha256']})
    with pytest.raises(ValueError):
        bag.receive_bag(**{**replacement, 'tagmanifest_sha256': original['tagmanifest_sha256']})


def test_repaired_native_manifest_and_valid_transport_cannot_hide_changed_derived_report(single, tmp_path):
    packet, controls = single
    report = packet / 'report.json'
    report.write_bytes(report.read_bytes() + b' ')
    manifest = json.loads((packet / 'manifest.json').read_bytes())
    manifest['files_sha256']['report.json'] = digest(report.read_bytes())
    (packet / 'manifest.json').write_bytes(rendered(manifest))
    altered = transferred(packet, tmp_path / 'rebagged', 'sarif-review',
                          plan_sha256=controls['plan_sha256'], source_sha256=controls['source_sha256'])
    assert bag.verify_bag(altered['directory'], tagmanifest_sha256=altered['tagmanifest_sha256'])['status'] == 'transport_fixity_verified'
    with pytest.raises(ValueError):
        bag.receive_bag(**altered)


def test_transport_failure_stops_before_native_verification_or_receipt_write(single, tmp_path, monkeypatch, capsys):
    _, controls = single
    (controls['directory'] / 'data/report.json').write_bytes(PRIVATE.encode())

    def forbidden(*args, **kwargs):
        raise AssertionError('native verifier reached after failed transfer')

    monkeypatch.setattr(bag, 'inspect_pack', forbidden)
    output = tmp_path / 'receipt.json'
    assert main(command(controls, '--out', output)) == 2
    captured = capsys.readouterr()
    assert captured.out == '' and 'receipt_rejected' in captured.err
    assert PRIVATE not in captured.err and not output.exists()


@pytest.mark.parametrize('kind', ['single-pass', 'single-findings', 'index-failed-policy'])
def test_cli_json_saved_receipt_and_exact_replay_preserve_combined_exit(tmp_path, capsys, kind):
    if kind == 'index-failed-policy':
        _, controls = indexed(tmp_path)
    else:
        _, controls = sarif(tmp_path, 'suppressed-failure' if kind == 'single-findings' else 'empty-recorded-success')
    expected = bag.receive_bag(**controls)
    assert main(command(controls)) == expected['exit_code']
    assert json.loads(capsys.readouterr().out) == expected
    output = tmp_path / 'receipt.json'
    assert main(command(controls, '--out', output)) == expected['exit_code']
    assert output.read_bytes() == rendered(expected)
    assert main(command(controls, '--verify', output)) == expected['exit_code']
    emitted = capsys.readouterr()
    assert PRIVATE not in emitted.out + emitted.err
    forged = deepcopy(expected)
    forged['decision_status'] = 'approved'
    output.write_bytes(rendered(forged))
    assert main(command(controls, '--verify', output)) == 2
    assert output.read_bytes() == rendered(forged)


@pytest.mark.parametrize('location', ['existing', 'inside-bag', 'linked'])
def test_receipt_output_does_not_overwrite_or_modify_received_evidence(single, tmp_path, capsys, location):
    _, controls = single
    before = _capture(controls['directory'])
    output = tmp_path / 'receipt.json'
    preserved = b'keep existing bytes'
    if location == 'existing':
        output.write_bytes(preserved)
    elif location == 'inside-bag':
        output = controls['directory'] / 'receipt.json'
    else:
        target = tmp_path / 'protected.json'
        target.write_bytes(preserved)
        try:
            output.symlink_to(target)
        except OSError as exc:
            pytest.skip(f'symlink unavailable: {exc}')
    assert main(command(controls, '--out', output)) == 2
    assert capsys.readouterr().out == ''
    assert _capture(controls['directory']) == before
    assert not output.exists() if location == 'inside-bag' else output.read_bytes() == preserved


def test_linked_bag_member_does_not_become_native_evidence(single, tmp_path):
    _, controls = single
    member = controls['directory'] / 'data/source.sarif'
    original = tmp_path / 'source.sarif'
    member.rename(original)
    try:
        member.symlink_to(original)
    except OSError as exc:
        pytest.skip(f'symlink unavailable: {exc}')
    with pytest.raises(ValueError):
        bag.receive_bag(**controls)
