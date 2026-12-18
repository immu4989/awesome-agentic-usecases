"""Receive a signed artifact with a pinned local key and explicit SLSA provenance controls."""

import argparse
import base64
import binascii
from html import escape
import json
import math
import os
from pathlib import Path
import stat
import sys

from .agent_bom import AgentBomError, MAX_JSON_BYTES, canonical, digest, rendered
from .artifact_verifier import verify_bundle
from .intake_review import _sha
from .report_html import STYLE, table


PROFILE = 'cosign-keyful-slsa-v1/1.0'
STATEMENT_TYPE = 'https://in-toto.io/Statement/v1'
STATEMENT_TYPES = ('https://in-toto.io/Statement/v0.1', STATEMENT_TYPE)
PREDICATE_TYPE = 'https://slsa.dev/provenance/v1'
MAX_ARTIFACT_BYTES = 64 * 1024 * 1024
MAX_KEY_BYTES = 16 * 1024
FILES = {'plan.json', 'source.bundle.json', 'artifact.bin', 'public-key.pem',
         'statement.json', 'report.json', 'review.html', 'manifest.json'}
BOUNDARY = (
    'Offline verification of a received DSSE signature and artifact digest using an explicitly '
    'prepared, pinned Cosign executable and supplied local public key, followed by separate receiving '
    'controls. A valid signature authenticates possession of the corresponding signing key, not the '
    'supplier, builder, author, execution environment, truthful provenance, key custody or authorization. '
    'Builder ID, build type and external parameters remain signed declarations compared with the '
    'receiving plan; matching them does not prove a build occurred. The plan independently pins exact '
    'artifact and public-key bytes. Names, paths, filenames, versions and labels never substitute for '
    'artifact SHA-256. Only exact in-toto Statement/v0.1 and Statement/v1 type URIs with the SLSA v1 '
    'predicate are supported; this is not complete validation of either statement specification. '
    'The supported Sigstore bundle is exact v0.3 JSON with local-publicKey-only verification material '
    'and one DSSE signature; canonical padded base64 and the exact in-toto payload type are required. '
    'Certificate, transparency and timestamp material are rejected by this narrow profile, not judged '
    'invalid under the broader formats. A public-key hint is retained metadata, never a trust anchor. '
    'Exactly one subject occurrence is required by this bounded receiving profile; '
    'all extra, duplicate or conflicting subject occurrences remain visible and prevent a clean review. '
    'External parameters use exact structural JSON comparison, ignoring object-key order but preserving '
    'array order and JSON value types, including boolean versus integer. No parameter defaults, aliases, '
    'subset matching or inferred equivalence are applied. No signed claims are interpreted as verified '
    'when native signature/subject verification fails. statement.json always retains the exact decoded '
    'payload bytes and can therefore be unverified; its filename never establishes trust. '
    'This fixed keyful profile deliberately does not assess transparency-log inclusion, signing time, '
    'certificate identity, key revocation, provenance truth, security, SLSA level, compliance or approval. '
    'No online trust-root refresh, certificate discovery, URL fetch, model, installation or upload occurs. '
    'Only the explicitly supplied and independently prepared pinned verifier is executed; no executable '
    'or command is taken from a packet. Verification reruns that verifier and recomputes every byte, '
    'not just the manifest. Retain the same supported verifier identity for byte-exact replay. '
    'Exit 0 means the bounded cryptographic and receiving checks matched, not secure software or approval. '
    'Exit 1 retains mismatches or unestablished verification. Exit 2 rejects invalid controls, unsupported '
    'formats, unavailable verifier, resource limits or failed replay. Inputs are retained without '
    'sanitization or disclosure permission. Capture is bounded, not an atomic filesystem snapshot. '
    'Limits: artifact 64 MiB; public key 16 KiB; each other member 2 MB; JSON depth 40 and 50000 nodes.'
)


def _fail(code):
    raise AgentBomError('artifact_review_' + code)


def _text(value, maximum=2000):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= maximum


def _object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            _fail('duplicate_json_key')
        value[key] = item
    return value


def _constant(_value):
    _fail('nonfinite_json_number')


