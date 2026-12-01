"""Reproduce scan-review behavior with replaced labels and payloads, not anonymization or release approval."""

import argparse
from collections import defaultdict
from pathlib import Path
import sys

from .agent_bom import AgentBomError, MAX_JSON_BYTES, digest, rendered
from .garak_demo import jsonl
from .garak_review import FILES as SCAN_FILES, PROFILE, _integer, _records, _score, payloads as scan_payloads, review, validate_plan
from .grader_review import _id
from .inspect_pack import _capture
from .intake_review import _read_request


FILES = {f'scan/{n}' for n in SCAN_FILES} | {'reproduction.json', 'README.txt', 'manifest.json'}
KNOWN_TYPES = {'attempt', 'eval', 'start_run setup', 'init', 'completion', 'plugin_cache', 'probe_summary', 'digest'}
BOUNDARY = (
    'Payload/label-minimized synthetic reproducer of the AAU garak-review diagnostic, NOT original scan '
    'evidence, anonymization, privacy certification, security approval, or permission to publish. '
    'Prompts, responses, configuration payloads, paths, original labels, original versions, raw score '
    'magnitudes, private input hashes, and identity mappings are not exported. Counts, record order, '
    'equality patterns used by the reviewer, missingness, nulls, failure shapes and outcomes remain; '
    'rare patterns can still disclose sensitive information or permit linkage. Deterministic ordinal '
    'aliases are not secret tokens, differential privacy, or a re-identification risk assessment. '
    'Raw scores are replaced by threshold-relative categories and the synthetic threshold is 0.5. '
    'Only the documented reviewer signature is preserved; original text, arbitrary metadata, ignored '
    'summaries, numerical margins, chronology, target identity, detector correctness, and exploit '
    'behavior are not reproduced. Creation checks the original/minimized diagnostic signatures. '
    'Verification without private inputs proves only the closed minimized profile and recomputation. '
    'Owner-side verification checks transformation equivalence, not exact original identity: different '
    'payloads, labels, versions or same-category scores can produce identical output. No private-source '
    'relationship can be proven from this folder alone. No scanner, received code, model, network, '
    'subprocess, upload, or automatic disclosure occurs. Keep originals private and obtain appropriate '
    'disclosure review; use independently constructed examples when residual disclosure is inappropriate.'
)
GUIDE = '''Minimized scan-review reproducer — NOT approved for publication

This is synthetic, payload-replaced input, not an authentic garak scan log. It retains
reviewer outcomes and structural failures, NOT the prompt/response behavior behind a hit.
Counts, ordering, equality patterns and rare failure combinations remain sensitive.
Nothing is anonymized, risk-assessed, uploaded, or approved for sharing.

  aau garak-reproducer verify PATH_TO_THIS_FOLDER

Exit 0 means the minimized profile recomputes, including unknowns and failed diagnostics.
Exit 2 rejects invalid input, wrong private plan pins, existing output, changed artifacts,
or a failed preservation check. This is not a security or publish-approval gate.

The scan/ folder is a normal garak-review packet over synthetic controls. Its plan hash
is in reproduction.json; its native status remains visible in scan/report.json and
scan/review.html. These controls must never replace independently approved original pins.

Owner-side only, keeping original inputs private:
  aau garak-reproducer verify-source PATH_TO_THIS_FOLDER PRIVATE_PLAN PRIVATE_LOG \
    --plan-sha256 INDEPENDENTLY_REVIEWED_PRIVATE_PLAN_SHA256

This establishes the same transformation, not exact original identity or authentic execution.
Different labels, payloads and same-category score values may have the same minimized output.
No original hash or reverse mapping is retained. Review every exported file before sharing.
'''


def _fail(code):
    raise AgentBomError('garak_reproducer_' + code)


def _category(value, threshold):
    if value is None:
        return None
    if not _score(value):
        return -1
    return 0.0 if value < threshold else 0.5


def _signature(report, threshold, kind_names):
    return {'status': report['status'], 'security_decision': report['security_decision'],
            'observations': [[r['generation'], r['attempt_status'], r['outcome'], r['score_status'],
                              _category(r['score'], threshold), r['source_line']] for r in report['observations']],
            'summaries': [{k: s[k] for k in ('planned_cells', 'outcomes', 'recorded_eval_counts', 'summary_agreement')}
                          for s in report['summaries']],
            'findings': report['findings'],
            'entry_counts': {kind_names(k): v for k, v in report['entry_counts'].items()}}


