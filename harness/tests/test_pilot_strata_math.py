"""Independent finite-completion oracles for descriptive, not causal, comparisons."""

from copy import deepcopy
from fractions import Fraction
import importlib.util
from itertools import product
import json
from pathlib import Path
import sys

import pytest

from aau_harness.pilot_flow_analysis import analyze


SOURCE = Path(__file__).resolve().parents[2] / 'harness/tools/pilot_strata_math.py'
if sys.version_info < (3, 11) or not SOURCE.is_file():
    pytest.skip('the stratification helper is checkout-only and requires Python 3.11+', allow_module_level=True)
SPEC = importlib.util.spec_from_file_location('independent_pilot_strata_math', SOURCE)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
compare = MODULE.compare
ARMS = ('candidate', 'comparator')
OUTCOMES = {0: 'failure', 1: 'success', None: 'missing'}


def fraction(value):
    assert set(value) == {'numerator', 'denominator'}
    assert type(value['numerator']) is type(value['denominator']) is int
    assert value['denominator'] > 0
    result = Fraction(value['numerator'], value['denominator'])
    assert (result.numerator, result.denominator) == (value['numerator'], value['denominator'])
    return result


def fixture(groups):
    assignments, observations, strata = {}, {}, {}
    for name, candidate, comparator in groups:
        for arm, outcomes in zip(ARMS, (candidate, comparator)):
            for outcome in outcomes:
                unit = f'private-unit-{len(assignments)}'
                assignments[unit], strata[unit] = arm, name
                observations[unit] = {'received': arm, 'outcome': OUTCOMES[outcome]}
    return assignments, observations, strata


def check_range(actual, possible):
    lower, upper = min(possible), max(possible)
    assert fraction(actual['lower']) == lower and fraction(actual['upper']) == upper
    # Classify all realized completions, including equality, not a rounded mean.
    direction = ('increase' if all(value > 0 for value in possible) else
                 'decrease' if all(value < 0 for value in possible) else
                 'unchanged' if all(value == 0 for value in possible) else 'uncertain')
    assert actual['direction'] == direction


def assert_complete_oracle(report, assignments, observations, strata):
    """Fill every unresolved unit with every binary value before computing rates."""
    assert set(report) == {'overall', 'groups', 'standardized', 'unsupported_groups', 'reversal'}
    assert report['overall'] == analyze(assignments, observations)  # Preserve the native coverage census too.
    names = sorted(set(strata.values()))
    members = {(name, arm): [unit for unit in assignments if strata[unit] == name and assignments[unit] == arm]
               for name in names for arm in ARMS}
    weights = {name: Fraction(sum(strata[unit] == name for unit in assignments), len(assignments)) for name in names}
    known = {unit: {'success': 1, 'failure': 0, 'missing': None}[observations[unit]['outcome']]
             if unit in observations else None for unit in assignments}
    unresolved = [unit for unit, value in known.items() if value is None]
    unsupported = [name for name in names if any(not members[name, arm] for arm in ARMS)]
    rates = {key: [] for key in members}
    contrasts = {name: [] for name in names if name not in unsupported}
    pooled, standardized = [], []
    for bits in product((0, 1), repeat=len(unresolved)):
        completed = {**known, **dict(zip(unresolved, bits))}
        arm_rates = [Fraction(sum(completed[unit] for unit in assignments if assignments[unit] == arm),
                              sum(value == arm for value in assignments.values())) for arm in ARMS]
        pooled.append(arm_rates[0] - arm_rates[1])
        for key, units in members.items():
            if units:
                rates[key].append(Fraction(sum(completed[unit] for unit in units), len(units)))
        for name in contrasts:
            contrasts[name].append(rates[name, 'candidate'][-1] - rates[name, 'comparator'][-1])
        if not unsupported:
            standardized.append(sum(weights[name] * contrasts[name][-1] for name in names))
    check_range(report['overall']['contrast'], pooled)
    assert [row['name'] for row in report['groups']] == names
    assert report['unsupported_groups'] == unsupported
    for row in report['groups']:
        name = row['name']
        assert set(row) == {'name', 'assigned', 'weight', 'arms', 'contrast'}
        assert set(row['arms']) == set(ARMS)
        assert row['assigned'] == sum(strata[unit] == name for unit in assignments)
        assert fraction(row['weight']) == weights[name]
        for arm in ARMS:
            cell, units = row['arms'][arm], members[name, arm]
            values = [known[unit] for unit in units]
            assert set(cell) == {'assigned', 'successes', 'failures', 'missing', 'lower', 'upper'}
            assert (cell['assigned'], cell['successes'], cell['failures'], cell['missing']) == (
                len(units), values.count(1), values.count(0), values.count(None))
            if units:
                assert fraction(cell['lower']) == min(rates[name, arm])
                assert fraction(cell['upper']) == max(rates[name, arm])
            else:
                assert cell['lower'] is cell['upper'] is None
        if name in unsupported:
            assert row['contrast'] is None
        else:
            assert set(row['contrast']) == {'lower', 'upper', 'direction'}
            check_range(row['contrast'], contrasts[name])
    assert sum(fraction(row['weight']) for row in report['groups']) == 1
    if unsupported:
        assert report['standardized'] is None and report['reversal'] is False
    else:
        assert set(report['standardized']) == {'lower', 'upper', 'direction'}
        check_range(report['standardized'], standardized)
        strict_opposites = ((min(pooled) > 0 and max(standardized) < 0) or
                            (max(pooled) < 0 and min(standardized) > 0))
        assert report['reversal'] is strict_opposites


