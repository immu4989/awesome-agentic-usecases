"""Recognize and fully verify supported recorded-evidence packs without running pack-supplied code."""

import argparse
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
from typing import Callable, NamedTuple

from .agent_bom import AgentBomError, MAX_JSON_BYTES, digest, load_json, rendered, write_json
from .eval_pack import verify_pack
from .eval_csv import verify_csv_pack
from .eval_csv_review import verify_handoff as verify_csv_review
from .eval_retries import verify_retry_pack
from .eval_retry_review import verify_handoff as verify_retry_review
from .eval_otlp import verify_otlp_pack
from .eval_otlp_review import verify_handoff as verify_otlp_review
from .eval_service_traces import verify_service_trace_pack
from .eval_service_review import verify_handoff as verify_service_review
from .eval_failure_pack import verify_failure_bound_pack
from .service_challenge import verify_challenge
from .service_reproducer import verify_reproducer


def _verify_accessibility(directory, *, plan_sha256):
    # Lazy, fixed imports avoid cycles with the shared bounded-capture implementation.
    from .accessibility_review import verify_pack
    return verify_pack(directory, plan_sha256=plan_sha256)


def _verify_scrt(directory, *, plan_sha256):
    from .scrt_review import verify_pack
    return verify_pack(directory, plan_sha256=plan_sha256)


def _verify_scrt_retest(directory, *, plan_sha256):
    from .scrt_retest import verify_pack
    return verify_pack(directory, plan_sha256=plan_sha256)


def _verify_openacr(directory, *, plan_sha256):
    from .openacr_review import verify_pack
    return verify_pack(directory, plan_sha256=plan_sha256)


def _verify_claims(directory, *, plan_sha256):
    from .accessibility_claims import verify_pack
    return verify_pack(directory, plan_sha256=plan_sha256)


def _verify_sarif(directory, *, plan_sha256):
    from .sarif_review import verify_pack
    return verify_pack(directory, plan_sha256=plan_sha256)


def _verify_openvex(directory, *, plan_sha256):
    from .openvex_review import verify_pack
    return verify_pack(directory, plan_sha256=plan_sha256)


def _verify_sbom(directory, *, plan_sha256):
    from .sbom_review import verify_pack
    return verify_pack(directory, plan_sha256=plan_sha256)


def _verify_referral(directory, *, plan_sha256):
    from .referral_pack import verify_pack
    return verify_pack(directory, plan_sha256=plan_sha256)


def _verify_burden(directory, *, plan_sha256):
    from .burden_pack import verify_pack
    return verify_pack(directory, plan_sha256=plan_sha256)


def _verify_rehearsal(directory, *, plan_sha256):
    # Only replay retained files. Never call run_rehearsal, rerun_pack or a worker.
    from .exit_rehearsal import verify_pack
    return verify_pack(directory, plan_sha256=plan_sha256)


class Diagnostic(NamedTuple):
    pack: str
    verify: Callable[..., dict]
    outcome: str
    decisions: tuple[str, ...]
    source: str | None = None


# A supplier plan constrains scope but does not fix the original source bytes.
# The three other plans already bind the ledgers, events or rehearsal scenario.
DIAGNOSTICS = {
    'sarif-review': Diagnostic('aau-sarif-pack', _verify_sarif, 'supplier_diagnostic_not_approval',
                               ('security_decision',), 'source.sarif'),
    'openvex-review': Diagnostic('aau-openvex-pack', _verify_openvex, 'supplier_diagnostic_not_approval',
                                 ('security_decision', 'remediation_decision', 'claim_validation'), 'source.openvex.json'),
    'sbom-review': Diagnostic('aau-sbom-pack', _verify_sbom, 'supplier_diagnostic_not_approval',
                              ('security_decision', 'software_identity', 'inventory_completeness',
                               'signature_validation', 'minimum_elements_conformance'), 'source.cdx.json'),
    'referral-review': Diagnostic('aau-referral-pack', _verify_referral, 'referral_diagnostic_not_service',
                                  ('human_correctness', 'approval')),
    'burden-review': Diagnostic('aau-burden-pack', _verify_burden, 'burden_diagnostic_not_savings', ('approval',)),
    'exit-rehearsal': Diagnostic('aau-exit-pack', _verify_rehearsal, 'rehearsal_not_production_continuity',
                                 ('production_continuity', 'production_rto_rpo', 'approval')),
}


