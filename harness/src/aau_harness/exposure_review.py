"""Compare declared validation cases with calibration and previous inventories, without reading labels."""

import argparse
from collections import defaultdict
from html import escape
from pathlib import Path
import re
import sys

from .agent_bom import AgentBomError, MAX_JSON_BYTES, digest, rendered
from .evidence_bag import _portable_names
from .grader_review import _document, _id, _object, validate_plan as grader_plan
from .inspect_pack import _capture
from .intake_review import _read_request, _sha
from .report_html import STYLE, table


USES = ('public', 'development', 'prior_evaluation')
BOUNDARY = (
    'Declared exposure only. Fingerprints and families come from the supplied plans, not examination '
    'of original material. A shared family is a review flag, not proof of duplicate meaning or '
    'model access. An uncovered item is not a clean holdout. No label, judgment, training data, '
    'chronology, identity, isolation, generalization, contamination or holdout independence is verified. '
    'No model, network request or supplied program is run. Keep historical inventories and grouping '
    'decisions under independent control; missing releases, invented families and omitted dependencies '
    'can hide reuse. Plans may expose sensitive identifiers and hashes. Neither an anonymous export, '
    'a sharing authorization nor an approval. Capture is bounded and not atomic.'
)


def _fail(reason):
    raise AgentBomError('exposure_' + reason)


def _controls(raw, pin):
    if not isinstance(raw, bytes) or not _sha(pin) or digest(raw) != pin:
        _fail('plan_pin_mismatch')
    plan = _document(raw)
    _object(plan, ('plan_version', 'current_plan_sha256', 'history', 'families'))
    if (plan['plan_version'] != 'aau-exposure-plan/1.0' or not _sha(plan['current_plan_sha256'])
            or not isinstance(plan['history'], list) or not 1 <= len(plan['history']) <= 8
            or not isinstance(plan['families'], list) or len(plan['families']) > 4500):
        _fail('invalid_plan')
    slots = []
    for item in plan['history']:
        _object(item, ('slot', 'use', 'plan_sha256'))
        slot = item['slot']
        if (not isinstance(slot, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,59}', slot)
                or item['use'] not in USES or not _sha(item['plan_sha256'])):
            _fail('invalid_history')
        # The same inventory can have multiple prior uses; slot names must still be unique.
        slots.append(slot + '.json')
    _portable_names(slots)
    families = {}
    for record in plan['families']:
        _object(record, ('evidence_sha256', 'family'))
        key = record['evidence_sha256']
        if not _sha(key) or not _id(record['family']) or key in families:
            _fail('invalid_or_duplicate_family_mapping')
        families[key] = record['family']
    return plan, set(slots), families


def _inventory(items):
    return [(i, row['evidence_sha256'], row['split']) for i, row in enumerate(items, 1)]