@pytest.mark.parametrize('sizes', [((1, 1), (1, 1)), ((2, 1), (1, 1)), ((2, 1), (1, 2)), ((2, 2),)])
def test_all_small_missing_completions_with_full_denominators_and_uneven_groups(sizes):
    names = ('zulu', 'alpha')  # Deliberately unsorted input.
    for outcomes in product((0, 1, None), repeat=sum(sum(pair) for pair in sizes)):
        groups, offset = [], 0
        for name, (left, right) in zip(names, sizes):
            groups.append((name, outcomes[offset:offset + left], outcomes[offset + left:offset + left + right]))
            offset += left + right
        inputs = fixture(groups)
        assert_complete_oracle(compare(*inputs), *inputs)


def simpson():
    return fixture([('easy', (1,) * 9 + (0,), (1,)), ('hard', (0,), (1,) + (0,) * 9)])


def test_strict_simpson_reversal_and_reverse_direction_are_both_reported():
    inputs = simpson()
    report = compare(*inputs)
    assert_complete_oracle(report, *inputs)
    assert fraction(report['overall']['contrast']['lower']) == Fraction(7, 11)
    assert fraction(report['standardized']['lower']) == Fraction(-1, 10)
    assert all(row['contrast']['direction'] == 'decrease' for row in report['groups'])
    assert report['reversal'] is True
    assignments, observations, strata = inputs
    swapped = {unit: ARMS[1 - ARMS.index(arm)] for unit, arm in assignments.items()}
    reverse = compare(swapped, observations, strata)
    assert_complete_oracle(reverse, swapped, observations, strata)
    assert reverse['overall']['contrast']['direction'] == 'decrease'
    assert reverse['standardized']['direction'] == 'increase' and reverse['reversal'] is True


def test_ties_and_ranges_touching_zero_are_not_strict_reversals():
    inputs = fixture([('easy', (1, 1, 1), (1,)), ('hard', (0,), (0, 0, 0))])
    report = compare(*inputs)
    assert_complete_oracle(report, *inputs)
    assert report['overall']['contrast']['direction'] == 'increase'
    assert report['standardized']['direction'] == 'unchanged' and report['reversal'] is False
    assignments, observations, strata = simpson()
    for group, arm, outcome in (('easy', 'candidate', 'failure'), ('hard', 'comparator', 'success')):
        unit = next(unit for unit in assignments if strata[unit] == group and assignments[unit] == arm
                    and observations[unit]['outcome'] == outcome)
        observations[unit]['outcome'] = 'missing'
    report = compare(assignments, observations, strata)
    assert_complete_oracle(report, assignments, observations, strata)
    assert report['overall']['contrast']['direction'] == 'increase'
    assert fraction(report['standardized']['upper']) == 0
    assert report['standardized']['direction'] == 'uncertain' and report['reversal'] is False


def test_unsupported_strata_keep_their_weight_and_withhold_entire_standardization():
    inputs = fixture([('zulu', (1, None), ()), ('alpha', (1,), (0,)), ('middle', (), (0, 0, 0))])
    report = compare(*inputs)
    assert_complete_oracle(report, *inputs)
    assert report['overall']['contrast']['direction'] == 'increase'
    assert report['unsupported_groups'] == ['middle', 'zulu'] and report['standardized'] is None
    assert [fraction(row['weight']) for row in report['groups']] == [Fraction(2, 7), Fraction(3, 7), Fraction(2, 7)]


