"""Receive native diagnostics from one pinned bag capture, without promoting transport to approval."""

import hashlib
import json
from pathlib import Path
import shutil
import socket
import subprocess
from xml.etree import ElementTree as ET

import pytest

from aau_harness import evidence_bag, evidence_ci_diagnostics as diagnostic
from aau_harness.catalog_cli import main
from aau_harness.case_mix_demo import create_demo as case_mix_demo
from aau_harness.exposure_demo import create_demo as exposure_demo
from aau_harness.grader_exposure_demo import create_demo as grader_demo
from aau_harness.outcome_demo import create_demo as monitor_demo
from aau_harness.outcome_revision_demo import create_demo as revision_demo


MEMBERS = {
    'exposure-review': {'plan_sha256': 'plan.json'},
    'outcome-monitor': {'plan_sha256': 'plan.json', 'outcomes_sha256': 'outcomes.json'},
    'outcome-revision': {'request_sha256': 'request.json'},
    'grader-exposure': {'exposure_plan_sha256': 'exposure/plan.json', 'judgments_sha256': 'grader/judgments.json'},
    'case-mix': {'request_sha256': 'request.json'},
}
CLEAN = {'exposure-review': 'separated', 'outcome-monitor': 'complete', 'outcome-revision': 'reordered',
         'grader-exposure': 'complete-separated', 'case-mix': 'stable-mix'}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def contents(directory):
    return {p.relative_to(directory).as_posix(): p.read_bytes() for p in directory.rglob('*') if p.is_file()}


def pins(source, profile):
    return {key: sha((source / member).read_bytes()) for key, member in MEMBERS[profile].items()}


def command(source, profile, controls, bag_pin=None):
    args = ['review-ci', 'diagnostic', str(source), '--expect', profile]
    args.extend(part for key, value in controls.items() for part in ('--' + key.replace('_', '-'), value))
    return args + (['--bag-tagmanifest-sha256', bag_pin] if bag_pin is not None else [])


def cli(args):
    try:
        return main(args)
    except SystemExit as exc:
        return exc.code


def bag(source, directory):
    evidence_bag.create_bag(source, directory)
    return sha((directory / 'tagmanifest-sha256.txt').read_bytes())


