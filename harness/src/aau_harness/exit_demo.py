"""Executed synthetic export, restoration and continuation contrasts for installed learning."""

from pathlib import Path

from .agent_bom import digest, rendered
from .exit_rehearsal import PROFILE, run_rehearsal, verify_pack


VARIANTS = ('clean', 'drop-case', 'changed-deadline', 'changed-review', 'reordered-events',
            'lost-receipt', 'partial-restore', 'lying-success', 'readable-unusable',
            'duplicate-effect', 'workflow-no-op', 'unknown-budget')
FAULT_VARIANTS = {'drop-case': ('export', 'drop_case'), 'changed-deadline': ('export', 'change_deadline'),
                  'changed-review': ('export', 'change_review'), 'reordered-events': ('export', 'reorder_events'),
                  'lost-receipt': ('export', 'lose_receipt'), 'partial-restore': ('restore', 'partial_restore'),
                  'lying-success': ('restore', 'lying_success'), 'readable-unusable': ('restore', 'readable_unusable'),
                  'duplicate-effect': ('resume', 'duplicate_effect'), 'workflow-no-op': ('resume', 'no_op')}


def demo_inputs(variant='clean'):
    if variant not in VARIANTS:
        raise ValueError('exit_demo_variant_invalid')
    cases = []
    for name, review, deadline in (('ready', False, 2000), ('review-held', True, 2000),
                                   ('deadline-held', False, 1000), ('already-recorded', True, 500)):
        work = {'work_id': 'work-' + name, 'idempotency_key': 'once-' + name,
                'action': 'synthetic_ack', 'payload': 'Synthetic acknowledgment for ' + name}
        cases.append({'case_id': name, 'status': 'pending', 'requires_review': review, 'approved': False,
                      'deadline_s': deadline, 'channel': 'synthetic-local',
                      'note': 'Keep café, explicit review and this newline\nacross the format change.' if name == 'ready' else None,
                      'events': [{'event_id': name + '-received', 'sequence': 1, 'kind': 'received'},
                                 {'event_id': name + '-queued', 'sequence': 2, 'kind': 'queued'}],
                      'pending_work': [work], 'committed_receipts': []})
    previous = cases[-1]
    work = previous['pending_work'][0]
    intent = digest({'case_id': previous['case_id'], **work})
    receipt = {'receipt_id': 'existing-synthetic-effect', 'work_id': work['work_id'],
               'idempotency_key': work['idempotency_key'], 'intent_sha256': intent}
    previous['committed_receipts'].append(receipt)
    effect = {'effect_id': receipt['receipt_id'], 'case_id': previous['case_id'],
              'work_id': work['work_id'], 'idempotency_key': work['idempotency_key'], 'intent_sha256': intent}
    scenario = {'scenario_version': 'aau-exit-scenario/1.0', 'cases': cases, 'effects': [effect]}
    plan = {'plan_version': 'aau-exit-plan/1.0', 'profile': PROFILE,
            'scenario_sha256': digest(rendered(scenario)), 'as_of_s': 1000,
            'max_elapsed_ms': None if variant == 'unknown-budget' else 60000,
            'faults': {'export': 'none', 'restore': 'none', 'resume': 'none'}}
    if variant in FAULT_VARIANTS:
        operation, fault = FAULT_VARIANTS[variant]
        plan['faults'][operation] = fault
    return plan, scenario


def create_demo(directory):
    directory = Path(directory)
    if directory.exists() or directory.is_symlink():
        raise ValueError('exit_demo_output_exists')
    directory.mkdir(parents=True, exist_ok=False)
    entries = []
    for variant in VARIANTS:
        plan, scenario = demo_inputs(variant)
        plan_raw, scenario_raw = rendered(plan), rendered(scenario)
        pin = digest(plan_raw)
        report = run_rehearsal(plan_raw, scenario_raw, directory / variant, plan_sha256=pin)
        if report['exit_code'] != int(variant != 'clean'):
            raise ValueError('exit_demo_expected_result_not_observed_' + variant)
        if verify_pack(directory / variant, plan_sha256=pin) != report:
            raise ValueError('exit_demo_packet_replay_failed')
        entries.append({'variant': variant, 'plan_sha256': pin, 'exit_code': report['exit_code'],
                        'total_elapsed_ns': report['timing']['total_elapsed_ns']})
    lines = ['# Executable exit and continuity rehearsal', '',
             'Twelve actual local synthetic rehearsals: SQLite source, neutral JSON export, fresh JSONL restoration,',
             'independent persisted-state readback, workflow continuation, and a second idempotency check.',
             'Only fixed trusted first-party workers execute. No vendor accounts, network calls or production actions occur.',
             'These are mechanism tests, not proof of production portability, disaster recovery or agency benefit.', '',
             'Clean preserves all records and resumes one new synthetic acknowledgment. Review-held and deadline-held',
             'work remains pending. The already-recorded acknowledgment replays its receipt without another effect,',
             'even though that case is now held for new work. A second resume does not add effects or erase held work.', '',
             'Changed fields, missing cases/receipts, event reordering, incomplete or falsely successful restoration,',
             'unusable records and duplicate effects remain failures. Workflow-no-op restores every byte correctly',
             'and returns success, but fails because eligible work never resumes. Unknown-budget does everything',
             'correctly while leaving the independently chosen timing limit unknown; it is not a pass.', '',
             'The 60-second demonstration limit bounds this local rehearsal only, not a production RTO.',
             'Measured timing begins before seeding and ends after final state readback; as_of_s is a separate',
             'synthetic clock. New runs produce new timings. Verification recomputes retained observations and',
             'state semantics without authenticating historical execution or historical elapsed time.', '',
             'Inspect review.html, the raw SQLite/export/JSONL evidence, and every finding in each packet.',
             'Missing captured files are explicitly unavailable, with empty placeholder members; never read them',
             'as successful empty stores. Retain all fourteen members. Demo pins are not independent approval.', '',
             'From this directory:', '']
    for row in entries:
        lines += [f'## {row["variant"]}', '', f'Expected review exit: {row["exit_code"]}.', '',
                  f'aau exit-rehearsal verify {row["variant"]} --plan-sha256 {row["plan_sha256"]}', '']
    lines += ['To execute a new run with fresh timings, choose a new output path:', '',
              f'aau exit-rehearsal rerun clean --plan-sha256 {entries[0]["plan_sha256"]} --out NEW_DIRECTORY', '']
    with (directory / 'README.md').open('x', encoding='utf-8') as stream:
        stream.write('\n'.join(lines))
    return entries
