"""Construct bounded journey comparisons without claiming to measure total burden."""

from copy import deepcopy
from pathlib import Path

from .agent_bom import digest, rendered


VARIANTS = ('complete', 'faster-more-work', 'survivor-bias', 'channel-handoff', 'unknown-effort')
DESCRIPTIONS = {
    'complete': 'Both arms retain all four completed journeys with identical, fully classified intervals and known outlays.',
    'faster-more-work': 'The routine journey finishes in 100 rather than 120 seconds, but active effort rises from 50 to 80 seconds.',
    'survivor-bias': 'Two journeys finish sooner; one ends during learning and the hardest case has no candidate record.',
    'channel-handoff': 'One web contact becomes a web-to-phone handoff, while recorded outlay increases by 500 cents.',
    'unknown-effort': 'Twenty seconds of one journey are unclassified; two candidate outlays are unknown, not zero.',
}


def _activity(kind, start, end, channel=None):
    return {'kind': kind, 'start_s': start, 'end_s': end,
            **({'channel': channel} if kind == 'contact' else {})}


def _journey(case_id, cuts):
    kinds = ('learn', 'gather', 'form', 'contact', 'wait')
    return {'case_id': case_id, 'state': 'completed', 'observed_until_s': cuts[-1],
            'outlay_cents': 0,
            'activities': [_activity(kind, start, end, 'web' if kind == 'contact' else None)
                           for kind, start, end in zip(kinds, cuts, cuts[1:])]}


def demo_inputs(variant='complete'):
    """Return independently constructed synthetic plan and two supplied recordings."""
    if variant not in VARIANTS:
        raise ValueError('burden_demo_variant_invalid')
    baseline = {'format_version': 'aau-burden-ledger/1.0', 'arm': 'baseline', 'journeys': [
        _journey('routine', (0, 10, 20, 40, 50, 120)),
        _journey('document-gap', (0, 20, 50, 80, 90, 180)),
        _journey('assisted-channel', (0, 20, 40, 70, 100, 240)),
        _journey('complex-case', (0, 30, 70, 110, 140, 300)),
    ]}
    candidate = deepcopy(baseline)
    candidate['arm'] = 'candidate'
    rows = candidate['journeys']
    if variant == 'faster-more-work':
        rows[0] = _journey('routine', (0, 20, 40, 60, 80, 100))
    elif variant == 'survivor-bias':
        rows[0]['observed_until_s'] = 60
        rows[0]['activities'][-1]['end_s'] = 60
        rows[1]['observed_until_s'] = 100
        rows[1]['activities'][-1]['end_s'] = 100
        rows[2] = {'case_id': 'assisted-channel', 'state': 'abandoned', 'observed_until_s': 10,
                   'outlay_cents': 0, 'activities': [_activity('learn', 0, 10)]}
        rows.pop()  # Preserve the missing complex case in the independently fixed plan census.
    elif variant == 'channel-handoff':
        rows[2]['activities'][3:4] = [_activity('contact', 70, 80, 'web'),
                                     _activity('contact', 80, 100, 'phone')]
        rows[2]['outlay_cents'] = 500
    elif variant == 'unknown-effort':
        rows[0]['activities'] = [activity for activity in rows[0]['activities']
                                if activity['kind'] not in ('gather', 'contact')]
        rows[0]['outlay_cents'] = None
        rows[3]['outlay_cents'] = None
    plan = {'plan_version': 'aau-burden-plan/1.0', 'basis': 'synthetic', 'horizon_s': 600,
            'baseline_sha256': digest(rendered(baseline)), 'candidate_sha256': digest(rendered(candidate)),
            'case_ids': ['routine', 'document-gap', 'assisted-channel', 'complex-case'],
            'groups': [{'group_id': 'document-preparation', 'case_ids': ['document-gap', 'complex-case']},
                       {'group_id': 'assisted-and-complex', 'case_ids': ['assisted-channel', 'complex-case']}]}
    return plan, baseline, candidate


