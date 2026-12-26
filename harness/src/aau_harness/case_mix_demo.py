"""Synthetic case-mix comparisons: an easier cohort can hide worsening cells."""

from pathlib import Path
import tempfile

from .agent_bom import digest, rendered
from .coverage_review import coverage_payloads, create_coverage_pack, verify_coverage_pack
from .eval_import import import_observations


VARIANTS = ('reversal', 'stable-mix', 'missing-cell', 'unclassified', 'incomplete',
            'masked-regression')


def _arm(arm, cells, variant):
    items, observations = [], []
    for channel, count, successes in cells:
        for index in range(count):
            identity = f'{arm}-{channel}-{index:03}'
            items.append({'scenario_id': identity,
                          'scenario_sha256': digest(('Synthetic scenario contents: ' + identity).encode()),
                          'attributes': {'channel': channel}})
            for repeat in range(2):
                # A failed case still passes one repeat and always passes completion.
                # Counting successes requires every required metric on both repeats.
                metrics = {'completion': 1, 'authorization': int(index < successes or repeat == 0)}
                if arm == 'candidate' and variant == 'incomplete' and len(observations) == 1:
                    del metrics['authorization']
                observations.append({'scenario_id': identity, 'repeat': repeat, 'metrics': metrics})
    if arm == 'candidate' and variant == 'unclassified':
        items[0]['attributes']['channel'] = None
    inventory = {'inventory_version': 'aau-coverage-inventory/1.0',
                 'source_label': 'Constructed case identities and channel annotations only.', 'items': items}
    recording = {'format_version': 'aau-recorded-observations/1.0',
                 'source_label': 'Constructed binary scores; no model or service was executed.',
                 'scenario_ids': [item['scenario_id'] for item in items], 'n_repeats': 2,
                 'evaluation_context': {'context_version': 'aau-evaluation-context/1.0',
                     'config_sha256': digest(('Synthetic configuration: ' + arm).encode()),
                     'scenario_sha256': {item['scenario_id']: item['scenario_sha256'] for item in items},
                     'scoring_sha256': {name: digest(('Synthetic fixed scoring: ' + name).encode())
                                        for name in ('completion', 'authorization')}},
                 'observations': observations}
    return inventory, import_observations(recording)


def example_inputs(variant='reversal'):
    """Return one plan and both native inventory/evaluation pairs, without writing files."""
    if variant not in VARIANTS:
        raise ValueError('unknown_case_mix_demo_variant')
    plan = {'plan_version': 'aau-coverage-plan/1.0',
            'purpose': 'Constructed channel-mixture comparison; not measured government service performance.',
            'dimensions': {'channel': ['self-service', 'assisted']}, 'minimum_cases': 10,
            'minimum_complete_repeats': 2, 'required_metrics': ['completion', 'authorization'],
            'cell_overrides': []}
    baseline = [('self-service', 10, 9), ('assisted', 100, 40)]
    candidate = {'reversal': [('self-service', 100, 80), ('assisted', 10, 3)],
                 'masked-regression': [('self-service', 10, 8), ('assisted', 100, 80)],
                 'missing-cell': [('self-service', 100, 80)]}.get(
                     variant, [('self-service', 10, 9), ('assisted', 100, 50)])
    return plan, *_arm('baseline', baseline, variant), *_arm('candidate', candidate, variant)


