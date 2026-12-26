"""Compare two recorded cohorts at a common, independently specified case mix."""

import argparse
from collections import Counter, defaultdict
from fractions import Fraction
from html import escape
from pathlib import Path
import sys

from .agent_bom import AgentBomError, MAX_JSON_BYTES, digest, rendered
from .case_mix_decomposition import decompose
from .coverage_review import coverage_payloads
from .inspect_pack import _capture
from .intake_review import _read_request, _sha
from .referral_review import _exact, _json, _pinned
from .report_html import STYLE, table


ARMS = ('baseline', 'candidate')
BOUNDARY = (
    'A fixed reference mixture is a descriptive index of the supplied cohorts, not an actual '
    'population rate. The cohorts can differ within every cell. This is not a paired comparison, '
    'causal attribution, evidence of representativeness, authenticity, fairness, compliance, approval '
    'or improved public service. Weights and classifications are supplied declarations. Freeze them '
    'before seeing results. Each inventory case counts once. A known zero fails the joint criterion; '
    'otherwise missing measurements are unknown. Missing or under-covered cells and possible '
    'unclassified membership retain their weight with bounds [0, 1]. Bounds are conservative, not '
    'confidence intervals or necessarily jointly attainable. Shared cases and repeated observations '
    'are not independent samples. No model, remote service or received code is run. Source records '
    'and hashes are retained and can be sensitive; no sharing authorization is implied.'
)


def _fail(reason):
    raise AgentBomError('case_mix_' + reason)


def _coordinate(cell):
    return tuple(sorted(cell['coordinates'].items()))


def _weights(request, cells):
    rows = request['weights']
    if not isinstance(rows, list) or len(rows) != len(cells) or any(c['minimum_cases'] == 0 for c in cells):
        _fail('require_complete_nonexcluded_grid')
    expected = {_coordinate(c) for c in cells}
    result = {}
    for row in rows:
        _exact(row, {'coordinates', 'weight'}, 'case_mix_weight')
        weight = row['weight']
        if (type(weight) is not int or not 1 <= weight <= 1_000_000
                or not isinstance(row['coordinates'], dict)
                or not all(isinstance(v, str) for v in row['coordinates'].values())):
            _fail('invalid_weight')
        key = _coordinate(row)
        if key not in expected or key in result:
            _fail('unknown_or_repeated_cell')
        result[key] = weight
    return result


def _arm(files, request, side):
    pins = request[side]
    _exact(pins, {'inventory_sha256', 'evaluation_sha256'}, 'case_mix_source')
    if not {'plan.json', 'inventory.json', 'evaluation.json'} <= files.keys():
        _fail('missing_native_inputs')
    for key in ('inventory', 'evaluation'):
        pin = pins[key + '_sha256']
        if not _sha(pin) or digest(files[key + '.json']) != pin:
            _fail('source_pin_mismatch')
    review, expected = coverage_payloads(files['plan.json'], files['inventory.json'], files['evaluation.json'],
                                         plan_sha256=request['plan_sha256'])
    if files != expected:
        _fail('native_packet_does_not_recompute')
    evaluation = _json(files['evaluation.json'], 'case_mix_evaluation')
    context = evaluation.get('evaluation_context')
    repeats = evaluation['n_repeats']
    if not context or repeats != review['minimum_complete_repeats']:
        _fail('require_bound_context_and_fixed_repeats')
    metrics = review['required_metrics']
    observations = defaultdict(list)
    for row in evaluation['results']:
        values = observations[row['scenario_id']]
        for name in metrics:
            if name in row['metrics']:
                score = row['metrics'][name]
                if type(score) not in (int, float) or score not in (0, 1):
                    _fail('nonbinary_required_metric')
                values.append(score)
    states = {}
    for case in review['cases']:
        identity = case['scenario_id']
        values = observations[identity]
        states[identity] = ('failures' if 0 in values else
                            'successes' if len(values) == repeats * len(metrics) else 'unknown')
    return review, context, states


def _numbers(bounds):
    lo, hi = bounds
    return {'lower': float(lo), 'upper': float(hi), 'value': float(lo) if lo == hi else None}


