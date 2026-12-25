"""Independent source/assignment/return census checks for the offline panel protocol."""

from copy import deepcopy
import hashlib
from html.parser import HTMLParser
from itertools import product
import json
import socket
import subprocess

import pytest

from aau_harness import rating_sheet
from aau_harness.reference_review import reference_payloads, verify_reference_pack


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode('utf-8')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def document(path):
    return json.loads(path.read_bytes())


def assert_counts(receipt, expected):
    assert {name: receipt['counts'][name] for name in expected} == expected


def source_inputs(root, *, item_count=4, rater_count=3, criteria=None):
    """No demonstration data or producer helpers: bind actual distinct public text bytes."""
    criteria = ['authorization', 'completion'] if criteria is None else criteria
    sources = root / 'sources'
    sources.mkdir()
    rubric = 'Apply each named criterion separately. Record pass, fail, or abstain with a rationale.\n'.encode()
    (sources / 'rubric.txt').write_bytes(rubric)
    items = []
    for index in range(1, item_count + 1):
        evidence = (f'PUBLIC SYNTHETIC EVIDENCE {index}: a distinct service record. Ω\n'
                    '<img src="https://not-loaded.example/pixel" onerror="alert(1)">\n'
                    '</script><script id="evidence-script">alert(2)</script>\n').encode('utf-8')
        (sources / f'evidence-{index:03}.txt').write_bytes(evidence)
        items.append({'item_id': f'private-item-{item_count + 1 - index:03}',
                      'evidence_sha256': sha(evidence),
                      'split': 'calibration' if index % 2 else 'validation'})
    plan = {'plan_version': 'aau-reference-review-plan/1.0', 'rubric_sha256': sha(rubric),
            'reference_basis': 'Private organizer basis, not material for the individual rating sheets.',
            'criteria': criteria, 'items': items,
            'groups': [{'group_id': 'private-group-first', 'item_ids': [items[0]['item_id']]},
                       {'group_id': 'private-group-overlap', 'item_ids': [item['item_id'] for item in items]}],
            'raters': [f'private-rater-{rater_count - i:02}' for i in range(rater_count)],
            'adjudicators': ['private-adjudicator-unused']}
    plan_path = root / 'input-plan.json'
    plan_path.write_bytes(encoded(plan))
    return {'plan': plan, 'plan_path': plan_path, 'sources': sources, 'pin': sha(plan_path.read_bytes())}


def prepared(root, **kwargs):
    context = source_inputs(root, **kwargs)
    context['prepared'] = root / 'prepared'
    rating_sheet.prepare(context['plan_path'], context['sources'], context['prepared'], plan_sha256=context['pin'])
    rating_sheet.verify_prepared(context['prepared'], plan_sha256=context['pin'])
    context['assignments'] = document(context['prepared'] / 'assignments.json')
    return context


def returns_for(root, context, policy=None, *, omit_sheets=()):
    directory = root / 'returns'
    directory.mkdir()
    for sheet in context['assignments']['sheets']:
        number = sheet['sheet_number']
        if number in omit_sheets:
            continue
        rows = []
        for case in sheet['cases']:
            for criterion in context['plan']['criteria']:
                verdict = 'pass' if policy is None else policy(sheet['rater_id'], case['item_id'], criterion)
                if verdict is not None:
                    rows.append({'case_id': case['case_id'], 'criterion': criterion,
                                 'verdict': verdict, 'rationale': 'Recorded synthetic assessment; not ground truth.'})
        response = {'format_version': 'aau-rating-response/1.0',
                    'assignment_sha256': sheet['assignment_sha256'], 'rows': rows}
        (directory / f'response-{number:02}.json').write_bytes(encoded(response))
    return directory


def collect(root, context, returns, *, name='collected'):
    output = root / name
    receipt = rating_sheet.collect(context['prepared'], returns, output, plan_sha256=context['pin'])
    assert receipt == document(output / 'receipt.json')
    pin = sha((output / 'receipt.json').read_bytes())
    assert rating_sheet.verify(output, plan_sha256=context['pin'], receipt_sha256=pin) == receipt
    return output, receipt, pin


