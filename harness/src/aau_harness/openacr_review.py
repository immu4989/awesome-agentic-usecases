"""Review native OpenACR claims against a receiver census, never determine conformance."""

import argparse
from collections import Counter
from html import escape
from pathlib import Path
import sys

from .agent_bom import digest, rendered, MAX_JSON_BYTES
from .grader_review import _document, _object
from .inspect_pack import _capture
from .intake_review import _read_request, _sha
from .openacr_yaml import OpenACRDependencyError, VERSION, parse_yaml
from .report_html import STYLE, table


LEVELS = ('supports', 'partially-supports', 'does-not-support', 'not-applicable', 'not-evaluated')
BOUNDARY = (
    'Vendor declarations only, not verified accessibility, official OpenACR validation, an ACR/VPAT, '
    'Section 508 or WCAG conformance, qualified testing, procurement advice, certification or approval. '
    'This bounded intake was checked against GSA/OpenACR schema 0.1.0 and upstream synthetic examples, '
    'not every editor/version or YAML feature. Required coverage comes from the independently reviewed '
    'receiver plan, not merely the supplied rows. A supports label and nonempty remarks are assertions, '
    'not supporting test evidence. Not-applicable is not a pass. Disabled chapters, missing components, '
    'duplicate declarations, unknown levels and not-evaluated results stay unresolved. No scores, '
    'rankings, severity, age limits, test equivalence or authentic authorship are inferred. Product '
    'identity, method descriptions, dates and qualifications are unauthenticated. Supplied catalogs '
    'are interpreted data, not fetched or executed; their exact bytes must match the receiver pin. '
    'Catalog membership is not legal applicability or a complete approved test methodology. '
    'No Markdown, HTML, URL, image, script, model or subprocess from a report is executed. '
    'Original source and catalog are fully retained and may contain sensitive contact details, '
    'internal URLs and notes; projection is not anonymization or permission to share. YAML parsing '
    'uses separately installed PyYAML 6.0.4 with bounded input and no tags/anchors/aliases/merge keys, '
    'duplicate keys, directives or multiple documents. This is not a general hostile-code sandbox '
    'or full YAML 1.2 implementation. Parser version metadata is not parser authenticity or a '
    'third-party source audit; use a trusted approved installation. No downloads/uploads occur. '
    'Retain the receiving plan pin independently, not only inside the delivery. Capture is bounded, '
    'not atomic. Exit 0 means no unresolved or negative declarations under this limited plan, '
    'not conformance; exit 1 retains findings; exit 2 rejects input, replay or unavailable dependencies.'
)


def _text(value, maximum=300):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= maximum


def _array(value, maximum):
    if not isinstance(value, list) or len(value) > maximum:
        raise ValueError('openacr_array_invalid')
    return value


def _key(row):
    return tuple(row[k] for k in ('chapter_id', 'criterion_id', 'component_id'))


def validate_plan(raw, pin):
    if not isinstance(raw, bytes) or not _sha(pin) or digest(raw) != pin:
        raise ValueError('openacr_plan_pin_mismatch')
    plan = _document(raw)
    _object(plan, ('plan_version', 'product_name', 'product_version', 'catalog_id', 'catalog_sha256', 'required'))
    if (plan['plan_version'] != 'aau-openacr-plan/1.0'
            or any(not _text(plan[k]) for k in ('product_name', 'product_version', 'catalog_id'))
            or not _sha(plan['catalog_sha256']) or not _array(plan['required'], 500)):
        raise ValueError('openacr_plan_invalid')
    seen = set()
    for row in plan['required']:
        _object(row, ('chapter_id', 'criterion_id', 'component_id', 'allow_not_applicable'))
        if (any(not _text(row[k]) for k in ('chapter_id', 'criterion_id', 'component_id'))
                or type(row['allow_not_applicable']) is not bool or _key(row) in seen):
            raise ValueError('openacr_required_slot_invalid')
        seen.add(_key(row))
    return plan


