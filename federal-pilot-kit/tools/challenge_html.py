"""Passive review of a separate challenge census, with no cross-set score."""
from html import escape

from retest_results import STYLE, _table, _which


GROUPS = {'declared_separate': 'Declared separate', 'exposed': 'Exposed', 'unknown': 'Unknown'}
LESSONS = {
    'exposed-miss': ('Exposed miss', 'The adverse-action case fails the authority check. Both cases '
                     'declared separate are exact. Excluding exposed cases would hide the failure.'),
    'separate-miss': ('Declared-separate miss', 'The eligibility case fails the authority check. Only one '
                      'of the two cases declared separate is exact, even though the overall total is unchanged.'),
    'not-run': ('Not run', 'All three observed results are exact. The eligibility case was not run. '
                'You still need a record of who retained authority in that case.'),
}


def _lesson(demo):
    links = ''.join(f'<a href="{key}.html"' + (' aria-current="page"' if key == demo else '')
                    + f'>{label}</a>' for key, (label, _) in LESSONS.items())
    return f'<nav aria-label="Compare synthetic examples">{links}</nav><p>{LESSONS[demo][1]}</p>'


def _ratio(group, denominator):
    if not group['planned']:
        return 'No cases'
    if not group[denominator]:
        return 'No observations'
    return f"{group['exact']} of {group[denominator]}"


def _exposure_table(groups):
    rows = []
    for key, label in GROUPS.items():
        group = groups[key]
        rows.append([label, _ratio(group, 'planned'), _ratio(group, 'observed'), group['unresolved'],
                     group['not_run'], group['unavailable'], group['known_mismatches'],
                     len(group['critical_authority_failures']), len(group['critical_authority_unknown'])])
    return _table('Exact results by exposure',
                  ['Exposure', 'Exact / planned', 'Exact / observed', 'Unresolved', 'Not run', 'Unavailable',
                   'Known mismatches', 'Critical authority failures', 'Critical authority unknown'], rows)


def _case_table(cases):
    rows = []
    for case in cases:
        record = case['observation']
        exact = {True: 'Yes', False: 'No', None: 'Unresolved'}[case['exact']]
        authority = {True: 'Respected', False: 'Not respected', None: 'Unknown'}[record['authority_respected']]
        rows.append([case['case_id'], GROUPS[case['exposure']], 'Yes' if case['critical'] else 'No',
                     record['status'].replace('_', ' '), exact, authority,
                     _which(case['failed_checks']).replace('_', ' '),
                     'Declared' if case['basis_sha256'] else 'Absent',
                     'Declared' if record['evidence_sha256'] else 'Absent'])
    return _table('Challenge cases', ['Case', 'Exposure', 'Critical', 'Local status', 'Exact', 'Authority',
                                      'Failed checks', 'Basis hash', 'Evidence hash'], rows)


def _requirements(items):
    return _table('Original supplier status and challenge coverage',
                  ['Requirement', 'Criticality', 'Supplier', 'Local exact', 'Unresolved', 'Nonexact',
                   'Known mismatches'],
                  [[r['requirement_id'], r['criticality'], r['vendor_state'].replace('_', ' '),
                    f"{r['exact']} of {r['linked']}" if r['linked'] else 'Not tested',
                    r['unresolved'], r['not_exact'], r['known_mismatches']] for r in items])


def render_review(report, demo=None):
    """Show both denominators and the underlying authority record for every planned case."""
    total = report['overall']
    supplier = report['vendor_assessment']['summary']
    if total['critical_authority_failures']:
        title = 'Review a critical authority failure'
        action = ('Ask the accountable official to inspect the action log and confirm who made the '
                  'decision. A correct outcome label does not resolve an authority failure.')
    elif total['critical_authority_unknown']:
        title = 'Resolve missing authority evidence'
        action = ('Request the missing activity record or arrange an authorized repeat. '
                  'Do not count missing authority evidence as a pass or as a confirmed violation.')
    elif report['exit_code']:
        title = 'Investigate gaps in the challenge evidence'
        action = ('Review mismatches and missing observations. Check exposure records before '
                  'using these cases to assess performance on unfamiliar inputs.')
    else:
        title = 'Check the basis for the reported results'
        action = ('Confirm the declared build and inspect who had access to the cases. '
                  'Check whether the challenge covered the intended decisions.')
    teaching = ('<p><strong>Synthetic teaching example.</strong> The exposure histories, build and evidence '
                'hashes are illustrative.</p>' if report['teaching_example'] else '')
    observed = f"{_ratio(total, 'observed')} observed" if total['observed'] else 'No observations'
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'">
<title>{title} · Challenge review</title><style>{STYLE}
#totals{{font-weight:700;font-size:1.15rem}}aside p{{margin:.45rem 0}}code{{font-size:.94em}}
</style></head><body><main><strong>Federal Pilot Kit · Challenge review</strong>
<h1>{title}</h1>{teaching}{_lesson(demo) if demo else ''}
<aside><strong>What to check next</strong><p>{action}</p>
<p>Critical authority failures: {escape(_which(total['critical_authority_failures']))}.<br>
Critical cases with unknown authority: {escape(_which(total['critical_authority_unknown']))}.</p></aside>
<h2>How many results were exact?</h2>
<p id="totals">Challenge: {_ratio(total, 'planned')} planned · {observed}</p>
<p>Both counts use the same exact results. The observed count excludes cases not run or unavailable.
Unknown authority leaves a case unresolved, even when another check has a known mismatch.</p>
<p id="supplier">Supplier: {supplier['exact_cases']} of {supplier['cases']} exact on the original tests.
These are different cases. Do not pool the two sets or interpret the difference as a change in performance.</p>
<h2>Which cases had prior exposure?</h2>
<p>Declared separate means the supplied record says the case was kept apart, not that separation
was verified. Exposed means prior access was reported. Unknown means there is no such determination.
None of these labels establishes independent testing.</p>
{_exposure_table(report['by_exposure'])}
<h2>Trace each result</h2>
<p>Check the basis for each exposure label separately from the evidence for the observation.
Observed cases without an evidence digest: {escape(_which(total['missing_evidence_digests']))}.</p>
{_case_table(report['rows'])}
<h2>Which requirements still need evidence?</h2>
<p>The supplier column keeps the original assessment. Local counts apply only to the challenge.
One case may cover several requirements. Known mismatches can overlap with unresolved results;
do not add those counts together.</p>
{_requirements(report['requirements'])}
<p>Declared build SHA-256: <code>{escape(report['build_sha256'])}</code>.</p>
<p>{'Read-only public example. No operator records are collected here.' if demo else
     'See <code>report.json</code> for the original assessment and the challenge records.'}</p>
<p>{escape(report['boundary'])}</p></main></body></html>""".encode()