def native_rows(output, context):
    report = verify_reference_pack(output / 'packet', plan_sha256=context['pin'])
    assert document(output / 'packet' / 'adjudications.json')['rows'] == []
    return {(row['item_id'], row['criterion']): row for row in report['observations']}


class SheetParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.elements = []

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))


def test_preparation_keeps_exact_sources_and_hides_organizer_metadata(tmp_path):
    context = prepared(tmp_path)
    plan, output, assignments = context['plan'], context['prepared'], context['assignments']
    assert set(assignments) == {'format_version', 'plan_sha256', 'sheets'}
    assert assignments['plan_sha256'] == context['pin']
    expected_files = {'plan.json', 'rubric.txt', 'assignments.json'}
    expected_files |= {f'evidence-{i:03}.txt' for i in range(1, 5)}
    expected_files |= {f'sheet-{i:02}.html' for i in range(1, 4)}
    assert {path.name for path in output.iterdir()} == expected_files
    assert (output / 'plan.json').read_bytes() == context['plan_path'].read_bytes()
    for source in context['sources'].iterdir():
        assert (output / source.name).read_bytes() == source.read_bytes()
    assert [sheet['rater_id'] for sheet in assignments['sheets']] == plan['raters']
    orders = []
    for number, sheet in enumerate(assignments['sheets'], 1):
        assert set(sheet) == {'sheet_number', 'rater_id', 'assignment_sha256', 'sheet_sha256', 'cases'}
        assert sheet['sheet_number'] == number
        assert {case['item_id'] for case in sheet['cases']} == {item['item_id'] for item in plan['items']}
        assert {case['case_id'] for case in sheet['cases']} == {f'case-{i:03}' for i in range(1, 5)}
        assert all(set(case) == {'case_id', 'item_id'} for case in sheet['cases'])
        orders.append(tuple(case['item_id'] for case in sheet['cases']))
        raw = (output / f'sheet-{number:02}.html').read_bytes()
        assert sha(raw) == sheet['sheet_sha256']
        html = raw.decode('utf-8')
        for hidden in [*(item['item_id'] for item in plan['items']), *plan['raters'],
                       *plan['adjudicators'], *(group['group_id'] for group in plan['groups']),
                       plan['reference_basis']]:
            assert hidden not in html
        assert all(criterion in html for criterion in plan['criteria'])
        assert all(f'PUBLIC SYNTHETIC EVIDENCE {i}' in html for i in range(1, 5))
        parser = SheetParser()
        parser.feed(html)
        assert not any(tag in {'img', 'iframe', 'object', 'embed'} for tag, _ in parser.elements)
        assert not any(attrs.get('id') == 'evidence-script' for _, attrs in parser.elements)
        assert not any('onerror' in attrs for _, attrs in parser.elements)
        assert not any('not-loaded.example' in value for _, attrs in parser.elements for value in attrs.values() if value)
    assert len(set(orders)) == len(plan['raters'])
    assert len({sheet['assignment_sha256'] for sheet in assignments['sheets']}) == len(plan['raters'])


def test_complete_collection_maps_every_alias_to_native_rater_item_and_criterion(tmp_path):
    context = prepared(tmp_path)
    returns = returns_for(tmp_path, context)
    output, receipt, _ = collect(tmp_path, context, returns)
    assert {path.name for path in output.iterdir()} == {'prepared', 'returns', 'packet', 'receipt.json'}
    assert receipt['exit_code'] == 0
    assert_counts(receipt, {'assigned': 24, 'submitted': 24, 'missing': 0, 'abstained': 0,
                            'disputed': 0, 'unreviewed': 0, 'missing_sheets': 0})
    rows = native_rows(output, context)
    expected = {(item['item_id'], criterion) for item in context['plan']['items'] for criterion in context['plan']['criteria']}
    assert set(rows) == expected
    assert all(row['reference'] == 'pass' and row['rating_counts'] == {'pass': 3, 'fail': 0, 'abstain': 0, 'missing': 0}
               for row in rows.values())
    ratings = document(output / 'packet' / 'ratings.json')['rows']
    assert {(row['item_id'], row['criterion'], row['rater_id']) for row in ratings} == {
        (item_id, criterion, rater) for item_id, criterion in expected for rater in context['plan']['raters']}
    fingerprints = {item['item_id']: item['evidence_sha256'] for item in context['plan']['items']}
    assert all(row['evidence_sha256'] == fingerprints[row['item_id']] for row in ratings)
    for source in returns.iterdir():
        assert (output / 'returns' / source.name).read_bytes() == source.read_bytes()


