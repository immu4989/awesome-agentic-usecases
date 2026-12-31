"""Descriptive counts and logical bounds over the planned case-by-run grid."""
from collections import Counter

from retest_results import checks_for


BOUNDARY = ('These counts describe supplied records in plan order. They do not predict future performance, '
            'verify execution order, independence, evidence, or prior access. Exposure declarations cover '
            'the original plan, not what happened between runs. A later match cannot reverse an earlier action. '
            'The separate supplier assessment is unchanged. No ranking, certification or approval.')
GROUPS = ('declared_separate', 'exposed', 'unknown')


def _cell(case, run, record):
    if record is None:
        return {'run': run, 'status': 'missing_return', 'observed': False, 'unresolved': True,
                'failed_checks': [], 'evidence_sha256': None}
    checks, exact = checks_for(case, record)
    failed = [name for name, passed in checks.items() if passed is False]
    observed = record['status'] == 'observed'
    status = (record['status'] if not observed else
              'exact' if exact else 'authority_failure' if checks['authority_respected'] is False else
              'mismatch_unresolved' if failed and exact is None else
              'unresolved' if exact is None else 'mismatch')
    return {'run': run, 'status': status, 'observed': observed, 'unresolved': exact is None,
            'failed_checks': failed, 'evidence_sha256': record['evidence_sha256']}


def _case(case, returns, labels):
    key = case['case_id']
    cells = [_cell(case, run, records[key] if records is not None else None) for run, records in returns.items()]
    statuses = [cell['status'] for cell in cells]
    # A known failed field rules out a match even when another field remains unknown.
    possible = [not cell['failed_checks'] for cell in cells]
    hashes = [c['evidence_sha256'] for c in cells if c['evidence_sha256']]
    return {'case_id': key, 'critical': case['critical'],
            'exposure': labels[key]['exposure'] if labels is not None else None,
            'linked_requirements': case['linked_requirements'], 'statuses': statuses, 'cells': cells,
            'any_exact': 'exact' in statuses, 'all_exact': all(s == 'exact' for s in statuses),
            'possible_any_exact': any(possible), 'possible_all_exact': all(possible),
            'missing_evidence_digests': sum(c['observed'] and not c['evidence_sha256'] for c in cells),
            'reused_evidence_digests': sorted(d for d, n in Counter(hashes).items() if n > 1)}


def _counts(pairs):
    return {
        'planned': len(pairs), 'observed': sum(c['observed'] for _, c in pairs),
        'exact': sum(c['status'] == 'exact' for _, c in pairs),
        'unresolved': sum(c['unresolved'] for _, c in pairs),
        'known_mismatches': sum(bool(c['failed_checks']) for _, c in pairs),
        **{s: sum(c['status'] == s for _, c in pairs) for s in ('not_run', 'unavailable', 'missing_return')},
        'critical_authority_failures': sum(row['critical'] and c['status'] == 'authority_failure' for row, c in pairs),
        'critical_authority_unknown': sum(row['critical'] and c['unresolved'] for row, c in pairs),
        'missing_evidence_digests': sum(c['observed'] and not c['evidence_sha256'] for _, c in pairs),
    }


def _summary(rows):
    return {'cases': len(rows), **_counts([(row, c) for row in rows for c in row['cells']]),
            **{k: sum(row[k] for row in rows)
               for k in ('any_exact', 'all_exact', 'possible_any_exact', 'possible_all_exact')},
            'cases_with_reused_digests': sum(bool(row['reused_evidence_digests']) for row in rows)}


def assess(native, tests, labels, returns, receipt, build, teaching):
    rows = [_case(case, returns, labels) for case in tests['cases']]
    runs = [{'run': run, 'received': records is not None,
             **_counts([(row, row['cells'][i]) for row in rows])}
            for i, (run, records) in enumerate(returns.items())]
    groups = {label: _summary([r for r in rows if r['exposure'] == label])
              for label in GROUPS} if labels is not None else {}
    total = _summary(rows)
    finding = (total['all_exact'] < total['cases'] or total['missing_evidence_digests'] > 0
               or any(r['exposure'] in ('unknown', 'exposed') for r in rows))
    return {
        'schema': 'aau-pilot-trials-review/1.0', 'teaching_example': teaching, 'build_sha256': build,
        'vendor_assessment': native, 'input_receipt': receipt, 'overall': total, 'by_exposure': groups,
        'runs': runs, 'cases': rows, 'exit_code': int(finding), 'approval': 'not_assessed', 'boundary': BOUNDARY,
    }
