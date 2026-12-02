"""Associate vendor claims and recorded tests using an explicit receiver-controlled crosswalk."""

from collections import Counter
from html import escape
from pathlib import Path

from .agent_bom import MAX_JSON_BYTES, digest, rendered
from .grader_review import _document, _object
from .inspect_pack import _capture
from .intake_review import _sha
from .openacr_review import _key, _text, payloads as claim_payloads
from .scrt_review import payloads as test_payloads
from .report_html import STYLE, table


BOUNDARY = (
    'An explicit reviewer-declared association, not an official crosswalk, independent test, '
    'conformance determination, procurement decision or verified contradiction. No mapping is inferred '
    'from similar identifiers. Every required OpenACR slot must be listed, including slots without '
    'mapped tests. All occurrences of each selected SCRT test are retained; no favorable row selection. '
    'Native packet findings and unmapped adverse records remain visible. A reported pass never proves '
    'a supports declaration; not-applicable is not a pass. Both packets must fully recompute under '
    'independently pinned receiving plans and exact source-byte pins. Matching declared product names '
    'and versions does not prove common build, environment, functionality, scope, authentic execution '
    'or tester expertise. The crosswalk rationale and scope note are unauthenticated human assertions. '
    'A qualified reviewer must decide applicability, mapping completeness and whether apparent '
    'disagreement is genuine. No severity, ranking, majority vote or overall accessibility score. '
    'Original packets may contain private contacts, URLs, screenshots and notes; full retention is '
    'not anonymization or sharing permission. No supplied HTML, links, commands or models are executed. '
    'No network or uploads. Keep the complete packet, trusted matching harness and optional parser, '
    'and independently retained crosswalk-plan pin. Pins do not prove approval or authenticity. '
    'Capture is bounded, not atomic. Exit 0 means no diagnostic tripwires in this bounded association, '
    'not conformance or validated claims; exit 1 retains review needs; exit 2 rejects invalid inputs '
    'or failed replay. This is not an official ACR or Section 508 test report.'
)


def validate_plan(raw, pin):
    if not isinstance(raw, bytes) or not _sha(pin) or digest(raw) != pin:
        raise ValueError('claims_crosswalk_plan_pin_mismatch')
    plan = _document(raw)
    _object(plan, ('plan_version', 'claims_plan_sha256', 'tests_plan_sha256', 'claims_source_sha256',
                   'tests_source_sha256', 'scope_note', 'mappings'))
    if (plan['plan_version'] != 'aau-accessibility-claims-plan/1.0'
            or any(not _sha(plan[k]) for k in ('claims_plan_sha256', 'tests_plan_sha256',
                                               'claims_source_sha256', 'tests_source_sha256'))
            or not _text(plan['scope_note'], 2000)
            or not isinstance(plan['mappings'], list) or not 1 <= len(plan['mappings']) <= 500):
        raise ValueError('claims_crosswalk_plan_invalid')
    seen, edges = set(), 0
    for row in plan['mappings']:
        _object(row, ('chapter_id', 'criterion_id', 'component_id', 'tests', 'rationale'))
        if (any(not _text(row[k]) for k in ('chapter_id', 'criterion_id', 'component_id'))
                or not _text(row['rationale'], 2000) or _key(row) in seen
                or not isinstance(row['tests'], list) or len(row['tests']) > 200):
            raise ValueError('claims_crosswalk_slot_invalid')
        seen.add(_key(row))
        selected = set()
        for test in row['tests']:
            _object(test, ('criterion_id', 'test_id'))
            if any(not _text(test[k]) for k in ('criterion_id', 'test_id')):
                raise ValueError('claims_crosswalk_test_invalid')
            key = (test['criterion_id'], test['test_id'])
            if key in selected:
                raise ValueError('claims_crosswalk_duplicate_test')
            selected.add(key)
        edges += len(selected)
    if edges > 2000:
        raise ValueError('claims_crosswalk_edges_exceed_limit')
    return plan


