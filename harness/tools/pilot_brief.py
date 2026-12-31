"""Review workload, service status and elapsed time from one assignment and event census."""
from pathlib import Path
import sys


TOOLS = Path(__file__).resolve().parent
sys.path[:0] = [str(TOOLS), str(TOOLS.parent / 'src')]
from aau_harness.agent_bom import digest, rendered  # noqa: E402
from pilot_brief_demo import EXAMPLES, example  # noqa: E402
from pilot_brief_html import render  # noqa: E402
from pilot_brief_sensitivity import thresholds  # noqa: E402
from pilot_review_cli import require, run  # noqa: E402
import pilot_strata  # noqa: E402
import pilot_time  # noqa: E402


SOURCES = ('plan', 'window', 'records', 'strata')
BOUNDARY = ('One supplied cohort. Descriptive differences and missing-record bounds, not confidence intervals, '
            'proof of impact, measured human effort, a fairness review or deployment approval. '
            'Review the original evidence and disclosure risk before sharing even small counts.')


def build(raw, pins):
    # The only outcome ledger is the one rebuilt by the native window analysis.
    require(set(raw) == set(pins) == set(SOURCES))
    timing, ledger = pilot_time.analyze_sources({k: raw[k] for k in pilot_time.SOURCES},
                                                {k: pins[k] for k in pilot_time.SOURCES})
    workload = pilot_strata.analyze_sources(
        {'plan': raw['plan'], 'strata': raw['strata'], 'ledger': ledger},
        {'plan': pins['plan'], 'strata': pins['strata'], 'ledger': digest(ledger)})
    overall = workload['analysis']['overall']
    require(overall['contrast'] == timing['endpoint_contrast'] and timing['endpoint_flags'] == workload['native_flags'])
    for arm, counts in overall['arms'].items():
        measured = timing['analysis']['arms'][arm]
        require((counts['assigned'], counts['missing']) == (measured['assigned'], measured['unknown']))
    flags = list(dict.fromkeys(workload['flags'] + timing['flags']))
    report = {'schema': 'aau-pilot-brief/1.1', 'source_sha256': pins, 'derived_ledger_sha256': digest(ledger),
              'sensitivity': thresholds(workload['analysis']),
              'follow_up_days': timing['follow_up_days'], 'endpoint_contrast': timing['endpoint_contrast'],
              'workload': workload['analysis'], 'time': timing['analysis'], 'flags': flags,
              'component_flags': {'endpoint': timing['endpoint_flags'], 'workload': workload['flags'],
                                  'time': timing['flags']},
              'exit_code': int(bool(flags)), 'approval': 'not_assessed',
              'human_review_required': True, 'boundary': BOUNDARY}
    return report, {'report.json': rendered(report), 'review.html': render(report)}


def validate(name, report):
    require(report['exit_code'] == int(name != 'consistent'))
    require(report['workload']['reversal'] == (name == 'tradeoff'))
    require(report['endpoint_contrast']['direction'] == 'increase')
    sensitivity = report['sensitivity']['common_mix']
    require((sensitivity['possible_at'], sensitivity['guaranteed_at']) == {
        'tradeoff': (None, None), 'partial': (4, 4), 'placement': (4, 5), 'consistent': (0, 0),
    }[name])
    require(report['time']['contrast']['direction'] == ('shorter' if name == 'consistent' else 'longer'))


if __name__ == '__main__':
    raise SystemExit(run(__doc__, SOURCES, EXAMPLES, example, build, validate, render))
