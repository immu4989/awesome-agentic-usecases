"""Independent case-census oracles using complete native coverage packets."""

from copy import deepcopy
from fractions import Fraction
from itertools import product
import json

import pytest

from aau_harness.agent_bom import digest, rendered
from aau_harness.catalog_cli import main
from aau_harness.case_mix import create_pack, verify_pack
from aau_harness.coverage_review import create_coverage_pack, verify_coverage_pack
from aau_harness.eval_import import import_observations


def plan():
    return {'plan_version': 'aau-coverage-plan/1.0', 'purpose': 'Independent synthetic case-mix test.',
            'dimensions': {'channel': ['self-service', 'assisted']}, 'minimum_cases': 1,
            'minimum_complete_repeats': 2, 'required_metrics': ['completion', 'authorization'],
            'cell_overrides': []}


def cases(channel, successes, total):
    return [(channel, 'success')] * successes + [(channel, 'failure')] * (total - successes)


def source(directory, specification, *, control=None, repeats=None, scoring=None, raw_plan=None, extra=False):
    control = deepcopy(control or plan())
    repeats = control['minimum_complete_repeats'] if repeats is None else repeats
    items, rows = [], []
    for i, (attributes, state) in enumerate(specification):
        attributes = attributes if isinstance(attributes, dict) else {'channel': attributes}
        identity = f'case-{i:03}'
        item = {'scenario_id': identity, 'scenario_sha256': digest(f'synthetic case {i}'.encode()),
                'attributes': attributes}
        items.append(item)
        if state == 'absent':
            continue
        for repeat in range(repeats):
            metrics = {'completion': 1, 'authorization': 1}
            if state == 'failure' and repeat == repeats - 1:
                metrics['authorization'] = 0
            if state in ('unknown', 'failed-missing') and repeat == repeats - 1:
                metrics.pop('authorization')
            if state == 'failed-missing' and repeat == 0:
                metrics['completion'] = 0
            if isinstance(state, (int, float)):
                metrics['completion'] = state
            if extra:
                metrics['unrequired-nonbinary-score'] = .25
            rows.append({'scenario_id': identity, 'repeat': repeat, 'metrics': metrics})
    observed = sorted({r['scenario_id'] for r in rows})
    recording = {'format_version': 'aau-recorded-observations/1.0', 'source_label': 'Synthetic only',
                 'scenario_ids': observed, 'n_repeats': repeats, 'observations': rows,
                 'evaluation_context': {'context_version': 'aau-evaluation-context/1.0',
                     'scenario_sha256': {i['scenario_id']: i['scenario_sha256'] for i in items
                                        if i['scenario_id'] in observed},
                     'config_sha256': digest(directory.name.encode()),
                     'scoring_sha256': scoring or {'binary': digest(b'fixed synthetic scoring')}}}
    inventory = {'inventory_version': 'aau-coverage-inventory/1.0', 'source_label': 'Synthetic only', 'items': items}
    raw = rendered(control) if raw_plan is None else raw_plan
    native = create_coverage_pack(raw, rendered(inventory), rendered(import_observations(recording)),
                                  directory, plan_sha256=digest(raw))
    assert verify_coverage_pack(directory, plan_sha256=digest(raw)) == native
    return directory


def request(baseline, candidate, control=None, weights=None):
    control = control or plan()
    names = sorted(control['dimensions'])
    cells = [dict(zip(names, values)) for values in product(*(control['dimensions'][n] for n in names))]
    return {'request_version': 'aau-case-mix-request/1.0',
            'plan_sha256': digest((baseline / 'plan.json').read_bytes()),
            **{role: {member + '_sha256': digest((directory / (member + '.json')).read_bytes())
                      for member in ('inventory', 'evaluation')}
               for role, directory in (('baseline', baseline), ('candidate', candidate))},
            'weights': [{'coordinates': cell, 'weight': 1 if weights is None else weights[i]}
                        for i, cell in enumerate(cells)]}


def review(tmp_path, before, after, *, control=None, weights=None, **candidate_options):
    baseline = source(tmp_path / 'baseline', before, control=control)
    candidate = source(tmp_path / 'candidate', after, control=control, **candidate_options)
    raw = rendered(request(baseline, candidate, control, weights))
    directory = tmp_path / 'comparison'
    result = create_pack(raw, baseline, candidate, directory, request_sha256=digest(raw))
    assert verify_pack(directory, request_sha256=digest(raw)) == result
    return result, directory, raw


def cell(report, **coordinates):
    return next(row for row in report['cells'] if row['coordinates'] == coordinates)