def test_all_omitted_or_explicit_missing_retains_ranges_and_native_coverage_distinction():
    assignments, observations, strata = fixture([('large', (None, None), (None,)), ('small', (None,), (None,))])
    explicit, omitted = compare(assignments, observations, strata), compare(assignments, {}, strata)
    assert_complete_oracle(explicit, assignments, observations, strata)
    assert_complete_oracle(omitted, assignments, {}, strata)
    assert explicit['groups'] == omitted['groups'] and explicit['standardized'] == omitted['standardized']
    assert fraction(explicit['standardized']['lower']) == -1 and fraction(explicit['standardized']['upper']) == 1
    assert explicit['overall']['arms']['candidate']['explicit_missing'] == 3
    assert omitted['overall']['arms']['candidate']['omitted_rows'] == 3


def test_crossover_nonuse_and_unknown_receipt_never_reassign_or_impute_outcomes():
    assignments, observations, strata = fixture([('large', (1, 0), (0,)), ('small', (None,), (1,))])
    original = compare(assignments, observations, strata)
    for index, row in enumerate(observations.values()):
        row['received'] = ('comparator', 'none', 'candidate', 'unknown')[index % 4]
    report = compare(assignments, observations, strata)
    assert_complete_oracle(report, assignments, observations, strata)
    assert report['groups'] == original['groups'] and report['standardized'] == original['standardized']
    assert report['overall']['arms'] != original['overall']['arms']


def test_order_invariance_input_preservation_and_no_unit_identifiers_or_causal_fields():
    inputs = fixture([('zulu', (1, None), (0,)), ('alpha', (0,), (1,))])
    before = deepcopy(inputs)
    report = compare(*inputs)
    reversed_inputs = tuple(dict(reversed(list(value.items()))) for value in inputs)
    assert compare(*reversed_inputs) == report and inputs == before
    serialized = json.dumps(report, allow_nan=False)
    assert not any(unit in serialized for unit in inputs[0])
    assert not any(claim in serialized for claim in ('causal_effect', 'confidence_interval', 'approval'))


@pytest.mark.parametrize('strata', [None, [], {}, {'a': 'one'}, {'a': 'one', 'b': 'one', 'orphan': 'one'},
                                   {'a': 'one', 'wrong-unit': 'one'}])
def test_strata_must_exactly_cover_every_assigned_unit_including_omissions(strata):
    with pytest.raises(ValueError):
        compare({'a': 'candidate', 'b': 'comparator'}, {}, strata)


@pytest.mark.parametrize('label', ['', 'Upper', ' space', 'space ', '1number', '-dash', 'a/b', 'é',
                                  'a' * 33, '\ud800', None, True, 1, [], {}])
def test_invalid_stratum_names_fail_closed(label):
    with pytest.raises(ValueError):
        compare({'a': 'candidate', 'b': 'comparator'}, {}, {'a': 'valid', 'b': label})


def test_twenty_strata_and_longest_slug_allowed_but_twenty_one_refused():
    inputs = fixture([(f'g{index:02}', (None,), (None,)) for index in range(20)])
    assignments, observations, strata = inputs
    strata = {unit: 'a' * 32 if name == 'g00' else name for unit, name in strata.items()}
    report = compare(assignments, observations, strata)
    assert len(report['groups']) == 20 and all(fraction(row['weight']) == Fraction(1, 20) for row in report['groups'])
    assert report['standardized']['direction'] == 'uncertain'
    strata[next(iter(assignments))] = 'new_21st-group'
    with pytest.raises(ValueError):
        compare(assignments, observations, strata)


@pytest.mark.parametrize('assignments,observations', [
    (None, {}), ({}, {}), ({'a': 'candidate'}, {}), ({'a': 'candidate', 'b': True}, {}),
    ({'a': 'candidate', 'b': 'comparator'}, None),
    ({'a': 'candidate', 'b': 'comparator'}, {'a': {'received': 'none', 'outcome': True}}),
    ({'a': 'candidate', 'b': 'comparator'}, {'a': {'received': 'none', 'outcome': 'success', 'weight': 5}}),
    ({'a': 'candidate', 'b': 'comparator'}, {'PRIVATE_ORPHAN': {'received': 'none', 'outcome': 'success'}}),
])
def test_native_invalid_inputs_are_not_sanitized_or_disclosed(assignments, observations):
    with pytest.raises(ValueError) as caught:
        compare(assignments, observations, {'a': 'one', 'b': 'one'})
    assert 'PRIVATE_ORPHAN' not in str(caught.value)
