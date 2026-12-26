from copy import deepcopy
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess

import pytest

from aau_harness.agent_bom import digest, load_json, rendered
from aau_harness.catalog_cli import main
from aau_harness.evidence_bag import create_bag, receive_bag
from aau_harness import inspect_pack as module
from aau_harness import eval_csv_review, eval_demo, eval_failure_demo, eval_failure_pack, eval_otlp_review
from aau_harness import eval_retry_demo, eval_retry_review, eval_service_review, service_challenge, service_reproducer
from aau_harness.eval_pack import create_pack
from aau_harness.eval_import import import_observations
from aau_harness import accessibility_demo, scrt_demo, scrt_retest_demo, openacr_demo, accessibility_claims_demo
from aau_harness import sarif_demo, openvex_demo, sbom_demo, burden_demo, referral_demo, exit_demo


ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / 'harness/examples/evaluation-review'
ACCESSIBILITY_PROFILES = {
    'accessibility-review': (accessibility_demo, 'recorded-pass'),
    'scrt-review': (scrt_demo, 'recorded-pass'),
    'scrt-retest': (scrt_retest_demo, 'recorded-retest'),
    'openacr-review': (openacr_demo, 'declared-support'),
    'accessibility-claims': (accessibility_claims_demo, 'supports-and-pass'),
}
DIAGNOSTIC_PROFILES = {
    'sarif-review': (sarif_demo, 'empty-recorded-success', 'supplier_diagnostic_not_approval', ('security_decision',)),
    'openvex-review': (openvex_demo, 'complete-unknown', 'supplier_diagnostic_not_approval',
                       ('security_decision', 'remediation_decision', 'claim_validation')),
    'sbom-review': (sbom_demo, 'explicit-direct-lists', 'supplier_diagnostic_not_approval',
                    ('security_decision', 'software_identity', 'inventory_completeness',
                     'signature_validation', 'minimum_elements_conformance')),
    'burden-review': (burden_demo, 'complete', 'burden_diagnostic_not_savings', ('approval',)),
    'referral-review': (referral_demo, 'complete', 'referral_diagnostic_not_service', ('human_correctness', 'approval')),
    'exit-rehearsal': (exit_demo, 'clean', 'rehearsal_not_production_continuity',
                       ('production_continuity', 'production_rto_rpo', 'approval')),
}
SOURCE_MEMBERS = {'sarif-review': 'source.sarif', 'openvex-review': 'source.openvex.json',
                  'sbom-review': 'source.cdx.json'}
PINNED_PROFILES = set(ACCESSIBILITY_PROFILES) | set(DIAGNOSTIC_PROFILES)
LEGACY_UNPINNED_PROFILES = {
    'evaluation-review', 'csv-review', 'retry-review', 'otlp-review', 'service-review',
    'csv-source', 'retry-source', 'otlp-source', 'service-traces', 'service-challenge',
    'service-reproducer', 'failure-bounds',
}


def receiving_pin(profile, folder):
    # Constructed demo pins are not production approvals; real receivers supply them independently.
    controls = {'plan_sha256': digest((folder / 'plan.json').read_bytes())} if profile in PINNED_PROFILES else {}
    if profile in SOURCE_MEMBERS:
        controls['source_sha256'] = digest((folder / SOURCE_MEMBERS[profile]).read_bytes())
    return controls


def control_arguments(controls):
    return [part for name, value in controls.items() for part in ('--' + name.replace('_', '-'), value)]


def example(name):
    spec = importlib.util.spec_from_file_location(f'intake_{name}', EXAMPLES / f'{name}.py')
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


