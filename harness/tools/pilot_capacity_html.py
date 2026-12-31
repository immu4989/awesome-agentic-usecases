"""A portable, script-free check of the interval and every assigned review."""
from html import escape

from aau_harness.report_html import STYLE, table


EXAMPLES = {'pressure': 'Too little time', 'order': 'Different order', 'fits': 'On time',
            'fragmented': 'Split window', 'packing': 'No proof', 'unknown': 'Missing clocks'}
TITLES = {'shortage_proved': 'No order can meet every declared deadline',
          'alternative_meets_deadlines': 'The other order meets every deadline',
          'fifo_meets_deadlines': 'The original order meets every deadline',
          'unresolved': 'A miss is visible. Its cause is unresolved.',
          'incomplete_deadlines': 'The deadlines do not cover this queue',
          'no_referrals': 'No referrals to test'}
CSS = STYLE + """
:root{background:#f4f6f5;color:#19323e;font-variant-numeric:tabular-nums}
body{max-width:980px;padding:28px clamp(1rem,4vw,3rem)}p{max-width:72ch}
h1{font:500 clamp(2.2rem,5vw,4rem)/1.08 Georgia,serif;letter-spacing:-.02em;margin:.45em 0}
a{color:#15536f}a[aria-current]{text-decoration-thickness:3px;font-weight:700}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,16rem),1fr));gap:1rem}
article{padding:1.2rem;background:white;border-top:4px solid #265c60}
article h2{font-size:1.08rem;margin:0 0 .6rem}article strong{font:500 2.3rem/1.2 Georgia,serif}
.notice{background:#fff6e5;border-color:#985624}td,th{padding:.75rem .6rem;min-width:9ch}
@media print{th,td{min-width:0;padding:3px}table{font-size:9pt}article,tr{break-inside:avoid}}
"""


def _list(numbers):
    return ', '.join(map(str, numbers)) or 'none'


def _evidence(check):
    gap = check['bottleneck']
    if gap:
        text = (f'Between seconds {gap["start_s"]} and {gap["end_s"]}, rows {_list(gap["rows"])} need '
                f'{gap["required_s"]} seconds of work. The slots provide {gap["available_s"]}. '
                f'Shortfall: {gap["shortfall_s"]} slot-seconds. Minimum number of missed deadlines '
                f'from this comparison: {gap["minimum_misses"]} (a lower bound, not a predicted count).')
    else:
        text = 'No interval with more fully contained work than available time was found.'
    if check['unfit_rows']:
        text += f' No single window can fit these rows by their deadlines: {_list(check["unfit_rows"])}.'
    return text


def _tables(report):
    alt, check = report['alternative'], report['diagnosis']
    labels = {}
    if check['bottleneck']:
        labels.update(dict.fromkeys(check['bottleneck']['rows'], 'In gap'))
    for key, label in [('unfit_rows', 'Cannot fit'), ('unknown_rows', 'Unknown'), ('later_rows', 'Later')]:
        labels.update(dict.fromkeys(check[key], label))
    rows, windows = [], []
    for n, job in enumerate(report['jobs'], 1):
        rows.append([n, job['arrival_s'], job['service_s'], job['deadline_s'],
                     job['finish_s'] if job['finish_s'] is not None else 'Unscheduled',
                     alt['schedule'][n - 1]['finish_s'] if alt else 'Not supplied', labels.get(n, 'No proof')])
    for worker in report['queue']['workers']:
        for span in worker['windows']:
            a, b = span['start_s'], span['end_s']
            windows.append([worker['worker_id'], a, b, b - a])
    return (table('Every referral in FIFO order',
                  ['Row', 'Arrival', 'Service', 'Due', 'FIFO finish', 'Other finish', 'Capacity check'],
                  rows, missing_text='Unknown'),
            table('Available review slots', ['Slot', 'Opens', 'Closes', 'Seconds'], windows))


def render(report, demo=None):
    title = TITLES[report['state']]
    label, nav, lesson = 'Offline review · Queue timing', '', ''
    if demo:
        label = 'Synthetic example · ' + EXAMPLES[demo]
        links = ''.join(f'<a href="{name}.html"' + (' aria-current="page"' if name == demo else '')
                        + f'>{text}</a>' for name, text in EXAMPLES.items())
        nav = f'<nav class="report-nav" aria-label="Synthetic examples">{links}</nav>'
        lesson = '<p>' + {
            'pressure': 'The proposed order (2, 3, 1, 4) moves the miss from row 3 to row 1. '
                        'Compare Different order: change just the first deadline.',
            'order': 'Row 1 is now due at second 12 instead of 6. The same proposal (2, 3, 1, 4) now works. '
                     'The original order still misses row 3.',
            'fits': 'Every finish lands exactly on its deadline. Equality counts as on time.',
            'fragmented': 'The first review needs three uninterrupted seconds by second 4. Two adjacent '
                          'two-second windows are not one continuous booking under these rules.',
            'packing': 'The two four-second reviews need different six-second slots. Neither slot then '
                       'has three seconds left for row 3. This counterexample defeats both quick checks: '
                       'the diagnostic cannot prove what is clear by inspection.',
            'unknown': 'Rows 3 and 4 remain unscheduled. One has no deadline and the other is due after '
                       'the horizon. Counting zero known misses does not make them on time.',
        }[demo] + '</p>'
    fifo, alt, queue = report['native_counts'], report['alternative'], report['queue']
    check = report['diagnosis']
    jobs, windows = _tables(report)
    other = len(alt['missed_rows']) if alt else 'Not supplied'
    detail = 'Missed rows: ' + _list(alt['missed_rows']) + '.' if alt else 'No alternative tested.'
    flags = ', '.join(flag.replace('_', ' ') for flag in report['flags']) or 'No timing flags'
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; '
            'base-uri \'none\'; form-action \'none\'">'
            f'<title>{label} · {title}</title><style>{CSS}</style></head><body><main>'
            f'<p class="eyebrow">{label}</p><h1>{title}</h1>{nav}'
            f'<p>{len(report["jobs"])} referrals · {queue["horizon_s"]} seconds · '
            'Same arrivals, work, deadlines and availability. FIFO means first in, first out. '
            'Only known misses count in the two cards.</p>'
            '<div class="grid"><article><h2>FIFO misses</h2>'
            f'<strong>{fifo["known_deadline_failures"]}</strong><p>Unscheduled: {fifo["not_scheduled"]}.</p></article>'
            f'<article><h2>Other schedule misses</h2><strong>{other}</strong><p>{detail}</p></article></div>'
            f'{lesson}<h2>Could a different order work?</h2><p class="notice">{_evidence(check)}</p>'
            '<p>Count the work that must start and finish inside each interval. Also check each job alone '
            'against a single uninterrupted slot. These tests can overlap; never add their counts. '
            'Finding no shortage does not prove a schedule exists.</p>'
            f'<p>Rows without deadlines: {_list(check["unknown_rows"])}. Beyond the horizon: '
            f'{_list(check["later_rows"])}. Neither group is used to prove a shortage.</p>'
            f'<h2>Check the clock</h2><p>All times are seconds from the same origin. “In gap” identifies '
            f'work in the displayed shortage interval, not which person must wait.</p>{jobs}{windows}'
            f'<h2>Keep the original findings</h2><p>{flags}. Routing: {report["routing_status"].replace("_", " ")}. '
            'A clean timing result does not clear a routing failure.</p>'
            f'<p>Timing basis: {escape(queue["timing_basis"])}. {escape(queue["timing_scope"])}</p>'
            f'<p>{escape(report["boundary"])}</p></main></body></html>').encode()
