"""Script-free paired review of submission histories."""
from html import escape

from aau_harness.report_html import STYLE, table


EXAMPLES = {'matched': 'Same histories', 'retry-shift': 'More cases retry', 'assisted-handoff': 'Help by phone',
            'unknown-history': 'Unknown history', 'not-started': 'Before the start'}
LESSONS = {
    'matched': 'All four cases finish. Both unsuccessful attempts belong to row 4. '
               'Compare More cases retry: the same two unsuccessful attempts affect two different cases.',
    'retry-shift': 'Four cases finish in each service. Both record six attempts and seven contacts. '
                   'But row 3 now needs a second attempt, while row 4 needs two instead of three. '
                   'The same number of retries is spread across more cases.',
    'assisted-handoff': 'Row 3 starts on the web and gets help by phone. Both contacts belong to the '
                        'same successful attempt. A second contact does not prove a restart.',
    'unknown-history': 'Row 1 finished. The candidate has no usable attempt history for it. '
                       'Counting all four submissions as first-try successes would invent a result.',
    'not-started': 'Row 3 stopped during preparation, before a first attempt. Row 4 has no candidate '
                   'journey at all. Only the missing journey could add another first-try success.',
}
CSS = STYLE + """
:root{color:#172f34;background:#f6f6f1;font-variant-numeric:tabular-nums}
body{max-width:1010px;padding:24px clamp(1rem,4vw,3rem)}p{max-width:72ch}
h1{font:500 clamp(2.2rem,5vw,4rem)/1.1 Georgia,serif;letter-spacing:-.025em;margin:.46em 0;text-wrap:balance}
a{color:#075f57}a[aria-current]{text-decoration-thickness:3px;font-weight:bold}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,17rem),1fr));gap:1rem}
article{background:white;padding:1.15rem;border-top:4px solid #245c60}
article h2{font-size:1.1rem;margin:0 0 .55rem}article strong{font:500 2.3rem/1.2 Georgia,serif}
article p{margin:.65rem 0 0}.notice{background:#fff4df;border-color:#935224}td,th{min-width:8ch}
@media print{th,td{min-width:0;padding:3px}table{font-size:9pt}tr,article{break-inside:avoid}}
"""


def _span(low, high):
    return str(low) if low == high else f'{low} to {high}'


def _outcome(side):
    attempts = side['attempts']
    if attempts is None:
        return 'Unknown' if side['first_completed'] is None else 'Not completed'
    if not attempts:
        return 'No start'
    if side['state'] != 'completed':
        return 'Not completed'
    return 'First try' if side['first_completed'] else 'Recovered'


def _count(side):
    return 'Unknown' if side['attempts'] is None else side['attempts']


def _tables(report):
    total = report['overall']
    services = []
    for arm in ('baseline', 'candidate'):
        row = total[arm]
        services.append([arm.title(), row['completed'], row['contacts'],
                         _span(row['active_min_s'], row['active_max_s']),
                         f"{row['known_histories']} of {total['planned']}",
                         f"{row['successful_attempts']} of {row['attempts']}" if row['attempts'] else 'No known attempts',
                         row['assisted_attempts'], row['retry_cases'], row['recovered'], row['no_start']])
    pairs = [[n, _outcome(row['baseline']), _outcome(row['candidate']), row['first_change'].title(),
              _count(row['baseline']), _count(row['candidate'])] for n, row in enumerate(report['rows'], 1)]
    return (table('Every planned case stays in the comparison',
                  ['Service', 'Submitted', 'Contacts', 'Active seconds', 'Histories known', 'Successful attempts',
                   'Assisted', 'Retried', 'Recovered', 'No start'], services)
            + table('First-attempt outcome by original plan row',
                    ['Row', 'Baseline', 'Candidate', 'Change', 'Baseline attempts', 'Candidate attempts'], pairs))


def _card(total, key):
    row = total[key]
    first = _span(row['first_completed'], row['first_upper'])
    return (f'<article><h2>{key.title()} · First try</h2><strong>{first} of {total["planned"]}</strong>'
            f'<p>Recorded submissions: {row["completed"]}. Cases known to retry: {row["retry_cases"]}. '
            f'Unknown histories: {row["unknown"]}.</p></article>')


def render(report, demo=None):
    label, nav, lesson = 'Offline review · ' + escape(report['basis'].replace('_', ' ')), '', ''
    if demo:
        label = 'Synthetic example · ' + EXAMPLES[demo]
        links = ''.join(f'<a href="{key}.html"' + (' aria-current="page"' if demo == key else '')
                        + f'>{value}</a>' for key, value in EXAMPLES.items())
        nav = f'<nav class="report-nav" aria-label="Synthetic examples">{links}</nav>'
        lesson = f'<p>{LESSONS[demo]}</p>'
    total = report['overall']
    status = ('Review required: ' + ', '.join(escape(x.replace('_', ' ')) for x in report['flags'])
              if report['flags'] else 'No configured flags. This is not an approval')
    return (f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'">
<title>{label} · First-try submissions</title><style>{CSS}</style></head><body><main>
<p>{label}</p><h1>Who had to try again?</h1>{lesson}
<div class="grid">{_card(total, 'baseline')}{_card(total, 'candidate')}</div>
<p>Of the original pairs, {total['first_losses']} lost a first-try completion,
{total['first_gains']} gained one and {total['first_unresolved']} remain unresolved.
Ranges show possible counts given missing evidence, not confidence intervals.</p>
<p class="notice">{status}.</p>{nav}
<h2>Check the history behind each submission</h2>
<p>Submitted and contact counts use recorded journeys. Attempts, assisted attempts and retries use only known
histories. Successful attempts use the matching known attempts as their denominator.
Retried counts cases with multiple attempts. Recovered counts those that eventually submitted.
Missing histories are not zero attempts. Active time includes a range where effort is unknown.</p>
{_tables(report)}
<h2>Before changing the service</h2>
<p>Compare the rules for a restart, a saved form and a transfer to another channel. Check the original
attempt register for the affected rows and review any unknown histories before drawing a conclusion.</p>
<p>{escape(report['boundary'])}</p></main></body></html>""").encode('utf-8')
