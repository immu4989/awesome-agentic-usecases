"""Fixed public teaching comparisons. Never discover or publish a local input."""
from aau_harness.agent_bom import digest, rendered


# For each workload: candidate and comparator (assigned, successes, unknown).
EXAMPLES = {
    'reversal': ('The lead reverses', ((80, 72, 0), (20, 19, 0)), ((20, 4, 0), (80, 24, 0))),
    'missing': ('Five unknown outcomes', ((80, 72, 0), (20, 19, 0)), ((20, 4, 5), (80, 24, 0))),
    'gap': ('No candidate evidence on complex cases', ((100, 90, 0), (20, 19, 0)),
            ((0, 0, 0), (80, 24, 0))),
    'hidden-loss': ('A gain hides a loss', ((50, 45, 0), (50, 40, 0)), ((50, 10, 0), (50, 12, 0))),
    'consistent': ('A lead in both workloads', ((50, 46, 0), (50, 41, 0)), ((50, 21, 0), (50, 16, 0))),
}


def example(name):
    _, routine, complex_cases = EXAMPLES[name]
    roster, records, membership = [], [], []
    for label, cells in [('routine', routine), ('complex', complex_cases)]:
        for arm, (assigned, successes, missing) in zip(('candidate', 'comparator'), cells):
            for i in range(assigned):
                unit = f'example-{len(roster) + 1:03d}'
                outcome = 'success' if i < successes else 'missing' if i >= assigned - missing else 'failure'
                roster.append({'unit_id': unit, 'assigned': arm})
                membership.append({'unit_id': unit, 'group': label})
                records.append({'unit_id': unit, 'outcome': outcome, 'received': arm})
    scope = {'outcome_definition_sha256': digest(b'Synthetic request fulfilled by day 30'), 'follow_up_days': 30}
    plan = rendered({'plan_version': 'aau-pilot-plan/1.0', **scope, 'assignments': roster})
    ledger = rendered({'ledger_version': 'aau-pilot-ledger/1.0', 'plan_sha256': digest(plan), **scope,
                       'observations': records})
    strata = rendered({'strata_version': 'aau-pilot-strata/1.0', 'plan_sha256': digest(plan),
                       'groups': ['complex', 'routine'], 'membership': membership})
    return {'plan': plan, 'ledger': ledger, 'strata': strata}
