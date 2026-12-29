"""Classify a supplied snapshot at an inclusive fixed fulfillment deadline.

The endpoint is fulfilled and not subsequently reopened at the deadline, not
administrative closure. Complete affirmative observation through the deadline is
required for either binary outcome; silence and incomplete evidence remain missing.
"""


MAX_SECONDS = 253_402_300_799
RECEIVED = ('candidate', 'comparator', 'none', 'unknown')
COVERAGE = ('complete', 'partial', 'unknown')
KINDS = ('fulfilled', 'reopened', 'closed', 'transferred')


def _require(condition):
    if not condition:
        raise ValueError('pilot_window_analysis_invalid_input')


def _time(value):
    return type(value) is int and 0 <= value <= MAX_SECONDS


def classify(start_s, due_s, cutoff_s, row):
    """Return only outcome, a fixed reason, and the receipt visible at the cutoff.

    Validation precedes classification. Missing/unavailable snapshots take priority
    over maturity, then coverage, hidden substantive events and chronology. Event
    availability is independent of snapshot availability: a hidden in-window event
    prevents classification, but never supplies a favorable state. Administrative
    and postdeadline events cannot change the endpoint or its substantive ordering.
    """
    _require(all(_time(value) for value in (start_s, due_s, cutoff_s))
             and start_s <= cutoff_s and start_s < due_s)
    if row is not None:
        _require(type(row) is dict and set(row) == {'received', 'coverage', 'through_s', 'available_s', 'events'}
                 and isinstance(row['received'], str) and row['received'] in RECEIVED
                 and isinstance(row['coverage'], str) and row['coverage'] in COVERAGE
                 and _time(row['available_s']) and row['available_s'] >= start_s
                 and type(row['events']) is list and len(row['events']) <= 100)
        through = row['through_s']
        _require(through is None if row['coverage'] == 'unknown' else
                 _time(through) and start_s <= through <= row['available_s'])
        for event in row['events']:
            _require(type(event) is dict and set(event) == {'kind', 'occurred_s', 'available_s'}
                     and isinstance(event['kind'], str) and event['kind'] in KINDS
                     and _time(event['occurred_s']) and _time(event['available_s'])
                     and start_s <= event['occurred_s'] <= event['available_s'])

    received = row['received'] if row is not None and row['available_s'] <= cutoff_s else 'unknown'

    def result(reason, outcome='missing'):
        return {'outcome': outcome, 'reason': reason, 'received': received}

    if row is None:
        return result('omitted_row')
    if row['available_s'] > cutoff_s:
        return result('row_unavailable')
    if due_s > cutoff_s:
        return result('immature_window')
    if row['coverage'] == 'unknown':
        return result('unknown_coverage')
    if row['coverage'] == 'partial':
        return result('partial_coverage')
    if row['through_s'] < due_s:
        return result('short_coverage')

    substantive = [event for event in row['events']
                   if event['kind'] in ('fulfilled', 'reopened') and event['occurred_s'] <= due_s]
    if any(event['available_s'] > cutoff_s for event in substantive):
        return result('unavailable_event')
    fulfilled, previous = False, None
    for event in substantive:
        if ((previous is not None and event['occurred_s'] <= previous)
                or (event['kind'] == 'fulfilled') == fulfilled):
            return result('conflicting_events')
        fulfilled, previous = event['kind'] == 'fulfilled', event['occurred_s']
    return result('fulfilled_at_deadline', 'success') if fulfilled else result('not_fulfilled_at_deadline', 'failure')
