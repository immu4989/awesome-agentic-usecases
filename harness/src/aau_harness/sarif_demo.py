"""Constructed SARIF delivery contrasts, never scanner executions or security findings."""

from copy import deepcopy

from .agent_bom import digest, rendered
from .sarif_review import PROFILE, create_pack, verify_pack


VARIANTS = ('empty-recorded-success', 'suppressed-failure', 'failed-empty-run', 'unavailable-results',
            'absent-baseline-claim', 'external-results', 'missing-run', 'extra-failing-run', 'mixed-duplicates')


def demo_inputs(variant='empty-recorded-success'):
    if variant not in VARIANTS:
        raise ValueError('sarif_demo_variant_invalid')
    plan = {'plan_version': 'aau-sarif-review-plan/1.0', 'profile': PROFILE,
            'runs': [{'run_index': 0, 'tool_name': 'Synthetic Checker', 'version_field': 'version',
                      'tool_version': '1.0', 'automation_id': 'constructed/', 'expected_invocations': 1,
                      'required_rule_ids': ['DEMO-1']}]}
    source = {'version': '2.1.0', 'runs': [{
        'tool': {'driver': {'name': 'Synthetic Checker', 'version': '1.0', 'rules': [{'id': 'DEMO-1'}]}},
        'automationDetails': {'id': 'constructed/'}, 'invocations': [{'executionSuccessful': True}], 'results': []}]}
    run = source['runs'][0]
    result = {'ruleId': 'DEMO-1', 'message': {'text': 'Constructed issue; no product was tested.'}, 'level': 'warning'}
    if variant == 'suppressed-failure':
        result['suppressions'] = [{'kind': 'external', 'status': 'accepted', 'justification': 'Synthetic assertion only.'}]
        run['results'] = [result]
    elif variant == 'failed-empty-run':
        run['invocations'][0]['executionSuccessful'] = False
    elif variant == 'unavailable-results':
        run['results'] = None
    elif variant == 'absent-baseline-claim':
        result['baselineState'] = 'absent'
        run['results'] = [result]
    elif variant == 'external-results':
        run['externalPropertyFileReferences'] = {'results': [{'location': {'uri': 'https://example.invalid/results.sarif'}}]}
    elif variant == 'missing-run':
        source['runs'] = []
    elif variant == 'extra-failing-run':
        extra = deepcopy(run)
        extra['invocations'][0]['executionSuccessful'] = False
        source['runs'].append(extra)
    elif variant == 'mixed-duplicates':
        passed = deepcopy(result)
        passed.update(kind='pass', level='none')
        run['results'] = [result, deepcopy(result), passed]
    return plan, source


def create_demo(directory):
    if directory.exists() or directory.is_symlink():
        raise ValueError('sarif_demo_output_exists')
    directory.mkdir(parents=True, exist_ok=False)
    for variant in VARIANTS:
        plan, source = demo_inputs(variant)
        raw = rendered(plan)
        report = create_pack(raw, rendered(source), directory / variant, plan_sha256=digest(raw))
        if report['exit_code'] != int(variant != 'empty-recorded-success'):
            raise ValueError('sarif_demo_expectation_failed')
        verify_pack(directory / variant, plan_sha256=digest(raw))
    with (directory / 'README.txt').open('x', encoding='utf-8') as stream:
        stream.write('Nine constructed deliveries, not real scans or vulnerability evidence.\n'
                     'An empty result array with failed execution is not the clean twin.\n'
                     'Suppressed failures, baseline-absent assertions, extra runs and duplicates remain visible.\n'
                     'No external property file is fetched. Exit0 is not security approval.\n'
                     'Replay: aau sarif-review verify FOLDER --plan-sha256 INDEPENDENT_PIN\n'
                     'Demo fingerprints illustrate mechanics; they are not production receiving approvals.\n')
