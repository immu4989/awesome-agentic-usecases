"""Exact cost bounds for monthly allowances that expire without rollover."""


def _thresholds(low, high, fixed, rate, baseline):
    if baseline is None:
        return None
    budget = baseline - fixed
    if rate == 0:
        return {'last_lower': high if budget > 0 else None,
                'tie': [low, high] if budget == 0 else None,
                'first_higher': low if budget < 0 else None}

    # Costs are integral micro-USD. Strictly lower means at most budget minus one.
    quotient, remainder = divmod(budget, rate)
    last = min(high, (budget - 1) // rate)
    first = max(low, quotient + 1)
    return {'last_lower': last if last >= low else None,
            'tie': [quotient, quotient] if not remainder and low <= quotient <= high else None,
            'first_higher': first if first <= high else None}


def exposure(months, cases, allowance, fee_micros, overage_micros, baseline_micros, monthly_cases):
    """Compare a monthly fee plus overage with an optional *total* baseline.

    For N cases, M months and A included per month, a balanced split uses
    min(N, M*A) included cases, the most possible. Concentrating all cases
    in one month uses min(N, A), the least: either some month reaches A,
    or all N cases are included. Subtract those counts from N for the two
    overage bounds. Every intervening integer is attainable: while overage
    exceeds its minimum, move one excess case to a month with unused capacity.
    Such a month exists because fewer than min(N, M*A) cases are included.
    This reduces the overage by exactly one. No such moves need be simulated.
    """
    if (type(months) is not int or not 1 <= months <= 120
            or any(type(n) is not int or not 0 <= n <= 10**9 for n in (cases, allowance))
            or any(type(n) is not int or n < 0 for n in (fee_micros, overage_micros))
            or (baseline_micros is not None and (type(baseline_micros) is not int or baseline_micros < 0))):
        raise ValueError('pilot_pricing_invalid_input')
    if monthly_cases is not None and (
            type(monthly_cases) is not list or len(monthly_cases) != months
            or any(type(n) is not int or n < 0 for n in monthly_cases) or sum(monthly_cases) != cases):
        raise ValueError('pilot_pricing_invalid_months')

    fixed = months * fee_micros

    def price(schedule):
        excess = sum(max(n - allowance, 0) for n in schedule)
        unused = sum(max(allowance - n, 0) for n in schedule)
        charge = fixed + excess * overage_micros
        return {'monthly_cases': schedule, 'overage_cases': excess, 'unused_cases': unused,
                'charge_micros': charge,
                'difference_micros': None if baseline_micros is None else charge - baseline_micros}

    base, extra = divmod(cases, months)
    minimum = price([base + 1] * extra + [base] * (months - extra))
    maximum = price([cases] + [0] * (months - 1))
    return {'minimum': minimum, 'maximum': maximum,
            'selected': None if monthly_cases is None else price(monthly_cases.copy()),
            'thresholds': _thresholds(minimum['overage_cases'], maximum['overage_cases'],
                                      fixed, overage_micros, baseline_micros)}
