from copy import deepcopy
import json
from pathlib import Path
import socket
import subprocess

import pytest

from aau_harness.accessibility_demo import create_demo, demo_inputs
from aau_harness.accessibility_review import CATEGORIES, create_pack, review_payloads, verify_pack
from aau_harness.agent_bom import MAX_JSON_BYTES, digest, rendered
from aau_harness.catalog_cli import main


def run(plan, manual, sources):
    pin = digest(rendered(plan))
    manual['plan_sha256'] = pin
    return review_payloads(rendered(plan), rendered(manual), sources, plan_sha256=pin)


def alter_scan(plan, sources, change):
    old = plan['states'][0]['axe_sha256'] + '.json'
    scan = json.loads(sources.pop(old))
    change(scan)
    raw = rendered(scan)
    plan['states'][0]['axe_sha256'] = digest(raw)
    sources[digest(raw) + '.json'] = raw


def test_clean_recording_is_not_conformance_and_original_bytes_are_retained():
    plan, manual, sources = demo_inputs()
    report, files = run(plan, manual, sources)
    assert report['exit_code'] == 0 and report['conformance_decision'] == 'not_assessed'
    assert report['recording_coverage'] == 'declared_recordings_present'
    assert files['plan.json'] == rendered(plan) and files['manual.json'] == rendered(manual)
    assert all(files[name] == raw for name, raw in sources.items())
    manifest = json.loads(files['manifest.json'])['files_sha256']
    assert manifest == {n: digest(b) for n, b in files.items() if n != 'manifest.json'}


@pytest.mark.parametrize('result,allow,exit_code', [('reported_pass', False, 0), ('reported_fail', False, 1),
    ('not_tested', False, 1), ('reported_not_applicable', False, 1), ('reported_not_applicable', True, 0)])
def test_manual_outcomes_do_not_follow_clean_scan(result, allow, exit_code):
    plan, manual, sources = demo_inputs()
    manual['records'][0]['result'] = result
    plan['states'][0]['manual_checks'][0]['allow_not_applicable'] = allow
    report, _ = run(plan, manual, sources)
    assert report['exit_code'] == exit_code and report['conformance_decision'] == 'not_assessed'
    assert report['manual_checks'][0]['result'] == result
    if result == 'reported_fail':
        assert report['recording_coverage'] == 'declared_recordings_present'
        assert report['recorded_outcomes'] == 'review_required'


@pytest.mark.parametrize('suffix', ['.bin', '.json'])
@pytest.mark.parametrize('action', ['missing', 'mismatched'])
def test_missing_or_changed_bytes_are_never_success(suffix, action):
    plan, manual, sources = demo_inputs()
    key = next(k for k in sources if k.endswith(suffix))
    if action == 'missing':
        sources.pop(key)
    else:
        sources[key] = b'changed original bytes'
    report, files = run(plan, manual, sources)
    assert report['exit_code'] == 1 and report['recording_coverage'] == 'gaps_present'
    binding = report['states'][0]['source_binding'] if suffix == '.json' else report['manual_checks'][0]['note_binding']
    assert binding['status'] == action
    if action == 'mismatched':
        assert files[key] == b'changed original bytes'


def test_missing_record_and_unbound_claim_remain_unknown():
    for no_record in (True, False):
        plan, manual, sources = demo_inputs()
        sources = {k: v for k, v in sources.items() if k.endswith('.json')}
        if no_record:
            manual['records'] = []
        else:
            manual['records'][0]['evidence_sha256'] = None
        report, _ = run(plan, manual, sources)
        assert report['exit_code'] == 1
        assert report['manual_checks'][0]['result'] == ('missing' if no_record else 'reported_pass')


@pytest.mark.parametrize('category', CATEGORIES)
def test_all_categories_retained_even_outside_requested_rules(category):
    plan, manual, sources = demo_inputs()
    alter_scan(plan, sources, lambda s: s[category].append({'id': 'extra-rule', 'nodes': [] if category == 'inapplicable' else [{}]}))
    report, _ = run(plan, manual, sources)
    row = next(r for r in report['states'][0]['rules'] if r['rule_id'] == 'extra-rule')
    assert row['category'] == category and row['requested'] is False
    assert report['exit_code'] == int(category in ('violations', 'incomplete'))


def test_rule_in_multiple_node_categories_not_rejected_or_collapsed():
    plan, manual, sources = demo_inputs()
    alter_scan(plan, sources, lambda s: s['violations'].append({'id': 'button-name', 'nodes': [{}]}))
    report, _ = run(plan, manual, sources)
    assert len(report['states'][0]['rules']) == 2 and report['exit_code'] == 1


