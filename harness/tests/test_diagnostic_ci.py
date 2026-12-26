"""Exercise diagnostic CI through the public CLI without erasing uncertainty or native alerts."""

import hashlib
import json
import re
import shutil
import socket
import subprocess
from xml.etree import ElementTree as ET

import pytest

from aau_harness.catalog_cli import main
from aau_harness.exposure_demo import _inputs as exposure_inputs, create_demo as exposure_demo
from aau_harness.exposure_review import create_pack as create_exposure
from aau_harness.grader_exposure import create_pack as create_stratified
from aau_harness.grader_exposure_demo import create_demo as grader_demo
from aau_harness.grader_pack import create_grader_pack
from aau_harness.outcome_demo import _inputs as monitor_inputs, create_demo as monitor_demo
from aau_harness.outcome_monitor import create_pack as create_monitor
from aau_harness.outcome_revision import create_pack as create_revision
from aau_harness.outcome_revision_demo import create_demo as revision_demo


MEMBERS = {
    'exposure-review': {'plan_sha256': 'plan.json'},
    'outcome-monitor': {'plan_sha256': 'plan.json', 'outcomes_sha256': 'outcomes.json'},
    'outcome-revision': {'request_sha256': 'request.json'},
    'grader-exposure': {'exposure_plan_sha256': 'exposure/plan.json', 'judgments_sha256': 'grader/judgments.json'},
}
CLEAN = {'exposure-review': 'separated', 'outcome-monitor': 'complete',
         'outcome-revision': 'reordered', 'grader-exposure': 'complete-separated'}


def raw(value):
    return (json.dumps(value, indent=2, allow_nan=False) + '\n').encode()


def sha(value):
    return hashlib.sha256(value).hexdigest()


