"""Render one local-only rating sheet with an explicit, bounded response download."""

import base64
import hashlib
from html import escape
import re

from .agent_bom import MAX_JSON_BYTES


STYLE = """
:root{color-scheme:light;font-family:system-ui,-apple-system,sans-serif;color:#192c34;background:#edf1ef}
*{box-sizing:border-box}body{margin:0;line-height:1.6}main{max-width:1000px;margin:auto;padding:40px 24px 24px}
h1,h2,h3,p{overflow-wrap:anywhere}h1{font-size:clamp(2.2rem,6vw,3.6rem);line-height:1.05;letter-spacing:-.045em;margin:.5rem 0 1rem}
h2{font-size:1.45rem;line-height:1.3;margin:0 0 1rem}h3{font-size:1.1rem;margin:0 0 .7rem}
p{margin:.6rem 0}.eyebrow{font-size:.75rem;font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:#3b5d58}
.topline{display:flex;justify-content:space-between;align-items:center;gap:1rem}.local{font-size:.8rem;border:1px solid #8ca79c;border-radius:2rem;padding:.3rem .8rem;white-space:nowrap}
.lede{max-width:67ch;font-size:1.08rem;color:#36505a}.notice{border-left:4px solid #8b6633;background:#fff8e9;padding:14px 18px;margin:1.5rem 0}
.intro{display:grid;grid-template-columns:1.5fr 1fr;gap:2rem;margin:2rem 0}.intro ol{padding-left:1.3rem;margin:.5rem 0}
.identity{background:#e0e9e5;padding:1rem 1.25rem;border-radius:8px;align-self:start}.identity summary{cursor:pointer;font-weight:650}
code{font-size:.8rem;overflow-wrap:anywhere;white-space:normal}.section-head{display:flex;align-items:baseline;justify-content:space-between;gap:1rem;margin:2.5rem 0 1rem}
.section-head h2{margin:0}.section-note{font-size:.85rem;color:#4b6269}.rubric,.case{background:#fff;border:1px solid #c4d0cb;border-radius:10px;padding:24px}
.source-text{white-space:pre-wrap;overflow-wrap:anywhere;tab-size:4}.rubric .source-text{border-top:1px solid #d8e0dc;padding-top:1rem}
.case{margin:1.25rem 0}.case-heading{display:flex;gap:1rem;align-items:baseline;border-bottom:1px solid #d8e0dc;padding-bottom:1rem;margin-bottom:1rem}
.case-heading h3{margin:0}.case-number{font-size:.75rem;text-transform:uppercase;letter-spacing:.08em;color:#536b72}.case-text{margin-bottom:1.5rem}
fieldset{min-width:0;margin:1.4rem 0 0;border:1px solid #c4d0cb;border-radius:7px;padding:16px 18px 18px;background:#f7f9f8}
legend{font-size:.9rem;font-weight:700;padding:0 .45rem;overflow-wrap:anywhere;max-width:100%}
.controls{display:grid;grid-template-columns:minmax(155px,1fr) minmax(0,2.3fr);gap:1.25rem}label{display:block;font-weight:650;font-size:.9rem;margin:0 0 .35rem}
select,textarea,button{font:inherit}select,textarea{display:block;width:100%;border:1px solid #708a84;border-radius:5px;background:white;color:#192c34;padding:.65rem .75rem;min-height:46px}
textarea{min-height:112px;resize:vertical;line-height:1.5}.hint,.row-status{font-size:.8rem;color:#4b6269;margin:.45rem 0 0}
.row-status{min-height:1.5em}.error-text{color:#8c2c20;font-weight:600}[aria-invalid="true"]{border:2px solid #a23c2b}
:focus-visible{outline:3px solid #285f78;outline-offset:3px}select,textarea{scroll-margin-block:9rem}button{border:0;border-radius:6px;background:#244f46;color:white;font-weight:650;min-height:48px;padding:.75rem 1.2rem;cursor:pointer}
button:hover{background:#173d35}button:disabled{background:#536b64;cursor:not-allowed}.action-bar{display:flex;align-items:center;justify-content:space-between;gap:1.5rem;background:#edf1ef;border-top:2px solid #9bb0a6;margin-top:2rem;padding:1rem 0}
a{color:#244f46;text-underline-offset:.2em}
.action-copy{min-width:0}.action-copy p{margin:0}.action-copy .hint{margin-top:.25rem}#rating-status{font-weight:650}#rating-errors:empty{display:none}#rating-errors{padding:1rem;border-left:4px solid #a23c2b;background:#fff4ef;margin:1rem 0;scroll-margin-block:2rem}
footer{font-size:.8rem;color:#4b6269;padding:1.2rem 0}noscript{display:block}.empty-text{color:#536b72;font-style:italic}
@media(max-width:640px){main{padding:24px 16px 16px}.intro,.controls{grid-template-columns:1fr;gap:1rem}.rubric,.case{padding:18px 16px}.section-head{display:block}.section-note{display:block;margin-top:.3rem}fieldset{padding:12px}.action-bar{align-items:stretch;flex-direction:column;gap:.65rem}.action-bar button{width:100%}.local{font-size:.72rem;padding:.2rem .6rem}}
@media(forced-colors:active){button,select,textarea{border:1px solid ButtonText}:focus-visible{outline-color:Highlight}[aria-invalid="true"]{border:3px double Mark}}
@media print{body{background:white}main{padding:0}.action-bar,#rating-errors,button{display:none}.case,fieldset{break-inside:avoid}.source-text{white-space:pre-wrap}}
"""