def create_demo(directory):
    from .case_mix import create_pack, verify_pack

    directory = Path(directory)
    if directory.exists() or directory.is_symlink():
        raise ValueError('case_mix_demo_output_already_exists')
    directory.mkdir(parents=True, exist_ok=False)
    commands = []
    for variant in VARIANTS:
        plan, baseline_inventory, baseline_evaluation, candidate_inventory, candidate_evaluation = example_inputs(variant)
        plan_raw = rendered(plan)
        plan_pin = digest(plan_raw)
        request = {'request_version': 'aau-case-mix-request/1.0', 'plan_sha256': plan_pin,
                   'weights': [{'coordinates': {'channel': channel}, 'weight': 1}
                               for channel in ('self-service', 'assisted')]}
        with tempfile.TemporaryDirectory(prefix='aau-case-mix-demo-') as temporary:
            work = Path(temporary)
            for arm, inventory, evaluation in (
                    ('baseline', baseline_inventory, baseline_evaluation),
                    ('candidate', candidate_inventory, candidate_evaluation)):
                inventory_raw, evaluation_raw = rendered(inventory), rendered(evaluation)
                request[arm] = {'inventory_sha256': digest(inventory_raw),
                                'evaluation_sha256': digest(evaluation_raw)}
                native, _ = coverage_payloads(plan_raw, inventory_raw, evaluation_raw, plan_sha256=plan_pin)
                created = create_coverage_pack(plan_raw, inventory_raw, evaluation_raw, work / arm,
                                               plan_sha256=plan_pin)
                if native != created or native != verify_coverage_pack(work / arm, plan_sha256=plan_pin):
                    raise ValueError('case_mix_demo_native_replay_mismatch')
            request_raw = rendered(request)
            pin = digest(request_raw)
            packet = directory / variant
            report = create_pack(request_raw, work / 'baseline', work / 'candidate', packet, request_sha256=pin)
            expected = int(variant != 'stable-mix')
            if report['exit_code'] != expected or report != verify_pack(packet, request_sha256=pin):
                raise ValueError('case_mix_demo_result_or_replay_mismatch')
        commands.append(f'aau case-mix verify {variant} --request-sha256 {pin}  # expected exit {expected}')
    guide = [
        'A better aggregate can hide worsening results in every declared channel.', '',
        'All case identities, scores, classifications, context fingerprints and weights are constructed.',
        'No model, public service, representative sample or government evaluation was executed.',
        'Each packet retains two real native coverage packets and the pinned comparison request.', '',
        'One case counts once. Every required metric must equal 1 on both recorded repeats for success.',
        'Every constructed failed case passes the first repeat and the completion metric on both repeats,',
        'but fails authorization on the second repeat. A completion mean or any-pass count is not success.',
        'Both arms use the same scoring fingerprints, grid, repeat requirement and equal channel weights.', '',
        'Baseline in every variant: self-service 9/10; assisted 40/100; raw success 49/110 (44.55%);',
        'fixed 50/50 reference-mixture index 65%. The two arms have different case identities.', '',
        'reversal (exit 1): candidate self-service 80/100 and assisted 3/10. Raw success rises to',
        '83/110 (75.45%), while both cell rates fall by 10 percentage points and the fixed index falls',
        'to 55%. Both native coverage reports meet their floors; coverage is not performance.', '',
        'stable-mix (exit 0): candidate self-service 9/10 and assisted 50/100. Raw success is 59/110;',
        'the fixed index is 70%. Neither cell regresses. Existing observed failures still remain failures.', '',
        'missing-cell (exit 1): candidate has only self-service, 80/100. The absent assisted cell retains',
        'half the reference weight; do not renormalize it away or claim an exact fixed-mixture index.', '',
        'unclassified (exit 1): stable-mix scores, but one candidate channel is null. Its classification',
        'is unknown, not assigned to the more favorable cell or dropped from the evidence.', '',
        'incomplete (exit 1): stable-mix inputs, but one authorization score is missing on repeat 1.',
        'A recorded completion and another passing repeat do not supply the missing measurement.', '',
        'masked-regression (exit 1): candidate self-service 8/10 and assisted 80/100. Raw success rises',
        'to 88/110 (80%) and the fixed index to 80%, but self-service regresses from 90% to 80%.',
        'An improved aggregate or standardized index must not erase a cell-level regression.', '',
        'Open each review.html locally and inspect the retained native reports and raw inputs.',
        'The index describes a supplied reference mixture, not actual population risk, representativeness,',
        'causal improvement, fairness, accreditation, adoption or deployment approval. Classification,',
        'scoring and weight validity still require independent domain review; hashes cannot establish them.',
        'Exit 0 means no enumerated diagnostic gaps, not that every case passed or a system was approved.',
        'Exit 1 is a valid adverse diagnostic; exit 2 indicates invalid controls, inputs or replay.',
        'Do not chain these commands with && because five deliberately return exit 1.',
        'Replay from this directory with the matching trusted harness and these demo-only pins:', '',
        *commands, '',
        'For real evidence, independently retain the reviewed request pin before receiving a packet.',
        'Do not choose weights after seeing results. Raw inputs may be sensitive; nothing is sanitized,',
        'uploaded or authorized for sharing by this demonstration.', '',
    ]
    with (directory / 'README.txt').open('x', encoding='utf-8') as stream:
        stream.write('\n'.join(guide))
    return directory