# Only trusted installed implementations appear here; no module/command is imported from a manifest.
PROFILES = {
    'evaluation-review': ('aau-evaluation-review-pack', ('1.0', '1.1', '2.0', '3.0'), verify_pack, 'review', 'evaluation-pack', 'review.html'),
    'csv-review': ('aau-csv-evaluation-handoff-pack', ('1.0', '1.1'), verify_csv_review, 'review', 'csv-review', 'review/review.html'),
    'retry-review': ('aau-retry-evaluation-handoff-pack', ('1.0', '1.1'), verify_retry_review, 'review', 'retry-review', 'review/review.html'),
    'otlp-review': ('aau-otlp-evaluation-handoff-pack', ('1.0', '1.1'), verify_otlp_review, 'review', 'otlp-review', 'review/review.html'),
    'service-review': ('aau-service-evaluation-handoff-pack', ('1.0', '1.1'), verify_service_review, 'review', 'service-review', 'review/review.html'),
    'csv-source': ('aau-csv-observation-pack', ('1.0',), verify_csv_pack, 'conversion', 'csv-eval', 'conversion.json'),
    'retry-source': ('aau-retry-accounting-pack', ('1.0',), verify_retry_pack, 'conversion', 'retry-eval', 'accounting.json'),
    'otlp-source': ('aau-otlp-retry-pack', ('1.0',), verify_otlp_pack, 'conversion', 'otlp-retries', 'projection.json'),
    'service-traces': ('aau-service-trace-pack', ('1.0',), verify_service_trace_pack, 'service', 'service-trace-eval', 'scoring.json'),
    'service-challenge': ('aau-service-obligation-challenge-pack', ('1.0',), verify_challenge, 'challenge', 'service-challenge', 'README.txt'),
    'service-reproducer': ('aau-label-minimized-service-pack', ('1.0',), verify_reproducer, 'minimized_service', 'service-reproducer', 'README.txt'),
    'failure-bounds': ('aau-failure-bound-pack', ('1.0',), verify_failure_bound_pack, 'diagnostic', 'failure-bound-pack', 'review.html'),
    'accessibility-review': ('aau-accessibility-pack', ('1.0',), _verify_accessibility, 'accessibility', 'accessibility-review', 'review.html'),
    'scrt-review': ('aau-scrt-pack', ('1.0',), _verify_scrt, 'accessibility', 'scrt-review', 'review.html'),
    'scrt-retest': ('aau-scrt-retest-pack', ('1.0',), _verify_scrt_retest, 'accessibility', 'scrt-retest', 'review.html'),
    'openacr-review': ('aau-openacr-pack', ('1.0',), _verify_openacr, 'accessibility', 'openacr-review', 'review.html'),
    'accessibility-claims': ('aau-accessibility-claims-pack', ('1.0',), _verify_claims, 'accessibility', 'openacr-review', 'review.html'),
    **{name: (route.pack, ('1.0',), route.verify, name, name, 'review.html') for name, route in DIAGNOSTICS.items()},
}
MAX_FILES = 64
MAX_DIRECTORIES = 16
MAX_TOTAL_BYTES = MAX_FILES * MAX_JSON_BYTES
BOUNDARY = (
    'Intake of a bounded local copy using an explicitly allowlisted installed verifier, not a generic manifest '
    'trust check. A recognized version is only a routing hint until full source-to-output recomputation succeeds. '
    'Integrity, supplied policy/budget outcomes, service obligations, and non-decision diagnostics remain distinct. '
    'A valid conversion or challenge is not a passed policy or a tested adapter. No fallback to a nested or weaker '
    'pack occurs after failure. The supplied path is the scope: inspecting a nested pack cannot establish its '
    'relationship to an omitted parent handoff. Require the expected profile and budget layer independently. '
    'The local copy is not an atomic capture of a concurrently changing source; hashes identify the inspected '
    'copied bytes, not later directory contents, signatures, approved requirements, source authenticity, scoring '
    'validity, population effectiveness, or deployment approval. No adapter, model, subprocess, pack-provided '
    'instruction, or network request is executed. HTML and raw sources are not opened automatically. '
    'Summary hashes and retained source patterns can disclose information; this is not sanitization or permission '
    'to share. First-party verifier code comes from the current installed harness, not from the pack. Use a '
    'matching trusted version, retain the complete pack, and independently review full findings and limitations.'
)
ACCESSIBILITY_BOUNDARY = (
    ' Accessibility routes require an independently retained receiving-plan SHA-256, never a pin inferred '
    'from supplied evidence. A matching pin does not authenticate approval. Native diagnostic exit 0/1 is '
    'preserved; conformance is not assessed, including when no review tripwire is found. Vendor declarations '
    'are not independent tests. Full findings remain in the native report. OpenACR and claim/test associations '
    'require the separately installed optional parser; this inspector never installs dependencies.'
)


