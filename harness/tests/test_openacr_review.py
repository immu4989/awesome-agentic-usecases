from copy import deepcopy
import importlib
import json
from pathlib import Path
import socket
import subprocess
from types import SimpleNamespace

import pytest

from aau_harness.agent_bom import digest, rendered
from aau_harness.catalog_cli import main
from aau_harness.openacr_demo import CATALOG, SOURCE, VARIANTS, demo_inputs
from aau_harness.openacr_review import create_pack, payloads, review, verify_pack
from aau_harness.openacr_yaml import MAX_BYTES, OpenACRDependencyError, parse_yaml


def run(plan=None, source=SOURCE, catalog=CATALOG):
    plan = demo_inputs()[0] if plan is None else plan
    raw = rendered(plan)
    return review(raw, source, catalog, plan_sha256=digest(raw))


def codes(report):
    return {r['code'] for r in report['findings']}


def test_support_is_only_a_declaration_not_conformance():
    report = run()
    assert report['exit_code'] == 0 and report['conformance_decision'] == 'not_assessed'
    assert report['declaration_counts']['supports'] == 1
    assert report['coverage'][0]['status'] == 'present'
    assert report['catalog_association'] == 'declared_matching'


@pytest.mark.parametrize('level', ['partially-supports', 'does-not-support', 'not-evaluated', 'unknown', '', 'true', 'null'])
def test_negative_unknown_and_absent_levels_never_become_support(level):
    report = run(source=SOURCE.replace(b'level: supports', ('level: ' + level).encode()))
    assert report['exit_code'] == 1 and report['declaration_counts']['supports'] == 0
    assert 'unresolved_or_negative_declaration' in codes(report)


def test_applicability_is_explicitly_permitted_and_never_a_pass():
    source = SOURCE.replace(b'level: supports', b'level: not-applicable')
    assert 'applicability_not_permitted_by_plan' in codes(run(source=source))
    plan = demo_inputs()[0]
    plan['required'][0]['allow_not_applicable'] = True
    report = run(plan, source)
    assert report['exit_code'] == 0 and report['declaration_counts']['not-applicable'] == 1
    assert report['declaration_counts']['supports'] == 0


@pytest.mark.parametrize('defect', ['no-chapters', 'no-criteria', 'no-components', 'wrong-component', 'disabled', 'disabled-empty'])
def test_receiver_census_exposes_missing_and_disabled_claims(defect):
    source = parse_yaml(SOURCE)
    chapter = source['chapters']['success_criteria_level_a']
    if defect == 'no-chapters':
        del source['chapters']
    elif defect == 'no-criteria':
        del chapter['criteria']
    elif defect == 'no-components':
        del chapter['criteria'][0]['components']
    elif defect == 'wrong-component':
        chapter['criteria'][0]['components'][0]['name'] = 'software'
    else:
        chapter['disabled'] = True
        if defect == 'disabled-empty':
            chapter['criteria'] = []
    report = run(source=rendered(source))  # JSON is also valid YAML; native YAML fixtures tested separately.
    assert report['exit_code'] == 1
    assert report['coverage'][0]['status'] == ('disabled' if defect.startswith('disabled') else 'missing')


def test_duplicate_component_identities_preserve_both_conflicting_claims():
    source = parse_yaml(SOURCE)
    components = source['chapters']['success_criteria_level_a']['criteria'][0]['components']
    components.append(deepcopy(components[0]))
    components[-1]['adherence']['level'] = 'does-not-support'
    report = run(source=rendered(source))
    assert report['declaration_counts']['supports'] == report['declaration_counts']['does-not-support'] == 1
    assert report['coverage'][0]['status'] == 'duplicate'
    assert 'duplicate_slot_declaration' in codes(report)


def test_extra_unrequested_failure_is_not_filtered_out():
    source = parse_yaml(SOURCE)
    source['chapters']['success_criteria_level_a']['criteria'][0]['components'].append(
        {'name': 'software', 'adherence': {'level': 'does-not-support', 'notes': 'Constructed failure.'}})
    report = run(source=rendered(source))
    assert report['exit_code'] == 1 and not report['records'][1]['required']
    assert report['declaration_counts']['does-not-support'] == 1


@pytest.mark.parametrize('defect,expected', [('product', 'product_name_missing_or_mismatched'),
    ('version', 'product_version_missing_or_mismatched'), ('catalog', 'declared_catalog_mismatch'),
    ('methods', 'evaluation_methods_not_described'), ('remarks', 'remarks_missing_or_invalid'),
    ('criterion', 'unrecognized_criterion_component')])