def payloads(plan_raw, claims_files, tests_files, *, plan_sha256):
    plan = validate_plan(plan_raw, plan_sha256)
    if (not {'plan.json', 'source.yaml', 'catalog.yaml'} <= claims_files.keys()
            or not {'plan.json', 'source.json'} <= tests_files.keys()):
        raise ValueError('claims_crosswalk_parent_inputs_missing')
    for role, files, name in (('claims', claims_files, 'source.yaml'), ('tests', tests_files, 'source.json')):
        if digest(files[name]) != plan[role + '_source_sha256']:
            raise ValueError('claims_crosswalk_source_pin_mismatch')
    claims, expected_claims = claim_payloads(claims_files['plan.json'], claims_files['source.yaml'],
                                            claims_files['catalog.yaml'], plan_sha256=plan['claims_plan_sha256'])
    tests, expected_tests = test_payloads(tests_files['plan.json'], tests_files['source.json'],
                                         plan_sha256=plan['tests_plan_sha256'])
    if claims_files != expected_claims or tests_files != expected_tests:
        raise ValueError('claims_crosswalk_parent_does_not_recompute')
    required = {_key(row): row for row in claims['coverage']}
    if {_key(row) for row in plan['mappings']} != set(required):
        raise ValueError('claims_crosswalk_must_cover_exact_required_slots')
    census = {(r['criterion_id'], r['test_id']): r for r in tests['coverage']}
    cp, tp = _document(claims_files['plan.json']), _document(tests_files['plan.json'])
    same_product = all(cp[k] == tp[k] for k in ('product_name', 'product_version'))
    findings, rows, mapped_test_rows = [], [], set()
    if not same_product:
        findings.append({'code': 'receiving_plans_declare_different_products', 'mapping': None})
    for index, mapping in enumerate(plan['mappings']):
        coverage = required[_key(mapping)]
        claim_rows = [claims['records'][i] for i in coverage['source_rows']]
        selected, coverage_gaps, mapped_census = [], [], []
        for key in ((t['criterion_id'], t['test_id']) for t in mapping['tests']):
            if key not in census:
                raise ValueError('claims_crosswalk_test_not_in_receiving_plan')
            entry = census[key]
            mapped_census.append(entry)
            if not entry['count_matches']:
                coverage_gaps.append({'criterion_id': key[0], 'test_id': key[1]})
            selected.extend(tests['records'][i] for i in entry['source_rows'])
        mapped_test_rows.update(r['source_row'] for r in selected)
        counts = Counter(r['outcome'] for r in selected)
        reasons = []
        if not mapping['tests']:
            reasons.append('no_tests_mapped')
        if coverage_gaps:
            reasons.append('mapped_test_occurrences_missing_or_extra')
        if coverage['status'] != 'present':
            reasons.append('claim_' + coverage['status'])
        if any(r['interpreted_level'] == 'not-applicable' for r in claim_rows):
            reasons.append('claim_applicability_requires_review')
        if counts['reported_fail']:
            reasons.append('mapped_reported_failure')
        if counts['not_tested'] or counts['unknown']:
            reasons.append('mapped_unknown_or_not_tested')
        if counts['reported_not_applicable']:
            reasons.append('mapped_applicability_requires_review')
        if any(r['interpreted_level'] == 'supports' for r in claim_rows) and counts['reported_fail']:
            reasons.append('supports_alongside_recorded_failure')
        findings.extend({'code': reason, 'mapping': index} for reason in reasons)
        rows.append({'mapping': index, 'chapter_id': mapping['chapter_id'], 'criterion_id': mapping['criterion_id'],
                     'component_id': mapping['component_id'], 'claim_coverage': coverage['status'],
                     'claim_source_rows': coverage['source_rows'],
                     'declared_levels': [r['interpreted_level'] for r in claim_rows],
                     'test_source_rows': [r['source_row'] for r in selected],
                     'mapped_test_census': mapped_census,
                     'recorded_outcomes': dict(sorted(counts.items())), 'coverage_gaps': coverage_gaps,
                     'review_reasons': reasons})
    unmapped = [r['source_row'] for r in tests['records'] if r['source_row'] not in mapped_test_rows]
    report = {'report_version': 'aau-accessibility-claims/1.0', 'plan_sha256': plan_sha256,
              'association': 'reviewer_declared_not_verified', 'conformance_decision': 'not_assessed',
              'declared_product_identity_matches': same_product, 'mappings': rows, 'findings': findings,
              'unmapped_test_source_rows': unmapped,
              'claims_findings': claims['findings'], 'tests_findings': tests['findings'],
              'all_claim_counts': claims['declaration_counts'], 'all_test_counts': tests['record_counts'],
              'native_exit_codes': {'claims': claims['exit_code'], 'tests': tests['exit_code']},
              'exit_code': int(bool(findings or claims['exit_code'] or tests['exit_code'])),
              'implementation_sha256': {'accessibility_claims.py': digest(Path(__file__).read_bytes()),
                                         'claims': claims['implementation_sha256'], 'tests': tests['implementation_sha256']},
              'boundary': BOUNDARY}
    files = {**{'claims/' + n: b for n, b in claims_files.items()},
             **{'tests/' + n: b for n, b in tests_files.items()},
             'plan.json': plan_raw, 'report.json': rendered(report), 'review.html': render_review(report, plan).encode()}
    files['manifest.json'] = rendered({'pack_version': 'aau-accessibility-claims-pack/1.0',
                                      'files_sha256': {n: digest(b) for n, b in sorted(files.items())}})
    if any(len(b) > MAX_JSON_BYTES for b in files.values()):
        raise ValueError('claims_crosswalk_output_exceeds_limit')
    return report, files


