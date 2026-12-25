"""Script-free, local review of descriptive journey comparisons."""

from html import escape

from .burden_review import STATES
from .report_html import STYLE, table


CSS = """
.pair{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,20rem),1fr));gap:1rem}
.arm{background:white;padding:1rem;border:1px solid #ccd5db}
.arm strong{display:block;font-size:1.35rem}
.bar{display:flex;height:.8rem;margin:.6rem 0}
.completed{background:#25625c}.abandoned{background:#aa552e}
.ongoing{background:#607796}.missing{background:#c4cbd0}
summary{cursor:pointer;font-weight:bold;padding:.6rem 0}
@media print{th,td{padding:4px;min-width:0}thead th{overflow-wrap:anywhere}}
"""


def _delta(value):
    if value is None:
        return 'No pairs'
    return f'{value:+d}' if value else '0'


def _range(row):
    if row['active_min_s'] == row['active_max_s']:
        return str(row['active_min_s'])
    return f"{row['active_min_s']} to {row['active_max_s']}"


def _change(paired):
    if paired['active_delta_min_s'] == paired['active_delta_max_s']:
        return _delta(paired['active_delta_min_s'])
    return f"{_delta(paired['active_delta_min_s'])} to {_delta(paired['active_delta_max_s'])}"


def _card(scope, arm):
    side = scope[arm]
    bars = ''.join(f'<span class="{state}" style="flex:{side[state]}"></span>' for state in STATES)
    counts = ' · '.join(f'{side[state]} {state}' for state in STATES[1:])
    return (f'<div class="arm">{arm.title()}<strong>{side["completed"]} of {scope["planned"]} completed</strong>'
            f'<div class="bar" aria-hidden="true">{bars}</div>{counts}<br>'
            f'Active effort: {_range(side)} seconds</div>')


def _takeaway(scope):
    paired = scope['paired']
    elapsed = paired['common_elapsed_delta_s']
    if elapsed is not None and elapsed < 0:
        if paired['completion_losses']:
            return ('Faster on shared completions, but some baseline completions have no candidate completion record. '
                    'Check abandoned, ongoing and missing journeys before drawing conclusions.')
        if (paired['exact_active_pairs'] == paired['common_completed']
                and paired['exact_active_delta_s'] > 0):
            return ('Less elapsed time, more active work. The same completed journeys took '
                    f'{-elapsed} fewer seconds in total but required {paired["exact_active_delta_s"]} more '
                    'seconds of recorded applicant effort.')
    if paired['active_delta_min_s'] != paired['active_delta_max_s']:
        return 'Effort is uncertain. The range includes unclassified time and missing journeys, not just recorded work.'
    return 'Compare completion records, active work, contacts and outlays separately. No overall winner is selected.'


def _comparisons(scopes):
    census = []
    pairs = []
    coverage = []
    for scope in scopes:
        name, n, paired = scope['scope_id'], scope['planned'], scope['paired']
        before, after = scope['baseline'], scope['candidate']
        census.append((name, n, before['completed'], after['completed'], paired['completion_losses'],
                       paired['completion_gains'], _change(paired)))
        for arm in ('baseline', 'candidate'):
            side = scope[arm]
            coverage.append((f'{name}\n{arm.title()}', side['abandoned'], side['ongoing'], side['missing'],
                             side['unknown_effort_journeys'], f"{side['outlay_observed_count']} of {n}",
                             side['outlay_observed_cents']))
        for label, count, total in (
            ('Elapsed (seconds)', 'common_completed', 'common_elapsed_delta_s'),
            ('Active, no gaps (seconds)', 'exact_active_pairs', 'exact_active_delta_s'),
            ('Known outlay (cents)', 'outlay_pairs', 'outlay_delta_cents'),
        ):
            pairs.append((name, label, f'{paired[count]} of {n}', _delta(paired[total])))
    return (table('All planned journeys, including missing records',
                  ('Scope', 'Planned', 'Baseline completed', 'Candidate completed', 'Baseline only',
                   'Candidate only', 'Active change (seconds)'), census)
            + table('Completed in both versions only', ('Scope', 'Measure', 'Pairs used', 'Total change'), pairs)
            + table('Unfinished journeys and outlay coverage, including unfinished records',
                    ('Scope', 'Abandoned', 'Ongoing', 'Missing', 'Effort uncertain', 'Outlays known',
                     'Known subtotal (cents)'), coverage, missing_text='Unknown'))


