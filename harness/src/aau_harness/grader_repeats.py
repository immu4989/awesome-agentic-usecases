"""Diagnose repeated recorded grader judgments without voting away contradictions or missing runs."""

import argparse
from collections import Counter
from html import escape
from pathlib import Path
import sys

from .agent_bom import AgentBomError, MAX_JSON_BYTES, digest, rendered
from .grader_review import _document, _id, _ids, _labels, review_grader, validate_plan as validate_grader_plan
from .inspect_pack import _capture
from .intake_review import _read_request, _sha
from .report_html import STYLE, table


FILES = {'plan.json', 'grader-plan.json', 'reference.json', 'runs.json', 'report.json', 'review.html', 'manifest.json'}
BOUNDARY = (
    'Descriptive repeated-grader diagnostic, not a reliability probability, independent sample count, '
    'majority-vote grader, statistical interval, causal drift analysis, certification, or approval. '
    'All judgments and references are supplied declarations; no grader or model is executed. One '
    'pinned grader plan fixes the same rubric, fallible reference labels, evidence census, splits, and '
    'groups for every declared repeat. Matching grader IDs do not prove unchanged model/prompt/configuration '
    'or independent executions. Repeat order is display order, not authenticated time. Identical submissions '
    'do not prove new executions. Missing repeats and omitted judgments stay missing; abstention is not '
    'correctness, and consistency can be consistently wrong. No favorable repeat selection, pooling of '
    'calibration with validation, or voting over repeats occurs. Disputed/unreviewed references never '
    'acquire a truth label through repeated judgments. Overlapping scopes must not be pooled. '
    'Protect the expected study-plan byte hash independently; it binds nested controls but does not '
    'prove preregistration, authority, source authenticity, rubric validity, blinding, or genuine trials. '
    'Original transcript/rubric contents are not read; original plan/reference/run JSON bytes are retained. '
    'No network, subprocess, received code, or external data collection occurs. Reports may reveal '
    'sensitive identifiers and labels; nothing is sanitized or approved for sharing.'
)


def _fail(code):
    raise AgentBomError('grader_repeats_' + code)


def validate_plan(raw, pin):
    if not _sha(pin) or not isinstance(raw, bytes) or digest(raw) != pin:
        _fail('plan_byte_pin_mismatch')
    plan = _document(raw)
    if (not isinstance(plan, dict) or set(plan) != {'plan_version', 'grader_plan', 'grader_id', 'repeat_ids'}
            or plan['plan_version'] != 'aau-grader-repeats-plan/1.0' or not _id(plan['grader_id'])):
        _fail('plan_contract_invalid')
    _ids(plan['repeat_ids'], 20)
    if len(plan['repeat_ids']) < 2:
        _fail('requires_two_to_twenty_repeats')
    grader_raw = rendered(plan['grader_plan'])
    grader = validate_grader_plan(grader_raw, digest(grader_raw))
    if len(grader['items']) * len(grader['criteria']) * len(plan['repeat_ids']) > 10000:
        _fail('planned_judgment_limit')
    return plan, grader_raw


def _case(row, repeat_ids):
    grades = [row['judgments'][identity] for identity in repeat_ids]
    counts = Counter(grades)
    has_pass, has_fail = bool(counts['pass']), bool(counts['fail'])
    pattern = ('contradictory_decisions' if has_pass and has_fail else 'only_pass_decisions' if has_pass
               else 'only_fail_decisions' if has_fail else 'no_decisions')
    complete = counts['pass'] + counts['fail'] == len(repeat_ids)
    consistent = complete and not (has_pass and has_fail)
    ref = row['reference']
    return {**row, 'counts': {s: counts[s] for s in ('pass', 'fail', 'abstain', 'missing')},
            'decision_pattern': pattern, 'all_repeats_decided_same': consistent,
            'complete_reference_agreement': consistent and ref in ('pass', 'fail') and grades[0] == ref,
            'complete_reference_disagreement': consistent and ref in ('pass', 'fail') and grades[0] != ref,
            'any_false_pass': ref == 'fail' and has_pass, 'any_false_failure': ref == 'pass' and has_fail}