def _compare(plan, current, supplied, families):
    # Index every witness once. A family of 500 cases in eight releases must not expand
    # to two million repeated pair rows, or multiply the current validation denominator.
    calibration, historical = defaultdict(list), defaultdict(list)
    exact = defaultdict(list)
    observed = {key for _, key, _ in current}
    for position, key, split in current:
        if split == 'calibration' and key in families:
            calibration[families[key]].append(position)
    sources = []
    for number, declared in enumerate(plan['history'], 1):
        raw = supplied.get(declared['slot'] + '.json')
        items = [] if raw is None else _inventory(grader_plan(raw, declared['plan_sha256'])['items'])
        sources.append({'ordinal': number, 'use': declared['use'], 'status': 'missing' if raw is None else 'checked',
                        'items': len(items), 'unknown_families': sum(key not in families for _, key, _ in items)})
        for position, key, split in items:
            observed.add(key)
            witness = {'history': number, 'row': position, 'split': split}
            exact[key].append(witness)
            if key in families:
                historical[families[key]].append(witness)

    unknown = observed - families.keys()
    missing = sum(row['status'] == 'missing' for row in sources)
    clusters, groups, rows = {}, [], []
    for position, key, split in current:
        if split != 'validation':
            continue
        family = families.get(key)
        if family is not None and family not in clusters:
            clusters[family] = len(groups) + 1
            groups.append({'number': clusters[family], 'calibration_rows': calibration[family],
                           'history_rows': historical[family]})
        hits = exact.get(key, [])
        # The same fingerprint has one family; subtract its exact witnesses from that family's
        # inventory. Another fingerprint in the same history can still trigger both flags.
        relatives = len(historical.get(family, [])) - len(hits) if family is not None else None
        rows.append({'ordinal': position, 'group': clusters.get(family),
                     'exact_overlap': bool(hits), 'exact_matches': hits,
                     'family_overlap': bool(relatives), 'related_history_count': relatives,
                     'calibration_overlap': bool(calibration.get(family))})
    counts = {'validation': len(rows), 'calibration': len(current) - len(rows),
              **{name: sum(row[name] for row in rows) for name in ('exact_overlap', 'family_overlap', 'calibration_overlap')},
              'missing_history': missing, 'unknown_families': len(unknown),
              'unobserved_declarations': len(families.keys() - observed)}
    flags = [name for name in ('exact_overlap', 'family_overlap', 'calibration_overlap', 'missing_history',
                              'unknown_families', 'unobserved_declarations') if counts[name]]
    flags.extend('no_' + split + '_items' for split in ('validation', 'calibration') if not counts[split])
    return {'counts': counts, 'findings': flags, 'history': sources, 'validation': rows, 'groups': groups,
            'unknown_current_rows': [i for i, key, _ in current if key in unknown],
            'status': 'review_required' if flags else 'no_declared_overlap_found', 'exit_code': int(bool(flags))}


def render_review(report):
    counts = report['counts']
    result = 'Review required' if report['exit_code'] else 'No overlap found in the supplied declarations'
    # No source-provided identifiers, case content, history filenames or family labels in this projection.
    def witness_text(witnesses):
        return ', '.join(f"{row['history']}:{row['row']}" for row in witnesses) or 'None recorded'

    sections = [('validation', 'Validation inventory', table(
        'Every validation item; counts can overlap',
        ['Current row', 'Group', 'Exact history matches', 'Other related history rows', 'Related calibration rows'],
        [(row['ordinal'], row['group'], witness_text(row['exact_matches']), row['related_history_count'],
          len(report['groups'][row['group'] - 1]['calibration_rows']) if row['group'] else None)
         for row in report['validation']], missing_text='Unknown')),
        ('history', 'Expected history', table(
            'Earlier inventories in plan order', ['Inventory', 'Declared use', 'Status', 'Items', 'Unknown families'],
            [(row['ordinal'], row['use'], row['status'], row['items'] if row['status'] == 'checked' else None,
              row['unknown_families'] if row['status'] == 'checked' else None)
             for row in report['history']], missing_text='Unavailable')),
        ('groups', 'Shared case families', table(
            'One row per declared validation family, including any exact matches',
            ['Group', 'Current calibration rows', 'Earlier inventory:row'],
            [(row['number'], ', '.join(map(str, row['calibration_rows'])) or 'None recorded',
              witness_text(row['history_rows'])) for row in report['groups']])),
        ('flags', 'Review flags', table('Gaps and overlap signals', ['Number', 'Reason'],
                                        list(enumerate(report['findings'], 1))))]
    nav = ''.join(f'<a href="#{key}">{title}</a>' for key, title, _ in sections)
    body = ''.join(f'<section><h2 id="{key}" tabindex="-1">{title}</h2>{content}</section>'
                   for key, title, content in sections)
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f'<title>Validation exposure review</title><style>{STYLE}</style></head><body><main>'
            f'<h1>Validation exposure review</h1><p><strong>{result}.</strong> Independence and training contamination '
            'are not assessed.</p>'
            f'<p>Of {counts["validation"]} validation items, {counts["exact_overlap"]} repeat an earlier fingerprint, '
            f'{counts["family_overlap"]} have a different prior example in the same family, and '
            f'{counts["calibration_overlap"]} share a family with calibration. Do not add these counts.</p>'
            f'<p>Missing inventories: {counts["missing_history"]}. Distinct observed fingerprints without a family: '
            f'{counts["unknown_families"]}. All comparisons are limited to available declarations.</p>'
            '<p>Positions start at 1 in the original plans. For example, 2:4 means item 4 of history entry 2. '
            'Group numbers are local to this report. Missing family assignments are not distinct families.</p>'
            f'<nav class="report-nav" aria-label="Report sections">{nav}</nav>'
            f'<details><summary>Interpretation and privacy limits</summary><p>{escape(BOUNDARY)}</p></details>'
            f'{body}</main></body></html>')


