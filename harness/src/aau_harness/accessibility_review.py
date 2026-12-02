"""Reconcile retained axe results and declared manual checks, never infer conformance."""

import argparse
from html import escape
from pathlib import Path
import sys

from .agent_bom import AgentBomError, MAX_JSON_BYTES, digest, rendered
from .grader_review import _document, _id, _ids, _object
from .inspect_pack import _capture
from .intake_review import _read_request, _sha
from .report_html import STYLE, table


CATEGORIES = ('violations', 'incomplete', 'passes', 'inapplicable')
RESULTS = ('reported_pass', 'reported_fail', 'not_tested', 'reported_not_applicable')
DERIVED = {'plan.json', 'manual.json', 'report.json', 'review.html', 'manifest.json'}
BOUNDARY = (
    'Recorded accessibility evidence only, not WCAG or Section 508 conformance, an ACR/VPAT, '
    'an official test report, independent testing, certification, remediation verification or approval. '
    'Axe-core 4.14.1 result arrays are interpreted; no engine, browser, URL, HTML, script, model or '
    'subprocess is run. Only rendered content was eligible for an actual axe scan; hidden content, '
    'task completion and assistive-technology usability need separate tests. Rule presence is not '
    'complete node coverage. Inapplicable is never a pass. Manual outcomes are supplied assertions; '
    'matching note bytes prove neither adequate evidence nor a valid judgment. Reviewer IDs and '
    'product, environment, state and timestamp metadata are not authenticated. A scan-byte pin '
    'binds a recording, not the genuine page state, source build, testing chronology or actual '
    'execution. Reused scans are rejected across declared states; different bytes do not prove '
    'different states. The receiving team must review and independently retain the plan-byte pin. '
    'All originals, including executable or sensitive contents, are retained without sanitization. '
    'Notes are opaque .bin files, not opened or interpreted. Hash filenames are not anonymity or '
    'permission to disclose. Capture is bounded, not atomic. No network, downloads or uploads occur. '
    'Exit 0 means no gaps or adverse recorded outcomes under this limited plan, not accessibility; '
    'exit 1 retains gaps, violations, incomplete results or recorded failures; exit 2 rejects invalid '
    'input or failed replay. Verification reproduces diagnostics, not necessarily successful checks.'
)


def _fail(reason):
    raise AgentBomError('accessibility_review_' + reason)


def _text(value, maximum=2000):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= maximum


def validate_plan(raw, pin):
    if not isinstance(raw, bytes) or not _sha(pin) or digest(raw) != pin:
        _fail('plan_pin_mismatch')
    plan = _document(raw)
    _object(plan, ('plan_version', 'product', 'version', 'scope', 'states'))
    if (plan['plan_version'] != 'aau-accessibility-plan/1.0'
            or any(not _text(plan[k]) for k in ('product', 'version', 'scope'))
            or not isinstance(plan['states'], list) or not 1 <= len(plan['states']) <= 10):
        _fail('plan_invalid')
    seen, hashes, count = set(), set(), 0
    for state in plan['states']:
        _object(state, ('state_id', 'description', 'url', 'environment', 'axe_sha256', 'rule_ids', 'manual_checks'))
        if (not _id(state['state_id']) or state['state_id'] in seen
                or not _sha(state['axe_sha256']) or state['axe_sha256'] in hashes
                or any(not _text(state[k]) for k in ('description', 'url', 'environment'))):
            _fail('state_identity_invalid_or_scan_reused')
        seen.add(state['state_id'])
        hashes.add(state['axe_sha256'])
        _ids(state['rule_ids'], 200)
        checks = state['manual_checks']
        if not isinstance(checks, list) or not 1 <= len(checks) <= 30:
            _fail('manual_checks_required')
        ids = set()
        for check in checks:
            _object(check, ('check_id', 'method', 'procedure', 'allow_not_applicable'))
            if (not _id(check['check_id']) or check['check_id'] in ids
                    or not _text(check['method']) or not _text(check['procedure'])
                    or type(check['allow_not_applicable']) is not bool):
                _fail('manual_check_invalid')
            ids.add(check['check_id'])
        count += len(checks)
    if count > 30:
        _fail('manual_census_exceeds_thirty')
    return plan


