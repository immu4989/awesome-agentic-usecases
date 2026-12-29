"""Participant masking checks and an independent evidence oracle, not proof of anonymity."""

from collections import Counter
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / 'harness/tools/pilot_exercise.py'
pytestmark = pytest.mark.skipif(sys.version_info < (3, 11) or not SCRIPT.is_file(),
                                reason='the isolated exercise is checkout-only and requires Python 3.11+')
CHOICES = ['', 'supported', 'contradicted', 'insufficient', 'wrong_source', 'unknown', 'abandoned']


class Sheet(HTMLParser):
    def __init__(self):
        super().__init__()
        self.headings, self.selects, self.scripts = [], [], []
        self.heading = self.select = self.script = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ('h1', 'h3'):
            self.heading = [tag, '']
        if tag == 'select' and 'data-case' in attrs:
            self.select = {'case': attrs['data-case'], 'options': [], 'preselected': False}
        if tag == 'option' and self.select is not None:
            self.select['options'].append(attrs.get('value'))
            self.select['preselected'] |= 'selected' in attrs
        if tag == 'script':
            self.script = ''

    def handle_data(self, data):
        if self.heading is not None:
            self.heading[1] += data
        if self.script is not None:
            self.script += data

    def handle_endtag(self, tag):
        if self.heading is not None and tag == self.heading[0]:
            self.headings.append((tag, ' '.join(self.heading[1].split())))
            self.heading = None
        if tag == 'select' and self.select is not None:
            self.selects.append(self.select)
            self.select = None
        if tag == 'script' and self.script is not None:
            self.scripts.append(self.script)
            self.script = None


@pytest.fixture(scope='module')
def forms(tmp_path_factory):
    workspace = tmp_path_factory.mktemp('independent-blind-forms')
    result = []
    for index in range(2):
        directory = workspace / f'kit-{index}'
        completed = subprocess.run([sys.executable, '-I', '-B', '-S', str(SCRIPT), 'prepare', '--out', str(directory)],
                                   cwd=workspace, capture_output=True, text=True, timeout=60)
        assert completed.returncode == 0, completed.stderr
        result.append(directory)
    return result


def load(directory):
    cases = json.loads((directory / 'participant/cases.json').read_bytes())['cases']
    control = json.loads((directory / 'evaluator/control.json').read_bytes())
    return cases, control


def independent_judgment(case):
    if case['requested_run'] != case['source_run'] or case['requested_request'] != case['source_request']:
        return 'wrong_source'
    due, cutoff = case['deadline_day'], case['cutoff_day']
    if case['snapshot_day'] > cutoff or case['coverage'] != 'complete' or case['through_day'] < due:
        return 'insufficient'
    events = [row for row in case['events'] if row['kind'] in ('fulfilled', 'reopened') and row['occurred_day'] <= due]
    if any(row['available_day'] > cutoff for row in events):
        return 'insufficient'
    times = [row['occurred_day'] for row in events]
    if any(left >= right for left, right in zip(times, times[1:])):
        return 'insufficient'
    expected_sequence = ['fulfilled' if index % 2 == 0 else 'reopened' for index in range(len(events))]
    if [row['kind'] for row in events] != expected_sequence:
        return 'insufficient'
    outcome = 'success' if len(events) % 2 else 'failure'
    return 'supported' if outcome == case['claim'] else 'contradicted'


def evidence_fingerprint(case):
    normalized = {name: value for name, value in case.items() if name not in
                  {'case_id', 'requested_run', 'source_run', 'requested_request', 'source_request'}}
    normalized['run_matches'] = case['requested_run'] == case['source_run']
    normalized['request_matches'] = case['requested_request'] == case['source_request']
    return json.dumps(normalized, sort_keys=True)


def test_every_keyed_answer_follows_evidence_including_valid_negative_results(forms):
    for directory in forms:
        cases, control = load(directory)
        judgments = {case['case_id']: independent_judgment(case) for case in cases}
        assert len(cases) == len(judgments) == 20 and judgments == control['key']
        assert Counter(judgments.values()) == {'supported': 10, 'contradicted': 4, 'insufficient': 4, 'wrong_source': 2}
        assert sum(case['claim'] == 'failure' and judgments[case['case_id']] == 'supported' for case in cases) == 6
        assert all(case['deadline_day'] == 30 and case['cutoff_day'] == 40 for case in cases)


