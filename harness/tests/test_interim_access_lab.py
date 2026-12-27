"""Independent truth checks for all browser teaching choices and safe offline generation."""

from copy import deepcopy
from hashlib import sha256
from html.parser import HTMLParser
import importlib.util
from itertools import product
import json
import os
from pathlib import Path
import socket
import subprocess
import sys

import pytest

from aau_harness.interim_access import review_access


ROOT = Path(__file__).resolve().parents[2]
BUILDER = ROOT / 'docs/build_interim_access_lab.py'
HOUR = 3600
TEMPLATE = '<!doctype html>\n<html><script id="fixtures" type="application/json">__AAU_LAB_DATA__</script></html>\n'


def generator():
    spec = importlib.util.spec_from_file_location('trusted_interim_lab_builder', BUILDER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope='module')
def data():
    return generator().build_data()


def deny(*args, **kwargs):
    raise AssertionError('native fixture generation attempted network or subprocess')


def test_all_24_states_are_native_and_inputs_are_exact_replayable_bytes(data):
    assert data['schema'] == 'aau-interim-access-lab/1.0' and data['synthetic'] is True
    assert data['hour_s'] == HOUR and len(data['states']) == 24
    assert set(data['states']) == {'|'.join(parts) for parts in product(
        ('available', 'unavailable', 'unrecorded', 'conflicting'), ('timely', 'late', 'missing'), ('supplied', 'absent'))}
    plan_raw = data['plan_json'].encode('utf-8')
    assert sha256(plan_raw).hexdigest() == data['plan_sha256']
    assert json.loads(plan_raw) == data['plan']
    for key, case in data['states'].items():
        assert key == '|'.join(case['choices'][name] for name in ('desk', 'fulfilment', 'census'))
        records_raw = case['records_json'].encode('utf-8')
        assert json.loads(records_raw) == case['records']
        assert sha256(records_raw).hexdigest() == case['records_sha256']
        assert case['report'] == review_access(plan_raw, records_raw, plan_sha256=data['plan_sha256'],
                                               records_sha256=case['records_sha256'])
        assert case['report']['exit_code'] == int(key != 'available|timely|supplied')
        assert case['report']['equivalent_access'] == case['report']['approval'] == 'not_assessed'


@pytest.mark.parametrize('desk,covered,gap,unknown,conflict', [('available', 40, 0, 0, 0),
                                                            ('unavailable', 8, 32, 0, 0),
                                                            ('unrecorded', 8, 0, 32, 0),
                                                            ('conflicting', 38, 0, 0, 2)])
def test_coverage_has_exact_denominators_not_sum_of_overlapping_claims(data, desk, covered, gap, unknown, conflict):
    for fulfilment, census in product(('timely', 'late', 'missing'), ('supplied', 'absent')):
        case = data['states']['|'.join((desk, fulfilment, census))]
        counts = case['report']['counts']
        assert counts['required_task_seconds'] == 40 * HOUR
        assert [counts[name + '_task_seconds'] for name in ('covered', 'gap', 'unknown', 'conflict')] == [
            value * HOUR for value in (covered, gap, unknown, conflict)]
        phone = next(row for row in case['report']['tasks'][0]['routes'] if row['route_id'] == 'phone')
        assert phone['available_s'] == 8 * HOUR
        assert counts['missing_evidence_route_seconds'] == (32 * HOUR if desk == 'unrecorded' else 0)
        assert counts['recorded_unknown_route_seconds'] == 0
        assert counts['conflict_route_seconds'] == conflict * HOUR
        if desk == 'conflicting':
            conflicts = [s for s in case['report']['tasks'][0]['segments'] if s['state'] == 'conflict']
            assert [(s['start_s'], s['end_s']) for s in conflicts] == [(20 * HOUR, 22 * HOUR)]


@pytest.mark.parametrize('fulfilment,status,elapsed', [('timely', 'on_time', HOUR),
                                                     ('late', 'late', 6 * HOUR), ('missing', 'overdue', None)])
def test_acknowledgement_does_not_supply_fulfilment(data, fulfilment, status, elapsed):
    for desk, census in product(('available', 'unavailable', 'unrecorded', 'conflicting'), ('supplied', 'absent')):
        case = data['states']['|'.join((desk, fulfilment, census))]
        request = case['report']['requests'][0]
        assert request['requested_s'] == HOUR and request['intake_availability'] == 'available'
        assert request['acknowledgement'] == {'status': 'on_time', 'due_s': 2 * HOUR, 'elapsed_s': 60}
        assert request['fulfilment'] == {'status': status, 'due_s': 5 * HOUR, 'elapsed_s': elapsed}
        assert case['report']['counts']['fulfilment'][status] == 1
        assert case['report']['counts']['acknowledgement']['on_time'] == 1


