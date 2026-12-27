"""Independent finite-sample oracles and full native case-mix replay, without execution or network."""

from copy import deepcopy
from fractions import Fraction
import json
from math import comb
import shutil
import socket
import subprocess

import pytest

from aau_harness.agent_bom import digest, rendered
from aau_harness.case_mix import create_pack as create_native
from aau_harness import case_mix_support
from aau_harness.case_mix_support import GRID, binomial_interval, create_pack, main, validate_plan, verify_pack
from test_case_mix import cases, review


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def deny(*args, **kwargs):
        raise AssertionError('unexpected external execution or network')
    for owner, name in ((socket.socket, 'connect'), (socket, 'create_connection'),
                        (subprocess, 'Popen'), (subprocess, 'run')):
        monkeypatch.setattr(owner, name, deny)


def plan(source):
    native = json.loads((source / 'report.json').read_bytes())
    return {'plan_version': 'aau-case-mix-support-plan/1.0',
            'coverage_plan_sha256': digest((source / 'baseline/plan.json').read_bytes()),
            'sampling_design': 'declared_iid_fixed_horizon',
            'sampling_basis': 'Synthetic test only; this declaration authenticates neither sampling nor timing.',
            'family_error_probability': '0.05',
            'sample_sizes': [{'coordinates': cell['coordinates'], 'weight': cell['weight'],
                              **{arm: max(1, cell[arm]['cases']) for arm in ('baseline', 'candidate')}}
                             for cell in native['cells']]}