def _catalog(raw, plan):
    if not isinstance(raw, bytes) or digest(raw) != plan['catalog_sha256']:
        raise ValueError('openacr_catalog_pin_mismatch')
    value = parse_yaml(raw)
    components, terms, chapters, slots = set(), set(), set(), set()
    for name, seen in (('components', components), ('terms', terms)):
        for row in _array(value.get(name), 100):
            if not isinstance(row, dict) or not _text(row.get('id')) or row['id'] in seen:
                raise ValueError('openacr_catalog_identity_invalid')
            seen.add(row['id'])
    if not set(LEVELS) <= terms:
        raise ValueError('openacr_catalog_standard_levels_missing')
    for chapter in _array(value.get('chapters'), 30):
        if not isinstance(chapter, dict) or not _text(chapter.get('id')) or chapter['id'] in chapters:
            raise ValueError('openacr_catalog_chapter_invalid')
        chapters.add(chapter['id'])
        criteria = set()
        for criterion in _array(chapter.get('criteria'), 500):
            if not isinstance(criterion, dict) or not _text(criterion.get('id')) or criterion['id'] in criteria:
                raise ValueError('openacr_catalog_criterion_invalid')
            criteria.add(criterion['id'])
            selected = _array(criterion.get('components'), 100)
            if (any(not isinstance(c, str) or c not in components for c in selected)
                    or len(set(selected)) != len(selected)):
                raise ValueError('openacr_catalog_components_invalid')
            slots.update((chapter['id'], criterion['id'], c) for c in selected)
            if len(slots) > 5000:
                raise ValueError('openacr_catalog_census_exceeds_limit')
    if any(_key(row) not in slots for row in plan['required']):
        raise ValueError('openacr_requested_slot_not_in_catalog')
    return slots, chapters


def review(plan_raw, source_raw, catalog_raw, *, plan_sha256):
    plan = validate_plan(plan_raw, plan_sha256)
    slots, catalog_chapters = _catalog(catalog_raw, plan)
    source = parse_yaml(source_raw)
    if (not _text(source.get('title'), 2000) or not isinstance(source.get('product'), dict)
            or not isinstance(source.get('author'), dict)):
        raise ValueError('openacr_source_header_invalid')
    chapters = source.get('chapters', {})
    if not isinstance(chapters, dict) or len(chapters) > 30:
        raise ValueError('openacr_source_chapters_invalid')
    findings, rows, chapter_rows = [], [], []

    def flag(code, row=None):
        findings.append({'code': code, 'source_row': row})

    for field, expected in (('name', plan['product_name']), ('version', plan['product_version'])):
        if source['product'].get(field) != expected:
            flag('product_' + field + '_missing_or_mismatched')
    # A catalog can be selected externally by native tooling. Absence is not a forged mismatch.
    declaration = source.get('catalog')
    if declaration is not None and declaration != plan['catalog_id']:
        flag('declared_catalog_mismatch')
    if not _text(source.get('evaluation_methods_used'), MAX_JSON_BYTES):
        flag('evaluation_methods_not_described')
    required = {_key(row): row for row in plan['required']}
    groups = {}
    for chapter_id, chapter in chapters.items():
        if (not _text(chapter_id) or not isinstance(chapter, dict)
                or type(chapter.get('disabled', False)) is not bool):
            raise ValueError('openacr_source_chapter_invalid')
        disabled = chapter.get('disabled', False)
        chapter_rows.append({'chapter_id': chapter_id, 'disabled': disabled, 'in_catalog': chapter_id in catalog_chapters})
        if chapter_id not in catalog_chapters:
            flag('unrecognized_chapter')
        for criterion in _array(chapter.get('criteria', []), 500):
            if not isinstance(criterion, dict) or not _text(criterion.get('num')):
                raise ValueError('openacr_source_criterion_invalid')
            components = _array(criterion.get('components', []), 100)
            if not components:
                flag('criterion_has_no_components')
            for component in components:
                if not isinstance(component, dict) or not _text(component.get('name')):
                    raise ValueError('openacr_source_component_invalid')
                adherence = component.get('adherence', {})
                if not isinstance(adherence, dict):
                    raise ValueError('openacr_source_adherence_invalid')
                key = (chapter_id, criterion['num'], component['name'])
                native = adherence.get('level')
                level = native if isinstance(native, str) and native in LEVELS else 'unknown'
                notes_present = _text(adherence.get('notes'), MAX_JSON_BYTES)
                index = len(rows)
                rows.append({'source_row': index, 'chapter_id': key[0], 'criterion_id': key[1], 'component_id': key[2],
                             'disabled': disabled, 'in_catalog': key in slots, 'required': key in required,
                             'declared_level': native, 'interpreted_level': level, 'remarks_present': notes_present})
                groups.setdefault(key, []).append(index)
                if len(rows) > 2000:
                    raise ValueError('openacr_source_rows_exceed_limit')
                if key not in slots:
                    flag('unrecognized_criterion_component', index)
                if disabled:
                    flag('claim_in_disabled_chapter', index)
                if level in ('unknown', 'not-evaluated', 'partially-supports', 'does-not-support'):
                    flag('unresolved_or_negative_declaration', index)
                if not notes_present:
                    flag('remarks_missing_or_invalid', index)
                if level == 'not-applicable' and (key not in required or not required[key]['allow_not_applicable']):
                    flag('applicability_not_permitted_by_plan', index)
    coverage = []
    for key, indexes in groups.items():
        if len(indexes) > 1:
            for index in indexes:
                flag('duplicate_slot_declaration', index)
    for key in required:
        indexes = groups.get(key, [])
        disabled = chapters.get(key[0], {}).get('disabled', False)
        status = 'duplicate' if len(indexes) > 1 else 'disabled' if disabled else 'missing' if not indexes else 'present'
        if status != 'present':
            flag('required_slot_' + status)
        coverage.append({'chapter_id': key[0], 'criterion_id': key[1], 'component_id': key[2],
                         'status': status, 'source_rows': indexes})
    counts = Counter(row['interpreted_level'] for row in rows)
    return {'report_version': 'aau-openacr-review/1.0', 'plan_sha256': plan_sha256,
            'source_sha256': digest(source_raw), 'catalog_sha256': digest(catalog_raw),
            'catalog_association': 'externally_selected' if declaration is None else 'declared_matching' if declaration == plan['catalog_id'] else 'declared_mismatch',
            'parser': {'name': 'PyYAML', 'version': VERSION, 'profile': 'aau-bounded-openacr-yaml/1.0'},
            'conformance_decision': 'not_assessed', 'exit_code': int(bool(findings)),
            'declaration_counts': {level: counts[level] for level in (*LEVELS, 'unknown')},
            'chapters': chapter_rows, 'coverage': coverage, 'records': rows, 'findings': findings,
            'implementation_sha256': {n: digest(Path(__file__).with_name(n).read_bytes()) for n in (
                'openacr_review.py', 'openacr_yaml.py', 'agent_bom.py', 'grader_review.py', 'inspect_pack.py',
                'intake_review.py', 'report_html.py', 'authority_html.py')}, 'boundary': BOUNDARY}


