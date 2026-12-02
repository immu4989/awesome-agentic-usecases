"""Review saved SCRT test records without turning reported outcomes into conformance."""

import argparse
from collections import Counter, defaultdict
from html import escape
from pathlib import Path
import sys

from .agent_bom import AgentBomError, digest, rendered, MAX_JSON_BYTES
from .grader_review import _document, _object
from .inspect_pack import _capture
from .intake_review import _read_request, _sha
from .report_html import STYLE, table


PROFILE = 'scrt-tt5.1.3-json/1.0'
FILES = {'plan.json', 'source.json', 'report.json', 'review.html', 'manifest.json'}
OUTCOMES = {'Pass': 'reported_pass', 'Fail': 'reported_fail', 'Does Not Apply': 'reported_not_applicable',
            'Not Tested': 'not_tested'}
BOUNDARY = (
    'Offline intake of supplied SCRT records, not an official Section 508 report, ACR/VPAT, '
    'conformance determination, qualified testing, remediation verification, certification or approval. '
    'The bounded profile was checked against SCRT source f90d625f49fa26c1180406a3d04e141e3f875acd '
    'and synthetic exports using its TT5.1.3 template; a saved file does not authenticate that '
    'software, a tester, test execution, product identity, test scope or methodology. No SCRT code, '
    'browser, image, HTML, URL, macro, model or subprocess is executed by this reviewer. '
    'Reported pass/fail/applicability and not-tested outcomes remain distinct. Blank, absent and '
    'unrecognized results remain unknown. Repeated test IDs can represent separate issues: all '
    'rows are retained and their count and exact condition text are checked against the receiver plan. '
    'Neither matching counts nor different issue numbers prove complete real-world coverage or '
    'independent tests. Summary conformance labels are retained assertions, never adopted as a '
    'decision. Positive summaries alongside adverse/unknown records and conflicting labels are '
    'review tripwires, not a recomputation of official conformance. No percentages or ranking are '
    'inferred. Protect the plan-byte pin independently; it is an intake control, not preregistration. '
    'Original reports can contain tester contact details, internal URLs, screenshots and sensitive '
    'comments. Full retention is not sanitization or sharing permission; keep packets private unless '
    'authorized. Displayed projections omit those contents but are not anonymous. Capture is bounded, '
    'not atomic. No network, uploads or signatures occur. Exit 0 means no recorded failures or '
    'diagnostic gaps under this limited plan; exit 1 retains findings; exit 2 rejects invalid input '
    'or failed replay. Verification reproduces diagnostics, not necessarily a successful intake.'
)


def _fail(reason):
    raise AgentBomError('scrt_review_' + reason)


def _text(value, maximum=300):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= maximum


def text_hash(value):
    """Hash exact UTF-8 text: no stripping, Unicode normalization or HTML interpretation."""
    if not isinstance(value, str):
        _fail('text_required')
    return digest(value.encode('utf-8'))


def validate_plan(raw, pin):
    if not isinstance(raw, bytes) or not _sha(pin) or digest(raw) != pin:
        _fail('plan_pin_mismatch')
    plan = _document(raw)
    _object(plan, ('plan_version', 'profile', 'product_name', 'product_version', 'scope_sha256', 'tests'))
    if (plan['plan_version'] != 'aau-scrt-plan/1.0' or plan['profile'] != PROFILE
            or not _text(plan['product_name']) or not _text(plan['product_version'])
            or not _sha(plan['scope_sha256']) or not isinstance(plan['tests'], list)
            or not 1 <= len(plan['tests']) <= 200):
        _fail('plan_invalid')
    seen, total = set(), 0
    for test in plan['tests']:
        _object(test, ('test_id', 'criterion_id', 'condition_sha256', 'occurrences', 'allow_not_applicable'))
        if (not _text(test['test_id']) or not _text(test['criterion_id']) or not _sha(test['condition_sha256'])
                or type(test['occurrences']) is not int or not 1 <= test['occurrences'] <= 100
                or type(test['allow_not_applicable']) is not bool):
            _fail('planned_test_invalid')
        key = test['criterion_id'], test['test_id']
        if key in seen:
            _fail('duplicate_planned_test')
        seen.add(key)
        total += test['occurrences']
    if total > 1000:
        _fail('planned_records_exceed_limit')
    return plan


