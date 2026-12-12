"""Constructed receiving contrasts, never authenticated supplier vulnerability statements."""

from copy import deepcopy

from .agent_bom import digest, rendered
from .openvex_review import PROFILE, create_pack, verify_pack


VARIANTS = ('complete-unknown', 'supplier-fixed-not-verified', 'missing-subject', 'wrong-version',
            'stale-inherited', 'null-timestamp', 'conflicting-claims', 'extra-subject', 'duplicate-claims')


def demo_inputs(variant='complete-unknown'):
    if variant not in VARIANTS:
        raise ValueError('openvex_demo_variant_invalid')
    plan = {'plan_version': 'aau-openvex-review-plan/1.0', 'profile': PROFILE,
            'as_of': '2026-01-03T00:00:00Z', 'max_age_seconds': 86400,
            'expected_document_id': 'urn:aau:constructed:openvex-demo', 'expected_author': 'Constructed Supplier',
            'subjects': [{'product_id': 'pkg:generic/constructed-widget@1.0.0', 'vulnerability_name': 'AAU-SYNTH-001'}]}
    source = {'@context': 'https://openvex.dev/ns/v0.2.0', '@id': 'urn:aau:constructed:openvex-demo',
              'author': 'Constructed Supplier', 'timestamp': '2026-01-02T12:00:00Z', 'version': 1,
              'statements': [{'vulnerability': {'name': 'AAU-SYNTH-001'},
                              'products': [{'@id': 'pkg:generic/constructed-widget@1.0.0'}],
                              'status': 'under_investigation',
                              'status_notes': 'Constructed declaration only; no product or supplier was verified.'}]}
    statement = source['statements'][0]
    if variant == 'supplier-fixed-not-verified':
        statement['status'] = 'fixed'
    elif variant == 'missing-subject':
        source['statements'] = []
    elif variant == 'wrong-version':
        statement['products'][0]['@id'] = 'pkg:generic/constructed-widget@1.0.1'
    elif variant == 'stale-inherited':
        source['timestamp'] = '2025-12-01T00:00:00Z'
        source['last_updated'] = '2026-01-03T00:00:00Z'
    elif variant == 'null-timestamp':
        statement['timestamp'] = None
    elif variant == 'conflicting-claims':
        extra = deepcopy(statement)
        extra['status'] = 'fixed'
        source['statements'].append(extra)
    elif variant == 'extra-subject':
        statement['products'].append({'@id': 'pkg:generic/other-widget@2.0.0'})
    elif variant == 'duplicate-claims':
        source['statements'].append(deepcopy(statement))
    return plan, source


def create_demo(directory):
    if directory.exists() or directory.is_symlink():
        raise ValueError('openvex_demo_output_exists')
    directory.mkdir(parents=True, exist_ok=False)
    for variant in VARIANTS:
        plan, source = demo_inputs(variant)
        raw = rendered(plan)
        report = create_pack(raw, rendered(source), directory / variant, plan_sha256=digest(raw))
        if report['exit_code'] != int(variant not in ('complete-unknown', 'supplier-fixed-not-verified')):
            raise ValueError('openvex_demo_expectation_failed')
        verify_pack(directory / variant, plan_sha256=digest(raw))
    with (directory / 'README.txt').open('x', encoding='utf-8') as stream:
        stream.write('Nine constructed OpenVEX deliveries, not authenticated supplier or product claims.\n'
                     'Complete unknown and supplier-fixed declarations can have no diagnostic tripwires.\n'
                     'Neither is verified: security, remediation and claim validation remain not assessed.\n'
                     'Wrong versions, missing/extra subjects, stale dates, null dates, conflicts and duplicates remain visible.\n'
                     'Document updates never renew the timestamp of an unchanged assertion.\n'
                     'Replay: aau openvex-review verify FOLDER --plan-sha256 INDEPENDENT_PIN\n'
                     'Demo fingerprints illustrate mechanics, not production receiving authorization.\n')
