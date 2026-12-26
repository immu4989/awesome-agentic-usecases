"""Audit grader results by declared exposure without removing any validation items."""

import argparse
from collections import Counter
from html import escape
from pathlib import Path
import sys

from .agent_bom import AgentBomError, MAX_JSON_BYTES, canonical, digest, rendered
from .exposure_review import _payloads as exposure_payloads
from .grader_pack import grader_payloads
from .grader_review import _scope
from .inspect_pack import _capture
from .intake_review import _sha
from .report_html import STYLE, table


STRATA = {'all': 'All validation', 'known_overlap': 'Known overlap',
          'unknown': 'Unknown exposure', 'no_declared_overlap': 'No declared overlap'}
DIRECTORIES = ('exposure', 'exposure/history', 'grader')
BOUNDARY = (
    'Descriptive audit of declarations, not a new holdout or a recommendation to exclude cases. '
    'Absence of a declared match is not evidence of independence. Family definitions, history, '
    'chronology, identities, grading, labels and actual exposure are not authenticated. Freeze '
    'inventories and mapping rules before inspecting judgments. Agreement covers paired decisions '
    'only. Empty groups and unknowns are retained. Scopes overlap: do not pool them or average '
    'their ratios. Reference-resolution ranges are conditional, not confidence intervals. No '
    'population estimate, fairness, contamination, approval or release decision is established. '
    'No grader, model, external service or received code is run. Original records are retained; '
    'group names, judgments and identifiers may be sensitive. No anonymization or release clearance.'
)


def _fail(reason):
    raise AgentBomError('grader_exposure_' + reason)


def _replay(exposure, grader, exposure_pin, judgments_pin):
    if (not {'plan.json', 'current.json'} <= exposure.keys()
            or not {'plan.json', 'reference.json', 'judgments.json'} <= grader.keys()
            or exposure['current.json'] != grader['plan.json']
            or not _sha(judgments_pin) or digest(grader['judgments.json']) != judgments_pin):
        _fail('missing_or_mismatched_sources')
    history = {name.removeprefix('history/'): data for name, data in exposure.items()
               if name.startswith('history/')}
    review, expected = exposure_payloads(exposure['plan.json'], exposure['current.json'], history, exposure_pin)
    if exposure != expected:
        _fail('invalid_exposure_packet')
    # The independent exposure pin binds current.json, which in turn pins reference.json.
    # The separate judgment pin prevents substituting another internally valid grader run.
    audit, expected = grader_payloads(grader['plan.json'], grader['reference.json'], grader['judgments.json'],
                                     plan_sha256=digest(exposure['current.json']))
    if grader != expected:
        _fail('invalid_grader_packet')
    return review, audit


def _classify(review, items):
    # Membership depends on inventories only, never labels or judgment outcomes.
    unknown = set(review['unknown_current_rows'])
    gaps = []
    if not review['counts']['calibration']:
        gaps.append('no_calibration_items')
    if review['counts']['missing_history']:
        gaps.append('missing_history')
    if any(h['unknown_families'] for h in review['history']):
        gaps.append('unknown_history_family')
    if any(items[i - 1]['split'] == 'calibration' for i in unknown):
        gaps.append('unknown_calibration_family')
    rows = []
    for record in review['validation']:
        i = record['ordinal']
        hits = [key for key in ('exact_overlap', 'family_overlap', 'calibration_overlap') if record[key]]
        missing = i in unknown
        stratum = 'known_overlap' if hits else ('unknown' if gaps or missing else 'no_declared_overlap')
        rows.append({'ordinal': i, 'stratum': stratum, 'witnesses': hits, 'unknown_family': missing})
    return rows, gaps


def _stratify(audit, rows):
    plan, observed = audit['plan'], audit['observations']
    # Exposure ordinals refer to the original list. Native observations are sorted by
    # item ID and repeat once per criterion, so positional joins would be incorrect.
    assignments = {plan['items'][r['ordinal'] - 1]['item_id']: r['stratum'] for r in rows}
    groups = [{'group_id': 'overall', 'item_ids': list(assignments)}, *plan['groups']]
    strata = {'all': [s for s in audit['scopes'] if s['split'] == 'validation']}
    for name in ('known_overlap', 'unknown', 'no_declared_overlap'):
        selected = [{'group_id': group['group_id'],
                     'item_ids': [i for i in group['item_ids'] if assignments.get(i) == name]}
                    for group in groups]
        strata[name] = [_scope(observed, 'validation', criterion, group)
                        for criterion in sorted(plan['criteria']) for group in selected]
    return strata


