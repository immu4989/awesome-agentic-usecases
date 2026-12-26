"""Synthetic SCRT retest handoffs, not executed tests or verified remediation."""

from copy import deepcopy
from pathlib import Path
import tempfile

from .agent_bom import digest, rendered
from .scrt_demo import demo_inputs
from .scrt_review import create_pack as create_native_pack, text_hash


VARIANTS = ('recorded-retest', 'omitted-defect', 'changed-condition',
            'new-regression', 'not-applicable', 'missing-record')


def _inputs(variant):
    before_plan, before_source = demo_inputs()
    first = before_source[0]['Criteria'][0]
    first.update(IssueNo='defect-a', TestResult='Fail')
    second = {**first, 'IssueNo': 'defect-b'}
    control = {**first, 'TestID': '1.B', 'IssueNo': 'control', 'TestResult': 'Pass',
               'TestCondition': 'Synthetic form label remains available.'}
    before_source[0]['Criteria'] = [first, second, control]
    before_source[0]['SuccessCriteria'][0]['ConformanceLvl'] = 'Does Not Support'
    before_plan['tests'][0]['occurrences'] = 2
    before_plan['tests'].append({**before_plan['tests'][0], 'test_id': '1.B',
                                'condition_sha256': text_hash(control['TestCondition']), 'occurrences': 1})
    after_plan, after_source = deepcopy(before_plan), deepcopy(before_source)
    after_plan['product_version'] = after_source[0]['Product']['P_Version'] = 'synthetic-2'
    after_source[0]['Criteria'] = [deepcopy(control), {**second, 'TestResult': 'Pass'},
                                 {**first, 'TestResult': 'Pass'}]
    after_source[0]['SuccessCriteria'][0]['ConformanceLvl'] = 'Supports'
    matches = [{'before_row': 0, 'after_row': 2}, {'before_row': 1, 'after_row': 1},
               {'before_row': 2, 'after_row': 0}]
    if variant == 'omitted-defect':
        matches.pop(1)
    elif variant == 'changed-condition':
        after_source[0]['Criteria'][2]['TestCondition'] = 'A different synthetic path, not the original test.'
    elif variant == 'new-regression':
        after_source[0]['Criteria'][0]['TestResult'] = 'Fail'
        after_source[0]['SuccessCriteria'][0]['ConformanceLvl'] = 'Does Not Support'
    elif variant == 'not-applicable':
        before_plan['tests'][0]['allow_not_applicable'] = True
        after_plan['tests'][0]['allow_not_applicable'] = True
        after_source[0]['Criteria'][2]['TestResult'] = 'Does Not Apply'
    elif variant == 'missing-record':
        after_source[0]['Criteria'].pop(2)
        matches.pop(0)
    elif variant != 'recorded-retest':
        raise ValueError('unknown_scrt_retest_demo_variant')
    return before_plan, before_source, after_plan, after_source, matches


def create_demo(directory):
    from .scrt_retest import create_pack, verify_pack

    directory = Path(directory)
    if directory.exists() or directory.is_symlink():
        raise ValueError('scrt_retest_demo_output_already_exists')
    directory.mkdir(parents=True, exist_ok=False)
    commands = []
    for variant in VARIANTS:
        before_plan, before_source, after_plan, after_source, matches = _inputs(variant)
        with tempfile.TemporaryDirectory(prefix='aau-scrt-retest-demo-') as temporary:
            work = Path(temporary)
            controls = {}
            for name, plan, source in (('before', before_plan, before_source),
                                       ('after', after_plan, after_source)):
                plan_raw, source_raw = rendered(plan), rendered(source)
                controls[name] = {'plan_sha256': digest(plan_raw), 'source_sha256': digest(source_raw)}
                create_native_pack(plan_raw, source_raw, work / name, plan_sha256=digest(plan_raw))
            plan_raw = rendered({'plan_version': 'aau-scrt-retest-plan/1.0', **controls, 'matches': matches})
            pin = digest(plan_raw)
            report = create_pack(plan_raw, work / 'before', work / 'after', directory / variant,
                                 plan_sha256=pin)
            expected = int(variant != 'recorded-retest')
            if report['exit_code'] != expected or report != verify_pack(directory / variant, plan_sha256=pin):
                raise ValueError('scrt_retest_demo_result_or_replay_mismatch')
            commands.append(f'aau scrt-retest verify {variant} --plan-sha256 {pin}  # exit {expected}')
    guide = [
        'Synthetic SCRT retest handoffs: passing records are not verified fixes.', '',
        'Two prior failures share one test ID but have distinct issue numbers; a third row is a passing control.',
        'The follow-up is deliberately reordered. Explicit row mappings, not position or issue labels, pair it.',
        'recorded-retest: all three rows are paired; both prior failures become recorded Pass. Exit 0.',
        'omitted-defect: favorable follow-up is complete, but one defect and its retest are left unpaired. Exit 1.',
        'changed-condition: the apparent passing retest uses a different condition. Exit 1.',
        'new-regression: the passing control becomes Fail; improvements cannot erase this regression. Exit 1.',
        'not-applicable: both native plans allow applicability, but Does Not Apply is not a passing retest. Exit 1.',
        'missing-record: a follow-up record is absent; the expected census is not reduced to hide it. Exit 1.', '',
        'All inputs are constructed; no SCRT execution, qualified human test, deployment or actual fix occurred.',
        'No conformance, acceptance, authority, tester identity or complete real-world coverage is established.',
        'Keep original failures visible even in recorded-retest. Demo hashes are not receiving approvals.',
        'For real evidence, retain reviewed plan and source pins independently and inspect private originals.',
        'Replay from this directory with the same matching trusted harness:', '', *commands, '',
    ]
    with (directory / 'README.txt').open('x', encoding='utf-8') as stream:
        stream.write('\n'.join(guide))
    return directory