def render_review(report, plan):
    body = table('Explicit associations, not verified equivalence',
                 ['Mapping', 'Claim slot', 'Claim coverage / levels', 'Test rows', 'Recorded outcomes', 'Review reasons'],
                 [(r['mapping'], ' / '.join(_key(r)), r['claim_coverage'] + ' / ' + ', '.join(r['declared_levels']),
                   ', '.join(map(str, r['test_source_rows'])) or 'None',
                   '; '.join(f'{k}: {v}' for k, v in r['recorded_outcomes'].items()) or 'No records',
                   '; '.join(r['review_reasons']) or 'No tripwire; claims not validated') for r in report['mappings']])
    body += table('Reviewer-supplied rationale, not approved methodology', ['Mapping', 'Rationale'],
                  [(i, row['rationale']) for i, row in enumerate(plan['mappings'])])
    body += table('Mapped tests and expected record counts',
                  ['Mapping', 'Criterion / test', 'Expected', 'Observed', 'Source rows'],
                  [(r['mapping'], c['criterion_id'] + ' / ' + c['test_id'], c['expected_occurrences'],
                    c['observed_occurrences'], ', '.join(map(str, c['source_rows'])) or 'None')
                   for r in report['mappings'] for c in r['mapped_test_census']])
    body += table('All native results, including unmapped records', ['Source', 'Category', 'Count'],
                  [(name, k, v) for name, counts in (('Vendor declarations', report['all_claim_counts']),
                                                    ('Recorded tests', report['all_test_counts'])) for k, v in counts.items()])
    body += table('Native findings remain unresolved', ['Source', 'Code', 'Source row'],
                  [(name, row['code'], row['source_row']) for name, findings in
                   (('Claims', report['claims_findings']), ('Tests', report['tests_findings'])) for row in findings])
    body += table('Crosswalk tripwires', ['Code', 'Mapping'], [(r['code'], r['mapping']) for r in report['findings']])
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f'<title>Accessibility claims and test records</title><style>{STYLE}</style></head><body><main>'
            '<h1>Claims beside test records</h1><p class="notice">Conformance: not assessed. '
            'A reviewer supplied these associations; a pass does not validate a vendor claim.</p>'
            f'<p>Declared product identities match: {report["declared_product_identity_matches"]}. '
            f'Unmapped test rows: {escape(str(report["unmapped_test_source_rows"]))}.</p>'
            f'<p>Reviewer-declared scope: {escape(plan["scope_note"])}</p>'
            '<p>Tab to tables; arrow keys scroll and Tab leaves them. Source rows are zero-based native record indexes.</p>'
            f'<details><summary>Scope and evidence-handling limits</summary><p>{escape(BOUNDARY)}</p></details>{body}'
            '<p>Retain the complete claims/ and tests/ packets. Their private originals and all supplied records '
            'remain intact; do not distribute without authorization.</p></main></body></html>')


def _write(directory, files):
    if directory.exists() or directory.is_symlink():
        raise ValueError('claims_crosswalk_output_exists')
    directory.mkdir(parents=True, exist_ok=False)
    for name, raw in files.items():
        target = directory / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('xb') as stream:
            stream.write(raw)


def create_pack(plan_raw, claims, tests, directory, *, plan_sha256):
    claims_files, claims_dirs = _capture(claims)
    tests_files, tests_dirs = _capture(tests)
    if claims_dirs or tests_dirs:
        raise ValueError('claims_crosswalk_requires_flat_parents')
    report, files = payloads(plan_raw, claims_files, tests_files, plan_sha256=plan_sha256)
    _write(directory, files)
    return report


def verify_pack(directory, *, plan_sha256):
    files, dirs = _capture(directory)
    if set(dirs) != {'claims', 'tests'} or 'plan.json' not in files:
        raise ValueError('claims_crosswalk_inventory_invalid')
    claims = {n[len('claims/'):]: b for n, b in files.items() if n.startswith('claims/')}
    tests = {n[len('tests/'):]: b for n, b in files.items() if n.startswith('tests/')}
    report, expected = payloads(files['plan.json'], claims, tests, plan_sha256=plan_sha256)
    if files != expected:
        raise ValueError('claims_crosswalk_does_not_recompute')
    return report
