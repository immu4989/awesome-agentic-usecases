"""Single-page, offline comparison; no case identifiers or raw events."""
from html import escape

from aau_harness.pilot_flow import _range
from aau_harness.report_html import table
from pilot_brief_demo import EXAMPLES
from pilot_strata_html import difference
from pilot_time_html import CSS, span


def render(report, demo=None):
    workloads, times = report['workload'], report['time']
    common = workloads['standardized']
    clock = times['contrast']
    if common is None:
        title = 'One workload has no comparison'
        question = 'Which arm is absent? Do not drop the workload, substitute a zero or redistribute its weight.'
    elif workloads['reversal']:
        title = 'The headline changes with the workload'
        question = 'Check who received the easier cases. What explains the differences inside each workload?'
    elif report['flags']:
        title = 'The headline needs further review'
        question = 'Inspect missing outcomes, assignment changes and any loss within a workload before drawing conclusions.'
    else:
        title = 'The comparisons point in the same direction'
        question = 'Check classification, source coverage and case comparability. Agreement does not establish causation.'
    if clock['direction'] == 'longer':
        question += ' Trace the longer periods without recorded fulfillment, including any reopenings.'
    nav = ''
    if demo:
        links = ''.join(f'<a href="{key}.html"' + (' aria-current="page"' if key == demo else '')
                        + f'>{label}</a>' for key, label in EXAMPLES.items())
        nav = f'<nav class="report-nav" aria-label="Synthetic comparisons">{links}</nav>'
    views = [('Deadline difference', difference(report['endpoint_contrast']), 'points · higher favors candidate'),
             ('Same workload mix', difference(common), 'points · higher favors candidate' if common else 'missing arm'),
             ('Mean time unfulfilled', span(clock, signed=True), 'per assignment · lower favors candidate')]
    cards = ''.join(f'<article><h2>{label}</h2><strong>{value}</strong><p>{hint}</p></article>'
                    for label, value, hint in views)
    totals = []
    for arm, counts in workloads['overall']['arms'].items():
        totals.append((arm, counts['assigned'], counts['successes'], counts['missing'], _range(counts),
                       span(times['arms'][arm], 'mean_')))
    assigned = table('All original assignments', ['Arm', 'Assigned', 'Fulfilled', 'Unknown', 'Rate', 'Mean time'], totals)
    groups = []
    for group in workloads['groups']:
        cells = []
        for counts in group['arms'].values():
            cells.append(f"{counts['successes']}/{counts['assigned']} · {counts['missing']} unknown"
                         if counts['assigned'] else 'No assignments')
        weight = group['weight']
        groups.append((group['name'], f"{weight['numerator']}/{weight['denominator']}", *cells,
                       difference(group['contrast'])))
    detail = table('Workload breakdown: fulfilled / assigned',
                   ['Workload', 'Weight', 'Candidate', 'Comparator', 'Difference (points)'], groups)
    flags = ', '.join(flag.replace('_', ' ') for flag in report['flags']) or 'No configured flags'
    label = 'Synthetic example · ' + EXAMPLES[demo] if demo else 'Local pilot comparison'
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; '
            'base-uri \'none\'; form-action \'none\'">'
            f'<title>{title} · Pilot brief</title><style>{CSS}</style></head><body><main>'
            f'<p class="eyebrow">{label}</p><h1>{title}</h1>{nav}'
            f'<p>One {report["follow_up_days"]}-day follow-up window per assignment. Candidate minus comparator. '
            'The first two comparisons concern fulfillment at the deadline. The third uses elapsed time '
            f'at the original workload mix.</p><div class="grid">{cards}</div>'
            f'<h2>What to ask</h2><p class="notice">{question}</p>{assigned}'
            '<p>Fulfillment counts only if it still holds at the deadline. Time includes every interval '
            'before fulfillment or after reopening (d = 24-hour days, s = seconds). Missing histories '
            'retain the full range. Values shown are rounded.</p>'
            '<h2>What changed when the mix changed?</h2><p>Use the pooled share of all assignments in each '
            'workload as the same weight in both arms. Combine the differences with those weights. '
            f'Any absent arm withholds the common-mix result.</p>{detail}'
            f'<h2>Review flags</h2><p>{flags}.</p><p>{escape(report["boundary"])}</p></main></body></html>').encode()