class InspectionError(AgentBomError):
    """Closed reason codes only: do not expose untrusted labels or local paths."""


def _capture(directory):
    if directory.is_symlink() or not directory.is_dir():
        raise InspectionError('pack_directory_required')
    files, pending, directories, total = {}, [(directory, '', 0)], [], 0
    while pending:
        folder, prefix, depth = pending.pop()
        if folder.is_symlink() or not folder.is_dir():
            raise InspectionError('non_regular_member')
        with os.scandir(folder) as entries:
            for entry in entries:
                if not re.fullmatch(r'[A-Za-z0-9_.-]+', entry.name):
                    raise InspectionError('unsupported_member_name')
                path, name = Path(entry.path), prefix + entry.name
                info = path.lstat()
                if stat.S_ISDIR(info.st_mode):
                    directories.append(name)
                    if depth >= 3 or len(directories) >= MAX_DIRECTORIES:
                        raise InspectionError('pack_resource_limit')
                    pending.append((path, name + '/', depth + 1))
                elif stat.S_ISREG(info.st_mode):
                    if len(files) >= MAX_FILES or info.st_size > MAX_JSON_BYTES:
                        raise InspectionError('pack_resource_limit')
                    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
                    with os.fdopen(os.open(path, flags), 'rb') as stream:
                        opened = os.fstat(stream.fileno())
                        if not stat.S_ISREG(opened.st_mode) or (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino):
                            raise InspectionError('member_changed_during_capture')
                        payload = stream.read(MAX_JSON_BYTES + 1)
                    total += len(payload)
                    if len(payload) > MAX_JSON_BYTES or total > MAX_TOTAL_BYTES:
                        raise InspectionError('pack_resource_limit')
                    files[name] = payload
                else:
                    raise InspectionError('non_regular_member')
    return files, directories


def diagnostic_outcome(profile, native):
    """Keep native conclusions separate from successful delivery and replay."""
    route = DIAGNOSTICS[profile]
    statuses = (('rehearsal_checks_matched', 'rehearsal_checks_not_met') if profile == 'exit-rehearsal'
                else ('no_diagnostic_tripwires', 'review_required'))
    code = native.get('exit_code')
    if (type(code) is not int or code not in (0, 1) or native.get('status') != statuses[code]
            or native.get('report_version') != f'aau-{profile}/1.0'
            or any(native.get(field) != 'not_assessed' for field in route.decisions)):
        raise InspectionError('unexpected_verifier_outcome')
    return {'kind': route.outcome, 'status': native['status'], 'policy_status': None,
            'candidate_budget_status': None, 'service_status': None,
            **{field: native[field] for field in route.decisions}}, code