@pytest.fixture(scope='module')
def packs(tmp_path_factory):
    root = tmp_path_factory.mktemp('pack-inspection-fixtures')
    paths = {}
    policy, baseline, candidate, diagnostics = eval_demo.demo_inputs()
    baseline['source_label'] = candidate['source_label'] = 'SYNTHETIC-PRIVATE-SOURCE-CANARY'
    for version in ('1.0', '1.1', '2.0', '3.0'):
        recordings = version != '1.0'
        args = (baseline, candidate) if recordings else (import_observations(baseline), import_observations(candidate))
        budget = {'plan_version': 'aau-operating-budget/1.0', 'scenario_ids': policy['scenario_ids'], 'minimum_repeats': 4,
                  'criteria': diagnostics['criteria'], 'cost_basis': 'synthetic', 'groups': [], 'limits': {'total_cost_usd': 2}}
        folder = root / f'evaluation-{version}'
        create_pack(policy, *args, folder, recordings=recordings, diagnostics=diagnostics if version in ('2.0', '3.0') else None,
                    operating_budget=budget if version == '3.0' else None)
        paths[f'evaluation-{version}'] = folder
    paths['evaluation-review'] = paths['evaluation-3.0']
    create_pack(policy, baseline, baseline, root / 'failed', recordings=True, diagnostics=diagnostics)
    paths['failed'] = root / 'failed'
    unknown = deepcopy(candidate)
    del unknown['observations'][0]['cost_usd']
    create_pack(policy, baseline, unknown, root / 'unknown', recordings=True, diagnostics=diagnostics, operating_budget=budget)
    paths['unknown'] = root / 'unknown'
    plan = load_json(EXAMPLES / 'csv-plan.json')
    for gated in (False, True):
        csv_budget = {'plan_version': 'aau-operating-budget/1.0',
                      'scenario_ids': plan['scenario_ids'], 'minimum_repeats': plan['n_repeats'],
                      'criteria': load_json(EXAMPLES / 'csv-review-diagnostics.json')['criteria'],
                      'cost_basis': 'synthetic', 'groups': [], 'limits': {'total_cost_usd': 100}}
        csv_diagnostics = load_json(EXAMPLES / 'csv-review-diagnostics.json')
        csv_budget['cost_basis'] = csv_diagnostics['cost_basis']['candidate']
        folder = root / f'csv-{gated}'
        eval_csv_review.create_handoff(load_json(EXAMPLES / 'csv-review-policy.json'), plan,
                                      (EXAMPLES / 'scored-observations.csv').read_bytes(), plan,
                                      (EXAMPLES / 'scored-observations-repaired.csv').read_bytes(), csv_diagnostics, folder,
                                      operating_budget=csv_budget if gated else None)
        paths[f'csv-{gated}'] = folder
        retry_policy, retry_plan, ledger, retry_diag, retry_budget, candidates = eval_retry_demo.demo_inputs()
        folder = root / f'retry-{gated}'
        eval_retry_review.create_handoff(retry_policy, retry_plan, ledger, retry_plan, candidates['repaired'], retry_diag, folder,
                                        operating_budget=retry_budget if gated else None)
        paths[f'retry-{gated}'] = folder
        args, otlp_budget = example('otlp_handoff').inputs()
        folder = root / f'otlp-{gated}'
        eval_otlp_review.create_handoff(*args, folder, operating_budget=otlp_budget if gated else None)
        paths[f'otlp-{gated}'] = folder
        svc_plan, suite, traces, burden, svc_policy, svc_diag, svc_budget = example('service_traces').example_inputs()
        folder = root / f'service-{gated}'
        eval_service_review.create_handoff(svc_policy, svc_plan, traces, svc_plan, traces, svc_diag, folder,
                                          service_suite=suite, operating_budget=svc_budget if gated else None)
        paths[f'service-{gated}'] = folder
    for family in ('csv', 'retry', 'otlp', 'service'):
        paths[f'{family}-review'] = paths[f'{family}-True']
        paths['service-traces' if family == 'service' else f'{family}-source'] = paths[f'{family}-True'] / 'baseline'
    paths['service-challenge'] = root / 'challenge'
    service_challenge.create_challenge(suite, paths['service-challenge'])
    paths['service-reproducer'] = root / 'reproducer'
    service_reproducer.create_reproducer(svc_plan, suite, burden, paths['service-reproducer'])
    for name in ('fixed-benchmark', 'few-scenarios'):
        paths[name] = root / name
        eval_failure_pack.create_failure_bound_pack(*eval_failure_demo.example_inputs()[name], paths[name])
    paths['failure-bounds'] = paths['few-scenarios']
    for profile, (demo, positive) in ACCESSIBILITY_PROFILES.items():
        demo.create_demo(root / profile)
        paths[profile] = root / profile / positive
    for profile, (demo, positive, _, _) in DIAGNOSTIC_PROFILES.items():
        demo.create_demo(root / profile)
        paths[profile] = root / profile / positive
    return paths


def test_all_profiles_are_explicit_and_existing_tuple_contract_is_preserved():
    assert set(module.PROFILES) == LEGACY_UNPINNED_PROFILES | PINNED_PROFILES
    assert all(isinstance(profile, tuple) and len(profile) == 6 for profile in module.PROFILES.values())


