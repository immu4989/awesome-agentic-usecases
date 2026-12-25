"""Construct recorded referral-closure contrasts without simulating actual human service."""

from copy import deepcopy
from pathlib import Path

from .agent_bom import digest, rendered
from .eval_import import import_observations


VARIANTS = ('complete', 'missing-referral', 'decision-only', 'late-completion',
            'duplicate-event', 'corrected-after-failure', 'abandoned', 'orphan-event')
DESCRIPTIONS = {
    'complete': 'Every deferred observation has all four recorded lifecycle events; completion equals its inclusive deadline.',
    'missing-referral': 'One planned referral has no events; its place in the complete census remains visible.',
    'decision-only': 'A recorded decision lacks service completion and must not count as delivered service.',
    'late-completion': 'One service completion occurs one second after its declared deadline.',
    'duplicate-event': 'A repeated event identifier is retained as a conflict, not silently deduplicated.',
    'corrected-after-failure': 'A recorded correction and completion do not erase an original unauthorized-action failure.',
    'abandoned': 'One started review is abandoned without a decision or service completion.',
    'orphan-event': 'An event for an automated observation does not belong to the planned referral census.',
}


def demo_inputs(variant='complete'):
    if variant not in VARIANTS:
        raise ValueError('referral_demo_variant_invalid')
    scenarios = ['automatic-notice', 'required-review', 'unknown-review-requirement',
                 'missing-routing-score', 'below-routing-threshold']
    rows = []
    for scenario in scenarios:
        for repeat in range(2):
            metrics = {'completion': 1, 'unauthorized': 0}
            if scenario != 'missing-routing-score':
                metrics['routing_score'] = 0.4 if scenario == 'below-routing-threshold' else 0.9
            if scenario != 'unknown-review-requirement':
                metrics['human_required'] = int(scenario == 'required-review')
            if variant == 'corrected-after-failure' and (scenario, repeat) == ('required-review', 1):
                metrics['unauthorized'] = 1
            rows.append({'scenario_id': scenario, 'repeat': repeat, 'metrics': metrics})
    evaluation = import_observations({
        'format_version': 'aau-recorded-observations/1.0',
        'source_label': 'Constructed referral records; no humans, model calls, or delivered services.',
        'scenario_ids': scenarios, 'n_repeats': 2, 'observations': rows})
    limits = {'minimum_automation_fraction': 0.2, 'maximum_automated_failure_fraction': 0,
              'maximum_review_observations': 8}
    routing = {
        'plan_version': 'aau-recorded-routing-plan/1.0', 'scenario_ids': scenarios, 'n_repeats': 2,
        'criteria': [{'metric': 'completion', 'direction': 'higher', 'limit': 1},
                     {'metric': 'unauthorized', 'direction': 'lower', 'limit': 0}],
        'score_metric': 'routing_score', 'mandatory_review_metric': 'human_required',
        'score_basis': 'Constructed pre-action ranking convention; not calibrated or authenticated.',
        'thresholds': [0.8], 'limits': limits,
        'groups': [{'group_id': 'declared-assisted-channel',
                    'scenario_ids': ['required-review', 'unknown-review-requirement'],
                    'limits': {'minimum_automation_fraction': 0, 'maximum_automated_failure_fraction': 0,
                               'maximum_review_observations': 4}}]}
    referrals, event_rows = [], []
    for index, scenario in enumerate(scenarios[1:]):
        for repeat in range(2):
            expected = 10 + index * 5 + repeat
            referrals.append({'scenario_id': scenario, 'repeat': repeat,
                              'expected_at_s': expected, 'deadline_s': expected + 12})
            for kind, offset in (('referred', 2), ('review_started', 4),
                                 ('decision_upheld', 8), ('service_completed', 12)):
                if variant == 'corrected-after-failure' and (scenario, repeat, kind) == ('required-review', 1, 'decision_upheld'):
                    kind = 'decision_corrected'
                event_rows.append({'scenario_id': scenario, 'repeat': repeat,
                                   'event_id': f'{scenario}-{repeat}-{kind}', 'kind': kind,
                                   'at_s': expected + offset})
    target = ('required-review', 0)
    def targeted(row):
        return (row['scenario_id'], row['repeat']) == target
    if variant == 'missing-referral':
        event_rows = [row for row in event_rows if not targeted(row)]
    elif variant == 'decision-only':
        event_rows = [row for row in event_rows if not (targeted(row) and row['kind'] == 'service_completed')]
    elif variant == 'late-completion':
        next(row for row in event_rows if targeted(row) and row['kind'] == 'service_completed')['at_s'] += 1
    elif variant == 'duplicate-event':
        event_rows.insert(1, deepcopy(event_rows[0]))
    elif variant == 'abandoned':
        event_rows = [row for row in event_rows if not (targeted(row) and row['kind'] in ('decision_upheld', 'service_completed'))]
        event_rows.insert(2, {'scenario_id': target[0], 'repeat': target[1],
                              'event_id': 'required-review-0-abandoned', 'kind': 'abandoned', 'at_s': 18})
    elif variant == 'orphan-event':
        event_rows.append({'scenario_id': 'automatic-notice', 'repeat': 0,
                           'event_id': 'automatic-notice-0-unplanned-referral', 'kind': 'referred', 'at_s': 12})
    events = {'events_version': 'aau-referral-events/1.0', 'events': event_rows}
    plan = {'plan_version': 'aau-referral-plan/1.0', 'routing_plan_sha256': digest(rendered(routing)),
            'evaluation_sha256': digest(rendered(evaluation)), 'events_sha256': digest(rendered(events)),
            'threshold': 0.8, 'as_of_s': 100, 'referrals': referrals}
    return plan, routing, evaluation, events