def test_absent_census_does_not_remove_the_recorded_request_or_claim_zero(data):
    for desk, fulfilment in product(('available', 'unavailable', 'unrecorded', 'conflicting'), ('timely', 'late', 'missing')):
        supplied = data['states']['|'.join((desk, fulfilment, 'supplied'))]
        absent = data['states']['|'.join((desk, fulfilment, 'absent'))]
        assert supplied['records']['requests'] == absent['records']['requests']
        assert supplied['records']['availability'] == absent['records']['availability']
        assert absent['records']['request_census'] == []
        counts = absent['report']['counts']
        assert counts['recorded_requests'] == counts['request_rows'] == counts['unverified_request_censuses'] == 1
        assert counts['recorded_zero_censuses'] == counts['missing_request_records'] == 0
        assert absent['report']['tasks'][0]['request_census']['declared_requests'] is None
        assert absent['report']['requests'][0]['flags'] == ['request_census_unverified']
        assert absent['report']['requests'][0]['fulfilment'] == supplied['report']['requests'][0]['fulfilment']


def test_generation_is_deterministic_and_needs_no_network_subprocess_or_working_directory(tmp_path, monkeypatch):
    module = generator()
    for owner, name in ((socket, 'create_connection'), (socket.socket, 'connect'),
                        (subprocess, 'run'), (subprocess, 'Popen')):
        monkeypatch.setattr(owner, name, deny)
    monkeypatch.chdir(tmp_path)
    assert module.build_data() == module.build_data()
    assert module.render_page(TEMPLATE) == module.render_page(TEMPLATE.replace('\n', '\r\n'))
    assert b'\r\n' not in module.render_page(TEMPLATE)
    assert list(tmp_path.iterdir()) == []


def test_embedded_json_is_compact_sorted_and_cannot_terminate_its_script(data, monkeypatch):
    module = generator()
    hostile = '</script><script>alert("x")</script><!--&-->\u2028\u2029'
    altered = deepcopy(data)
    altered['boundary'] = hostile
    monkeypatch.setattr(module, 'build_data', lambda: altered)
    page = module.render_page(TEMPLATE).decode('utf-8')
    raw = page.split('type="application/json">', 1)[1].split('</script>', 1)[0]
    assert json.loads(raw) == altered
    assert '<' not in raw and '>' not in raw and '&' not in raw
    assert '\u2028' not in raw and '\u2029' not in raw
    assert page.count('<script') == 1 and page.count('</script>') == 1
    assert '\n' not in raw
    # Key ordering comes from the generator, not arbitrary Python insertion order.
    assert raw.startswith('{"boundary":')
    assert list(json.loads(raw)) == sorted(altered)


@pytest.mark.parametrize('template', ['<html></html>', '__AAU_LAB_DATA____AAU_LAB_DATA__'])
def test_missing_or_repeated_template_token_rejects(template):
    with pytest.raises(ValueError, match='single_data_token_required'):
        generator().render_page(template)


def test_check_mode_never_repairs_stale_output_and_bad_template_cannot_overwrite(tmp_path, monkeypatch, capsys):
    module = generator()
    template, output = tmp_path / 'template.html.in', tmp_path / 'lesson.html'
    template.write_bytes(TEMPLATE.encode())
    monkeypatch.setattr(module, 'TEMPLATE', template)
    monkeypatch.setattr(module, 'OUTPUT', output)
    assert module.main(['--check']) == 1 and not output.exists()
    assert module.main([]) == 0
    expected = output.read_bytes()
    assert module.main(['--check']) == 0 and output.read_bytes() == expected
    output.write_bytes(expected + b'changed')
    assert module.main(['--check']) == 1 and output.read_bytes() == expected + b'changed'
    template.write_bytes(b'no data token')
    assert module.main([]) == 2 and output.read_bytes() == expected + b'changed'
    assert str(tmp_path) not in capsys.readouterr().err


