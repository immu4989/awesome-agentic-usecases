"""Script-free comparison of assigned cohorts with and without common workload weights."""
from html import escape

from aau_harness.pilot_flow import _range
from aau_harness.report_html import STYLE, table
from pilot_strata_demo import EXAMPLES


CSS = STYLE + """
body{max-width:960px;padding:28px clamp(1rem,4vw,3rem);background:#f9f8f4;color:#152e33}
h1{font:500 clamp(2.4rem,5vw,4.2rem)/1.08 Georgia,serif;letter-spacing:-.03em;margin:.5em 0}
h2{font-size:1.35rem}p{max-width:72ch}a{color:#075b52}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,16rem),1fr));gap:1rem}
article{padding:1rem 1.25rem;background:white;border-top:4px solid #075b52}
article h2{margin:0 0 .75rem}article strong{font:500 2rem/1.15 Georgia,serif;color:#075b52}
article p{margin:.4rem 0}.notice{border-color:#075b52}section{break-inside:avoid}
@media print{.scroll{overflow:visible}td,th{padding:4px;min-width:0}table{font-size:9pt}}
"""


def difference(contrast):
    return 'Withheld' if contrast is None else _range(contrast, difference=True)


def card(label, contrast, note):
    unit = '' if contrast is None else '<p>percentage points</p>'
    return (f'<article><h2>{label}</h2><strong>{difference(contrast)}</strong>{unit}'
            f'<p>{note}</p></article>')


def render(report, demo=None):
    analysis = report['analysis']
    original, adjusted = analysis['overall'], analysis['standardized']
    if analysis['unsupported_groups']:
        title = 'The common mix cannot be compared'
        message = ('An assigned arm is absent in ' + ', '.join(analysis['unsupported_groups']) +
                   '. No workload was removed or given a replacement rate. Check the original assignment scope.')
    elif analysis['reversal']:
        title = 'The direction reverses'
        message = ('The comparisons point in opposite directions. Inspect the distribution of work '
                   'before crediting either service. Do not select only the more favorable number.')
    elif adjusted['direction'] == 'uncertain':
        title = 'Missing outcomes could change the conclusion'
        message = ('The common-mix range touches or crosses zero. Check the missing outcomes in each '
                   'workload; the point difference among observed cases does not resolve them.')
    elif 'within_group_loss' in report['flags']:
        title = 'A workload shows a loss'
        message = ('Inspect the negative comparison below. A favorable aggregate cannot rule out '
                   'a worse outcome within an individual workload.')
    elif report['flags']:
        title = 'Inspect the unresolved comparison'
        message = 'Review the flags below alongside the original assignments and follow-up evidence.'
    else:
        title = 'The candidate leads in each workload'
        message = 'The supplied outcomes are complete. Check that cases within each workload are comparable.'
    nav = ''
    if demo:
        links = ''.join(f'<a href="{name}.html"'
                        + (' aria-current="page"' if name == demo else '') + f'>{label[0]}</a>'
                        for name, label in EXAMPLES.items())
        nav = f'<nav class="report-nav" aria-label="Synthetic examples">{links}</nav>'
    cards = card('Original assignments', original['contrast'], 'Actual workload mix in each arm.')
    cards += card('Same workload mix', adjusted, 'Both arms use the same shares of all assignments.')
    cells, comparisons = [], []
    for group in analysis['groups']:
        weight = group['weight']
        comparisons.append((group['name'], group['assigned'],
                            f"{weight['numerator']}/{weight['denominator']}", difference(group['contrast'])))
        for name, counts in group['arms'].items():
            cells.append((group['name'], name, counts['assigned'], counts['successes'], counts['failures'],
                          counts['missing'], _range(counts) if counts['assigned'] else 'No assignments'))
    weights = table('Workload contrasts and their weights', ['Workload', 'Assigned', 'Weight', 'Difference (points)'],
                    comparisons)
    outcomes = table('Success by workload and original arm',
                     ['Workload', 'Arm', 'Assigned', 'Success', 'Failure', 'Missing', 'Rate'], cells)
    flags = ', '.join(item.replace('_', ' ') for item in report['flags']) or 'No configured flags'
    label = 'Synthetic example · ' + EXAMPLES[demo][0] if demo else 'Offline review · Original assignments'
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; '
            'base-uri \'none\'; form-action \'none\'">'
            f'<title>{title} · Workload review</title><style>{CSS}</style></head><body><main>'
            f'<p class="eyebrow">{label}</p><h1>{title}</h1><p>{escape(message)}</p>{nav}'
            '<p>Success rate difference: candidate minus comparator. Positive favors the candidate.</p>'
            f'<div class="grid">{cards}</div><section><h2>Which workloads changed the picture?</h2>'
            '<p>Weight = assignments in this workload across both arms divided by all assignments. '
            'Multiply each workload difference by its weight, then add the results. For a range, '
            f'combine the lower and upper endpoints separately.</p>{weights}</section>'
            '<section><h2>Who is missing?</h2><p>Each rate uses all assignments. Treat every missing outcome '
            'as a failure for the lower rate and a success for the upper rate. For the lowest difference, '
            'subtract the highest comparator rate from the lowest candidate rate; reverse for the highest. '
            f'Values shown are rounded. The direction uses exact fractions.</p>{outcomes}</section>'
            f'<section><h2>What to check next</h2><p class="notice">{flags}.</p>'
            f'<p>{escape(report["boundary"])}</p></section></main></body></html>').encode()
