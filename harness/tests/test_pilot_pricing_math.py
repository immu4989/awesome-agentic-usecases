"""Reconcile monthly price bounds against every allocation in small integer censuses."""
from itertools import product
from pathlib import Path
from runpy import run_path

import pytest

TOOL = Path(__file__).resolve().parents[1] / 'tools/pilot_pricing_math.py'
pytestmark = pytest.mark.skipif(not TOOL.is_file(), reason='checkout-only pilot pricing calculator')


@pytest.fixture(scope='module')
def exposure():
    return run_path(str(TOOL))['exposure']


def invoice(monthly, allowance, fee, rate, baseline):
    # Settle each month separately. Never move a spare unit of allowance to another month.
    overage = unused = charge = 0
    for count in monthly:
        included = min(count, allowance)
        overage += count - included
        unused += allowance - included
        charge += fee + rate * (count - included)
    return {'monthly_cases': list(monthly), 'overage_cases': overage, 'unused_cases': unused,
            'charge_micros': charge, 'difference_micros': None if baseline is None else charge - baseline}


def crossings(prices, baseline):
    if baseline is None:
        return None
    ties = [k for k, charge in prices.items() if charge == baseline]
    return {
        'last_lower': max((k for k, charge in prices.items() if charge < baseline), default=None),
        'tie': [min(ties), max(ties)] if ties else None,
        'first_higher': min((k for k, charge in prices.items() if charge > baseline), default=None),
    }


@pytest.mark.parametrize('fee,rate', [(0, 0), (11, 0), (0, 1), (3, 7)])
def test_exhaustive_monthly_allocations_and_reachable_thresholds(exposure, fee, rate):
    for months, cases in product(range(1, 5), range(8)):
        schedules = [row for row in product(range(cases + 1), repeat=months) if sum(row) == cases]
        for allowance in (0, 1, 2, 3, 8):
            bills = [invoice(row, allowance, fee, rate, None) for row in schedules]
            prices = {bill['overage_cases']: bill['charge_micros'] for bill in bills}
            assert sorted(prices) == list(range(min(prices), max(prices) + 1))
            # Check every attainable tie and both neighboring micro-dollar amounts.
            baselines = {price + d for price in prices.values() for d in (-1, 0, 1) if price + d >= 0}
            for baseline in [None, *sorted(baselines)]:
                result = exposure(months, cases, allowance, fee, rate, baseline, None)
                assert result['selected'] is None
                assert result['thresholds'] == crossings(prices, baseline)
                # Any legitimate witness is fine. Even free overage must retain the usage extremes.
                for field, count in [('minimum', min(prices)), ('maximum', max(prices))]:
                    witness = result[field]['monthly_cases']
                    assert tuple(witness) in schedules and all(type(n) is int for n in witness)
                    assert result[field] == invoice(witness, allowance, fee, rate, baseline)
                    assert result[field]['overage_cases'] == count
            for row, bill in zip(schedules, bills):
                result = exposure(months, cases, allowance, fee, rate, None, list(row))
                assert result['selected'] == bill


@pytest.mark.parametrize('delta', [-1, 0, 1])
def test_billion_case_schedule_distinguishes_single_micros_above_float_precision(exposure, delta):
    # A billion-case range must not require materializing a billion price points.
    monthly = [940_000_000] + [10_000_000] * 6 + [0] * 113
    fee, rate = 1_000_001, 10_000_019
    k = 930_000_000
    baseline = 120 * fee + rate * k + delta
    assert baseline > 2**53
    result = exposure(120, 10**9, 10_000_000, fee, rate, baseline, monthly.copy())
    assert result['minimum']['overage_cases'] == 0
    assert result['maximum']['overage_cases'] == 990_000_000
    assert result['selected'] == invoice(monthly, 10_000_000, fee, rate, baseline)
    assert result['thresholds'] == {
        'last_lower': k if delta > 0 else k - 1,
        'tie': [k, k] if delta == 0 else None,
        'first_higher': k if delta < 0 else k + 1,
    }


def test_maximum_allowance_is_not_limited_to_total_demand(exposure):
    result = exposure(120, 0, 10**9, 1, 1, 120, [0] * 120)
    assert result['selected']['unused_cases'] == 120 * 10**9
    assert result['thresholds'] == {'last_lower': None, 'tie': [0, 0], 'first_higher': None}


def test_refuses_non_integer_costs_counts_and_inconsistent_monthly_ledgers(exposure):
    for index, invalid in product(range(6), [True, False, 1.0, '1', -1]):
        args = [1, 1, 1, 1, 1, 1, None]
        args[index] = invalid
        with pytest.raises(ValueError):
            exposure(*args)
    for index, invalid in [(0, 0), (0, 121), (1, 10**9 + 1), (2, 10**9 + 1)]:
        args = [1, 1, 1, 1, 1, 1, None]
        args[index] = invalid
        with pytest.raises(ValueError):
            exposure(*args)
    for monthly in ([], [1], [1, 1], [1, 0, 0], [-1, 2], [True, 0], [1.0, 0], (1, 0), '10', False):
        with pytest.raises(ValueError):
            exposure(2, 1, 1, 1, 1, None, monthly)
