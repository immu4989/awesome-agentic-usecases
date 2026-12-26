"""A script-free reading path through a fixed synthetic evaluator workbook."""

from html import escape
import re

from .report_html import STYLE, table


LESSONS = (
    ('outcome-revision', 'Revisit the outcome record'),
    ('grader-exposure', 'Keep excluded cases visible'),
    ('case-mix', 'Hold the case mix fixed'),
)

WORKBOOK_STYLE = STYLE + """
body{max-width:1024px;padding:40px 24px 56px}main{min-width:0}
a{color:#174f6b;text-underline-offset:.18em}a:hover{text-decoration-thickness:2px}
h1{font-size:clamp(2rem,5vw,3rem);letter-spacing:-.035em;margin:.3rem 0 1rem}
h2{font-size:1.55rem;letter-spacing:-.015em}h3{font-size:1.1rem;line-height:1.4}
.lead{font-size:1.13rem;max-width:66ch}.intro{max-width:74ch}
.lesson{margin-top:3rem;padding-top:1rem;border-top:1px solid #b9c7cf}
.lesson-question{font-size:1.18rem;font-weight:600;line-height:1.45;max-width:68ch}
.lesson-observation{max-width:76ch}.caution{padding:.8rem 1rem;border-left:3px solid #8b7040;background:#faf8f2}
.example{margin:1rem 0;border:1px solid #c2ced5;background:white;border-radius:6px}
article.example{padding:1rem 1.2rem}.example h3{margin:.25rem 0 .6rem}
.example p{margin:.6rem 0}.example-summary{display:block;padding:.8rem 1rem;cursor:pointer}
summary.example-summary{display:list-item;list-style-position:inside}
.variant{font-weight:600}.exit{font-size:.9rem;color:#455a64;display:block;margin:.35rem 0 0}
.example-body{padding:0 1rem 1rem}.example-link{display:inline-block;padding:.35rem 0;font-weight:600}
.command-label{font-size:.9rem;font-weight:600}
pre{white-space:pre-wrap;overflow-wrap:anywhere;word-break:normal;margin:.4rem 0 0;
padding:.85rem 1rem;border:1px solid #d3dde2;background:#f3f6f8;max-width:100%;box-sizing:border-box}
pre code{font-size:.88rem;line-height:1.6;user-select:text}
.summary-table table{min-width:680px}.summary-table caption{max-width:100%}
.controls-heading{margin-top:1.5rem}.handling{margin-top:3rem;border-top:1px solid #b9c7cf;padding-top:1rem}
.handling p{max-width:80ch}.quiet{color:#455a64}
@media(max-width:480px){body{padding:24px 18px 36px}h2{font-size:1.35rem}
article.example{padding:.85rem 1rem}.lesson{margin-top:2.25rem}}
@media(forced-colors:active){.example,.caution,pre{border:1px solid CanvasText}
a{color:LinkText}.exit,.quiet{color:CanvasText}}
@media print{body{max-width:none;padding:0}h1{font-size:24pt}h2{font-size:17pt}
.lesson{margin-top:1.5rem}.example{border-radius:0}pre{white-space:pre-wrap}
details::details-content{display:block;content-visibility:visible;height:auto}
details:not([open])>:not(summary){display:block!important}
summary.example-summary{list-style:none}h2,h3,summary{break-after:avoid}
.example-link{color:inherit}.scroll{overflow:visible}.summary-table table{min-width:0}}
"""


def _text(value):
    if not isinstance(value, str):
        raise ValueError('workbook_display_text_required')
    return escape(value, quote=True)


def _examples(lesson):
    examples = lesson['examples']
    if not isinstance(examples, list) or len(examples) != 6:
        raise ValueError('workbook_requires_six_examples_per_lesson')
    seen = set()
    for example in examples:
        variant = example['variant']
        if (not isinstance(variant, str) or re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', variant) is None
                or variant in seen or example['report_path'] != f"{lesson['id']}/{variant}/review.html"):
            raise ValueError('workbook_report_link_must_match_local_example')
        if type(example['exit_code']) is not int or example['exit_code'] not in (0, 1):
            raise ValueError('workbook_requires_native_diagnostic_exit')
        seen.add(variant)
    return examples