def rehash_presentation(directory):
    manifest = json.loads((directory / 'manifest.json').read_bytes())
    manifest['files_sha256'] = {name: sha(raw) for name, raw in sorted(contents(directory).items())
                                if name != 'manifest.json'}
    (directory / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('receiving must not execute a subprocess or connect to the network')
    for owner, name in ((socket.socket, 'connect'), (socket, 'create_connection'),
                        (subprocess, 'run'), (subprocess, 'Popen')):
        monkeypatch.setattr(owner, name, forbidden)


@pytest.fixture(scope='module')
def sources(tmp_path_factory):
    root = tmp_path_factory.mktemp('diagnostic-bag-native')
    for profile, build in [('exposure-review', exposure_demo), ('outcome-monitor', monitor_demo),
                           ('outcome-revision', revision_demo), ('grader-exposure', grader_demo),
                           ('case-mix', case_mix_demo)]:
        build(root / profile)
    return root


@pytest.mark.parametrize('profile,variant,code', [
    ('exposure-review', 'separated', 0), ('exposure-review', 'renamed-copy', 1),
    ('exposure-review', 'missing-history', 1),
    ('outcome-monitor', 'complete', 0), ('outcome-monitor', 'late-arrival', 1),
    ('outcome-monitor', 'no-reviews', 1),
    ('outcome-revision', 'reordered', 0), ('outcome-revision', 'later-arrivals', 1),
    ('outcome-revision', 'changed-evidence', 1),
    ('grader-exposure', 'complete-separated', 0), ('grader-exposure', 'selective-exclusion', 1),
    ('grader-exposure', 'missing-history', 1),
    ('case-mix', 'stable-mix', 0), ('case-mix', 'reversal', 1), ('case-mix', 'missing-cell', 1),
])
def test_native_outcomes_and_complete_bindings_survive_transfer(sources, tmp_path, profile, variant, code):
    source = sources / profile / variant
    controls, original = pins(source, profile), contents(source)
    directory, output = tmp_path / 'received', tmp_path / 'receipt'
    tag_pin = bag(source, directory)
    transport = evidence_bag.verify_bag(directory, tagmanifest_sha256=tag_pin)
    assert transport['native_evidence_status'] == transport['decision_status'] == 'not_assessed'
    args = command(directory, profile, controls, tag_pin)
    assert cli([*args, '--out', str(output)]) == code
    saved = contents(output)
    report = json.loads(saved['report.json'])
    native = json.loads(original['report.json'])
    assert report['status'] == native['status'] and report['exit_code'] == native['exit_code'] == code
    assert report['controls'] == controls and report['approval'] == 'not_assessed'
    assert report['native_report_sha256'] == sha(original['report.json'])
    assert report['source_files_sha256'] == {name: sha(raw) for name, raw in original.items()}
    assert report['source_directories'] == sorted(p.relative_to(source).as_posix()
                                                 for p in source.rglob('*') if p.is_dir())
    assert report['transport']['tagmanifest_sha256'] == tag_pin
    assert report['transport']['status'] == 'transport_fixity_verified'
    assert report['transport']['payload_file_count'] == len(original)
    assert report['transport']['payload_byte_count'] == sum(map(len, original.values()))
    assert report['transport']['decision_status'] == 'not_assessed'
    assert report['transport']['human_review_required'] is True
    assert report['implementation_sha256']['evidence_bag.py'] == sha(Path(evidence_bag.__file__).read_bytes())
    assert report['counts']['skipped'] == 0
    xml = ET.fromstring(saved['junit.xml'])
    for suite in xml.findall('testsuite'):
        properties = {p.attrib['name']: p.attrib['value'] for p in suite.findall('properties/property')}
        assert properties['bag_tagmanifest_sha256'] == tag_pin
        assert properties['transport_status'] == 'transport_fixity_verified'
        assert properties['native_exit_code'] == str(code)
        assert properties['report_sha256'] == sha(saved['report.json'])
    assert tag_pin in saved['summary.md'].decode() and 'not' in report['transport']['boundary']
    manifest = json.loads(saved['manifest.json'])
    assert manifest['files_sha256'] == {name: sha(raw) for name, raw in saved.items() if name != 'manifest.json'}
    plain = diagnostic.export_diagnostic(source, profile=profile, controls=controls, out=tmp_path / 'plain')
    assert 'transport' not in plain
    for key in ('status', 'exit_code', 'summary', 'counts', 'suites', 'source_files_sha256', 'source_directories'):
        assert report[key] == plain[key]
    moved = tmp_path / 'new receiver'
    directory.rename(moved)
    assert cli([*command(moved, profile, controls, tag_pin), '--verify', str(output)]) == code
    assert contents(output) == saved and contents(source) == original


@pytest.mark.parametrize('profile', MEMBERS)
@pytest.mark.parametrize('defect', ['missing', 'wrong', 'irrelevant'])
def test_transfer_pin_does_not_replace_native_controls(sources, tmp_path, profile, defect):
    source = sources / profile / CLEAN[profile]
    controls = pins(source, profile)
    key = next(iter(controls))
    if defect == 'missing':
        del controls[key]
    elif defect == 'wrong':
        controls[key] = '0' * 64
    else:
        controls[next(k for k in ('plan_sha256', 'request_sha256', 'outcomes_sha256') if k not in controls)] = '0' * 64
    directory, output = tmp_path / 'bag', tmp_path / 'rejected'
    tag_pin = bag(source, directory)
    assert cli([*command(directory, profile, controls, tag_pin), '--out', str(output)]) == 2
    assert not output.exists()


@pytest.mark.parametrize('defect', ['wrong', 'malformed', 'empty', 'repeated', 'omitted', 'unbagged', 'profile'])
def test_transfer_controls_are_explicit_and_closed(sources, tmp_path, defect):
    profile = 'outcome-monitor'
    source = sources / profile / CLEAN[profile]
    directory, output = tmp_path / 'bag', tmp_path / 'rejected'
    tag_pin = bag(source, directory)
    supplied = {'wrong': '0' * 64, 'malformed': 'NOT-A-PIN', 'empty': '', 'omitted': None}.get(defect, tag_pin)
    args = command(source if defect == 'unbagged' else directory, profile, pins(source, profile), supplied)
    if defect == 'repeated':
        args += ['--bag-tagmanifest-sha256', tag_pin]
    if defect == 'profile':
        args = command(directory, 'exposure-review', {'plan_sha256': pins(source, profile)['plan_sha256']}, tag_pin)
    assert cli([*args, '--out', str(output)]) == 2
    assert not output.exists()


@pytest.mark.parametrize('defect', ['source', 'report', 'manifest', 'extra-payload', 'extra-tag',
                                   'fetch', 'duplicate-line', 'removed-file', 'symlink'])
def test_invalid_transport_never_yields_a_receipt(sources, tmp_path, defect):
    profile = 'outcome-monitor'
    source = sources / profile / CLEAN[profile]
    directory, output = tmp_path / 'bag', tmp_path / 'rejected'
    tag_pin = bag(source, directory)
    target = directory / 'data/report.json'
    if defect in ('source', 'report', 'manifest'):
        target = directory / {'source': 'data/outcomes.json', 'report': 'data/report.json',
                              'manifest': 'data/manifest.json'}[defect]
        target.write_bytes(target.read_bytes() + b' ')
    elif defect in ('extra-payload', 'extra-tag', 'fetch'):
        target = directory / {'extra-payload': 'data/extra.json', 'extra-tag': 'extra.json', 'fetch': 'fetch.txt'}[defect]
        target.write_bytes(b'not a verified member')
    elif defect == 'duplicate-line':
        target = directory / 'manifest-sha256.txt'
        target.write_bytes(target.read_bytes() + target.read_bytes().splitlines(keepends=True)[0])
    elif defect == 'removed-file':
        target.unlink()
    else:
        target.unlink()
        try:
            target.symlink_to(source / 'report.json')
        except OSError:
            pytest.skip('symlinks unavailable on this platform')
    assert cli([*command(directory, profile, pins(source, profile), tag_pin), '--out', str(output)]) == 2
    assert not output.exists()


@pytest.mark.parametrize('defect', ['altered-report', 'extra-directory', 'omitted-empty-history'])
def test_valid_transport_cannot_launder_invalid_native_packet(sources, tmp_path, defect):
    profile = 'exposure-review'
    source = sources / profile / 'missing-history'
    copied = tmp_path / 'modified'
    shutil.copytree(source, copied)
    if defect == 'altered-report':
        report = json.loads((copied / 'report.json').read_bytes())
        report['exit_code'] = 0
        (copied / 'report.json').write_text(json.dumps(report))
        rehash_presentation(copied)
    elif defect == 'extra-directory':
        (copied / 'unexpected-empty').mkdir()
    else:
        (copied / 'history').rmdir()
    directory, output = tmp_path / 'bag', tmp_path / 'rejected'
    tag_pin = bag(copied, directory)
    assert evidence_bag.verify_bag(directory, tagmanifest_sha256=tag_pin)['status'] == 'transport_fixity_verified'
    assert cli([*command(directory, profile, pins(source, profile), tag_pin), '--out', str(output)]) == 2
    assert not output.exists()


def test_valid_favorable_substitution_still_needs_original_outcome_pin(sources, tmp_path):
    profile = 'outcome-monitor'
    adverse, favorable = [sources / profile / variant for variant in ('selective-review', 'complete')]
    assert pins(adverse, profile)['plan_sha256'] == pins(favorable, profile)['plan_sha256']
    directory = tmp_path / 'replacement'
    tag_pin = bag(favorable, directory)
    assert cli([*command(directory, profile, pins(adverse, profile), tag_pin), '--out', str(tmp_path / 'bad')]) == 2
    assert not (tmp_path / 'bad').exists()


@pytest.mark.parametrize('member', ['report.json', 'junit.xml', 'summary.md', 'manifest.json', 'extra'])
def test_saved_receipt_must_recompute_even_after_rehash(sources, tmp_path, member):
    profile = 'case-mix'
    source = sources / profile / 'reversal'
    directory, output = tmp_path / 'bag', tmp_path / 'receipt'
    tag_pin = bag(source, directory)
    args = command(directory, profile, pins(source, profile), tag_pin)
    assert cli([*args, '--out', str(output)]) == 1
    target = output / member
    target.write_bytes((target.read_bytes() if target.exists() else b'') + b' ')
    if member != 'manifest.json':
        rehash_presentation(output)
    before = contents(output)
    assert cli([*args, '--verify', str(output)]) == 2
    assert contents(output) == before


def test_bag_and_unbagged_presentations_cannot_be_replayed_as_each_other(sources, tmp_path):
    profile = 'outcome-monitor'
    source = sources / profile / 'complete'
    directory = tmp_path / 'bag'
    tag_pin = bag(source, directory)
    ordinary = command(source, profile, pins(source, profile))
    receiving = command(directory, profile, pins(source, profile), tag_pin)
    assert cli([*ordinary, '--out', str(tmp_path / 'plain')]) == 0
    assert cli([*receiving, '--out', str(tmp_path / 'received')]) == 0
    assert cli([*receiving, '--verify', str(tmp_path / 'plain')]) == 2
    assert cli([*ordinary, '--verify', str(tmp_path / 'received')]) == 2
    diagnostic.export_diagnostic(source, profile=profile, controls=pins(source, profile),
                                 out=tmp_path / 'explicit-none', bag_tagmanifest_sha256=None)
    assert contents(tmp_path / 'explicit-none') == contents(tmp_path / 'plain')


def test_one_verified_capture_is_replayed_without_reopening_payload(sources, tmp_path, monkeypatch):
    profile = 'outcome-monitor'
    source = sources / profile / 'complete'
    directory, output = tmp_path / 'bag', tmp_path / 'receipt'
    tag_pin = bag(source, directory)
    original_capture, original_verify = evidence_bag._capture, evidence_bag._verified_payload
    captures, verifications = [], []

    def capture(path):
        captures.append(path)
        return original_capture(path)

    def verified(path, *, tagmanifest_sha256):
        verifications.append(path)
        result = original_verify(path, tagmanifest_sha256=tagmanifest_sha256)
        (directory / 'data/report.json').write_bytes(b'the original path changed after capture')
        return result

    def no_capture(path):
        raise AssertionError('bag export must not recapture the original packet')

    monkeypatch.setattr(evidence_bag, '_capture', capture)
    monkeypatch.setattr(evidence_bag, '_verified_payload', verified)
    monkeypatch.setattr(diagnostic, '_capture', no_capture)
    report = diagnostic.export_diagnostic(directory, profile=profile, controls=pins(source, profile),
                                           out=output, bag_tagmanifest_sha256=tag_pin)
    assert captures == verifications == [directory]
    assert report['exit_code'] == 0 and report['native_report_sha256'] == sha((source / 'report.json').read_bytes())
    assert cli([*command(directory, profile, pins(source, profile), tag_pin), '--out', str(tmp_path / 'bad')]) == 2
    assert not (tmp_path / 'bad').exists()


def test_output_paths_refuse_overlap_overwrite_and_interruption(sources, tmp_path):
    profile = 'outcome-monitor'
    source = sources / profile / 'complete'
    directory = tmp_path / 'bag'
    tag_pin = bag(source, directory)
    args = command(directory, profile, pins(source, profile), tag_pin)
    original = contents(directory)
    for target in (directory, directory / 'receipt', directory / 'data/receipt'):
        assert cli([*args, '--out', str(target)]) == 2
    assert contents(directory) == original
    output = tmp_path / 'receipt'
    assert cli([*args, '--out', str(output)]) == 0
    saved = contents(output)
    assert cli([*args, '--out', str(output)]) == 2
    assert contents(output) == saved
    partial = tmp_path / 'partial'
    partial.mkdir()
    (partial / 'report.json').write_bytes(saved['report.json'])
    assert cli([*args, '--out', str(partial)]) == 2
    assert cli([*args, '--verify', str(partial)]) == 2