# This exact script is shared by every sheet; all assignment data is escaped text in the document.
SCRIPT = r"""(() => {
  'use strict';
  const form = document.getElementById('rating-form');
  const button = document.getElementById('download-response');
  const status = document.getElementById('rating-status');
  const errors = document.getElementById('rating-errors');
  const download = document.getElementById('response-download');
  const fields = Array.from(form.querySelectorAll('.rating-row'));
  let previousDownload = null;

  function inspect() {
    const rows = [];
    const problems = [];
    let missing = 0;
    for (const field of fields) {
      const verdict = field.querySelector('select');
      const rationale = field.querySelector('textarea');
      const note = field.querySelector('.row-status');
      const value = rationale.value;
      const length = Array.from(value).length;
      const blank = value.trim().length === 0;
      let control = null;
      let message = '';
      if (verdict.value === '' && value === '') {
        missing += 1;
        note.textContent = 'Not submitted. Leave both controls blank to omit this rating.';
      } else if (verdict.value === '') {
        control = verdict;
        message = 'Choose a verdict, or clear the rationale to leave this rating unsubmitted.';
      } else if (!['pass', 'fail', 'abstain'].includes(verdict.value)) {
        control = verdict;
        message = 'Choose pass, fail, or abstain.';
      } else if (blank) {
        control = rationale;
        message = 'Enter a nonblank rationale, including when you abstain.';
      } else if (length > 1000) {
        control = rationale;
        message = 'The rationale has ' + length + ' code points; the limit is 1000.';
      } else if (/[\uD800-\uDFFF]/u.test(value)) {
        control = rationale;
        message = 'The rationale contains an incomplete Unicode character. Replace it before downloading.';
      } else {
        rows.push({case_id: field.dataset.caseId, criterion: field.dataset.criterion,
          verdict: verdict.value, rationale: value});
        note.textContent = 'Ready to include. Rationale: ' + length + ' / 1000 code points.';
      }
      if (control) {
        problems.push({control, message, label: field.dataset.caseId + ' / ' + field.dataset.criterion});
        note.textContent = message;
      }
      note.classList.toggle('error-text', Boolean(control));
      for (const input of [verdict, rationale]) {
        if (input !== control) input.removeAttribute('aria-invalid');
      }
    }
    status.textContent = rows.length + ' ready · ' + missing + ' missing · ' + problems.length + ' incomplete';
    return {rows, problems};
  }

  function refresh() {
    errors.textContent = '';
    inspect();
  }

  form.addEventListener('input', refresh);
  form.addEventListener('change', refresh);
  form.addEventListener('submit', (event) => event.preventDefault());
  button.addEventListener('click', () => {
    const result = inspect();
    errors.textContent = '';
    if (result.problems.length) {
      for (const problem of result.problems) problem.control.setAttribute('aria-invalid', 'true');
      const first = result.problems[0];
      errors.textContent = 'Download not created: ' + result.problems.length + ' incomplete rating(s). '
        + first.label + ': ' + first.message;
      first.control.focus();
      return;
    }
    const response = {format_version: 'aau-rating-response/1.0',
      assignment_sha256: document.getElementById('assignment-sha256').textContent,
      rows: result.rows};
    const raw = JSON.stringify(response, null, 2) + '\n';
    if (new TextEncoder().encode(raw).length > 2000000) {
      errors.textContent = 'Download not created: this response exceeds the 2 MB byte limit. Keep this tab open and ask the coordinator for a smaller assignment. Do not discard ratings.';
      errors.focus();
      return;
    }
    if (previousDownload !== null) URL.revokeObjectURL(previousDownload);
    previousDownload = URL.createObjectURL(new Blob([raw], {type: 'application/json;charset=utf-8'}));
    download.href = previousDownload;
    download.click();
    status.textContent = result.rows.length + ' rating(s) included in the requested download; '
      + (fields.length - result.rows.length) + ' missing. Nothing was sent or submitted.';
  });
  button.disabled = false;
  inspect();
})();"""