@pytest.mark.parametrize('profile', sorted(module.PROFILES))
def test_every_supported_family_is_fully_verified_without_copying_source_labels(packs, profile):
    folder = packs[profile]
    report = module.inspect_pack(folder, expect=profile, **receiving_pin(profile, folder))
    assert report == module.inspect_pack(folder, expect=profile, **receiving_pin(profile, folder))
    assert report['verification_status'] == 'verified' and report['profile'] == profile
    assert report['file_count'] == len([p for p in folder.rglob('*') if p.is_file()])
    assert report['captured_files_sha256'] == {
        p.relative_to(folder).as_posix(): digest(p.read_bytes()) for p in folder.rglob('*') if p.is_file()}
    assert report['captured_inventory_sha256'] == digest(report['captured_files_sha256'])
    assert (folder / report['read_after_verification']).is_file()
    assert report['inspector_sha256'] == digest(Path(module.__file__).read_bytes())
    assert 'SYNTHETIC-PRIVATE-SOURCE-CANARY' not in json.dumps(report)
    assert str(folder) not in json.dumps(report)
    assert report['exit_code'] == (1 if profile == 'service-reproducer' else 0)
    if profile.endswith('-source'):
        assert report['assessment']['kind'] == 'not_assessed' and report['assessment']['status'] == 'conversion_only'
    if profile == 'service-challenge':
        assert report['assessment']['status'] == 'adapter_responses_not_supplied'
    if profile == 'failure-bounds':
        assert report['assessment']['kind'] == 'diagnostic_not_a_gate'
        assert report['assessment']['status'] == 'conditional_bounds_exceed_limits'


@pytest.mark.parametrize('profile', sorted(module.PROFILES))
def test_transfer_preserves_each_native_result_and_reviewer_controls(packs, tmp_path, profile):
    folder = packs[profile]
    bag = tmp_path / 'received transfer'
    tag = create_bag(folder, bag)['tagmanifest_sha256']
    controls = receiving_pin(profile, folder)
    for budget in ([False, True] if module.PROFILES[profile][3] == 'review' else [False]):
        direct = module.inspect_pack(folder, expect=profile, require_budget=budget, **controls)
        receipt = receive_bag(bag, tagmanifest_sha256=tag, expect=profile, require_budget=budget, **controls)
        assert receipt['native_report_sha256'] == digest(direct)
        assert receipt['assessment'] == direct['assessment']
        assert receipt['native_exit_code'] == receipt['exit_code'] == direct['exit_code']
        assert receipt['requirements']['require_budget'] is budget
        assert 'SYNTHETIC-PRIVATE-SOURCE-CANARY' not in json.dumps(receipt)


@pytest.mark.parametrize('version', ['1.0', '1.1', '2.0', '3.0'])
def test_every_supported_review_version_and_budget_requirement(packs, version):
    folder = packs[f'evaluation-{version}']
    result = module.inspect_pack(folder)
    assert result['pack_version'] == f'aau-evaluation-review-pack/{version}'
    if version == '3.0':
        assert module.inspect_pack(folder, require_budget=True)['assessment']['candidate_budget_status'] == 'constraints_met'
    else:
        assert result['assessment']['candidate_budget_status'] is None
        with pytest.raises(module.InspectionError, match='full_verification_failed'):
            module.inspect_pack(folder, require_budget=True)


@pytest.mark.parametrize('family', ['csv', 'retry', 'otlp', 'service'])
@pytest.mark.parametrize('gated', [False, True])
def test_every_handoff_version_is_routed_without_weakening_budget_gates(packs, family, gated):
    report = module.inspect_pack(packs[f'{family}-{gated}'], expect=f'{family}-review')
    assert report['assessment']['kind'] == ('supplied_policy_and_candidate_budget' if gated else 'supplied_policy')
    assert ('--require-budget' in report['specific_verification_argv']) == gated
    if gated:
        assert module.inspect_pack(packs[f'{family}-{gated}'], require_budget=True)['exit_code'] == 0
    else:
        with pytest.raises(module.InspectionError):
            module.inspect_pack(packs[f'{family}-{gated}'], require_budget=True)


@pytest.mark.parametrize('name,status,kind,code', [
    ('failed', 'constraints_not_met', 'supplied_policy', 1),
    ('unknown', 'constraints_not_verified', 'supplied_policy_and_candidate_budget', 1),
    ('fixed-benchmark', 'population_inference_withheld', 'diagnostic_not_a_gate', 0),
    ('service-reproducer', 'evidence_failed', 'supplied_service_obligations', 1),
])
def test_failed_unknown_and_non_decision_results_are_not_promoted(packs, name, status, kind, code):
    result = module.inspect_pack(packs[name])
    assert result['verification_status'] == 'verified' and result['exit_code'] == code
    assert result['assessment']['status'] == status and result['assessment']['kind'] == kind
    if name == 'unknown':
        assert result['assessment']['policy_status'] == 'constraints_met'
        assert result['assessment']['candidate_budget_status'] == 'constraints_not_verified'