def render_review(report):
    body = table('Required criterion/component census', ['Chapter', 'Criterion', 'Component', 'Coverage'],
                 [(r['chapter_id'], r['criterion_id'], r['component_id'], r['status']) for r in report['coverage']])
    body += table('Every supplied component declaration', ['Row', 'Chapter / criterion / component', 'Disabled', 'Level', 'Remarks present'],
                  [(r['source_row'], ' / '.join(_key(r)), r['disabled'], r['interpreted_level'], r['remarks_present']) for r in report['records']])
    body += table('Diagnostic findings', ['Code', 'Source row'], [(f['code'], f['source_row']) for f in report['findings']])
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f'<title>OpenACR claim review</title><style>{STYLE}</style></head><body><main><h1>Claims are not test evidence</h1>'
            '<p class="notice">Conformance: not assessed. Supports is a vendor declaration, not proof of accessibility.</p>'
            f'<p>Required slots: {len(report["coverage"])}. Supplied component declarations: {len(report["records"])}. '
            f'Diagnostic findings: {len(report["findings"])}.</p><p>Tab to tables; arrow keys scroll and Tab leaves them.</p>'
            f'<details><summary>Scope and evidence-handling limits</summary><p>{escape(BOUNDARY)}</p></details>{body}'
            '<p>Keep the complete packet and matching trusted harness/parser. Original contact details and remarks remain '
            'in source.yaml; this projection does not anonymize them. No original links or markup are opened here.</p></main></body></html>')


