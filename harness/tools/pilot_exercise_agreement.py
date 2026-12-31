"""Pair two already verified synthetic exercise reports by opaque case ID."""
from collections import Counter
from html import escape
import re

from aau_harness.report_html import table
from pilot_exercise_html import page
from pilot_exercise_scoring import ANSWERS, DEFECTS, JUDGMENTS


OUTCOMES = {
    'agree_correct': 'Agree, correct',
    'agree_wrong': 'Agree, wrong',
    'disagree': 'Disagree',
    'one_unresolved': 'One unresolved',
    'both_unresolved': 'Both unresolved',
}
BOUNDARY = (
    'Two supplied synthetic records, not necessarily two people. Agreement is an exact label '
    'match among cases both decided, not accuracy. Neither agreement nor disagreement proves '
    'independence, field effectiveness or approval. This report contains the answer key; '
    'keep it separate from participant materials.'
)


def _require(condition):
    if not condition:
        raise ValueError('pilot_agreement_mismatch')


def _index(report):
    _require(report['schema'] == 'aau-pilot-exercise-score/1.0' and report['synthetic'] is True
             and len(report['rows']) == 20)
    index = {}
    for row in report['rows']:
        label, history = row['case_id'], row['rounds']
        _require(isinstance(label, str) and label.strip() and label not in index
                 and row['expected'] in ANSWERS and isinstance(history, list) and 1 <= len(history) <= 5
                 and all(value is None or value in JUDGMENTS for value in history))
        _require(row['latest'] == next((v for v in reversed(history) if v is not None), None))
        index[label] = row
    _require(sum(row['expected'] == 'supported' for row in index.values()) == 10)
    return index


def _outcome(left, right, expected):
    if left not in ANSWERS or right not in ANSWERS:
        return 'one_unresolved' if left in ANSWERS or right in ANSWERS else 'both_unresolved'
    if left != right:
        return 'disagree'
    return 'agree_correct' if left == expected else 'agree_wrong'


def _view(left, right, select):
    rows = []
    for label in sorted(left):
        expected = left[label]['expected']
        a, b = select(left[label]), select(right[label])
        rows.append({
            'case_id': label, 'expected': expected, 'left': a, 'right': b,
            'outcome': _outcome(a, b, expected),
            'joint_missed_defect': expected in DEFECTS and a == b == 'supported',
            'joint_false_alert': expected == 'supported' and a in DEFECTS and b in DEFECTS,
        })
    counts = Counter(row['outcome'] for row in rows)
    agreed = counts['agree_correct'] + counts['agree_wrong']
    decided = agreed + counts['disagree']
    return {
        'planned': len(rows), 'both_decided': decided,
        **{key: counts[key] for key in OUTCOMES},
        'defects': sum(row['expected'] in DEFECTS for row in rows),
        'controls': sum(row['expected'] == 'supported' for row in rows),
        'joint_missed_defects': sum(row['joint_missed_defect'] for row in rows),
        'joint_false_alerts': sum(row['joint_false_alert'] for row in rows),
        'agreement_among_decided': {'numerator': agreed, 'denominator': decided} if decided else None,
        'rows': rows,
    }


def build(left, right):
    """Compare the first submitted round and the last nonblank choice, never the best."""
    for key in ('control_sha256', 'form_sha256'):
        _require(isinstance(left[key], str) and re.fullmatch('[0-9a-f]{64}', left[key])
                 and left[key] == right[key])
    a, b = _index(left), _index(right)
    _require(a.keys() == b.keys() and all(a[key]['expected'] == b[key]['expected'] for key in a))
    return {
        'schema': 'aau-pilot-agreement/1.0', 'synthetic': True,
        'control_sha256': left['control_sha256'], 'form_sha256': left['form_sha256'],
        'left_rounds': len(left['round_sha256']), 'right_rounds': len(right['round_sha256']),
        'identical_responses': all(a[key]['rounds'] == b[key]['rounds'] for key in a),
        'initial_round': _view(a, b, lambda row: row['rounds'][0]),
        'latest': _view(a, b, lambda row: row['latest']),
        'boundary': BOUNDARY,
    }


