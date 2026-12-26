"""Construct pinned outcome-history revisions without authenticating temporal claims."""

from copy import deepcopy
from pathlib import Path
import tempfile

from .agent_bom import digest, rendered
from .outcome_demo import _inputs as monitor_inputs
from .outcome_monitor import create_pack as monitor_create, verify_pack as monitor_verify


VARIANTS = ('reordered', 'later-arrivals', 'removed-overturn', 'backfilled',
            'offsetting-changes', 'changed-evidence')


def _inputs(variant):
    if variant not in VARIANTS:
        raise ValueError('unknown_outcome_revision_demo_variant')
    initial = 'complete' if variant in ('reordered', 'changed-evidence') else 'selective-review'
    plan, before = monitor_inputs(initial)
    after = deepcopy(before)
    if variant == 'reordered':
        after['events'].reverse()
    elif variant in ('later-arrivals', 'backfilled'):
        after_plan, after = monitor_inputs('late-arrival')
        if after_plan != plan:
            raise ValueError('outcome_revision_demo_requires_one_fixed_plan')
        if variant == 'backfilled':
            for index, event in enumerate(after['events'][2:], 2):
                event['available_s'] = 50 + index
    elif variant == 'removed-overturn':
        after['events'].pop(1)
    elif variant == 'offsetting-changes':
        after['events'][0]['outcome'], after['events'][1]['outcome'] = 'overturned', 'upheld'
    elif variant == 'changed-evidence':
        after['events'][0]['evidence_sha256'] = digest(b'Replaced synthetic review evidence; no actual correction.')
    return plan, before, after


def create_demo(directory):
    from .outcome_revision import create_pack, verify_pack

    directory = Path(directory)
    if directory.exists() or directory.is_symlink():
        raise ValueError('outcome_revision_demo_output_already_exists')
    directory.mkdir(parents=True, exist_ok=False)
    commands = []
    for variant in VARIANTS:
        plan, before, after = _inputs(variant)
        plan_raw = rendered(plan)
        plan_pin = digest(plan_raw)
        logs = {'before': rendered(before), 'after': rendered(after)}
        request_raw = rendered({'request_version': 'aau-outcome-revision-request/1.0',
                               'plan_sha256': plan_pin, 'before_sha256': digest(logs['before']),
                               'after_sha256': digest(logs['after']), 'through_s': 150})
        request_pin = digest(request_raw)
        with tempfile.TemporaryDirectory(prefix='aau-outcome-revision-demo-') as temporary:
            work = Path(temporary)
            for side, raw in logs.items():
                pins = {'plan_sha256': plan_pin, 'outcomes_sha256': digest(raw)}
                native = monitor_create(plan_raw, raw, work / side, **pins)
                if native != monitor_verify(work / side, **pins):
                    raise ValueError('outcome_revision_demo_native_replay_mismatch')
            packet = directory / variant
            report = create_pack(request_raw, work / 'before', work / 'after', packet,
                                 request_sha256=request_pin)
            expected = int(variant != 'reordered')
            if report['exit_code'] != expected or report != verify_pack(packet, request_sha256=request_pin):
                raise ValueError('outcome_revision_demo_result_or_replay_mismatch')
        commands.append(f'aau outcome-revision verify {variant} --request-sha256 {request_pin}  # exit {expected}')
    guide = [
        'Did the record change what was known earlier?', '',
        'Six synthetic comparisons retain both complete outcome-monitor packets under one fixed ten-decision plan.',
        'The request fixes comparison through second 150; the native plan also contains a later cutoff at 300.',
        'History uses the multiset of visible events, not file order or only aggregate counts.', '',
        'reordered: identical event entries in opposite order; no recorded native tripwires. Exit 0.',
        'later-arrivals: the first two known results are unchanged at 150; eight arrive at 200. Exit 1.',
        '  No earlier history edit is implied, but adverse native checkpoints and late reviews remain visible.',
        'removed-overturn: the original overturned result is absent from the new log. Exit 1.',
        'backfilled: eight newly supplied results claim availability before 150, changing earlier history. Exit 1.',
        'offsetting-changes: one overturn moves to a different decision while aggregate counts stay unchanged. Exit 1.',
        'changed-evidence: upheld outcomes stay the same but one evidence fingerprint changes. Exit 1.', '',
        'A detected change may be legitimate: investigate the retained originals rather than infer misconduct.',
        'Declared timestamps do not authenticate when a result existed, occurred or became available.',
        'No real decision, adjudication, model run, deployment, correction or restored right is established.',
        'These are not append-only logs, signatures, actual accuracy measurements or approval decisions.',
        'Retain real request, cohort and ledger pins independently; generated demo pins are not authority.',
        'Original IDs, times and hashes can enable linkage. Review before sharing; nothing is redacted.',
        'Replay from this directory using the matching trusted harness:', '', *commands, '',
    ]
    with (directory / 'README.txt').open('x', encoding='utf-8') as stream:
        stream.write('\n'.join(guide))
    return directory
