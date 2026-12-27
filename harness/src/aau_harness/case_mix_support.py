"""Conditional fixed-horizon sample support for a completely replayed case-mix comparison."""

import argparse
from fractions import Fraction
from functools import lru_cache
from html import escape
import math
from pathlib import Path
import re
import sys

from .agent_bom import MAX_JSON_BYTES, digest, rendered
from .case_mix import ARMS, _payloads as native_payloads
from .inspect_pack import _capture
from .intake_review import _read_request, _sha
from .referral_review import _exact, _json, _pinned
from .report_html import STYLE, table


GRID_BITS = 40
GRID = 1 << GRID_BITS
DIRECTORIES = {'case-mix', 'case-mix/baseline', 'case-mix/candidate'}
BOUNDARY = (
    'Conditional statistical support, not an acquisition ranking, acceptance gate, causal effect, '
    'equivalence or noninferiority test, population representativeness, fairness, safety or approval. '
    'The estimand is joint success of an entire scenario bundle under the unchanged native repeat '
    'protocol, within each declared condition. Repeats do not increase the sample size. '
    'The fixed reference mixture is not automatically the agency population. Binomial inference '
    'requires IID sampled bundles within each arm and condition, a fixed horizon, valid criteria, '
    'stable scoring/execution and choices made before outcomes. These assumptions, the sampling '
    'frame, prospective timing, authentic identities and random selection are not verified. '
    'Matching declared counts is not evidence of precommitment. Unique fingerprints do not prove '
    'independence; native replay rejects repeated fingerprints within an arm rather than inventing '
    'independent cases. Cross-arm shared fingerprints remain visible. Bonferroni does not require '
    'independence between arms or condition intervals, but each marginal binomial model must hold. '
    'All two-sided arm/condition intervals share the full declared family error budget, including '
    'unavailable cells. Cell differences and the fixed-weight difference use this same simultaneous '
    'region, not additional tests. Missing or unsupported cells never lose weight; aggregate '
    'inference is withheld. Fixed benchmarks receive descriptive native results only. '
    'Native findings remain separate and cannot be cleared by a favorable aggregate interval. '
    'An interval including zero establishes neither no difference nor equivalence. Bounds are not '
    'posterior probabilities; no optional stopping, outcome-driven extension, adaptive selection, '
    'extra comparisons, clustered sampling, finite-population correction or decomposition inference '
    'is supported. Exact integer tail comparisons and outward dyadic endpoints avoid a numerical '
    'decision tolerance; exact fractions govern conclusions. JSON decimal endpoints are rounded '
    'outward; HTML abbreviations are not decision arithmetic. '
    'Retain the independent plan pin and matching trusted harness. Sources, IDs and hashes may be '
    'sensitive and are not redacted or cleared for sharing. No network, model, supplied code, '
    'collection, spending or deployment action occurs.'
)


def _fail(reason):
    raise ValueError('case_mix_support_' + reason)


def _coordinate(value):
    if (not isinstance(value, dict) or not 1 <= len(value) <= 5
            or any(not isinstance(text, str) or not text.strip() or len(text) > 80
                   for pair in value.items() for text in pair)):
        _fail('invalid_coordinates')
    return tuple(sorted(value.items()))