def review(plan_raw, source_raw, *, plan_sha256):
    plan = validate_plan(plan_raw, plan_sha256)
    source = _document(source_raw)
    if not isinstance(source, list) or len(source) != 1:
        _fail('single_report_array_required')
    source = source[0]
    _object(source, ('Product', 'System', 'Tester', 'Standard', 'FPCMapping', 'SuccessCriteria', 'Criteria'))
    if (any(not isinstance(source[k], dict) for k in ('Product', 'System', 'Tester', 'Standard'))
            or not isinstance(source['FPCMapping'], list)
            or any(not isinstance(source[k], list) or len(source[k]) > 1000 for k in ('Criteria', 'SuccessCriteria'))):
        _fail('native_containers_invalid')
    findings, rows, summaries = [], [], []

    def flag(code, row=None):
        findings.append({'code': code, 'source_row': row})

    for name, expected in (('P_Name', plan['product_name']), ('P_Version', plan['product_version'])):
        if source['Product'].get(name) != expected:
            flag('product_' + name + '_mismatch')
    tester = source['Tester']
    if tester.get('T_eval') != 'Trusted Tester' or tester.get('T_evalMthd_Vrsn') != 'v.5.1.3':
        flag('method_profile_mismatch')
    scope = tester.get('T_scope')
    if not _text(scope, MAX_JSON_BYTES) or text_hash(scope) != plan['scope_sha256']:
        flag('declared_scope_mismatch_or_missing')
    census = {(t['criterion_id'], t['test_id']): t for t in plan['tests']}
    grouped, issue_numbers = defaultdict(list), set()
    for index, native in enumerate(source['Criteria']):
        if (not isinstance(native, dict) or not _text(native.get('TestID'))
                or not _text(native.get('CrtID')) or not _text(native.get('TestCondition'), MAX_JSON_BYTES)):
            _fail('native_test_identity_or_condition_invalid')
        key = native['CrtID'], native['TestID']
        expected = census.get(key)
        issue = native.get('IssueNo')
        if not _text(issue) or issue in issue_numbers:
            flag('issue_number_missing_or_reused', index)
        if _text(issue):
            issue_numbers.add(issue)
        value = native.get('TestResult')
        outcome = OUTCOMES.get(value, 'unknown') if isinstance(value, str) else 'unknown'
        if outcome in ('unknown', 'not_tested'):
            flag('test_result_' + outcome, index)
        if expected is None:
            flag('test_outside_plan', index)
        elif text_hash(native['TestCondition']) != expected['condition_sha256']:
            flag('test_condition_changed', index)
        if outcome == 'reported_not_applicable' and expected is not None and not expected['allow_not_applicable']:
            flag('not_applicable_not_allowed', index)
        row = {'source_row': index, 'criterion_id': key[0], 'test_id': key[1],
               'issue_number': issue if _text(issue) else None, 'planned': expected is not None,
               'condition_sha256': text_hash(native['TestCondition']),
               'native_result': value if isinstance(value, str) else None, 'outcome': outcome}
        rows.append(row)
        grouped[key].append(row)
    coverage = []
    for key, test in census.items():
        observed = grouped[key]
        count_matches = len(observed) == test['occurrences']
        if not count_matches:
            flag('planned_occurrence_count_mismatch')
        coverage.append({'criterion_id': key[0], 'test_id': key[1], 'expected_occurrences': test['occurrences'],
                         'observed_occurrences': len(observed), 'count_matches': count_matches,
                         'source_rows': [r['source_row'] for r in observed]})
    labels = defaultdict(set)
    for index, native in enumerate(source['SuccessCriteria']):
        if not isinstance(native, dict) or not _text(native.get('CrtID')) or not _text(native.get('ConformanceLvl')):
            _fail('summary_label_invalid')
        criterion, label = native['CrtID'], native['ConformanceLvl']
        associated = [r for r in rows if r['criterion_id'] == criterion]
        missing = any(c['criterion_id'] == criterion and not c['count_matches'] for c in coverage)
        review_required = label == 'Supports' and (not associated or missing or any(
            r['outcome'] in ('reported_fail', 'unknown', 'not_tested') for r in associated))
        if review_required:
            flag('positive_summary_with_counterevidence_or_gaps', index)
        labels[criterion].add(label)
        summaries.append({'source_row': index, 'criterion_id': criterion, 'declared_label': label,
                          'positive_claim_requires_review': review_required})
    conflicts = sorted(c for c, values in labels.items() if len(values) > 1)
    if conflicts:
        flag('conflicting_summary_labels')
    counts = Counter(r['outcome'] for r in rows)
    return {'report_version': 'aau-scrt-review/1.0', 'profile': PROFILE, 'plan_sha256': plan_sha256,
            'source_sha256': digest(source_raw), 'conformance_decision': 'not_assessed',
            'exit_code': int(bool(findings or counts['reported_fail'])),
            'record_counts': {k: counts[k] for k in (*OUTCOMES.values(), 'unknown')},
            'findings': findings, 'coverage': coverage, 'records': rows, 'declared_summaries': summaries,
            'conflicting_summary_criteria': conflicts, 'boundary': BOUNDARY,
            'implementation_sha256': {n: digest(Path(__file__).with_name(n).read_bytes()) for n in (
                'scrt_review.py', 'agent_bom.py', 'grader_review.py', 'inspect_pack.py', 'intake_review.py',
                'report_html.py', 'authority_html.py')}}