def _outcome(kind, native):
    policy = budget = service = None
    if kind in DIAGNOSTICS:
        return diagnostic_outcome(kind, native)
    if kind == 'accessibility':
        exit_code = native['exit_code']
        if type(exit_code) is not int or exit_code not in (0, 1) or native['conformance_decision'] != 'not_assessed':
            raise InspectionError('unexpected_verifier_outcome')
        return {'kind': 'accessibility_diagnostics_not_conformance',
                'status': 'review_required' if exit_code else 'no_diagnostic_tripwires',
                'conformance_decision': 'not_assessed', 'policy_status': None,
                'candidate_budget_status': None, 'service_status': None}, exit_code
    elif kind == 'review':
        status = native['status']
        policy = native.get('policy_status', status)
        budget = native.get('candidate_budget_status')
        outcome = 'supplied_policy_and_candidate_budget' if budget is not None else 'supplied_policy'
        allowed = {'constraints_met', 'constraints_not_met', 'constraints_not_verified'}
        if status not in allowed or policy not in allowed or (budget is not None and budget not in allowed):
            raise InspectionError('unexpected_verifier_outcome')
        exit_code = int(status != 'constraints_met')
    elif kind in ('service', 'minimized_service'):
        service = native['service_status'] if kind == 'minimized_service' else native['status']
        if service not in {'evidence_passed', 'evidence_failed'}:
            raise InspectionError('unexpected_verifier_outcome')
        outcome, status, exit_code = 'supplied_service_obligations', service, int(service != 'evidence_passed')
    elif kind == 'diagnostic':
        outcome, status, exit_code = 'diagnostic_not_a_gate', native['status'], 0
        if status not in {'population_inference_withheld', 'conditional_bounds_within_limits', 'conditional_bounds_exceed_limits'}:
            raise InspectionError('unexpected_verifier_outcome')
    else:
        outcome, status, exit_code = 'not_assessed', 'adapter_responses_not_supplied' if kind == 'challenge' else 'conversion_only', 0
    return {'kind': outcome, 'status': status, 'policy_status': policy, 'candidate_budget_status': budget,
            'service_status': service}, exit_code