def _hash_source(value):
    return base64.b64encode(hashlib.sha256(value.encode('utf-8')).digest()).decode('ascii')


def _text(value):
    if not isinstance(value, str) or '\x00' in value:
        raise ValueError('rating_sheet_text_invalid')
    try:
        if len(value.encode('utf-8')) > MAX_JSON_BYTES:
            raise ValueError('rating_sheet_text_exceeds_limit')
    except UnicodeError as exc:
        raise ValueError('rating_sheet_text_requires_utf8') from exc
    return escape(value, quote=True)


def _id(value):
    return isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,199}', value) is not None


def render_sheet(assignment_sha256, sheet_number, rubric, cases, criteria):
    """Return bounded HTML; no input text is interpreted as markup or executable code."""
    if not isinstance(assignment_sha256, str) or re.fullmatch(r'[0-9a-f]{64}', assignment_sha256) is None:
        raise ValueError('rating_sheet_assignment_sha256_invalid')
    if type(sheet_number) is not int or not 1 <= sheet_number <= 99:
        raise ValueError('rating_sheet_number_must_be_one_through_ninety_nine')
    if (not isinstance(cases, list) or not cases or not isinstance(criteria, list) or not criteria
            or len(cases) * len(criteria) > 10000 or not all(_id(value) for value in criteria)
            or len(set(criteria)) != len(criteria)):
        raise ValueError('rating_sheet_case_or_criterion_census_invalid')
    rubric_text = _text(rubric)
    case_ids, sections = set(), []
    for case_index, case in enumerate(cases, 1):
        if (not isinstance(case, dict) or set(case) != {'case_id', 'text'} or not _id(case['case_id'])
                or case['case_id'] in case_ids):
            raise ValueError('rating_sheet_case_fields_invalid')
        case_ids.add(case['case_id'])
        case_id, case_text = _text(case['case_id']), _text(case['text'])
        controls = []
        for criterion_index, criterion in enumerate(criteria, 1):
            suffix = f'{case_index:03d}-{criterion_index:03d}'
            criterion_text = _text(criterion)
            controls.append(f'''<fieldset class="rating-row" data-case-id="{case_id}" data-criterion="{criterion_text}">
<legend>{case_id} / {criterion_text}</legend><div class="controls">
<div><label for="verdict-{suffix}">Verdict</label>
<select id="verdict-{suffix}" aria-describedby="verdict-help-{suffix} status-{suffix}" autocomplete="off">
<option value="">Not submitted</option><option value="pass">Pass</option><option value="fail">Fail</option><option value="abstain">Abstain</option></select>
<p class="hint" id="verdict-help-{suffix}">Abstaining is a recorded judgment, not a missing rating.</p></div>
<div><label for="rationale-{suffix}">Rationale</label>
<textarea id="rationale-{suffix}" rows="4" autocomplete="off" spellcheck="false" aria-describedby="rationale-help-{suffix} status-{suffix}"></textarea>
<p class="hint" id="rationale-help-{suffix}">Required with any verdict. 1–1000 Unicode code points; whitespace alone is not a rationale.</p></div>
</div><p class="row-status" id="status-{suffix}">Not submitted.</p></fieldset>''')
        sections.append(f'''<section class="case" aria-labelledby="case-heading-{case_index:03d}">
<div class="case-heading"><span class="case-number">Case {case_index:02d}</span><h3 id="case-heading-{case_index:03d}">{case_id}</h3></div>
<div class="source-text case-text">{case_text}</div>{''.join(controls)}</section>''')
    number = f'{sheet_number:02d}'
    policy = (f"default-src 'none'; script-src 'sha256-{_hash_source(SCRIPT)}'; "
              f"style-src 'sha256-{_hash_source(STYLE)}'; connect-src 'none'; "
              "object-src 'none'; base-uri 'none'; form-action 'none'")
    document = f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{escape(policy, quote=True)}">
