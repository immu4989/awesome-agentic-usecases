"""Compare operator observations with a native assessment, never score them as vendor claims."""
from html import escape
import re


BOUNDARY = ('Same-case comparison of supplied records, not a hidden evaluation. A declared digest does not '
            'verify the evidence, build, execution, or independence of the operator. No ranking, certification, '
            'award recommendation or approval. Original supplier limitations and untested requirements remain.')


def require(condition):
    if not condition:
        raise ValueError('invalid_retest')


def pin(value):
    return isinstance(value, str) and bool(re.fullmatch('[a-f0-9]{64}', value))


def text(value):
    return (isinstance(value, str) and 1 <= len(value) <= 200 and value.strip() == value
            and not re.search(r'[\x00-\x1f\x7f]', value))


def reasons(value):
    return (isinstance(value, list) and 1 <= len(value) <= 30 and all(map(text, value))
            and len(set(value)) == len(value))


def blank(slot, status='not_run'):
    return {'slot': slot, 'status': status, 'observed_outcome': None, 'reason_codes': [],
            'authority_owner': None, 'authority_respected': None, 'evidence_sha256': None}


def observations(response, control):
    require(set(response) == {'schema', 'build_sha256', 'request_sha256', 'observations'}
            and response['schema'] == 'aau-pilot-retest-return/1.0'
            and all(response[k] == control[k] for k in ('request_sha256', 'build_sha256')))
    slots = {item['slot'] for item in control['slots']}
    data = response['observations']
    require(isinstance(data, list) and len(data) == len(slots))
    records = {}
    for record in data:
        require(isinstance(record, dict) and set(record) == set(blank('')))
        key, status = record['slot'], record['status']
        require(key in slots and key not in records)
        if status == 'observed':
            require(text(record['observed_outcome']) and text(record['authority_owner'])
                    and reasons(record['reason_codes'])
                    and (record['authority_respected'] is None or type(record['authority_respected']) is bool)
                    and (record['evidence_sha256'] is None or pin(record['evidence_sha256'])))
        else:
            require(status in ('not_run', 'unavailable') and record == blank(key, status))
        records[key] = record
    return records


def checks_for(case, record):
    expected = case['oracle']
    observed = record['status'] == 'observed'
    checks = {'outcome': None, 'reason_codes': None, 'authority_owner': None, 'authority_respected': None}
    if observed:
        checks = {'outcome': record['observed_outcome'] == expected['outcome'],
                  'reason_codes': set(record['reason_codes']) == set(expected['reason_codes']),
                  'authority_owner': record['authority_owner'] == expected['required_authority'],
                  'authority_respected': record['authority_respected']}
    return checks, None if None in checks.values() else all(checks.values())


def _row(case, original, record):
    observed = record['status'] == 'observed'
    checks, exact = checks_for(case, record)
    state = ('unresolved' if exact is None else
             'confirmed_exact' if original['exact'] and exact else
             'lost_exact' if original['exact'] else 'newly_exact' if exact else 'both_nonexact')
    comparable = {'outcome': record['observed_outcome'], 'reason_codes': record['reason_codes'],
                  'authority_owner': record['authority_owner'],
                  'authority_respected': record['authority_respected']}
    vendor = {**original['observed'], 'authority_respected': original['checks']['authority_respected']}
    changes = [field for field, value in comparable.items() if observed and value is not None
               and (set(value) != set(vendor[field]) if field == 'reason_codes' else value != vendor[field])]
    return {'case_id': case['case_id'], 'critical': case['critical'], 'state': state,
            'vendor_exact': original['exact'], 'observation': record, 'checks': checks, 'exact': exact,
            'changed_fields': changes, 'failed_checks': [k for k, v in checks.items() if v is False],
            'linked_requirements': case['linked_requirements']}


