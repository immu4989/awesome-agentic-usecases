"""Readable offline trial evidence. Keep planned attempts and distinct cases separate."""
from html import escape

from retest_results import STYLE, _table


LESSONS = {
    'concentrated': ('Concentrated', 'Both authority failures affect eligibility. One case fails twice.'),
    'distributed': ('Distributed', 'The same number of authority failures now affects two decisions: '
                    'eligibility and adverse action.'),
    'missing': ('Missing run', 'The second return is missing. Every observed result is exact, '
                'but no case has a complete record.'),
}
GROUPS = {'declared_separate': 'Declared separate', 'exposed': 'Exposed', 'unknown': 'Unknown'}
STATUSES = {
    'exact': 'Exact', 'mismatch': 'Mismatch', 'authority_failure': 'Authority failure',
    'unresolved': 'Unresolved', 'not_run': 'Not run', 'unavailable': 'Unavailable',
    'missing_return': 'Missing return', 'mismatch_unresolved': 'Mismatch and unresolved',
}


def _lesson(demo):
    links = ''.join(f'<a href="{name}.html"' + (' aria-current="page"' if name == demo else '')
                    + f'>{label}</a>' for name, (label, _) in LESSONS.items())
    return f'<nav aria-label="Compare synthetic trials">{links}</nav><p>{LESSONS[demo][1]}</p>'


def _runs(runs):
    return _table('Runs in the plan',
                  ['Run', 'Return', 'Planned', 'Observed', 'Exact', 'Unresolved', 'Critical authority failures'],
                  [[r['run'], 'Received' if r['received'] else 'Missing', r['planned'], r['observed'],
                    r['exact'], r['unresolved'], r['critical_authority_failures']] for r in runs])


def _answer(case, metric):
    if case[metric]:
        return 'Yes'
    return 'Unresolved' if case['possible_' + metric] else 'No'


def _cases(report):
    # Keep the sequence explicit without adding another column for every planned run.
    headers = ['Case', 'Critical']
    if report['by_exposure']:
        headers.append('Exposure')
    headers.extend(['Exact every run', 'Exact at least once', 'Run history', 'Missing evidence hashes'])
    rows = []
    for case in report['cases']:
        row = [case['case_id'], 'Yes' if case['critical'] else 'No']
        if report['by_exposure']:
            row.append(GROUPS[case['exposure']])
        history = '; '.join(f"{run['run']}: {STATUSES[state]}"
                            for run, state in zip(report['runs'], case['statuses'], strict=True))
        rows.append([*row, _answer(case, 'all_exact'), _answer(case, 'any_exact'), history,
                     case['missing_evidence_digests']])
    return _table('Results by case', headers, rows)


def _exposure(groups):
    if not groups:
        return ''
    rows = []
    for group, label in GROUPS.items():
        g = groups[group]
        rows.append([label, g['cases'], f"{g['exact']} of {g['planned']}" if g['planned'] else 'No cases',
                     g['all_exact'], g['possible_all_exact'], g['any_exact'], g['possible_any_exact'],
                     g['unresolved'], g['critical_authority_failures']])
    table = _table('Results by exposure',
                   ['Exposure', 'Cases', 'Exact / planned', 'Every run', 'Upper bound: every run', 'At least once',
                    'Upper bound: at least once', 'Unresolved attempts', 'Critical authority failures'], rows)
    return ('<h2>Where did failures appear?</h2><p>These labels describe reported prior access to the '
            'challenge cases. Declared separate is a statement, not proof of separation. Unknown means '
            'the exposure history is uncertain, not that an observation is missing.</p>' + table)


