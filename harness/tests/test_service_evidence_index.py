"""Check shared inputs independently of each packet's native assessment."""

import hashlib
import json
import socket
import subprocess

import pytest

from aau_harness import evidence_index, exit_demo, exit_rehearsal
from aau_harness.catalog_cli import main


def raw(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode()


def sha(value):
    return hashlib.sha256(value).hexdigest()


@pytest.fixture(scope='module')
def examples(tmp_path_factory):
    directory = tmp_path_factory.mktemp('handoff') / 'examples'
    command = ['evidence-index', 'service-demo', '--out', str(directory)]
    assert main(command) == 0
    assert main(command) == 2
    return directory


def sources(directory):
    request = json.loads((directory / 'request.json').read_bytes())
    delivery = directory / 'evidence'
    files = {p.relative_to(delivery).as_posix(): p.read_bytes() for p in delivery.glob('*/*')}
    return request, files, [p.name for p in delivery.iterdir()]


def evaluate(request, files, folders):
    data = raw(request)
    result, _, _ = evidence_index.index_payloads(data, files, folders, request_sha256=sha(data))
    return result


@pytest.mark.parametrize('variant,code,missing,binding', [
    ('complete-with-open-findings', 0, 0, 'matched'),
    ('missing-follow-up', 1, 1, 'matched'),
    ('changed-baseline', 1, 0, 'mismatched'),
])
def test_receipt_distinguishes_missing_evidence_from_changed_baseline_and_adverse_findings(
        examples, variant, code, missing, binding):
    directory = examples / variant
    pin = sha((directory / 'request.json').read_bytes())
    assert pin in (examples / 'README.md').read_text(encoding='utf-8')
    assert main(['evidence-index', 'verify', str(directory), '--request-sha256', pin]) == code
    report = evidence_index.verify_index(directory, request_sha256=pin)
    assert report['exit_code'] == code and report['decision_status'] == 'not_assessed'
    assert report['missing_count'] == missing and report['verified_count'] == 3 - missing
    records = {row['item_id']: row for row in report['items']}
    assert set(records) == {'effort', 'attrition', 'follow-up'}
    for name, row in records.items():
        if name == 'follow-up' and missing:
            assert row['verification_status'] == 'missing' and row['native_report'] is None
            continue
        assert row['verification_status'] == 'verified'
        assert row['native_exit_code'] == 1 and row['native_outcome_status'] == 'review_required'
        assert row['native_report']['approval'] == 'not_assessed'
    left, right = [(directory / 'evidence' / key / 'baseline.json').read_bytes() for key in ('effort', 'attrition')]
    relation, = report['bindings']
    assert relation['status'] == binding
    assert (relation['left_file_sha256'], relation['right_file_sha256']) == (sha(left), sha(right))
    assert (left == right) == (binding == 'matched')
    page = (directory / 'review.html').read_text(encoding='utf-8')
    assert ('Different bytes: effort: baseline and attrition: baseline' in page) == (binding == 'mismatched')
    assert ('Missing item: follow-up' in page) == bool(missing)


@pytest.mark.parametrize('role', ['baseline', 'candidate', 'plan'])
def test_only_explicit_roles_are_compared(examples, role):
    request, files, dirs = sources(examples / 'complete-with-open-findings')
    request['bindings'][0]['right']['role'] = role
    report = evaluate(request, files, dirs)
    assert report['verified_count'] == 3
    assert report['exit_code'] == int(role != 'baseline')
    assert report['bindings'][0]['right_file_sha256'] == sha(files[f'attrition/{role}.json'])
    request['bindings'] = []
    report = evaluate(request, files, dirs)
    assert report['bindings'] == [] and report['exit_code'] == 0


@pytest.mark.parametrize('identity,member', [('attrition', 'candidate.json'), ('effort', 'baseline.json'),
                                              ('follow-up', 'events.json')])
def test_rehashed_child_source_cannot_satisfy_independent_controls(examples, identity, member):
    request, files, dirs = sources(examples / 'complete-with-open-findings')
    files[f'{identity}/{member}'] += b' '
    manifest = json.loads(files[f'{identity}/manifest.json'])
    manifest['files_sha256'][member] = sha(files[f'{identity}/{member}'])
    files[f'{identity}/manifest.json'] = raw(manifest)
    result = evaluate(request, files, dirs)
    assert result['exit_code'] == 1 and result['missing_count'] == 0
    row = next(row for row in result['items'] if row['item_id'] == identity)
    assert row['verification_status'] == 'verification_failed' and row['native_report'] is None
    binding = result['bindings'][0]['status']
    assert binding == ('matched' if identity == 'follow-up' else 'not_checked_unverified_item')


@pytest.mark.parametrize('role,member', [('routing-plan', 'routing-plan.json'), ('events', 'events.json'),
                                         ('evaluation', 'evaluation.json')])
def test_referral_endpoints_are_fixed_files_not_report_values(examples, role, member):
    request, files, dirs = sources(examples / 'complete-with-open-findings')
    request['bindings'][0]['right'] = {'item_id': 'follow-up', 'role': role}
    baseline = evaluate(request, files, dirs)
    assert baseline['bindings'][0]['right_file_sha256'] == sha(files[f'follow-up/{member}'])
    request['bindings'][0]['right']['role'] = member
    with pytest.raises(ValueError, match='binding_endpoint_invalid'):
        evaluate(request, files, dirs)


def test_exit_packet_replay_binds_retained_observations_without_running_workers(tmp_path, monkeypatch):
    plan, scenario = map(raw, exit_demo.demo_inputs('lost-receipt'))
    path = tmp_path / 'rehearsal'
    pin = sha(plan)
    original = exit_rehearsal.run_rehearsal(plan, scenario, path, plan_sha256=pin)
    assert original['exit_code'] == 1

    def blocked(*args, **kwargs):
        raise AssertionError('verification must not launch a command or use the network')

    monkeypatch.setattr(subprocess, 'Popen', blocked)
    monkeypatch.setattr(socket, 'socket', blocked)
    monkeypatch.setattr(exit_rehearsal, 'run_rehearsal', blocked)
    dirs = ['one', 'copy']
    request = {'request_version': 'aau-evidence-index-request/1.0', 'purpose': 'Compare retained snapshots only.',
               'items': [{'item_id': key, 'profile': 'exit-rehearsal', 'purpose': 'Check retained recovery evidence.',
                          'controls': {'plan_sha256': pin}} for key in dirs],
               'bindings': [{'left': {'item_id': 'one', 'role': role}, 'right': {'item_id': 'copy', 'role': role}}
                            for role in ('observations', 'scenario', 'export')]}
    files = {f'{key}/{member.name}': member.read_bytes() for key in dirs for member in path.iterdir()}
    result = evaluate(request, files, dirs)
    assert result['exit_code'] == 0 and result['verified_count'] == 2
    for record in result['items']:
        assert record['native_report'] == original and record['native_exit_code'] == 1
        assert record['native_report']['production_continuity'] == 'not_assessed'
    for binding in result['bindings']:
        role = binding['left']['role']
        assert binding['left_file_sha256'] == sha(files[f'one/{role}.json'])
        assert binding['status'] == 'matched'
    request['items'][1]['controls']['plan_sha256'] = '0' * 64
    changed = evaluate(request, files, dirs)
    assert changed['exit_code'] == 1 and changed['verified_count'] == 1
    assert all(binding['status'] == 'not_checked_unverified_item' for binding in changed['bindings'])