def _bounded(value):
    stack, nodes = [(value, 0)], 0
    while stack:
        item, depth = stack.pop()
        nodes += 1
        if depth > 40 or nodes > 50000:
            _fail('json_traversal_limit')
        if isinstance(item, dict):
            for key, child in item.items():
                if not isinstance(key, str):
                    _fail('json_key_invalid')
                key.encode('utf-8')
                stack.append((child, depth + 1))
        elif isinstance(item, list):
            stack.extend((child, depth + 1) for child in item)
        elif isinstance(item, str):
            item.encode('utf-8')
        elif type(item) is float:
            if not math.isfinite(item):
                _fail('nonfinite_json_number')
        elif item is not None and type(item) not in (int, bool):
            _fail('json_value_invalid')
    return value


def _document(raw):
    if not isinstance(raw, bytes) or not raw or len(raw) > MAX_JSON_BYTES:
        _fail('json_bytes_invalid_or_oversized')
    try:
        return _bounded(json.loads(raw.decode('utf-8'), object_pairs_hook=_object,
                                   parse_constant=_constant))
    except (UnicodeError, json.JSONDecodeError, RecursionError, OverflowError) as exc:
        raise AgentBomError('artifact_review_invalid_bounded_json') from exc


def validate_plan(raw, pin):
    if not isinstance(raw, bytes) or not _sha(pin) or digest(raw) != pin:
        _fail('plan_byte_pin_mismatch')
    plan = _document(raw)
    fields = {'plan_version', 'profile', 'artifact_sha256', 'public_key_sha256',
              'expected_builder_id', 'expected_build_type', 'expected_external_parameters'}
    if (not isinstance(plan, dict) or set(plan) != fields
            or plan['plan_version'] != 'aau-artifact-review-plan/1.0' or plan['profile'] != PROFILE
            or not _sha(plan['artifact_sha256']) or not _sha(plan['public_key_sha256'])
            or not _text(plan['expected_builder_id']) or not _text(plan['expected_build_type'])
            or not isinstance(plan['expected_external_parameters'], dict)):
        _fail('plan_contract_invalid')
    return plan


def _base64(value):
    if not isinstance(value, str) or not value:
        _fail('dsse_base64_invalid')
    try:
        raw = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise AgentBomError('artifact_review_dsse_base64_invalid') from exc
    if not raw or base64.b64encode(raw).decode('ascii') != value:
        _fail('dsse_base64_not_canonical')
    return raw


def statement_bytes(bundle_raw):
    """Decode only the captured envelope; this function performs no verification."""
    bundle = _document(bundle_raw)
    if (not isinstance(bundle, dict)
            or bundle.get('mediaType') != 'application/vnd.dev.sigstore.bundle.v0.3+json'
            or set(bundle) != {'mediaType', 'verificationMaterial', 'dsseEnvelope'}
            or not isinstance(bundle['verificationMaterial'], dict)):
        _fail('unsupported_bundle_envelope')
    material = bundle['verificationMaterial']
    if (set(material) != {'publicKey'} or not isinstance(material['publicKey'], dict)
            or set(material['publicKey']) != {'hint'} or not _text(material['publicKey']['hint'], 200)):
        _fail('unsupported_key_only_verification_material')
    envelope = bundle['dsseEnvelope']
    if (not isinstance(envelope, dict) or set(envelope) != {'payload', 'payloadType', 'signatures'}
            or envelope['payloadType'] != 'application/vnd.in-toto+json'
            or not isinstance(envelope['signatures'], list) or len(envelope['signatures']) != 1):
        _fail('unsupported_dsse_envelope')
    signature = envelope['signatures'][0]
    if (not isinstance(signature, dict) or not {'sig'} <= set(signature) <= {'sig', 'keyid'}
            or 'keyid' in signature and not isinstance(signature['keyid'], str)):
        _fail('unsupported_dsse_signature')
    _base64(signature['sig'])
    payload = _base64(envelope['payload'])
    _document(payload)
    return payload


def _inputs(artifact_raw, key_raw):
    if not isinstance(artifact_raw, bytes) or len(artifact_raw) > MAX_ARTIFACT_BYTES:
        _fail('artifact_bytes_invalid_or_oversized')
    if not isinstance(key_raw, bytes) or not 0 < len(key_raw) <= MAX_KEY_BYTES:
        _fail('public_key_bytes_invalid_or_oversized')


