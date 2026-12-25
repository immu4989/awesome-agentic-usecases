"""Rehearse a receiver's shared-baseline check without joining unrelated populations."""

from pathlib import Path
import tempfile

from .agent_bom import digest, rendered
from .burden_demo import demo_inputs as effort_inputs
from .burden_pack import create_pack as create_effort
from .evidence_index import create_index, verify_index
from .referral_demo import demo_inputs as follow_up_inputs
from .referral_pack import create_pack as create_follow_up


VARIANTS = {'complete-with-open-findings': 0, 'missing-follow-up': 1, 'changed-baseline': 1}


def _delivery(variant, root):
    items = []

    def add(identity, profile, purpose, inputs, create, *, missing=False):
        raw = tuple(map(rendered, inputs))
        pin = digest(raw[0])
        items.append({'item_id': identity, 'profile': profile, 'purpose': purpose,
                      'controls': {'plan_sha256': pin}})
        if not missing:
            report = create(*raw, root / identity, plan_sha256=pin)
            if report['exit_code'] != 1:
                raise ValueError('expected a retained finding')

    add('effort', 'burden-review', 'Check active work even if elapsed time falls.',
        effort_inputs('faster-more-work'), create_effort)
    plan, baseline, candidate = effort_inputs('survivor-bias')
    if variant == 'changed-baseline':
        # This is a valid *different* baseline, not a broken child or forged manifest.
        routine = baseline['journeys'][0]
        routine['observed_until_s'] += 15
        routine['activities'][-1]['end_s'] += 15
        plan['baseline_sha256'] = digest(rendered(baseline))
    add('attrition', 'burden-review', 'Keep unfinished journeys and compare against the same baseline.',
        (plan, baseline, candidate), create_effort)
    add('follow-up', 'referral-review', 'Inspect a separate referral exercise for decisions without recorded completion.',
        follow_up_inputs('decision-only'), create_follow_up, missing=variant == 'missing-follow-up')
    return rendered({'request_version': 'aau-evidence-index-request/1.0',
                     'purpose': 'Synthetic service review. Require the same baseline for both effort comparisons. '
                                'The referral exercise is independent; no shared applicant identity is asserted.',
                     'items': items,
                     'bindings': [{'left': {'item_id': 'effort', 'role': 'baseline'},
                                   'right': {'item_id': 'attrition', 'role': 'baseline'}}]})


def create_demo(directory):
    root = Path(directory)
    if root.exists() or root.is_symlink():
        raise ValueError('new output directory required')
    root.mkdir(parents=True, exist_ok=False)
    guide = [
        '# Service evidence handoff', '',
        'Two changes are compared with a baseline. One is faster but shifts work to applicants.',
        'The other has fewer recorded completions. A separate referral exercise asks whether',
        'service completion followed a decision. These synthetic examples do not identify the same people.', '',
        '1. **complete-with-open-findings**: every requested packet replays and the baseline matches.',
        '   All three still need review. Delivery exit 0 is not approval or evidence of benefit.',
        '2. **missing-follow-up**: both effort packets still agree on the baseline. The requested',
        '   referral packet is absent, not an empty record of zero problems.',
        '3. **changed-baseline**: all three packets replay under their own plans, but one baseline',
        '   includes 15 additional seconds of waiting. The comparison fails the shared-baseline check.', '',
        'Run from this directory using the matching trusted harness. These pins are synthetic examples;',
        'in real use protect the request separately before receiving a delivery. Verify before opening',
        'review.html. Inspect the native outcomes, not just the index exit code.', '',
    ]
    for variant, expected in VARIANTS.items():
        with tempfile.TemporaryDirectory(prefix='aau-service-handoff-') as temporary:
            delivery = Path(temporary)
            request = _delivery(variant, delivery)
            pin = digest(request)
            report = create_index(request, delivery, root / variant, request_sha256=pin)
        check = verify_index(root / variant, request_sha256=pin)
        if (report != check or report['exit_code'] != expected
                or report['missing_count'] != int(variant == 'missing-follow-up')
                or report['verified_count'] != 3 - report['missing_count']
                or report['bindings'][0]['status'] != ('mismatched' if variant == 'changed-baseline' else 'matched')
                or any(row['native_exit_code'] != 1 for row in report['items'] if row['verification_status'] == 'verified')):
            raise ValueError('synthetic service handoff did not reproduce')
        guide.extend([f'Expected delivery exit: {expected}.', '', '```bash',
                      f'aau evidence-index verify {variant} --request-sha256 {pin}', '```', ''])
    with (root / 'README.md').open('x', encoding='utf-8') as stream:
        stream.write('\n'.join(guide))