def validate_plan(raw, plan_sha256):
    plan = _pinned(raw, plan_sha256, 'case_mix_support_plan')
    _exact(plan, {'plan_version', 'coverage_plan_sha256', 'sampling_design', 'sampling_basis',
                  'family_error_probability', 'sample_sizes'}, 'case_mix_support_plan')
    if (plan['plan_version'] != 'aau-case-mix-support-plan/1.0'
            or not _sha(plan['coverage_plan_sha256'])
            or plan['sampling_design'] not in ('fixed_benchmark', 'declared_iid_fixed_horizon')
            or not isinstance(plan['sampling_basis'], str) or not plan['sampling_basis'].strip()
            or len(plan['sampling_basis']) > 2000):
        _fail('invalid_controls')
    alpha = plan['family_error_probability']
    if (not isinstance(alpha, str) or not re.fullmatch(r'0(?:\.[0-9]{1,6})?', alpha)
            or not 0 < Fraction(alpha) <= Fraction(1, 2)):
        _fail('family_error_requires_decimal_string_in_0_to_half')
    sizes = plan['sample_sizes']
    if not isinstance(sizes, list) or not 1 <= len(sizes) <= 200:
        _fail('invalid_sample_size_census')
    seen = set()
    for row in sizes:
        _exact(row, {'coordinates', 'weight', *ARMS}, 'case_mix_support_sample_size')
        key = _coordinate(row['coordinates'])
        if (key in seen or any(type(row[arm]) is not int or not 1 <= row[arm] <= 500 for arm in ARMS)
                or type(row['weight']) is not int or not 1 <= row['weight'] <= 1_000_000):
            _fail('duplicate_cell_or_invalid_sample_size')
        seen.add(key)
    if any(sum(row[arm] for row in sizes) > 500 for arm in ARMS):
        _fail('planned_arm_exceeds_500_cases')
    return plan


def _cdf_numerator(k, n, a, denominator):
    """Exact binomial CDF numerator, over denominator**n, for 0 < a < denominator."""
    b = denominator - a
    term = b ** n
    total = term
    for i in range(k):
        term = term * (n - i) * a // ((i + 1) * b)
        total += term
    return total


@lru_cache(maxsize=1024)
def _upper(k, n, tail):
    # For k<n the CDF strictly decreases from 1 to 0. Keep the upper grid
    # endpoint where CDF<=tail, so rounding can only widen the interval.
    if k == n:
        return Fraction(1)
    lo, hi = 0, GRID
    rhs = (GRID ** n) * tail.numerator
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if _cdf_numerator(k, n, mid, GRID) * tail.denominator > rhs:
            lo = mid
        else:
            hi = mid
    return Fraction(hi, GRID)


def binomial_interval(successes, cases, tail):
    """Outward Clopper-Pearson endpoints; each endpoint is within 2**-40 of its root."""
    if (type(cases) is not int or not 1 <= cases <= 500 or type(successes) is not int
            or not 0 <= successes <= cases or not isinstance(tail, Fraction) or not 0 < tail < Fraction(1, 2)):
        _fail('invalid_binomial_arguments')
    return 1 - _upper(cases - successes, cases, tail), _upper(successes, cases, tail)


def _fraction(value):
    return {'numerator': str(value.numerator), 'denominator': str(value.denominator)}


def _interval(lower, upper):
    low, high = float(lower), float(upper)
    if Fraction.from_float(low) > lower:
        low = math.nextafter(low, -math.inf)
    if Fraction.from_float(high) < upper:
        high = math.nextafter(high, math.inf)
    return {'lower': low, 'upper': high, 'lower_exact': _fraction(lower), 'upper_exact': _fraction(upper)}


def _direction(lower, upper):
    return 'conditional_increase' if lower > 0 else 'conditional_decrease' if upper < 0 else 'inconclusive'