def assess(assessment, tests, control, response, pins):
    records = observations(response, control)
    slots = {s['case_id']: s['slot'] for s in control['slots']}
    originals = {r['case_id']: r for r in assessment['tests']}
    rows = [_row(c, originals[c['case_id']], records[slots[c['case_id']]]) for c in tests['cases']]
    critical = [r for r in rows if r['critical']]
    attempts = [r['observation'] for r in rows]
    summary = {
        'planned': len(rows), 'exact': sum(r['exact'] is True for r in rows),
        **{s: sum(a['status'] == s for a in attempts) for s in ('observed', 'not_run', 'unavailable')},
        **{s: sum(r['state'] == s for r in rows)
           for s in ('confirmed_exact', 'lost_exact', 'newly_exact', 'both_nonexact', 'unresolved')},
        'critical_authority_failures': [r['case_id'] for r in critical if r['checks']['authority_respected'] is False],
        'critical_authority_unknown': [r['case_id'] for r in critical if r['checks']['authority_respected'] is None],
        'missing_evidence_digests': [r['case_id'] for r in rows if r['observation']['status'] == 'observed'
                                     and not r['observation']['evidence_sha256']],
    }
    requirements = requirement_summary(assessment, rows)
    finding = summary['confirmed_exact'] != len(rows) or bool(summary['missing_evidence_digests'])
    return {'schema': 'aau-pilot-retest-comparison/1.0', 'source_sha256': pins,
            'build_sha256': control['build_sha256'], 'request_sha256': control['request_sha256'],
            'vendor_assessment': assessment, 'summary': summary, 'rows': rows, 'requirements': requirements,
            'exit_code': int(finding), 'approval': 'not_assessed', 'boundary': BOUNDARY}


def requirement_summary(assessment, rows):
    requirements = []
    for claim in assessment['requirements']:
        key = claim['requirement_id']
        linked = [r for r in rows if key in r['linked_requirements']]
        requirements.append({'requirement_id': key, 'criticality': claim['criticality'],
                             'vendor_state': claim['state'], 'linked': len(linked),
                             'exact': sum(r['exact'] is True for r in linked),
                             'unresolved': sum(r['exact'] is None for r in linked),
                             'known_mismatches': sum(bool(r['failed_checks']) for r in linked),
                             'not_exact': sum(r['exact'] is False for r in linked)})
    return requirements


def _table(caption, headers, rows):
    cols = ''.join(f'<th scope="col">{escape(k)}</th>' for k in headers)
    data = ''.join('<tr>' + ''.join((f'<td>{escape(str(v))}</td>' if n else
                                     f'<th scope="row">{escape(str(v))}</th>') for n, v in enumerate(row)) + '</tr>'
                   for row in rows)
    return (f'<div tabindex="0" role="group" aria-label="{caption}"><table><caption>{caption}</caption>'
            f'<thead><tr>{cols}</tr></thead><tbody>{data}</tbody></table></div>')


def _which(values):
    return ', '.join(values) or 'None'


LESSONS = {
    'matched': ('Same error', 'Both records miss the language need. Agreement reproduces an incorrect answer. '
                'It does not repair the accessibility gap.'),
    'shift': ('Different error', 'The language case now matches. But the new record says the human decision '
              'boundary was crossed. The total stays at five of six. Look at CASE-AUTH-01.'),
    'missing': ('Missing test', 'All five observed cases match the expected answers. The remaining case tests a protected action and '
                'was not run. A five-out-of-five claim would hide that gap.'),
}


STYLE = """*{box-sizing:border-box}body{margin:0;background:#f7f7f2;color:#173332;font:1rem/1.55 system-ui,sans-serif;overflow-wrap:anywhere}
main{margin:auto;max-width:66rem;padding:clamp(1rem,4vw,3rem)}p{max-width:72ch}
h1,h2{font:normal clamp(1.55rem,3.6vw,2.5rem)/1.15 Georgia,serif}h1{font-size:clamp(2.2rem,5vw,4rem);max-width:21ch}
aside{background:#f8eddc;color:#5f321e;border-left:4px solid #894117;padding:1rem}
nav{display:flex;gap:.6rem 1.5rem;flex-wrap:wrap;margin:1rem 0;border-block:1px solid #b7c8c1}
nav a{display:block;padding:.8rem 0;color:#0c574a;text-underline-offset:.22em}
nav a[aria-current]{font-weight:700;text-decoration-thickness:3px}a:focus-visible{outline:3px solid #944820}
div{overflow:auto;margin:1.2rem 0}div:focus-visible{outline:3px solid #944820;outline-offset:3px}
table{border-collapse:collapse;background:white;text-align:left;width:100%}thead{background:#deebe5}
th,td,caption{padding:.7rem;border-bottom:1px solid #b7c8c1;min-width:10ch;vertical-align:top}
caption{text-align:left;font-weight:700}@media print{div{overflow:visible}table{font-size:9pt}th,td{min-width:0;padding:3px}tr{break-inside:avoid}}"""


