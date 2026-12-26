"""Synthetic delayed-outcome examples, not measured accuracy or authenticated adjudication."""

from pathlib import Path

from .agent_bom import digest, rendered


VARIANTS = ('complete', 'selective-review', 'late-arrival', 'conflicting',
            'reused-evidence', 'wrong-decision', 'no-reviews')


def _inputs(variant):
    if variant not in VARIANTS:
        raise ValueError('unknown_outcome_demo_variant')
    decisions = [{'decision_id': f'd-{index + 1}',
                  'decision_sha256': digest(f'Synthetic decision {index + 1}'.encode()),
                  'decided_s': 10 + index} for index in range(10)]
    plan = {'plan_version': 'aau-outcome-plan/1.0',
            'build_sha256': digest(b'Synthetic service build; no deployed system.'),
            'cohort_start_s': 0, 'cohort_end_s': 100, 'followup_s': 100,
            'cutoffs_s': [150, 300], 'decisions': decisions}
    events = [{'decision_id': row['decision_id'], 'decision_sha256': row['decision_sha256'],
               'evidence_sha256': digest(f'Synthetic review evidence {index + 1}'.encode()),
               'occurred_s': 30 + index, 'available_s': 50 + index, 'outcome': 'upheld'}
              for index, row in enumerate(decisions)]
    if variant in ('selective-review', 'late-arrival'):
        events[1]['outcome'] = 'overturned'
        if variant == 'selective-review':
            events = events[:2]
        else:
            for event in events[2:]:
                event['available_s'] = 200
    elif variant == 'conflicting':
        events.append({**events[0], 'evidence_sha256': digest(b'Synthetic conflicting review evidence'),
                       'occurred_s': 80, 'available_s': 90, 'outcome': 'overturned'})
    elif variant == 'reused-evidence':
        events[1]['evidence_sha256'] = events[0]['evidence_sha256']
    elif variant == 'wrong-decision':
        events[0]['decision_sha256'] = digest(b'A different synthetic decision, not the planned record.')
    elif variant == 'no-reviews':
        events = []
    return plan, {'format_version': 'aau-outcomes/1.0', 'events': events}


def create_demo(directory):
    from .outcome_monitor import create_pack, verify_pack

    directory = Path(directory)
    if directory.exists() or directory.is_symlink():
        raise ValueError('outcome_demo_output_already_exists')
    directory.mkdir(parents=True, exist_ok=False)
    commands = []
    for variant in VARIANTS:
        plan, outcomes = _inputs(variant)
        plan_raw, outcomes_raw = rendered(plan), rendered(outcomes)
        pins = {'plan_sha256': digest(plan_raw), 'outcomes_sha256': digest(outcomes_raw)}
        packet = directory / variant
        report = create_pack(plan_raw, outcomes_raw, packet, **pins)
        expected = int(variant != 'complete')
        if report['exit_code'] != expected or report != verify_pack(packet, **pins):
            raise ValueError('outcome_demo_result_or_replay_mismatch')
        commands.append(f'aau outcome-monitor verify {variant} --plan-sha256 {pins["plan_sha256"]} '
                        f'--outcomes-sha256 {pins["outcomes_sha256"]}  # exit {expected}')
    guide = [
        'Delayed outcomes: absent review is not a correct decision.', '',
        'All examples share ten constructed decisions at seconds 10 through 19 in cohort [0, 100).',
        'Follow-up is 100 seconds per decision. Review cutoffs are 150 and 300.',
        'Occurrence and availability are separate: a result is known only when available_s <= cutoff.', '',
        'complete: ten timely supplied upheld results are known at both cutoffs. Exit 0, not proof of accuracy.',
        'selective-review: one upheld and one overturned result; eight decisions remain unknown. Exit 1.',
        '  The reviewed-only fraction is 1/2; the whole-cohort conditional overturn count is 1..9 of 10.',
        'late-arrival: the same two results are known at 150; eight upheld results arrive at 200. Exit 1.',
        '  At 300 all ten have results, but one overturn, delayed availability and the earlier gap remain visible.',
        'conflicting: two disagreeing results for one decision leave it unknown; no latest-wins rule. Exit 1.',
        'reused-evidence: one evidence hash is assigned to two decisions; neither receives credit. Exit 1.',
        'wrong-decision: an event has the right ID but a different decision fingerprint. Exit 1.',
        'no-reviews: zero events leave all ten unknown, not ten correct decisions. Exit 1.', '',
        'These are fixed synthetic records, not actual decisions, adjudications, deployment measurements or accuracy.',
        'Upheld/overturned labels and times are supplied declarations, not authenticated facts or legal conclusions.',
        'Conditional count ranges retain unknowns; they are not confidence intervals or representative error estimates.',
        'No model, service, review process or notification is executed. No actual remedy or restored right is proved.',
        'Both pins below are example-only. Retain real cohort and outcome pins independently before use.',
        'IDs and hashes can enable linkage; inspect private evidence before sharing. Nothing is anonymized.',
        'Replay from this directory using the matching trusted harness:', '', *commands, '',
    ]
    with (directory / 'README.txt').open('x', encoding='utf-8') as stream:
        stream.write('\n'.join(guide))
    return directory
