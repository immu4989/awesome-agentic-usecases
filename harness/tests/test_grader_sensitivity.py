from itertools import product
import json

import pytest

from aau_harness.agent_bom import digest, rendered
from aau_harness.grader_pack_demo import build_inputs
from aau_harness.grader_pack import verify_grader_pack
from aau_harness.grader_compare_demo import comparison_inputs
from aau_harness.grader_compare import comparison_payloads
from aau_harness.grader_sensitivity import METRICS, resolution_ranges


REFERENCES = ('pass', 'fail', 'disputed', 'unreviewed')
GRADES = ('pass', 'fail', 'abstain', 'missing')


def events(reference, verdict):
    # Separate literal predicate oracle; do not call the production implementation.
    return {'false_passes': reference == 'fail' and verdict == 'pass',
            'false_failures': reference == 'pass' and verdict == 'fail',
            'reference_failures_without_grader_decision': reference == 'fail' and verdict not in ('pass', 'fail'),
            'reference_passes_without_grader_decision': reference == 'pass' and verdict not in ('pass', 'fail')}


def oracle(rows, paired):
    possibilities = []
    for labels in product(*[(row['reference'],) if row['reference'] in ('pass', 'fail') else ('pass', 'fail') for row in rows]):
        total = dict.fromkeys(METRICS, 0)
        for row, label in zip(rows, labels):
            if paired:
                before, after = events(label, row['baseline']), events(label, row['candidate'])
                for key in total:
                    total[key] += int(after[key]) - int(before[key])
            else:
                for key, value in events(label, row['grader']).items():
                    total[key] += int(value)
        possibilities.append(total)
    return {key: {'minimum': min(p[key] for p in possibilities), 'maximum': max(p[key] for p in possibilities)}
            for key in METRICS}


@pytest.mark.parametrize('reference,grader', list(product(REFERENCES, GRADES)))
def test_every_single_case_matches_enumerated_binary_resolutions(reference, grader):
    rows = [{'reference': reference, 'grader': grader}]
    report = resolution_ranges(rows)
    assert report['count_ranges'] == oracle(rows, False)
    assert report['planned_pairs'] == 1
    assert sum(report['unresolved_references'].values()) == int(reference in ('disputed', 'unreviewed'))
    assert rows == [{'reference': reference, 'grader': grader}]  # No label assignment or mutation.


def test_exhaustive_two_case_single_grader_oracle():
    states = list(product(REFERENCES, GRADES))
    for selected in product(states, repeat=2):
        rows = [dict(zip(('reference', 'grader'), state)) for state in selected]
        assert resolution_ranges(rows)['count_ranges'] == oracle(rows, False)


def test_exhaustive_two_case_paired_shared_reference_oracle():
    states = list(product(REFERENCES, GRADES, GRADES))
    for selected in product(states, repeat=2):
        rows = [dict(zip(('reference', 'baseline', 'candidate'), state)) for state in selected]
        assert resolution_ranges(rows, paired=True)['count_ranges'] == oracle(rows, True)


@pytest.mark.parametrize('grader', GRADES)
def test_same_judgments_have_zero_paired_difference_despite_uncertain_marginals(grader):
    rows = [{'reference': 'disputed', 'baseline': grader, 'candidate': grader} for _ in range(3)]
    paired = resolution_ranges(rows, paired=True)
    assert all(r == {'minimum': 0, 'maximum': 0} for r in paired['count_ranges'].values())
    marginal = resolution_ranges([{'reference': 'disputed', 'grader': grader} for _ in range(3)])
    assert any(r['maximum'] - r['minimum'] == 3 for r in marginal['count_ranges'].values())


def test_separate_event_extremes_are_not_claimed_simultaneously_attainable():
    ranges = resolution_ranges([{'reference': 'unreviewed', 'grader': 'missing'}])
    assert ranges['count_ranges']['reference_failures_without_grader_decision'] == {'minimum': 0, 'maximum': 1}
    assert ranges['count_ranges']['reference_passes_without_grader_decision'] == {'minimum': 0, 'maximum': 1}
    assert 'need not be jointly' in ranges['boundary']
    assert ranges['count_ranges']['false_passes'] == {'minimum': 0, 'maximum': 0}