def _cases(rows):
    findings, intervals, contacts = [], [], []
    for row in rows:
        case = row['case_id']
        findings.append((case, row['baseline']['state'], row['candidate']['state'],
                         '; '.join(flag.replace('_', ' ') for flag in row['flags']) or 'None'))
        for arm in ('baseline', 'candidate'):
            side = row[arm]
            name = f'{case}\n{arm.title()}'
            intervals.append((name, side['observed_until_s'], _range(side), side['unclassified_s'],
                              side['wait_s'], side['off_task_s']))
            contacts.append((name, side['learn_s'], side['gather_s'], side['form_s'], side['travel_s'],
                             side['contact_s'], side['contacts'], side['channel_switches'], side['outlay_cents']))
    return (table('Journey records and diagnostic flags', ('Case', 'Baseline', 'Candidate', 'Review reasons'), findings)
            + table('Observation window and effort in seconds',
                    ('Journey', 'Elapsed', 'Active range', 'Unclassified', 'Waiting', 'Off task'),
                    intervals, missing_text='Unknown')
            + table('Recorded activity in seconds, contact counts and outlays',
                    ('Journey', 'Learning', 'Gathering', 'Form', 'Travel', 'Contact', 'Contacts',
                     'Channel switches', 'Outlay (cents)'), contacts, missing_text='Unknown'))


def render_review(report):
    scope = report['scopes'][0]
    status = 'Review required' if report['exit_code'] else 'No diagnostic tripwires'
    pins = ''.join(f'<dt>{label.title()} SHA-256</dt><dd><code>{escape(report[label + "_sha256"])}</code></dd>'
                   for label in ('plan', 'baseline', 'candidate'))
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Applicant effort review — {status}</title><style>{STYLE}{CSS}</style></head>
<body><main>
<div class="eyebrow">Service journeys · {escape(report['basis'].replace('_', ' '))} · {report['horizon_s']}-second horizon</div>
<h1>Did faster service shift work to applicants?</h1>
<p class="notice"><strong>{status}.</strong> {_takeaway(scope)}</p>
<div class="pair">{_card(scope, 'baseline')}{_card(scope, 'candidate')}</div>
<p><strong>Active effort change across all {scope['planned']} planned cases:
{_change(scope['paired'])} seconds.</strong> Positive means more work in the candidate.
These totals do not estimate savings or effort after observation ends.</p>
<nav class="report-nav" aria-label="Review sections"><a href="#comparison">Compare groups</a>
<a href="#cases">Inspect journeys</a><a href="#limits">Check sources and limits</a></nav>
<h2 id="comparison" tabindex="-1">Which cases are counted?</h2>
<p>Changes are candidate minus baseline, summed over the indicated cases.
“Only” means a completion was recorded in one version but not the other, not proof of lost or gained service.
Groups can overlap. Do not add their totals.</p>
<p>For completed pairs, active time requires fully classified intervals on both sides;
outlays require two known values. Each measure can cover different cases.</p>
{_comparisons(report['scopes'])}
<h2 id="cases" tabindex="-1">Inspect each journey</h2>
<p>Active work includes learning, gathering evidence, form work, travel and contact.
Unclassified seconds may be active or inactive. A missing journey ranges from zero to the full horizon.
A contact is one recorded interval; a switch means consecutive recorded contacts used different channels.
Gaps can hide activity. Unknown outlays are not zero.</p>
{_cases(report['rows'])}
<h2 id="limits" tabindex="-1">Sources and limits</h2>
<p>This diagnostic is not an approval. Retain the plan pin independently and verify the packet before use.</p>
<details><summary>Input fingerprints and interpretation limits</summary>
<dl>{pins}</dl><p>{escape(report['boundary'])}</p></details>
</main></body></html>
"""
