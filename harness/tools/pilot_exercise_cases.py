"""Ten controlled contrasts for the synthetic service evidence exercise. Evaluator side only."""
from copy import deepcopy
from hashlib import sha256

from aau_harness.pilot_window_analysis import classify


DAY = 86_400


def event(kind, day, available=None):
    return {'kind': kind, 'occurred_day': day, 'available_day': day if available is None else available}


def templates():
    """Each contrast changes one declared piece of evidence, not the claim or the review rule."""
    done = event('fulfilled', 12)
    closed = event('closed', 26)
    reopen = event('reopened', 21)
    # A successful *review* can mean agreeing with a recorded negative outcome.
    return [
        ('Inclusive deadline', 'success', [event('fulfilled', 30)], {'events': [event('fulfilled', 31)]},
         'contradicted', 'Day 30 counts. A later fulfillment does not change the earlier endpoint.'),
        ('Reopened request', 'success', [done, event('reopened', 31)],
         {'events': [done, event('reopened', 29)]}, 'contradicted',
         'Moving the reopening inside the window reverses the earlier fulfillment.'),
        ('Administrative closure', 'failure', [closed], {'events': [event('fulfilled', 26)]},
         'contradicted', 'A complete log with only closure supports a negative result, not fulfillment.'),
        ('Second fulfillment', 'failure', [done, reopen, event('fulfilled', 32)],
         {'events': [done, reopen, event('fulfilled', 28)]}, 'contradicted',
         'After reopening, only another fulfillment by the deadline restores success.'),
        ('Channel coverage', 'success', [done, closed], {'coverage': 'partial'}, 'insufficient',
         'A partial log cannot rule out an unobserved reopening, even with an early fulfillment.'),
        ('Short observation', 'failure', [event('transferred', 17)], {'through_day': 29}, 'insufficient',
         'One missing day prevents a definitive negative result. A transfer is not fulfillment.'),
        ('Record available late', 'failure', [done, event('reopened', 27, 39)],
         {'events': [done, event('reopened', 27, 41)]}, 'insufficient',
         'A relevant record first available after the day-40 cutoff leaves the earlier state unresolved.'),
        ('Ambiguous order', 'failure', [done, event('reopened', 13)],
         {'events': [done, event('reopened', 12)]}, 'insufficient',
         'Two substantive events at the same instant cannot establish their order.'),
        ('Run binding', 'success', [event('fulfilled', 18)], {'source_run': 'other'}, 'wrong_source',
         'The outcome looks plausible but the supplied run differs from the requested run.'),
        ('Request binding', 'failure', [event('closed', 8)], {'source_request': 'other'}, 'wrong_source',
         'Evidence about a different request does not establish this request’s outcome.'),
    ]


def judge(case):
    if case['source_run'] != case['requested_run'] or case['source_request'] != case['requested_request']:
        return 'wrong_source'
    snapshot = {
        'received': 'candidate', 'coverage': case['coverage'], 'through_s': case['through_day'] * DAY,
        'available_s': case['snapshot_day'] * DAY,
        'events': [{'kind': row['kind'], 'occurred_s': row['occurred_day'] * DAY,
                    'available_s': row['available_day'] * DAY} for row in case['events']],
    }
    state = classify(0, case['deadline_day'] * DAY, case['cutoff_day'] * DAY, snapshot)['outcome']
    if state == 'missing':
        return 'insufficient'
    return 'supported' if state == case['claim'] else 'contradicted'


def generate(seed):
    """Reproducible opaque labels and a separate permutation; no reliance on dict insertion for order."""
    def token(domain, index):
        return sha256(f'{seed}:{domain}:{index}'.encode()).hexdigest()

    cases, answers, pairs = [], {}, []
    for i, (title, claim, events, mutation, defect, explanation) in enumerate(templates()):
        ids = []
        for variant, expected in enumerate(('supported', defect)):
            index = i * 2 + variant
            label = token('case', index)[:16]
            run, request = token('run', index)[:8], token('request', index)[:8]
            case = {'case_id': label, 'requested_run': run, 'source_run': run,
                    'requested_request': request, 'source_request': request, 'claim': claim,
                    'deadline_day': 30, 'cutoff_day': 40, 'snapshot_day': 40, 'through_day': 40,
                    'coverage': 'complete', 'events': deepcopy(events)}
            if variant:
                for name, value in mutation.items():
                    case[name] = token('replacement', index)[:8] if value == 'other' else deepcopy(value)
            if judge(case) != expected or label in answers:
                raise ValueError('exercise_reference_disagreement')
            ids.append(label)
            answers[label] = expected
            cases.append((token('order', index), case))
        pairs.append({'topic': title, 'control': ids[0], 'contrast': ids[1], 'reason': explanation})
    return [case for _, case in sorted(cases)], answers, pairs