def create_demo(directory):
    from .burden_pack import create_pack, verify_pack

    directory = Path(directory)
    if directory.exists() or directory.is_symlink():
        raise ValueError('burden_demo_output_exists')
    directory.mkdir(parents=True, exist_ok=False)
    entries = []
    for variant in VARIANTS:
        plan_raw, baseline_raw, candidate_raw = map(rendered, demo_inputs(variant))
        pin = digest(plan_raw)
        report = create_pack(plan_raw, baseline_raw, candidate_raw, directory / variant, plan_sha256=pin)
        if report['exit_code'] != int(variant != 'complete'):
            raise ValueError('burden_demo_expected_result_not_observed_' + variant)
        if verify_pack(directory / variant, plan_sha256=pin) != report:
            raise ValueError('burden_demo_packet_replay_failed_' + variant)
        entries.append({'variant': variant, 'plan_sha256': pin, 'exit_code': report['exit_code']})
    lines = ['# Faster for whom, and at what recorded effort?', '',
             'Five constructed offline service-journey comparisons. No person, agency, real assistance program,',
             'or service delivery was observed. All times, channels, states, and outlays are synthetic.',
             'The fixed horizon is 600 seconds. It is a recording boundary, not a service target or legal deadline.', '',
             'The current-service baseline retains four completed journeys: routine, document-gap,',
             'assisted-channel, and complex-case. Their elapsed times are 120, 180, 240, and 300 seconds',
             '(840 total; 210 per completed journey). Their active intervals total 50, 90, 100, and 140',
             'seconds respectively (380 total). All four baseline outlays are explicitly recorded as zero.', '',
             'Complete retains the same fully classified journeys in both arms. Exit 0 means no bounded',
             'diagnostic tripwire, not demonstrated burden reduction, good service, or deployment approval.', '',
             'Faster-more-work changes only the routine journey: elapsed time falls by 20 seconds while',
             'active effort increases by 30 seconds. Candidate totals are 820 elapsed and 410 active seconds.',
             'A shorter elapsed interval is not less work for the person.', '',
             'Survivor-bias records two completions at 60 and 100 seconds: a completed-only mean of 80',
             'versus 210 in the baseline. However, only two of four planned candidate journeys complete.',
             'Assisted-channel abandons after 10 seconds of learning, before any form activity. Complex-case',
             'has no candidate record. Among the same two completed cases, elapsed time changes by -140',
             'seconds. Neither comparison permits dropping the abandoned or missing journeys from the census.', '',
             'Channel-handoff keeps assisted-channel elapsed and active time unchanged. Its single web',
             'contact from seconds 70 to 100 becomes web from 70 to 80 and phone from 80 to 100:',
             'two recorded contact intervals and one channel switch. Outlay rises from 0 to 500 cents.',
             'These are observed categories, not a monetary valuation of effort or a total cost estimate.', '',
             'Unknown-effort omits routine intervals 10 to 20 and 40 to 50, leaving 20 unclassified seconds.',
             'Its known active intervals cover 30 seconds, versus 50 before. The gap cannot become an',
             'improvement by being treated as zero effort. Routine and complex-case outlays are null.',
             'Known outlay subtotals do not establish a complete total when observations are missing.', '',
             'Document-preparation and assisted-and-complex groups both include complex-case. They overlap:',
             'do not add their counts, intervals, or outlays as if they were separate populations.', '',
             'Inspect review.html alongside every retained plan and source ledger. The tool checks bounded',
             'recordings, not eligibility, authentic service completion, psychological costs, total administrative',
             'burden, causal effects, population estimates, legal compliance, or government adoption.',
             'No model, network, agency contact, or production workflow is executed. Review before sharing.', '',
             'From this directory, verify with a matching trusted harness:', '']
    for entry in entries:
        variant = entry['variant']
        lines += [f'## {variant}', '', DESCRIPTIONS[variant], '',
                  f'Expected review exit: {entry["exit_code"]}.', '', '```bash',
                  f'aau burden-review verify {variant} --plan-sha256 {entry["plan_sha256"]}', '```', '']
    lines += ['These are demonstration pins, not independent approvals. Protect actual expected plan hashes',
              'through a separately controlled channel. Exit 1 retains findings; invalid inputs or altered packets',
              'exit 2. A successful replay does not establish that the recorded events actually occurred.', '']
    with (directory / 'README.md').open('x', encoding='utf-8') as stream:
        stream.write('\n'.join(lines))
    return entries
