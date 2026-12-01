"""Check original rubric/case bytes against a pinned grader plan without interpreting their content."""

import argparse
from pathlib import Path
import sys

from .agent_bom import AgentBomError, MAX_JSON_BYTES, digest, rendered
from .grader_review import validate_plan
from .inspect_pack import _capture
from .intake_review import _read_request


DERIVED = {'plan.json', 'report.json', 'README.txt', 'manifest.json'}
BOUNDARY = (
    'Exact material-byte binding only, not authentic transcripts, correct rubric, evidence of grader '
    'execution, valid judgments, reviewer expertise, independent testing, compliance, or approval. '
    'The independently pinned grader plan declares the rubric and case fingerprints. This tool '
    'checks supplied bytes against those declarations; it does not prove origin, completeness of '
    'real events, chronology, semantic equivalence, or whether any reviewer saw these materials. '
    'Reference labels and grader judgments require separate native audits. Files are opaque bytes, '
    'never parsed, opened in a viewer, executed, fetched, or sanitized. Original contents, including '
    'mismatching or executable content, are retained under hash-based .bin filenames. These names '
    'do not make content safe or anonymous. Keep outputs private unless disclosure is authorized. '
    'No network, subprocess, model, redaction, encryption, signatures, or automatic uploads occur. '
    'Capture is bounded, not an atomic snapshot. All expected materials must match for exit 0; '
    'a complete diagnostic with absent or mismatching materials exits 1; invalid inputs or failed '
    'replay exit 2. Verification reproduces findings, not necessarily successful material binding.'
)
GUIDE = '''Grader materials: original bytes, separate from judgments

Retain the complete packet and matching trusted harness. Independently retain the expected SHA-256
of plan.json; do not derive a production approval pin from a supplier-controlled delivery.
Replay: aau grader-materials verify DIRECTORY --plan-sha256 INDEPENDENTLY_RETAINED_PLAN_SHA256

Input filenames are the expected lowercase SHA-256 plus .bin, including the rubric. Every supplied
file must occupy a declared slot. Missing slots are reported, not filled; changed bytes are retained
and reported, not renamed, normalized, or repaired. No arbitrary filesystem path appears in the plan.
Both presence and the actual byte hash must match. New output only; no existing output is overwritten.
At most 60 distinct materials and 2 MB per file; no nested directories or symlinks are accepted.

An evidence index may require a grader-materials item with controls.plan_sha256 and bind its plan
role to grader-review/plan (or reference-review/grader-plan). A valid incomplete diagnostic cannot
fulfill that item: every declared material must match. Native false passes and other grader findings
remain separate. Material binding is not rubric validation, true labels, or deployment approval.

''' + BOUNDARY + '\n'


def _fail(code):
    raise AgentBomError('grader_materials_' + code)


def materials_payloads(plan_raw, supplied, *, plan_sha256):
    plan = validate_plan(plan_raw, plan_sha256)
    expected = {plan['rubric_sha256'], *(item['evidence_sha256'] for item in plan['items'])}
    if len(expected) > 60:
        _fail('requires_at_most_sixty_distinct_materials')
    names = {value + '.bin' for value in expected}
    if (not isinstance(supplied, dict) or not set(supplied) <= names
            or any(not isinstance(raw, bytes) or len(raw) > MAX_JSON_BYTES for raw in supplied.values())):
        _fail('unexpected_or_oversized_material')
    def checked(value):
        raw = supplied.get(value + '.bin')
        actual = None if raw is None else digest(raw)
        return {'expected_sha256': value, 'received_sha256': actual,
                'status': 'missing' if raw is None else 'matched' if actual == value else 'mismatched'}
    rubric = checked(plan['rubric_sha256'])
    items = [{'item_id': item['item_id'], 'split': item['split'], **checked(item['evidence_sha256'])}
             for item in plan['items']]
    unique = [checked(value) for value in sorted(expected)]
    counts = {status: sum(r['status'] == status for r in unique) for status in ('matched', 'missing', 'mismatched')}
    complete = counts['matched'] == len(expected)
    report = {'report_version': 'aau-grader-materials/1.0', 'plan_file_sha256': plan_sha256,
              'status': 'all_declared_materials_matched' if complete else 'declared_materials_not_fully_matched',
              'exit_code': 0 if complete else 1, 'decision_status': 'not_assessed',
              'distinct_material_count': len(expected), 'counts': counts, 'rubric': rubric, 'items': items,
              'implementation_sha256': {name: digest(Path(__file__).with_name(name).read_bytes()) for name in (
                  'grader_materials.py', 'grader_review.py', 'inspect_pack.py', 'agent_bom.py', 'intake_review.py')},
              'boundary': BOUNDARY}
    files = {'plan.json': plan_raw, 'report.json': rendered(report), 'README.txt': GUIDE.encode(), **supplied}
    files['manifest.json'] = rendered({'pack_version': 'aau-grader-materials-pack/1.0',
                                      'files_sha256': {name: digest(raw) for name, raw in sorted(files.items())}})
    if any(len(raw) > MAX_JSON_BYTES for raw in files.values()):
        _fail('output_exceeds_limit')
    return report, files


def create_materials_pack(plan_raw, source, directory, *, plan_sha256):
    if directory.exists() or directory.is_symlink():
        _fail('output_already_exists')
    validate_plan(plan_raw, plan_sha256)
    if directory.resolve().is_relative_to(source.resolve()):
        _fail('output_inside_source')
    supplied, dirs = _capture(source)
    if dirs:
        _fail('flat_source_required')
    report, files = materials_payloads(plan_raw, supplied, plan_sha256=plan_sha256)
    directory.mkdir(parents=True, exist_ok=False)
    for name, raw in files.items():
        with (directory / name).open('xb') as stream:
            stream.write(raw)
    return report


def verify_materials_pack(directory, *, plan_sha256):
    files, dirs = _capture(directory)
    if dirs or not DERIVED <= set(files):
        _fail('packet_inventory_invalid')
    report, expected = materials_payloads(files['plan.json'], {n: raw for n, raw in files.items() if n not in DERIVED},
                                         plan_sha256=plan_sha256)
    if files != expected:
        _fail('packet_does_not_recompute')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau grader-materials', description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('create')
    create.add_argument('plan', type=Path)
    create.add_argument('source', type=Path)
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
            from .grader_materials_demo import create_demo
            create_demo(args.out)
            print('Created four synthetic material-to-grader handoffs. No actual transcripts collected.')
            return 0
        report = (create_materials_pack(_read_request(args.plan), args.source, args.out, plan_sha256=args.plan_sha256)
                  if args.command == 'create' else verify_materials_pack(args.directory, plan_sha256=args.plan_sha256))
        print(f'{report["status"]}: {report["counts"]}. Byte binding is not approval.')
        return report['exit_code']
    except (ValueError, OSError, TypeError, KeyError, RecursionError, OverflowError):
        print('error: grader_materials_input_or_replay_rejected; no verified diagnostic claimed.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