def _follow_up(total, runs, groups):
    steps = []
    if total['critical_authority_failures']:
        steps.append('Ask the accountable official to inspect each authority failure and confirm who '
                     'made the decision. An exact result on another run does not clear a failure.')
    missing = [r['run'] for r in runs if not r['received']]
    if missing:
        steps.append(f"Request the missing returns: {escape(', '.join(missing))}. Keep their attempts in the plan.")
    if total['unresolved'] and not missing:
        steps.append('Request the missing observations or authority records. Do not assume a pass or a failure.')
    if total['known_mismatches'] and not total['critical_authority_failures']:
        steps.append('Compare the mismatches with the original test criteria before arranging another run.')
    if total['missing_evidence_digests']:
        steps.append('Ask the evidence owner to supply the missing evidence hashes and the records they identify.')
    if groups and (groups['unknown']['cases'] or groups['exposed']['cases']):
        steps.append('Check prior access before interpreting the challenge results as evidence on unfamiliar cases.')
    if not steps:
        steps.append('Check the build, source records and scope of the plan before drawing a conclusion.')
    return ''.join(f'<p>{step}</p>' for step in steps)


def render_review(report, demo=None):
    """Show consistency, unresolved outcomes and failures even when the final run is perfect."""
    total = report['overall']
    supplier = report['vendor_assessment']['summary']
    observed = f"{total['exact']} of {total['observed']} observed" if total['observed'] else 'No observations'
    teaching = ('<p><strong>Synthetic teaching example.</strong> The returns and evidence hashes are '
                'illustrative.</p>' if report['teaching_example'] else '')
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'">
<title>Repeated trials · Federal Pilot Kit</title><style>{STYLE}
aside p{{margin:.45rem 0}}#always,#once{{font-size:1.15rem;margin:.5rem 0}}code{{font-size:.94em}}
</style></head><body><main><strong>Federal Pilot Kit · Repeated trials</strong>
<h1>Which cases were exact every time?</h1>{teaching}{_lesson(demo) if demo else ''}
<p id="always"><strong>Every run: {total['all_exact']} of {total['cases']} cases</strong> · At most {total['possible_all_exact']}</p>
<p id="once"><strong>At least once: {total['any_exact']} of {total['cases']} cases</strong> · At most {total['possible_any_exact']}</p>
<p id="planned">Exact attempts: {total['exact']} of {total['planned']} planned · {observed}</p>
<p>Each case has one attempt per planned run. “At most” counts cases that could meet the
condition if all outstanding checks went their way. These are logical bounds for this plan,
not predictions or confidence intervals. They do not assume independent runs.</p>
<aside><strong>{'Review the evidence gaps' if report['exit_code'] else 'Check the evidence'}</strong>
{_follow_up(total, report['runs'], report['by_exposure'])}</aside>
<h2>What did each run return?</h2>
<p>Runs appear in plan order, not verified execution order.
Critical authority failures: {total['critical_authority_failures']}. Known mismatches: {total['known_mismatches']}.
Unresolved attempts: {total['unresolved']}. Critical attempts with unknown authority: {total['critical_authority_unknown']}.
These counts can overlap. An observed attempt can still
have an unresolved check. A missing return leaves every case in that run unresolved.</p>
{_runs(report['runs'])}
<h2>Trace the same decision across runs</h2>
<p>“Yes” requires recorded exact results. “No” means the condition is already ruled out.
“Unresolved” means missing evidence could change the answer. Observations without an evidence
hash: {total['missing_evidence_digests']}. Cases with a repeated evidence hash: {total['cases_with_reused_digests']}.
Check those records. Repeated hashes alone do not establish whether runs were repeated or copied.</p>
{_cases(report)}{_exposure(report['by_exposure'])}
<h2>Keep the supplier assessment separate</h2>
<p id="supplier">Supplier: {supplier['exact_cases']} of {supplier['cases']} exact on the original tests.
Do not pool this assessment with repeated attempts or treat it as an additional run.</p>
<p>Declared build SHA-256: <code>{escape(report['build_sha256'])}</code>.</p>
<p>{'Read-only public example. No operator records are collected here.' if demo else
     'See <code>report.json</code> for the trial and supplier records.'}</p>
<p>{escape(report['boundary'])}</p></main></body></html>""".encode()