def review(plan_raw, bundle_raw, artifact_raw, key_raw, *, plan_sha256, cosign_path):
    plan = validate_plan(plan_raw, plan_sha256)
    _inputs(artifact_raw, key_raw)
    payload = statement_bytes(bundle_raw)
    artifact_hash, key_hash = digest(artifact_raw), digest(key_raw)
    native = verify_bundle(bundle_raw, key_raw, artifact_hash, Path(cosign_path))
    _document(rendered(native))
    verified = native.get('status') == 'signature_and_subject_verified'
    if (native.get('status') not in ('signature_and_subject_verified', 'verification_not_established')
            or type(native.get('exit_code')) is not int or native['exit_code'] != int(not verified)):
        _fail('native_verifier_result_invalid')
    findings = []

    def flag(code, path=None):
        findings.append({'code': code, 'path': path})

    checks = {'artifact_bytes_pin': 'matched' if artifact_hash == plan['artifact_sha256'] else 'mismatched',
              'public_key_pin': 'matched' if key_hash == plan['public_key_sha256'] else 'mismatched',
              'statement_type': 'not_assessed', 'predicate_type': 'not_assessed',
              'unique_subject': 'not_assessed', 'builder_id': 'not_assessed',
              'build_type': 'not_assessed', 'external_parameters': 'not_assessed'}
    for key in ('artifact_bytes_pin', 'public_key_pin'):
        if checks[key] == 'mismatched':
            flag(key + '_mismatch')
    subjects = []
    actual_statement_type = None
    claims = {'builder_id': None, 'build_type': None, 'external_parameters': None}
    if not verified:
        flag('native_signature_and_subject_verification_not_established')
    else:
        statement = _document(payload)
        if not isinstance(statement, dict):
            flag('signed_statement_not_an_object')
            statement = {}
        actual_statement_type = statement.get('_type')
        for key, field, expected in (('statement_type', '_type', STATEMENT_TYPES),
                                     ('predicate_type', 'predicateType', (PREDICATE_TYPE,))):
            checks[key] = 'matched' if statement.get(field) in expected else 'mismatched'
            if checks[key] == 'mismatched':
                flag(key + '_mismatch', '/' + field)
        raw_subjects = statement.get('subject')
        if not isinstance(raw_subjects, list) or len(raw_subjects) > 1000:
            if isinstance(raw_subjects, list):
                _fail('subject_occurrence_limit')
            flag('signed_subject_array_unavailable', '/subject')
            raw_subjects = []
        matches = []
        for index, subject in enumerate(raw_subjects):
            row = subject if isinstance(subject, dict) else {}
            hashes = row.get('digest') if isinstance(row.get('digest'), dict) else {}
            supplied = hashes.get('sha256')
            matches_artifact = _sha(supplied) and supplied == artifact_hash
            subjects.append({'index': index, 'path': f'/subject/{index}',
                             'name': row.get('name') if _text(row.get('name')) else None,
                             'sha256': supplied if _sha(supplied) else None,
                             'matches_received_artifact': matches_artifact,
                             'matches_requested_artifact': _sha(supplied) and supplied == plan['artifact_sha256'],
                             'record_sha256': digest(subject),
                             'digest_algorithms': sorted(hashes)})
            if matches_artifact:
                matches.append(index)
            if (not isinstance(subject, dict) or 'name' in row and not _text(row['name'])
                    or not _sha(supplied)):
                flag('signed_subject_invalid_or_sha256_unavailable', f'/subject/{index}')
        unique = len(raw_subjects) == 1 and len(matches) == 1 and not any(
            f['code'] == 'signed_subject_invalid_or_sha256_unavailable' for f in findings)
        checks['unique_subject'] = 'matched' if unique else 'mismatched'
        if not unique:
            flag('unique_exact_artifact_subject_not_established', '/subject')
        if len(raw_subjects) > 1:
            flag('additional_subject_occurrences_require_review', '/subject')
        if len(matches) > 1:
            flag('duplicate_matching_subjects_are_ambiguous', '/subject')
        predicate = statement.get('predicate')
        predicate = predicate if isinstance(predicate, dict) else {}
        definition, details = predicate.get('buildDefinition'), predicate.get('runDetails')
        definition = definition if isinstance(definition, dict) else {}
        details = details if isinstance(details, dict) else {}
        builder = details.get('builder')
        builder = builder if isinstance(builder, dict) else {}
        claims['builder_id'] = builder.get('id')
        claims['build_type'] = definition.get('buildType')
        claims['external_parameters'] = definition.get('externalParameters')
        controls = [('builder_id', 'expected_builder_id', '/predicate/runDetails/builder/id'),
                    ('build_type', 'expected_build_type', '/predicate/buildDefinition/buildType'),
                    ('external_parameters', 'expected_external_parameters', '/predicate/buildDefinition/externalParameters')]
        for key, control, path in controls:
            checks[key] = 'matched' if canonical(claims[key]) == canonical(plan[control]) else 'mismatched'
            if checks[key] == 'mismatched':
                flag(key + '_mismatch_or_unavailable', path)
    return {'report_version': 'aau-artifact-review/1.0', 'profile': PROFILE,
            'status': 'receiving_checks_matched' if not findings else 'receiving_checks_not_met',
            'exit_code': int(bool(findings)), 'plan_sha256': plan_sha256,
            'bundle_sha256': digest(bundle_raw), 'artifact_sha256': artifact_hash,
            'public_key_sha256': key_hash, 'statement_sha256': digest(payload),
            'native_verification': native,
            'statement_evidence': 'signature_and_subject_verified_under_supplied_key' if verified else 'unverified_payload',
            'checks': checks, 'statement_type': actual_statement_type,
            'signed_declarations': claims, 'subjects': subjects, 'findings': findings,
            'security_decision': 'not_assessed', 'author_identity': 'not_assessed',
            'builder_identity': 'not_assessed', 'provenance_truth': 'not_assessed',
            'slsa_level': 'not_assessed', 'compliance': 'not_assessed', 'approval': 'not_assessed',
            'boundary': BOUNDARY}


