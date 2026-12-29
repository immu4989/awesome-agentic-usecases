"""Independent finite-completion oracles for descriptive assignment-based bounds."""

from copy import deepcopy
from fractions import Fraction
from itertools import product
import json

import pytest

from aau_harness.pilot_flow_analysis import analyze


ARMS = ('candidate', 'comparator')
OUTCOMES = {1: 'success', 0: 'failure', None: 'missing'}
ARM_KEYS = {'assigned', 'observed', 'successes', 'failures', 'missing', 'omitted_rows',
            'explicit_missing', 'received', 'observed_rate', 'lower', 'upper'}


def fraction(value):
    assert set(value) == {'numerator', 'denominator'}
    assert type(value['numerator']) is int and type(value['denominator']) is int
    result = Fraction(value['numerator'], value['denominator'])
    assert (value['numerator'], value['denominator']) == (result.numerator, result.denominator)
    return result


def fixture(candidate, comparator):
    assignments, observations = {}, {}
    for arm, outcomes in zip(ARMS, (candidate, comparator)):
        for index, outcome in enumerate(outcomes):
            unit = f'{arm}-{index}'
            assignments[unit] = arm
            observations[unit] = {'received': arm, 'outcome': OUTCOMES[outcome]}
    return assignments, observations


def completed_rates(outcomes):
    """Actually fill every unknown bit, rather than reuse the production bound formula."""
    unresolved = [index for index, outcome in enumerate(outcomes) if outcome is None]
    rates = []
    for completion in product((0, 1), repeat=len(unresolved)):
        resolved = list(outcomes)
        for index, bit in zip(unresolved, completion):
            resolved[index] = bit
        rates.append(Fraction(sum(resolved), len(resolved)))
    return rates


@pytest.mark.parametrize('sizes', tuple(product(range(1, 4), repeat=2)))
def test_exact_bounds_and_directions_match_every_small_binary_completion(sizes):
    for outcomes in product((0, 1, None), repeat=sum(sizes)):
        candidate, comparator = outcomes[:sizes[0]], outcomes[sizes[0]:]
        report = analyze(*fixture(candidate, comparator))
        assert set(report) == {'arms', 'contrast'} and set(report['arms']) == set(ARMS)
        rates = [completed_rates(values) for values in (candidate, comparator)]
        for arm, values, completed in zip(ARMS, (candidate, comparator), rates):
            row = report['arms'][arm]
            observed = [bit for bit in values if bit is not None]
            assert set(row) == ARM_KEYS
            assert (row['assigned'], row['observed'], row['successes'], row['failures'], row['missing']) == (
                len(values), len(observed), observed.count(1), observed.count(0), values.count(None))
            assert row['omitted_rows'] == 0 and row['explicit_missing'] == values.count(None)
            assert fraction(row['lower']) == min(completed)
            assert fraction(row['upper']) == max(completed)
            if observed:
                assert fraction(row['observed_rate']) == Fraction(sum(observed), len(observed))
            else:
                assert row['observed_rate'] is None
        differences = [left - right for left, right in product(*rates)]
        low, high = min(differences), max(differences)
        contrast = report['contrast']
        assert set(contrast) == {'lower', 'upper', 'observed_difference', 'direction'}
        assert fraction(contrast['lower']) == low and fraction(contrast['upper']) == high
        expected = ('increase' if all(value > 0 for value in differences) else
                    'decrease' if all(value < 0 for value in differences) else
                    'unchanged' if all(value == 0 for value in differences) else 'uncertain')
        assert contrast['direction'] == expected, (candidate, comparator, differences)
        observed = [[bit for bit in values if bit is not None] for values in (candidate, comparator)]
        if all(observed):
            assert fraction(contrast['observed_difference']) == (
                Fraction(sum(observed[0]), len(observed[0])) - Fraction(sum(observed[1]), len(observed[1])))
        else:
            assert contrast['observed_difference'] is None


def test_unequal_arm_tie_is_unchanged_but_touching_zero_is_uncertain():
    exact = analyze(*fixture((1, 0), (1, 1, 0, 0)))['contrast']
    assert exact['direction'] == 'unchanged' and fraction(exact['lower']) == fraction(exact['upper']) == 0
    for candidate, comparator, endpoint in (((1, None), (0, None), 'lower'),
                                            ((0, None), (1, None), 'upper')):
        contrast = analyze(*fixture(candidate, comparator))['contrast']
        assert fraction(contrast[endpoint]) == 0 and contrast['direction'] == 'uncertain'


def test_observed_lead_does_not_establish_an_all_assigned_or_causal_lead():
    report = analyze(*fixture((1, None, None), (0, None)))
    assert fraction(report['contrast']['observed_difference']) == 1
    assert fraction(report['contrast']['lower']) == Fraction(-1, 6)
    assert fraction(report['contrast']['upper']) == 1
    assert report['contrast']['direction'] == 'uncertain'
    assert set(report) == {'arms', 'contrast'}  # No effect estimate, confidence interval or approval.