def test_context_and_explanation_gaps_remain_visible(defect, expected):
    source = parse_yaml(SOURCE)
    component = source['chapters']['success_criteria_level_a']['criteria'][0]['components'][0]
    if defect == 'product':
        source['product']['name'] = 'other'
    elif defect == 'version':
        del source['product']['version']
        source['version'] = 1  # Document revision cannot replace product version.
    elif defect == 'catalog':
        source['catalog'] = 'other'
    elif defect == 'methods':
        source['evaluation_methods_used'] = ' '
    elif defect == 'remarks':
        del component['adherence']['notes']
    else:
        source['chapters']['success_criteria_level_a']['criteria'][0]['num'] = 'unknown'
    assert expected in codes(run(source=rendered(source)))


def test_external_catalog_selection_does_not_invent_source_declaration():
    report = run(source=SOURCE.replace(b'catalog: synthetic-catalog\n', b''))
    assert report['exit_code'] == 0 and report['catalog_association'] == 'externally_selected'


@pytest.mark.parametrize('bad', [b'', b'a: &x 1\nb: *x', b'a: &unused 1', b'a: !!str x',
    b'a: !!python/object/apply:os.system [echo unsafe]', b'a: 1\na: 2', b'a: {b: 1, b: 2}',
    b'<<: {a: 1}', b'1: value', b'false: value', b'---\na: 1\n---\nb: 2',
    b'%YAML 1.1\n---\na: 1', b'not a mapping', b'a: [broken', b'\xff', b'a: ' + b'x' * MAX_BYTES,
    b'a: ' + b'[' * 41 + b'0' + b']' * 41, b'a: [' + b'0,' * 40001 + b'0]'])
def test_yaml_safety_and_resource_controls(bad):
    with pytest.raises(ValueError):
        parse_yaml(bad)


def test_native_yaml_scalars_and_block_text_are_not_yaml_11_booleans_or_dates():
    value = parse_yaml(b'on: no\nvalid: true\nquoted: "true"\ndate: 2026-12-01\nnotes: >-\n  first\n  second\n')
    assert value == {'on': 'no', 'valid': True, 'quoted': 'true', 'date': '2026-12-01', 'notes': 'first second'}
    with pytest.raises(ValueError):
        run(source=SOURCE.replace(b'    criteria:', b'    disabled: "true"\n    criteria:'))


@pytest.mark.parametrize('missing', [False, True])
def test_optional_dependency_failure_is_distinct_and_creates_no_output(monkeypatch, tmp_path, capsys, missing):
    original = importlib.import_module
    def substitute(name):
        if name == 'yaml':
            if missing:
                raise ImportError('not installed')
            return SimpleNamespace(__version__='unreviewed-version')
        return original(name)
    monkeypatch.setattr(importlib, 'import_module', substitute)
    with pytest.raises(OpenACRDependencyError):
        parse_yaml(SOURCE)
    target = tmp_path / 'not-created'
    assert main(['openacr-review', 'demo', '--out', str(target)]) == 2
    assert not target.exists() and 'optional' not in capsys.readouterr().out


@pytest.mark.parametrize('defect', ['wrong-pin', 'unknown-slot', 'duplicate-slot', 'boolean-permission', 'empty-required', 'extra-control'])
def test_plan_and_catalog_controls_fail_closed(defect):
    plan = demo_inputs()[0]
    if defect == 'wrong-pin':
        plan['catalog_sha256'] = '0' * 64
    elif defect == 'unknown-slot':
        plan['required'][0]['component_id'] = 'other'
    elif defect == 'duplicate-slot':
        plan['required'] *= 2
    elif defect == 'boolean-permission':
        plan['required'][0]['allow_not_applicable'] = 1
    elif defect == 'empty-required':
        plan['required'] = []
    else:
        plan['url'] = 'https://example.invalid'
    with pytest.raises(ValueError):
        run(plan)