def render_review(report):
    sections = [('coverage', 'Receiving-plan coverage', table('Expected and supplied test records',
                 ['Criterion / test', 'Expected', 'Observed', 'Count matches'],
                 [(c['criterion_id'] + ' / ' + c['test_id'], c['expected_occurrences'], c['observed_occurrences'], c['count_matches'])
                  for c in report['coverage']])),
                ('records', 'Every native test record', table('Reported outcomes, not conformance',
                 ['Source row', 'Criterion / test', 'Issue number', 'Planned', 'Native result', 'Interpretation'],
                 [(r['source_row'], r['criterion_id'] + ' / ' + r['test_id'], r['issue_number'], r['planned'],
                   r['native_result'], r['outcome']) for r in report['records']])),
                ('summaries', 'Declared summary labels', table('Retained claims, not adopted decisions',
                 ['Source row', 'Criterion', 'Declared label', 'Positive claim requires review'],
                 [(r['source_row'], r['criterion_id'], r['declared_label'], r['positive_claim_requires_review'])
                  for r in report['declared_summaries']])),
                ('findings', 'Intake findings', table('Unresolved diagnostic findings', ['Code', 'Source row'],
                 [(f['code'], f['source_row']) for f in report['findings']]))]
    nav = ''.join(f'<a href="#{key}">{title}</a>' for key, title, _ in sections)
    body = ''.join(f'<section><h2 id="{key}" tabindex="-1">{title}</h2>{content}</section>' for key, title, content in sections)
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f'<title>SCRT evidence intake</title><style>{STYLE}</style></head><body><main><h1>SCRT evidence intake</h1>'
            '<p>Conformance: not assessed. These are supplied declarations, not verified human test outcomes.</p>'
            f'<p>Recorded failures: {report["record_counts"]["reported_fail"]}. '
            f'Unknown or not tested: {report["record_counts"]["unknown"] + report["record_counts"]["not_tested"]}. '
            f'Diagnostic findings: {len(report["findings"])}.</p><nav class="report-nav" aria-label="Report sections">{nav}</nav>'
            f'<details><summary>Scope and evidence-handling limits</summary><p>{escape(BOUNDARY)}</p></details>{body}'
            '<p>Source rows are zero-based indexes within Criteria or SuccessCriteria respectively. '
            'Retain source.json, plan.json and the complete packet with the matching trusted harness. '
            'Replay: aau scrt-review verify DIRECTORY --plan-sha256 INDEPENDENTLY_RETAINED_PIN.</p></main></body></html>')


def payloads(plan_raw, source_raw, *, plan_sha256):
    report = review(plan_raw, source_raw, plan_sha256=plan_sha256)
    files = {'plan.json': plan_raw, 'source.json': source_raw, 'report.json': rendered(report),
             'review.html': render_review(report).encode()}
    files['manifest.json'] = rendered({'pack_version': 'aau-scrt-pack/1.0',
                                      'files_sha256': {n: digest(b) for n, b in sorted(files.items())}})
    if any(len(b) > MAX_JSON_BYTES for b in files.values()):
        _fail('output_exceeds_limit')
    return report, files


def create_pack(plan_raw, source_raw, directory, *, plan_sha256):
    if directory.exists() or directory.is_symlink():
        _fail('output_already_exists')
    report, files = payloads(plan_raw, source_raw, plan_sha256=plan_sha256)
    directory.mkdir(parents=True, exist_ok=False)
    for name, raw in files.items():
        with (directory / name).open('xb') as stream:
            stream.write(raw)
    return report


def verify_pack(directory, *, plan_sha256):
    files, dirs = _capture(directory)
    if dirs or set(files) != FILES:
        _fail('packet_inventory_invalid')
    report, expected = payloads(files['plan.json'], files['source.json'], plan_sha256=plan_sha256)
    if files != expected:
        _fail('packet_does_not_recompute')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau scrt-review', description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('create')
    create.add_argument('plan', type=Path)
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
            from .scrt_demo import create_demo
            create_demo(args.out)
            print('Created constructed SCRT intake examples, not human tests or conformance assessments.')
            return 0
        report = (create_pack(_read_request(args.plan), _read_request(args.source), args.out, plan_sha256=args.plan_sha256)
                  if args.command == 'create' else verify_pack(args.directory, plan_sha256=args.plan_sha256))
        print(f'{report["record_counts"]}; {len(report["findings"])} findings; conformance not assessed.')
        return report['exit_code']
    except (ValueError, OSError, TypeError, KeyError, RecursionError, OverflowError):
        print('error: scrt_review_input_or_replay_rejected; no verified diagnostic claimed.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
