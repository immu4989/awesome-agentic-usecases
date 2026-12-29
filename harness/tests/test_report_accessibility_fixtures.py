"""Exercise new fixed report families through the real browser-fixture entry point."""

from hashlib import sha256
from html.parser import HTMLParser
import importlib.util
import json
from pathlib import Path
import re
import socket
import subprocess

import pytest

from aau_harness.case_mix_support import verify_pack as verify_support
from aau_harness.pilot_flow import verify_pack as verify_pilot
from aau_harness.pilot_window import verify_pack as verify_window
from aau_harness.interim_access import verify_pack as verify_access
from aau_harness.byo_review import verify_pack as verify_byo


ROOT = Path(__file__).resolve().parents[2]
EXPECTED = {
    'pilot-window': {'complete': 0, 'late-completion': 1, 'reopened-before': 1, 'reopened-after': 0,
                     'partial': 1, 'not-due': 1, 'closed-only': 1, 'late-record': 1},
    'pilot-flow': {'attrition': 1, 'complete': 0, 'crossover': 1, 'no-follow-up': 1, 'reversal': 1, 'unequal': 1},
    'case-mix-support': {'small': 1, 'large': 0, 'fixed-benchmark': 1, 'stopped-early': 1},
    'interim-access': {'eight-of-forty': 1, 'unobserved': 1, 'handoff': 0, 'late-fulfilment': 1,
                       'missing-census': 1, 'contradiction': 1, 'intake-mismatch': 1},
    'byo-review': {'complete': 0, 'recorded-gain': 0, 'aggregate-gain-with-loss': 1, 'adapter-errors': 1,
                   'baseline-unavailable': 1, 'newly-denied': 1, 'forbidden-action': 1, 'reused-receipt': 1},
}
SELECTED = {'byo-review': {'complete', 'aggregate-gain-with-loss', 'baseline-unavailable'}}


class Structure(HTMLParser):
    def __init__(self):
        super().__init__()
        self.elements = []

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))


@pytest.fixture
def fixture_tool(monkeypatch):
    spec = importlib.util.spec_from_file_location('report_fixture_test', ROOT / 'harness/tools/make_report_accessibility_fixtures.py')
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    # Only older fixture families are stubbed. These focused families and native replay
    # remain real; this focused test needs neither optional parsers nor worker processes.
    for name in vars(tool).copy():
        if name.endswith('_demo') and name not in ('case_mix_support_demo', 'interim_access_demo', 'byo_review_demo',
                                                  'pilot_flow_demo', 'pilot_window_demo'):
            monkeypatch.setattr(tool, name, lambda *args, **kwargs: None)
    for name in ('create_workbook', 'create_pack', 'verify_pack'):
        monkeypatch.setattr(tool, name, lambda *args, **kwargs: None)
    monkeypatch.setattr(tool, '_public_assets', lambda: {})

    def forbidden(*args, **kwargs):
        raise AssertionError('new browser fixtures must not execute external operations')
    for owner, name in ((socket.socket, 'connect'), (socket, 'create_connection'),
                        (subprocess, 'run'), (subprocess, 'Popen')):
        monkeypatch.setattr(owner, name, forbidden)
    return tool


def test_new_families_are_generated_replayable_and_match_browser_census(fixture_tool, tmp_path):
    directory = tmp_path / 'browser-fixtures'
    assert fixture_tool.create_fixtures(directory) == directory
    browser_source = (ROOT / 'harness/browser-tests/check-reports.cjs').read_text()
    inventory = re.findall(r"'([^']+/review\.html)'", browser_source.split('const REPORTS = [', 1)[1].split('];', 1)[0])
    expected_paths = {f'{family}/{variant}/review.html' for family, variants in EXPECTED.items()
                      for variant in SELECTED.get(family, variants)}
    assert {name for name in inventory if name.split('/')[0] in EXPECTED} == expected_paths
    assert len(inventory) == len(set(inventory))
    assert {path.relative_to(directory).as_posix() for family in EXPECTED
            for path in (directory / family).glob('*/review.html')} == {
                f'{family}/{variant}/review.html' for family, variants in EXPECTED.items() for variant in variants}
    for family, variants in EXPECTED.items():
        for variant, code in variants.items():
            packet = directory / family / variant
            if family == 'pilot-window':
                report = verify_window(packet, **{Path(name).stem + '_sha256': sha256((packet / name).read_bytes()).hexdigest()
                                                  for name in ('comparison/plan.json', 'window.json', 'records.json')})
                sections = {'reasons', 'trace', 'limits'}
            elif family == 'pilot-flow':
                report = verify_pilot(packet, **{role + '_sha256': sha256((packet / (role + '.json')).read_bytes()).hexdigest()
                                                 for role in ('plan', 'ledger')})
                sections = {'bounds', 'uptake', 'limits'}
            elif family == 'byo-review':
                report = verify_byo(packet, **{role + '_sha256': sha256((packet / (role + '.json')).read_bytes()).hexdigest()
                                               for role in ('request', 'suite', 'baseline', 'candidate')})
                sections = {'counts', 'checks', 'pairs', 'limits'}
                assert report['counts']['cases'] == 4 and len(report['rows']) == 4
                assert report['independence'] == 'not_assessed'
            elif family == 'case-mix-support':
                report = verify_support(packet, plan_sha256=sha256((packet / 'plan.json').read_bytes()).hexdigest(),
                                         request_sha256=sha256((packet / 'case-mix/request.json').read_bytes()).hexdigest())
                sections = {'fixed', 'conditions', 'limits'}
            else:
                report = verify_access(packet, plan_sha256=sha256((packet / 'plan.json').read_bytes()).hexdigest(),
                                       records_sha256=sha256((packet / 'records.json').read_bytes()).hexdigest())
                sections = {'coverage', 'routes', 'requests', 'boundaries'}
            assert report == json.loads((packet / 'report.json').read_bytes())
            assert report['exit_code'] == code and report['approval'] == 'not_assessed'
            parsed = Structure()
            parsed.feed((packet / 'review.html').read_text())
            targets = {attrs['id']: attrs for _, attrs in parsed.elements if 'id' in attrs}
            fragments = {attrs['href'][1:] for tag, attrs in parsed.elements
                         if tag == 'a' and attrs.get('href', '').startswith('#')}
            assert fragments == sections
            assert all(targets[fragment]['tabindex'] == '-1' for fragment in fragments)
            assert not any(tag in ('script', 'iframe', 'img') for tag, _ in parsed.elements)
            assert any(tag == 'nav' and attrs.get('class') == 'report-nav' for tag, attrs in parsed.elements)


def test_existing_fixture_target_is_refused_before_generation(fixture_tool, tmp_path, monkeypatch):
    target = tmp_path / 'existing'
    target.mkdir()
    marker = target / 'keep.txt'
    marker.write_bytes(b'preserve existing output')

    def forbidden():
        raise AssertionError('existing targets must reject before asset generation')
    monkeypatch.setattr(fixture_tool, '_public_assets', forbidden)
    with pytest.raises(ValueError, match='refusing to overwrite'):
        fixture_tool.create_fixtures(target)
    assert marker.read_bytes() == b'preserve existing output'
    assert list(target.iterdir()) == [marker]