def _example(example, *, first):
    variant = _text(example['variant'])
    state = 'recorded flags remain' if example['exit_code'] else 'no recorded diagnostic flags'
    exit_label = f"Native replay exit {example['exit_code']} — {state}; not approval."
    label = (f'<h3>{variant}</h3><p class="exit">{exit_label}</p>' if first else
             f'<summary class="example-summary"><span class="variant">{variant}</span>'
             f'<span class="exit">{exit_label}</span></summary>')
    body = (f'<p>{_text(example["description"])}</p>'
            f'<a class="example-link" href="{_text(example["report_path"])}">Open {variant} report</a>'
            '<p class="command-label">Replay from the workbook directory</p>'
            f'<pre><code>{_text(example["command"])}</code></pre>')
    if first:
        return f'<article class="example"><p class="eyebrow">Start with this contrast</p>{label}{body}</article>'
    return f'<details class="example">{label}<div class="example-body">{body}</div></details>'


def render_index(workbook) -> str:
    """Render trusted workbook data, escaping prose and permitting only fixed local report links."""
    lessons = workbook['lessons']
    if not isinstance(lessons, list) or [lesson['id'] for lesson in lessons] != [key for key, _ in LESSONS]:
        raise ValueError('workbook_lesson_order_invalid')
    examples = [_examples(lesson) for lesson in lessons]
    boundary = _text(workbook['boundary'])
    navigation = ''.join(f'<a href="#{identity}">{index}. {title}</a>'
                         for index, (identity, title) in enumerate(LESSONS, 1))
    overview = table('Three lessons, six synthetic examples in each',
                     ('Lesson', 'Start with', 'Question to examine'),
                     [(f'{index}. {title}', cases[0]['variant'], lesson['question'])
                      for index, ((_, title), lesson, cases) in enumerate(zip(LESSONS, lessons, examples), 1)])
    sections = []
    for index, ((identity, title), lesson, cases) in enumerate(zip(LESSONS, lessons, examples), 1):
        sections.append(
            f'<section class="lesson" aria-labelledby="{identity}">'
            f'<h2 id="{identity}" tabindex="-1">{index}. {title}</h2>'
            f'<p class="lesson-question">{_text(lesson["question"])}</p>'
            f'<p class="lesson-observation">{_text(lesson["observation"])}</p>'
            f'<p class="caution"><strong>Keep in mind:</strong> {_text(lesson["caution"])}</p>'
            + _example(cases[0], first=True)
            + '<h3 class="controls-heading">Five further controls</h3>'
            '<p class="quiet">Open each contrast to read its result and replay command. '
            'Its native exit stays visible even while the explanation is closed.</p>'
            + ''.join(_example(example, first=False) for example in cases[1:]) + '</section>')
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src &#39;none&#39;; '
            'style-src &#39;unsafe-inline&#39;; base-uri &#39;none&#39;; form-action &#39;none&#39;">'
            f'<title>Evaluator workbook</title><style>{WORKBOOK_STYLE}</style></head><body><main>'
            '<header><p class="eyebrow">Offline learning · constructed evidence</p>'
            '<h1>Evaluator workbook</h1>'
            '<p class="lead">Read the contrast. Check the denominator. Replay the evidence.</p>'
            '<p class="intro">Three short lessons show how apparently better results can hide unresolved '
            'decisions, excluded errors or a different mix of cases. All 18 examples are synthetic; '
            'none measures a real public service.</p>'
            '<p class="notice">Workbook verification checks the learning material, not whether a system '
            'is acceptable. Native exit 1 is deliberate in adverse examples and remains visible here. '
            'A clean replay is not approval.</p></header>'
            f'<nav class="report-nav" aria-label="Workbook lessons">{navigation}</nav>'
            f'<div class="summary-table">{overview}</div>'
            '<p class="quiet">On a narrow screen, scroll the overview sideways. Keyboard users can '
            'focus its table region and use arrow keys. Report links open local files in this tab; '
            'use Back to return. Commands are selectable text, never executed by this page.</p>'
            + '\n'.join(sections)
            + '<section class="handling" aria-labelledby="handling">'
            '<h2 id="handling" tabindex="-1">Before using real evidence</h2>'
            f'<p>{boundary}</p>'
            '<p class="quiet">Use independently retained controls and the matching trusted implementation. '
            'Do not reuse demonstration pins as approval records. Keep complete original packets and '
            'decide disclosure permissions before sharing evidence.</p></section>'
            '</main></body></html>\n')
