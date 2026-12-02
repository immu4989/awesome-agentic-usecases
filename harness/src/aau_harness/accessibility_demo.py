"""Fixed constructed records for accessibility evidence review, not actual manual testing."""

from copy import deepcopy

from .agent_bom import digest, rendered
from .accessibility_review import review_payloads, verify_pack


def demo_inputs():
    scan = {'testEngine': {'name': 'axe-core', 'version': '4.14.1'},
            'url': 'https://example.invalid/form', 'timestamp': '2026-01-01T00:00:00Z',
            'testEnvironment': {'userAgent': 'constructed-fixture'}, 'toolOptions': {'reporter': 'v2'},
            'violations': [], 'incomplete': [], 'inapplicable': [],
            'passes': [{'id': 'button-name', 'nodes': [{'target': ['#next']}]}]}
    scan_raw = rendered(scan)
    note = b'SYNTHETIC NOTE: constructed keyboard traversal record; no person tested a service.\n'
    plan = {'plan_version': 'aau-accessibility-plan/1.0', 'product': 'Fictional service form',
            'version': 'synthetic-1', 'scope': 'Constructed examples only; not a complete accessibility methodology.',
            'states': [{'state_id': 'form-error', 'description': 'Declared error state after invalid submission.',
                        'url': scan['url'], 'environment': 'Fictional browser; no real manual session.',
                        'axe_sha256': digest(scan_raw), 'rule_ids': ['button-name'],
                        'manual_checks': [{'check_id': 'keyboard-path', 'method': 'Manual keyboard traversal',
                                           'procedure': 'Reach the error, correct input, and reach confirmation without a pointer.',
                                           'allow_not_applicable': False}]}]}
    manual = {'format_version': 'aau-accessibility-manual/1.0', 'plan_sha256': digest(rendered(plan)),
              'records': [{'state_id': 'form-error', 'check_id': 'keyboard-path', 'reviewer_id': 'synthetic-reviewer',
                           'result': 'reported_pass', 'evidence_sha256': digest(note)}]}
    return plan, manual, {digest(scan_raw) + '.json': scan_raw, digest(note) + '.bin': note}


def create_demo(directory):
    if directory.exists() or directory.is_symlink():
        raise ValueError('accessibility_demo_output_already_exists')
    variants = ('recorded-pass', 'clean-scan-manual-failure', 'missing-manual-test', 'missing-note',
                'unrequested-violation', 'missing-scan')
    outputs = []
    for variant in variants:
        plan, manual, sources = deepcopy(demo_inputs())
        if variant == 'clean-scan-manual-failure':
            manual['records'][0]['result'] = 'reported_fail'
        elif variant == 'missing-manual-test':
            manual['records'] = []
            sources = {k: v for k, v in sources.items() if k.endswith('.json')}
        elif variant == 'missing-note':
            sources = {k: v for k, v in sources.items() if k.endswith('.json')}
        elif variant == 'unrequested-violation':
            from .grader_review import _document
            raw = sources.pop(plan['states'][0]['axe_sha256'] + '.json')
            scan = _document(raw)
            scan['violations'] = [{'id': 'html-has-lang', 'nodes': [{'target': ['html']}]}]
            raw = rendered(scan)
            plan['states'][0]['axe_sha256'] = digest(raw)
            sources[digest(raw) + '.json'] = raw
            manual['plan_sha256'] = digest(rendered(plan))
        elif variant == 'missing-scan':
            sources = {k: v for k, v in sources.items() if k.endswith('.bin')}
        pin = digest(rendered(plan))
        report, files = review_payloads(rendered(plan), rendered(manual), sources, plan_sha256=pin)
        assert report['exit_code'] == int(variant != 'recorded-pass')
        outputs.append((variant, files, pin))
    directory.mkdir(parents=True, exist_ok=False)
    for variant, files, pin in outputs:
        target = directory / variant
        target.mkdir()
        for name, raw in files.items():
            with (target / name).open('xb') as stream:
                stream.write(raw)
        verify_pack(target, plan_sha256=pin)
    with (directory / 'README.txt').open('x') as stream:
        stream.write('Six fully constructed examples, not engine executions or human tests.\n'
                     'Compare clean-scan-manual-failure with recorded-pass; both retain a clean constructed scan.\n'
                     'Missing manual results, missing note bytes, absent scans and unrequested violations remain visible.\n'
                     'Replace every synthetic declaration only under an approved test method.\n'
                     'Protect the real plan hash independently; demo hashes are not approvals. Conformance is never assessed.\n')
    return directory
