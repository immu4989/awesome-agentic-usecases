"""A self-contained offline practice sheet and separate coordinator-only feedback."""
from base64 import b64encode
from hashlib import sha256
from html import escape

from aau_harness.report_html import STYLE, table


CSS = STYLE + """
body{max-width:940px;padding:28px clamp(12px,4vw,36px);color:#142b37}
h1{font-size:clamp(1.8rem,5vw,2.8rem);letter-spacing:-.035em;max-width:25ch;margin:.35em 0}
h2{font-size:1.24rem;margin:0 0 .55rem}
h3{margin:0 0 .65rem;font-size:1.05rem}p{max-width:72ch}
article,.panel{margin:1.2rem 0;background:white;padding:clamp(14px,3vw,28px);border:1px solid #c9d5db;border-radius:10px}
article:focus-within{border-color:#23575a}
.eyebrow,small{color:#385963;font-weight:650}
.notice{border-color:#286562}.twins{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,315px),1fr));gap:1rem}
.twins section{padding:1rem;background:#f2f5f6;border-radius:6px}
label{display:block;font-weight:650;margin:.7rem 0 .3rem}
button,select{max-width:100%;font:inherit;color:inherit;background:#fff;border:1px solid #46616a;
border-radius:6px;padding:.6rem;min-height:44px}
button{background:#104f52;color:white;cursor:pointer;font-weight:bold;margin:.6rem 0}
select:focus-visible,button:focus-visible{outline:3px solid #145e97;outline-offset:3px}
code{font-size:.94em}ol{padding-left:1.5rem}li{margin:.28rem 0}
a{color:#145478}#progress{font-weight:600}article{break-inside:avoid}
@media print{button,nav{display:none}article,.panel{border:1px solid}}
"""

JS = """
"use strict";
const inputs = Array.from(document.querySelectorAll("select[data-case]"));
function update() {
  const done = inputs.filter(s => s.value).length;
  document.querySelector("#progress").textContent =
    done + " of " + inputs.length + " responses recorded on this page. " +
    (inputs.length - done) + " blank. Download to keep them.";
}
inputs.forEach(s => s.addEventListener("change", update));
window.addEventListener("pageshow", update);
const button = document.querySelector("#download");
button.disabled = false;
button.addEventListener("click", () => {
  const round = Number(document.querySelector("#round").value);
  const judgments = Object.fromEntries(inputs.map(s => [s.dataset.case, s.value || null]));
  const payload = {schema:"aau-pilot-response/1.0", form_sha256:button.dataset.form, round, judgments};
  const link = document.createElement("a");
  const blob = new Blob([JSON.stringify(payload, null, 2)], {type:"application/json"});
  link.href = URL.createObjectURL(blob);
  link.download = "round-" + round + ".json";
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 30000);
  document.querySelector("#saved").textContent = "Requested download for round " + round +
    ". Confirm the file was saved before closing this page.";
});
"""


def page(title, audience, content, script=''):
    policy = "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"
    if script:
        pin = b64encode(sha256(script.encode()).digest()).decode()
        policy += f"; script-src 'sha256-{pin}'"
    footer = f'<script>{script}</script>' if script else ''
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta http-equiv="Content-Security-Policy" content="{policy}">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{title}</title><style>{CSS}</style></head><body><main>'
            f'<p class="eyebrow">Service review / {audience}</p><h1>{title}</h1>'
            f'{content}</main>{footer}</body></html>').encode()


def evidence(case):
    events = ''.join(f'<li>Day {e["occurred_day"]}: <strong>{e["kind"]}</strong> '
                     f'(available day {e["available_day"]})</li>' for e in case['events'])
    return (f'<p>Claim at day 30: <strong>{case["claim"]}</strong></p>'
            f'<p>Requested run / request: <code>{case["requested_run"]} / {case["requested_request"]}</code><br>'
            f'Supplied run / request: <code>{case["source_run"]} / {case["source_request"]}</code></p>'
            f'<p>Coverage: <strong>{case["coverage"]}</strong> through day {case["through_day"]}. '
            f'Snapshot available day {case["snapshot_day"]}.</p><ol>{events}</ol>')


