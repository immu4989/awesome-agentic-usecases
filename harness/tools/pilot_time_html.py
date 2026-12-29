"""Script-free timing report. Keep the point-in-time endpoint visible beside duration."""
from html import escape

from aau_harness.pilot_flow import _range
from aau_harness.pilot_window import DAY
from aau_harness.report_html import STYLE, table
from pilot_time_demo import EXAMPLES


CSS = STYLE + """
body{background:#fcfaf6;color:#162f37;max-width:940px;padding:28px clamp(1rem,4vw,3rem)}
h1{font:500 clamp(2.2rem,5vw,4rem)/1.1 Georgia,serif;letter-spacing:-.025em;margin:.5em 0}
h2{line-height:1.2;font-size:1.35rem}p{max-width:70ch}a{color:#075b52}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,17rem),1fr));gap:1rem}
article{padding:1.2rem;background:white;border-top:4px solid #075b52}
article h2{margin:0 0 .8rem}article strong{font:500 2.1rem/1.2 Georgia,serif;color:#075b52}
.notice{background:#eff4ef;border-color:#075b52}
@media print{th,td{min-width:0;padding:3px}table{font-size:9pt}}
"""


def days(value, signed=False):
    if isinstance(value, dict):
        value = value['numerator'] / value['denominator']
    if value and abs(value) < DAY / 10000:
        amount = f'{abs(value):.6g} s'
    else:
        amount = f'{abs(value) / DAY:.7g} d'
    return ('−' if value < 0 else '+' if signed and value else '') + amount


def span(row, prefix='', signed=False):
    low, high = (row[prefix + key + '_s'] for key in ('lower', 'upper'))
    return days(low, signed) if low == high else f'{days(low, signed)} to {days(high, signed)}'


def render(report, demo=None):
    data = report['analysis']
    native = report['endpoint_contrast']
    contrast = data['contrast']
    title = {'shorter': 'Less time recorded unfulfilled', 'longer': 'More time recorded unfulfilled',
             'equal': 'The mean durations are equal', 'uncertain': 'The duration comparison is unresolved'
             }[contrast['direction']]
    if 'deadline_gain_with_longer_time' in report['flags']:
        title = 'More fulfilled at the deadline, but more time unfulfilled'
    label, nav, lesson = 'Service timelines · Offline review', '', ''
    if demo:
        label = 'Synthetic example · ' + EXAMPLES[demo]
        links = ''.join(f'<a href="{name}.html"' + (' aria-current="page"' if name == demo else '')
                        + f'>{text}</a>' for name, text in EXAMPLES.items())
        nav = f'<nav class="report-nav" aria-label="Synthetic examples">{links}</nav>'
        lesson = '<p class="notice">' + {
            'reopened': 'Row 1: fulfilled on day 2, reopened on day 3, fulfilled again on day 29. '
                        'That adds 2 + 26 = 28 days unfulfilled. Compare with no reopening.',
            'continuous': 'Row 1 stays fulfilled from day 2. The same four candidate requests finish '
                          'fulfilled, but their mean time unfulfilled falls from 15.5 to 9 days.',
            'partial': 'Row 1 now has partial coverage. Its apparent events cannot establish the full '
                       'duration. Keep 0 to 30 days in the comparison, not just the other three rows.',
            'at-deadline': 'Row 1 reopens at the last instant. That changes the endpoint but adds no '
                           'time inside the 30-day window. Move the event one second later.',
            'after-deadline': 'The reopening in row 1 is outside the window. Compare the endpoint and '
                              'the duration with a reopening exactly at the deadline.',
        }[demo] + '</p>'
    arms, trace = [], []
    for arm, counts in data['arms'].items():
        success = sum(r['outcome'] == 'success' for r in report['rows'] if r['assigned'] == arm)
        arms.append((arm, counts['assigned'], success, counts['unknown'], span(counts, 'mean_')))
    for row in report['rows']:
        trace.append((row['plan_row'], row['assigned'], row['outcome'], row['reopenings'],
                      span(row), row['reason'].replace('_', ' ')))
    comparison = table('Keep all original assignments', ['Arm', 'Assigned', 'Fulfilled', 'Unknown', 'Mean time'], arms)
    details = table('Recorded unfulfilled time by original plan row',
                    ['Plan row', 'Arm', 'Endpoint', 'Reopenings', 'Time', 'Evidence'], trace, missing_text='Unknown')
    flags = ', '.join(flag.replace('_', ' ') for flag in report['flags']) or 'No configured flags'
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; '
            'base-uri \'none\'; form-action \'none\'">'
            f'<title>{title} · Service time</title><style>{CSS}</style></head><body><main>'
            f'<p class="eyebrow">{label}</p><h1>{title}</h1>{nav}'
            f'<p>Candidate minus comparator over {report["follow_up_days"]} days. Higher fulfillment '
            'and shorter time unfulfilled favor the candidate. Read the signs differently.</p>'
            '<div class="grid"><article><h2>Fulfilled at the deadline</h2>'
            f'<strong>{_range(native, difference=True)}</strong><p>percentage points · higher is better</p></article>'
            f'<article><h2>Mean time unfulfilled</h2><strong>{span(contrast, signed=True)}</strong>'
            '<p>per assignment · lower is better</p></article></div>'
            f'{lesson}<h2>Where did the time go?</h2><p>Count all intervals before fulfillment and after each '
            'reopening up to the deadline. Closure and transfer do not stop this clock. An event exactly at '
            f'the deadline changes the state without adding time.</p>{comparison}'
            '<h2>Check the original assignments</h2><p>Unknown histories take the full range from zero to the '
            'window length. Never drop them. Values are rounded: d = 24-hour days, s = seconds.</p>'
            f'{details}<h2>What needs review?</h2><p class="notice">{flags}.</p>'
            f'<p>{escape(report["boundary"])}</p></main></body></html>').encode()
