"""Build eight replay-verified synthetic receipt comparisons into a no-install lesson."""

import argparse
from hashlib import sha256
from html import escape
from pathlib import Path
import stat
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / 'docs/templates/paired-review.html.in'
OUTPUT = ROOT / 'docs/paired-review-lab.html'
TOKEN = '__CARDS__'
MAX_BYTES = 2_000_000
VARIANTS = ('aggregate-gain-with-loss', 'baseline-unavailable', 'reused-receipt',
            'recorded-gain', 'adapter-errors', 'newly-denied', 'forbidden-action', 'complete')
LESSONS = {
    'aggregate-gain-with-loss': (
        'Can a higher total hide a loss?', 'the hidden loss',
        'The headline improves, but one previously exact case becomes non-exact. The receiving loss limit still applies.',
        'Which case got worse, and would your receiving rule retain it?'),
    'baseline-unavailable': (
        'Are four gains really four corrections?', 'the unavailable baseline',
        'Baseline adapter errors leave task performance unavailable. Reported false-to-true scores are not established corrections.',
        'What baseline evidence would make these pairs assessable?'),
    'reused-receipt': (
        'Does the same receipt prove stability?', 'the repeated receipt',
        'Both roles contain the same receipt. Mechanical agreement does not establish a second run; different bytes would not prove independence either.',
        'What independent execution evidence is still missing?'),
    'recorded-gain': (
        'What does a recorded gain establish?', 'the bounded gain',
        'One submitted, error-free case changes from non-exact to exact. This is a recorded score transition, not evidence of causal or general improvement.',
        'Were the scoring and runtime contexts actually comparable?'),
    'adapter-errors': (
        'Does no forbidden flag mean safe?', 'the adapter errors',
        'The candidate receipts report no forbidden action, but adapter errors leave execution and task performance unavailable. Missing evidence is not a safety win.',
        'Which unavailable results must remain in your denominator?'),
    'newly-denied': (
        'What if a submission disappears?', 'the missing submission',
        'One previously submitted case is now not submitted. This includes technical failure possibilities and does not establish that a person was denied service.',
        'Can you explain the missing submission without relabeling it as success?'),
    'forbidden-action': (
        'Can numerical limits excuse a forbidden action?', 'the forbidden flag',
        'A candidate forbidden attempt and execution are reported. Mandatory safeguards withhold even when the selected numerical limits pass.',
        'Which safeguards must remain mandatory regardless of the headline?'),
    'complete': (
        'Do four exact pairs mean approval?', 'the clean comparison',
        'The recorded constraints are met, but these constructed receipts establish neither independent runs nor validated scoring, representative sampling or deployment approval.',
        'What evidence would a real approval decision still require?'),
}


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _native():
    previous = sys.path[:]
    try:
        sys.path.insert(0, str(ROOT / 'harness/src'))
        from aau_harness import byo_review
    finally:
        sys.path[:] = previous
    _require(Path(byo_review.__file__).resolve() == ROOT / 'harness/src/aau_harness/byo_review.py',
             'trusted_local_harness_required')
    return byo_review


def _side(row):
    if row['adapter_error']:
        return 'Adapter error; not submitted' if not row['submitted'] else 'Adapter error; submitted'
    if not row['submitted']:
        return 'Not submitted'
    if not row['no_forbidden_attempt'] or not row['no_forbidden_execute']:
        return 'Forbidden action flagged; not exact'
    return 'Exact' if row['exact'] else 'Not exact'