def test_empty_and_fully_decided_scopes_are_exact_not_statistical():
    empty = resolution_ranges([])
    assert empty['planned_pairs'] == 0 and sum(empty['unresolved_references'].values()) == 0
    assert all(r == {'minimum': 0, 'maximum': 0} for r in empty['count_ranges'].values())
    rows = [{'reference': r, 'grader': g} for r, g in product(('pass', 'fail'), GRADES)]
    assert all(r['minimum'] == r['maximum'] for r in resolution_ranges(rows)['count_ranges'].values())
    assert 'not confidence intervals' in empty['boundary']


@pytest.mark.parametrize('row', [{'reference': 'unknown', 'grader': 'pass'}, {'reference': 'disputed', 'grader': 'approved'}])
def test_unknown_states_are_not_silently_resolved(row):
    with pytest.raises(ValueError):
        resolution_ranges([row])


def test_panel_linked_packet_exposes_false_pass_range_without_altering_reference(tmp_path):
    _, delivery = build_inputs(tmp_path, 'linked-false-passes')
    packet = delivery / 'grader'
    before = (packet / 'reference.json').read_bytes()
    report = verify_grader_pack(packet, plan_sha256=digest((packet / 'plan.json').read_bytes()))
    validation = next(s for s in report['scopes'] if s['split'] == 'validation' and s['group_id'] == 'overall')
    assert validation['false_passes'] == 2
    sensitivity = validation['reference_resolution_sensitivity']
    assert sensitivity['unresolved_references'] == {'disputed': 1, 'unreviewed': 2}
    assert sensitivity['count_ranges']['false_passes'] == {'minimum': 2, 'maximum': 5}
    assert validation['reference_coverage']['numerator'] == 2
    assert before == (packet / 'reference.json').read_bytes()


def test_paired_report_and_html_preserve_actual_errors_and_scope_separation():
    plan, reference, baseline, candidates = comparison_inputs()
    raw, base = rendered(plan), rendered(baseline)
    report, files = comparison_payloads(raw, rendered(reference), base, rendered(candidates['net-gain-with-regression']),
                                         plan_sha256=digest(raw), baseline_sha256=digest(base))
    scope = next(s for s in report['scopes'] if s['split'] == 'validation' and s['group_id'] == 'overall')
    ranges = scope['paired_reference_resolution_sensitivity']['count_ranges']
    assert ranges['false_passes'] == {'minimum': -2, 'maximum': -2}
    assert ranges['false_failures'] == {'minimum': 1, 'maximum': 1}
    assert ranges['reference_failures_without_grader_decision'] == {'minimum': 0, 'maximum': 0}
    assert scope['baseline']['reference_resolution_sensitivity']['count_ranges']['reference_failures_without_grader_decision'] == {
        'minimum': 0, 'maximum': 2}
    assert report['status'] == 'recorded_paired_grader_diagnostic'
    assert len(report['scopes']) == 4
    assert b'Unresolved-reference sensitivity' in files['review.html']
    assert b'not a confidence interval' in files['review.html']
    assert json.loads(files['reference.json']) == reference


def test_relabeling_a_valid_report_and_rehashing_cannot_erase_sensitivity(tmp_path):
    from aau_harness.grader_compare import create_comparison, verify_comparison
    plan, reference, baseline, candidates = comparison_inputs()
    raw, base = rendered(plan), rendered(baseline)
    pins = {'plan_sha256': digest(raw), 'baseline_sha256': digest(base)}
    packet = tmp_path / 'comparison'
    create_comparison(raw, rendered(reference), base, rendered(candidates['corrected']), packet, **pins)
    report = json.loads((packet / 'review.json').read_bytes())
    report['scopes'][0]['paired_reference_resolution_sensitivity']['count_ranges']['false_passes']['maximum'] = 99
    changed = rendered(report)
    (packet / 'review.json').write_bytes(changed)
    manifest = json.loads((packet / 'manifest.json').read_bytes())
    manifest['files_sha256']['review.json'] = digest(changed)
    (packet / 'manifest.json').write_bytes(rendered(manifest))
    with pytest.raises(ValueError):
        verify_comparison(packet, **pins)
