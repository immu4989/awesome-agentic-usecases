"""Prepare per-reviewer local forms and reconcile their returns into a native reference packet."""

import argparse
from collections import Counter
from pathlib import Path
import sys

from .agent_bom import MAX_JSON_BYTES, digest, rendered
from .artifact_review import read_input
from .reference_review import FILES, _document, _plan, reference_payloads


MAX_TEXT_BYTES = 500_000
BOUNDARY = (
    'This is a coordinator record. Distribute only the individually assigned, verified HTML sheet. '
    'Every sheet includes the complete rubric, criteria and evidence. Item aliases omit plan metadata, '
    'not clues in supplied text. Assignment tokens bind a plan and slot, not the respondent or execution. '
    'No blinding, reviewer independence, accuracy, authenticity, authorization or conformance is proved. '
    'Missing responses are not abstentions. The packet contains the original evidence and reasons; '
    'it is not sanitized. Retain plan and receipt hashes independently of the packet.'
)


def _directory(path, allowed, *, optional=False, limit=None):
    """Capture a flat closed inventory. Never derive a path from a plan identifier."""
    path = Path(path)
    if path.is_symlink() or not path.is_dir():
        raise ValueError('expected a regular directory')
    files = {}
    remaining = limit if limit is not None else len(allowed) * MAX_JSON_BYTES
    for member in path.iterdir():
        if member.name not in allowed or member.name in files:
            raise ValueError('unexpected member')
        raw = read_input(member, min(remaining, MAX_JSON_BYTES))
        remaining -= len(raw)
        files[member.name] = raw
    if not optional and set(files) != set(allowed):
        raise ValueError('missing member')
    return files


def _write(directory, files):
    directory.mkdir(parents=True, exist_ok=False)
    for name, raw in files.items():
        with (directory / name).open('xb') as stream:
            stream.write(raw)


def _new(path, *inputs):
    path = Path(path)
    if path.exists() or path.is_symlink() or any(path.resolve().is_relative_to(Path(i).resolve()) for i in inputs):
        raise ValueError('require a new destination outside input directories')
    return path


def _plan_for_sheets(raw, pin):
    raw.decode('utf-8')
    plan, _ = _plan(raw, pin)
    return plan


def _sources(plan):
    return {'rubric.txt': plan['rubric_sha256'],
            **{f'evidence-{i:03d}.txt': item['evidence_sha256'] for i, item in enumerate(plan['items'], 1)}}


def _text(raw, pin):
    value = raw.decode('utf-8')
    if (digest(raw) != pin or not value.strip()
            or any(ord(c) < 32 and c not in '\n\r\t' for c in value)):
        raise ValueError('nonblank, pinned plain text required')
    return value


def _bounded(raw):
    if len(raw) > MAX_JSON_BYTES:
        raise ValueError('member exceeds size limit')
    return raw


def _prepare(plan_raw, plan, sources):
    from .rating_form import render_sheet

    pin = digest(plan_raw)
    source_pins = _sources(plan)
    if set(sources) != set(source_pins) or sum(map(len, sources.values())) > MAX_TEXT_BYTES:
        raise ValueError('source inventory or size invalid')
    texts = {name: _text(sources[name], expected) for name, expected in source_pins.items()}
    evidence = {item['item_id']: texts[f'evidence-{i:03d}.txt'] for i, item in enumerate(plan['items'], 1)}
    files = {'plan.json': plan_raw, **sources}
    sheets = []
    # Break plan order and rotate the first case. Deterministic presentation is not randomization.
    order = sorted(evidence, key=lambda item: digest([pin, item]))
    for number, rater in enumerate(plan['raters'], 1):
        offset = (number - 1) % len(order)
        cases = [{'case_id': f'case-{i:03d}', 'item_id': item}
                 for i, item in enumerate(order[offset:] + order[:offset], 1)]
        assignment = digest({'version': 'aau-rating-assignment/1.0', 'plan_sha256': pin,
                             'sheet_number': number, 'cases': cases})
        display = [{'case_id': case['case_id'], 'text': evidence[case['item_id']]} for case in cases]
        html = _bounded(render_sheet(assignment, number, texts['rubric.txt'], display, plan['criteria']))
        files[f'sheet-{number:02d}.html'] = html
        sheets.append({'sheet_number': number, 'rater_id': rater, 'assignment_sha256': assignment,
                       'sheet_sha256': digest(html), 'cases': cases})
    index = {'format_version': 'aau-rating-assignments/1.0', 'plan_sha256': pin, 'sheets': sheets}
    files['assignments.json'] = _bounded(rendered(index))
    return index, files