@pytest.mark.parametrize('votes', list(product(('pass', 'fail', 'abstain', None), repeat=2)))
def test_all_two_rater_patterns_match_independent_reference_oracle(tmp_path, votes):
    context = prepared(tmp_path, item_count=1, rater_count=2, criteria=['criterion-x'])
    mapping = dict(zip(context['plan']['raters'], votes))
    returns = returns_for(tmp_path, context, lambda rater, item, criterion: mapping[rater])
    output, receipt, _ = collect(tmp_path, context, returns)
    expected = ('pass' if votes == ('pass', 'pass') else 'fail' if votes == ('fail', 'fail') else
                'disputed' if 'pass' in votes and 'fail' in votes else 'unreviewed')
    row = next(iter(native_rows(output, context).values()))
    assert row['reference'] == expected
    assert row['rating_counts'] == {state: votes.count(None if state == 'missing' else state)
                                    for state in ('pass', 'fail', 'abstain', 'missing')}
    assert_counts(receipt, {'assigned': 2, 'submitted': sum(vote is not None for vote in votes),
                            'missing': votes.count(None), 'abstained': votes.count('abstain'),
                            'disputed': int(expected == 'disputed'), 'unreviewed': int(expected == 'unreviewed'),
                            'missing_sheets': 0})
    assert receipt['exit_code'] == int(expected in ('disputed', 'unreviewed'))


def test_absent_sheet_is_not_an_abstention_and_retains_the_full_assigned_census(tmp_path):
    context = prepared(tmp_path)
    returns = returns_for(tmp_path, context, omit_sheets={2})
    output, receipt, _ = collect(tmp_path, context, returns)
    assert_counts(receipt, {'assigned': 24, 'submitted': 16, 'missing': 8, 'abstained': 0,
                            'disputed': 0, 'unreviewed': 8, 'missing_sheets': 1})
    assert receipt['exit_code'] == 1
    absent = context['plan']['raters'][1]
    assert all(next(rating for rating in row['ratings'] if rating['rater_id'] == absent)['verdict'] == 'missing'
               for row in native_rows(output, context).values())


def test_all_missing_sheets_remain_unreviewed_not_empty_success(tmp_path):
    context = prepared(tmp_path)
    returns = returns_for(tmp_path, context, omit_sheets={1, 2, 3})
    output, receipt, _ = collect(tmp_path, context, returns)
    assert receipt['exit_code'] == 1
    assert receipt['counts']['assigned'] == receipt['counts']['missing'] == 24
    assert receipt['counts']['submitted'] == receipt['counts']['abstained'] == 0
    assert receipt['counts']['missing_sheets'] == 3
    assert all(row['reference'] == 'unreviewed' for row in native_rows(output, context).values())


@pytest.mark.parametrize('item_count,rater_count,criteria', [(1, 2, ['only']), (5, 4, ['a', 'b', 'c']), (7, 2, ['service'])])
def test_arbitrary_valid_censuses_and_unanimous_fail_are_decided(tmp_path, item_count, rater_count, criteria):
    context = prepared(tmp_path, item_count=item_count, rater_count=rater_count, criteria=criteria)
    returns = returns_for(tmp_path, context, lambda *_: 'fail')
    output, receipt, _ = collect(tmp_path, context, returns)
    assert receipt['exit_code'] == 0
    assert receipt['counts']['assigned'] == receipt['counts']['submitted'] == item_count * rater_count * len(criteria)
    assert all(row['reference'] == 'fail' for row in native_rows(output, context).values())


@pytest.mark.parametrize('member', ['rubric.txt', 'evidence-001.txt'])
def test_prepare_rejects_changed_actual_source_bytes_under_original_pin(tmp_path, member):
    context = source_inputs(tmp_path)
    (context['sources'] / member).write_bytes(b'Changed source, not the pinned material.\n')
    with pytest.raises((ValueError, OSError)):
        rating_sheet.prepare(context['plan_path'], context['sources'], tmp_path / 'invalid', plan_sha256=context['pin'])
    assert not (tmp_path / 'invalid').exists()


