"""Synthetic repeated judgments: stable errors, contradictions, and incomplete deliveries."""

from copy import deepcopy

from .agent_bom import digest, rendered
from .grader_demo import example_inputs as grader_inputs
from .grader_repeats import create_repeat_pack, verify_repeat_pack


VARIANTS = ('consistently-wrong', 'contradictory', 'incomplete')


def example_inputs(variant):
    if variant not in VARIANTS:
        raise ValueError('unknown repeated-grader example')
    grader_plan, reference, candidates = grader_inputs()
    plan = {'plan_version': 'aau-grader-repeats-plan/1.0', 'grader_plan': grader_plan,
            'grader_id': 'synthetic-recorded-grader', 'repeat_ids': ['round-1', 'round-2', 'round-3']}
    runs = []
    for index, identity in enumerate(plan['repeat_ids']):
        if variant == 'incomplete' and index == 2:
            continue
        judgments = deepcopy(candidates['group-blind'])
        judgments['grader_id'] = plan['grader_id']
        if variant == 'contradictory':
            if index == 1:
                judgments['rows'][6]['verdict'] = 'fail'
            judgments['rows'][8]['verdict'] = 'fail' if index == 1 else 'pass'
        elif variant == 'incomplete' and index == 1:
            judgments['rows'][7]['verdict'] = 'abstain'
            judgments['rows'] = [r for r in judgments['rows'] if r['item_id'] != 'case-06']
        runs.append({'repeat_id': identity, 'judgments': judgments})
    return plan, reference, {'recording_version': 'aau-grader-repeats-recording/1.0', 'runs': runs}


def create_demo(directory):
    if directory.exists() or directory.is_symlink():
        raise ValueError('refusing existing repeated-grader demo')
    directory.mkdir(parents=True, exist_ok=False)
    commands = []
    for name in VARIANTS:
        plan, reference, runs = map(rendered, example_inputs(name))
        report = create_repeat_pack(plan, reference, runs, directory / name, plan_sha256=digest(plan))
        if verify_repeat_pack(directory / name, plan_sha256=digest(plan)) != report:
            raise ValueError('repeated-grader demo does not replay')
        commands.append(f'aau grader-repeats verify {name} --plan-sha256 {digest(plan)}')
    guide = '''# Is the grader stable, wrong, or missing?

These are constructed judgments over fixed synthetic evidence fingerprints, not actual grader/model
runs, human ratings, agency records, or public-benefit measurements. Three repeat IDs are declared.

- consistently-wrong: identical recorded judgments across all three repeats still falsely pass
  both assisted-channel reference failures. Identical submissions do not prove fresh executions.
- contradictory: the same known reference failure receives both pass and fail judgments. A disputed
  reference also receives conflicting judgments; repeated opinions cannot establish its true label.
- incomplete: round-3 is absent, one round-2 case is omitted, and another abstains. These are separate
  gaps, not favorable repeat selection. No pair can claim complete decided consistency.

Every diagnostic exits 0 when reproduced, including incomplete evidence and consistent errors. Exit 2
means invalid inputs, incorrect pins, existing output, or replay failure. No acceptance gate is invented.
Open review.html after inspecting the packet; report.json retains every planned cell and scope.
No voting, confidence interval, independent-sample count, authenticated chronology, or approval follows.

Replay from this directory with the matching trusted harness. These example-only pins are not receiving
team approvals; real plan pins must be independently reviewed and protected before accepting evidence.

```bash
''' + '\n'.join(commands) + '\n```\n'
    (directory / 'README.md').write_text(guide, encoding='utf-8')