def _compare(left, right):
    # Decide direction with rational numbers, before rounding JSON and HTML values.
    lower, upper = right[0] - left[1], right[1] - left[0]
    direction = ('increase' if lower > 0 else 'decrease' if upper < 0 else
                 'unchanged' if lower == upper == 0 else 'uncertain')
    return {'baseline': _numbers(left), 'candidate': _numbers(right),
            'delta': _numbers((lower, upper)), 'direction': direction}


def _rate(states, *, covered=True, possible=0):
    counts = Counter(states)
    n = sum(counts.values())
    if not n or not covered or possible:
        bounds = Fraction(0), Fraction(1)
    else:
        bounds = Fraction(counts['successes'], n), Fraction(n - counts['failures'], n)
    return bounds, {'cases': n, 'successes': counts['successes'], 'failures': counts['failures'],
                    'unknown': counts['unknown'], 'possible_additional_cases': possible}


def _cell(arm, native):
    review, _, outcomes = arm
    coordinates = native['coordinates']
    assigned = []
    possible = 0
    for case in review['cases']:
        attributes = case['attributes']
        if attributes == coordinates:
            assigned.append(outcomes[case['scenario_id']])
        elif all(attributes[k] is None or attributes[k] == v for k, v in coordinates.items()):
            possible += 1
    # The floor counts bound, fully measured cases, not all inventory rows. Keep
    # known failures in the census even when the standardized input must widen.
    bounds, details = _rate(assigned, covered=native['status'] == 'coverage_met', possible=possible)
    details.update(coverage=native['status'], complete_cases=len(native['counted_scenario_ids']),
                   share_of_inventory=len(assigned) / review['inventory_cases'])
    return bounds, details


def _analyze(arms, weights):
    total = sum(weights.values())
    weighted = {s: [Fraction(0), Fraction(0)] for s in ARMS}
    overall = {s: _rate(arms[s][2].values()) for s in ARMS}
    raw = _compare(*(overall[s][0] for s in ARMS))
    for side in ARMS:
        raw[side].update(overall[side][1])
    cells = []
    for index, native in enumerate(arms['baseline'][0]['cells']):
        weight = weights[_coordinate(native)]
        measurements = {s: _cell(arms[s], arms[s][0]['cells'][index]) for s in ARMS}
        row = {'coordinates': native['coordinates'], 'weight': weight, 'minimum_cases': native['minimum_cases'],
               **_compare(*(measurements[s][0] for s in ARMS))}
        for side, (bounds, details) in measurements.items():
            row[side].update(details)
            for j in (0, 1):
                weighted[side][j] += bounds[j] * weight / total
        cells.append(row)
    fixed = _compare(*(weighted[s] for s in ARMS))
    reversal = {raw['direction'], fixed['direction']} == {'increase', 'decrease'}
    return raw, fixed, cells, reversal


def _label(bounds, delta=False):
    unit = ' pp' if delta else '%'

    def pct(n):
        return format(100 * n, '+.4g' if delta else '.4g') + unit

    if bounds['value'] is not None:
        return pct(bounds['value'])
    return f"{pct(bounds['lower'])} to {pct(bounds['upper'])}"