def prepare(plan_path, sources, directory, *, plan_sha256):
    """Prepare trusted coordinator files. Only single sheets are intended for reviewers."""
    directory = _new(directory, sources)
    raw = read_input(plan_path, MAX_JSON_BYTES)
    plan = _plan_for_sheets(raw, plan_sha256)
    index, files = _prepare(raw, plan, _directory(sources, _sources(plan), limit=MAX_TEXT_BYTES))
    _write(directory, files)
    return index


def _prepared(directory, pin):
    directory = Path(directory)
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError('invalid coordinator directory')
    raw = read_input(directory / 'plan.json', MAX_JSON_BYTES)
    plan = _plan_for_sheets(raw, pin)
    names = _sources(plan)
    allowed = set(names) | {'plan.json', 'assignments.json'} | {
        f'sheet-{i:02d}.html' for i in range(1, len(plan['raters']) + 1)}
    captured = _directory(directory, allowed, limit=MAX_TEXT_BYTES + (len(allowed) - len(names)) * MAX_JSON_BYTES)
    index, expected = _prepare(raw, plan, {name: captured[name] for name in names})
    if captured != expected:
        raise ValueError('prepared materials do not recompute')
    return plan, index, captured


def verify_prepared(directory, *, plan_sha256):
    return _prepared(directory, plan_sha256)[1]


def verify_sheet(path, *, sheet_sha256):
    """Compare an isolated sheet to the coordinator's independent byte pin without opening it."""
    raw = read_input(path, MAX_JSON_BYTES)
    if not raw or digest(raw) != sheet_sha256:
        raise ValueError('individual worksheet pin mismatch')


def _response(raw, sheet, plan):
    raw.decode('utf-8')
    value = _document(raw)
    if (set(value) != {'format_version', 'assignment_sha256', 'rows'}
            or value['format_version'] != 'aau-rating-response/1.0'
            or value['assignment_sha256'] != sheet['assignment_sha256']
            or not isinstance(value['rows'], list)
            or len(value['rows']) > len(plan['items']) * len(plan['criteria'])):
        raise ValueError('invalid response or assignment mismatch')
    aliases = {case['case_id']: case['item_id'] for case in sheet['cases']}
    pins = {item['item_id']: item['evidence_sha256'] for item in plan['items']}
    for row in value['rows']:
        if (not isinstance(row, dict) or set(row) != {'case_id', 'criterion', 'verdict', 'rationale'}
                or not all(isinstance(v, str) for v in row.values()) or row['case_id'] not in aliases):
            raise ValueError('invalid response row')
        item = aliases[row['case_id']]
        # The native panel validator checks the criterion, duplicate keys, verdict and rationale.
        yield {'item_id': item, 'criterion': row['criterion'], 'evidence_sha256': pins[item],
               'rater_id': sheet['rater_id'], 'verdict': row['verdict'], 'rationale': row['rationale']}


def _collect(prepared, returns, pin):
    plan, index, files = _prepared(prepared, pin)
    allowed = {f"response-{s['sheet_number']:02d}.json" for s in index['sheets']}
    responses = _directory(returns, allowed, optional=True)
    rows, summaries = [], []
    for sheet in index['sheets']:
        name = f"response-{sheet['sheet_number']:02d}.json"
        raw = responses.get(name)
        submitted = list(_response(raw, sheet, plan)) if raw is not None else []
        rows.extend(submitted)
        summaries.append({'file': name, 'assignment_sha256': sheet['assignment_sha256'],
                          'response_sha256': digest(raw) if raw is not None else None,
                          'state': 'missing' if raw is None else 'returned' if submitted else 'empty',
                          'submitted': len(submitted)})
    # Normalize only the order of rows in the native export; the original returns remain byte-exact.
    rows.sort(key=lambda r: (r['item_id'], r['criterion'], r['rater_id']))
    ratings = _bounded(rendered({'format_version': 'aau-reference-ratings/1.0',
                                 'rubric_sha256': plan['rubric_sha256'], 'rows': rows}))
    decisions = rendered({'format_version': 'aau-reference-adjudications/1.0',
                          'rubric_sha256': plan['rubric_sha256'], 'ratings_sha256': digest(ratings), 'rows': []})
    report, packet = reference_payloads(files['plan.json'], ratings, decisions, plan_sha256=pin)
    states = Counter(row['reference'] for row in report['observations'])
    assigned = len(report['observations']) * len(plan['raters'])
    counts = {'assigned': assigned, 'submitted': len(rows), 'missing': assigned - len(rows),
              'missing_sheets': len(allowed) - len(responses),
              'empty_sheets': sum(s['state'] == 'empty' for s in summaries),
              'abstained': sum(row['verdict'] == 'abstain' for row in rows),
              'disputed': states['disputed'], 'unreviewed': states['unreviewed'],
              'decided': states['pass'] + states['fail']}
    receipt = {'format_version': 'aau-rating-collection/1.0', 'plan_sha256': pin,
               'assignments_sha256': digest(files['assignments.json']), 'responses': summaries,
               'reference_manifest_sha256': digest(packet['manifest.json']),
               'counts': counts, 'exit_code': int(bool(states['disputed'] or states['unreviewed'])),
               'boundary': BOUNDARY}
    return receipt, files, responses, packet