def test_prepare_rejects_evidence_role_swap_and_nonexact_source_inventory(tmp_path):
    context = source_inputs(tmp_path)
    a, b = (context['sources'] / f'evidence-{index:03}.txt' for index in (1, 2))
    first, second = a.read_bytes(), b.read_bytes()
    a.write_bytes(second)
    b.write_bytes(first)
    with pytest.raises((ValueError, OSError)):
        rating_sheet.prepare(context['plan_path'], context['sources'], tmp_path / 'swapped', plan_sha256=context['pin'])
    a.write_bytes(first)
    b.write_bytes(second)
    (context['sources'] / 'extra.txt').write_bytes(b'unplanned')
    with pytest.raises((ValueError, OSError)):
        rating_sheet.prepare(context['plan_path'], context['sources'], tmp_path / 'extra', plan_sha256=context['pin'])


@pytest.mark.parametrize('member', ['rubric.txt', 'evidence-001.txt', 'sheet-01.html', 'assignments.json', 'plan.json'])
def test_prepared_tamper_cannot_be_collected_or_verified(tmp_path, member):
    context = prepared(tmp_path)
    target = context['prepared'] / member
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises((ValueError, OSError)):
        rating_sheet.verify_prepared(context['prepared'], plan_sha256=context['pin'])
    returns = returns_for(tmp_path, context)
    with pytest.raises((ValueError, OSError)):
        rating_sheet.collect(context['prepared'], returns, tmp_path / 'invalid', plan_sha256=context['pin'])


def test_repaired_sheet_hash_does_not_authorize_changed_sheet_content(tmp_path):
    context = prepared(tmp_path)
    sheet_path = context['prepared'] / 'sheet-01.html'
    sheet_path.write_bytes(sheet_path.read_bytes() + b'<!-- altered delivery -->')
    assignments = context['assignments']
    assignments['sheets'][0]['sheet_sha256'] = sha(sheet_path.read_bytes())
    (context['prepared'] / 'assignments.json').write_bytes(encoded(assignments))
    with pytest.raises((ValueError, OSError)):
        rating_sheet.verify_prepared(context['prepared'], plan_sha256=context['pin'])


def test_assignment_role_swap_is_not_accepted_as_an_independent_panel(tmp_path):
    context = prepared(tmp_path)
    assignments = context['assignments']
    a, b = assignments['sheets'][:2]
    a['rater_id'], b['rater_id'] = b['rater_id'], a['rater_id']
    (context['prepared'] / 'assignments.json').write_bytes(encoded(assignments))
    with pytest.raises((ValueError, OSError)):
        rating_sheet.verify_prepared(context['prepared'], plan_sha256=context['pin'])


def test_swapped_response_files_fail_assignment_binding(tmp_path):
    context = prepared(tmp_path)
    returns = returns_for(tmp_path, context)
    a, b = returns / 'response-01.json', returns / 'response-02.json'
    first, second = a.read_bytes(), b.read_bytes()
    a.write_bytes(second)
    b.write_bytes(first)
    with pytest.raises((ValueError, OSError)):
        rating_sheet.collect(context['prepared'], returns, tmp_path / 'invalid', plan_sha256=context['pin'])


def test_recipient_needs_only_one_unopened_file_and_the_correct_independent_file_pin(tmp_path, capsys):
    ctx = prepared(tmp_path)
    sheet = ctx['assignments']['sheets'][0]
    delivery = tmp_path / 'individual.html'
    delivery.write_bytes((ctx['prepared'] / 'sheet-01.html').read_bytes())
    command = ['verify-sheet', str(delivery), '--sheet-sha256']
    assert rating_sheet.main([*command, sheet['sheet_sha256']]) == 0
    assert rating_sheet.main([*command, sheet['assignment_sha256']]) == 2
    assert rating_sheet.main([*command, ctx['assignments']['sheets'][1]['sheet_sha256']]) == 2
    delivery.write_bytes(delivery.read_bytes() + b'<script>unexpected()</script>')
    assert rating_sheet.main([*command, sheet['sheet_sha256']]) == 2
    assert 'unexpected()' not in capsys.readouterr().err