def render_review(report):
    runs = [(r['repeat_id'], r['delivery_status'], r['supplied_judgment_count']) for r in report['repeats']]
    scopes = [(s['split'] + ' / ' + s['criterion'] + ' / ' + s['group_id'], s['planned_pairs'],
               s['contradictory_pairs'], s['pairs_with_missing_judgments'], s['pairs_with_abstentions'],
               s['complete_reference_disagreement_pairs']) for s in report['scopes']]
    rows = [(r['item_id'], r['split'], r['criterion'], r['reference'],
             *[r['judgments'][identity] for identity in report['repeat_ids']],
             r['decision_pattern'], r['complete_reference_disagreement']) for r in report['observations']]
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1"><title>Repeated grader audit</title>'
            f'<style>{STYLE}</style></head><body><main><h1>Does repeated grading agree, fail, or go missing?</h1>'
            '<p class="notice">Consistency is not correctness. Missing repeats stay missing. No majority vote or approval.</p>'
            f'<p>Declared grader: {escape(report["grader_id"])}. Repeat IDs are display labels, not proof of executions.</p>'
            '<p>Tab to a named table group; use arrow keys to scroll, then Tab to leave.</p>'
            + table('Every planned repeat, including absent deliveries', ('Repeat', 'Delivery', 'Supplied judgments'), runs)
            + table('Separate scopes: counts of item/criterion pairs, never independent trials',
                    ('Scope', 'Planned pairs', 'Contradictions', 'Missing judgments', 'Abstentions', 'Consistently wrong'), scopes)
            + table('Complete case-by-repeat census without vote reduction',
                    ('Item', 'Split', 'Criterion', 'Reference', *report['repeat_ids'], 'Decision pattern', 'Consistently wrong'), rows)
            + '<h2>Interpretation limits</h2><p>' + escape(BOUNDARY) + '</p></main></body></html>')


def repeat_payloads(plan_raw, reference_raw, runs_raw, *, plan_sha256):
    plan, grader_raw = validate_plan(plan_raw, plan_sha256)
    grader = plan['grader_plan']
    if not isinstance(reference_raw, bytes) or digest(reference_raw) != grader['reference_sha256']:
        _fail('reference_byte_pin_mismatch')
    _, reference = _labels(reference_raw, grader, reference=True)
    recording = _document(runs_raw)
    if (not isinstance(recording, dict) or set(recording) != {'recording_version', 'runs'}
            or recording['recording_version'] != 'aau-grader-repeats-recording/1.0'
            or not isinstance(recording['runs'], list) or len(recording['runs']) > len(plan['repeat_ids'])):
        _fail('recording_contract_invalid')
    observed, raw_hashes = {}, {}
    for run in recording['runs']:
        if not isinstance(run, dict) or set(run) != {'repeat_id', 'judgments'}:
            _fail('run_contract_invalid')
        identity = run['repeat_id']
        if not isinstance(identity, str) or identity not in plan['repeat_ids'] or identity in observed:
            _fail('duplicate_or_unplanned_repeat')
        raw = rendered(run['judgments'])
        native = review_grader(grader_raw, reference_raw, raw, plan_sha256=digest(grader_raw))
        if native['grader_id'] != plan['grader_id']:
            _fail('declared_grader_changed')
        observed[identity] = {(r['item_id'], r['criterion']): r['grader'] for r in native['observations']}
        raw_hashes.setdefault(digest(raw), []).append(identity)
    observations = []
    for item in grader['items']:
        for criterion in grader['criteria']:
            key = item['item_id'], criterion
            observations.append(_case({**item, 'criterion': criterion, 'reference': reference[key],
                                       'judgments': {identity: observed.get(identity, {}).get(key, 'missing')
                                                     for identity in plan['repeat_ids']}}, plan['repeat_ids']))
    groups = [{'group_id': 'overall', 'item_ids': [i['item_id'] for i in grader['items']]}, *grader['groups']]
    scopes = []
    for split in ('calibration', 'validation'):
        for criterion in grader['criteria']:
            for group in groups:
                rows = [r for r in observations if r['split'] == split and r['criterion'] == criterion and r['item_id'] in group['item_ids']]
                scopes.append({'split': split, 'criterion': criterion, 'group_id': group['group_id'], 'planned_pairs': len(rows),
                               'contradictory_pairs': sum(r['decision_pattern'] == 'contradictory_decisions' for r in rows),
                               'pairs_with_missing_judgments': sum(r['counts']['missing'] > 0 for r in rows),
                               'pairs_with_abstentions': sum(r['counts']['abstain'] > 0 for r in rows),
                               'all_repeats_decided_same_pairs': sum(r['all_repeats_decided_same'] for r in rows),
                               'complete_reference_disagreement_pairs': sum(r['complete_reference_disagreement'] for r in rows),
                               'complete_reference_agreement_pairs': sum(r['complete_reference_agreement'] for r in rows),
                               'pairs_with_any_false_pass': sum(r['any_false_pass'] for r in rows),
                               'pairs_with_any_false_failure': sum(r['any_false_failure'] for r in rows),
                               'unresolved_reference_pairs': sum(r['reference'] in ('disputed', 'unreviewed') for r in rows)})
    report = {'report_version': 'aau-grader-repeats/1.0', 'status': 'recorded_repeat_diagnostic',
              'grader_id': plan['grader_id'], 'repeat_ids': plan['repeat_ids'], 'decision_status': 'not_assessed',
              'repeats': [{'repeat_id': identity, 'delivery_status': 'received' if identity in observed else 'missing',
                           'supplied_judgment_count': sum(v != 'missing' for v in observed[identity].values()) if identity in observed else 0}
                          for identity in plan['repeat_ids']],
              'identical_canonical_judgment_submissions': [ids for ids in raw_hashes.values() if len(ids) > 1],
              'observations': observations, 'scopes': scopes, 'boundary': BOUNDARY,
              'input_sha256': {'plan.json': digest(plan_raw), 'reference.json': digest(reference_raw), 'runs.json': digest(runs_raw)},
              'implementation_sha256': {name: digest(Path(__file__).with_name(name).read_bytes()) for name in (
                  'grader_repeats.py', 'grader_review.py', 'grader_sensitivity.py', 'agent_bom.py', 'intake_review.py',
                  'inspect_pack.py', 'report_html.py', 'authority_html.py')}}
    files = {'plan.json': plan_raw, 'grader-plan.json': grader_raw, 'reference.json': reference_raw, 'runs.json': runs_raw,
             'report.json': rendered(report), 'review.html': render_review(report).encode()}
    files['manifest.json'] = rendered({'pack_version': 'aau-grader-repeats-pack/1.0',
                                      'files_sha256': {n: digest(raw) for n, raw in sorted(files.items())}})
    if any(len(raw) > MAX_JSON_BYTES for raw in files.values()):
        _fail('output_member_exceeds_limit')
    return report, files