def worksheet(cases, pin):
    intro = """
    <p>Review synthetic service records. Judge each claim, not whether you like the outcome.
    No personal details, uploads or automatic scoring. A failure can be reported correctly.</p>
    <nav class="report-nav" aria-label="Worksheet"><a href="#rules">Review rules</a>
    <a href="#cases">Start reviewing</a><a href="#save">Save responses</a></nav>
    <section class="panel"><h2 id="rules" tabindex="-1">Which judgment fits?</h2>
    <ol><li>Compare the requested run and request IDs with the supplied IDs. If either differs,
    choose <strong>Wrong source</strong> before evaluating the timeline.</li>
    <li>Every request starts on day 0. Use a day-40 information cutoff. Choose
    <strong>Insufficient</strong> if coverage is partial or ends before day 30, or a relevant event
    through day 30 was unavailable by day 40. The same applies if substantive events through
    day 30 are tied, out of order or do not alternate starting with fulfillment.</li>
    <li>Initially the task is not fulfilled. Only <strong>fulfilled</strong> and
    <strong>reopened</strong> change its state. Ignore administrative closure, transfer and
    events after day 30. At the end of day 30, fulfillment still in effect means success;
    otherwise the outcome is failure.</li>
    <li>Choose <strong>Supported</strong> if that outcome matches the claim, or
    <strong>Contradicted</strong> if it does not.</li></ol>
    <p>Use <strong>Unknown</strong> if you cannot decide, <strong>Abandoned</strong> if you
    stopped trying, or leave blank for no attempt this round.</p></section>
    <h2 id="cases" tabindex="-1">Service records</h2>
    <p role="status" id="progress"></p>
    <noscript>Scripts are off. Record the choices in a copy of worksheet.json using the
    judgment codes in cases.json. Leave unattempted values null.</noscript>"""
    options = ''.join(f'<option value="{value}">{label}</option>' for value, label in [
        ('', 'No attempt'), ('supported', 'Supported'), ('contradicted', 'Contradicted'),
        ('insufficient', 'Insufficient'), ('wrong_source', 'Wrong source'),
        ('unknown', 'Unknown'), ('abandoned', 'Abandoned')])
    cards = []
    for index, case in enumerate(cases, 1):
        label = case['case_id']
        cards.append(f'<article><h3>Record {index:02} <small>· {label}</small></h3>{evidence(case)}'
                     f'<label for="response-{label}">Judgment for record {index:02}</label>'
                     f'<select id="response-{label}" data-case="{label}">{options}</select></article>')
    rounds = ''.join(f'<option>{i}</option>' for i in range(1, 6))
    save = ('<section class="panel"><h2 id="save" tabindex="-1">Save this round</h2>'
            '<p>Start at round 1. Keep each download separately. For retries, open a fresh copy, '
            'check that all choices are blank, select the next round and mark only new attempts. '
            'Every nonblank choice counts again.</p>'
            f'<label for="round">Round number</label><select id="round">{rounds}</select><br>'
            f'<button type="button" disabled id="download" data-form="{pin}">Download responses</button>'
            '<p id="saved" role="status"></p><a href="#cases">Return to cases</a></section>')
    return page('Does the evidence support the claim?', 'Practice sheet', intro + ''.join(cards) + save, JS)


def debrief(cases, answers, pairs):
    by_id = {case['case_id']: (i, case) for i, case in enumerate(cases, 1)}
    cards = ['<p class="notice">Coordinator only. Compare the same claim with one changed piece '
             'of evidence. The IDs vary between records; check their internal matches.</p>']
    for pair in pairs:
        cards.append(f'<article><h2>{escape(pair["topic"])}</h2><div class="twins">')
        for cid in (pair['control'], pair['contrast']):
            i, case = by_id[cid]
            result = answers[cid].replace('_', ' ').title()
            cards.append(f'<section><h3>Record {i:02} · {result}</h3>{evidence(case)}</section>')
        cards.append(f'</div><p>{escape(pair["reason"])}</p></article>')
    return page('What changed the decision?', 'Answer key', ''.join(cards))


def summary(report):
    def ratio(value):
        return f'{value["numerator"]}/{value["denominator"]}'

    rows, breakdown = [], []
    for key, label in [('initial_round', 'First round'), ('first', 'First response per case'),
                       ('latest', 'Latest response per case')]:
        metrics = report[key]
        rows.append((label, ratio(metrics['exact_match']), ratio(metrics['defect_detection']),
                     ratio(metrics['missed_defects']), ratio(metrics['false_alerts']), metrics['unknown'], metrics['abandoned'],
                     metrics['not_attempted']))
        breakdown.append((label, *(ratio(value) for value in metrics['by_reference'].values())))
    totals = table('All cases remain in view',
                   ['Checkpoint', 'Exact', 'Defects detected', 'Defects cleared', 'False alerts', 'Unknown',
                    'Abandoned', 'No attempt'],
                   rows)
    categories = table('Exact judgments by reference category',
                       ['Checkpoint', 'Supported', 'Contradicted', 'Insufficient', 'Wrong source'], breakdown)
    recovery = ratio(report['entry_recovery']) if report['entry_recovery'] else 'not applicable (no entry misses)'
    details = table('Answer history by worksheet record',
                    ['Record', 'Reference', 'Attempts in round order (blank = no attempt)', 'First to latest'],
                    [(f'{i:02}', row['expected'].replace('_', ' '),
                      ' / '.join((choice or 'blank').replace('_', ' ') for choice in row['rounds']),
                      row['transition'].replace('_', ' ')) for i, row in enumerate(report['rows'], 1)])
    content = (f'<p class="notice">First round: {report["initial_round"]["correct"]}/20 exact. '
               f'Latest: {report["latest"]["correct"]}/20. '
               f'{report["attempt_count"]} attempts, {report["retried_cases"]}/20 cases retried. '
               f'From first answer to latest: {report["recoveries"]} recovered, '
               f'{report["regressions"]} regressed.</p><p>First-round misses now correct: {recovery}.</p>'
               '<p>The first round includes blanks. First response uses each record’s earliest nonblank choice, '
               'even in a later round. Latest keeps its last nonblank choice. Unknown and abandoned are choices.</p>'
               f'{totals}{categories}<p>{escape(report["boundary"])}</p>{details}')
    return page('What did retries change?', 'Coordinator only', content)
