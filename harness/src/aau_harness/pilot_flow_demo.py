"""Synthetic pilot handoffs: the same assigned population can tell a different story."""

from .agent_bom import digest, rendered
from .pilot_flow import create_pack, verify_pack


EXAMPLES = {
    'attrition': '8 of 10 observed looks better than 12 of 20. Where are the other ten?',
    'complete': 'All outcomes recorded: 16 of 20 versus 12 of 20. Still not a causal estimate.',
    'crossover': 'Two people switched routes and one used neither. Keep their observed outcomes.',
    'no-follow-up': 'No outcomes in either arm. Missing is not zero successes out of zero.',
    'reversal': 'Complete follow-up shows fewer successes in the candidate arm.',
    'unequal': 'Different arm sizes, a missing row, unknown uptake and an explicit missing outcome.',
}


def inputs(name):
    if name not in EXAMPLES:
        raise ValueError('unknown_pilot_example')
    assignments, rows = [], []
    for arm, count, successes in (
            ('candidate', 3 if name == 'unequal' else 20,
             {'attrition': 8, 'reversal': 9, 'unequal': 2}.get(name, 16)),
            ('comparator', 5 if name == 'unequal' else 20, 3 if name == 'unequal' else 12)):
        for i in range(count):
            unit = f'unit-{len(assignments) + 1:03d}'
            assignments.append({'unit_id': unit, 'assigned': arm})
            if name == 'no-follow-up' or (name == 'unequal' and arm == 'candidate' and i == 2):
                continue
            received = arm
            outcome = 'success' if i < successes else 'failure'
            if name == 'attrition' and arm == 'candidate' and i >= 10:
                received, outcome = 'none', 'missing'
            if name == 'crossover':
                if i == 0:
                    received = 'comparator' if arm == 'candidate' else 'candidate'
                if i == 1 and arm == 'candidate':
                    received = 'none'
            if name == 'unequal' and arm == 'comparator' and i == 4:
                received, outcome = 'unknown', 'missing'
            rows.append({'unit_id': unit, 'received': received, 'outcome': outcome})
    scope = {'outcome_definition_sha256': digest(b'Synthetic service request resolved within 30 days'),
             'follow_up_days': 30}
    plan = rendered({'plan_version': 'aau-pilot-plan/1.0', **scope, 'assignments': assignments})
    return plan, rendered({'ledger_version': 'aau-pilot-ledger/1.0', 'plan_sha256': digest(plan),
                           **scope, 'observations': rows})


def create_demo(directory):
    if directory.exists() or directory.is_symlink():
        raise ValueError('output_already_exists')
    directory.mkdir(parents=True)
    controls = {}
    lines = ['Pilot outcomes by original assignment | Synthetic examples',
             'Start with attrition/review.html, then compare complete/review.html.',
             'From this directory, replay each packet below. An exit of 1 keeps review flags visible.',
             'These example hashes are not independent controls for real evidence.', '']
    for name, lesson in EXAMPLES.items():
        plan, ledger = inputs(name)
        pins = {'plan_sha256': digest(plan), 'ledger_sha256': digest(ledger)}
        controls[name] = pins
        packet = directory / name
        create_pack(plan, ledger, packet, **pins)
        report = verify_pack(packet, **pins)
        if report['exit_code'] != int(name != 'complete'):
            raise ValueError('unexpected_pilot_demo_result')
        lines.extend([f"{name}/review.html (exit {report['exit_code']}) | {lesson}",
                      f"aau pilot-flow verify {name} --plan-sha256 {pins['plan_sha256']} "
                      f"--ledger-sha256 {pins['ledger_sha256']}", ''])
    for name, data in [('controls.json', rendered(controls)), ('README.txt', '\n'.join(lines).encode())]:
        with (directory / name).open('xb') as stream:
            stream.write(data)