def _manual(raw, plan, pin):
    ledger = _document(raw)
    _object(ledger, ('format_version', 'plan_sha256', 'records'))
    if (ledger['format_version'] != 'aau-accessibility-manual/1.0' or ledger['plan_sha256'] != pin
            or not isinstance(ledger['records'], list) or len(ledger['records']) > 30):
        _fail('manual_contract_invalid')
    census = {(s['state_id'], c['check_id']) for s in plan['states'] for c in s['manual_checks']}
    records = {}
    for row in ledger['records']:
        _object(row, ('state_id', 'check_id', 'reviewer_id', 'result', 'evidence_sha256'))
        if not _id(row['state_id']) or not _id(row['check_id']) or not _id(row['reviewer_id']):
            _fail('manual_identity_invalid')
        key = row['state_id'], row['check_id']
        if key not in census or key in records or row['result'] not in RESULTS:
            _fail('duplicate_unplanned_or_invalid_manual_result')
        if row['evidence_sha256'] is not None and not _sha(row['evidence_sha256']):
            _fail('note_hash_invalid')
        records[key] = row
    return records


def _binding(expected, supplied, suffix):
    raw = supplied.get(expected + suffix) if expected is not None else None
    actual = None if raw is None else digest(raw)
    return {'expected_sha256': expected, 'received_sha256': actual,
            'status': 'missing' if raw is None else 'matched' if actual == expected else 'mismatched'}


def _axe(raw, state):
    source = _document(raw)
    if not isinstance(source, dict):
        _fail('axe_object_required')
    if source.get('testEngine') != {'name': 'axe-core', 'version': '4.14.1'}:
        return 'unsupported_engine', [], list(state['rule_ids'])
    if source.get('url') != state['url']:
        return 'url_mismatch', [], list(state['rule_ids'])
    if (not isinstance(source.get('testEnvironment'), dict) or not _text(source.get('timestamp'))
            or not isinstance(source.get('toolOptions'), dict)):
        _fail('axe_context_missing')
    rows = []
    for category in CATEGORIES:
        values, seen = source.get(category), set()
        if not isinstance(values, list) or len(values) > 500:
            _fail('axe_result_array_missing_or_oversized')
        for rule in values:
            if (not isinstance(rule, dict) or not _id(rule.get('id')) or rule['id'] in seen
                    or not isinstance(rule.get('nodes'), list) or len(rule['nodes']) > 10000
                    or any(not isinstance(n, dict) for n in rule['nodes'])
                    or (category == 'inapplicable') != (len(rule['nodes']) == 0)):
                _fail('axe_rule_invalid_or_duplicate')
            seen.add(rule['id'])
            rows.append({'rule_id': rule['id'], 'category': category, 'node_occurrences': len(rule['nodes']),
                         'requested': rule['id'] in state['rule_ids']})
    present = {row['rule_id'] for row in rows}
    return 'interpreted', rows, [rule for rule in state['rule_ids'] if rule not in present]


