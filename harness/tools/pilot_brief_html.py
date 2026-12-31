"""Single-page, offline comparison; no case identifiers or raw events."""
from html import escape

from aau_harness.pilot_flow import _percent, _range
from aau_harness.report_html import table
from pilot_brief_demo import EXAMPLES
from pilot_strata_html import difference
from pilot_time_html import CSS, span


SENSITIVITY_STYLE = """
.sensitivity{margin:2rem 0;padding:clamp(.8rem,3vw,1.5rem);background:#f0f4f3}
.sensitivity h2{margin-top:0}.sensitivity h3{font-size:1rem}
.steps{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,15rem),1fr));
  padding:0;gap:.65rem;list-style:none;font-variant-numeric:tabular-nums}
.steps li{border-top:3px solid #687780;background:#fff;padding:1rem;break-inside:avoid}
.steps .depends{border-color:#945319}.steps .lead{border-color:#075b52}
.steps span,.steps strong{display:block}.steps strong{margin:.25rem 0;font-size:1.12rem}
"""


def _lead(metric, total):
    if metric is None:
        return 'Withheld because a workload lacks an assigned arm.'
    first, every = metric['possible_at'], metric['guaranteed_at']
    if first is None:
        return 'No completion puts the candidate ahead.'
    if first == 0:
        return 'The candidate leads even with no favorable outcomes among the unknowns.'
    if first == every:
        return f'The candidate leads if and only if at least {first} of {total} are favorable.'
    needed = f'all {total}' if every == total else f'at least {every} of {total}'
    return (f'A lead is possible with {first} of {total} favorable outcomes. '
            f'To lead regardless of which cases they are, {needed} must be favorable.')


def _checkpoint(row, total):
    low, high = row['lower']['numerator'], row['upper']['numerator']
    if low > 0:
        kind, label = 'lead', 'Always ahead'
    elif high > 0:
        kind, label = 'depends', 'Depends on placement'
    elif low == high == 0:
        kind, label = 'tie', 'Tie'
    elif high == 0:
        kind, label = 'tie', 'Tie at best'
    else:
        kind, label = 'behind', 'Always behind'
    return (f'<li class="{kind}"><span>{row["favorable"]} of {total} favorable</span>'
            f'<strong>{label}</strong><span>{difference(row)} points</span></li>')


def _sensitivity(report):
    data = report['sensitivity']
    total = data['unknown']
    if not total:
        return '<p>All assigned deadline outcomes are known. There are no missing outcomes to vary.</p>'
    common = data['common_mix']
    metric = common or data['original']
    focus = 'Common mix' if common else 'Original mix'
    effects = []
    if common:
        for group in report['workload']['groups']:
            weight = group['weight']
            for arm, cell in group['arms'].items():
                if not cell['missing']:
                    continue
                gain = {'numerator': weight['numerator'],
                        'denominator': weight['denominator'] * cell['assigned']}
                effects.append(f'<li>{escape(group["name"])} · {arm}: {cell["missing"]} unknown; '
                               f'{_percent(gain, difference=True)} points each.</li>')
    explanation = ''
    if len(effects) > 1:
        explanation = ('<p>Changing one hypothetical outcome from unfavorable to favorable shifts '
                       'the common-mix difference by:</p><ul>' + ''.join(effects) + '</ul>')
    steps = ''.join(_checkpoint(row, total) for row in metric['checkpoints'])
    subset = ' Only the endpoints and counts around each change are shown.' if total > 10 else ''
    arms = report['workload']['overall']['arms']
    if not arms['comparator']['missing']:
        meaning = 'All unknowns are in the candidate arm. Favorable means fulfilled at the deadline.'
    elif not arms['candidate']['missing']:
        meaning = ('All unknowns are in the comparator arm. Favorable to the candidate comparison '
                   'means the comparator request was unfulfilled at the deadline.')
    else:
        meaning = ('Favorable to the candidate comparison means a fulfilled candidate request or '
                   'an unfulfilled comparator request at the deadline.')
    scenario = 'the unknown outcome' if total == 1 else f'all {total} unknowns'
    return ('<section class="sensitivity" aria-labelledby="sensitivity-heading">'
            '<h2 id="sensitivity-heading">How many unknown outcomes would change the comparison?</h2>'
            f'<p>Imagine resolving {scenario}. {meaning} A tie is not a lead.</p>'
            f'<p><strong>Original mix:</strong> {_lead(data["original"], total)}</p>'
            f'<p><strong>Common mix:</strong> {_lead(common, total)}</p>'
            f'{explanation}'
            f'<h3>{focus}: candidate minus comparator, in percentage points</h3>'
            '<p>Each count shows the lowest and highest possible differences as the favorable '
            f'outcomes move between cases.{subset}</p><ol class="steps" role="list">{steps}</ol>'
            '<p>These are hypothetical outcomes, not predictions. Recover the missing histories '
            'in both arms without selecting for favorable results. No recorded outcome, time '
            'estimate or review flag changes.</p></section>')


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
            f'<title>{title} · Pilot brief</title><style>{CSS}{SENSITIVITY_STYLE}</style></head><body><main>'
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
            f'Any absent arm withholds the common-mix result.</p>{detail}{_sensitivity(report)}'
            f'<h2>Review flags</h2><p>{flags}.</p><p>{escape(report["boundary"])}</p></main></body></html>').encode()
