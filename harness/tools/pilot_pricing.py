"""Stress-test an expiring monthly allowance against one flat lifecycle cost line, offline."""
from pathlib import Path
import sys


TOOLS = Path(__file__).resolve().parent
sys.path[:0] = [str(TOOLS), str(TOOLS.parent / 'src')]
from aau_harness.agent_bom import MAX_JSON_BYTES, digest, rendered  # noqa: E402
from aau_harness.lifecycle_cost import _micros, _text, _usd, review_costs  # noqa: E402
from aau_harness.lifecycle_demo import example_inputs  # noqa: E402
from aau_harness.referral_review import _exact, _pinned  # noqa: E402
from pilot_pricing_html import EXAMPLES, render  # noqa: E402
from pilot_pricing_math import exposure  # noqa: E402
from pilot_review_cli import require, run  # noqa: E402


SOURCES = ('plan', 'rates', 'terms')
BOUNDARY = ('Conditional arithmetic for one declared case unit. Not a quote, forecast, funding decision '
            'or award recommendation. Check that both lines cover identical work including retries, '
            'that no other cost changes, and that the monthly schedules are feasible. Source references '
            'are unverified. Retain separate trusted pins and protect commercially sensitive material.')


def example(name):
    plan, rates = example_inputs()
    raw = {'plan': rendered(plan), 'rates': rendered(rates['unknown-exit' if name == 'unknown-exit' else 'complete'])}
    schedule = [25000] * 12 if name == 'even' else [20000] * 10 + [50000] * 2
    terms = {'terms_version': 'aau-pilot-pricing/1.0', 'currency': 'USD',
             'plan_sha256': digest(raw['plan']), 'rates_sha256': digest(raw['rates']),
             'scenario_id': 'expected', 'cost_id': 'model', 'monthly_fee_usd': '200',
             'included_cases': 25000, 'overage_usd': '0' if name == 'fixed' else '0.02',
             'rollover': False, 'monthly_cases': None if name == 'unknown-timing' else schedule,
             'basis': 'synthetic', 'source_ref': 'constructed-example',
             'assumptions': 'Same all-attempt case unit. No other price or workload changes.'}
    return {**raw, 'terms': rendered(terms)}


def _total(value):
    # Only for native, already extended, six-place strings; these can exceed the unit-rate limit.
    return None if value is None else int(value.replace('.', ''))


def build(raw, pins):
    _, _, terms = (_pinned(raw[key], pins[key], key) for key in SOURCES)
    native = review_costs(raw['plan'], raw['rates'], plan_sha256=pins['plan'])
    _exact(terms, {'terms_version', 'currency', 'plan_sha256', 'rates_sha256', 'scenario_id', 'cost_id',
                   'monthly_fee_usd', 'included_cases', 'overage_usd', 'rollover', 'monthly_cases',
                   'basis', 'source_ref', 'assumptions'}, 'terms')
    require(terms['terms_version'] == 'aau-pilot-pricing/1.0' and terms['currency'] == 'USD'
            and terms['plan_sha256'] == pins['plan'] and terms['rates_sha256'] == pins['rates']
            and terms['rollover'] is False and terms['basis'] in ('quote', 'estimate', 'synthetic')
            and _text(terms['source_ref'], 500) and _text(terms['assumptions']))
    scenario = {r['scenario_id']: r for r in native['scenarios']}[terms['scenario_id']]
    line = {r['cost_id']: r for r in scenario['cost_items']}[terms['cost_id']]
    require(line['category'] == 'model_usage' and line['driver'] == 'per_case')
    fee, rate = _micros(terms['monthly_fee_usd']), _micros(terms['overage_usd'])
    allowance = terms['included_cases']
    flat = _total(line['extended_cost_usd'])
    values = exposure(scenario['months'], scenario['cases'], allowance, fee, rate, flat, terms['monthly_cases'])
    unknown = [key for key in scenario['unknown_active_cost_ids'] if key != line['cost_id']]
    # An unknown flat charge was never part of the native known subtotal.
    common = _total(scenario['known_subtotal_usd']) - (0 if flat is None else flat)

    def calendar(row):
        if row is None:
            return None
        monthly = row['monthly_cases']
        subtotal = _usd(common + row['charge_micros'])
        difference = None if flat is None else _usd(row['difference_micros'])
        return {'monthly_cases': monthly, 'overage_cases': row['overage_cases'], 'unused_cases': row['unused_cases'],
                'charge_usd': _usd(row['charge_micros']), 'difference_usd': difference,
                'monthly_charges_usd': [_usd(fee + rate * max(0, n - allowance)) for n in monthly],
                'peak_month_usd': _usd(fee + rate * max(0, max(monthly) - allowance)),
                'known_subtotal_usd': subtotal, 'declared_total_usd': None if unknown else subtotal,
                'declared_total_difference_usd': None if unknown else difference}

    flags, thresholds = [], values['thresholds']
    if scenario['unknown_active_cost_ids']:
        flags.append('unknown_active_costs')
    if thresholds and thresholds['last_lower'] is not None and thresholds['first_higher'] is not None:
        flags.append('timing_changes_price_order')
    if not values['selected']:
        flags.append('monthly_schedule_not_supplied')
    elif flat is not None and values['selected']['difference_micros'] > 0:
        flags.append('supplied_schedule_costs_more')
    result = {'schema': 'aau-pilot-pricing-review/1.0', 'source_sha256': pins, 'terms': terms,
              'native_report_sha256': digest(rendered(native)), 'baseline': scenario,
              'plan_assumptions': native['plan']['assumptions'], 'alternative_unknown_cost_ids': unknown,
              'thresholds': thresholds, **{k: calendar(values[k]) for k in ('minimum', 'maximum', 'selected')},
              'flags': flags, 'exit_code': int(bool(flags)), 'human_review_required': True,
              'approval': 'not_assessed', 'boundary': BOUNDARY}
    files = {'report.json': rendered(result), 'review.html': render(result)}
    require(all(len(data) <= MAX_JSON_BYTES for data in files.values()))
    return result, files


def validate(name, result):
    require(result['exit_code'] == int(name != 'fixed'))
    require(result['baseline']['declared_total_usd'] == (None if name == 'unknown-exit' else '368000.000000'))
    require(result['minimum']['charge_usd'] == '2400.000000')
    require(result['maximum']['charge_usd'] == ('2400.000000' if name == 'fixed' else '7900.000000'))
    if name != 'fixed':
        require(result['thresholds'] == {'last_lower': 29999, 'tie': [30000, 30000], 'first_higher': 30001})
    if name == 'unknown-timing':
        require(result['selected'] is None)
    else:
        lower = name in ('even', 'fixed')
        require(result['selected']['difference_usd'] == ('-600.000000' if lower else '400.000000'))
        require(result['selected']['declared_total_usd'] == (
            None if name == 'unknown-exit' else '367400.000000' if lower else '368400.000000'))


def main(argv=None):
    return run(__doc__, SOURCES, EXAMPLES, example, build, validate, render, argv)


if __name__ == '__main__':
    raise SystemExit(main())