def test_crossover_nonuse_unknown_and_omission_never_reassign_or_drop_units():
    assignments, observations = fixture((1, 0, None, None), (0, 1))
    observations['candidate-0']['received'] = 'comparator'
    observations['candidate-1']['received'] = 'none'
    observations['candidate-2']['received'] = 'unknown'
    del observations['candidate-3']
    observations['comparator-0']['received'] = 'candidate'
    observations['comparator-1']['received'] = 'none'
    report = analyze(assignments, observations)
    candidate, comparator = (report['arms'][arm] for arm in ARMS)
    assert candidate['received'] == {'candidate': 0, 'comparator': 1, 'none': 1, 'unknown': 1, 'unrecorded': 1}
    assert comparator['received'] == {'candidate': 1, 'comparator': 0, 'none': 1, 'unknown': 0, 'unrecorded': 0}
    assert (candidate['assigned'], candidate['successes'], candidate['failures'], candidate['missing']) == (4, 1, 1, 2)
    assert (candidate['explicit_missing'], candidate['omitted_rows']) == (1, 1)
    assert fraction(candidate['lower']) == Fraction(1, 4) and fraction(candidate['upper']) == Fraction(3, 4)
    assert fraction(comparator['observed_rate']) == Fraction(1, 2)
    for row in report['arms'].values():
        assert sum(row['received'].values()) == row['assigned']
        assert row['missing'] == row['explicit_missing'] + row['omitted_rows']


def test_known_outcome_with_unknown_receipt_is_not_missing_followup():
    assignments, observations = fixture((1,), (0,))
    for row in observations.values():
        row['received'] = 'unknown'
    report = analyze(assignments, observations)
    assert report['contrast']['direction'] == 'increase'
    for row in report['arms'].values():
        assert row['received']['unknown'] == 1 and row['missing'] == row['omitted_rows'] == 0


def test_all_omitted_and_all_explicit_missing_have_same_bounds_not_same_coverage():
    assignments, observations = fixture((None, None), (None, None, None))
    explicit, omitted = analyze(assignments, observations), analyze(assignments, {})
    assert explicit['contrast'] == omitted['contrast']
    assert fraction(explicit['contrast']['lower']) == -1 and fraction(explicit['contrast']['upper']) == 1
    assert explicit['contrast']['observed_difference'] is None
    for arm, count in zip(ARMS, (2, 3)):
        assert explicit['arms'][arm]['explicit_missing'] == omitted['arms'][arm]['omitted_rows'] == count
        assert explicit['arms'][arm]['received'][arm] == omitted['arms'][arm]['received']['unrecorded'] == count
        assert explicit['arms'][arm]['omitted_rows'] == omitted['arms'][arm]['explicit_missing'] == 0


def test_analysis_is_order_invariant_nonmutating_and_emits_no_identifiers():
    assignments = {'PRIVATE_case_alpha': 'candidate', 'PRIVATE_case_beta': 'comparator'}
    observations = {'PRIVATE_case_alpha': {'received': 'none', 'outcome': 'failure'}}
    original = deepcopy((assignments, observations))
    result = analyze(assignments, observations)
    assert result == analyze(dict(reversed(list(assignments.items()))), observations)
    assert (assignments, observations) == original
    serialized = json.dumps(result, allow_nan=False)
    assert not any(unit in serialized for unit in assignments)


@pytest.mark.parametrize('assignments,observations', [
    (None, {}), ([], {}), ({}, {}), ({'a': 'candidate'}, {}),
    ({'a': 'candidate', 'b': True}, {}), ({'a': 'candidate', 'b': 'unknown'}, {}),
    ({'': 'candidate', 'b': 'comparator'}, {}), ({False: 'candidate', 'b': 'comparator'}, {}),
    ({'a' * 65: 'candidate', 'b': 'comparator'}, {}), ({'bad.id': 'candidate', 'b': 'comparator'}, {}),
    ({'a': 'candidate', 'b': 'comparator'}, None), ({'a': 'candidate', 'b': 'comparator'}, []),
    ({'a': 'candidate', 'b': 'comparator'}, {'orphan': {'received': 'candidate', 'outcome': 'success'}}),
    ({'a': 'candidate', 'b': 'comparator'}, {'a': None}),
    ({'a': 'candidate', 'b': 'comparator'}, {'a': {'received': 'candidate'}}),
    ({'a': 'candidate', 'b': 'comparator'}, {'a': {'outcome': 'success'}}),
    ({'a': 'candidate', 'b': 'comparator'}, {'a': {'received': 'candidate', 'outcome': True}}),
    ({'a': 'candidate', 'b': 'comparator'}, {'a': {'received': None, 'outcome': 'missing'}}),
    ({'a': 'candidate', 'b': 'comparator'}, {'a': {'received': 'other', 'outcome': 'failure'}}),
    ({'a': 'candidate', 'b': 'comparator'}, {'a': {'received': 'none', 'outcome': 'unknown'}}),
    ({'a': 'candidate', 'b': 'comparator'}, {'a': {'received': 'none', 'outcome': 'missing', 'score': 1}}),
])
def test_invalid_inputs_fail_closed(assignments, observations):
    with pytest.raises(ValueError):
        analyze(assignments, observations)


def test_invalid_orphan_identifier_is_not_disclosed_in_error():
    assignments = {'PRIVATE_case_alpha': 'candidate', 'PRIVATE_case_beta': 'comparator'}
    observations = {'PRIVATE_orphan_sensitive': {'received': 'candidate', 'outcome': 'success'}}
    with pytest.raises(ValueError) as caught:
        analyze(assignments, observations)
    assert not any(unit in str(caught.value) for unit in (*assignments, *observations))


def test_assignment_limit_counts_omitted_rows_too():
    assignments = {f'unit-{index}': ARMS[index % 2] for index in range(10_000)}
    report = analyze(assignments, {})
    assert all(row['assigned'] == row['missing'] == 5000 for row in report['arms'].values())
    assignments['unit-over-limit'] = 'candidate'
    with pytest.raises(ValueError):
        analyze(assignments, {})