def exact(bounds, value):
    assert bounds['lower'] == pytest.approx(float(value))
    assert bounds['upper'] == pytest.approx(float(value))
    assert bounds['value'] == pytest.approx(float(value))


def fraction_value(record, expected):
    expected = Fraction(expected)
    assert set(record) == {'numerator', 'denominator', 'value'}
    assert type(record['numerator']) is type(record['denominator']) is int
    assert (record['numerator'], record['denominator']) == (expected.numerator, expected.denominator)
    assert record['value'] == pytest.approx(float(expected))


def decomposition(report, supplied):
    """Symmetric identity from independent counts, not the report's rates or weights."""
    result = report['decomposition']
    assert result['status'] == 'computed'
    total_before = sum(row[1] for row in supplied.values())
    total_after = sum(row[3] for row in supplied.values())
    totals = {'within_cell': Fraction(0), 'composition': Fraction(0), 'raw_change': Fraction(0)}
    assert {row['coordinates']['channel'] for row in result['cells']} == set(supplied)
    assert len(result['cells']) == len(supplied)
    for channel, (success_before, count_before, success_after, count_after) in supplied.items():
        before, after = Fraction(success_before, count_before), Fraction(success_after, count_after)
        share_before, share_after = Fraction(count_before, total_before), Fraction(count_after, total_after)
        expected = {'within_cell': (share_before + share_after) * (after - before) / 2,
                    'composition': (before + after) * (share_after - share_before) / 2,
                    'raw_change': share_after * after - share_before * before}
        assert expected['within_cell'] + expected['composition'] == expected['raw_change']
        row = next(row for row in result['cells'] if row['coordinates'] == {'channel': channel})
        for key, value in expected.items():
            fraction_value(row[key], value)
            totals[key] += value
    for key, value in totals.items():
        fraction_value(result[key], value)
    assert totals['within_cell'] + totals['composition'] == totals['raw_change']


def withheld(report):
    result = report['decomposition']
    assert result['status'] == 'withheld' and result['cells'] == []
    assert all(result[key] is None for key in ('within_cell', 'composition', 'raw_change'))


def test_independent_simpson_reversal_and_exact_native_retention(tmp_path):
    before = cases('self-service', 9, 10) + cases('assisted', 40, 100)
    after = cases('self-service', 80, 100) + cases('assisted', 3, 10)
    report, directory, _ = review(tmp_path, before, after)
    exact(report['raw']['baseline'], Fraction(49, 110))
    exact(report['raw']['candidate'], Fraction(83, 110))
    exact(report['raw']['delta'], Fraction(34, 110))
    exact(report['standardized']['baseline'], Fraction(13, 20))
    exact(report['standardized']['candidate'], Fraction(11, 20))
    exact(report['standardized']['delta'], Fraction(-1, 10))
    assert report['raw']['direction'] == 'increase'
    assert report['standardized']['direction'] == 'decrease'
    assert report['reversal'] is True and report['exit_code'] == 1
    assert all(row['direction'] == 'decrease' for row in report['cells'])
    decomposition(report, {'self-service': (9, 10, 80, 100), 'assisted': (40, 100, 3, 10)})
    fraction_value(report['decomposition']['within_cell'], Fraction(-1, 10))
    fraction_value(report['decomposition']['composition'], Fraction(9, 22))
    fraction_value(report['decomposition']['raw_change'], Fraction(17, 55))
    for role in ('baseline', 'candidate'):
        for original in (tmp_path / role).iterdir():
            assert (directory / role / original.name).read_bytes() == original.read_bytes()
    assert {p.name for p in directory.iterdir()} == {
        'baseline', 'candidate', 'request.json', 'report.json', 'review.html', 'manifest.json'}
    reversed_request = rendered(request(tmp_path / 'candidate', tmp_path / 'baseline'))
    swapped = create_pack(reversed_request, tmp_path / 'candidate', tmp_path / 'baseline', tmp_path / 'swapped',
                          request_sha256=digest(reversed_request))
    decomposition(swapped, {'self-service': (80, 100, 9, 10), 'assisted': (3, 10, 40, 100)})
    for key in ('within_cell', 'composition', 'raw_change'):
        original = report['decomposition'][key]
        fraction_value(swapped['decomposition'][key], -Fraction(original['numerator'], original['denominator']))