def test_missing_requested_rule_and_inapplicable_are_distinct():
    plan, manual, sources = demo_inputs()
    plan['states'][0]['rule_ids'].append('not-reported')
    alter_scan(plan, sources, lambda s: s['inapplicable'].append({'id': 'no-targets', 'nodes': []}))
    report, _ = run(plan, manual, sources)
    assert report['states'][0]['missing_requested_rules'] == ['not-reported']
    assert report['rule_category_occurrences']['inapplicable'] == 1
    assert report['rule_category_occurrences']['passes'] == 1 and report['exit_code'] == 1


@pytest.mark.parametrize('field,value,status', [('testEngine', {'name': 'axe-core', 'version': 'unknown'}, 'unsupported_engine'),
                                              ('url', 'https://wrong.invalid', 'url_mismatch')])
def test_unsupported_native_identity_is_unknown(field, value, status):
    plan, manual, sources = demo_inputs()
    alter_scan(plan, sources, lambda s: s.update({field: value}))
    report, _ = run(plan, manual, sources)
    assert report['states'][0]['status'] == status and report['exit_code'] == 1
    assert report['states'][0]['rules'] == []


@pytest.mark.parametrize('change', [
    lambda s: s.pop('incomplete'), lambda s: s.update(passes=None),
    lambda s: s['passes'].append(deepcopy(s['passes'][0])),
    lambda s: s['passes'][0].update(nodes=[]),
    lambda s: s['inapplicable'].append({'id': 'x', 'nodes': [{}]}),
    lambda s: s['passes'][0].update(nodes=['not-an-object']),
    lambda s: s.pop('testEnvironment'), lambda s: s.pop('timestamp'),
])
def test_malformed_axe_contract_is_rejected(change):
    plan, manual, sources = demo_inputs()
    alter_scan(plan, sources, change)
    with pytest.raises(ValueError):
        run(plan, manual, sources)


@pytest.mark.parametrize('change', [
    lambda p: p['states'][0].update(manual_checks=[]),
    lambda p: p['states'].append(deepcopy(p['states'][0])),
    lambda p: p['states'][0]['manual_checks'].append(deepcopy(p['states'][0]['manual_checks'][0])),
    lambda p: p['states'][0].update(rule_ids=[]), lambda p: p.update(scope=''),
    lambda p: p['states'][0]['manual_checks'][0].update(allow_not_applicable=1),
    lambda p: p['states'][0].update(axe_sha256='../escape'),
    lambda p: p.update(extra='unrecognized'),
])
def test_bad_plans_rejected(change):
    plan, manual, sources = demo_inputs()
    change(plan)
    with pytest.raises(ValueError):
        run(plan, manual, sources)


@pytest.mark.parametrize('change', [
    lambda m: m['records'].append(deepcopy(m['records'][0])),
    lambda m: m['records'][0].update(check_id='unplanned'),
    lambda m: m['records'][0].update(state_id='unplanned'),
    lambda m: m['records'][0].update(result='certified'),
    lambda m: m['records'][0].update(evidence_sha256='../../escape'),
    lambda m: m['records'][0].update(reviewer_id=''),
])
def test_bad_manual_records_rejected(change):
    plan, manual, sources = demo_inputs()
    change(manual)
    with pytest.raises(ValueError):
        run(plan, manual, sources)


def test_plan_and_manual_pin_substitution_rejected():
    plan, manual, sources = demo_inputs()
    for pin, manual_pin in [('0' * 64, digest(rendered(plan))), (digest(rendered(plan)), '0' * 64)]:
        manual['plan_sha256'] = manual_pin
        with pytest.raises(ValueError):
            review_payloads(rendered(plan), rendered(manual), sources, plan_sha256=pin)


def test_multiple_states_require_distinct_scan_bytes_and_keep_missing_state():
    plan, manual, sources = demo_inputs()
    second = deepcopy(plan['states'][0])
    second['state_id'] = 'confirmation'
    plan['states'].append(second)
    with pytest.raises(ValueError):
        run(plan, manual, sources)
    second['axe_sha256'] = 'f' * 64
    report, _ = run(plan, manual, sources)
    assert report['states'][1]['status'] == 'source_missing'
    assert report['manual_checks'][1]['result'] == 'missing' and report['exit_code'] == 1


@pytest.mark.parametrize('name', ['plan.json', '../outside', 'unexpected.bin'])
def test_unexpected_source_rejected(name):
    plan, manual, sources = demo_inputs()
    sources[name] = b'no'
    with pytest.raises(ValueError):
        run(plan, manual, sources)


def test_oversized_source_and_duplicate_json_rejected():
    plan, manual, sources = demo_inputs()
    sources[next(iter(sources))] = b'x' * (MAX_JSON_BYTES + 1)
    with pytest.raises(ValueError):
        run(plan, manual, sources)
    raw = b'{"plan_version":"one","plan_version":"two"}'
    with pytest.raises(ValueError):
        review_payloads(raw, rendered(manual), {}, plan_sha256=digest(raw))