def review_payloads(plan_raw, manual_raw, supplied, *, plan_sha256):
    plan = validate_plan(plan_raw, plan_sha256)
    records = _manual(manual_raw, plan, plan_sha256)
    expected = {s['axe_sha256'] + '.json' for s in plan['states']}
    expected |= {r['evidence_sha256'] + '.bin' for r in records.values() if r['evidence_sha256'] is not None}
    if (not isinstance(supplied, dict) or not set(supplied) <= expected
            or any(not isinstance(raw, bytes) or len(raw) > MAX_JSON_BYTES for raw in supplied.values())):
        _fail('unexpected_or_oversized_source')
    states, manual_rows = [], []
    for state in plan['states']:
        binding = _binding(state['axe_sha256'], supplied, '.json')
        status, rules, missing = 'source_' + binding['status'], [], list(state['rule_ids'])
        if binding['status'] == 'matched':
            status, rules, missing = _axe(supplied[state['axe_sha256'] + '.json'], state)
        states.append({'state_id': state['state_id'], 'source_binding': binding, 'status': status,
                       'missing_requested_rules': missing, 'rules': rules})
        for check in state['manual_checks']:
            row = records.get((state['state_id'], check['check_id']))
            note = _binding(row['evidence_sha256'] if row else None, supplied, '.bin')
            result = row['result'] if row else 'missing'
            gaps = []
            if result in ('missing', 'not_tested'):
                gaps.append('manual_test_not_recorded')
            if note['status'] != 'matched':
                gaps.append('supporting_bytes_' + note['status'])
            if result == 'reported_not_applicable' and not check['allow_not_applicable']:
                gaps.append('not_applicable_not_allowed')
            manual_rows.append({'state_id': state['state_id'], 'check_id': check['check_id'],
                                'result': result, 'reviewer_id': row['reviewer_id'] if row else None,
                                'note_binding': note, 'gaps': gaps})
    counts = {c: sum(r['category'] == c for s in states for r in s['rules']) for c in CATEGORIES}
    gaps = (any(s['status'] != 'interpreted' or s['missing_requested_rules'] for s in states)
            or any(r['gaps'] for r in manual_rows))
    adverse = bool(counts['violations'] or counts['incomplete'] or any(r['result'] == 'reported_fail' for r in manual_rows))
    report = {'report_version': 'aau-accessibility-review/1.0', 'plan_sha256': plan_sha256,
              'manual_sha256': digest(manual_raw), 'conformance_decision': 'not_assessed',
              'recording_coverage': 'gaps_present' if gaps else 'declared_recordings_present',
              'recorded_outcomes': 'review_required' if adverse else 'no_adverse_outcome_interpreted',
              'exit_code': int(gaps or adverse), 'rule_category_occurrences': counts,
              'states': states, 'manual_checks': manual_rows, 'boundary': BOUNDARY,
              'implementation_sha256': {name: digest(Path(__file__).with_name(name).read_bytes()) for name in (
                  'accessibility_review.py', 'agent_bom.py', 'grader_review.py', 'inspect_pack.py',
                  'intake_review.py', 'report_html.py', 'authority_html.py')}}
    files = {'plan.json': plan_raw, 'manual.json': manual_raw, 'report.json': rendered(report),
             'review.html': render_review(plan, report).encode(), **supplied}
    files['manifest.json'] = rendered({'pack_version': 'aau-accessibility-pack/1.0',
                                      'files_sha256': {name: digest(raw) for name, raw in sorted(files.items())}})
    if any(len(raw) > MAX_JSON_BYTES for raw in files.values()):
        _fail('output_exceeds_limit')
    return report, files