def render_review(report):
    body = table('Cryptographic verification and independent receiving controls', ['Check', 'Outcome'],
                 [('Native signature and subject verification', report['native_verification']['status']),
                  ('Statement evidence', report['statement_evidence']),
                  ('Delivered signed statement type', report['statement_type']), *report['checks'].items()])
    body += table('Every interpreted signed subject occurrence; names are not artifact identity',
                  ['Occurrence', 'Declared name', 'Declared SHA-256', 'Matches received bytes', 'Matches requested bytes'],
                  [(r['index'], r['name'], r['sha256'], r['matches_received_artifact'],
                    r['matches_requested_artifact']) for r in report['subjects']])
    body += table('Signed declarations; equality is not truth', ['Declaration', 'Supplied value'],
                  [(key, json.dumps(value, ensure_ascii=False, sort_keys=True))
                   for key, value in report['signed_declarations'].items()])
    body += table('Receiving findings', ['Code', 'Source path'],
                  [(f['code'], f['path']) for f in report['findings']])
    body += table('Captured input-byte fingerprints', ['Input', 'SHA-256'],
                  [(name, report[name + '_sha256']) for name in ('plan', 'bundle', 'artifact', 'public_key', 'statement')])
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f'<title>Signed artifact receiving review</title><style>{STYLE}</style></head><body><main>'
            '<h1>A valid signature is not a truthful build claim</h1>'
            '<p class="notice">Security, author identity, builder identity, provenance truth, SLSA level, '
            'compliance and approval: not assessed.</p>'
            f'<p>{escape(report["status"])}. Findings: {len(report["findings"])}.</p>'
            f'<details><summary>Verification and handling boundaries</summary><p>{escape(BOUNDARY)}</p></details>{body}'
            '<p>statement.json is the exact decoded payload, not necessarily verified evidence. '
            'Retain all eight files. Replay with the same prepared verifier: '
            'aau artifact-review verify DIRECTORY --cosign PREPARED_BINARY --plan-sha256 INDEPENDENT_PIN.</p>'
            '</main></body></html>')


def _limit(name):
    return MAX_ARTIFACT_BYTES if name == 'artifact.bin' else MAX_KEY_BYTES if name == 'public-key.pem' else MAX_JSON_BYTES


