"""Constructed associations, not official test mappings or independently validated claims."""

from copy import deepcopy

from .agent_bom import digest, rendered
from .accessibility_claims import payloads, verify_pack, _write
from .openacr_demo import demo_inputs as claim_inputs
from .openacr_review import payloads as claim_payloads
from .scrt_demo import demo_inputs as test_inputs
from .scrt_review import payloads as test_payloads


VARIANTS = ('supports-and-pass', 'supports-and-failure', 'mixed-issues', 'missing-test',
            'unmapped-slot', 'applicability-only', 'changed-product', 'unmapped-failure')


def demo_inputs(variant='supports-and-pass'):
    cp, cs, catalog = claim_inputs()
    tp, ts = test_inputs()
    tp['product_name'], tp['product_version'] = cp['product_name'], cp['product_version']
    ts[0]['Product'] = {'P_Name': cp['product_name'], 'P_Version': cp['product_version']}
    if variant in ('supports-and-failure', 'mixed-issues'):
        ts[0]['Criteria'][0]['TestResult'] = 'Fail'
        if variant == 'mixed-issues':
            extra = deepcopy(ts[0]['Criteria'][0])
            extra.update(IssueNo='1', TestResult='Pass')
            ts[0]['Criteria'].append(extra)
            tp['tests'][0]['occurrences'] = 2
    elif variant == 'missing-test':
        ts[0]['Criteria'] = []
    elif variant == 'applicability-only':
        ts[0]['Criteria'][0]['TestResult'] = 'Does Not Apply'
        tp['tests'][0]['allow_not_applicable'] = True
    elif variant == 'changed-product':
        tp['product_version'] = '2'
        ts[0]['Product']['P_Version'] = '2'
    elif variant == 'unmapped-failure':
        extra = deepcopy(ts[0]['Criteria'][0])
        extra.update(TestID='2.B', TestResult='Fail', IssueNo='1')
        ts[0]['Criteria'].append(extra)
        extra_plan = deepcopy(tp['tests'][0])
        extra_plan['test_id'] = '2.B'
        tp['tests'].append(extra_plan)
    cp_raw, tp_raw, ts_raw = rendered(cp), rendered(tp), rendered(ts)
    _, claims = claim_payloads(cp_raw, cs, catalog, plan_sha256=digest(cp_raw))
    _, tests = test_payloads(tp_raw, ts_raw, plan_sha256=digest(tp_raw))
    plan = {'plan_version': 'aau-accessibility-claims-plan/1.0',
            'claims_plan_sha256': digest(cp_raw), 'tests_plan_sha256': digest(tp_raw),
            'claims_source_sha256': digest(cs), 'tests_source_sha256': digest(ts_raw),
            'scope_note': 'Synthetic association only. No person tested the fictional product.',
            'mappings': [{'chapter_id': 'success_criteria_level_a', 'criterion_id': '1.1.1', 'component_id': 'web',
                          'tests': [] if variant == 'unmapped-slot' else [{'criterion_id': 'synthetic-criterion', 'test_id': '1.A'}],
                          'rationale': 'Constructed mapping illustrates mechanics; not a real methodology crosswalk.'}]}
    return plan, claims, tests


def create_demo(directory):
    if directory.exists() or directory.is_symlink():
        raise ValueError('claims_crosswalk_demo_exists')
    # Validate the optional dependency and all examples before creating a learning directory.
    results = []
    for variant in VARIANTS:
        plan, claims, tests = demo_inputs(variant)
        raw = rendered(plan)
        report, files = payloads(raw, claims, tests, plan_sha256=digest(raw))
        if report['exit_code'] != int(variant != 'supports-and-pass'):
            raise ValueError('claims_crosswalk_demo_expectation_failed')
        results.append((variant, files, digest(raw)))
    directory.mkdir(parents=True, exist_ok=False)
    for variant, files, pin in results:
        _write(directory / variant, files)
        verify_pack(directory / variant, plan_sha256=pin)
    with (directory / 'README.txt').open('x', encoding='utf-8') as stream:
        stream.write('Eight synthetic claim/test associations. No real test, official mapping or conformance decision.\n'
                     'supports-and-pass returns0 only for bounded diagnostics; the other seven retain review needs.\n'
                     'Replay: aau openacr-review verify-reconciliation FOLDER --plan-sha256 INDEPENDENT_PIN\n'
                     'Keep both native packets and the receiver crosswalk. Demo pins are not production approvals.\n')