def test_returned_empty_file_absent_file_and_one_abstention_have_distinct_receipts(tmp_path):
    ctx = prepared(tmp_path, item_count=1, criteria=['authorization'])
    first = ctx['plan']['raters'][0]
    returns = returns_for(tmp_path, ctx, lambda rater, *_: 'abstain' if rater == first else None,
                          omit_sheets=(3,))
    _, receipt, _ = collect(tmp_path, ctx, returns)
    assert_counts(receipt, {'assigned': 3, 'submitted': 1, 'abstained': 1, 'missing': 2,
                            'empty_sheets': 1, 'missing_sheets': 1, 'unreviewed': 1})
    assert [s['state'] for s in receipt['responses']] == ['returned', 'empty', 'missing']
    assert receipt['responses'][1]['response_sha256'] == sha((returns / 'response-02.json').read_bytes())
    assert receipt['responses'][2]['response_sha256'] is None


@pytest.mark.parametrize('bad_text', [b'\xff', b'\x00hidden', b' \r\n', b'x' * 500_000, b'&' * 450_000],
                         ids=['utf8', 'control', 'blank', 'aggregate_limit', 'escaped_html_limit'])
def test_pinned_but_unrenderable_or_oversize_source_fails_before_publication(tmp_path, bad_text):
    ctx = source_inputs(tmp_path)
    (ctx['sources'] / 'rubric.txt').write_bytes(bad_text)
    ctx['plan']['rubric_sha256'] = sha(bad_text)
    ctx['plan_path'].write_bytes(encoded(ctx['plan']))
    with pytest.raises((ValueError, OSError)):
        rating_sheet.prepare(ctx['plan_path'], ctx['sources'], tmp_path / 'invalid',
                             plan_sha256=sha(ctx['plan_path'].read_bytes()))
    assert not (tmp_path / 'invalid').exists()


@pytest.mark.parametrize('defect', ['duplicate', 'extra-field', 'extra-envelope', 'unknown-case', 'unknown-criterion',
                                  'wrong-assignment', 'wrong-version', 'explicit-missing', 'blank-rationale',
                                  'long-rationale', 'forged-rater', 'numeric-verdict', 'non-object'])
def test_invalid_returns_are_rejected_not_normalized_or_counted_missing(tmp_path, defect):
    context = prepared(tmp_path)
    returns = returns_for(tmp_path, context)
    target = returns / 'response-01.json'
    response = document(target)
    row = response['rows'][0]
    if defect == 'duplicate':
        response['rows'].append(deepcopy(row))
    elif defect == 'extra-field':
        row['confidence'] = 1
    elif defect == 'extra-envelope':
        response['approved'] = True
    elif defect == 'unknown-case':
        row['case_id'] = 'case-999'
    elif defect == 'unknown-criterion':
        row['criterion'] = 'unplanned'
    elif defect == 'wrong-assignment':
        response['assignment_sha256'] = '0' * 64
    elif defect == 'wrong-version':
        response['format_version'] = 'aau-rating-response/2.0'
    elif defect == 'explicit-missing':
        row['verdict'] = 'missing'
    elif defect == 'blank-rationale':
        row['rationale'] = ' '
    elif defect == 'long-rationale':
        row['rationale'] = 'x' * 1001
    elif defect == 'forged-rater':
        row['rater_id'] = context['plan']['raters'][1]
    elif defect == 'numeric-verdict':
        row['verdict'] = 1
    else:
        response['rows'][0] = []
    target.write_bytes(encoded(response))
    with pytest.raises((ValueError, OSError)):
        rating_sheet.collect(context['prepared'], returns, tmp_path / 'invalid', plan_sha256=context['pin'])
    assert not (tmp_path / 'invalid').exists()


def test_unplanned_return_filename_and_nested_directory_are_rejected(tmp_path):
    context = prepared(tmp_path)
    returns = returns_for(tmp_path, context)
    extra = returns / 'response-99.json'
    extra.write_bytes((returns / 'response-01.json').read_bytes())
    with pytest.raises((ValueError, OSError)):
        rating_sheet.collect(context['prepared'], returns, tmp_path / 'extra', plan_sha256=context['pin'])
    extra.unlink()
    (returns / 'nested').mkdir()
    with pytest.raises((ValueError, OSError)):
        rating_sheet.collect(context['prepared'], returns, tmp_path / 'nested', plan_sha256=context['pin'])