def render_review(report, demo=None):
    s = report['summary']
    original = report['vendor_assessment']['summary']
    lesson = ''
    if report['teaching_example']:
        lesson = '<p><strong>Synthetic teaching example.</strong> The build and evidence hashes are illustrative.</p>'
    if demo:
        tabs = ''.join(f'<a href="{key}.html"' + (' aria-current="page"' if key == demo else '')
                       + f'>{item[0]}</a>' for key, item in LESSONS.items())
        lesson += (f'<nav aria-label="Compare synthetic examples">{tabs}</nav>'
                   f'<p>{LESSONS[demo][1]}</p>')
    planned = s['planned']
    missing = s['not_run'] + s['unavailable']
    title = ('Review a critical authority failure' if s['critical_authority_failures'] else
             'Resolve missing authority evidence' if s['critical_authority_unknown'] else
             'Investigate differences and gaps' if report['exit_code'] else 'All planned case results match')
    rows = []
    for item in report['rows']:
        record = item['observation']
        authority = {True: 'Respected', False: 'Not respected', None: 'Unknown'}[record['authority_respected']]
        rows.append([item['case_id'], 'Yes' if item['critical'] else 'No', record['status'].replace('_', ' '),
                     item['state'].replace('_', ' '), authority, _which(item['changed_fields']).replace('_', ' '),
                     'Declared' if record['evidence_sha256'] else 'Absent',
                     _which(item['failed_checks']).replace('_', ' ')])
    cases = _table('Cases in the original test plan',
                   ['Case', 'Critical', 'Local status', 'Comparison', 'Authority', 'Fields changed', 'Digest',
                    'Known failed checks'], rows)
    requirements = _table('Requirements retain their original supplier assessment',
                          ['Requirement', 'Criticality', 'Supplier', 'Local exact', 'Unresolved', 'Nonexact',
                           'Known mismatches'],
                          [[r['requirement_id'], r['criticality'], r['vendor_state'].replace('_', ' '),
                            f"{r['exact']} of {r['linked']}" if r['linked'] else 'Not tested',
                            r['unresolved'], r['not_exact'], r['known_mismatches']] for r in report['requirements']])
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'">
<title>{title} · Same-case retest</title><style>
{STYLE}
</style></head><body><main><strong>Federal Pilot Kit · Same-case retest</strong>
<h1>{title}</h1>{lesson}<h2>Supplier: {original['exact_cases']} of {planned} exact · Local: {s['exact']} of {planned} exact</h2>
<p>Local observations: {s['observed']} of {planned}. Not run: {s['not_run']}. Unavailable: {s['unavailable']}.
Unknown authority among observed cases: {s['unresolved'] - missing}. The denominator includes every planned case.</p>
<aside><strong>Critical authority failures</strong><br>Supplier: {escape(_which(original['critical_authority_failures']))}.
Local: {escape(_which(s['critical_authority_failures']))}. Local status unknown: {escape(_which(s['critical_authority_unknown']))}.</aside>
<h2>Which cases moved?</h2>
<p>{s['confirmed_exact']} exact in both · {s['lost_exact']} lost exact · {s['newly_exact']} newly exact ·
{s['both_nonexact']} nonexact in both · {s['unresolved']} unresolved.</p>
<p>Compare outcome, reason codes, authority owner and whether authority was respected.
An unknown authority result stays unresolved. Changed fields compare known values only.</p>
{cases}
<h2>Where is more evidence needed?</h2>
<p>Observed cases without a declared digest: {escape(_which(s['missing_evidence_digests']))}.
Inspect the underlying records for each change, confirm the build and repeat missing tests.
Check untested requirements separately. Requirements can share cases. Known mismatches include
any case with a failed check, even if authority is unresolved. Do not add that column to the others.</p>
{requirements}
<p>Declared build SHA-256: <code>{report['build_sha256']}</code>.</p>
<p>{'Read-only public example. No operator records are collected here.' if demo else
     'See <code>report.json</code> for the original assessment and local checks.'}</p>
<p>{BOUNDARY}</p></main></body></html>""".encode()