@pytest.mark.parametrize('weights', [(1, 1), (3, 1), (1, 7), (1_000_000, 1_000_000)])
def test_integer_weight_fraction_oracle_and_case_not_repeat_denominator(tmp_path, weights):
    before = cases('self-service', 1, 2) + cases('assisted', 1, 4)
    after = cases('self-service', 3, 4) + cases('assisted', 1, 2)
    report, _, _ = review(tmp_path, before, after, weights=weights, extra=True)
    left = (weights[0] * Fraction(1, 2) + weights[1] * Fraction(1, 4)) / sum(weights)
    right = (weights[0] * Fraction(3, 4) + weights[1] * Fraction(1, 2)) / sum(weights)
    exact(report['standardized']['baseline'], left)
    exact(report['standardized']['candidate'], right)
    exact(report['standardized']['delta'], right - left)
    exact(report['raw']['baseline'], Fraction(2, 6))
    assert cell(report, channel='self-service')['baseline']['cases'] == 2
    assert report['exit_code'] == 0 and report['reversal'] is False
    # The observed-mixture identity is unchanged by any externally chosen reference weights.
    decomposition(report, {'self-service': (1, 2, 3, 4), 'assisted': (1, 4, 1, 2)})
    fraction_value(report['decomposition']['within_cell'], Fraction(1, 4))
    fraction_value(report['decomposition']['composition'], Fraction(1, 12))


def test_masked_cell_regression_is_not_cleared_by_aggregate_gain(tmp_path):
    before = cases('self-service', 0, 2) + cases('assisted', 2, 2)
    after = cases('self-service', 2, 2) + cases('assisted', 1, 2)
    report, _, _ = review(tmp_path, before, after)
    assert report['raw']['direction'] == report['standardized']['direction'] == 'increase'
    assert cell(report, channel='assisted')['direction'] == 'decrease'
    assert report['reversal'] is False and report['exit_code'] == 1
    decomposition(report, {'self-service': (0, 2, 2, 2), 'assisted': (2, 2, 1, 2)})
    fraction_value(report['decomposition']['composition'], 0)


def test_known_zero_dominates_missing_metric_but_absent_cases_stay_unknown(tmp_path):
    before = cases('self-service', 3, 3) + cases('assisted', 1, 1)
    after = [('self-service', state) for state in ('failed-missing', 'unknown', 'absent')] + [('assisted', 'success')]
    report, _, _ = review(tmp_path, before, after)
    current = cell(report, channel='self-service')['candidate']
    assert {k: current[k] for k in ('cases', 'successes', 'failures', 'unknown')} == {
        'cases': 3, 'successes': 0, 'failures': 1, 'unknown': 2}
    assert current['complete_cases'] == 0 and current['coverage'] == 'coverage_not_met'
    assert current['lower'] == 0 and current['upper'] == 1
    assert current['value'] is None
    assert report['raw']['candidate']['lower'] == .25
    assert report['raw']['candidate']['upper'] == .75
    assert report['standardized']['candidate']['lower'] == .5
    assert report['standardized']['candidate']['upper'] == 1
    assert report['exit_code'] == 1
    withheld(report)


def test_met_coverage_floor_keeps_partial_case_known_zero_in_joint_denominator(tmp_path):
    before = cases('self-service', 2, 2) + cases('assisted', 1, 1)
    after = [('self-service', 'success'), ('self-service', 'failed-missing'), ('assisted', 'success')]
    report, _, _ = review(tmp_path, before, after)
    current = cell(report, channel='self-service')['candidate']
    assert current['coverage'] == 'coverage_met' and current['complete_cases'] == 1
    assert {k: current[k] for k in ('cases', 'successes', 'failures', 'unknown')} == {
        'cases': 2, 'successes': 1, 'failures': 1, 'unknown': 0}
    exact(current, Fraction(1, 2))
    exact(report['raw']['candidate'], Fraction(2, 3))
    exact(report['standardized']['candidate'], Fraction(3, 4))
    assert report['exit_code'] == 1


def test_missing_required_cell_keeps_its_weight_and_unknown_unit_interval(tmp_path):
    report, _, _ = review(tmp_path, [('self-service', 'success'), ('assisted', 'success')],
                          [('self-service', 'success')])
    missing = cell(report, channel='assisted')['candidate']
    assert missing['cases'] == 0 and missing['lower'] == 0 and missing['upper'] == 1
    assert missing['value'] is None
    exact(report['raw']['candidate'], 1)
    assert report['standardized']['candidate']['lower'] == .5
    assert report['standardized']['candidate']['upper'] == 1
    assert report['standardized']['delta']['lower'] == -.5
    assert report['standardized']['delta']['upper'] == 0
    assert report['standardized']['direction'] == 'uncertain' and report['exit_code'] == 1
    withheld(report)


