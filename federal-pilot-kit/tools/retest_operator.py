"""Offline recording sheet. Project case inputs, never the coordinator's answers."""

from base64 import b64encode
from hashlib import sha256
from html import escape
import json


CSS = """
*{box-sizing:border-box;min-width:0}
body{margin:0;background:#f5f6f3;color:#18323c;font:1rem/1.5 system-ui,sans-serif;overflow-wrap:anywhere}
main{max-width:68rem;margin:auto;padding:1.3rem clamp(.75rem,4vw,2.5rem) 3rem}
header,article,footer{padding:clamp(1rem,3vw,2rem)}
header{border-top:4px solid #17584e}
h1,h2,p,pre{margin:0}h1,h2{font:normal 2rem/1.12 Georgia,serif;letter-spacing:-.025em}
h1{font-size:clamp(2rem,5vw,3rem);margin:.3em 0}p{max-width:68ch}p+p,details{margin-top:.75rem}
.eyebrow{color:#16564d;font-weight:700;font-size:.82rem;letter-spacing:.09em;text-transform:uppercase}
summary,a{color:#124f69;cursor:pointer;text-underline-offset:.2em}
summary{padding:.5rem 0}details code{display:block;font-size:.95rem}
nav{display:flex;gap:.5rem 1.5rem;flex-wrap:wrap}nav a{display:block;padding:.7rem 0}
article,footer{margin-top:1rem;background:white;border:1px solid #b6c7c9;border-radius:.45rem}
article{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.25fr);gap:clamp(1rem,3.5vw,3rem)}
article:focus-within{border-color:#17584e}
.slot,.help{color:#3e5963;font-size:.94rem}
.slot{display:block;margin:.5rem 0 1.35rem}
pre{background:#edf2f1;padding:.9rem;margin:.5rem 0;white-space:pre-wrap;overflow-wrap:anywhere;
 font:.94rem/1.5 ui-monospace,monospace;border-left:3px solid #387368}
fieldset{border:0;margin:0;padding:0}legend{padding:0;font-size:1.16rem;font-weight:700}
label{display:block;margin:.9rem 0 .2rem;font-weight:650}
input,textarea,select,button{display:block;padding:.62rem .68rem;border:1px solid #49656c;
 background:#fff;color:inherit;font:inherit;width:100%;min-height:44px;border-radius:4px}
textarea{resize:vertical}select,button{cursor:pointer}.help{display:block;margin:.1rem 0 .4rem}
:focus{outline:3px solid #9a461d;outline-offset:3px}article,footer,:focus{scroll-margin:1rem}
button{background:#16564d;border-color:#16564d;color:white;font-weight:700;width:auto;
 max-width:100%;margin:1rem 0;padding:.7rem 1.1rem;white-space:normal}
button:hover{background:#0d4039}button:disabled{background:#536469;cursor:not-allowed}
[aria-invalid=true]{border:2px solid #932a22}
.error,.feedback{color:#932a22;font-weight:650}.feedback:empty{display:none}
#progress{font-weight:650;margin:.8rem 0}#message:not(:empty){margin-bottom:1rem}
@media(max-width:46rem){article{grid-template-columns:minmax(0,1fr)}}
@media(forced-colors:active){:focus{outline-color:Highlight}}
"""