@pytest.fixture(scope='module')
def sources(tmp_path_factory):
    root = tmp_path_factory.mktemp('support-native')
    result = {}
    for name, n in (('small', 10), ('large', 200)):
        workspace = root / name
        workspace.mkdir()
        before = cases('self-service', n // 2, n) + cases('assisted', n // 2, n)
        after = cases('self-service', 4 * n // 5, n) + cases('assisted', 4 * n // 5, n)
        native, packet, _ = review(workspace, before, after)
        assert native['exit_code'] == 0
        result[name] = packet
    return result


def build(source, output, controls=None):
    raw = rendered(controls or plan(source))
    pins = {'plan_sha256': digest(raw), 'request_sha256': digest((source / 'request.json').read_bytes())}
    result = create_pack(raw, source, output, **pins)
    assert verify_pack(output, **pins) == result
    return result


def exact(row, key):
    value = row[key + '_exact']
    return Fraction(int(value['numerator']), int(value['denominator']))


def cdf(k, n, p):
    # Direct polynomial sum, independent of the runtime recurrence and bisection.
    a, d = p.numerator, p.denominator
    return Fraction(sum(comb(n, i) * a ** i * (d - a) ** (n - i) for i in range(k + 1)), d ** n)


@pytest.mark.parametrize('n,k,tail', [(1, 0, Fraction(1, 20)), (1, 1, Fraction(1, 20)),
                                  (20, 4, Fraction(1, 20)), (25, 13, Fraction(1, 80)),
                                  (500, 0, Fraction(1, 800_000_000)),
                                  (500, 250, Fraction(1, 800_000_000)),
                                  (500, 500, Fraction(1, 800_000_000))])
def test_integer_tail_brackets_are_conservative_at_full_bound(n, k, tail):
    lower, upper = binomial_interval(k, n, tail)
    step = Fraction(1, GRID)
    assert 0 <= lower <= Fraction(k, n) <= upper <= 1
    if k < n:
        assert cdf(k, n, upper) <= tail < cdf(k, n, upper - step)
    else:
        assert upper == 1
    if k:
        assert 1 - cdf(k - 1, n, lower) <= tail < 1 - cdf(k - 1, n, lower + step)
    else:
        assert lower == 0
    mirrored = binomial_interval(n - k, n, tail)
    assert (lower, upper) == (1 - mirrored[1], 1 - mirrored[0])


def test_nist_published_small_sample_example():
    # NIST/SEMATECH 7.2.4.1: 4 defects in 20, 90% interval approximately .071354,.401029.
    low, high = binomial_interval(4, 20, Fraction(1, 20))
    assert float(low) == pytest.approx(.071354, abs=1e-6)
    assert float(high) == pytest.approx(.401029, abs=1e-6)


@pytest.mark.parametrize('bad', [(True, 2, Fraction(1, 20)), (1, True, Fraction(1, 20)),
                               (0, 0, Fraction(1, 20)), (501, 501, Fraction(1, 20)),
                               (2, 1, Fraction(1, 20)), (1, 2, .05), (1, 2, Fraction(0))])
def test_statistical_helper_rejects_unsupported_arguments(bad):
    with pytest.raises(ValueError):
        binomial_interval(*bad)


def test_same_point_change_has_different_sample_support_and_never_counts_repeats(sources, tmp_path):
    small = build(sources['small'], tmp_path / 'small')
    large = build(sources['large'], tmp_path / 'large')
    for result in (small, large):
        assert result['native_exit_code'] == 0 and result['inference_status'] == 'computed'
        assert result['native_standardized']['baseline']['value'] == .5
        assert result['native_standardized']['candidate']['value'] == .8
        assert result['method']['family_intervals'] == 4
        assert result['method']['one_sided_tail_probability'] == {'numerator': '1', 'denominator': '160'}
        assert result['horizon_count_match'] is True
        assert all(result[k] == 'not_assessed' for k in ('precommitment', 'sampling_validity', 'approval'))
    assert small['status'] == 'inconclusive' and small['exit_code'] == 1
    assert large['status'] == 'conditional_increase' and large['exit_code'] == 0
    assert small['fixed_mix']['delta']['lower'] < 0 < large['fixed_mix']['delta']['lower']
    assert [c['observed']['candidate']['cases'] for c in small['cells']] == [10, 10]
    assert [c['observed']['candidate']['cases'] for c in large['cells']] == [200, 200]
    assert large['shared_scenario_fingerprints'] == 400  # Cross-arm dependence does not invalidate Bonferroni.
    assert all(c['status'] == 'computed' for c in large['cells'])
    for arm in ('baseline', 'candidate'):
        for endpoint in ('lower', 'upper'):
            weighted = sum(c['weight'] * exact(c[arm], endpoint) for c in large['cells']) / 2
            assert exact(large['fixed_mix'][arm], endpoint) == weighted
    assert exact(large['fixed_mix']['delta'], 'lower') == (
        exact(large['fixed_mix']['candidate'], 'lower') - exact(large['fixed_mix']['baseline'], 'upper'))
    native_bytes = {p.relative_to(sources['large']): p.read_bytes() for p in sources['large'].rglob('*') if p.is_file()}
    assert all((tmp_path / 'large/case-mix' / name).read_bytes() == raw for name, raw in native_bytes.items())
    assert 'case-mix/review.html' in (tmp_path / 'large/review.html').read_text()


def test_supported_weighted_improvement_cannot_clear_a_native_cell_regression(tmp_path):
    before = cases('self-service', 9, 10) + cases('assisted', 80, 200)
    after = cases('self-service', 8, 10) + cases('assisted', 160, 200)
    native, source, _ = review(tmp_path, before, after, weights=[1, 9])
    result = build(source, tmp_path / 'support')
    assert result['status'] == 'conditional_increase' and result['support_exit_code'] == 0
    assert native['declining_cells'] == result['native_declining_cells'] == 1
    assert result['native_exit_code'] == result['exit_code'] == 1


def test_swapping_arms_reverses_exact_difference_without_reallocating_error(sources, tmp_path):
    source = sources['large']
    request = json.loads((source / 'request.json').read_bytes())
    request['baseline'], request['candidate'] = request['candidate'], request['baseline']
    raw = rendered(request)
    swapped = tmp_path / 'swapped'
    create_native(raw, source / 'candidate', source / 'baseline', swapped, request_sha256=digest(raw))
    forward = build(source, tmp_path / 'forward')
    reverse = build(swapped, tmp_path / 'reverse')
    assert reverse['status'] == 'conditional_decrease' and reverse['exit_code'] == 1
    assert reverse['method'] == forward['method']
    assert exact(reverse['fixed_mix']['delta'], 'lower') == -exact(forward['fixed_mix']['delta'], 'upper')
    assert exact(reverse['fixed_mix']['delta'], 'upper') == -exact(forward['fixed_mix']['delta'], 'lower')


def test_native_capture_is_not_reread_after_mutation(sources, tmp_path, monkeypatch):
    source = shutil.copytree(sources['small'], tmp_path / 'source')
    raw = rendered(plan(source))
    request_pin = digest((source / 'request.json').read_bytes())
    original = (source / 'candidate/evaluation.json').read_bytes()
    capture = case_mix_support._capture
    calls = []

    def capture_then_change(directory):
        calls.append(directory)
        result = capture(directory)
        (source / 'candidate/evaluation.json').write_bytes(b'changed after capture')
        return result

    monkeypatch.setattr(case_mix_support, '_capture', capture_then_change)
    output = tmp_path / 'support'
    assert create_pack(raw, source, output, plan_sha256=digest(raw), request_sha256=request_pin)['exit_code'] == 1
    assert calls == [source]
    assert (output / 'case-mix/candidate/evaluation.json').read_bytes() == original
    monkeypatch.setattr(case_mix_support, '_capture', capture)
    assert verify_pack(output, plan_sha256=digest(raw), request_sha256=request_pin)['exit_code'] == 1


@pytest.mark.parametrize('change', ['benchmark', 'horizon'])
def test_benchmark_or_unmatched_horizon_cannot_acquire_inference(sources, tmp_path, change):
    controls = plan(sources['large'])
    if change == 'benchmark':
        controls['sampling_design'] = 'fixed_benchmark'
    else:
        controls['sample_sizes'][0]['candidate'] -= 1
    result = build(sources['large'], tmp_path / 'review', controls)
    assert result['native_exit_code'] == 0 and result['exit_code'] == 1
    assert result['inference_status'] == 'withheld' and result['fixed_mix']['delta'] is None
    assert result['horizon_count_match'] is (change == 'benchmark')
    assert result['method']['family_intervals'] == 4
    assert result['method']['one_sided_tail_probability'] == {'numerator': '1', 'denominator': '160'}


@pytest.mark.parametrize('gap', ['missing-cell', 'unknown', 'partial-known-zero', 'unclassified'])
def test_native_gaps_withhold_support_without_renormalizing(tmp_path, gap):
    before = [('self-service', 'success'), ('self-service', 'failure'), ('assisted', 'success')]
    after = before[:]
    if gap == 'missing-cell':
        after.pop()
    elif gap == 'unknown':
        after[1] = ('self-service', 'unknown')
    elif gap == 'partial-known-zero':
        after[1] = ('self-service', 'failed-missing')
    else:
        after[1] = ({'channel': None}, 'failure')
    native, source, _ = review(tmp_path, before, after)
    result = build(source, tmp_path / 'support')
    assert native['exit_code'] == result['native_exit_code'] == result['exit_code'] == 1
    assert result['inference_status'] == 'withheld' and result['fixed_mix']['candidate'] is None
    assert len(result['cells']) == 2 and sum(c['weight'] for c in result['cells']) == 2
    assert result['method']['family_intervals'] == 4
    if gap == 'partial-known-zero':
        assert native['standardized']['candidate']['value'] == .75
        assert native['decomposition']['status'] == 'computed'


def test_within_arm_aliases_do_not_manufacture_sample_support(sources, tmp_path):
    source = shutil.copytree(sources['small'], tmp_path / 'source')
    inventory = json.loads((source / 'candidate/inventory.json').read_bytes())
    evaluation = json.loads((source / 'candidate/evaluation.json').read_bytes())
    first, second = inventory['items'][:2]
    second['scenario_sha256'] = first['scenario_sha256']
    evaluation['evaluation_context']['scenario_sha256'][second['scenario_id']] = first['scenario_sha256']
    (source / 'candidate/inventory.json').write_bytes(rendered(inventory))
    (source / 'candidate/evaluation.json').write_bytes(rendered(evaluation))
    controls = rendered(plan(source))
    with pytest.raises(ValueError):
        create_pack(controls, source, tmp_path / 'support', plan_sha256=digest(controls),
                    request_sha256=digest((source / 'request.json').read_bytes()))
    assert not (tmp_path / 'support').exists()


@pytest.mark.parametrize('change', ['extra', 'alpha-number', 'alpha-zero', 'alpha-excess', 'alpha-precision',
                                  'bool-size', 'size-overflow', 'duplicate', 'missing-cell', 'wrong-pin', 'weights'])
def test_plan_controls_reject_before_output(sources, tmp_path, change):
    controls = deepcopy(plan(sources['small']))
    if change == 'extra':
        controls['permitted_exclusions'] = []
    elif change.startswith('alpha-'):
        controls['family_error_probability'] = {'alpha-number': .05, 'alpha-zero': '0',
            'alpha-excess': '0.6', 'alpha-precision': '0.0000001'}[change]
    elif change == 'bool-size':
        controls['sample_sizes'][0]['baseline'] = True
    elif change == 'size-overflow':
        controls['sample_sizes'][0]['baseline'] = 500
    elif change == 'duplicate':
        controls['sample_sizes'][1] = deepcopy(controls['sample_sizes'][0])
    elif change == 'missing-cell':
        controls['sample_sizes'].pop()
    elif change == 'weights':
        controls['sample_sizes'][0]['weight'] += 1
    else:
        controls['coverage_plan_sha256'] = '0' * 64
    raw = rendered(controls)
    with pytest.raises(ValueError):
        create_pack(raw, sources['small'], tmp_path / 'rejected', plan_sha256=digest(raw),
                    request_sha256=digest((sources['small'] / 'request.json').read_bytes()))
    assert not (tmp_path / 'rejected').exists()


def test_plan_duplicate_json_and_independent_pin(sources):
    raw = rendered(plan(sources['small']))
    with pytest.raises(ValueError):
        validate_plan(raw, '0' * 64)
    duplicated = raw.replace(b'{', b'{"sampling_design":"fixed_benchmark",', 1)
    with pytest.raises(ValueError):
        validate_plan(duplicated, digest(duplicated))


@pytest.mark.parametrize('defect', ['rehashed-report', 'native-report', 'extra-file', 'empty-directory', 'missing-native'])
def test_full_replay_rejects_rehashed_or_incomplete_evidence(sources, tmp_path, defect):
    output = tmp_path / 'support'
    build(sources['small'], output)
    if defect in ('rehashed-report', 'native-report'):
        member = output / ('report.json' if defect == 'rehashed-report' else 'case-mix/report.json')
        report = json.loads(member.read_bytes())
        report['exit_code'] = 0 if defect == 'rehashed-report' else 1
        member.write_bytes(rendered(report))
        for directory in ([output / 'case-mix', output] if defect == 'native-report' else [output]):
            manifest = json.loads((directory / 'manifest.json').read_bytes())
            manifest['files_sha256'] = {p.relative_to(directory).as_posix(): digest(p.read_bytes())
                                        for p in directory.rglob('*') if p.is_file() and p != directory / 'manifest.json'}
            (directory / 'manifest.json').write_bytes(rendered(manifest))
    elif defect == 'extra-file':
        (output / 'supplied.py').write_text('raise RuntimeError("must not execute")')
    elif defect == 'empty-directory':
        (output / 'extra').mkdir()
    else:
        (output / 'case-mix/candidate/evaluation.json').unlink()
    with pytest.raises(ValueError):
        verify_pack(output, plan_sha256=digest((output / 'plan.json').read_bytes()),
                    request_sha256=digest((output / 'case-mix/request.json').read_bytes()))


def test_cli_transfer_overwrite_and_wrong_pin(sources, tmp_path):
    controls = rendered(plan(sources['small']))
    control_file = tmp_path / 'plan.json'
    control_file.write_bytes(controls)
    output = tmp_path / 'support'
    small_pin = digest((sources['small'] / 'request.json').read_bytes())
    args = ['create', str(control_file), str(sources['small']), '--plan-sha256', digest(controls),
            '--request-sha256', small_pin, '--out', str(output)]
    assert main(args) == 1 and main(args) == 2
    moved = tmp_path / 'different-receiver'
    shutil.copytree(output, moved)
    assert main(['verify', str(moved), '--plan-sha256', digest(controls), '--request-sha256', small_pin]) == 1
    assert main(['verify', str(moved), '--plan-sha256', '0' * 64, '--request-sha256', small_pin]) == 2
    assert main(['verify', str(moved), '--plan-sha256', digest(controls), '--request-sha256', '0' * 64]) == 2
    large = rendered(plan(sources['large']))
    control_file.write_bytes(large)
    assert main(['create', str(control_file), str(sources['large']), '--plan-sha256', digest(large),
                 '--request-sha256', digest((sources['large'] / 'request.json').read_bytes()),
                 '--out', str(tmp_path / 'supported')]) == 0


@pytest.mark.parametrize('flag', ['--plan-sha256', '--request-sha256'])
@pytest.mark.parametrize('conflicting', [False, True])
@pytest.mark.parametrize('operation', ['create', 'verify'])
def test_cli_repeated_controls_never_use_last_value(sources, tmp_path, flag, conflicting, operation):
    raw = rendered(plan(sources['small']))
    control_file = tmp_path / 'plan.json'
    control_file.write_bytes(raw)
    output = tmp_path / 'must-not-create'
    pins = {'--plan-sha256': digest(raw), '--request-sha256': digest((sources['small'] / 'request.json').read_bytes())}
    if operation == 'verify':
        build(sources['small'], output)
        original = (output / 'manifest.json').read_bytes()
    args = ([operation, str(control_file), str(sources['small']), '--out', str(output)]
            if operation == 'create' else [operation, str(output)])
    args += [item for pair in pins.items() for item in pair]
    assert main([*args, flag, '0' * 64 if conflicting else pins[flag]]) == 2
    if operation == 'verify':
        assert (output / 'manifest.json').read_bytes() == original
    else:
        assert not output.exists()


def test_symlinked_member_is_not_replayed(sources, tmp_path):
    output = tmp_path / 'support'
    build(sources['small'], output)
    member, displaced = output / 'report.json', tmp_path / 'displaced.json'
    member.rename(displaced)
    try:
        member.symlink_to(displaced)
    except (OSError, NotImplementedError):
        pytest.skip('symlinks unavailable')
    with pytest.raises(ValueError):
        verify_pack(output, plan_sha256=digest((output / 'plan.json').read_bytes()),
                    request_sha256=digest((output / 'case-mix/request.json').read_bytes()))