def test_html_escapes_declared_text_and_does_not_render_notes_or_native_nodes():
    plan, manual, sources = demo_inputs()
    plan['product'] = '<script>alert(1)</script>'
    note_key = next(k for k in sources if k.endswith('.bin'))
    sources.pop(note_key)
    note = b'<script>private-note</script>'
    manual['records'][0]['evidence_sha256'] = digest(note)
    sources[digest(note) + '.bin'] = note
    report, files = run(plan, manual, sources)
    html = files['review.html'].decode()
    assert '<script>' not in html and 'private-note' not in html
    assert '&lt;script&gt;alert(1)&lt;/script&gt;' in html and report['exit_code'] == 0


def test_pack_roundtrip_tamper_and_cli_exit_codes(tmp_path):
    plan, manual, sources = demo_inputs()
    source = tmp_path / 'source'
    source.mkdir()
    for name, raw in sources.items():
        (source / name).write_bytes(raw)
    plan_path, manual_path = tmp_path / 'plan.json', tmp_path / 'manual.json'
    plan_path.write_bytes(rendered(plan))
    manual_path.write_bytes(rendered(manual))
    pin = digest(plan_path.read_bytes())
    out = tmp_path / 'packet'
    assert main(['accessibility-review', 'create', str(plan_path), str(manual_path), str(source),
                 '--plan-sha256', pin, '--out', str(out)]) == 0
    assert main(['accessibility-review', 'verify', str(out), '--plan-sha256', pin]) == 0
    originals = {p.name: p.read_bytes() for p in out.iterdir()}
    for name in originals:
        (out / name).write_bytes(originals[name] + b' ')
        with pytest.raises(ValueError):
            verify_pack(out, plan_sha256=pin)
        (out / name).write_bytes(originals[name])
    assert main(['accessibility-review', 'create', str(plan_path), str(manual_path), str(source),
                 '--plan-sha256', pin, '--out', str(out)]) == 2
    assert {p.name: p.read_bytes() for p in out.iterdir()} == originals
    manual['records'][0]['result'] = 'reported_fail'
    manual_path.write_bytes(rendered(manual))
    assert main(['accessibility-review', 'create', str(plan_path), str(manual_path), str(source),
                 '--plan-sha256', pin, '--out', str(tmp_path / 'failed')]) == 1
    assert main(['accessibility-review', 'verify', str(tmp_path / 'failed'), '--plan-sha256', pin]) == 1


@pytest.mark.parametrize('kind', ['nested', 'symlink', 'inside-source'])
def test_capture_boundaries(tmp_path, kind):
    plan, manual, sources = demo_inputs()
    source = tmp_path / 'source'
    source.mkdir()
    out = tmp_path / 'packet'
    if kind == 'nested':
        (source / 'nested').mkdir()
    elif kind == 'symlink':
        (source / 'linked').symlink_to(tmp_path)
    else:
        out = source / 'packet'
    with pytest.raises(ValueError):
        create_pack(rendered(plan), rendered(manual), source, out, plan_sha256=digest(rendered(plan)))
    assert not out.exists()


def test_demo_is_offline_and_keeps_expected_failures(tmp_path, monkeypatch):
    def deny(*args, **kwargs):
        raise AssertionError('external action')
    monkeypatch.setattr(socket.socket, 'connect', deny)
    monkeypatch.setattr(subprocess, 'Popen', deny)
    assert main(['accessibility-review', 'demo', '--out', str(tmp_path / 'demo')]) == 0
    packets = [p for p in (tmp_path / 'demo').iterdir() if p.is_dir()]
    assert len(packets) == 6
    for packet in packets:
        report = verify_pack(packet, plan_sha256=digest((packet / 'plan.json').read_bytes()))
        assert report['exit_code'] == int(packet.name != 'recorded-pass')
    with pytest.raises(ValueError):
        create_demo(tmp_path / 'demo')


@pytest.mark.parametrize('name,expected', [('positive', 0), ('button-name', 1)])
def test_native_axe_fixture_is_interpreted_without_engine(name, expected):
    raw = (Path(__file__).parent / f'fixtures/axe/native-{name}-4.14.1.json').read_bytes()
    plan, manual, sources = demo_inputs()
    sources = {k: v for k, v in sources.items() if k.endswith('.bin')}
    plan['states'][0].update(axe_sha256=digest(raw), url='https://aau-reports.invalid/fixture', rule_ids=['html-has-lang'])
    sources[digest(raw) + '.json'] = raw
    report, files = run(plan, manual, sources)
    assert report['exit_code'] == expected and report['states'][0]['status'] == 'interpreted'
    native = json.loads(raw)
    assert report['rule_category_occurrences'] == {c: len(native[c]) for c in CATEGORIES}
    assert files[digest(raw) + '.json'] == raw
