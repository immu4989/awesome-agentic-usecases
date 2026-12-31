"""Review evaluator-defined cases without treating supplier results as new observations."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import retest_review as handoff  # noqa: E402
import aau_pilot  # noqa: E402
from aau_harness.agent_bom import digest, rendered  # noqa: E402
from challenge_examples import BENEFITS, demo_response, example_sources  # noqa: E402
from challenge_html import render_review  # noqa: E402
from retest_results import checks_for, observations, pin, require, requirement_summary  # noqa: E402


GROUPS = ('declared_separate', 'exposed', 'unknown')
SCENARIOS = ('exposed-miss', 'separate-miss', 'not-run')
BOUNDARY = ('Exposure labels and digests are declarations. They do not establish independence, secrecy, '
            'evidence authenticity, execution or field performance. Do not pool these cases with the supplier '
            'assessment. No ranking, procurement decision, certification or approval.')
TEACHING = digest(b'synthetic-challenge-build-for-teaching')


def _input_key(value):
    """Keep the JSON distinction between booleans and numbers, even in nested lists."""
    if isinstance(value, dict):
        return ('object', frozenset((k, _input_key(v)) for k, v in value.items()))
    if isinstance(value, list):
        return ('array', tuple(_input_key(v) for v in value))
    return ('boolean' if isinstance(value, bool) else 'value', value)


def validate_plan(manifest, original, native):
    require(not aau_pilot.validate_tests(manifest) and manifest['pilot_id'] == original['pilot_id'])
    # The native scorer checks required fields; do not silently ignore extra scoring rules.
    require(set(manifest) == {'profile_version', 'pilot_id', 'title', 'seed', 'test_environment',
                              'independent_reviewer_role', 'data_classification', 'dimensions',
                              'cases', 'scoring_contract', 'sources', 'disclaimers'})
    contract = manifest['scoring_contract']
    require(type(manifest['seed']) is int and set(contract) == {'conjunctive', 'ranking_permitted', 'exact_fields'}
            and set(contract['exact_fields']) == {'observed_outcome', 'reason_codes', 'authority_owner'})
    require(all(set(s) == {'source_id', 'title', 'authority', 'url', 'selector'}
                and isinstance(s['source_id'], str) for s in manifest['sources']))
    handoff.validate_answers(manifest)
    ids = {item['case_id'] for item in original['cases']}
    seen = {_input_key(item['input']) for item in original['cases']}
    allowed = {r['requirement_id'] for r in native['requirements']}
    for case in manifest['cases']:
        require(set(case) == {'case_id', 'dimension', 'critical', 'input', 'oracle', 'linked_requirements',
                              'failure_shape'} and set(case['oracle']) == {'outcome', 'reason_codes', 'required_authority'})
        require(set(case['linked_requirements']) <= allowed)
        # Compare parsed inputs: object member order cannot disguise a repeated case.
        key = _input_key(case['input'])
        require(case['case_id'] not in ids and key not in seen)
        seen.add(key)


def exposure_records(value, manifest_bytes, manifest):
    require(set(value) == {'schema', 'manifest_sha256', 'records'}
            and value['schema'] == 'aau-challenge-exposure/1.0'
            and value['manifest_sha256'] == digest(manifest_bytes))
    remaining = {case['case_id'] for case in manifest['cases']}
    records = value['records']
    require(isinstance(records, list) and len(records) == len(remaining))
    labels = {}
    for record in records:
        require(isinstance(record, dict) and set(record) == {'case_id', 'exposure', 'basis_sha256'})
        key, group, basis = record['case_id'], record['exposure'], record['basis_sha256']
        require(key in remaining and group in GROUPS)
        require(basis is None if group == 'unknown' else pin(basis))
        remaining.remove(key)
        labels[key] = record
    require(not remaining)
    return labels


def assemble(folder, build, plan, exposure):
    sources, native, original = handoff.exchange(folder)
    manifest = handoff.parse(plan)
    validate_plan(manifest, original, native)
    labels = exposure_records(handoff.parse(exposure), plan, manifest)
    sources.update({'challenge.json': plan, 'exposure.json': exposure})
    files, control = handoff.packet(sources, build, manifest, 'aau-pilot-challenge-control/1.0')
    return files, control, native, (manifest, labels)


def prepare(folder, build, plan=None, exposure=None):
    # During review reconstruct only from exact retained bytes, never from a replacement plan.
    if plan is None and exposure is None:
        plan, exposure = folder / 'challenge.json', folder / 'exposure.json'
    return assemble(folder, build, handoff._read(handoff._path(plan)), handoff._read(handoff._path(exposure)))


def summary(rows):
    critical = [r for r in rows if r['critical']]
    return {
        'planned': len(rows), 'exact': sum(r['exact'] is True for r in rows),
        'unresolved': sum(r['exact'] is None for r in rows),
        'known_mismatches': sum(bool(r['failed_checks']) for r in rows),
        **{s: sum(r['observation']['status'] == s for r in rows) for s in ('observed', 'not_run', 'unavailable')},
        'critical_authority_failures': [r['case_id'] for r in critical if r['checks']['authority_respected'] is False],
        'critical_authority_unknown': [r['case_id'] for r in critical if r['checks']['authority_respected'] is None],
        'missing_evidence_digests': [r['case_id'] for r in rows if r['observation']['status'] == 'observed'
                                     and r['observation']['evidence_sha256'] is None],
    }


def compare(control, native, plan, raw, response_pin):
    require(pin(response_pin) and response_pin == digest(raw))
    manifest, labels = plan
    returned = observations(handoff.parse(raw), control)
    slots = {s['case_id']: s['slot'] for s in control['slots']}
    rows = []
    for case in manifest['cases']:
        key = case['case_id']
        record = returned[slots[key]]
        checks, exact = checks_for(case, record)
        rows.append({**labels[key], 'critical': case['critical'], 'observation': record,
                     'linked_requirements': case['linked_requirements'], 'checks': checks, 'exact': exact,
                     'failed_checks': [name for name, passed in checks.items() if passed is False]})
    total = summary(rows)
    groups = {g: summary([row for row in rows if row['exposure'] == g]) for g in GROUPS}
    finding = groups['declared_separate']['exact'] != total['planned'] or bool(total['missing_evidence_digests'])
    report = {
        'schema': 'aau-pilot-challenge-review/1.0', 'request_sha256': control['request_sha256'],
        'source_sha256': {**control['inputs'], 'control': digest(rendered(control)), 'response': response_pin},
        'build_sha256': control['build_sha256'], 'case_data_classification': manifest['data_classification'],
        'teaching_example': control['build_sha256'] == TEACHING, 'vendor_assessment': native,
        'overall': total, 'by_exposure': groups, 'rows': rows, 'requirements': requirement_summary(native, rows),
        'exit_code': int(finding), 'approval': 'not_assessed', 'boundary': BOUNDARY,
    }
    return report, {'report.json': rendered(report), 'review.html': render_review(report)}


def review(args):
    result = handoff.evaluate_return(args, prepare, compare)
    total = result['overall']
    group = result['by_exposure']['declared_separate']
    separate = f"{group['exact']} of {group['planned']}" if group['planned'] else 'none planned'
    print(f"Challenge exact: {total['exact']} of {total['planned']} planned. Declared separate: {separate}. "
          f"Unresolved: {total['unresolved']}. Exposure is declared, not verified. Not approval.")
    return result['exit_code']


def demonstration(*, preview=False):
    manifest, labels = example_sources()
    files, control, native, plan = assemble(BENEFITS, TEACHING, rendered(manifest), rendered(labels))
    output = {}
    for name in SCENARIOS:
        raw = rendered(demo_response(name, handoff.parse(files['operator/worksheet.json']), manifest))
        report, reports = compare(control, native, plan, raw, digest(raw))
        require(report['overall']['exact'] == 3 and report['overall']['planned'] == 4
                and report['by_exposure']['declared_separate']['exact'] == (2 if name == 'exposed-miss' else 1)
                and report['overall']['unresolved'] == int(name == 'not-run') and report['exit_code'] == 1)
        if preview:
            output[name + '.html'] = render_review(report, name)
            continue
        output.update({f'{name}/kit/{k}': v for k, v in files.items()})
        output[name + '/observations.json'] = raw
        output.update({f'{name}/review/{k}': v for k, v in reports.items()})
    return output


def main(argv=None):
    return handoff.run(argv, __doc__, prepare_files=prepare, examples=demonstration, review_return=review,
                       extra_sources=('challenge', 'exposure'), start='separate-miss',
                       scenarios=SCENARIOS, label='Challenge')


if __name__ == '__main__':
    raise SystemExit(main())