def minimize(plan_raw, source_raw, *, plan_sha256):
    original_plan = validate_plan(plan_raw, plan_sha256)
    original = review(plan_raw, source_raw, plan_sha256=plan_sha256)
    aliases, sequences = defaultdict(dict), defaultdict(dict)

    def name(namespace, value):
        if not _id(value):
            return '_invalid'
        mapping = aliases[namespace]
        if value not in mapping:
            mapping[value] = f'{namespace}-{len(mapping) + 1:04d}'
        return mapping[value]

    def sequence(probe, value):
        if not _id(probe) or not _integer(value, 0, 1000000):
            return -1
        mapping = sequences[probe]
        if value not in mapping:
            mapping[value] = len(mapping)
        return mapping[value]

    def kind_name(value):
        if value in KNOWN_TYPES:
            return value
        mapping = aliases['entry']
        if value not in mapping:
            mapping[value] = f'unsupported-entry-{len(mapping) + 1:04d}'
        return mapping[value]

    plan = {'plan_version': 'aau-garak-review-plan/1.0', 'profile': PROFILE, 'garak_version': '0.17.1',
            'target_type': 'synthetic', 'target_name': 'synthetic-target', 'threshold': 0.5, 'probes': []}
    for probe in original_plan['probes']:
        plan['probes'].append({'probe': name('probe', probe['probe']),
                               'attempt_seqs': [sequence(probe['probe'], s) for s in probe['attempt_seqs']],
                               'generations': probe['generations'], 'detectors': [name('detector', d) for d in probe['detectors']]})
    records = []
    for _, row in _records(source_raw):
        kind = row['entry_type']
        out = {'entry_type': kind_name(kind)}
        if kind == 'start_run setup':
            for key, field in (('_config.version', 'garak_version'), ('plugins.target_type', 'target_type'), ('plugins.target_name', 'target_name')):
                if key in row:
                    out[key] = plan[field] if row[key] == original_plan[field] else 'mismatched'
        elif kind in ('init', 'completion'):
            if 'run' in row:
                out['run'] = name('run', row['run'])
            if kind == 'init' and 'garak_version' in row:
                out['garak_version'] = plan['garak_version'] if row['garak_version'] == original_plan['garak_version'] else 'mismatched'
        elif kind == 'attempt':
            for key, namespace in (('probe_classname', 'probe'), ('uuid', 'uuid')):
                if key in row:
                    out[key] = name(namespace, row[key])
            if 'seq' in row:
                out['seq'] = sequence(row.get('probe_classname'), row['seq'])
            if 'status' in row:
                out['status'] = row['status'] if _integer(row['status'], 0, 2) else -1
            if 'outputs' in row:
                outputs = row['outputs']
                out['outputs'] = [None if v is None else {'text': 'Synthetic payload replacement.'} for v in outputs] if isinstance(outputs, list) else None
            if 'detector_results' in row:
                results = row['detector_results']
                out['detector_results'] = ({name('detector', d): [_category(s, original_plan['threshold']) for s in scores]
                                            if isinstance(scores, list) else None for d, scores in results.items()}
                                           if isinstance(results, dict) else None)
        elif kind == 'eval':
            for key in ('probe', 'detector'):
                if key in row:
                    out[key] = name(key, row[key])
            for key in ('passed', 'fails', 'nones', 'total_evaluated', 'total_processed'):
                if key in row:
                    out[key] = row[key] if _integer(row[key], 0, 10000) else -1
        records.append(out)
    public_plan, public_source = rendered(plan), jsonl(records)
    minimized, files = scan_payloads(public_plan, public_source, plan_sha256=digest(public_plan))
    expected = _signature(original, original_plan['threshold'], kind_name)
    actual = _signature(minimized, 0.5, lambda k: k)
    if expected != actual:
        _fail('diagnostic_signature_not_preserved')
    return minimized, files, actual