@pytest.mark.parametrize('profile', sorted(module.PROFILES))
def test_expected_profile_prevents_substitution_and_budget_rejects_non_review_packs(packs, profile):
    other = 'csv-source' if profile != 'csv-source' else 'service-challenge'
    with pytest.raises(module.InspectionError, match='unexpected_pack_profile'):
        module.inspect_pack(packs[profile], expect=other)
    if module.PROFILES[profile][3] != 'review':
        with pytest.raises(module.InspectionError, match='budget_layer_not_supported'):
            module.inspect_pack(packs[profile], require_budget=True)


@pytest.mark.parametrize('profile', sorted(module.PROFILES))
def test_every_dispatch_recomputes_tampered_evidence_instead_of_trusting_manifest_hashes(tmp_path, packs, profile):
    folder = tmp_path / 'pack'
    shutil.copytree(packs[profile], folder)
    target = folder / module.PROFILES[profile][5]
    target.write_bytes(target.read_bytes() + b' ')
    manifest = load_json(folder / 'manifest.json')
    manifest['files_sha256' if profile in PINNED_PROFILES else 'files'][target.relative_to(folder).as_posix()] = digest(target.read_bytes())
    (folder / 'manifest.json').write_bytes(rendered(manifest))
    with pytest.raises(module.InspectionError, match='full_verification_failed'):
        module.inspect_pack(folder, **receiving_pin(profile, folder))


def test_invalid_parent_does_not_fall_back_to_valid_nested_review(tmp_path, packs):
    folder = tmp_path / 'pack'
    shutil.copytree(packs['otlp-review'], folder)
    (folder / 'candidate/source.otlp').write_bytes(b'{}')
    with pytest.raises(module.InspectionError, match='full_verification_failed'):
        module.inspect_pack(folder)
    assert module.inspect_pack(folder / 'review')['profile'] == 'evaluation-review'
    with pytest.raises(module.InspectionError, match='unexpected_pack_profile'):
        module.inspect_pack(folder / 'review', expect='otlp-review')


def test_local_copy_is_used_cleaned_and_bound_without_claiming_live_atomicity(tmp_path, packs, monkeypatch):
    folder = tmp_path / 'pack'
    shutil.copytree(packs['service-challenge'], folder)
    profile = module.PROFILES['service-challenge']
    verifier, snapshots = profile[2], []
    original_digest = digest((folder / 'README.txt').read_bytes())

    def observed(snapshot):
        snapshots.append(snapshot)
        assert snapshot != folder
        (folder / 'README.txt').write_text('Changed after capture')
        return verifier(snapshot)

    monkeypatch.setitem(module.PROFILES, 'service-challenge', (*profile[:2], observed, *profile[3:]))
    report = module.inspect_pack(folder)
    assert report['captured_files_sha256']['README.txt'] == original_digest
    assert not snapshots[0].exists()
    assert 'not an atomic capture' in report['boundary']


@pytest.mark.parametrize('defect', ['extra_empty_directory', 'extra_file', 'symlink', 'root_symlink', 'nested_symlink',
                                   'oversized', 'too_many_files', 'too_deep', 'too_many_directories', 'bad_name',
                                   'no_manifest', 'unknown_version', 'malformed_manifest', 'archive', 'fifo'])
def test_untrusted_filesystem_and_format_inputs_fail_closed(tmp_path, packs, defect):
    folder = tmp_path / 'pack'
    shutil.copytree(packs['service-reproducer'], folder)
    if defect == 'extra_empty_directory':
        (folder / 'empty').mkdir()
    elif defect == 'extra_file':
        (folder / 'execute.py').write_text('raise RuntimeError("must never run")')
    elif defect == 'symlink':
        (folder / 'README.txt').unlink()
        (folder / 'README.txt').symlink_to(folder / 'reproduction.json')
    elif defect == 'root_symlink':
        link = tmp_path / 'link'
        link.symlink_to(folder, target_is_directory=True)
        folder = link
    elif defect == 'nested_symlink':
        (folder / 'service').rename(tmp_path / 'elsewhere')
        (folder / 'service').symlink_to(tmp_path / 'elsewhere', target_is_directory=True)
    elif defect == 'oversized':
        (folder / 'README.txt').write_bytes(b'x' * (module.MAX_JSON_BYTES + 1))
    elif defect == 'too_many_files':
        for i in range(module.MAX_FILES + 1):
            (folder / f'extra-{i}').write_text('x')
    elif defect == 'too_deep':
        (folder / 'a/b/c/d').mkdir(parents=True)
    elif defect == 'too_many_directories':
        for i in range(module.MAX_DIRECTORIES):
            (folder / f'dir-{i}').mkdir()
    elif defect == 'bad_name':
        (folder / 'SENSITIVE NAME').write_text('x')
    elif defect == 'no_manifest':
        (folder / 'manifest.json').unlink()
    elif defect == 'unknown_version':
        (folder / 'manifest.json').write_text('{"pack_version":"SENSITIVE-plugin:execute"}')
    elif defect == 'malformed_manifest':
        (folder / 'manifest.json').write_text('{"secret":1,"secret":2}')
    elif defect == 'archive':
        folder = tmp_path / 'pack.zip'
        folder.write_bytes(b'not expanded')
    else:
        if not hasattr(os, 'mkfifo'):
            pytest.skip('FIFO not available on this platform')
        os.mkfifo(folder / 'pipe')
    with pytest.raises(module.InspectionError):
        module.inspect_pack(folder)