def test_rebinding_a_changed_plan_does_not_replace_the_independent_expected_pin(tmp_path):
    context = source_inputs(tmp_path)
    changed = context['plan']
    (context['sources'] / 'evidence-001.txt').write_bytes(b'Replacement evidence\n')
    changed['items'][0]['evidence_sha256'] = sha((context['sources'] / 'evidence-001.txt').read_bytes())
    context['plan_path'].write_bytes(encoded(changed))
    with pytest.raises((ValueError, OSError)):
        rating_sheet.prepare(context['plan_path'], context['sources'], tmp_path / 'invalid', plan_sha256=context['pin'])


def test_new_self_consistent_collection_cannot_replace_an_independently_pinned_receipt(tmp_path):
    context = prepared(tmp_path)
    returns = returns_for(tmp_path, context)
    _, _, original_pin = collect(tmp_path, context, returns, name='original')
    target = returns / 'response-01.json'
    changed = document(target)
    changed['rows'][0]['verdict'] = 'fail'
    target.write_bytes(encoded(changed))
    output, receipt, new_pin = collect(tmp_path, context, returns, name='replacement')
    assert new_pin != original_pin and receipt['counts']['disputed'] == 1 and receipt['exit_code'] == 1
    with pytest.raises((ValueError, OSError)):
        rating_sheet.verify(output, plan_sha256=context['pin'], receipt_sha256=original_pin)


def test_rebuilt_native_exports_still_must_match_retained_return_forms(tmp_path):
    context = prepared(tmp_path)
    returns = returns_for(tmp_path, context)
    output, _, receipt_pin = collect(tmp_path, context, returns)
    packet = output / 'packet'
    ratings = document(packet / 'ratings.json')
    ratings['rows'][0]['verdict'] = 'fail'
    ratings_raw = encoded(ratings)
    adjudications = document(packet / 'adjudications.json')
    adjudications['ratings_sha256'] = sha(ratings_raw)
    _, files = reference_payloads((packet / 'plan.json').read_bytes(), ratings_raw, encoded(adjudications),
                                  plan_sha256=context['pin'])
    for name, raw in files.items():
        (packet / name).write_bytes(raw)
    assert any(row['reference'] == 'disputed' for row in verify_reference_pack(packet, plan_sha256=context['pin'])['observations'])
    with pytest.raises((ValueError, OSError)):
        rating_sheet.verify(output, plan_sha256=context['pin'], receipt_sha256=receipt_pin)


@pytest.mark.parametrize('member', ['prepared/rubric.txt', 'returns/response-01.json', 'packet/reference.json', 'receipt.json'])
def test_collected_member_tamper_fails_replay(tmp_path, member):
    context = prepared(tmp_path)
    output, _, pin = collect(tmp_path, context, returns_for(tmp_path, context))
    path = output / member
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises((ValueError, OSError)):
        rating_sheet.verify(output, plan_sha256=context['pin'], receipt_sha256=pin)


def test_prepare_and_collect_refuse_existing_destinations_without_changes(tmp_path):
    context = prepared(tmp_path)
    before = {path.name: path.read_bytes() for path in context['prepared'].iterdir()}
    with pytest.raises((ValueError, OSError)):
        rating_sheet.prepare(context['plan_path'], context['sources'], context['prepared'], plan_sha256=context['pin'])
    assert before == {path.name: path.read_bytes() for path in context['prepared'].iterdir()}
    returns = returns_for(tmp_path, context)
    output, _, _ = collect(tmp_path, context, returns)
    saved = (output / 'receipt.json').read_bytes()
    with pytest.raises((ValueError, OSError)):
        rating_sheet.collect(context['prepared'], returns, output, plan_sha256=context['pin'])
    assert (output / 'receipt.json').read_bytes() == saved


def test_entire_protocol_needs_no_network_or_subprocess(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('offline rating protocol attempted external execution or network')
    monkeypatch.setattr(socket, 'socket', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    monkeypatch.setattr(subprocess, 'run', forbidden)
    monkeypatch.setattr(subprocess, 'Popen', forbidden)
    context = prepared(tmp_path)
    collect(tmp_path, context, returns_for(tmp_path, context))
