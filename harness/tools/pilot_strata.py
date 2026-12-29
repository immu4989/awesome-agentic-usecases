"""Check whether a pilot lead survives a common workload mix. Local synthetic use only."""
from pathlib import Path
import sys


TOOLS = Path(__file__).resolve().parent
sys.path[:0] = [str(TOOLS), str(TOOLS.parent / 'src')]
from aau_harness.agent_bom import rendered  # noqa: E402
from aau_harness.pilot_flow import _index, _payloads  # noqa: E402
from aau_harness.referral_review import _exact, _pinned  # noqa: E402
from pilot_strata_demo import EXAMPLES, example  # noqa: E402
from pilot_strata_html import render  # noqa: E402
from pilot_strata_math import compare  # noqa: E402
from pilot_review_cli import require, run  # noqa: E402


SOURCES = ('plan', 'ledger', 'strata')
BOUNDARY = ('Descriptive comparison at the supplied workload mix. Neither a causal estimate nor '
            'a confidence interval. Membership, timing, overlap quality, service outcomes, '
            'disclosure safety and approval require separate review. Even counts and labels can '
            'identify small groups. Keep the original inputs and trusted pins separately.')


def analyze_sources(raw, pins):
    # Reproduce native pilot-flow validation/flags; do not accept a derived report as a source.
    native, _ = _payloads(raw['plan'], raw['ledger'], pins['plan'], pins['ledger'])
    plan, ledger, strata = (_pinned(raw[name], pins[name], name) for name in SOURCES)
    _exact(strata, {'strata_version', 'plan_sha256', 'groups', 'membership'}, 'strata')
    require(strata['strata_version'] == 'aau-pilot-strata/1.0' and strata['plan_sha256'] == pins['plan'])
    roster = {row['unit_id']: row['assigned'] for row in plan['assignments']}
    observations = _index(ledger['observations'], ('received', 'outcome'))
    mapping = _index(strata['membership'], ('group',))
    analysis = compare(roster, observations, {unit: row['group'] for unit, row in mapping.items()})
    groups = analysis['groups']
    require(strata['groups'] == [group['name'] for group in groups] and analysis['overall'] == native['analysis'])
    standardized = analysis['standardized']
    flags = list(native['flags'])
    if standardized is None:
        flags.append('missing_arm')
    elif standardized['direction'] != 'increase':
        flags.append('common_mix_lead_not_established')
    if analysis['reversal']:
        flags.append('direction_reversal')
    if any(g['contrast'] and g['contrast']['direction'] == 'decrease' for g in groups):
        flags.append('within_group_loss')
    if any(g['contrast'] and g['contrast']['direction'] in ('uncertain', 'unchanged') for g in groups):
        flags.append('within_group_lead_not_established')
    result = {'schema': 'aau-pilot-strata-review/1.0', 'source_sha256': pins,
              'weights': 'pooled_original_assignments', 'analysis': analysis, 'flags': flags,
              'exit_code': int(bool(flags)), 'native_flags': native['flags'],
              'human_review_required': True, 'approval': 'not_assessed', 'boundary': BOUNDARY}
    return result


def build(raw, pins):
    result = analyze_sources(raw, pins)
    return result, {'report.json': rendered(result), 'review.html': render(result)}


def validate(name, result):
    require(result['exit_code'] == int(name != 'consistent'))
    require(result['analysis']['reversal'] == (name == 'reversal'))


def main(argv=None):
    return run(__doc__, SOURCES, EXAMPLES, example, build, validate, render, argv)


if __name__ == '__main__':
    raise SystemExit(main())