def _analyze(plan, native, plan_pin, request_pin):
    sizes = {_coordinate(row['coordinates']): row for row in plan['sample_sizes']}
    if set(sizes) != {_coordinate(row['coordinates']) for row in native['cells']}:
        _fail('sample_size_census_must_match_native_grid')
    if any(sizes[_coordinate(cell['coordinates'])]['weight'] != cell['weight'] for cell in native['cells']):
        _fail('native_weights_do_not_match_design')
    common = []
    if plan['sampling_design'] == 'fixed_benchmark':
        common.append('fixed_benchmark_no_population_inference')
    count = len(native['cells'])
    tail = Fraction(plan['family_error_probability']) / (4 * count)
    totals = {arm: [Fraction(0), Fraction(0)] for arm in ARMS}
    cells, reasons = [], []
    for cell in native['cells']:
        planned = sizes[_coordinate(cell['coordinates'])]
        local = common[:]
        for arm in ARMS:
            side = cell[arm]
            if side['cases'] != planned[arm]:
                local.append(arm + '_horizon_count_mismatch')
            if side['coverage'] != 'coverage_met':
                local.append(arm + '_native_coverage_not_met')
            if side['unknown'] or side['possible_additional_cases'] or side['complete_cases'] != side['cases']:
                local.append(arm + '_incomplete_or_unclassified_cases')
        row = {'coordinates': cell['coordinates'], 'weight': cell['weight'],
               'planned': {arm: planned[arm] for arm in ARMS},
               'observed': {arm: cell[arm] for arm in ARMS},
               'horizon_count_match': all(cell[arm]['cases'] == planned[arm] for arm in ARMS),
               'status': 'withheld' if local else 'computed', 'reasons': local,
               'baseline': None, 'candidate': None, 'delta': None, 'direction': 'not_assessed'}
        if not local:
            intervals = {arm: binomial_interval(cell[arm]['successes'], cell[arm]['cases'], tail) for arm in ARMS}
            for arm, endpoints in intervals.items():
                row[arm] = _interval(*endpoints)
                for i, value in enumerate(endpoints):
                    totals[arm][i] += cell['weight'] * value / native['total_weight']
            difference = intervals['candidate'][0] - intervals['baseline'][1], intervals['candidate'][1] - intervals['baseline'][0]
            row.update(delta=_interval(*difference), direction=_direction(*difference))
        cells.append(row)
        reasons.extend(local)
    fixed = {'baseline': None, 'candidate': None, 'delta': None, 'direction': 'not_assessed'}
    if not reasons:
        for arm in ARMS:
            fixed[arm] = _interval(*totals[arm])
        difference = totals['candidate'][0] - totals['baseline'][1], totals['candidate'][1] - totals['baseline'][0]
        fixed.update(delta=_interval(*difference), direction=_direction(*difference))
    supported = not reasons and fixed['direction'] == 'conditional_increase'
    status = 'inference_withheld' if reasons else fixed['direction']
    return {'report_version': 'aau-case-mix-support/1.0', 'plan_sha256': plan_pin,
            'case_mix_request_sha256': request_pin, 'coverage_plan_sha256': plan['coverage_plan_sha256'],
            'sampling_design': plan['sampling_design'], 'sampling_basis': plan['sampling_basis'],
            'status': status, 'support_exit_code': int(not supported), 'native_exit_code': native['exit_code'],
            'exit_code': int(bool(native['exit_code'] or not supported)),
            'inference_status': 'withheld' if reasons else 'computed', 'reasons': sorted(set(reasons)),
            'method': {'name': 'clopper_pearson_bonferroni_outward_dyadic/1.0',
                       'family_error_probability': plan['family_error_probability'], 'family_intervals': 2 * count,
                       'one_sided_tail_probability': _fraction(tail), 'endpoint_grid_denominator': GRID,
                       'endpoint_maximum_outward_error': _fraction(Fraction(1, GRID))},
            'horizon_count_match': all(row['horizon_count_match'] for row in cells),
            'shared_scenario_fingerprints': native['shared_scenario_fingerprints'],
            'native_raw': native['raw'], 'native_standardized': native['standardized'],
            'native_declining_cells': native['declining_cells'], 'cells': cells, 'fixed_mix': fixed,
            'precommitment': 'not_assessed', 'sampling_validity': 'not_assessed', 'evidence_authenticity': 'not_assessed',
            'representativeness': 'not_assessed', 'approval': 'not_assessed', 'boundary': BOUNDARY,
            'implementation_sha256': digest(Path(__file__).read_bytes())}


def _label(interval):
    return 'Withheld' if interval is None else f'{100 * interval["lower"]:.5g} to {100 * interval["upper"]:.5g}'