def cli(args):
    try:
        return main(args)
    except SystemExit as exc:
        return exc.code


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('unexpected external operation')
    monkeypatch.setattr(socket.socket, 'connect', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    monkeypatch.setattr(subprocess, 'run', forbidden)
    monkeypatch.setattr(subprocess, 'Popen', forbidden)


@pytest.fixture(scope='module')
def sources(tmp_path_factory):
    root = tmp_path_factory.mktemp('diagnostic-ci-native')
    for profile, build in [('exposure-review', exposure_demo), ('outcome-monitor', monitor_demo),
                           ('outcome-revision', revision_demo), ('grader-exposure', grader_demo)]:
        build(root / profile)
    return root


def controls(source, profile):
    return {key: sha((source / member).read_bytes()) for key, member in MEMBERS[profile].items()}


def command(source, profile, pins=None):
    pins = controls(source, profile) if pins is None else pins
    return ['review-ci', 'diagnostic', str(source), '--expect', profile,
            *[part for key, value in pins.items() for part in ('--' + key.replace('_', '-'), value)]]


def check_bundle(bundle, source, profile, expected):
    assert {p.name for p in bundle.iterdir()} == {'report.json', 'junit.xml', 'summary.md', 'manifest.json'}
    report = json.loads((bundle / 'report.json').read_bytes())
    assert report['mode'] == 'diagnostic' and report['profile'] == profile and report['exit_code'] == expected
    assert report['controls'] == controls(source, profile)
    assert report['native_report_sha256'] == sha((source / 'report.json').read_bytes())
    assert report['source_files_sha256'] == {p.relative_to(source).as_posix(): sha(p.read_bytes())
                                            for p in source.rglob('*') if p.is_file()}
    root = ET.fromstring((bundle / 'junit.xml').read_bytes())
    tests = root.findall('.//testcase')
    assert tests and len(tests) == report['counts']['tests']
    assert len({node.attrib['name'] for node in tests}) == len(tests)
    assert len(root.findall('testsuite')) == len(report['suites'])
    for node, counts in [(root, report['counts']), *zip(root.findall('testsuite'), [s['counts'] for s in report['suites']])]:
        assert counts['tests'] == len(node.findall('.//testcase'))
        for key in ('tests', 'failures', 'errors', 'skipped'):
            assert node.attrib[key] == str(counts[key])
        assert counts['failures'] == len(node.findall('.//failure'))
        assert counts['errors'] == len(node.findall('.//error'))
        assert counts['skipped'] == 0
    for suite in report['suites']:
        assert suite['counts']['tests'] == len(suite['cases'])
        assert suite['counts']['failures'] == sum(c['outcome'] == 'failure' for c in suite['cases'])
        assert suite['counts']['errors'] == sum(c['outcome'] == 'error' for c in suite['cases'])
    assert not root.findall('.//skipped') and not root.findall('.//system-out') and not root.findall('.//system-err')
    assert all('time' not in node.attrib and 'timestamp' not in node.attrib for node in root.iter())
    assert all(len(t.findall('failure')) + len(t.findall('error')) <= 1 for t in tests)
    assert (expected == 0) == (report['counts']['failures'] + report['counts']['errors'] == 0)
    for name in ('junit.xml', 'summary.md'):
        assert str(source) not in (bundle / name).read_text()
    assert cli([*command(source, profile), '--verify', str(bundle)]) == expected
    return report


def export(source, profile, output, expected):
    assert cli([*command(source, profile), '--out', str(output)]) == expected
    return check_bundle(output, source, profile, expected)


@pytest.mark.parametrize('profile,variant,code,failures,errors', [
    ('exposure-review', 'separated', 0, False, False),
    ('exposure-review', 'renamed-copy', 1, True, False),
    ('exposure-review', 'missing-history', 1, False, True),
    ('exposure-review', 'unknown-family', 1, False, True),
    ('outcome-monitor', 'complete', 0, False, False),
    ('outcome-monitor', 'selective-review', 1, True, True),
    ('outcome-monitor', 'late-arrival', 1, True, True),
    ('outcome-monitor', 'no-reviews', 1, False, True),
    ('outcome-monitor', 'conflicting', 1, False, True),
    ('outcome-revision', 'reordered', 0, False, False),
    ('outcome-revision', 'later-arrivals', 1, True, True),
    ('outcome-revision', 'changed-evidence', 1, True, False),
    ('grader-exposure', 'complete-separated', 0, False, False),
    ('grader-exposure', 'selective-exclusion', 1, True, True),
    ('grader-exposure', 'missing-history', 1, True, True),
    ('grader-exposure', 'unknown-family', 1, True, True),
])
def test_profiles_preserve_native_adversity_and_unavailable_evidence(tmp_path, sources, profile, variant, code, failures, errors):
    source = sources / profile / variant
    report = export(source, profile, tmp_path / 'ci', code)
    assert bool(report['counts']['failures']) is failures
    assert bool(report['counts']['errors']) is errors


def test_selected_ratios_do_not_hide_full_population_or_empty_intersections(tmp_path, sources):
    source = sources / 'grader-exposure/selective-exclusion'
    export(source, 'grader-exposure', tmp_path / 'ci', 1)
    summary = (tmp_path / 'ci/summary.md').read_text().lower()
    assert re.search(r'\b4\s*/\s*6\b', summary) and re.search(r'\b4\s*/\s*4\b', summary)
    assert 'undefined' in summary
    export(sources / 'outcome-monitor/no-reviews', 'outcome-monitor', tmp_path / 'unknown-ci', 1)
    summary = (tmp_path / 'unknown-ci/summary.md').read_text().lower()
    assert 'unknown' in summary and 'undefined' in summary


def test_alert_only_after_revision_boundary_cannot_become_green(tmp_path):
    plan, ledger = monitor_inputs('complete')
    revised = json.loads(raw(ledger))
    revised['events'].append({**revised['events'][0], 'evidence_sha256': sha(b'new review'),
                              'occurred_s': 200, 'available_s': 250, 'outcome': 'overturned'})
    pins = []
    for name, data in [('before', ledger), ('after', revised)]:
        pins.append(sha(raw(data)))
        create_monitor(raw(plan), raw(data), tmp_path / name,
                       plan_sha256=sha(raw(plan)), outcomes_sha256=pins[-1])
    request = {'request_version': 'aau-outcome-revision-request/1.0', 'plan_sha256': sha(raw(plan)),
               'before_sha256': pins[0], 'after_sha256': pins[1], 'through_s': 150}
    native = create_revision(raw(request), tmp_path / 'before', tmp_path / 'after', tmp_path / 'revision',
                             request_sha256=sha(raw(request)))
    assert native['history_exit_code'] == native['before_exit_code'] == 0 and native['after_exit_code'] == 1
    report = export(tmp_path / 'revision', 'outcome-revision', tmp_path / 'ci', 1)
    assert report['counts']['errors'] > 0 and report['counts']['failures'] == 0


@pytest.mark.parametrize('missing_split', ['calibration', 'validation'])
def test_absent_partition_is_an_error_not_a_zero_result_success(tmp_path, missing_split):
    plan, current, history = exposure_inputs('separated')
    current['items'] = [item for item in current['items'] if item['split'] != missing_split]
    current['groups'] = []
    observed = {item['evidence_sha256'] for item in current['items']}
    history_dir = tmp_path / 'history'
    history_dir.mkdir()
    for slot, payload in history.items():
        (history_dir / (slot + '.json')).write_bytes(payload)
        observed.update(item['evidence_sha256'] for item in json.loads(payload)['items'])
    plan['families'] = [row for row in plan['families'] if row['evidence_sha256'] in observed]
    plan['current_plan_sha256'] = sha(raw(current))
    native = create_exposure(raw(plan), raw(current), history_dir, tmp_path / 'source', plan_sha256=sha(raw(plan)))
    assert native['findings'] == ['no_' + missing_split + '_items']
    report = export(tmp_path / 'source', 'exposure-review', tmp_path / 'ci', 1)
    assert report['counts']['errors'] > 0 and report['counts']['failures'] == 0


def test_calibration_only_grader_error_survives_validation_stratification(tmp_path, sources):
    original = sources / 'grader-exposure/complete-separated'
    judgments = json.loads((original / 'grader/judgments.json').read_bytes())
    judgments['rows'][0]['verdict'] = 'fail'
    plan = (original / 'grader/plan.json').read_bytes()
    create_grader_pack(plan, (original / 'grader/reference.json').read_bytes(), raw(judgments),
                       tmp_path / 'grader', plan_sha256=sha(plan))
    pins = {'exposure_plan_sha256': sha((original / 'exposure/plan.json').read_bytes()),
            'judgments_sha256': sha(raw(judgments))}
    native = create_stratified(original / 'exposure', tmp_path / 'grader', tmp_path / 'source', **pins)
    assert native['exposure_exit_code'] == 0 and native['grader_review_required']
    report = export(tmp_path / 'source', 'grader-exposure', tmp_path / 'ci', 1)
    assert report['counts']['failures'] > 0 and report['counts']['errors'] == 0


@pytest.mark.parametrize('profile', MEMBERS)
@pytest.mark.parametrize('defect', ['wrong', 'missing', 'irrelevant'])
def test_bad_controls_do_not_create_verified_artifacts(tmp_path, sources, profile, defect):
    source = sources / profile / CLEAN[profile]
    pins = controls(source, profile)
    first = next(iter(pins))
    if defect == 'wrong':
        pins[first] = '0' * 64
    elif defect == 'missing':
        del pins[first]
    else:
        pins['plan_sha256' if profile == 'outcome-revision' else 'request_sha256'] = 'a' * 64
    assert cli([*command(source, profile, pins), '--out', str(tmp_path / 'bad')]) == 2
    assert not (tmp_path / 'bad').exists()


@pytest.mark.parametrize('profile', MEMBERS)
def test_corrupt_native_source_cannot_produce_a_ci_bundle(tmp_path, sources, profile):
    source = tmp_path / 'source'
    shutil.copytree(sources / profile / CLEAN[profile], source)
    pins = controls(source, profile)
    (source / 'report.json').write_bytes((source / 'report.json').read_bytes() + b' ')
    assert cli([*command(source, profile, pins), '--out', str(tmp_path / 'bad')]) == 2
    assert not (tmp_path / 'bad').exists()


@pytest.mark.parametrize('member', ['report.json', 'junit.xml', 'summary.md', 'manifest.json'])
def test_saved_presentation_tampering_fails_replay(tmp_path, sources, member):
    source = sources / 'outcome-monitor/complete'
    bundle = tmp_path / 'ci'
    export(source, 'outcome-monitor', bundle, 0)
    (bundle / member).write_bytes((bundle / member).read_bytes() + b' ')
    assert cli([*command(source, 'outcome-monitor'), '--verify', str(bundle)]) == 2
    assert cli([*command(source, 'outcome-monitor'), '--out', str(bundle)]) == 2


def test_valid_replacement_with_same_counts_cannot_replay_an_old_bundle(tmp_path, sources):
    source = sources / 'outcome-monitor/complete'
    export(source, 'outcome-monitor', tmp_path / 'ci', 0)
    plan, ledger = monitor_inputs('complete')
    ledger['events'][0]['occurred_s'] += 1
    changed = tmp_path / 'changed'
    create_monitor(raw(plan), raw(ledger), changed, plan_sha256=sha(raw(plan)), outcomes_sha256=sha(raw(ledger)))
    assert cli([*command(changed, 'outcome-monitor'), '--verify', str(tmp_path / 'ci')]) == 2
    export(changed, 'outcome-monitor', tmp_path / 'new-ci', 0)


def test_repeated_control_cannot_override_an_independent_pin(tmp_path, sources):
    source = sources / 'outcome-monitor/complete'
    args = command(source, 'outcome-monitor')
    for repeated in (['--expect', 'outcome-monitor'], ['--plan-sha256', controls(source, 'outcome-monitor')['plan_sha256']]):
        assert cli([*args, *repeated, '--out', str(tmp_path / 'ci')]) == 2
        assert not (tmp_path / 'ci').exists()


def test_nested_output_cannot_change_verified_evidence(sources):
    source = sources / 'outcome-revision/later-arrivals'
    target = source / 'before' / 'presentation'
    assert cli([*command(source, 'outcome-revision'), '--out', str(target)]) == 2
    assert not target.exists()
