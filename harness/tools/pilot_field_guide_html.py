"""Passive meeting guide and paper worksheet for the fixed public pilot examples."""
from html import escape


TOPICS = {
    'brief': {
        'task': 'Revisit a pilot decision',
        'question': 'Would four more successes settle it?',
        'pair': ('partial', 'placement'),
        'contrast': 'Five outcomes are missing. When all five cases are complex, four successes put '
                    'the candidate ahead at a common workload mix. When two cases are routine, the '
                    'same four successes can leave it behind.',
        'ask': 'Which missing histories would you need to recover before recommending expansion?',
        'test': 'Move two of five incomplete histories to routine work. Four successes may no longer suffice.',
    },
    'strata': {
        'task': 'Compare workloads',
        'question': 'Who got the easier work?',
        'pair': ('reversal', 'hidden-loss'),
        'contrast': 'A 33-point lead becomes a 7.5-point deficit when both services get the same '
                    'workload mix. In the second example, the lead survives that adjustment but '
                    'the candidate still trails by 4 points on complex cases.',
        'ask': 'Whose results would you examine separately before relying on the overall rate?',
        'test': 'A lead can survive adjustment and still hide worse results on complex cases.',
    },
    'time': {
        'task': 'Trace a reopening',
        'question': 'What did the deadline score miss?',
        'pair': ('reopened', 'continuous'),
        'contrast': 'Both requests were in a fulfilled state at the day-30 deadline. One reopened on day 3 and '
                    'was fulfilled again on day 29. That adds 26 days recorded as unfulfilled '
                    'without changing the deadline result.',
        'ask': 'Which events would you check before drawing a conclusion about someone’s actual wait?',
        'test': 'A reopening adds 26 unfulfilled days without changing the day-30 result.',
    },
    'pricing': {
        'task': 'Check a price comparison',
        'question': 'Is the monthly plan cheaper?',
        'pair': ('surge', 'even'),
        'contrast': 'Both schedules total 300,000 cases. A late surge puts the monthly plan $400 '
                    'above the flat charge. Even demand puts it $600 below. Unused allowance expires '
                    'before the busy months.',
        'ask': 'What monthly counts and exit costs are missing from the budget comparison?',
        'test': 'At the same annual volume, a late surge changes a $600 saving into a $400 premium.',
    },
    'capacity': {
        'task': 'Investigate a missed deadline',
        'question': 'Could a different review order work?',
        'pair': ('pressure', 'order'),
        'contrast': 'Three reviews need nine seconds of work by second six. Changing the order '
                    'only moves the miss. Change one deadline to second twelve and that same '
                    'alternative order meets every deadline.',
        'ask': 'Which deadlines and uninterrupted review slots can you confirm? A proposed order is not a policy.',
        'test': 'Both queues miss one deadline in arrival order. Reordering solves only one of them.',
    },
    'access': {
        'task': 'Find who had to try again',
        'question': 'Did more cases need a retry?',
        'pair': ('matched', 'retry-shift'),
        'contrast': 'All four cases finish in both examples. Even the totals match: seven contacts, '
                    'six attempts and 380 seconds of active effort. In Pair A, one case needs two '
                    'retries. In Pair B, two cases need one retry each. A switch from web to phone '
                    'can happen within one attempt.',
        'ask': 'Which records show when a new attempt began? How would you distinguish no start from missing history?',
        'test': 'The same six attempts yield four completions, but first-try successes fall from three to two.',
    },
}


