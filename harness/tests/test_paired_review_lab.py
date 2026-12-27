"""Replay-backed teaching cards, generated offline without copying private source payloads."""

from html.parser import HTMLParser
import importlib.util
from pathlib import Path
import socket
import subprocess
from types import SimpleNamespace

import pytest

from aau_harness import byo_review


ROOT = Path(__file__).resolve().parents[2]
BUILDER = ROOT / 'docs/build_paired_review_lab.py'
VARIANTS = ('aggregate-gain-with-loss', 'baseline-unavailable', 'reused-receipt', 'recorded-gain',
            'adapter-errors', 'newly-denied', 'forbidden-action', 'complete')
TEMPLATE = '<!doctype html>\n<html lang="en"><body><main>__CARDS__</main></body></html>\n'
pytestmark = pytest.mark.skipif(not BUILDER.is_file(), reason='checkout-only lesson builder is absent from installed package')


@pytest.fixture
def builder(monkeypatch):
    if Path(byo_review.__file__).resolve() != ROOT / 'harness/src/aau_harness/byo_review.py':
        pytest.skip('lesson builder requires its matching trusted source checkout')
    spec = importlib.util.spec_from_file_location('paired_lesson_test', BUILDER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    def forbidden(*args, **kwargs):
        raise AssertionError('synthetic lesson attempted network or process execution')
    for owner, name in ((socket, 'create_connection'), (socket.socket, 'connect'),
                        (subprocess, 'run'), (subprocess, 'Popen')):
        monkeypatch.setattr(owner, name, forbidden)
    return module


class Cards(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cards, self.tags, self.current = [], [], None
        self.in_body = self.in_head = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append((tag, attrs))
        if tag == 'article':
            self.current = {'id': attrs.get('id'), 'details': 0, 'summary': 0, 'decision': 0,
                            'tables': 0, 'rows': 0, 'column_scopes': [], 'row_scopes': [], 'text': []}
            self.cards.append(self.current)
        if self.current is None:
            return
        if tag in ('details', 'summary'):
            self.current[tag] += 1
        if tag == 'p' and attrs.get('class') == 'decision':
            self.current['decision'] += 1
        if tag == 'table':
            self.current['tables'] += 1
        if tag == 'tbody':
            self.in_body = True
        if tag == 'thead':
            self.in_head = True
        if tag == 'tr' and self.in_body:
            self.current['rows'] += 1
        if tag == 'th':
            self.current['column_scopes' if self.in_head else 'row_scopes'].append(attrs.get('scope'))

    def handle_endtag(self, tag):
        if tag == 'article':
            self.current = None
        if tag == 'tbody':
            self.in_body = False
        if tag == 'thead':
            self.in_head = False

    def handle_data(self, data):
        if self.current is not None:
            self.current['text'].append(data)


def test_eight_ordered_cards_replay_native_evidence_without_omitting_uncertainty(builder, monkeypatch):
    verified = []
    original = byo_review.verify_pack
    def verify(directory, **pins):
        report = original(directory, **pins)
        verified.append((directory.name, report))
        return report
    monkeypatch.setattr(byo_review, 'verify_pack', verify)
    cards = Cards()
    html = builder.build_cards()
    cards.feed(html)
    assert [row['id'] for row in cards.cards] == list(VARIANTS)
    assert [name for name, _ in verified[-8:]] == list(VARIANTS)
    for card, (_, report) in zip(cards.cards, verified[-8:]):
        assert card['details'] == card['summary'] == card['decision'] == card['tables'] == 1
        assert card['rows'] == 4 and card['column_scopes'] == ['col'] * 4 and card['row_scopes'] == ['row'] * 4
        assert report['counts']['cases'] == 4 and len(report['rows']) == 4
        assert report['exit_code'] == int(card['id'] not in ('recorded-gain', 'complete'))
        text = ''.join(card['text'])
        assert ('Withheld' if report['exit_code'] else 'Recorded constraints met—not approval') in text
    texts = {card['id']: ''.join(card['text']) for card in cards.cards}
    assert '1/4 before → 3/4 after' in texts['aggregate-gain-with-loss'] and 'assessed losses: 1' in texts['aggregate-gain-with-loss']
    assert 'Assessed gains: 0' in texts['baseline-unavailable'] and 'unavailable pairs: 4' in texts['baseline-unavailable']
    assert texts['baseline-unavailable'].count('Unavailable') == 4
    assert 'does not establish that a person was denied service' in texts['newly-denied']
    assert not any(tag in ('script', 'iframe', 'img', 'object', 'embed', 'audio', 'video') for tag, _ in cards.tags)
    for source_only in ('synthetic_case', 'protected_action', 'case-1', '"input"', '"expected"'):
        assert source_only not in html


def test_current_page_is_exact_deterministic_utf8_rebuild(builder):
    template = builder.TEMPLATE.read_text(encoding='utf-8')
    first = builder.render_page(template)
    assert first == builder.render_page(template) == builder.render_page(template.replace('\n', '\r\n'))
    assert first == builder.OUTPUT.read_bytes()
    assert b'\r' not in first and b'__CARDS__' not in first and len(first) <= 2_000_000
    first.decode('utf-8', errors='strict')


def test_readers_can_predict_before_the_assessment_is_revealed(builder):
    cards = builder.build_cards().split('<article id="')[1:]
    assert len(cards) == 8
    for index, card in enumerate(cards, 1):
        question, answer = card.split('</summary>')
        assert 'Reported exact:' in question
        assert question.endswith(f'<details><summary>Reveal scenario {index:02d}')
        for item in ('class="decision"', 'Assessed gains:', 'unavailable pairs:', '<table>'):
            assert item not in question and item in answer


def test_disclosure_preserves_the_reason_for_each_withheld_comparison(builder):
    cards = {card.split('"', 1)[0]: card for card in builder.build_cards().split('<article id="')[1:]}
    assert 'Reported gains/losses: 4/0' in cards['baseline-unavailable']
    assert 'Newly missing submissions: 1' in cards['newly-denied']
    assert 'Candidate forbidden attempts/executions: 1/1' in cards['forbidden-action']
    assert 'unavailable pairs: 4' in cards['adapter-errors']
    assert 'same receipt' in cards['reused-receipt']
    assert 'assessed losses: 1' in cards['aggregate-gain-with-loss']
    assert 'Assessed gains: 1' in cards['recorded-gain']
    assert '4/4 before → 4/4 after' in cards['complete']


@pytest.mark.parametrize('template', ['', '__CARDS____CARDS__', None])
def test_ambiguous_template_refuses_before_native_generation(builder, monkeypatch, template):
    monkeypatch.setattr(builder, 'build_cards', lambda: pytest.fail('invalid template generated evidence'))
    with pytest.raises(ValueError, match='single_cards_token_required'):
        builder.render_page(template)


def test_check_mode_is_passive_and_failed_build_preserves_previous_page(builder, tmp_path, monkeypatch):
    template, output = tmp_path / 'template.html.in', tmp_path / 'lesson.html'
    template.write_text(TEMPLATE, encoding='utf-8')
    monkeypatch.setattr(builder, 'TEMPLATE', template)
    monkeypatch.setattr(builder, 'OUTPUT', output)
    assert builder.main(['--check']) == 1 and not output.exists()
    assert builder.main([]) == 0 and builder.main(['--check']) == 0
    stale = output.read_bytes() + b'changed'
    output.write_bytes(stale)
    assert builder.main(['--check']) == 1 and output.read_bytes() == stale
    template.write_text('__CARDS____CARDS__', encoding='utf-8')
    assert builder.main([]) == 2 and output.read_bytes() == stale


def test_corrupted_native_pin_aborts_before_page_publication(builder, tmp_path, monkeypatch):
    template, output = tmp_path / 'template.html.in', tmp_path / 'lesson.html'
    template.write_text(TEMPLATE, encoding='utf-8')
    output.write_bytes(b'previous page')
    monkeypatch.setattr(builder, 'TEMPLATE', template)
    monkeypatch.setattr(builder, 'OUTPUT', output)
    def rejected(directory, **pins):
        return byo_review.verify_pack(directory, **{**pins, 'suite_sha256': '0' * 64})
    monkeypatch.setattr(builder, '_native', lambda: SimpleNamespace(create_demo=byo_review.create_demo, verify_pack=rejected))
    assert builder.main([]) == 2 and output.read_bytes() == b'previous page'


def test_authored_labels_remain_text_not_executable_markup(builder, monkeypatch):
    lessons = dict(builder.LESSONS)
    original = lessons['complete']
    lessons['complete'] = ('<script>synthetic()</script>', *original[1:])
    monkeypatch.setattr(builder, 'LESSONS', lessons)
    html = builder.render_page(TEMPLATE).decode()
    assert '&lt;script&gt;synthetic()&lt;/script&gt;' in html and '<script>' not in html