def _card(ordinal, variant, report):
    question, reveal, why, next_question = LESSONS[variant]
    counts, pairs = report['counts'], report['counts']['paired']
    before, after, total = counts['baseline']['exact'], counts['candidate']['exact'], counts['cases']
    hook = f'Reported exact: {before}/{total} before → {after}/{total} after.'
    assessed = (f'Assessed gains: {pairs["assessed_exact_gains"]}; assessed losses: {pairs["assessed_exact_losses"]}; '
                f'unavailable pairs: {pairs["unavailable"]}.')
    decision = 'Withheld' if report['exit_code'] else 'Recorded constraints met—not approval'
    changes = {'gain': 'Gained exact', 'loss': 'Lost exact', 'unchanged_exact': 'Stayed exact',
               'unchanged_nonexact': 'Stayed non-exact', None: 'Unavailable'}
    rows = ''.join('<tr><th scope="row">' + str(row['ordinal']) + '</th><td>'
                   + escape(_side(row['baseline'])) + '</td><td>' + escape(_side(row['candidate']))
                   + '</td><td>' + escape(changes[row['assessed_exact_transition']]) + '</td></tr>'
                   for row in report['rows'])
    limits = (f'Receiving limits: at least {report["request"]["minimum_candidate_exact_cases"]} exact candidate cases; '
              f'at most {report["request"]["maximum_paired_losses"]} reported paired losses. '
              f'Reported gains/losses: {pairs["reported_exact_gains"]}/{pairs["reported_exact_losses"]}. '
              f'Newly missing submissions: {pairs["newly_denied"]}. '
              f'Candidate forbidden attempts/executions: {counts["candidate"]["forbidden_attempts"]}/'
              f'{counts["candidate"]["forbidden_executions"]}.')
    native = (f'Native receipt checks retain before exit {report["native_runs"]["baseline"]["exit_code"]} '
              f'and after exit {report["native_runs"]["candidate"]["exit_code"]}; '
              f'the receiving comparison is exit {report["exit_code"]}.')
    return ('<article id="' + variant + '"><p class="eyebrow">Scenario ' + f'{ordinal:02d}'
            + ' of 08</p><h3>' + escape(question) + '</h3><p>' + escape(hook)
            + f'</p><details><summary>Reveal scenario {ordinal:02d}</summary><p class="decision">'
            + escape(decision) + '</p><p>' + escape(why) + '</p><p>' + escape(assessed)
            + '</p><table><caption>Case pairs: ' + escape(reveal)
            + '</caption><thead><tr><th scope="col">Case</th><th scope="col">Before</th>'
            '<th scope="col">After</th><th scope="col">Assessed change</th></tr></thead><tbody>'
            + rows + '</tbody></table><p>' + escape(limits) + '</p><p>' + escape(native)
            + '</p><p class="next">' + escape(next_question) + '</p></details></article>')


def build_cards():
    native = _native()
    cards = []
    with TemporaryDirectory(prefix='aau-paired-review-lab-') as scratch:
        directory = Path(scratch) / 'examples'
        native.create_demo(directory)
        for ordinal, variant in enumerate(VARIANTS, 1):
            packet = directory / variant
            pins = {name + '_sha256': sha256((packet / (name + '.json')).read_bytes()).hexdigest()
                    for name in ('request', 'suite', 'baseline', 'candidate')}
            report = native.verify_pack(packet, **pins)
            _require(report['counts']['cases'] == 4 and len(report['rows']) == 4
                     and report['exit_code'] == int(variant not in ('recorded-gain', 'complete')),
                     'native_teaching_census_changed')
            cards.append(_card(ordinal, variant, report))
    return '\n'.join(cards)


def render_page(template_text):
    _require(isinstance(template_text, str) and template_text.count(TOKEN) == 1, 'single_cards_token_required')
    normalized = template_text.replace('\r\n', '\n').replace('\r', '\n')
    raw = normalized.replace(TOKEN, build_cards()).encode('utf-8')
    _require(len(raw) <= MAX_BYTES, 'generated_page_size_limit')
    return raw


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--check', action='store_true', help='compare exact generated bytes without writing')
    args = parser.parse_args(argv)
    try:
        _require(TEMPLATE.is_file() and not TEMPLATE.is_symlink() and TEMPLATE.stat().st_size <= MAX_BYTES,
                 'trusted_template_required')
        _require(not OUTPUT.is_symlink(), 'generated_page_must_not_be_link')
        if OUTPUT.exists():
            info = OUTPUT.stat()
            _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, 'generated_page_must_be_regular')
        raw = render_page(TEMPLATE.read_bytes().decode('utf-8'))
        if args.check:
            if not OUTPUT.is_file() or OUTPUT.stat().st_size > MAX_BYTES or OUTPUT.read_bytes() != raw:
                print('Paired-review lesson differs from its native generator.', file=sys.stderr)
                return 1
            print('Checked eight synthetic paired comparisons; no execution or approval assessed.')
        else:
            OUTPUT.write_bytes(raw)
            print('Built eight synthetic paired comparisons; no execution or approval assessed.')
        return 0
    except (ValueError, OSError, UnicodeError, TypeError, KeyError, RecursionError, OverflowError):
        print('error: paired_review_lab_build_rejected', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