def inspect_pack(directory: Path, *, expect=None, require_budget=False, plan_sha256=None, source_sha256=None):
    if expect is not None and expect not in PROFILES:
        raise InspectionError('unsupported_expected_profile')
    if type(require_budget) is not bool:
        raise InspectionError('invalid_budget_requirement')
    if plan_sha256 is not None and (not isinstance(plan_sha256, str) or re.fullmatch(r'[0-9a-f]{64}', plan_sha256) is None):
        raise InspectionError('invalid_receiving_plan_pin')
    if source_sha256 is not None and (not isinstance(source_sha256, str) or re.fullmatch(r'[0-9a-f]{64}', source_sha256) is None):
        raise InspectionError('invalid_source_pin')
    try:
        captured, directories = _capture(directory)
        if 'manifest.json' not in captured:
            raise InspectionError('root_manifest_required')
        with tempfile.TemporaryDirectory(prefix='aau-pack-inspection-') as temporary:
            snapshot = Path(temporary)
            for name in directories:
                (snapshot / name).mkdir(parents=True, exist_ok=True)
            for name, payload in captured.items():
                path = snapshot / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(payload)
            version = load_json(snapshot / 'manifest.json').get('pack_version')
            matches = [name for name, (base, versions, *_) in PROFILES.items() if version in {f'{base}/{v}' for v in versions}]
            if len(matches) != 1:
                raise InspectionError('unsupported_pack_version')
            profile = matches[0]
            if expect is not None and profile != expect:
                raise InspectionError('unexpected_pack_profile')
            _, _, verifier, kind, command, document = PROFILES[profile]
            if require_budget and kind != 'review':
                raise InspectionError('budget_layer_not_supported')
            route = DIAGNOSTICS.get(profile)
            pinned = kind == 'accessibility' or route is not None
            source = route.source if route else None
            if source_sha256 is not None and not source:
                raise InspectionError('source_pin_not_supported')
            if pinned and plan_sha256 is None:
                raise InspectionError('independent_receiving_plan_pin_required')
            if not pinned and plan_sha256 is not None:
                raise InspectionError('receiving_plan_pin_not_supported')
            if pinned and ('plan.json' not in captured or digest(captured['plan.json']) != plan_sha256):
                raise InspectionError('receiving_plan_pin_mismatch')
            if source:
                if source_sha256 is None:
                    raise InspectionError('independent_source_pin_required')
                if source not in captured or digest(captured[source]) != source_sha256:
                    raise InspectionError('source_pin_mismatch')
            # The route is provisional until this exact established verifier succeeds.
            try:
                if pinned:
                    native = verifier(snapshot, plan_sha256=plan_sha256)
                else:
                    native = verifier(snapshot, require_budget=require_budget) if kind == 'review' else verifier(snapshot)
            except (ValueError, OSError, KeyError, TypeError, RecursionError) as exc:
                raise InspectionError('full_verification_failed') from exc
            if route and (not isinstance(native, dict) or native.get('plan_sha256') != plan_sha256
                          or (source and native.get('source_sha256') != source_sha256)):
                raise InspectionError('unexpected_verifier_outcome')
            assessment, exit_code = _outcome(kind, native)
            if profile == 'scrt-retest':
                if (native.get('remediation_decision') != 'not_assessed' or native.get('plan_sha256') != plan_sha256
                        or native.get('status') != ('review_required' if exit_code else 'no_retest_gaps')):
                    raise InspectionError('unexpected_verifier_outcome')
                assessment['remediation_decision'] = 'not_assessed'
            subcommand = 'verify-reconciliation' if profile == 'accessibility-claims' else 'verify'
            argv = ['aau', command, subcommand, 'PATH_TO_PACK']
            if source:
                # The dedicated command alone would omit the independently required source pin.
                argv = ['aau', 'inspect-pack', 'PATH_TO_PACK', '--expect', profile]
            requirements = {'expected_profile': expect, 'require_budget': require_budget}
            if pinned:
                argv.extend(['--plan-sha256', plan_sha256])
                requirements['plan_sha256'] = plan_sha256
            if source:
                argv.extend(['--source-sha256', source_sha256])
                requirements['source_sha256'] = source_sha256
            if assessment['candidate_budget_status'] is not None:
                argv.append('--require-budget')
            inventory = {name: digest(raw) for name, raw in sorted(captured.items())}
            revision = '1.2' if route else '1.1' if pinned else '1.0'
            boundary = ACCESSIBILITY_BOUNDARY if kind == 'accessibility' else ''
            if source:
                boundary = (' Independent plan and original-source pins identify exact supplied bytes. '
                            'No security, remediation, identity, completeness, or conformance decision is made.')
            elif route:
                boundary = (' Retained records only. No service delivery, applicant savings, human correctness, '
                            'historical execution, recovery objective or production continuity is established.')
            return {'inspection_version': 'aau-recorded-pack-inspection/' + revision, 'verification_status': 'verified',
                    'profile': profile, 'pack_version': version, 'assessment': assessment, 'exit_code': exit_code,
                    'requirements': requirements,
                    'file_count': len(captured), 'total_bytes': sum(len(raw) for raw in captured.values()),
                    'captured_files_sha256': inventory, 'captured_inventory_sha256': digest(inventory),
                    'verified_report_sha256': digest(native), 'inspector_sha256': digest(Path(__file__).read_bytes()),
                    'read_after_verification': document, 'specific_verification_argv': argv,
                    'boundary': BOUNDARY + boundary}
    except InspectionError:
        raise
    except (ValueError, OSError, KeyError, TypeError, RecursionError) as exc:
        raise InspectionError('invalid_or_unreadable_pack') from exc


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau inspect-pack', description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--expect', choices=sorted(PROFILES), help='independently require a specific supported profile')
    parser.add_argument('--require-budget', action='store_true', help='reject any pack lacking a candidate operating-budget gate')
    parser.add_argument('--plan-sha256', help='independent plan pin for accessibility, supplier, referral, burden and exit diagnostics')
    parser.add_argument('--source-sha256', help='independent original-source pin; required only for SARIF, OpenVEX and SBOM')
    output = parser.add_mutually_exclusive_group()
    output.add_argument('--out', type=Path, help='save the compact inspection outside the input pack; never overwrite')
    output.add_argument('--verify', type=Path, help='recompute a saved inspection with these same requirements')
    args = parser.parse_args(argv)
    try:
        if args.out and (args.out.resolve() == args.directory.resolve() or args.directory.resolve() in args.out.resolve().parents):
            raise InspectionError('output_must_be_outside_pack')
        report = inspect_pack(args.directory, expect=args.expect, require_budget=args.require_budget,
                              plan_sha256=args.plan_sha256, source_sha256=args.source_sha256)
        if args.verify:
            if rendered(load_json(args.verify)) != rendered(report):
                raise InspectionError('inspection_report_does_not_recompute')
        elif args.out:
            write_json(report, args.out)
        else:
            print(rendered(report).decode(), end='')
        if args.out or args.verify:
            print(f"Verified {report['profile']}: {report['assessment']['kind']} / {report['assessment']['status']}. Not deployment approval.")
        return report['exit_code']
    except (ValueError, OSError, RecursionError) as exc:
        reason = str(exc) if isinstance(exc, InspectionError) else 'inspection_input_or_output_rejected'
        print(f'error: {reason}; no verified inspection produced.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