CSS = """
*{box-sizing:border-box}
:root{color-scheme:light;--ink:#182f35;--pine:#10584c;--rust:#87401e;--rule:#bdcac6}
body{margin:0;background:#f9f8f4;color:var(--ink);font:1rem/1.55 system-ui,sans-serif;overflow-wrap:anywhere}
main{max-width:72rem;margin:auto;padding:1.5rem clamp(1rem,5vw,3.5rem) 3rem}
h1,h2,p,ul,ol{margin:0}p{max-width:66ch}p+p{margin-top:.75rem}
h1,h2{font:normal clamp(1.65rem,3.2vw,2.35rem)/1.12 Georgia,serif;letter-spacing:-.02em;text-wrap:balance}
h1{font-size:clamp(2.6rem,6vw,4.65rem);margin:.26em 0;max-width:16ch;letter-spacing:-.04em}
a{color:var(--pine);text-underline-offset:.19em;text-decoration-thickness:.08em}
a:hover{text-decoration-thickness:.16em}a:focus-visible,[tabindex="-1"]:focus{outline:3px solid #933c14;outline-offset:4px}
.skip{position:absolute;top:.7rem;left:1rem;background:white;padding:.6rem;transform:translateY(-180%)}
.skip:focus{transform:none}
header,.kicker,.pair{font-weight:700;font-size:.82rem;letter-spacing:.075em;text-transform:uppercase}
header{display:flex;flex-wrap:wrap;gap:.4rem 1rem;justify-content:space-between;padding:.5rem 0 1rem;
 color:var(--pine);border-bottom:2px solid var(--pine)}
.intro,.guide .question{display:grid;grid-template-columns:minmax(0,1.18fr) minmax(0,1fr);
 gap:clamp(1rem,5vw,4rem);padding:clamp(1.6rem,4vw,3rem) 0}
.intro{align-items:center}.lede{font-size:1.1rem}
.actions{display:flex;flex-wrap:wrap;align-items:center;gap:.6rem 1.3rem;margin-top:1.2rem}
.actions a{display:block;padding:.65rem 0;font-weight:650}
.actions .primary{color:white;background:var(--pine);padding:.8rem 1.1rem;border-radius:4px}
nav{background:#e6efea;padding:clamp(.9rem,3vw,1.65rem);border-top:3px solid var(--pine)}
nav a{display:flex;gap:1rem;align-items:baseline;padding:.72rem .2rem;border-top:1px solid #a7bbb4}
nav b{font-size:.85rem;font-variant-numeric:tabular-nums}nav p{font-weight:700;margin-bottom:.7rem}
.question,.handoff{border-top:1px solid var(--rule);scroll-margin-top:1rem}
.kicker,.pair{color:var(--rust)}.kicker{margin-bottom:.6rem}
.question h2,.handoff h2{margin-bottom:1rem}
.ask{border-left:3px solid var(--rust);padding-left:.9rem;font-weight:600}
.cases{list-style:none;padding:0}.cases li{display:flex;align-items:baseline;gap:.75rem;
 justify-content:space-between;border-bottom:1px solid var(--rule)}
.case{display:block;flex:1;padding:.67rem .1rem;min-width:0}.featured{font-weight:700}
.pair{font-size:.75rem;white-space:nowrap}
.handoff{padding-top:1.7rem}.handoff code{font-size:.94em}
.command{display:block;background:#e9efec;color:#183730;padding:.8rem 1rem;margin:.8rem 0;
 overflow-wrap:anywhere;white-space:pre-wrap}
footer{margin-top:2rem;border-top:1px solid var(--rule);padding:1rem 0;color:#384e51}
.sheet{max-width:54rem}.sheet h1{max-width:none;font-size:clamp(2rem,4vw,3rem)}
.sheet .question{margin-top:1.4rem;padding-top:1rem;break-inside:avoid}
.sheet h2{font:700 1.15rem/1.28 system-ui,sans-serif;letter-spacing:0;margin-bottom:.35rem}
.sheet .question p+p{margin-top:.35rem}.lines span{display:block;height:1.85rem;border-bottom:1px solid #758682}
@media(max-width:48rem){.intro,.guide .question{grid-template-columns:minmax(0,1fr)}}
@media(forced-colors:active){a:focus-visible,[tabindex="-1"]:focus{outline-color:Highlight}}
@page{margin:14mm}
@media print{
 body{background:white;color:black;font-size:10.5pt;line-height:1.3}
 main{max-width:none;padding:0}.skip,nav,.actions,.screen{display:none}
 header{padding:0 0 5pt;font-size:9pt}.intro{display:block;padding:8pt 0}.lede{font-size:11pt}
 h1,.sheet h1{font-size:22pt;max-width:none;margin:6pt 0}h2{font-size:15pt}
 .guide .question{padding:12pt 0;gap:15pt;break-inside:avoid}
 .cases li a{padding:4pt 0}p{max-width:none}
 .sheet .question{padding-top:6pt;margin-top:8pt}.sheet h2{font-size:11.5pt;margin-bottom:2pt}
 .sheet .question:nth-of-type(4){break-before:page}
 .sheet .question p+p{margin-top:2pt}.lines span{height:15pt}
 footer{padding:5pt 0;margin-top:10pt;font-size:9pt}
}
"""


def _page(title, kind, mode, content):
    skip = '<a class="skip" href="#questions">Skip to questions</a>' if kind == 'guide' else ''
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; '
            'base-uri \'none\'; form-action \'none\'">'
            f'<title>{title} · AAU</title><style>{CSS}</style></head><body><main class="{kind}">'
            f'{skip}<header><strong>AAU / Pilot field guide</strong><span>{mode}</span></header>'
            f'{content}<footer>Fixed synthetic examples only. No measured public benefit, forecast, '
            'procurement recommendation or approval to deploy.</footer></main></body></html>').encode()


def _question(family, labels, number, online):
    topic = TOPICS[family]
    root = f'../pilot-{family}' if online else f'reports/{family}'
    links = []
    for slug, label in labels.items():
        featured = slug in topic['pair']
        mark = f'<span class="pair">Pair {"AB"[topic["pair"].index(slug)]}</span>' if featured else ''
        style = 'case featured' if featured else 'case'
        links.append(f'<li><a class="{style}" href="{root}/{escape(slug)}.html">{escape(label)}</a>{mark}</li>')
    return (f'<section class="question" id="{family}" tabindex="-1"><div>'
            f'<p class="kicker">{number:02} / {escape(topic["task"])}</p>'
            f'<h2>{escape(topic["question"])}</h2><p>{escape(topic["contrast"])}</p>'
            f'<p class="ask">{escape(topic["ask"])}</p></div>'
            f'<ul class="cases" role="list">{"".join(links)}</ul></section>')