def _payloads(raw, current_raw, supplied, pin):
    plan, slots, families = _controls(raw, pin)
    current = grader_plan(current_raw, plan['current_plan_sha256'])
    if not supplied.keys() <= slots:
        _fail('unplanned_history_member')
    summary = _compare(plan, _inventory(current['items']), supplied, families)
    report = {'report_version': 'aau-exposure-review/1.0', 'plan_sha256': pin, **summary,
              'holdout_independence': 'not_assessed', 'training_contamination': 'not_assessed',
              'human_review_required': True, 'boundary': BOUNDARY,
              'implementation_sha256': {n: digest(Path(__file__).with_name(n).read_bytes()) for n in (
                  'exposure_review.py', 'grader_review.py', 'inspect_pack.py', 'evidence_bag.py', 'agent_bom.py')}}
    files = {'plan.json': raw, 'current.json': current_raw, 'report.json': rendered(report),
             'review.html': render_review(report).encode(),
             **{'history/' + name: data for name, data in supplied.items()}}
    files['manifest.json'] = rendered({'pack_version': 'aau-exposure-pack/1.0', 'directories': ['history'],
                                      'files_sha256': {n: digest(b) for n, b in sorted(files.items())}})
    if any(len(data) > MAX_JSON_BYTES for data in files.values()):
        _fail('output_exceeds_limit')
    return report, files


def create_pack(plan_raw, current_raw, history_dir, directory, *, plan_sha256):
    if directory.exists() or directory.is_symlink():
        _fail('output_already_exists')
    if directory.resolve().is_relative_to(history_dir.resolve()):
        _fail('output_inside_history')
    _controls(plan_raw, plan_sha256)
    supplied, directories = _capture(history_dir)
    if directories:
        _fail('flat_history_required')
    report, files = _payloads(plan_raw, current_raw, supplied, plan_sha256)
    directory.mkdir(parents=True, exist_ok=False)
    (directory / 'history').mkdir()
    for name, content in files.items():
        with (directory / name).open('xb') as stream:
            stream.write(content)
    return report


def verify_pack(directory, *, plan_sha256):
    files, dirs = _capture(directory)
    if dirs != ['history'] or not {'plan.json', 'current.json'} <= files.keys():
        _fail('packet_inventory_invalid')
    history = {k.removeprefix('history/'): raw for k, raw in files.items() if k.startswith('history/')}
    report, expected = _payloads(files['plan.json'], files['current.json'], history, plan_sha256)
    if files != expected:
        _fail('packet_does_not_recompute')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau exposure-review', description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('create', help='compare the current grader plan with declared earlier use')
    create.add_argument('plan', type=Path)
    create.add_argument('current', type=Path)
    create.add_argument('history', type=Path)
    create.add_argument('--out', type=Path, required=True)
    verify = commands.add_parser('verify', help='recompute exposure and coverage using retained inputs')
    verify.add_argument('directory', type=Path)
    for command in (create, verify):
        command.add_argument('--plan-sha256', required=True, help='independent exposure-plan byte pin')
    demo = commands.add_parser('demo', help='create seven synthetic overlap and coverage contrasts')
    demo.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'demo':
            from .exposure_demo import create_demo
            create_demo(args.out)
            print('Created exposure examples. Read README.txt. No actual holdout or contamination assessed.')
            return 0
        if args.command == 'create':
            create_pack(_read_request(args.plan), _read_request(args.current), args.history,
                        args.out, plan_sha256=args.plan_sha256)
        report = verify_pack(args.out if args.command == 'create' else args.directory, plan_sha256=args.plan_sha256)
        print(f"{report['status']}: {report['counts']['validation']} validation items. "
              "Holdout independence and training contamination not assessed.")
        return report['exit_code']
    except (ValueError, OSError, TypeError, KeyError, RecursionError, OverflowError):
        print('error: exposure_review_rejected; no verified comparison produced.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
