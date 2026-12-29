"""Generate fixed synthetic reports for browser checks; accepts no user evidence."""

import argparse
from copy import deepcopy
import importlib.util
from pathlib import Path

from aau_harness.coverage_demo import create_demo as coverage_demo
from aau_harness.case_mix_demo import create_demo as case_mix_demo
from aau_harness.case_mix_support_demo import create_demo as case_mix_support_demo
from aau_harness.pilot_flow_demo import create_demo as pilot_flow_demo
from aau_harness.pilot_window_demo import create_demo as pilot_window_demo
from aau_harness.interim_access_demo import create_demo as interim_access_demo
from aau_harness.byo_review import create_demo as byo_review_demo
from aau_harness.evaluator_workbook import create_workbook
from aau_harness.accessibility_demo import create_demo as accessibility_demo
from aau_harness.scrt_demo import create_demo as scrt_demo
from aau_harness.scrt_retest_demo import create_demo as scrt_retest_demo
from aau_harness.sarif_demo import create_demo as sarif_demo
from aau_harness.openvex_demo import create_demo as openvex_demo
from aau_harness.supplier_index_demo import create_demo as supplier_index_demo
from aau_harness.service_index_demo import create_demo as service_index_demo
from aau_harness.sbom_demo import create_demo as sbom_demo
from aau_harness.exit_demo import create_demo as exit_demo
from aau_harness.referral_demo import create_demo as referral_demo
from aau_harness.burden_demo import create_demo as burden_demo
from aau_harness.openacr_demo import create_demo as openacr_demo
from aau_harness.accessibility_claims_demo import create_demo as claims_demo
from aau_harness.candidate_bounds_demo import create_demo as candidate_bounds_demo
from aau_harness.eval_demo import demo_inputs
from aau_harness.eval_design_demo import create_demo as design_demo
from aau_harness.eval_pack import create_pack, verify_pack
from aau_harness.grader_compare_demo import create_demo as grader_comparison_demo
from aau_harness.grader_pack_demo import create_demo as grader_handoff_demo
from aau_harness.grader_materials_demo import create_demo as grader_materials_demo
from aau_harness.grader_repeats_demo import create_demo as grader_repeats_demo
from aau_harness.exposure_demo import create_demo as exposure_demo
from aau_harness.grader_exposure_demo import create_demo as grader_exposure_demo
from aau_harness.outcome_demo import create_demo as outcome_demo
from aau_harness.outcome_revision_demo import create_demo as outcome_revision_demo
from aau_harness.garak_demo import create_demo as garak_demo
from aau_harness.garak_compare_demo import create_demo as garak_compare_demo
from aau_harness.garak_reproducer import create_demo as garak_reproducer_demo
from aau_harness.inspect_demo import create_demo as inspect_demo
from aau_harness.paired_demo import create_demo as paired_demo
from aau_harness.evidence_index_demo import create_demo as evidence_index_demo
from aau_harness.reference_demo import create_demo as reference_demo
from aau_harness.promptfoo_demo import create_demo as promptfoo_demo
from aau_harness.promptfoo_review_demo import create_demo as promptfoo_review_demo


def _public_assets():
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location('aau_browser_public_fixtures', root / 'docs/make_evaluation_review_demo.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build_assets()


def create_fixtures(directory):
    if directory.exists() or directory.is_symlink():
        raise ValueError('refusing to overwrite browser fixtures')
    assets = _public_assets()
    directory.mkdir(parents=True, exist_ok=False)
    for name, raw in assets.items():
        target = directory / 'public' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('xb') as stream:
            stream.write(raw)
    reference_demo(directory / 'reference')
    accessibility_demo(directory / 'accessibility-review')
    scrt_demo(directory / 'scrt-review')
    scrt_retest_demo(directory / 'scrt-retest')
    sarif_demo(directory / 'sarif-review')
    openvex_demo(directory / 'openvex-review')
    supplier_index_demo(directory / 'supplier-index')
    service_index_demo(directory / 'service-index')
    sbom_demo(directory / 'sbom-review')
    exit_demo(directory / 'exit-rehearsal')
    referral_demo(directory / 'referral-review')
    burden_demo(directory / 'burden-review')
    openacr_demo(directory / 'openacr-review')
    claims_demo(directory / 'accessibility-claims')
    coverage_demo(directory / 'coverage')
    case_mix_demo(directory / 'case-mix')
    case_mix_support_demo(directory / 'case-mix-support')
    pilot_flow_demo(directory / 'pilot-flow')
    pilot_window_demo(directory / 'pilot-window')
    interim_access_demo(directory / 'interim-access')
    byo_review_demo(directory / 'byo-review')
    create_workbook(directory / 'workbook')
    inspect_demo(directory / 'inspect')
    promptfoo_demo(directory / 'promptfoo')
    promptfoo_review_demo(directory / 'promptfoo-review')
    grader_comparison_demo(directory / 'grader-comparison')
    candidate_bounds_demo(directory / 'candidate-bounds')
    paired_demo(directory / 'paired-review')
    evidence_index_demo(directory / 'evidence-index')
    grader_handoff_demo(directory / 'grader-handoff')
    grader_materials_demo(directory / 'grader-materials')
    grader_repeats_demo(directory / 'grader-repeats')
    exposure_demo(directory / 'exposure-review')
    grader_exposure_demo(directory / 'grader-exposure')
    outcome_demo(directory / 'outcome-monitor')
    outcome_revision_demo(directory / 'outcome-revision')
    garak_demo(directory / 'garak-review')
    garak_compare_demo(directory / 'garak-compare')
    garak_reproducer_demo(directory / 'garak-reproducer')
    design_demo(directory / 'evaluation-design')
    policy, baseline, candidate, diagnostics = deepcopy(demo_inputs())
    # Long supplied identifiers must wrap in prose while tables retain their own scroll area.
    old = 'completion'
    long_metric = '<script>not executable</script>-' + 'long-metric-' * 12
    policy['metrics'][0]['metric'] = long_metric
    diagnostics['criteria'][0]['metric'] = long_metric
    for recording in (baseline, candidate):
        recording.pop('evaluation_context', None)
        for row in recording['observations']:
            row['metrics'][long_metric] = row['metrics'].pop(old)
    create_pack(policy, baseline, candidate, directory / 'stress', recordings=True, diagnostics=diagnostics)
    verify_pack(directory / 'stress', require_recordings=True, require_diagnostics=True)
    return directory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    create_fixtures(args.out)
    print('Created fixed synthetic browser fixtures; local reference workers only, no user data or network access.')


if __name__ == '__main__':
    main()
