"""Compare time recorded unfulfilled without replacing the fixed service endpoint."""
from pathlib import Path
import sys


TOOLS = Path(__file__).resolve().parent
sys.path[:0] = [str(TOOLS), str(TOOLS.parent / 'src')]
from aau_harness.agent_bom import rendered  # noqa: E402
from aau_harness.pilot_flow import _index  # noqa: E402
from aau_harness.pilot_window import DAY, _payloads  # noqa: E402
from aau_harness.referral_review import _pinned  # noqa: E402
from pilot_review_cli import require, run  # noqa: E402
from pilot_time_demo import EXAMPLES, example  # noqa: E402
from pilot_time_html import render  # noqa: E402
from pilot_time_math import duration, summarize  # noqa: E402


SOURCES = ('plan', 'window', 'records')
BOUNDARY = ('Time in the recorded unfulfilled state, not applicant effort, verified waiting time, '
            'a confidence interval, a causal effect or compliance with a service standard. Source '
            'coverage and accuracy require independent review. Plan row numbers and small counts '
            'can identify cases. Do not share without disclosure review.')


def analyze_sources(raw, pins):
    native, packet = _payloads(*(raw[k] for k in SOURCES), **{k + '_sha256': pins[k] for k in SOURCES})
    plan, window, records = (_pinned(raw[k], pins[k], k) for k in SOURCES)
    starts = _index(window['starts'], ('start_s',))
    history = _index(records['records'], ('received', 'coverage', 'through_s', 'available_s', 'events'))
    groups = {'candidate': [], 'comparator': []}
    trace = []
    for item, original in zip(plan['assignments'], native['rows'], strict=True):
        unit, arm = item['unit_id'], item['assigned']
        start = starts[unit]['start_s']
        result = duration(start, original['due_s'], native['cutoff_s'], history.get(unit))
        require(all(result[k] == original[k] for k in ('outcome', 'reason', 'received')))
        groups[arm].append(result)
        trace.append({'plan_row': original['plan_row'], 'assigned': arm, **result})
    analysis = summarize(groups)
    flags = list(native['flags'])
    if analysis['contrast']['direction'] != 'shorter':
        flags.append('shorter_unfulfilled_time_not_established')
    if native['contrast']['direction'] == 'increase' and analysis['contrast']['direction'] == 'longer':
        flags.append('deadline_gain_with_longer_time')
    report = {'schema': 'aau-pilot-time-review/1.0', 'source_sha256': pins,
              'follow_up_days': native['follow_up_days'], 'endpoint_contrast': native['contrast'],
              'endpoint_flags': native['flags'], 'analysis': analysis, 'rows': trace,
              'flags': flags, 'exit_code': int(bool(flags)), 'human_review_required': True,
              'approval': 'not_assessed', 'boundary': BOUNDARY}
    return report, packet['comparison/ledger.json']


def build(raw, pins):
    report, _ = analyze_sources(raw, pins)
    return report, {'report.json': rendered(report), 'review.html': render(report)}


def validate(name, result):
    delta = result['analysis']['contrast']
    lo, hi = {'reopened': (10, 10), 'partial': (-4, 11)}.get(name, (-3, -3))
    for key, half_days in (('lower_s', lo), ('upper_s', hi)):
        require(delta[key] == {'numerator': half_days * DAY // 2, 'denominator': 1})
    require(result['exit_code'] == int(name not in ('continuous', 'after-deadline')))


if __name__ == '__main__':
    raise SystemExit(run(__doc__, SOURCES, EXAMPLES, example, build, validate, render))
