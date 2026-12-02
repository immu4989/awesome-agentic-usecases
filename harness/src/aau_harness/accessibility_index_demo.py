"""Construct source-bound accessibility handoffs; no actual tests or judgments are asserted."""

from pathlib import Path
import tempfile

from .accessibility_demo import demo_inputs as accessibility_inputs
from .accessibility_review import review_payloads
from .agent_bom import digest, rendered
from .evidence_index import create_index, verify_index
from .scrt_demo import demo_inputs as scrt_inputs
from .scrt_review import payloads


VARIANTS = {'linked-recorded-failure': 0, 'substituted-report': 1, 'missing-cited-report': 1,
            'changed-cited-bytes': 1, 'missing-scrt': 1, 'unknown-check': 1}


def build_inputs(variant='linked-recorded-failure'):
    if variant not in VARIANTS:
        raise ValueError('unknown_accessibility_index_example')
    scrt_plan, source = scrt_inputs()
    source[0]['Criteria'][0]['TestResult'] = 'Fail'
    source_raw = rendered(source)
    plan, manual, supplied = accessibility_inputs()
    # Deliberately disagreeing supplied judgment: equality of supporting bytes cannot validate it.
    plan['states'][0]['manual_checks'][0]['method'] = 'Constructed report review; no person performed a test.'
    plan['states'][0]['manual_checks'][0]['procedure'] = 'Review the cited source, retaining any failures for human resolution.'
    manual['plan_sha256'] = digest(rendered(plan))
    manual['records'][0]['evidence_sha256'] = digest(source_raw)
    supplied = {n: b for n, b in supplied.items() if n.endswith('.json')}
    if variant != 'missing-cited-report':
        supplied[digest(source_raw) + '.bin'] = source_raw + (b' ' if variant == 'changed-cited-bytes' else b'')
    _, accessibility = review_payloads(rendered(plan), rendered(manual), supplied, plan_sha256=digest(rendered(plan)))
    if variant == 'substituted-report':
        source_raw = b' ' + source_raw  # Even equivalent parsed JSON cannot replace the exact citation.
    _, scrt = payloads(rendered(scrt_plan), source_raw, plan_sha256=digest(rendered(scrt_plan)))
    request = {'request_version': 'aau-evidence-index-request/1.0',
               'purpose': 'Synthetic accessibility handoff: exact cited bytes, separate findings, no conformance decision.',
               'items': [{'item_id': 'accessibility', 'profile': 'accessibility-review',
                          'purpose': 'Retain scans and manual declarations, without endorsing judgments.',
                          'controls': {'plan_sha256': digest(rendered(plan))}},
                         {'item_id': 'scrt', 'profile': 'scrt-review',
                          'purpose': 'Inspect the native report cited by the manual record.',
                          'controls': {'plan_sha256': digest(rendered(scrt_plan))}}],
               'bindings': [{'left': {'item_id': 'accessibility', 'role': 'manual-evidence',
                                      'state_id': 'form-error', 'check_id': 'keyboard-path'},
                             'right': {'item_id': 'scrt', 'role': 'source'}}]}
    if variant == 'unknown-check':
        request['bindings'][0]['left']['check_id'] = 'undeclared-check'
    files = {'accessibility/' + n: b for n, b in accessibility.items()}
    directories = ['accessibility']
    if variant != 'missing-scrt':
        files.update({'scrt/' + n: b for n, b in scrt.items()})
        directories.append('scrt')
    return request, files, directories


def add_examples(directory):
    commands = []
    for variant, expected in VARIANTS.items():
        request, files, dirs = build_inputs(variant)
        with tempfile.TemporaryDirectory(prefix='aau-accessibility-index-') as temporary:
            delivery = Path(temporary)
            for name in dirs:
                (delivery / name).mkdir()
            for name, raw in files.items():
                (delivery / name).write_bytes(raw)
            pin = digest(rendered(request))
            name = 'accessibility-' + variant
            report = create_index(rendered(request), delivery, directory / name, request_sha256=pin)
            if report['exit_code'] != expected or report != verify_index(directory / name, request_sha256=pin):
                raise ValueError('accessibility_index_demo_expectation_failed')
            commands.append(f'aau evidence-index verify {name} --request-sha256 {pin}  # exit {expected}')
    return commands