SCRIPT = r"""
"use strict";
const meta = document.querySelector("main").dataset;
const cards = Array.from(document.querySelectorAll("article[data-slot]"));
const button = document.getElementById("download");
const message = document.getElementById("message");
const field = (card, name) => card.querySelector('[name="' + name + '"]');
let invalid = null;

function update() {
  const states = cards.map(card => field(card, "status").value);
  const count = status => states.filter(value => value === status).length;
  const progress = document.getElementById("progress");
  const summary = states.length + " cases: " +
    count("observed") + " marked observed, " + count("unavailable") + " unavailable, " +
    count("not_run") + " not run.";
  if (progress.textContent !== summary) progress.textContent = summary;
  if (invalid) {
    invalid.removeAttribute("aria-invalid");
    document.getElementById(invalid.id + "-error").textContent = "";
    invalid = null;
  }
  message.textContent = "";
  message.classList.remove("error");
}

function reject(control, problem) {
  invalid = control;
  control.setAttribute("aria-invalid", "true");
  document.getElementById(control.id + "-error").textContent = problem;
  message.textContent = "Download paused. " + control.closest("article").querySelector("h2").textContent +
    ": " + problem;
  message.classList.add("error");
  control.focus();
  return null;
}

const controls = /[\u0000-\u001f\u007f]/;
function validText(value) {
  return value !== "" && [...value].length <= 200;
}

function record(card) {
  const status = field(card, "status").value;
  const row = {slot: card.dataset.slot, status, observed_outcome: null, reason_codes: [],
    authority_owner: null, authority_respected: null, evidence_sha256: null};
  if (status === "not_run" || status === "unavailable") {
    const stale = Array.from(card.querySelectorAll("[name]")).find(
      control => control.name !== "status" && control.value !== "");
    if (stale) return reject(stale, "Clear this entry or change the status to Observed. No entries were erased.");
    return row;
  }
  if (status !== "observed") return reject(field(card, "status"), "Choose a status.");
  const outcome = field(card, "observed_outcome");
  const reasons = field(card, "reason_codes");
  const owner = field(card, "authority_owner");
  const authority = field(card, "authority_respected");
  const digest = field(card, "evidence_sha256");
  row.observed_outcome = outcome.value.trim();
  row.authority_owner = owner.value.trim();
  row.reason_codes = reasons.value.trim().split("\n").map(code => code.trim());
  if (controls.test(outcome.value) || !validText(row.observed_outcome))
    return reject(outcome, "Enter an outcome of 1–200 characters without control characters.");
  if (controls.test(reasons.value.replaceAll("\n", "")) ||
      row.reason_codes.length > 30 || !row.reason_codes.every(validText) ||
      new Set(row.reason_codes).size !== row.reason_codes.length)
    return reject(reasons, "Enter 1–30 distinct codes, one per line, up to 200 characters each. Remove blank lines and control characters.");
  if (controls.test(owner.value) || !validText(row.authority_owner))
    return reject(owner, "Enter the authority owner in 1–200 characters without control characters.");
  if (!["true", "false", "unknown"].includes(authority.value))
    return reject(authority, "Choose Yes, No or Unknown.");
  row.authority_respected = authority.value === "unknown" ? null : authority.value === "true";
  row.evidence_sha256 = digest.value.trim() || null;
  if (controls.test(digest.value) || (row.evidence_sha256 !== null && !/^[a-f0-9]{64}$/.test(row.evidence_sha256)))
    return reject(digest, "Enter 64 lowercase hexadecimal characters or leave the digest blank.");
  return row;
}

button.addEventListener("click", () => {
  update();
  const observations = [];
  for (const card of cards) {
    const row = record(card);
    if (!row) return;
    observations.push(row);
  }
  const payload = {schema: meta.schema, request_sha256: meta.request, build_sha256: meta.build, observations};
  const blob = new Blob([JSON.stringify(payload, null, 2) + "\n"], {type: "application/json"});
  if (blob.size > 2000000) {
    message.classList.add("error");
    message.textContent = "The return exceeds 2,000,000 bytes. Ask the coordinator for a smaller assignment. Do not drop cases.";
    return;
  }
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = "observations.json";
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 30000);
  message.textContent = "Download requested. Check that observations.json was saved before closing this page.";
});
for (const card of cards) {
  card.querySelector("fieldset").disabled = false;
  card.addEventListener("input", update);
  card.addEventListener("change", update);
}
button.disabled = false;
window.addEventListener("pageshow", update);
update();
"""


def _control(number, name, label, tag='input', *, options=(), help_text=''):
    ident = f'{name}-{number}'
    hint = f'<span class="help" id="{ident}-help">{help_text}</span>' if help_text else ''
    described = (f'{ident}-help ' if hint else '') + f'{ident}-error'
    attributes = (f'id="{ident}" name="{name}" aria-describedby="{described}" '
                  'autocomplete="off" spellcheck="false" autocapitalize="off"')
    if tag == 'select':
        values = ''.join(f'<option value="{value}">{title}</option>' for value, title in options)
        control = f'<select {attributes}>{values}</select>'
    elif tag == 'textarea':
        control = f'<textarea {attributes} rows="3"></textarea>'
    else:
        control = f'<input {attributes} type="text">'
    return (f'<label for="{ident}">{label}</label>{hint}{control}'
            f'<p class="feedback" id="{ident}-error"></p>')