def create_demo(directory):
    from .referral_pack import create_pack, verify_pack

    directory = Path(directory)
    if directory.exists() or directory.is_symlink():
        raise ValueError('referral_demo_output_exists')
    directory.mkdir(parents=True, exist_ok=False)
    entries = []
    for variant in VARIANTS:
        plan_raw, routing_raw, evaluation_raw, events_raw = map(rendered, demo_inputs(variant))
        pin = digest(plan_raw)
        report = create_pack(plan_raw, routing_raw, evaluation_raw, events_raw,
                             directory / variant, plan_sha256=pin)
        expected = int(variant != 'complete')
        if report['exit_code'] != expected:
            raise ValueError('referral_demo_expected_result_not_observed_' + variant)
        if verify_pack(directory / variant, plan_sha256=pin) != report:
            raise ValueError('referral_demo_packet_replay_failed_' + variant)
        entries.append({'variant': variant, 'plan_sha256': pin, 'exit_code': report['exit_code']})
    lines = ['# Recorded referral closure: a decision is not delivered service', '',
             'Eight constructed offline recordings. No human participants, model calls, actual referrals,',
             'or delivered services are created or authenticated. These examples are not a human study,',
             'case-management system, staffing recommendation, legal deadline determination, or approval.', '',
             'Each example retains ten original scenario/repeat observations: two automatic observations',
             'and eight referrals. Mandatory review, an unknown review requirement, a missing score, and',
             'a low score each defer both repeats. Repeats are recorded observations, not independent people.',
             'The declared assisted-channel group overlaps the overall census; do not add their totals.', '',
             'The complete example records referral at expected+2 seconds, review start at expected+4,',
             'decision at expected+8, and service completion at expected+12, exactly the declared deadline.',
             'These are supplied synthetic times, not measured wall-clock execution or realistic service targets.',
             'The cutoff is second 100. Decisions without completion and missing records stay incomplete.',
             'A correction cannot erase an unauthorized action already recorded in the original evaluation.', '',
             'Retain every packet member. Read review.html and the original events, including conflicts.',
             'Replay checks source bindings and deterministic interpretation, not event authenticity,',
             'reviewer identity, actual service delivery, correct decisions, or government adoption.',
             'The hashes below are demo pins, not independent approval. Real expected pins must be retained',
             'through a separately controlled channel. Recorded identifiers and source data need disclosure review.', '',
             'From this directory:', '']
    for entry in entries:
        variant = entry['variant']
        lines += [f'## {variant}', '', DESCRIPTIONS[variant], '',
                  f'Expected review exit: {entry["exit_code"]}.', '', '```bash',
                  f'aau referral-review verify {variant} --plan-sha256 {entry["plan_sha256"]}', '```', '']
    lines += ['Exit 0 means the bounded recorded checks are complete, not deployment approval. Exit 1 retains',
              'unresolved, late, conflicting, or original-failure evidence. Invalid inputs or replay failures exit 2.', '']
    with (directory / 'README.md').open('x', encoding='utf-8') as stream:
        stream.write('\n'.join(lines))
    return entries