def render_review(report):
    fixed = report['fixed_mix']
    headline = {
        'conditional_increase': 'The sample supports an increase under the stated assumptions.',
        'conditional_decrease': 'The sample supports a decrease under the stated assumptions.',
        'inconclusive': 'The interval includes zero. The direction is inconclusive.',
        'inference_withheld': 'No fixed-mixture inference. Check the design and each condition below.',
    }[report['status']]
    native_notice = ('The underlying comparison has findings. Review them even if the average improved.'
                     if report['native_exit_code'] else 'The underlying comparison recorded no flags.')
    summary = table('Conditional simultaneous intervals', ['Measure', 'Lower to upper (%) or percentage points'],
                    [('Baseline fixed mix', _label(fixed['baseline'])), ('Candidate fixed mix', _label(fixed['candidate'])),
                     ('Candidate minus baseline (pp)', _label(fixed['delta']))])
    rows = []
    for cell in report['cells']:
        samples = []
        for arm in ARMS:
            observed = cell['observed'][arm]
            samples.append(f'{observed["successes"]} successes, {observed["failures"]} failures, '
                           f'{observed["unknown"]} unknown; {observed["complete_cases"]} complete of '
                           f'{observed["cases"]} recorded, {cell["planned"][arm]} planned')
        rows.append((', '.join(f'{k}: {v}' for k, v in cell['coordinates'].items()), cell['weight'], *samples,
                     _label(cell['baseline']), _label(cell['candidate']), _label(cell['delta']),
                     (', '.join(cell['reasons']) or cell['direction']).replace('_', ' ')))
    details = table('Every condition and its planned sample support',
                    ['Condition', 'Weight', 'Baseline sample', 'Candidate sample', 'Baseline (%)', 'Candidate (%)',
                     'Difference (pp)', 'Conditional result or reason withheld'], rows)
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width,initial-scale=1"><title>Case-mix sample support</title><style>{STYLE}</style>'
            '</head><body><main><h1>Case-mix sample support</h1>'
            f'<p class="notice"><strong>{headline}</strong> {native_notice} '
            f'Combined exit: {report["exit_code"]}. This is not approval or proof of an independent sample.</p>'
            '<nav class="report-nav" aria-label="Report sections"><a href="#fixed">Fixed mixture</a>'
            '<a href="#conditions">Condition support</a><a href="#limits">Limitations</a></nav>'
            '<p><a href="case-mix/review.html">Full native review</a> (recorded rates and findings)</p>'
            '<p>These conditional confidence intervals are separate from the native descriptive missing-data bounds. '
            'A favorable fixed average cannot clear a native cell regression. Displayed endpoints are rounded; '
            'report.json retains exact fractions. No inferred equivalence or causal benefit.</p>'
            f'<p>Declared sampling basis: {escape(report["sampling_basis"])}</p>'
            f'<p>Declared family error probability: {escape(report["method"]["family_error_probability"])}; '
            f'arm/condition intervals: {report["method"]["family_intervals"]}. '
            'Unavailable cells retain their budget and weight. Matching horizon counts does not authenticate preplanning.</p>'
            f'<h2 id="fixed" tabindex="-1">Fixed mixture</h2>{summary}'
            f'<h2 id="conditions" tabindex="-1">Condition support</h2>{details}'
            f'<h2 id="limits" tabindex="-1">Limitations</h2><p>{escape(BOUNDARY)}</p></main></body></html>')