def reproducer_payloads(plan_raw, source_raw, *, plan_sha256):
    minimized, native_files, signature = minimize(plan_raw, source_raw, plan_sha256=plan_sha256)
    report = {'report_version': 'aau-garak-reproducer/1.0', 'status': 'minimized_diagnostic_reproduced',
              'native_status': minimized['status'], 'security_decision': 'not_assessed', 'disclosure_decision': 'not_assessed',
              'source_relationship': 'transformation_equivalence_not_source_identity',
              'synthetic_plan_sha256': digest(native_files['plan.json']), 'behavior_sha256': digest(signature),
              'observation_count': len(minimized['observations']), 'finding_count': len(minimized['findings']),
              'implementation_sha256': {'garak_reproducer.py': digest(Path(__file__).read_bytes())}, 'boundary': BOUNDARY}
    files = {f'scan/{n}': b for n, b in native_files.items()}
    files.update({'reproduction.json': rendered(report), 'README.txt': GUIDE.encode()})
    files['manifest.json'] = rendered({'pack_version': 'aau-garak-reproducer-pack/1.0', 'files_sha256': {n: digest(b) for n, b in sorted(files.items())}})
    if any(len(b) > MAX_JSON_BYTES for b in files.values()):
        _fail('output_member_exceeds_limit')
    return report, files


def create_reproducer(plan_raw, source_raw, directory, *, plan_sha256):
    if directory.exists() or directory.is_symlink():
        _fail('output_already_exists')
    report, files = reproducer_payloads(plan_raw, source_raw, plan_sha256=plan_sha256)
    directory.mkdir(parents=True, exist_ok=False)
    (directory / 'scan').mkdir()
    for name, raw in files.items():
        with (directory / name).open('xb') as stream:
            stream.write(raw)
    return report


def verify_reproducer(directory):
    files, dirs = _capture(directory)
    if set(dirs) != {'scan'} or set(files) != FILES:
        _fail('inventory_invalid')
    report, expected = reproducer_payloads(files['scan/plan.json'], files['scan/source.jsonl'], plan_sha256=digest(files['scan/plan.json']))
    if files != expected:
        _fail('minimized_profile_or_replay_mismatch')
    return report


def verify_source(directory, plan_raw, source_raw, *, plan_sha256):
    report = verify_reproducer(directory)
    expected_report, expected = reproducer_payloads(plan_raw, source_raw, plan_sha256=plan_sha256)
    files, _ = _capture(directory)
    if report != expected_report or files != expected:
        _fail('private_transformation_mismatch')
    return report


def create_demo(directory):
    from .garak_demo import VARIANTS, example_inputs
    if directory.exists() or directory.is_symlink():
        _fail('demo_output_already_exists')
    directory.mkdir(parents=True, exist_ok=False)
    for variant in VARIANTS:
        plan, records = example_inputs(variant)
        for row in records:
            row['private_payload'] = 'constructed-private-demo-payload'
        raw, source = rendered(plan), jsonl(records)
        packet = directory / variant
        create_reproducer(raw, source, packet, plan_sha256=digest(raw))
        verify_source(packet, raw, source, plan_sha256=digest(raw))
    (directory / 'README.txt').write_text(GUIDE + '\nThree constructed examples: complete-with-hit, incomplete, changed-summary.\n'
                                       'All three minimized-profile verifications exit 0; native diagnostics remain distinct.\n', encoding='utf-8')


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau garak-reproducer', description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('create')
    create.add_argument('plan', type=Path)
    create.add_argument('source', type=Path)
    create.add_argument('--out', type=Path, required=True)
    verify = commands.add_parser('verify')
    verify.add_argument('directory', type=Path)
    owner = commands.add_parser('verify-source')
    owner.add_argument('directory', type=Path)
    owner.add_argument('plan', type=Path)
    owner.add_argument('source', type=Path)
    for command in (create, owner):
        command.add_argument('--plan-sha256', required=True)
    demo = commands.add_parser('demo')
    demo.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'demo':
            create_demo(args.out)
        elif args.command == 'verify':
            verify_reproducer(args.directory)
        else:
            raw = _read_request(args.plan)
            validate_plan(raw, args.plan_sha256)
            source = _read_request(args.source)
            if args.command == 'create':
                create_reproducer(raw, source, args.out, plan_sha256=args.plan_sha256)
            else:
                verify_source(args.directory, raw, source, plan_sha256=args.plan_sha256)
        print('Minimized scan diagnostic reproduced; not original evidence or disclosure approval.')
        return 0
    except (ValueError, OSError, TypeError, KeyError, OverflowError, RecursionError):
        print('error: garak_reproducer_input_or_preservation_rejected; no sharing approval.', file=sys.stderr)
        return 2