def test_native_upstream_yaml_and_catalog_fixture():
    folder = Path(__file__).parent / 'fixtures/openacr'
    source_raw, catalog_raw = (folder / 'native-valid.yaml').read_bytes(), (folder / 'native-catalog.yaml').read_bytes()
    assert digest(source_raw) == '7e20646dad901b776b5621a61565d94c443159ea17bb1e0907ca63e626ec6713'
    assert digest(catalog_raw) == '8f14baa31128d3bb0bf6fd9d8ff907b93b208824c88ff1bac5535dcc4ad09199'
    # Fixed fixture controls, not a recipe for deriving production receiver requirements from a supplier.
    plan = {'plan_version': 'aau-openacr-plan/1.0', 'product_name': 'Lorem Ipsum', 'product_version': '1.1',
            'catalog_id': '2.4-edition-wcag-2.0-508-en', 'catalog_sha256': digest(catalog_raw),
            'required': [{'chapter_id': 'success_criteria_level_a', 'criterion_id': criterion,
                          'component_id': component, 'allow_not_applicable': True}
                         for criterion in ('1.1.1', '1.2.2')
                         for component in ('web', 'electronic-docs', 'software', 'authoring-tool')]}
    report, files = payloads(rendered(plan), source_raw, catalog_raw, plan_sha256=digest(rendered(plan)))
    assert files['source.yaml'] == source_raw and files['catalog.yaml'] == catalog_raw
    assert report['declaration_counts'] == {'supports': 3, 'partially-supports': 2, 'does-not-support': 1,
                                            'not-applicable': 2, 'not-evaluated': 0, 'unknown': 0}
    assert len(report['records']) == 8 and all(c['status'] == 'present' for c in report['coverage'])
    assert report['exit_code'] == 1 and report['conformance_decision'] == 'not_assessed'
    assert report['catalog_association'] == 'externally_selected'
    assert next(c for c in report['chapters'] if c['chapter_id'] == 'software')['disabled']


def test_byte_exact_replay_and_cli_without_network_or_subprocess(tmp_path, monkeypatch):
    def deny(*args, **kwargs):
        raise AssertionError('no network or process execution')
    monkeypatch.setattr(socket.socket, 'connect', deny)
    monkeypatch.setattr(subprocess, 'Popen', deny)
    target = tmp_path / 'demo'
    assert main(['openacr-review', 'demo', '--out', str(target)]) == 0
    assert main(['openacr-review', 'demo', '--out', str(target)]) == 2
    for variant in VARIANTS:
        packet = target / variant
        pin = digest((packet / 'plan.json').read_bytes())
        assert main(['openacr-review', 'verify', str(packet), '--plan-sha256', pin]) == int(variant != 'declared-support')
        assert json.loads((packet / 'report.json').read_bytes())['conformance_decision'] == 'not_assessed'
    assert main(['openacr-review', 'verify', str(packet), '--plan-sha256', '0' * 64]) == 2
    (packet / 'source.yaml').write_bytes((packet / 'source.yaml').read_bytes() + b'\n')
    with pytest.raises(ValueError):
        verify_pack(packet, plan_sha256=pin)


@pytest.mark.parametrize('member', ['plan.json', 'source.yaml', 'catalog.yaml', 'report.json', 'review.html', 'manifest.json'])
def test_every_retained_member_is_bound(tmp_path, member):
    plan, source, catalog = demo_inputs()
    raw = rendered(plan)
    packet = tmp_path / 'packet'
    create_pack(raw, source, catalog, packet, plan_sha256=digest(raw))
    (packet / member).write_bytes((packet / member).read_bytes() + b' ')
    with pytest.raises(ValueError):
        verify_pack(packet, plan_sha256=digest(raw))


def test_html_escapes_identifiers_and_does_not_render_source_contact_or_markup():
    plan, source, catalog = demo_inputs()
    label = '<script>untrusted()</script>'
    plan['required'][0]['component_id'] = label
    source = source.replace(b'name: web', ('name: "' + label + '"').encode())
    source = source.replace(b'nobody@example.invalid', b'private-contact@example.invalid')
    source = source.replace(b'Constructed remarks are not evidence.', b'<img src=https://example.invalid/private>')
    catalog = catalog.replace(b'id: web', ('id: "' + label + '"').encode()).replace(
        b'[web, software]', ('["' + label + '", software]').encode())
    plan['catalog_sha256'] = digest(catalog)
    raw = rendered(plan)
    report, files = payloads(raw, source, catalog, plan_sha256=digest(raw))
    assert report['exit_code'] == 0 and files['source.yaml'] == source
    assert b'&lt;script&gt;' in files['review.html'] and b'<script>' not in files['review.html']
    assert b'private-contact' not in files['review.html'] and b'<img' not in files['review.html']


def test_fixture_and_parser_locks_are_exact_binary_only():
    root = Path(__file__).resolve().parents[1]
    lock = (root / 'compatibility/openacr/requirements.txt').read_text()
    import re
    hashes = re.findall(r'--hash=sha256:([0-9a-f]{64})', lock)
    assert 'PyYAML==6.0.4' in lock and len(hashes) == len(set(hashes)) == 74
    # The lock contains no package URLs, commands, indexes or editable sources.
    assert all(line.startswith(('#', 'PyYAML==', '    --hash=')) for line in lock.splitlines())