def _ratio(value):
    return f"{value['numerator']} / {value['denominator']}" if value['denominator'] else 'Undefined (0 paired)'


def render_review(report):
    strata = report['strata']
    first = strata['all'][0]
    subset = strata['no_declared_overlap'][0]
    rows = report['rows']
    counts = Counter(row['stratum'] for row in rows)
    gaps = ', '.join(g.replace('_', ' ') for g in report['coverage_gaps']) or 'None recorded'
    cases = []
    for i, full in enumerate(strata['all']):
        for name, label in STRATA.items():
            s = strata[name][i]
            unresolved = sum(s['reference_resolution_sensitivity']['unresolved_references'].values())
            cases.append((f"{full['criterion']} / {full['group_id']}", label, s['planned_items'],
                          _ratio(s['agreement_on_paired_decisions']), s['false_passes'], s['false_failures'],
                          unresolved, s['planned_items'] - s['grader_decision_coverage']['numerator']))
    results = table('Every validation criterion and group, including empty intersections',
                    ['Criterion / group', 'Exposure', 'Planned', 'Agreed / paired', 'False passes', 'False failures',
                     'Unresolved labels', 'Missing or abstained'], cases)
    inventory = table('Validation items in the original plan, starting at row 1',
                      ['Plan row', 'Exposure', 'Recorded matches', 'Family missing'],
                      [(row['ordinal'], STRATA[row['stratum']],
                        ', '.join(h.replace('_', ' ') for h in row['witnesses']) or 'None recorded',
                        'Yes' if row['unknown_family'] else 'No') for row in rows])
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f'<title>Grader agreement by exposure</title><style>{STYLE}</style></head><body><main>'
            '<h1>Grader agreement by exposure</h1>'
            f'<p><strong>{len(rows)} validation items:</strong> {counts["known_overlap"]} with known overlap, '
            f'{counts["unknown"]} with unknown exposure and {counts["no_declared_overlap"]} with no declared overlap.</p>'
            f'<p>Overall agreement for <strong>{escape(first["criterion"])}</strong>: '
            f'{_ratio(first["agreement_on_paired_decisions"])} across all validation items with paired decisions; '
            f'{_ratio(subset["agreement_on_paired_decisions"])} in the no-declared-overlap subset. '
            'A higher fraction after excluding cases does not correct any errors.</p>'
            f'<p>Pairs needing grader review across calibration and validation: {report["grader_review_pairs"]}. '
            f'Exposure findings: {escape(", ".join(report["exposure_findings"]) or "None recorded")}.</p>'
            '<nav class="report-nav" aria-label="Report sections"><a href="#groups">Validation groups</a>'
            '<a href="#items">Item coverage</a></nav>'
            f'<details><summary>Interpretation and handling limits</summary><p>{escape(BOUNDARY)}</p></details>'
            '<section><h2 id="groups" tabindex="-1">Validation groups</h2>'
            '<p>Compare each full group to all three parts. Agreement uses only pass/fail pairs; a missing '
            'denominator is undefined. Unresolved labels and undecided judgments can occur together. '
            f'Groups may overlap. Do not pool them.</p>{results}</section>'
            '<section><h2 id="items" tabindex="-1">Item coverage</h2>'
            f'<p>Comparison gaps affecting every unmatched item: {escape(gaps)}. '
            'A recorded match takes priority over missing data. An unassigned validation family otherwise '
            f'leaves that item unknown. No declared overlap is not proof of independence.</p>{inventory}'
            '</section></main></body></html>')