def test_null_attribute_widens_only_compatible_cells_without_imputation(tmp_path):
    control = plan()
    control['dimensions']['language'] = ['english', 'spanish']
    before = [({'channel': channel, 'language': language}, 'success')
              for channel, language in product(control['dimensions']['channel'], control['dimensions']['language'])]
    after = before + [({'channel': None, 'language': 'english'}, 'success')]
    report, _, _ = review(tmp_path, before, after, control=control)
    for row in report['cells']:
        current = row['candidate']
        if row['coordinates']['language'] == 'english':
            assert current['lower'] == 0 and current['upper'] == 1 and current['value'] is None
        else:
            exact(current, 1)
    exact(report['raw']['candidate'], 1)
    assert report['standardized']['candidate']['lower'] == .5
    assert report['standardized']['candidate']['upper'] == 1 and report['exit_code'] == 1
    withheld(report)


def test_native_coverage_floor_gap_is_not_cleared_by_exact_success_scores(tmp_path):
    control = plan()
    control['minimum_cases'] = 3
    rows = [('self-service', 'success'), ('assisted', 'success')]
    report, _, _ = review(tmp_path, rows, rows, control=control)
    exact(report['raw']['baseline'], 1)
    assert report['raw']['direction'] == 'unchanged' and report['exit_code'] == 1
    for side in ('baseline', 'candidate'):
        assert report['standardized'][side]['lower'] == 0
        assert report['standardized'][side]['upper'] == 1
        assert report['standardized'][side]['value'] is None
    withheld(report)


@pytest.fixture
def pair(tmp_path):
    rows = [('self-service', 'success'), ('assisted', 'success')]
    baseline, candidate = (source(tmp_path / role, rows) for role in ('baseline', 'candidate'))
    return baseline, candidate, request(baseline, candidate)


@pytest.mark.parametrize('weight', [0, -1, True, 1.5, None, '1', 1_000_001])
def test_weights_are_strictly_positive_bounded_integers(pair, tmp_path, weight):
    baseline, candidate, control = pair
    control['weights'][0]['weight'] = weight
    raw = rendered(control)
    with pytest.raises(ValueError):
        create_pack(raw, baseline, candidate, tmp_path / 'out', request_sha256=digest(raw))
    assert not (tmp_path / 'out').exists()


@pytest.mark.parametrize('problem', ['missing-cell', 'duplicate-cell', 'unknown-cell', 'extra-coordinate',
                                     'extra-field', 'wrong-version', 'inventory-pin', 'evaluation-pin', 'plan-pin'])
def test_invalid_receiving_controls_reject_before_output(pair, tmp_path, problem):
    baseline, candidate, control = pair
    if problem == 'missing-cell':
        control['weights'].pop()
    elif problem == 'duplicate-cell':
        control['weights'][1] = deepcopy(control['weights'][0])
    elif problem == 'unknown-cell':
        control['weights'][0]['coordinates']['channel'] = 'undeclared'
    elif problem == 'extra-coordinate':
        control['weights'][0]['coordinates']['language'] = 'english'
    elif problem == 'extra-field':
        control['approved'] = True
    elif problem == 'wrong-version':
        control['request_version'] = 'other/1.0'
    elif problem == 'plan-pin':
        control['plan_sha256'] = '0' * 64
    else:
        control['candidate'][problem.replace('-pin', '_sha256')] = '0' * 64
    raw = rendered(control)
    with pytest.raises(ValueError):
        create_pack(raw, baseline, candidate, tmp_path / 'out', request_sha256=digest(raw))
    assert not (tmp_path / 'out').exists()


@pytest.mark.parametrize('problem', ['nonbinary', 'extra-repeats', 'scoring', 'plan-bytes', 'exclusion'])
def test_valid_native_packets_cannot_relax_comparison_requirements(tmp_path, problem):
    control = plan()
    rows = [('self-service', 'success'), ('assisted', 'success')]
    options = {}
    if problem == 'exclusion':
        control['cell_overrides'] = [{'coordinates': {'channel': 'assisted'}, 'minimum_cases': 0,
                                     'rationale': 'Synthetic exclusion must not be standardized away.'}]
    baseline = source(tmp_path / 'baseline', rows, control=control)
    if problem == 'nonbinary':
        rows[0] = ('self-service', .5)
    elif problem == 'extra-repeats':
        options['repeats'] = 3
    elif problem == 'scoring':
        options['scoring'] = {'binary': digest(b'changed scoring')}
    elif problem == 'plan-bytes':
        options['raw_plan'] = rendered(control) + b'\n'
    candidate = source(tmp_path / 'candidate', rows, control=control, **options)
    raw = rendered(request(baseline, candidate, control))
    with pytest.raises(ValueError):
        create_pack(raw, baseline, candidate, tmp_path / 'out', request_sha256=digest(raw))
    assert not (tmp_path / 'out').exists()