def _handoff(checksum, revision):
    if checksum is None:
        return (
            '<div class="handoff"><h2>Trace a finding offline</h2>'
            '<p>Each report has a matching evidence folder. For example, the incomplete-history '
            'comparison is in <code>evidence/brief/partial/</code>. Open <code>review/report.json</code> '
            'there for the exact values or <code>review/review.html</code> for a readable copy. '
            'The adjacent inputs and <code>pins.json</code> are teaching material, not independent controls.</p>'
            '<p>Keep notes outside this folder. To replay all examples, use a separately trusted '
            'matching checkout with Python 3.11 or newer. Replace PATH with the folder containing this page.</p>'
            '<code class="command">python3 -I -B -S harness/tools/pilot_field_guide.py verify-folder PATH</code>'
            '<p>To check only the four pilot decision examples:</p>'
            '<code class="command">python3 -I -B -S harness/tools/pilot_brief.py verify-demo PATH/evidence/brief</code>'
            '<p>A successful replay means the files reproduced, not that the findings were favorable.</p></div>'
        )
    source = ('<p>Source revision supplied by the publisher:</p>'
              f'<code class="command">{escape(revision)}</code>') if revision else ''
    return (
        '<div class="handoff"><h2>Bring a verified copy to the meeting</h2>'
        '<p>The ZIP contains only HTML and JSON. Follow your local review process. Compare the ZIP '
        'with a separately trusted SHA-256 value before opening it. A digest from this page alone '
        'cannot authenticate its publisher.</p>'
        f'<p><a href="SHA256SUMS">Download the ZIP checksum</a> · SHA-256</p>'
        f'<code class="command">{escape(checksum)}</code>{source}'
        '<p>From a trusted matching checkout with Python 3.11 or newer, check the download without '
        'extracting it. Use the path to your ZIP in place of the filename below.</p>'
        '<code class="command">python3 -I -B -S harness/tools/pilot_field_guide.py verify pilot-field-guide.zip</code>'
        '<p>To rebuild a matching copy into a new folder named <code>meeting</code>:</p>'
        '<code class="command">python3 -I -B -S harness/tools/pilot_field_guide.py receive pilot-field-guide.zip '
        '--out meeting</code>'
        '<p>After success, open <code>meeting/START_HERE.html</code> in a browser. If a check fails, '
        'stop and confirm the source revision and delivery. Never use partial output.</p></div>'
    )


def landing(inventory, checksum=None, size=None, revision=None, *, shared=False):
    """Link the same cases on Pages or inside a verified offline folder."""
    online = checksum is not None
    count = sum(len(labels) for labels in inventory.values())
    download = (f'<a class="primary" href="pilot-field-guide.zip" download>'
                f'Download guide (ZIP, {size / 1_000_000:.1f} MB)</a>') if online else ''
    jumps = ''.join(f'<a href="#{family}"><b>{number:02}</b>{escape(TOPICS[family]["task"])}</a>'
                    for number, family in enumerate(inventory, 1))
    sections = ''.join(_question(family, labels, number, shared)
                       for number, (family, labels) in enumerate(inventory.items(), 1))
    content = (
        '<div class="intro"><div><h1>What could change your decision?</h1>'
        '<p class="lede">Choose one question. Open the examples marked Pair A and Pair B, '
        'then use your browser’s Back button to return. Which fact changed your answer?</p>'
        f'<div class="actions">{download}<a href="worksheet.html">Printable review worksheet</a></div></div>'
        '<nav id="questions" tabindex="-1" aria-label="Choose a review question">'
        f'<p>{len(inventory)} questions · {count} synthetic examples</p>{jumps}</nav></div>'
    )
    return _page('Pilot field guide', 'guide', 'Meeting kit' if online else 'Offline edition',
                 content + sections + _handoff(checksum, revision))


def worksheet(inventory):
    """One static worksheet, with no fields, file paths, or network-dependent navigation."""
    sections = []
    for number, (family, labels) in enumerate(inventory.items(), 1):
        topic = TOPICS[family]
        a, b = (escape(labels[key]) for key in topic['pair'])
        sections.append(
            f'<section class="question" id="{family}"><h2>{number:02} · {escape(topic["question"])}</h2>'
            f'<p><strong>Compare:</strong> {a} / {b}.</p>'
            f'<p><strong>Counterexample:</strong> {escape(topic["test"])}</p>'
            f'<p><strong>What would change my mind?</strong> {escape(topic["ask"])}</p>'
            '<div class="lines" aria-hidden="true"><span></span><span></span></div></section>'
        )
    intro = ('<h1>Pilot review worksheet</h1>'
             '<p>Write your initial judgment and the evidence that would change it. Use only synthetic '
             'examples. Keep notes outside the verified guide.</p>'
             '<p class="screen">Print this sheet for handwritten notes. Use your browser’s Back button '
             'to return to the guide.</p>')
    return _page('Pilot review worksheet', 'sheet', 'Synthetic exercises', intro + ''.join(sections))