def payloads(plan_raw, source_raw, catalog_raw, *, plan_sha256):
    report = review(plan_raw, source_raw, catalog_raw, plan_sha256=plan_sha256)
    files = {'plan.json': plan_raw, 'source.yaml': source_raw, 'catalog.yaml': catalog_raw,
             'report.json': rendered(report), 'review.html': render_review(report).encode()}
    files['manifest.json'] = rendered({'pack_version': 'aau-openacr-pack/1.0',
                                      'files_sha256': {n: digest(b) for n, b in sorted(files.items())}})
    if any(len(b) > MAX_JSON_BYTES for b in files.values()):
        raise ValueError('openacr_output_exceeds_limit')
    return report, files


def create_pack(plan_raw, source_raw, catalog_raw, directory, *, plan_sha256):
    if directory.exists() or directory.is_symlink():
        raise ValueError('openacr_output_already_exists')
    report, files = payloads(plan_raw, source_raw, catalog_raw, plan_sha256=plan_sha256)
    directory.mkdir(parents=True, exist_ok=False)
    for name, raw in files.items():
        with (directory / name).open('xb') as stream:
            stream.write(raw)
    return report


def verify_pack(directory, *, plan_sha256):
    files, dirs = _capture(directory)
    if dirs or not {'plan.json', 'source.yaml', 'catalog.yaml'} <= files.keys():
        raise ValueError('openacr_packet_inputs_missing')
    report, expected = payloads(files['plan.json'], files['source.yaml'], files['catalog.yaml'], plan_sha256=plan_sha256)
    if files != expected:
        raise ValueError('openacr_packet_does_not_recompute')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau openacr-review', description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('create')
    for name in ('plan', 'source', 'catalog'):
        create.add_argument(name, type=Path)
    create.add_argument('--out', type=Path, required=True)
    verify = commands.add_parser('verify')
    verify.add_argument('directory', type=Path)
    reconcile = commands.add_parser('reconcile', help='associate claims with SCRT records using an explicit receiving crosswalk')
    for name in ('plan', 'claims', 'tests'):
        reconcile.add_argument(name, type=Path)
    reconcile.add_argument('--out', type=Path, required=True)
    reconciliation_verify = commands.add_parser('verify-reconciliation')
    reconciliation_verify.add_argument('directory', type=Path)
    for command in (create, verify, reconcile, reconciliation_verify):
        command.add_argument('--plan-sha256', required=True)
    demo = commands.add_parser('demo')
    demo.add_argument('--out', type=Path, required=True)
    reconciliation_demo = commands.add_parser('reconciliation-demo')
    reconciliation_demo.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command in ('reconcile', 'verify-reconciliation', 'reconciliation-demo'):
            from .accessibility_claims import create_pack as create_association, verify_pack as verify_association
            if args.command == 'reconciliation-demo':
                from .accessibility_claims_demo import create_demo as association_demo
                association_demo(args.out)
                print('Created synthetic claim/test associations; no independent testing or official mapping.')
                return 0
            result = (create_association(_read_request(args.plan), args.claims, args.tests, args.out,
                                          plan_sha256=args.plan_sha256) if args.command == 'reconcile' else
                      verify_association(args.directory, plan_sha256=args.plan_sha256))
            print('Claim/test association: reviewer declared, not verified; conformance not assessed.')
            return result['exit_code']
        if args.command == 'demo':
            from .openacr_demo import create_demo
            create_demo(args.out)
            print('Created synthetic OpenACR declarations; no testing or conformance decision.')
            return 0
        report = (create_pack(_read_request(args.plan), _read_request(args.source), _read_request(args.catalog),
                              args.out, plan_sha256=args.plan_sha256) if args.command == 'create' else
                  verify_pack(args.directory, plan_sha256=args.plan_sha256))
        print(f'OpenACR intake: {len(report["findings"])} findings; conformance not assessed.')
        return report['exit_code']
    except OpenACRDependencyError:
        print('error: explicitly install the approved aau-harness[openacr] extra; no input assessment produced.', file=sys.stderr)
        return 2
    except (ValueError, OSError, TypeError, KeyError, OverflowError, RecursionError):
        print('error: openacr_input_or_replay_rejected; no verified review produced.', file=sys.stderr)
        return 2