<title>Local rating worksheet · Sheet {number}</title><style>{STYLE}</style></head>
<body><main><header><div class="topline"><p class="eyebrow">Reference review / Sheet {number}</p><span class="local">Local only</span></div>
<h1>Read. Rate. Record.</h1><p class="lede">Use the supplied rubric to record your own judgment for each case and criterion.
Leaving a rating blank is different from choosing to abstain.</p></header>
<div class="notice"><strong>No sending. No autosave.</strong> This worksheet does not send or automatically save your work.
Closing or reloading the page can discard your entries. Download your response explicitly before leaving.</div>
<noscript class="notice"><strong>JavaScript is disabled.</strong> Local validation and response download are unavailable.
Enable JavaScript for this trusted worksheet before entering ratings. Nothing has been submitted.</noscript>
<div class="intro"><section aria-labelledby="instructions-heading"><h2 id="instructions-heading">How to complete this sheet</h2>
<ol><li>Read the rubric and the full case text.</li><li>Choose pass, fail, or abstain and explain your judgment.</li>
<li>Download a response when ready. Partial and empty responses are allowed; missing ratings remain explicit.</li></ol></section>
<details class="identity"><summary>Assignment fingerprint</summary><p>Keep this worksheet with the assignment it came from.
This hash identifies an assignment, not your identity or authority.</p><code id="assignment-sha256">{assignment_sha256}</code></details></div>
<section class="rubric" aria-labelledby="rubric-heading"><p class="eyebrow">Read first</p><h2 id="rubric-heading">Rating rubric</h2>
<div class="source-text">{rubric_text}</div></section>
<div class="section-head"><h2 id="cases-heading">Your case records</h2><span class="section-note">Cases: {len(cases)} · Criteria: {len(criteria)} · Assigned ratings: {len(cases) * len(criteria)}</span></div>
<a href="#response-summary">Jump to progress and download</a>
<form id="rating-form" aria-labelledby="cases-heading" autocomplete="off" novalidate>
{''.join(sections)}
<div id="rating-errors" role="alert" tabindex="-1"></div>
<div class="action-bar" id="response-summary" tabindex="-1"><div class="action-copy"><p id="rating-status" role="status" aria-live="polite" aria-atomic="true">0 ready · {len(cases) * len(criteria)} missing · 0 incomplete</p>
<p class="hint">Download includes only completed ratings. Blank ratings are omitted.</p></div>
<button id="download-response" type="button" disabled>Download response JSON</button></div></form>
<a id="response-download" download="response-{number}.json" hidden></a>
<footer>Recorded judgments are not verified truth. This worksheet does not authenticate reviewers, validate the rubric,
or establish agreement, compliance, or deployment approval. Keep case text and responses private unless sharing is authorized.</footer>
</main><script>{SCRIPT}</script></body></html>
'''
    raw = document.encode('utf-8')
    if len(raw) > MAX_JSON_BYTES:
        raise ValueError('rating_sheet_html_exceeds_limit')
    return raw