def render_review(plan, report):
    sections = [('scope', 'Declared scope', table('Product and scope', ['Field', 'Declaration'],
                 [(k, plan[k]) for k in ('product', 'version', 'scope')]) + table('Declared page states',
                 ['State', 'Description', 'URL', 'Environment'],
                 [(s['state_id'], s['description'], s['url'], s['environment']) for s in plan['states']])),
                ('automated', 'Automated recordings', table('Source and rule coverage',
                 ['State', 'Source bytes', 'Interpretation', 'Missing requested rules'],
                 [(s['state_id'], s['source_binding']['status'], s['status'], ', '.join(s['missing_requested_rules']) or 'None')
                  for s in report['states']]) + table('Every interpreted rule category',
                 ['State / rule', 'Category', 'Node occurrences', 'Requested'],
                 [(s['state_id'] + ' / ' + r['rule_id'], r['category'], r['node_occurrences'], r['requested'])
                  for s in report['states'] for r in s['rules']])),
                ('manual', 'Manual declarations and evidence', table('Manual check census',
                 ['State / check', 'Method', 'Procedure', 'Not applicable allowed'],
                 [(s['state_id'] + ' / ' + c['check_id'], c['method'], c['procedure'], c['allow_not_applicable'])
                  for s in plan['states'] for c in s['manual_checks']]) + table('Recorded manual results',
                 ['State / check', 'Reported result', 'Reviewer ID', 'Note bytes', 'Gaps'],
                 [(r['state_id'] + ' / ' + r['check_id'], r['result'], r['reviewer_id'], r['note_binding']['status'],
                   ', '.join(r['gaps']) or 'None') for r in report['manual_checks']]))]
    nav = ''.join(f'<a href="#{key}">{title}</a>' for key, title, _ in sections)
    body = ''.join(f'<section><h2 id="{key}" tabindex="-1">{title}</h2>{content}</section>' for key, title, content in sections)
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f'<title>Accessibility evidence review</title><style>{STYLE}</style></head><body><main>'
            f'<h1>Accessibility evidence review</h1><p>Conformance: not assessed.</p>'
            f'<p>Recording coverage: {report["recording_coverage"]}. Outcomes: {report["recorded_outcomes"]}.</p>'
            f'<p>{escape(BOUNDARY)}</p><nav class="report-nav" aria-label="Report sections">{nav}</nav>{body}'
            '<p>Replay with aau accessibility-review verify DIRECTORY --plan-sha256 INDEPENDENTLY_RETAINED_PIN. '
            'Protect original evidence and the trusted harness. Review note contents separately under authorized handling.</p>'
            '</main></body></html>')


def create_pack(plan_raw, manual_raw, source, directory, *, plan_sha256):
    if directory.exists() or directory.is_symlink():
        _fail('output_already_exists')
    validate_plan(plan_raw, plan_sha256)
    if directory.resolve().is_relative_to(source.resolve()):
        _fail('output_inside_source')
    supplied, dirs = _capture(source)
    if dirs:
        _fail('flat_source_required')
    report, files = review_payloads(plan_raw, manual_raw, supplied, plan_sha256=plan_sha256)
    directory.mkdir(parents=True, exist_ok=False)
    for name, raw in files.items():
        with (directory / name).open('xb') as stream:
            stream.write(raw)
    return report


def verify_pack(directory, *, plan_sha256):
    files, dirs = _capture(directory)
    if dirs or not DERIVED <= set(files):
        _fail('packet_inventory_invalid')
    report, expected = review_payloads(files['plan.json'], files['manual.json'],
                                     {n: b for n, b in files.items() if n not in DERIVED}, plan_sha256=plan_sha256)
    if files != expected:
        _fail('packet_does_not_recompute')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau accessibility-review', description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('create')
    create.add_argument('plan', type=Path)
    create.add_argument('manual', type=Path)
    create.add_argument('source', type=Path)
    create.add_argument('--out', type=Path, required=True)
    verify = commands.add_parser('verify')
    verify.add_argument('directory', type=Path)
    for command in (create, verify):
        command.add_argument('--plan-sha256', required=True)
    demo = commands.add_parser('demo')
    demo.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'demo':
            from .accessibility_demo import create_demo
            create_demo(args.out)
            print('Created synthetic accessibility evidence examples. No human tests or conformance assessment.')
            return 0
        report = (create_pack(_read_request(args.plan), _read_request(args.manual), args.source, args.out,
                              plan_sha256=args.plan_sha256) if args.command == 'create'
                  else verify_pack(args.directory, plan_sha256=args.plan_sha256))
        print(f'{report["recording_coverage"]}; {report["recorded_outcomes"]}; conformance not assessed.')
        return report['exit_code']
    except (ValueError, OSError, TypeError, KeyError, RecursionError, OverflowError):
        print('error: accessibility_review_input_or_replay_rejected; no verified diagnostic claimed.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