def _payloads(plan_raw, native_files, *, plan_sha256, request_sha256):
    plan = validate_plan(plan_raw, plan_sha256)
    if 'request.json' not in native_files:
        _fail('missing_native_request')
    arms = [{name.removeprefix(arm + '/'): raw for name, raw in native_files.items() if name.startswith(arm + '/')}
            for arm in ARMS]
    native, expected = native_payloads(native_files['request.json'], *arms,
                                        request_sha256=request_sha256)
    if native_files != expected:
        _fail('native_packet_does_not_recompute')
    request = _json(native_files['request.json'], 'case_mix_request')
    if request['plan_sha256'] != plan['coverage_plan_sha256']:
        _fail('native_coverage_plan_does_not_match_design')
    report = _analyze(plan, native, plan_sha256, request_sha256)
    files = {'plan.json': plan_raw, 'report.json': rendered(report), 'review.html': render_review(report).encode(),
             **{'case-mix/' + name: raw for name, raw in native_files.items()}}
    files['manifest.json'] = rendered({'pack_version': 'aau-case-mix-support-pack/1.0',
                                      'files_sha256': {name: digest(raw) for name, raw in sorted(files.items())}})
    if any(len(raw) > MAX_JSON_BYTES for raw in files.values()):
        _fail('output_exceeds_limit')
    return report, files


def create_pack(plan_raw, case_mix, directory, *, plan_sha256, request_sha256):
    case_mix, directory = Path(case_mix), Path(directory)
    if directory.exists() or directory.is_symlink() or directory.resolve().is_relative_to(case_mix.resolve()):
        _fail('output_must_be_new_and_outside_source')
    files, folders = _capture(case_mix)
    if set(folders) != set(ARMS):
        _fail('invalid_native_directories')
    report, payloads = _payloads(plan_raw, files, plan_sha256=plan_sha256, request_sha256=request_sha256)
    directory.mkdir(parents=True, exist_ok=False)
    for folder in sorted(DIRECTORIES):
        (directory / folder).mkdir()
    for name, raw in payloads.items():
        with (directory / name).open('xb') as stream:
            stream.write(raw)
    return report


def verify_pack(directory, *, plan_sha256, request_sha256):
    files, folders = _capture(Path(directory))
    if set(folders) != DIRECTORIES or 'plan.json' not in files:
        _fail('invalid_packet_layout')
    native = {name.removeprefix('case-mix/'): raw for name, raw in files.items() if name.startswith('case-mix/')}
    report, expected = _payloads(files['plan.json'], native, plan_sha256=plan_sha256, request_sha256=request_sha256)
    if files != expected:
        _fail('packet_does_not_recompute')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau case-mix-support', description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('create', help='retain a native comparison and assess conditional sample support')
    create.add_argument('plan', type=Path)
    create.add_argument('case_mix', type=Path)
    create.add_argument('--out', type=Path, required=True)
    verify = commands.add_parser('verify', help='recompute native evidence and support without executing received code')
    verify.add_argument('directory', type=Path)
    demo = commands.add_parser('demo', help='create fixed synthetic conditional-support contrasts')
    demo.add_argument('--out', type=Path, required=True)
    for command in (create, verify):
        command.add_argument('--plan-sha256', required=True, action='append',
                             help='independently retained support-plan byte hash; supply exactly once')
        command.add_argument('--request-sha256', required=True, action='append',
                             help='independently retained later native request byte hash; supply exactly once')
    args = parser.parse_args(argv)
    try:
        if args.command == 'demo':
            from .case_mix_support_demo import create_demo
            create_demo(args.out)
            print('Created synthetic case-mix sample-support contrasts. No population or service tested.')
            return 0
        if len(args.plan_sha256) != 1 or len(args.request_sha256) != 1:
            _fail('repeated_controls')
        pins = {'plan_sha256': args.plan_sha256[0], 'request_sha256': args.request_sha256[0]}
        if args.command == 'create':
            report = create_pack(_read_request(args.plan), args.case_mix, args.out, **pins)
        else:
            report = verify_pack(args.directory, **pins)
        print(f'{report["status"]}: native exit {report["native_exit_code"]}, support exit '
              f'{report["support_exit_code"]}; conditional evidence, not approval.')
        return report['exit_code']
    except (ValueError, OSError, KeyError, TypeError, RecursionError, OverflowError):
        print('error: case_mix_support_rejected; no verified support review produced.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