def render_review(report):
    raw, fixed = report['raw'], report['standardized']
    parts = report['decomposition']
    if parts['status'] == 'computed':
        explanation = (f"Raw change: {100 * parts['raw_change']['value']:+.4g} pp = "
                       f"{100 * parts['within_cell']['value']:+.4g} pp within conditions and "
                       f"{100 * parts['composition']['value']:+.4g} pp from changes in case shares. "
                       "This uses midpoint shares and rates, not the chosen reference weights. "
                       "It is an accounting identity, not a causal explanation.")
    else:
        explanation = ('Breakdown of the raw change withheld: missing coverage, unknown outcomes or '
                       'uncertain classification. No missing condition was treated as zero.')
    headline = ('The raw and fixed comparisons move in opposite directions.' if report['reversal'] else
                'Compare the recorded mix and the same fixed mix, then check every condition.')
    aggregate = table('Case success under two different weighting rules',
                      ['Measure', 'Baseline', 'Candidate', 'Change (percentage points)', 'Direction'],
                      [(name, _label(pair['baseline']), _label(pair['candidate']),
                        _label(pair['delta'], True), pair['direction'])
                       for name, pair in (('Raw inventory', raw), ('Fixed mix', fixed))])

    def detail(rate):
        return (f"{_label(rate)}; {rate['successes']} successes, {rate['failures']} failures, "
                f"{rate['unknown']} unknown of {rate['cases']}; "
                f"{rate['possible_additional_cases']} possible additional cases; "
                f"{rate['complete_cases']} complete; {rate['coverage'].replace('_', ' ')}")

    conditions = table('Every weighted condition, including missing cells',
                       ['Condition', 'Weight', 'Case floor', 'Baseline', 'Candidate', 'Change (pp)', 'Direction'],
                       [(', '.join(f'{k}: {v}' for k, v in row['coordinates'].items()), row['weight'],
                         row['minimum_cases'], detail(row['baseline']), detail(row['candidate']),
                         _label(row['delta'], True), row['direction']) for row in report['cells']])
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f'<title>Fixed case-mix comparison</title><style>{STYLE}</style></head><body><main>'
            f'<h1>Fixed case-mix comparison</h1><p><strong>{headline}</strong></p>'
            f'<p>Raw: {_label(raw["baseline"])} to {_label(raw["candidate"])}. '
            f'Fixed: {_label(fixed["baseline"])} to {_label(fixed["candidate"])}. '
            f'Conditions with a recorded decline: {report["declining_cells"]} of {len(report["cells"])}.</p>'
            '<p>Each inventory case counts once. The index uses one reference mix for both cohorts. '
            'This does not establish a causal effect, representative performance or approval.</p>'
            '<nav class="report-nav" aria-label="Report sections"><a href="#rates">Overall and fixed rates</a>'
            '<a href="#cells">Condition results</a></nav>'
            f'<details><summary>Interpretation and handling limits</summary><p>{escape(BOUNDARY)}</p></details>'
            '<section><h2 id="rates" tabindex="-1">Overall and fixed rates</h2>'
            '<p>Raw rates use the supplied case counts. Fixed rates keep the declared weight of every condition. '
            f'Changes subtract baseline from candidate; pp means percentage points. Values are rounded.</p>{aggregate}'
            f'<p>{escape(explanation)}</p></section>'
            '<section><h2 id="cells" tabindex="-1">Condition results</h2>'
            f'<p>Total weight: {report["total_weight"]}. Unknown classifications are not assigned. A possible '
            'case can appear in more than one row. Read the native coverage results alongside the score bounds; '
            f'a fully measured case can still fail.</p>{conditions}</section></main></body></html>')