def test_real_isolated_python_ignores_downstream_pythonpath_and_generates_lf(tmp_path):
    template, output = tmp_path / 'template.html.in', tmp_path / 'lesson.html'
    template.write_bytes(TEMPLATE.replace('\n', '\r\n').encode())
    hostile = tmp_path / 'aau_harness'
    hostile.mkdir()
    (hostile / '__init__.py').write_text('raise RuntimeError("downstream package must not load")\n', encoding='utf-8')
    code = ("import importlib.util; from pathlib import Path; "
            f"s=importlib.util.spec_from_file_location('builder',{str(BUILDER)!r}); "
            "m=importlib.util.module_from_spec(s); s.loader.exec_module(m); "
            f"m.TEMPLATE=Path({str(template)!r}); m.OUTPUT=Path({str(output)!r}); "
            "raise SystemExit(m.main([]))")
    result = subprocess.run([sys.executable, '-I', '-B', '-c', code], cwd=tmp_path,
                            env={**os.environ, 'PYTHONPATH': str(tmp_path)}, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert output.read_bytes() == generator().render_page(TEMPLATE)
    assert b'\r\n' not in output.read_bytes()
    assert not list(tmp_path.rglob('__pycache__'))


def test_template_and_generated_output_are_not_followed_through_symlinks(tmp_path, monkeypatch):
    module = generator()
    original = tmp_path / 'real-template'
    original.write_bytes(TEMPLATE.encode())
    linked = tmp_path / 'linked-template'
    try:
        linked.symlink_to(original)
    except OSError:
        pytest.skip('symlink unavailable')
    monkeypatch.setattr(module, 'TEMPLATE', linked)
    monkeypatch.setattr(module, 'OUTPUT', tmp_path / 'output')
    assert module.main([]) == 2
    monkeypatch.setattr(module, 'TEMPLATE', original)
    (tmp_path / 'output').symlink_to(tmp_path / 'do-not-create')
    assert module.main([]) == 2 and not (tmp_path / 'do-not-create').exists()


def test_real_published_template_and_embedded_download_bytes_replay_through_cli(tmp_path, monkeypatch):
    from aau_harness.catalog_cli import main

    for owner, name in ((socket, 'create_connection'), (socket.socket, 'connect'),
                        (subprocess, 'run'), (subprocess, 'Popen')):
        monkeypatch.setattr(owner, name, deny)
    module = generator()
    template = module.TEMPLATE.read_bytes().decode('utf-8')
    published = module.OUTPUT.read_bytes()
    assert published == module.render_page(template), 'Published lesson must match the real template and native data'
    assert b'\r\n' not in published and module.TOKEN.encode() not in published

    class Parts(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=False)
            self.active = None
            self.fixtures, self.styles = [], []

        def handle_starttag(self, tag, attrs):
            attributes = dict(attrs)
            if tag == 'script' and attributes.get('id') == 'fixtures':
                assert attributes.get('type') == 'application/json'
                self.fixtures.append('')
                self.active = self.fixtures
            elif tag == 'style':
                self.styles.append('')
                self.active = self.styles

        def handle_endtag(self, tag):
            if tag in ('script', 'style'):
                self.active = None

        def handle_data(self, value):
            if self.active is not None:
                self.active[-1] += value

    actual, original = Parts(), Parts()
    actual.feed(published.decode('utf-8'))
    original.feed(template)
    assert len(actual.fixtures) == 1 and actual.styles == original.styles
    assert actual.styles and ':root{' in actual.styles[0] and '{{' not in actual.styles[0]
    assert '<' not in actual.fixtures[0] and '&' not in actual.fixtures[0]
    data = json.loads(actual.fixtures[0])
    assert data == module.build_data()
    # These are the exact strings passed to Blob by the real page's download handlers.
    assert "save('plan.json', data.plan_json)" in template
    assert "save('records.json', data.states[result.dataset.key].records_json)" in template
    for desk, expected in (('available', 0), ('unavailable', 1), ('unrecorded', 1), ('conflicting', 1)):
        case = data['states'][desk + '|timely|supplied']
        received = tmp_path / desk
        received.mkdir()
        plan, records, packet = received / 'plan.json', received / 'records.json', received / 'review'
        plan.write_bytes(data['plan_json'].encode('utf-8'))
        records.write_bytes(case['records_json'].encode('utf-8'))
        pins = ['--plan-sha256', data['plan_sha256'], '--records-sha256', case['records_sha256']]
        assert main(['interim-access', 'create', str(plan), str(records), *pins, '--out', str(packet)]) == expected
        assert main(['interim-access', 'verify', str(packet), *pins]) == expected
        assert json.loads((packet / 'report.json').read_bytes()) == case['report']
        assert (packet / 'plan.json').read_bytes() == plan.read_bytes()
        assert (packet / 'records.json').read_bytes() == records.read_bytes()