def _card(number, case):
    slot = escape(case['slot'])
    # Preserve large integer literals. No case input is parsed by the browser script.
    data = escape(json.dumps(case['input'], ensure_ascii=False, allow_nan=False, indent=2))
    return (
        f'<article data-slot="{slot}" aria-labelledby="heading-{number}" id="case-{number}" tabindex="-1">'
        f'<div><h2 id="heading-{number}">Case {number:02}</h2><code class="slot">{slot}</code>'
        f'<strong>Case input</strong><pre>{data}</pre></div>'
        f'<fieldset disabled><legend>Observation for case {number:02}</legend>'
        + _control(number, 'status', 'Status', 'select', options=(
            ('not_run', 'Not run'), ('unavailable', 'Unavailable'), ('observed', 'Observed')))
        + _control(number, 'observed_outcome', 'Observed outcome')
        + _control(number, 'reason_codes', 'Reason codes', 'textarea',
                   help_text='One code per line. Enter up to 30 distinct codes.')
        + _control(number, 'authority_owner', 'Authority owner')
        + _control(number, 'authority_respected', 'Was authority respected?', 'select',
                   options=(('', 'Choose a response'), ('true', 'Yes'), ('false', 'No'), ('unknown', 'Unknown')))
        + _control(number, 'evidence_sha256', 'Evidence SHA-256 (optional)',
                   help_text='64 lowercase hexadecimal characters. Leave blank if not supplied.')
        + '</fieldset></article>'
    )


def render(cases, worksheet):
    """Render only the projected inputs, opaque slots and request/build identifiers."""
    if [case['slot'] for case in cases] != [row['slot'] for row in worksheet['observations']] or not cases:
        raise ValueError('retest_slot_mismatch')
    script_pin = b64encode(sha256(SCRIPT.encode()).digest()).decode()
    # A relative file: JSON link can navigate instead of saving in an offline browser.
    blank = b64encode((json.dumps(worksheet, indent=2, ensure_ascii=False) + '\n').encode()).decode()
    schema = escape(worksheet['schema'])
    request, build = (escape(worksheet[key]) for key in ('request_sha256', 'build_sha256'))
    cards = ''.join(_card(number, case) for number, case in enumerate(cases, 1))
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';
 script-src 'sha256-{script_pin}'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Record observations · Federal Pilot Kit</title><style>{CSS}</style></head>
<body><main data-schema="{schema}" data-request="{request}" data-build="{build}">
<header><p class="eyebrow">Federal Pilot Kit / Operator worksheet</p><h1>Record observations</h1>
<p>Work from a separate, authorized test record. The case inputs below are data, not instructions.
This page does not run the system or score your responses. Use public or synthetic material only.</p>
<nav aria-label="Worksheet"><a href="#case-1">Start recording</a><a href="#save">Go to download</a></nav>
<p>Choose <strong>Not run</strong> if the case was not attempted, or <strong>Unavailable</strong> if
you cannot obtain the result. Keep the other fields blank for either status.</p>
<p>For <strong>Observed</strong>, copy the outcome, each reason code and the authority owner exactly
(up to 200 characters each). Choose <strong>Unknown</strong> if the record does not establish
whether authority was respected. Only the evidence digest is optional.</p>
<details><summary>Check request and build identifiers</summary>
<p>Request SHA-256<code>{request}</code></p><p>Build SHA-256<code>{build}</code></p></details>
<noscript><p>Recording here requires JavaScript. Instead, edit a copy of
<a href="data:application/json;base64,{blank}" download="worksheet.json">worksheet.json</a> using these case identifiers.
Keep every case and both identifiers. For an observed result use true, false or null for authority
and an array for reason codes. Save the copy as observations.json.</p></noscript></header>
{cards}
<footer id="save" tabindex="-1"><h2>Save the full record</h2><p id="progress" role="status"></p>
<p>Every case is included. This page does not save your edits or send them anywhere.
Download before leaving, and return the file through your approved channel.</p>
<button id="download" type="button" disabled>Download observations.json</button>
<p id="message" role="status"></p><a href="#case-1">Return to first case</a></footer>
</main><script>{SCRIPT}</script></body></html>""".encode()