def _payloads(request_raw, baseline, candidate, *, request_sha256):
    request = _pinned(request_raw, request_sha256, 'case_mix_request')
    _exact(request, {'request_version', 'plan_sha256', 'weights', *ARMS}, 'case_mix_request')
    if request['request_version'] != 'aau-case-mix-request/1.0' or not _sha(request['plan_sha256']):
        _fail('invalid_request')
    arms = {name: _arm(files, request, name) for name, files in zip(ARMS, (baseline, candidate))}
    if (baseline['plan.json'] != candidate['plan.json']
            or arms['baseline'][1]['scoring_sha256'] != arms['candidate'][1]['scoring_sha256']):
        _fail('different_plan_or_scoring')
    weights = _weights(request, arms['baseline'][0]['cells'])
    raw, fixed, cells, reversal = _analyze(arms, weights)
    # A cell can clear the coverage floor yet have missing measurements beyond the floor.
    # Retain the gap even if some other required metric already establishes failure.
    incomplete = {s: sum(bool(case['flags']) for case in arms[s][0]['cases']) for s in ARMS}
    declining = sum(c['direction'] == 'decrease' for c in cells)
    flagged = bool(declining or any(incomplete.values()) or raw['direction'] == 'decrease'
                   or fixed['direction'] == 'decrease' or any(fixed[s]['value'] is None for s in ARMS))
    overlap = set.intersection(*({c['scenario_sha256'] for c in arms[s][0]['cases']} for s in ARMS))
    report = {'report_version': 'aau-case-mix/1.0', 'request_sha256': request_sha256,
              'total_weight': sum(weights.values()), 'shared_scenario_fingerprints': len(overlap),
              'raw': raw, 'standardized': fixed, 'cells': cells, 'reversal': reversal,
              'decomposition': decompose(cells), 'declining_cells': declining, 'incomplete_cases': incomplete,
              'coverage': {s: arms[s][0]['status'] for s in ARMS},
              'status': 'review_required' if flagged else 'no_recorded_tripwires', 'exit_code': int(flagged),
              'representativeness': 'not_assessed', 'approval': 'not_assessed', 'human_review_required': True,
              'boundary': BOUNDARY, 'implementation_sha256': {n: digest(Path(__file__).with_name(n).read_bytes())
                                                             for n in ('case_mix.py', 'case_mix_decomposition.py')}}
    files = {'request.json': request_raw, 'report.json': rendered(report),
             'review.html': render_review(report).encode()}
    for side, native in zip(ARMS, (baseline, candidate)):
        files.update({f'{side}/{name}': data for name, data in native.items()})
    files['manifest.json'] = rendered({'pack_version': 'aau-case-mix-pack/1.0',
                                      'files_sha256': {n: digest(b) for n, b in sorted(files.items())}})
    if any(len(data) > MAX_JSON_BYTES for data in files.values()):
        _fail('output_exceeds_limit')
    return report, files


def create_pack(request_raw, baseline, candidate, directory, *, request_sha256):
    if directory.exists() or directory.is_symlink():
        _fail('output_already_exists')
    captures = []
    for source in (baseline, candidate):
        if directory.resolve().is_relative_to(source.resolve()):
            _fail('output_inside_source')
        files, dirs = _capture(source)
        if dirs:
            _fail('unexpected_native_directory')
        captures.append(files)
    report, payloads = _payloads(request_raw, *captures, request_sha256=request_sha256)
    directory.mkdir(parents=True, exist_ok=False)
    for name in ARMS:
        (directory / name).mkdir()
    for name, raw in payloads.items():
        with (directory / name).open('xb') as stream:
            stream.write(raw)
    return report


def verify_pack(directory, *, request_sha256):
    files, dirs = _capture(directory)
    if set(dirs) != set(ARMS) or 'request.json' not in files:
        _fail('invalid_layout')
    sources = [{key.split('/', 1)[1]: data for key, data in files.items() if key.startswith(side + '/')}
               for side in ARMS]
    report, expected = _payloads(files['request.json'], *sources, request_sha256=request_sha256)
    if files != expected:
        _fail('packet_does_not_recompute')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau case-mix', description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('create', help='compare two complete coverage packets at fixed weights')
    for name in ('request', *ARMS):
        create.add_argument(name, type=Path)
    create.add_argument('--out', type=Path, required=True)
    verify = commands.add_parser('verify', help='replay both cohorts and the fixed comparison')
    verify.add_argument('directory', type=Path)
    for command in (create, verify):
        command.add_argument('--request-sha256', required=True, help='independently retained comparison request pin')
    demo = commands.add_parser('demo', help='create six synthetic case-mix comparisons')
    demo.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'demo':
            from .case_mix_demo import create_demo
            create_demo(args.out)
            print('Created six synthetic comparisons. Start with README.txt. No model or service tested.')
            return 0
        if args.command == 'create':
            create_pack(_read_request(args.request), args.baseline, args.candidate, args.out,
                        request_sha256=args.request_sha256)
        result = verify_pack(args.out if args.command == 'create' else args.directory,
                             request_sha256=args.request_sha256)
        print(f"{result['status']}: raw {result['raw']['direction']}, fixed {result['standardized']['direction']}, "
              f"{result['declining_cells']} declining conditions. Descriptive only, not approval.")
        return result['exit_code']
    except (ValueError, OSError, TypeError, KeyError, RecursionError, OverflowError):
        print('error: case_mix_rejected; no verified comparison produced.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