def collect(prepared, returns, directory, *, plan_sha256):
    """Preserve missing slots, original responses and their exact native no-adjudication export."""
    directory = _new(directory, prepared, returns)
    receipt, files, responses, packet = _collect(prepared, returns, plan_sha256)
    directory.mkdir(parents=True, exist_ok=False)
    _write(directory / 'prepared', files)
    _write(directory / 'returns', responses)
    _write(directory / 'packet', packet)
    with (directory / 'receipt.json').open('xb') as stream:
        stream.write(rendered(receipt))
    return receipt


def verify(directory, *, plan_sha256, receipt_sha256):
    """Passively regenerate every member from the plan and returns, never executing supplied HTML."""
    directory = Path(directory)
    inventory = {'prepared', 'returns', 'packet', 'receipt.json'}
    if (directory.is_symlink() or not directory.is_dir()
            or any(p.name not in inventory for p in directory.iterdir())):
        raise ValueError('unexpected collection inventory')
    raw = read_input(directory / 'receipt.json', MAX_JSON_BYTES)
    if digest(raw) != receipt_sha256:
        raise ValueError('independent receipt pin mismatch')
    receipt, _, _, packet = _collect(directory / 'prepared', directory / 'returns', plan_sha256)
    if rendered(receipt) != raw or _directory(directory / 'packet', FILES) != packet:
        raise ValueError('collection does not recompute')
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau rating-sheet', description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    demo = commands.add_parser('demo', help='construct two example sheets, returns and a disputed reference panel')
    make = commands.add_parser('prepare', help='check the rubric and evidence against a reference plan and build sheets')
    make.add_argument('plan', type=Path)
    make.add_argument('sources', type=Path)
    check = commands.add_parser('verify-prepared', help='passively recompute every sheet before distribution')
    individual = commands.add_parser('verify-sheet', help='compare one unopened sheet to an independent file hash')
    individual.add_argument('sheet', type=Path)
    individual.add_argument('--sheet-sha256', required=True, help="trusted coordinator's exact worksheet file hash")
    combine = commands.add_parser('collect', help='bind original responses to assignments and build a reference packet')
    check.add_argument('prepared', type=Path)
    combine.add_argument('prepared', type=Path)
    combine.add_argument('returns', type=Path)
    replay = commands.add_parser('verify', help='recompute a complete collection against both independent pins')
    replay.add_argument('collection', type=Path)
    replay.add_argument('--receipt-sha256', required=True)
    for command in (make, check, combine, replay):
        command.add_argument('--plan-sha256', required=True, help='independently retained reference plan SHA-256')
    for command in (make, combine, demo):
        command.add_argument('--out', type=Path, required=True, help='new directory outside input folders')
    args = parser.parse_args(argv)
    try:
        if args.action == 'demo':
            from .rating_demo import create_demo
            create_demo(args.out)
            print('Synthetic panel created. See README.md for walkthrough and pins. No actual participants.')
            return 0
        if args.action == 'verify-sheet':
            verify_sheet(args.sheet, sheet_sha256=args.sheet_sha256)
            print('Sheet bytes match the supplied hash. This does not assess content safety or issuer identity.')
            return 0
        if args.action in ('prepare', 'verify-prepared'):
            if args.action == 'prepare':
                index = prepare(args.plan, args.sources, args.out, plan_sha256=args.plan_sha256)
            else:
                index = verify_prepared(args.prepared, plan_sha256=args.plan_sha256)
            print(f"{len(index['sheets'])} sheets. Distribute only each assigned form; it contains all evidence.")
            return 0
        if args.action == 'collect':
            result = collect(args.prepared, args.returns, args.out, plan_sha256=args.plan_sha256)
        else:
            result = verify(args.collection, plan_sha256=args.plan_sha256, receipt_sha256=args.receipt_sha256)
        counts = result['counts']
        print(f"{counts['submitted']}/{counts['assigned']} ratings submitted, {counts['abstained']} abstentions, "
              f"{counts['missing']} missing. References: {counts['disputed']} disputed, "
              f"{counts['unreviewed']} unreviewed. Not verified truth.")
        print('Receipt SHA-256 (retain separately):', digest(rendered(result)))
        return result['exit_code']
    except (ValueError, OSError, TypeError, KeyError, OverflowError, RecursionError):
        print('error: rating inputs, worksheet, response, destination or replay rejected.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