def test_total_byte_limit_and_invalid_api_requirements(packs, monkeypatch):
    monkeypatch.setattr(module, 'MAX_TOTAL_BYTES', 1)
    with pytest.raises(module.InspectionError, match='pack_resource_limit'):
        module.inspect_pack(packs['service-challenge'])
    with pytest.raises(module.InspectionError, match='unsupported_expected_profile'):
        module.inspect_pack(packs['service-challenge'], expect='arbitrary-plugin')
    with pytest.raises(module.InspectionError, match='invalid_budget_requirement'):
        module.inspect_pack(packs['service-challenge'], require_budget=1)


def test_no_subprocess_or_network_is_used(packs, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('intake must not execute adapters, commands, or network requests')
    monkeypatch.setattr(subprocess, 'run', forbidden)
    monkeypatch.setattr(subprocess, 'Popen', forbidden)
    monkeypatch.setattr(socket, 'socket', forbidden)
    for profile in module.PROFILES:
        assert module.inspect_pack(packs[profile], **receiving_pin(profile, packs[profile]))['verification_status'] == 'verified'


@pytest.mark.parametrize('profile', sorted(ACCESSIBILITY_PROFILES))
def test_every_accessibility_contrast_matches_native_replay_and_is_not_conformance(packs, profile):
    positive = packs[profile]
    for folder in sorted(p for p in positive.parent.iterdir() if p.is_dir()):
        pin = receiving_pin(profile, folder)
        native = module.PROFILES[profile][2](folder, **pin)
        result = module.inspect_pack(folder, expect=profile, **pin)
        assert result['inspection_version'] == 'aau-recorded-pack-inspection/1.1'
        assert result['verified_report_sha256'] == digest(native)
        assert result['exit_code'] == native['exit_code']
        assert result['requirements'] == {'expected_profile': profile, 'require_budget': False, **pin}
        assert result['assessment'] == {
            'kind': 'accessibility_diagnostics_not_conformance',
            'status': 'review_required' if native['exit_code'] else 'no_diagnostic_tripwires',
            'conformance_decision': 'not_assessed', 'policy_status': None,
            **({'remediation_decision': 'not_assessed'} if profile == 'scrt-retest' else {}),
            'candidate_budget_status': None, 'service_status': None}
        argv = result['specific_verification_argv'][1:]
        assert argv[2] == 'PATH_TO_PACK'
        argv[2] = str(folder)
        assert main(argv) == native['exit_code']


@pytest.mark.parametrize('profile', sorted(PINNED_PROFILES))
@pytest.mark.parametrize('expected', [0, 1])
def test_receiving_pin_is_required_independent_and_saved_requirements_are_binding(tmp_path, packs, profile, expected):
    folder = packs[profile]
    if expected:
        folder = next(p for p in sorted(folder.parent.iterdir()) if p.is_dir() and load_json(p / 'report.json')['exit_code'] == 1)
    controls = receiving_pin(profile, folder)
    pin = controls['plan_sha256']
    with pytest.raises(module.InspectionError, match='independent_receiving_plan_pin_required'):
        module.inspect_pack(folder)
    with pytest.raises(module.InspectionError, match='receiving_plan_pin_mismatch'):
        module.inspect_pack(folder, **{**controls, 'plan_sha256': '0' * 64})
    for invalid in ('', True, 123, pin.upper(), pin + 'x'):
        with pytest.raises(module.InspectionError, match='invalid_receiving_plan_pin'):
            module.inspect_pack(folder, **{**controls, 'plan_sha256': invalid})
    before, _ = module._capture(folder)
    args = ['inspect-pack', str(folder), '--expect', profile, *control_arguments(controls)]
    saved = tmp_path / 'inspection.json'
    assert main([*args, '--out', str(saved)]) == expected
    assert main([*args, '--verify', str(saved)]) == expected
    assert main([*args, '--out', str(saved)]) == 2
    assert main([*args, '--out', str(folder / 'inspection.json')]) == 2
    assert main(['inspect-pack', str(folder), *control_arguments(controls), '--verify', str(saved)]) == 2
    assert main(['inspect-pack', str(folder), '--verify', str(saved)]) == 2
    report = load_json(saved)
    report['requirements']['plan_sha256'] = '0' * 64
    saved.write_bytes(rendered(report))
    assert main([*args, '--verify', str(saved)]) == 2
    assert module._capture(folder)[0] == before


@pytest.mark.parametrize('profile', sorted(set(module.PROFILES) - PINNED_PROFILES))
def test_legacy_routes_never_silently_ignore_a_receiving_plan_pin(packs, profile):
    with pytest.raises(module.InspectionError, match='receiving_plan_pin_not_supported'):
        module.inspect_pack(packs[profile], plan_sha256='0' * 64)


@pytest.mark.parametrize('profile', sorted(PINNED_PROFILES))
def test_pinned_diagnostic_packets_are_not_policy_intake_requests(packs, profile):
    from aau_harness.intake_review import required_inputs
    version = load_json(packs[profile] / 'manifest.json')['pack_version']
    with pytest.raises(module.InspectionError, match='request_requires_supported_review_profile'):
        required_inputs(profile, version, 'recordings')


def test_failed_crosswalk_never_falls_back_to_a_valid_nested_claim_packet(tmp_path, packs):
    folder = tmp_path / 'packet'
    shutil.copytree(packs['accessibility-claims'], folder)
    (folder / 'tests/source.json').write_bytes(b'[]')
    with pytest.raises(module.InspectionError, match='full_verification_failed'):
        module.inspect_pack(folder, **receiving_pin('accessibility-claims', folder))
    assert module.inspect_pack(folder / 'claims', **receiving_pin('openacr-review', folder / 'claims'))['exit_code'] == 0
    with pytest.raises(module.InspectionError, match='unexpected_pack_profile'):
        module.inspect_pack(folder / 'claims', expect='accessibility-claims',
                            **receiving_pin('openacr-review', folder / 'claims'))


@pytest.mark.parametrize('profile', sorted(ACCESSIBILITY_PROFILES))
@pytest.mark.parametrize('member_kind', ['source', 'report', 'plan'])
def test_rehashed_accessibility_mutations_do_not_satisfy_receiving_controls(tmp_path, packs, profile, member_kind):
    folder = tmp_path / 'packet'
    shutil.copytree(packs[profile], folder)
    pin = receiving_pin(profile, folder)
    if member_kind == 'source':
        if profile == 'accessibility-review':
            member = next(p.name for p in folder.glob('*.bin'))
        else:
            member = {'scrt-review': 'source.json', 'openacr-review': 'source.yaml',
                      'scrt-retest': 'after/source.json',
                      'accessibility-claims': 'tests/source.json'}[profile]
    else:
        member = member_kind + '.json'
    target = folder / member
    target.write_bytes(target.read_bytes() + b' ')
    manifest = load_json(folder / 'manifest.json')
    manifest['files_sha256'][member] = digest(target.read_bytes())
    (folder / 'manifest.json').write_bytes(rendered(manifest))
    reason = 'receiving_plan_pin_mismatch' if member_kind == 'plan' else 'full_verification_failed'
    with pytest.raises(module.InspectionError, match=reason):
        module.inspect_pack(folder, **pin)


@pytest.mark.parametrize('code,conformance', [(True, 'not_assessed'), (2, 'not_assessed'),
                                            (0, 'conformant'), ('0', 'not_assessed')])
def test_unexpected_accessibility_verifier_results_are_never_promoted(code, conformance):
    with pytest.raises(module.InspectionError, match='unexpected_verifier_outcome'):
        module._outcome('accessibility', {'exit_code': code, 'conformance_decision': conformance})


@pytest.mark.parametrize('profile', sorted(DIAGNOSTIC_PROFILES))
def test_all_new_diagnostic_contrasts_preserve_native_outcomes_and_complete_reverification_controls(packs, profile, monkeypatch):
    from aau_harness import exit_rehearsal

    def forbidden(*args, **kwargs):
        raise AssertionError('inspection must replay retained records, never execute a rehearsal or network call')

    monkeypatch.setattr(subprocess, 'Popen', forbidden)
    monkeypatch.setattr(subprocess, 'run', forbidden)
    monkeypatch.setattr(socket, 'socket', forbidden)
    monkeypatch.setattr(exit_rehearsal, 'run_rehearsal', forbidden)
    monkeypatch.setattr(exit_rehearsal, 'rerun_pack', forbidden)
    _, _, kind, decisions = DIAGNOSTIC_PROFILES[profile]
    observed_codes = set()
    for folder in sorted(path for path in packs[profile].parent.iterdir() if path.is_dir()):
        controls = receiving_pin(profile, folder)
        native = module.PROFILES[profile][2](folder, plan_sha256=controls['plan_sha256'])
        inspected = module.inspect_pack(folder, expect=profile, **controls)
        observed_codes.add(native['exit_code'])
        assert inspected['inspection_version'] == 'aau-recorded-pack-inspection/1.2'
        assert inspected['verified_report_sha256'] == digest(native)
        assert inspected['exit_code'] == native['exit_code']
        assert inspected['requirements'] == {'expected_profile': profile, 'require_budget': False, **controls}
        assert inspected['assessment'] == {'kind': kind, 'status': native['status'], 'policy_status': None,
                                          'candidate_budget_status': None, 'service_status': None,
                                          **{field: 'not_assessed' for field in decisions}}
        assert all(native[field] == 'not_assessed' for field in decisions)
        assert not {'rows', 'findings', 'native_report'} & set(inspected)
        if profile in SOURCE_MEMBERS:
            expected = ['aau', 'inspect-pack', 'PATH_TO_PACK', '--expect', profile, *control_arguments(controls)]
        else:
            expected = ['aau', profile, 'verify', 'PATH_TO_PACK', *control_arguments(controls)]
        assert inspected['specific_verification_argv'] == expected
        command = [str(folder) if part == 'PATH_TO_PACK' else part for part in expected[1:]]
        assert main(command) == native['exit_code']
    assert observed_codes == {0, 1}


@pytest.mark.parametrize('profile', sorted(SOURCE_MEMBERS))
def test_supplier_original_source_pin_is_independent_required_and_bound_in_saved_replay(tmp_path, packs, profile):
    folder = packs[profile]
    controls = receiving_pin(profile, folder)
    with pytest.raises(module.InspectionError, match='independent_source_pin_required'):
        module.inspect_pack(folder, plan_sha256=controls['plan_sha256'])
    with pytest.raises(module.InspectionError, match='independent_receiving_plan_pin_required'):
        module.inspect_pack(folder, source_sha256=controls['source_sha256'])
    with pytest.raises(module.InspectionError, match='source_pin_mismatch'):
        module.inspect_pack(folder, **{**controls, 'source_sha256': '0' * 64})
    for invalid in ('', True, 123, controls['source_sha256'].upper(), controls['source_sha256'] + 'x'):
        with pytest.raises(module.InspectionError, match='invalid_source_pin'):
            module.inspect_pack(folder, **{**controls, 'source_sha256': invalid})
    args = ['inspect-pack', str(folder), '--expect', profile, *control_arguments(controls)]
    saved = tmp_path / 'inspection.json'
    assert main([*args, '--out', str(saved)]) == 0
    assert main(['inspect-pack', str(folder), '--expect', profile,
                 '--plan-sha256', controls['plan_sha256'], '--verify', str(saved)]) == 2
    report = load_json(saved)
    report['requirements']['source_sha256'] = '0' * 64
    saved.write_bytes(rendered(report))
    assert main([*args, '--verify', str(saved)]) == 2


@pytest.mark.parametrize('profile', sorted(set(module.PROFILES) - set(SOURCE_MEMBERS)))
def test_every_other_route_rejects_a_stray_source_control(packs, profile):
    with pytest.raises(module.InspectionError, match='source_pin_not_supported'):
        module.inspect_pack(packs[profile], source_sha256='0' * 64, **receiving_pin(profile, packs[profile]))


@pytest.mark.parametrize('profile,variant', [('sarif-review', 'failed-empty-run'),
                                           ('openvex-review', 'supplier-fixed-not-verified'),
                                           ('sbom-review', 'legitimate-cycle')])
def test_fully_valid_supplier_packet_with_same_plan_cannot_replace_independently_pinned_source(packs, profile, variant):
    original, replacement = packs[profile], packs[profile].parent / variant
    controls = receiving_pin(profile, original)
    alternate = receiving_pin(profile, replacement)
    assert controls['plan_sha256'] == alternate['plan_sha256']
    assert controls['source_sha256'] != alternate['source_sha256']
    native = module.PROFILES[profile][2](replacement, plan_sha256=controls['plan_sha256'])
    assert native['exit_code'] in (0, 1)  # Full native replay succeeds; manifest corruption is not the control.
    with pytest.raises(module.InspectionError, match='source_pin_mismatch'):
        module.inspect_pack(replacement, **controls)
    assert module.inspect_pack(replacement, **alternate)['verified_report_sha256'] == digest(native)


@pytest.mark.parametrize('profile', sorted(DIAGNOSTIC_PROFILES))
@pytest.mark.parametrize('member_kind', ['source', 'report', 'plan'])
def test_repaired_new_diagnostic_manifest_cannot_replace_pinned_inputs_or_derived_findings(tmp_path, packs, profile, member_kind):
    folder = tmp_path / 'packet'
    shutil.copytree(packs[profile], folder)
    controls = receiving_pin(profile, folder)
    if member_kind == 'source':
        member = SOURCE_MEMBERS.get(profile) or {
            'burden-review': 'candidate.json', 'referral-review': 'events.json', 'exit-rehearsal': 'scenario.json'}[profile]
    else:
        member = member_kind + '.json'
    target = folder / member
    target.write_bytes(target.read_bytes() + b' ')
    manifest = load_json(folder / 'manifest.json')
    manifest['files_sha256'][member] = digest(target.read_bytes())
    (folder / 'manifest.json').write_bytes(rendered(manifest))
    reason = ('receiving_plan_pin_mismatch' if member_kind == 'plan' else
              'source_pin_mismatch' if member_kind == 'source' and profile in SOURCE_MEMBERS else
              'full_verification_failed')
    with pytest.raises(module.InspectionError, match=reason):
        module.inspect_pack(folder, **controls)


@pytest.mark.parametrize('profile', sorted(DIAGNOSTIC_PROFILES))
def test_new_diagnostic_outcome_contract_cannot_promote_invalid_or_approval_claims(packs, profile):
    native = load_json(packs[profile] / 'report.json')
    mutations = [('exit_code', True), ('exit_code', '0'), ('exit_code', 2), ('status', 'approved'),
                 ('report_version', 'unexpected/1.0')]
    mutations += [(field, 'approved') for field in DIAGNOSTIC_PROFILES[profile][3]]
    for field, value in mutations:
        with pytest.raises(module.InspectionError, match='unexpected_verifier_outcome'):
            module._outcome(profile, {**native, field: value})


@pytest.mark.parametrize('profile', sorted(DIAGNOSTIC_PROFILES))
def test_native_report_must_bind_the_same_independently_received_inputs(packs, profile, monkeypatch):
    original = module.PROFILES[profile]
    native = load_json(packs[profile] / 'report.json')
    for field in ('plan_sha256', *(['source_sha256'] if profile in SOURCE_MEMBERS else [])):
        forged = {**native, field: '0' * 64}

        def mismatched(snapshot, *, plan_sha256):
            return forged

        monkeypatch.setitem(module.PROFILES, profile, (*original[:2], mismatched, *original[3:]))
        with pytest.raises(module.InspectionError, match='unexpected_verifier_outcome'):
            module.inspect_pack(packs[profile], **receiving_pin(profile, packs[profile]))


def test_cli_preserves_failure_exit_codes_verifies_reports_and_never_modifies_the_pack(tmp_path, packs, capsys):
    folder = packs['failed']
    output = tmp_path / 'inspection.json'
    args = ['inspect-pack', str(folder), '--expect', 'evaluation-review']
    before = {p.name: p.read_bytes() for p in folder.iterdir()}
    assert main([*args, '--out', str(output)]) == 1
    assert main([*args, '--verify', str(output)]) == 1
    assert main([*args, '--out', str(output)]) == 2
    assert main([*args, '--out', str(folder / 'inspection.json')]) == 2
    assert main(['inspect-pack', str(folder), '--verify', str(output)]) == 2  # Requirement binding also matters.
    assert before == {p.name: p.read_bytes() for p in folder.iterdir()}
    assert main(['inspect-pack', str(tmp_path / 'PRIVATE-PATH')]) == 2
    captured = capsys.readouterr()
    assert 'PRIVATE-PATH' not in captured.out + captured.err
    assert 'SYNTHETIC-PRIVATE-SOURCE-CANARY' not in captured.out + captured.err
    assert main(['inspect-pack', str(packs['service-challenge'])]) == 0
    assert json.loads(capsys.readouterr().out)['assessment']['status'] == 'adapter_responses_not_supplied'