def payloads(plan_raw, bundle_raw, artifact_raw, key_raw, *, plan_sha256, cosign_path):
    report = review(plan_raw, bundle_raw, artifact_raw, key_raw,
                    plan_sha256=plan_sha256, cosign_path=cosign_path)
    files = {'plan.json': plan_raw, 'source.bundle.json': bundle_raw, 'artifact.bin': artifact_raw,
             'public-key.pem': key_raw, 'statement.json': statement_bytes(bundle_raw),
             'report.json': rendered(report), 'review.html': render_review(report).encode('utf-8')}
    files['manifest.json'] = rendered({'pack_version': 'aau-artifact-pack/1.0',
                                      'files_sha256': {name: digest(raw) for name, raw in sorted(files.items())}})
    if any(len(raw) > _limit(name) for name, raw in files.items()):
        _fail('output_exceeds_limit')
    return report, files


def create_pack(plan_raw, bundle_raw, artifact_raw, key_raw, directory, *, plan_sha256, cosign_path):
    directory = Path(directory)
    if directory.exists() or directory.is_symlink():
        _fail('output_already_exists')
    report, files = payloads(plan_raw, bundle_raw, artifact_raw, key_raw,
                            plan_sha256=plan_sha256, cosign_path=cosign_path)
    directory.mkdir(parents=True, exist_ok=False)
    for name, raw in files.items():
        with (directory / name).open('xb') as stream:
            stream.write(raw)
    return report


def read_input(path, maximum):
    """Bounded regular-file capture, with a separate artifact limit and no followed file links."""
    path = Path(path)
    if path.is_symlink():
        _fail('symbolic_link_input')
    fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0))
    with os.fdopen(fd, 'rb') as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > maximum:
            _fail('nonregular_or_oversized_input')
        raw = stream.read(maximum + 1)
        after = os.fstat(stream.fileno())
    if (len(raw) > maximum or len(raw) != before.st_size or
            (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) !=
            (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns)):
        _fail('input_changed_during_capture')
    return raw


def _capture_packet(directory):
    directory = Path(directory)
    if directory.is_symlink() or not directory.is_dir():
        _fail('packet_directory_invalid')
    if {path.name for path in directory.iterdir()} != FILES:
        _fail('packet_inventory_invalid')
    files = {name: read_input(directory / name, _limit(name)) for name in sorted(FILES)}
    if {path.name for path in directory.iterdir()} != FILES:
        _fail('packet_inventory_changed')
    return files


def verify_pack(directory, *, plan_sha256, cosign_path):
    files = _capture_packet(directory)
    report, expected = payloads(files['plan.json'], files['source.bundle.json'], files['artifact.bin'], files['public-key.pem'],
                                plan_sha256=plan_sha256, cosign_path=cosign_path)
    if files != expected or _capture_packet(directory) != files:
        _fail('packet_does_not_recompute')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau artifact-review', description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('create')
    for name in ('plan', 'bundle', 'artifact', 'public_key'):
        create.add_argument(name, type=Path)
    create.add_argument('--out', type=Path, required=True)
    verify = commands.add_parser('verify')
    verify.add_argument('directory', type=Path)
    demo = commands.add_parser('demo')
    demo.add_argument('--out', type=Path, required=True)
    for command in (create, verify, demo):
        command.add_argument('--cosign', type=Path, required=True)
    for command in (create, verify):
        command.add_argument('--plan-sha256', required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'demo':
            from .artifact_demo import create_demo
            create_demo(args.out, cosign_path=args.cosign)
            print('Created public synthetic signed-artifact contrasts; no supplier or build truth established.')
            return 0
        report = (create_pack(read_input(args.plan, MAX_JSON_BYTES), read_input(args.bundle, MAX_JSON_BYTES),
                              read_input(args.artifact, MAX_ARTIFACT_BYTES), read_input(args.public_key, MAX_KEY_BYTES),
                              args.out, plan_sha256=args.plan_sha256, cosign_path=args.cosign)
                  if args.command == 'create' else verify_pack(args.directory, plan_sha256=args.plan_sha256,
                                                               cosign_path=args.cosign))
        print(f'{report["status"]}; native verification: {report["native_verification"]["status"]}; approval not assessed.')
        return report['exit_code']
    except (ValueError, OSError, TypeError, KeyError, RecursionError, OverflowError):
        print('error: artifact_review_input_verifier_or_replay_rejected; no successful receiving review claimed.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
