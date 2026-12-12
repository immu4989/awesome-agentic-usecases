"""Replay fixed public AAU exports through native validation and bounded receiving review."""

import argparse
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess

from aau_harness.openvex_review import PROFILE, create_pack, verify_pack


ROOT = Path(__file__).resolve().parents[2]
BOUNDARY = (
    'Maintainer-run interoperability on fixed public synthetic exports, not independent reproduction, '
    'an authenticated supplier claim, a verified fix, government adoption, or deployment approval. '
    'Receiving subjects, author expectations and as-of controls are explicit test constants, not '
    'inferred from delivered JSON. The pins are constructed test controls, not real receiving authority. '
    'Native structural acceptance and receiver diagnostics both leave security, remediation and '
    'claim validation not assessed. No scanner findings are suppressed. No network or model is used '
    'by this runner; a separately prepared trusted native helper is required.'
)
FIX_SUBJECTS = {
    'fix-ai-generated-dependency-upgrade': ('pkg:pypi/example-parser@1.4.0', 'AAU-SYNTH-DEPENDENCY-001'),
    'fix-least-privilege-configuration': ('synthetic:agent-tool-policy/v1', 'AAU-SYNTH-AUTHZ-001'),
    'fix-essential-service-compensating-control': ('synthetic:legacy-operations-console/v3', 'AAU-SYNTH-LEGACY-001'),
    'fix-failed-regression': ('synthetic:legacy-operations-console/v3', 'AAU-SYNTH-LEGACY-001'),
    'accepted-unsupported-fixed-claim': ('synthetic:legacy-operations-console/v3', 'AAU-SYNTH-LEGACY-001'),
}
INCIDENT_SUBJECTS = (
    ('pkg:generic/agent-boundary-runtime@synthetic-0.2', 'AAU-AGENT-2026-0001'),
    ('pkg:generic/ai-generated-dependency-change@synthetic-before', 'AAU-AGENT-2026-0002'),
    ('pkg:generic/ai-generated-dependency-change@synthetic-after', 'AAU-AGENT-2026-0002'),
    ('pkg:generic/delegated-agent-control-plane@synthetic-0.1', 'AAU-AGENT-2026-0003'),
)
INCIDENT_CASES = ('incident-reference', 'incident-fixed-in-fixture', 'incident-mitigation-available',
                  'incident-under-investigation', 'incident-withdrawn')


def plan_for(name):
    if name in FIX_SUBJECTS:
        subjects = (FIX_SUBJECTS[name],)
        author = 'AAU maintainer reference implementation'
        document_id = None
    elif name in INCIDENT_CASES:
        subjects, author = INCIDENT_SUBJECTS, 'Awesome Agentic Use Cases'
        document_id = ('https://github.com/immu4989/awesome-agentic-usecases/incident-exchange/'
                       'aau-public-agent-incident-exchange-2026-01')
    else:
        raise ValueError('case has no independently enumerated test receiving plan')
    return {'plan_version': 'aau-openvex-review-plan/1.0', 'profile': PROFILE,
            'as_of': '2026-12-11T00:00:00Z', 'max_age_seconds': 365 * 86400,
            'expected_document_id': document_id, 'expected_author': author,
            'subjects': [{'product_id': product, 'vulnerability_name': vulnerability}
                         for product, vulnerability in subjects]}


def native_probe():
    spec = importlib.util.spec_from_file_location('aau_openvex_native_probe',
                                                ROOT / 'harness/tools/check_openvex_exports.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(validator, output):
    if output.exists() or output.is_symlink():
        raise ValueError('receiver probe output must be a new directory')
    probe = native_probe()
    # The existing probe verifies helper identity, records every native finding,
    # and generates actual exports before any receiving review is performed.
    if probe.run(validator, output / 'native') != 0:
        raise ValueError('native corpus expectations failed; inspect retained native results')
    validator = validator.resolve(strict=True)
    rows = []
    for name in (*FIX_SUBJECTS, *INCIDENT_CASES):
        raw = (output / 'native' / (name + '.openvex.json')).read_bytes()
        rows.append((name, plan_for(name), raw, 0, None))
    _, base_plan, base_raw, _, _ = rows[0]
    wrong_version = copy.deepcopy(base_plan)
    wrong_version['subjects'][0]['product_id'] = 'pkg:pypi/example-parser@1.4.1'
    rows.append(('receiver-wrong-product-version', wrong_version, base_raw, 1, 'requested_subject_missing'))
    stale_plan = copy.deepcopy(base_plan)
    stale_plan['max_age_seconds'] = 86400
    rows.append(('receiver-stale-assertion', stale_plan, base_raw, 1, 'statement_timestamp_stale'))
    wrong_author = copy.deepcopy(base_plan)
    wrong_author['expected_author'] = 'A different declared example publisher'
    rows.append(('receiver-wrong-declared-author', wrong_author, base_raw, 1, 'declared_author_mismatch'))
    conflicting = json.loads(base_raw)
    extra = copy.deepcopy(conflicting['statements'][0])
    extra['status'] = 'fixed'
    conflicting['statements'].append(extra)
    rows.append(('receiver-conflicting-claims', base_plan, probe._bytes(conflicting),
                 1, 'conflicting_subject_statuses'))
    environment = {'PATH': os.defpath, 'LANG': 'C.UTF-8', 'GOTOOLCHAIN': 'local',
                   'GOPROXY': 'off', 'GOSUMDB': 'off', 'GOENV': 'off'}
    observed = []
    for name, plan, source_raw, expected_exit, required_code in rows:
        completed = subprocess.run([str(validator)], input=source_raw, capture_output=True,
                                   env=environment, timeout=15)
        native = probe.check_result(completed.stdout, completed.returncode)
        plan_raw = probe._bytes(plan)
        pin = hashlib.sha256(plan_raw).hexdigest()
        folder = output / 'receivers' / name
        report = create_pack(plan_raw, source_raw, folder, plan_sha256=pin)
        replay = verify_pack(folder, plan_sha256=pin)
        codes = {row['code'] for row in report['findings']}
        expected = (native['errors'] == native['warnings'] == 0 and replay == report
                    and report['exit_code'] == expected_exit
                    and (required_code is None or required_code in codes)
                    and all(report[field] == 'not_assessed' for field in
                            ('security_decision', 'remediation_decision', 'claim_validation')))
        observed.append({'case': name, 'expected_receiver_exit': expected_exit,
                         'required_receiver_finding': required_code, 'expectation_met': expected,
                         'plan_sha256': pin, 'source_sha256': report['source_sha256'],
                         'native_result': native, 'receiver_report': report,
                         'semantic_note': ('Both tools accept the declaration structurally; neither '
                                           'establishes remediation.' if name == 'accepted-unsupported-fixed-claim'
                                           else None)})
    summary = {'report_version': 'aau-openvex-native-receiver-check/1.0', 'boundary': BOUNDARY,
               'case_count': len(observed), 'expectations_met': sum(row['expectation_met'] for row in observed),
               'cases': observed}
    with (output / 'receiver-check.json').open('xb') as stream:
        stream.write(probe._bytes(summary))
    print(f"OpenVEX native-to-receiver checks: {summary['expectations_met']}/{summary['case_count']} expectations met.")
    return int(summary['expectations_met'] != summary['case_count'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--validator', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    try:
        raise SystemExit(run(args.validator, args.out))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(2, f'OpenVEX native-to-receiver check failed: {error}\n')