def _summary(title, view):
    ratio = view['agreement_among_decided']
    agreement = (f'{ratio["numerator"]}/{ratio["denominator"]}' if ratio else
                 'Not defined: no case decided by both')
    return (f'<section><h2>{title}</h2><p><strong>Agreement among decided: {agreement}</strong><br>'
            f'Both decided {view["both_decided"]}/{view["planned"]} cases.</p>'
            f'<p>Same correct answer: {view["agree_correct"]}<br>Same wrong answer: {view["agree_wrong"]}'
            f'<br>Different answers: {view["disagree"]}</p>'
            f'<p>One unresolved: {view["one_unresolved"]}<br>Both unresolved: {view["both_unresolved"]}</p>'
            f'<p>Both missed a defect: {view["joint_missed_defects"]}/{view["defects"]}<br>'
            f'Both raised a false alert: {view["joint_false_alerts"]}/{view["controls"]}</p></section>')


def _trail(anchor, title, view):
    def label(value):
        return 'No attempt' if value is None else value.replace('_', ' ').capitalize()

    rows = []
    for row in view['rows']:
        finding = OUTCOMES[row['outcome']]
        if row['joint_missed_defect']:
            finding += ' · Both missed a defect'
        if row['joint_false_alert']:
            finding += ' · Both raised a false alert'
        rows.append((row['case_id'], label(row['expected']), label(row['left']), label(row['right']), finding))
    return (f'<h2 id="{anchor}" tabindex="-1">{title}</h2>'
            + table(f'{title} · all 20 cases', ['Case ID', 'Key', 'Left', 'Right', 'Finding'], rows)
            + '<p><a href="#overview">Return to comparison</a></p>')


def render(report):
    """Self-contained coordinator review with keyboard-scrollable case tables."""
    first, latest = report['initial_round'], report['latest']
    warning = ('<p class="notice"><strong>Identical responses across all rounds.</strong> '
               'Check for a repeated file or copying before interpreting agreement. '
               'Matching choices alone cannot tell you why they match.</p>' if report['identical_responses'] else '')
    if (all(row['left'] == row['right'] == 'supported' for row in first['rows'])
            and latest['agree_correct'] == latest['planned']):
        warning += ('<p class="notice"><strong>Why agreement can stay perfect.</strong> In the public '
                    'teaching demo, both first rounds mark every claim supported. The second rounds '
                    'deliberately use the answer key. This example is scripted, not evidence of learning.</p>')
    content = (
        '<p>Compare two synthetic reviews of the same 20 claims. Start with the cases both decided, '
        'then check shared errors and what was left unresolved.</p>'
        '<nav class="report-nav" id="overview" tabindex="-1" aria-label="Review sections">'
        '<a href="#initial">First round cases</a><a href="#latest">Latest cases</a>'
        '<a href="#debrief">Debrief guide</a></nav>'
        f'{warning}<div class="twins">{_summary("First round", first)}'
        f'{_summary("Latest response per case", latest)}</div>'
        f'<p>Rounds supplied: left {report["left_rounds"]}, right {report["right_rounds"]}. '
        'First round includes blanks. Latest uses each side’s last nonblank choice for each case, '
        'which may come from different rounds. No attempt, unknown and abandoned are distinct; '
        'none counts as a decision, even if both sides match.</p>'
        '<p>Shared misses and false alerts overlap the counts above. A miss means both marked a '
        'defective claim supported. A false alert means both flagged a supported claim, even if '
        'they chose different reasons.</p>'
        '<section class="panel"><h2 id="debrief" tabindex="-1">What to investigate</h2>'
        '<ul><li><strong>Shared errors:</strong> Find the case ID on the worksheet. Check the requested '
        'source and deadline against the record before showing the matched control in the answer key.</li>'
        '<li><strong>Disagreements:</strong> Ask which event or coverage gap changed each judgment. '
        'Two different defect labels can both be wrong.</li>'
        '<li><strong>Unresolved cases:</strong> Separate missing attempts from uncertainty or an '
        'abandoned review. Keep the original round when discussing retries.</li></ul>'
        f'<p>{escape(report["boundary"])}</p></section>'
        f'{_trail("initial", "First round cases", first)}{_trail("latest", "Latest cases", latest)}'
        '<section class="panel"><h2>Trace this comparison</h2>'
        '<p>Match these SHA-256 values to the controls kept separately. This page alone '
        'cannot authenticate the files or show whether any rounds were withheld.</p>'
        f'<p>Kit control<br><code>{escape(report["control_sha256"])}</code></p>'
        f'<p>Practice form<br><code>{escape(report["form_sha256"])}</code></p>'
        f'<p>Left report<br><code>{escape(report["left_sha256"])}</code></p>'
        f'<p>Right report<br><code>{escape(report["right_sha256"])}</code></p></section>'
    )
    return page('When both reviews agree, are they right?', 'Coordinator only', content)
