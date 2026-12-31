"""Two passive front doors to the same four fixed pilot comparisons."""
from html import escape

from pilot_brief_demo import EXAMPLES


CSS = """
*{box-sizing:border-box}
body{margin:0;background:#f8f7f2;color:#1a3034;font:1rem/1.55 system-ui,sans-serif}
main{width:min(68rem,100%);margin:auto;padding:1.5rem clamp(1rem,4vw,3rem) 3rem}
header{display:flex;align-items:baseline;flex-wrap:wrap;justify-content:space-between;gap:.5rem;
 border-bottom:1px solid #c3cac4;padding-bottom:1rem;color:#425854}
header strong,.tag{font-size:.82rem;letter-spacing:.1em;text-transform:uppercase;color:#145c51}
h1,h2,p{margin:0}h1{font:normal clamp(2.4rem,5.4vw,4.3rem)/1.06 Georgia,serif;
 letter-spacing:-.035em;max-width:15ch;margin:.25em 0}
h2{font-size:1.28rem;line-height:1.25;margin-bottom:.8rem}
p{max-width:65ch}p+p{margin-top:.8rem}
.hero,.cards{display:grid;gap:1rem;grid-template-columns:repeat(2,minmax(0,1fr))}
.hero{align-items:center;gap:2rem;margin:2.25rem 0}
.figure{margin:0;background:#e6eeea;padding:clamp(1rem,3vw,2rem);border-left:4px solid #15574e}
.result{display:flex;flex-wrap:wrap;align-items:baseline;gap:.4rem 1rem;
 justify-content:space-between;padding:.8rem 0;border-bottom:1px solid #b2c2bc}
.result strong{font:normal 1.85rem Georgia,serif;font-variant-numeric:tabular-nums}
.result:last-of-type strong{color:#804317}
.note{margin-top:1rem;font-size:.94rem;color:#3c514f}
a{color:#09574c;text-underline-offset:.2em}a:focus-visible{outline:3px solid #713f13;outline-offset:4px}
.cards a{padding:1.1rem;background:white;border:1px solid #c7cfca;border-radius:.3rem;
 text-decoration:none;display:block}
.cards a:hover{border-color:#09574c}.cards b{text-decoration:underline}
.cards span{display:block;margin-top:.4rem;color:#273e40}
.actions{display:flex;gap:1rem;align-items:center;flex-wrap:wrap;margin:1.2rem 0}
.primary{background:#0c564c;color:white;padding:.85rem 1.1rem;font-weight:600;border-radius:.25rem}
section,footer{margin-top:2rem}footer{border-top:1px solid #c3cac4;padding-top:1.2rem}
code{display:block;padding:.7rem 1rem;background:#eeeee7;color:#263c3a;
 font-size:.92rem;overflow-wrap:anywhere;margin:.6rem 0}
@media(max-width:46rem){.hero,.cards{grid-template-columns:1fr}.hero{margin:1.3rem 0;gap:1rem}}
@media print{.hero,section,.cards a{break-inside:avoid}body{background:white}.primary{color:#123;background:none}}
"""

PROMPTS = {
    'tradeoff': 'Would you expand a service that led by 33 points but handled easier requests?',
    'partial': 'Five complex requests lack complete records. See why three successes would only tie.',
    'placement': 'Two routine and three complex outcomes are missing. Which four would put the candidate ahead?',
    'consistent': 'Compare a pilot with a matching workload and a shorter wait. What still needs review?',
}


def landing(checksum=None, size=None, revision=None):
    offline = checksum is None
    mode = 'Offline review' if offline else 'Pilot briefing kit'
    cards = ''.join(f'<a href="{key}.html"><b>{number:02} · {escape(title)}</b>'
                    f'<span>{escape(PROMPTS[key])}</span></a>'
                    for number, (key, title) in enumerate(EXAMPLES.items(), 1))
    actions = '' if offline else (
        '<div class="actions"><a class="primary" href="pilot-brief.zip" download>'
        f'Download offline kit (ZIP) · {(size + 1023) // 1024} KiB</a>'
        '<a href="SHA256SUMS">ZIP checksum</a></div>')
    reference = ('<p>Source commit supplied by the publisher. Keep it with the ZIP to locate '
                 f'the matching checkout.</p><code>{escape(revision)}</code>') if revision else ''
    handoff = (
        '<h2>Check the evidence</h2><p>Each folder under <strong>evidence/</strong> contains '
        'the plan, follow-up window, event histories, workload assignments, teaching checksums '
        'and a review in HTML and JSON. The four linked pages above work without a network.</p>'
        '<p>For a separate replay, use a trusted matching checkout, not a script supplied '
        'with a delivery. From that checkout, replace PATH with the path to this folder:</p>'
        '<code>python3 -I -B -S harness/tools/pilot_brief.py verify-demo PATH/evidence</code>'
        '<p>The expected review exits are 1, 1, 1 and 0. The first three flag findings. '
        'A successful replay does not turn them into passing evaluations.</p>'
    ) if offline else (
        '<h2>Take this to a review meeting</h2>'
        '<p>The ZIP contains only HTML and JSON. Follow your local review policy and compare '
        'the download with a separately trusted checksum before opening it. A checksum from '
        'the same page cannot authenticate the sender.</p>'
        f'<p>ZIP SHA-256</p><code>{escape(checksum)}</code>'
        f'{reference}'
        '<p>After approval, unpack into a new folder. Open <strong>pilot-brief/START_HERE.html</strong> '
        'in a browser. No installation, account or internet connection is needed to read it.</p>'
        '<p>Prefer not to extract a received archive? From a trusted matching checkout with '
        'Python 3.11 or newer, rebuild an exact match in a new folder:</p>'
        '<code>python3 -I -B -S harness/tools/pilot_brief_pack.py receive pilot-brief.zip --out meeting</code>'
        '<p>Open <strong>meeting/START_HERE.html</strong> only after success. If the check fails, '
        'stop and confirm the source revision and delivery.</p>')
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; '
            'base-uri \'none\'; form-action \'none\'">'
            f'<title>{mode} · Would you expand this pilot?</title><style>{CSS}</style></head>'
            f'<body><main><header><strong>AAU / {mode}</strong><span>Synthetic service records</span></header>'
            '<div class="hero"><div><p class="tag">A decision exercise</p><h1>Would you expand this pilot?</h1>'
            '<p>Five requests have incomplete records. Suppose four were fulfilled. '
            'Would that put the candidate service ahead?</p>' + actions + '</div>'
            '<aside class="figure" aria-label="Two hypothetical results">'
            '<h2>Same four successes, opposite results</h2>'
            '<div class="result"><span>3 complex + 1 routine</span><strong>+0.625</strong></div>'
            '<div class="result"><span>2 complex + 2 routine</span><strong>−1.25</strong></div>'
            '<p class="note">Candidate minus comparator in percentage points at the same workload mix. '
            'In example 03, each complex request has four times the weight of a routine request.</p></aside></div>'
            '<section><h2>Compare four scenarios</h2>'
            f'<nav class="cards" aria-label="Pilot comparisons">{cards}</nav></section>'
            f'<section>{handoff}</section><footer>Fixed synthetic examples only. These comparisons are not '
            'forecasts, causal evidence, measured public benefit or approval to deploy.</footer></main></body></html>').encode()
