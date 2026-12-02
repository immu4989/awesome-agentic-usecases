"""Constructed SCRT-shaped intake examples; not native executions or human tests."""

from copy import deepcopy

from .agent_bom import digest, rendered
from .scrt_review import PROFILE, create_pack, text_hash, verify_pack


def demo_inputs():
    condition = 'Synthetic keyboard path reaches confirmation.'
    source = [{'Product': {'P_Name': 'Fictional form', 'P_Version': 'synthetic-1'}, 'System': {}, 'Standard': {},
               'FPCMapping': [], 'Tester': {'T_eval': 'Trusted Tester', 'T_evalMthd_Vrsn': 'v.5.1.3',
                                          'T_scope': 'Constructed records only; no human test occurred.'},
               'Criteria': [{'TestID': '1.A', 'CrtID': 'synthetic-criterion', 'TestCondition': condition,
                             'IssueNo': '0', 'TestResult': 'Pass'}],
               'SuccessCriteria': [{'CrtID': 'synthetic-criterion', 'ConformanceLvl': 'Supports'}]}]
    plan = {'plan_version': 'aau-scrt-plan/1.0', 'profile': PROFILE, 'product_name': 'Fictional form',
            'product_version': 'synthetic-1', 'scope_sha256': text_hash(source[0]['Tester']['T_scope']),
            'tests': [{'test_id': '1.A', 'criterion_id': 'synthetic-criterion',
                       'condition_sha256': text_hash(condition), 'occurrences': 1, 'allow_not_applicable': False}]}
    return plan, source


def create_demo(directory):
    if directory.exists() or directory.is_symlink():
        raise ValueError('scrt_demo_output_already_exists')
    directory.mkdir(parents=True, exist_ok=False)
    for variant in ('recorded-pass', 'positive-summary-failure', 'not-tested', 'missing-test',
                    'changed-condition', 'planned-multiple-issues'):
        plan, source = deepcopy(demo_inputs())
        if variant == 'positive-summary-failure':
            source[0]['Criteria'][0]['TestResult'] = 'Fail'
        elif variant == 'not-tested':
            source[0]['Criteria'][0]['TestResult'] = 'Not Tested'
        elif variant == 'missing-test':
            source[0]['Criteria'] = []
        elif variant == 'changed-condition':
            source[0]['Criteria'][0]['TestCondition'] = 'Changed condition, not approved for this intake.'
        elif variant == 'planned-multiple-issues':
            row = deepcopy(source[0]['Criteria'][0])
            row['IssueNo'] = '1'
            source[0]['Criteria'].append(row)
            plan['tests'][0]['occurrences'] = 2
        raw = rendered(plan)
        report = create_pack(raw, rendered(source), directory / variant, plan_sha256=digest(raw))
        assert report['exit_code'] == int(variant not in ('recorded-pass', 'planned-multiple-issues'))
        verify_pack(directory / variant, plan_sha256=digest(raw))
    with (directory / 'README.txt').open('x') as stream:
        stream.write('Six constructed learning examples; not SCRT execution, human testing or official conformance.\n'
                     'Positive summary labels never erase failed, absent or not-tested native records.\n'
                     'Multiple records for one test can be legitimate issues; declare the expected count independently.\n'
                     'Retain the real receiving plan pin independently. Demo pins are not approvals.\n')
    return directory
