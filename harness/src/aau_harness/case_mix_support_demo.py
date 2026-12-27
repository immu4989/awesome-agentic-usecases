"""Same observed change, different sample support. Constructed data only."""

from pathlib import Path
from tempfile import TemporaryDirectory

from .agent_bom import digest, rendered
from .case_mix import create_pack as create_comparison
from .case_mix_demo import _arm
from .coverage_review import create_coverage_pack


CHANNELS = ('self-service', 'assisted')
# Observed cases per channel and arm, declared horizon, design, expected status.
EXAMPLES = {
    'small': (10, 10, 'declared_iid_fixed_horizon', 'inconclusive'),
    'large': (200, 200, 'declared_iid_fixed_horizon', 'conditional_increase'),
    'fixed-benchmark': (200, 200, 'fixed_benchmark', 'inference_withheld'),
    'stopped-early': (10, 200, 'declared_iid_fixed_horizon', 'inference_withheld'),
}


def _plan(coverage_pin, horizon, design):
    return rendered({
        'plan_version': 'aau-case-mix-support-plan/1.0',
        'coverage_plan_sha256': coverage_pin,
        'sampling_design': design,
        'sampling_basis': ('Constructed teaching example. The sampling design is hypothetical: '
                           'no people were sampled and no system was evaluated.'),
        'family_error_probability': '0.05',
        'sample_sizes': [{'coordinates': {'channel': name}, 'weight': 1,
                          'baseline': horizon, 'candidate': horizon} for name in CHANNELS],
    })


def _comparison(work, coverage, n):
    request = {'request_version': 'aau-case-mix-request/1.0', 'plan_sha256': digest(coverage),
               'weights': [{'coordinates': {'channel': name}, 'weight': 1} for name in CHANNELS]}
    for arm, successes in (('baseline', n // 2), ('candidate', 4 * n // 5)):
        cells = [(name, n, successes) for name in CHANNELS]
        inventory, evaluation = (rendered(part) for part in _arm(arm, cells, 'stable-mix'))
        create_coverage_pack(coverage, inventory, evaluation, work / arm, plan_sha256=digest(coverage))
        request[arm] = {'inventory_sha256': digest(inventory), 'evaluation_sha256': digest(evaluation)}
    raw = rendered(request)
    create_comparison(raw, work / 'baseline', work / 'candidate', work / 'packet', request_sha256=digest(raw))
    return work / 'packet', digest(raw)


def create_demo(directory):
    from .case_mix_support import create_pack, verify_pack

    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    coverage = rendered({'plan_version': 'aau-coverage-plan/1.0',
                         'purpose': 'Synthetic sample support comparison, not a real service evaluation.',
                         'dimensions': {'channel': list(CHANNELS)}, 'minimum_cases': 10,
                         'minimum_complete_repeats': 2, 'required_metrics': ['completion', 'authorization'],
                         'cell_overrides': []})
    lines = [
        'Does the same 30-point rise always support the same conclusion?', '',
        'Open each review.html. Both channels rise from 50% to 80% in every example.',
        'Each case has two repeats and counts once. All data are constructed, not sampled.',
        'Small and large are separate hypothetical studies, not sequential looks at one study.',
        'No model or real service was tested; no approval or causal benefit is established.', '',
        'small: 5/10 to 8/10 per channel. The interval includes zero; not equivalence.',
        'large: 100/200 to 160/200. The interval is positive under the declared assumptions.',
        'fixed-benchmark: same data as large. A fixed benchmark does not support population inference.',
        'stopped-early: same data as small but 200 planned per cell. Do not reduce the declared horizon.',
        '', 'Replay from this directory. These local hashes are for the synthetic exercise only.',
        'In real use, retain the design pin before sampling and the evidence pin separately on receipt.', '',
    ]
    with TemporaryDirectory(prefix='aau-sample-support-') as scratch:
        packets = {}
        for name, (size, horizon, design, status) in EXAMPLES.items():
            plan = _plan(digest(coverage), horizon, design)
            if size not in packets:
                packets[size] = _comparison(Path(scratch) / str(size), coverage, size)
            packet, request_pin = packets[size]
            pins = {'plan_sha256': digest(plan), 'request_sha256': request_pin}
            target = directory / name
            report = create_pack(plan, packet, target, **pins)
            expected = int(status != 'conditional_increase')
            if (report['status'] != status or report['exit_code'] != expected
                    or verify_pack(target, **pins) != report):
                raise ValueError('sample_support_demo_replay_failed')
            lines.append(f'aau case-mix-support verify {name} --plan-sha256 {digest(plan)} '
                         f'--request-sha256 {request_pin}  # expected exit {expected}')
    with (directory / 'README.txt').open('x', encoding='utf-8', newline='\n') as stream:
        stream.write('\n'.join(lines) + '\n')