def _payloads(exposure, grader, *, exposure_plan_sha256, judgments_sha256):
    review, audit = _replay(exposure, grader, exposure_plan_sha256, judgments_sha256)
    rows, gaps = _classify(review, audit['plan']['items'])
    needs_review = bool(audit['review_item_count'])
    code = int(bool(review['exit_code'] or needs_review))
    report = {'report_version': 'aau-grader-exposure/1.0',
              'exposure_plan_sha256': exposure_plan_sha256, 'judgments_sha256': judgments_sha256,
              'grader_plan_sha256': audit['plan_file_sha256'], 'exposure_exit_code': review['exit_code'],
              'exposure_findings': review['findings'], 'grader_review_required': needs_review,
              'grader_review_pairs': audit['review_item_count'], 'rows': rows, 'coverage_gaps': gaps,
              'strata': _stratify(audit, rows), 'exit_code': code,
              'status': 'review_required' if code else 'no_recorded_tripwires',
              'holdout_independence': 'not_assessed', 'training_contamination': 'not_assessed',
              'approval': 'not_assessed', 'human_review_required': True,
              'boundary': BOUNDARY, 'implementation_sha256': digest(Path(__file__).read_bytes())}
    files = {'report.json': canonical(report) + b'\n', 'review.html': render_review(report).encode()}
    for name, packet in (('exposure', exposure), ('grader', grader)):
        files.update({f'{name}/{path}': raw for path, raw in packet.items()})
    files['manifest.json'] = rendered({'pack_version': 'aau-grader-exposure-pack/1.0',
                                      'directories': list(DIRECTORIES),
                                      'files_sha256': {n: digest(b) for n, b in sorted(files.items())}})
    if any(len(data) > MAX_JSON_BYTES for data in files.values()):
        _fail('output_exceeds_limit')
    return report, files


def create_pack(exposure_dir, grader_dir, directory, *, exposure_plan_sha256, judgments_sha256):
    if directory.exists() or directory.is_symlink():
        _fail('output_already_exists')
    if any(source.resolve() in directory.resolve().parents for source in (exposure_dir, grader_dir)):
        _fail('output_inside_source')
    exposure, exp_dirs = _capture(exposure_dir)
    grader, grader_dirs = _capture(grader_dir)
    if exp_dirs != ['history'] or grader_dirs:
        _fail('invalid_native_layout')
    report, files = _payloads(exposure, grader, exposure_plan_sha256=exposure_plan_sha256,
                              judgments_sha256=judgments_sha256)
    directory.mkdir(parents=True, exist_ok=False)
    for folder in DIRECTORIES:
        (directory / folder).mkdir()
    for name, data in files.items():
        with (directory / name).open('xb') as stream:
            stream.write(data)
    return report


def verify_pack(directory, *, exposure_plan_sha256, judgments_sha256):
    files, dirs = _capture(directory)
    if set(dirs) != set(DIRECTORIES):
        _fail('invalid_packet_layout')

    def members(prefix):
        return {k.removeprefix(prefix): v for k, v in files.items() if k.startswith(prefix)}

    report, expected = _payloads(members('exposure/'), members('grader/'),
                                 exposure_plan_sha256=exposure_plan_sha256, judgments_sha256=judgments_sha256)
    if files != expected:
        _fail('packet_does_not_recompute')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau grader-exposure', description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('create', help='audit full and stratified grader results under one exact plan')
    create.add_argument('exposure', type=Path)
    create.add_argument('grader', type=Path)
    create.add_argument('--out', type=Path, required=True)
    verify = commands.add_parser('verify', help='replay both sources and every validation group')
    verify.add_argument('directory', type=Path)
    for command in (create, verify):
        command.add_argument('--exposure-plan-sha256', required=True, help='independent exposure plan pin')
        command.add_argument('--judgments-sha256', required=True, help='independent recorded judgment pin')
    demo = commands.add_parser('demo', help='create six synthetic exposure and grading contrasts')
    demo.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'demo':
            from .grader_exposure_demo import create_demo
            create_demo(args.out)
            print('Created six synthetic contrasts. Start with README.txt. No grader or model was run.')
            return 0
        pins = {'exposure_plan_sha256': args.exposure_plan_sha256, 'judgments_sha256': args.judgments_sha256}
        if args.command == 'create':
            create_pack(args.exposure, args.grader, args.out, **pins)
        report = verify_pack(args.out if args.command == 'create' else args.directory, **pins)
        counts = Counter(r['stratum'] for r in report['rows'])
        print(f"{report['status']}: {len(report['rows'])} validation items, {counts['known_overlap']} known overlap, "
              f"{counts['unknown']} unknown, {counts['no_declared_overlap']} no declared overlap. "
              f"Grader pairs needing review (all splits): {report['grader_review_pairs']}. Not proof of independence.")
        return report['exit_code']
    except (ValueError, OSError, TypeError, KeyError, RecursionError, OverflowError):
        print('error: grader_exposure_rejected; no verified stratification produced.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