def test_wrong_request_pin_duplicate_json_and_nested_or_existing_output(pair, tmp_path):
    baseline, candidate, control = pair
    raw = rendered(control)
    for destination in (baseline / 'nested', candidate / 'nested', baseline):
        with pytest.raises(ValueError):
            create_pack(raw, baseline, candidate, destination, request_sha256=digest(raw))
    with pytest.raises(ValueError):
        create_pack(raw, baseline, candidate, tmp_path / 'out', request_sha256='0' * 64)
    duplicated = raw.replace(b'"weights":', b'"weights": [], "weights":', 1)
    with pytest.raises(ValueError):
        create_pack(duplicated, baseline, candidate, tmp_path / 'out', request_sha256=digest(duplicated))
    assert not (tmp_path / 'out').exists()


def test_report_forgery_rejected_even_after_manifest_repair(pair, tmp_path):
    baseline, candidate, control = pair
    raw = rendered(control)
    directory = tmp_path / 'out'
    report = create_pack(raw, baseline, candidate, directory, request_sha256=digest(raw))
    assert (directory / 'report.json').read_bytes() == rendered(report)
    report['standardized']['candidate']['value'] = .125
    changed = rendered(report)
    (directory / 'report.json').write_bytes(changed)
    manifest = json.loads((directory / 'manifest.json').read_bytes())
    entries = next(value for value in manifest.values() if isinstance(value, dict) and 'report.json' in value)
    entries['report.json'] = digest(changed)
    (directory / 'manifest.json').write_bytes(rendered(manifest))
    with pytest.raises(ValueError):
        verify_pack(directory, request_sha256=digest(raw))


@pytest.mark.parametrize('problem', ['changed-source', 'extra-member', 'missing-native', 'linked-source'])
def test_replay_requires_complete_unchanged_regular_native_packets(pair, tmp_path, problem):
    baseline, candidate, control = pair
    raw = rendered(control)
    directory = tmp_path / 'out'
    create_pack(raw, baseline, candidate, directory, request_sha256=digest(raw))
    member = directory / 'candidate/evaluation.json'
    if problem == 'changed-source':
        member.write_bytes(member.read_bytes() + b' ')
    elif problem == 'extra-member':
        (directory / 'extra.txt').write_text('not declared', encoding='utf-8')
    elif problem == 'missing-native':
        (directory / 'candidate/review.html').unlink()
    else:
        member.unlink()
        try:
            member.symlink_to(candidate / 'evaluation.json')
        except OSError:
            pytest.skip('platform does not permit creating test symlinks')
    with pytest.raises(ValueError):
        verify_pack(directory, request_sha256=digest(raw))


def test_catalog_cli_create_verify_and_rejection(pair, tmp_path, capsys):
    baseline, candidate, control = pair
    raw = rendered(control)
    request_path = tmp_path / 'request.json'
    request_path.write_bytes(raw)
    output = tmp_path / 'out'
    create = ['case-mix', 'create', str(request_path), str(baseline), str(candidate),
              '--request-sha256', digest(raw), '--out', str(output)]
    verify = ['case-mix', 'verify', str(output), '--request-sha256', digest(raw)]
    assert main(create) == main(verify) == 0
    assert main(create) == 2
    assert main(verify[:-1] + ['0' * 64]) == 2
    assert 'error' in capsys.readouterr().err.lower()


def test_native_demo_census_and_declared_contrasts(tmp_path):
    directory = tmp_path / 'demos'
    assert main(['case-mix', 'demo', '--out', str(directory)]) == 0
    names = {'reversal', 'stable-mix', 'missing-cell', 'unclassified', 'incomplete', 'masked-regression'}
    assert {p.name for p in directory.iterdir() if p.is_dir()} == names
    for name in names:
        packet = directory / name
        pin = digest((packet / 'request.json').read_bytes())
        report = verify_pack(packet, request_sha256=pin)
        assert report['exit_code'] == int(name != 'stable-mix')
        assert main(['case-mix', 'verify', str(packet), '--request-sha256', pin]) == report['exit_code']