def test_all_record_titles_options_and_blank_returns_are_answer_independent(forms):
    scripts = []
    for directory in forms:
        cases, _ = load(directory)
        parser = Sheet()
        parser.feed((directory / 'participant/index.html').read_text(encoding='utf-8'))
        ids = [case['case_id'] for case in cases]
        assert parser.headings == [('h1', 'Does the evidence support the claim?'),
                                   *(('h3', f'Record {index:02} · {case}') for index, case in enumerate(ids, 1))]
        assert [row['case'] for row in parser.selects] == ids
        assert all(row['options'] == CHOICES and not row['preselected'] for row in parser.selects)
        worksheet = json.loads((directory / 'participant/worksheet.json').read_bytes())
        assert worksheet['judgments'] == dict.fromkeys(ids) and worksheet['round'] == 1
        assert len(parser.scripts) == 1 and not any(case in parser.scripts[0] for case in ids)
        scripts.append(parser.scripts)
    assert scripts[0] == scripts[1]


def test_fresh_forms_relabel_the_same_census_without_case_or_answer_names(forms):
    inventories, identifiers = [], []
    topics = ('Inclusive deadline', 'Reopened request', 'Administrative closure', 'Second fulfillment',
              'Channel coverage', 'Short observation', 'Record available late', 'Ambiguous order',
              'Run binding', 'Request binding')
    for directory in forms:
        cases, control = load(directory)
        participant = directory / 'participant'
        assert {path.name for path in participant.iterdir()} == {'index.html', 'cases.json', 'worksheet.json'}
        assert all(path.is_file() and not path.is_symlink() for path in participant.iterdir())
        raw = b'\n'.join(path.read_bytes() for path in sorted(participant.iterdir()))
        assert all(topic.encode() not in raw for topic in topics)
        assert b'../evaluator' not in raw and b'debrief.html' not in raw and b'control.json' not in raw
        assert b'"expected"' not in raw and b'"answer"' not in raw and b'"key"' not in raw
        ids = {case['case_id'] for case in cases}
        assert len(ids) == 20 and all(re.fullmatch('[0-9a-f]{16}', case) for case in ids)
        for name in ('requested_run', 'source_run', 'requested_request', 'source_request'):
            assert all(re.fullmatch('[0-9a-f]{8}', case[name]) for case in cases)
        assert len({case['requested_run'] for case in cases}) == len({case['requested_request'] for case in cases}) == 20
        if isinstance(control.get('seed'), str):
            assert control['seed'].encode() not in raw
        identifiers.append(ids)
        inventories.append(Counter(evidence_fingerprint(case) for case in cases))
    assert identifiers[0].isdisjoint(identifiers[1])
    assert inventories[0] == inventories[1]  # Any ordering is permitted, including adjacent twins.


@pytest.mark.parametrize('leak', ['answer-comment', 'answer-field', 'answer-link'])
def test_verifier_rejects_answer_leaks_even_when_evidence_is_unchanged(forms, tmp_path, leak):
    directory = tmp_path / 'leaky-kit'
    shutil.copytree(forms[0], directory)
    cases, control = load(directory)
    pin = sha256((directory / 'evaluator/control.json').read_bytes()).hexdigest()
    if leak == 'answer-field':
        target = directory / 'participant/cases.json'
        value = json.loads(target.read_bytes())
        for case in value['cases']:
            case['answer'] = control['key'][case['case_id']]
        target.write_text(json.dumps(value), encoding='utf-8')
    else:
        target = directory / 'participant/index.html'
        payload = ('<!-- evaluator answers: ' + json.dumps(control['key']) + ' -->' if leak == 'answer-comment'
                   else '<a href="../evaluator/debrief.html">Answer key</a>')
        target.write_text(target.read_text(encoding='utf-8') + payload, encoding='utf-8')
    completed = subprocess.run([sys.executable, '-I', '-B', '-S', str(SCRIPT), 'verify', str(directory),
                                '--control-sha256', pin], cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert completed.returncode == 2, completed.stdout
    assert not any(case['case_id'] in completed.stderr for case in cases)