def create_repeat_pack(plan_raw, reference_raw, runs_raw, directory, *, plan_sha256):
    if directory.exists() or directory.is_symlink():
        _fail('output_already_exists')
    report, files = repeat_payloads(plan_raw, reference_raw, runs_raw, plan_sha256=plan_sha256)
    directory.mkdir(parents=True, exist_ok=False)
    for name, raw in files.items():
        with (directory / name).open('xb') as stream:
            stream.write(raw)
    return report


def verify_repeat_pack(directory, *, plan_sha256):
    files, dirs = _capture(directory)
    if dirs or set(files) != FILES:
        _fail('inventory_invalid')
    report, expected = repeat_payloads(files['plan.json'], files['reference.json'], files['runs.json'], plan_sha256=plan_sha256)
    if files != expected:
        _fail('packet_does_not_recompute')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau grader-repeats', description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('create')
    for name in ('plan', 'reference', 'runs'):
        create.add_argument(name, type=Path)
    create.add_argument('--out', type=Path, required=True)
    verify = commands.add_parser('verify')
    verify.add_argument('directory', type=Path)
    for command in (create, verify):
        command.add_argument('--plan-sha256', required=True)
    demo = commands.add_parser('demo')
    demo.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'demo':
            from .grader_repeats_demo import create_demo
            create_demo(args.out)
            print('Created synthetic repeated-grader diagnostics. No grader execution or approval.')
            return 0
        if args.command == 'create':
            raw = _read_request(args.plan)
            validate_plan(raw, args.plan_sha256)
            report = create_repeat_pack(raw, _read_request(args.reference), _read_request(args.runs), args.out, plan_sha256=args.plan_sha256)
        else:
            report = verify_repeat_pack(args.directory, plan_sha256=args.plan_sha256)
        print(f'{report["status"]}: every planned repeat retained; not grader certification.')
        return 0
    except (ValueError, OSError, TypeError, KeyError, OverflowError, RecursionError):
        print('error: grader_repeats_input_or_replay_rejected; no verified diagnostic claimed.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
