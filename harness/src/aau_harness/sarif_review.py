"""Review received SARIF evidence offline without executing tools, fixes, links or external files."""

import argparse
from collections import Counter
from html import escape
from pathlib import Path
import sys

from .agent_bom import AgentBomError, MAX_JSON_BYTES, digest, rendered
from .grader_review import _document, _object
from .inspect_pack import _capture
from .intake_review import _read_request, _sha
from .report_html import STYLE, table


PROFILE = 'sarif-2.1.0-receiver-census/1.0'
FILES = {'plan.json', 'source.sarif', 'report.json', 'review.html', 'manifest.json'}
KINDS = ('fail', 'open', 'review', 'pass', 'informational', 'notApplicable')
LEVELS = ('none', 'note', 'warning', 'error')
BASELINES = ('new', 'unchanged', 'updated', 'absent')
EXTERNAL_ARRAYS = ('graphs', 'artifacts', 'invocations', 'logicalLocations', 'threadFlowLocations',
                   'results', 'taxonomies', 'addresses', 'extensions', 'policies', 'translations',
                   'webRequests', 'webResponses')
EXTERNAL_OBJECTS = ('conversion', 'externalizedProperties', 'driver')
BOUNDARY = (
    'Bounded receiver-controlled SARIF 2.1.0 evidence review, not complete SARIF schema validation, '
    'verified vulnerabilities, proof of security, a remediation decision or deployment approval. '
    'No scanner, source code, fixes, commands, links, messages, attachments or external property files '
    'are executed or opened. Original source bytes are retained, including paths, snippets and secrets; '
    'this is not sanitization or permission to disclose. Declared tool identity, invocation success and '
    'result metadata do not authenticate execution or establish analyzed targets, enabled checks or scope. '
    'Requested rule descriptors are a metadata inventory, not proof those rules ran. A missing/null result '
    'array is not an empty array. Every supplied result occurrence is retained, including duplicates, '
    'suppressed results and baseline-absent assertions; no deduplication, severity filter or favorable '
    'run selection is used. Result kind defaults to fail when absent. Levels are reported as declared, '
    'not resolved through rule/invocation configurations. Suppression states and baseline states are '
    'unauthenticated declarations, never waivers or verified fixes. No two-run matching is performed. '
    'Only driver ruleId/ruleIndex references are interpreted; other references remain unresolved. '
    'No rates, cross-tool severity ranking, rule-coverage inference or vulnerability count is computed. '
    'The independent receiving-plan pin binds exact controls, not authorization or authenticity. '
    'Exit 0 means no diagnostic tripwires in this bounded delivery, not a clean or secure product; '
    'exit 1 preserves findings and review needs; exit 2 rejects invalid controls, unsupported outer '
    'format/resource bounds or failed replay. Capture is bounded, not atomic. Retain the full packet '
    'and matching trusted harness. No network, upload, model or external coordination occurs.'
)


def _fail(code):
    raise AgentBomError('sarif_review_' + code)


def _text(value, maximum=200):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= maximum


def _integer(value, lower, upper):
    return type(value) is int and lower <= value <= upper


def validate_plan(raw, pin):
    if not isinstance(raw, bytes) or not _sha(pin) or digest(raw) != pin:
        _fail('plan_byte_pin_mismatch')
    plan = _document(raw)
    _object(plan, ('plan_version', 'profile', 'runs'))
    if (plan['plan_version'] != 'aau-sarif-review-plan/1.0' or plan['profile'] != PROFILE
            or not isinstance(plan['runs'], list) or not 1 <= len(plan['runs']) <= 20):
        _fail('plan_contract_invalid')
    for index, row in enumerate(plan['runs']):
        _object(row, ('run_index', 'tool_name', 'version_field', 'tool_version', 'automation_id',
                      'expected_invocations', 'required_rule_ids'))
        if (type(row['run_index']) is not int or row['run_index'] != index
                or not _text(row['tool_name']) or not _text(row['tool_version'])
                or row['version_field'] not in ('version', 'semanticVersion')
                or not (row['automation_id'] is None or _text(row['automation_id']))
                or not _integer(row['expected_invocations'], 1, 100)
                or not isinstance(row['required_rule_ids'], list) or len(row['required_rule_ids']) > 1000
                or any(not _text(x) for x in row['required_rule_ids'])
                or len(set(row['required_rule_ids'])) != len(row['required_rule_ids'])):
            _fail('run_controls_invalid')
    return plan


def _list(value, maximum):
    if isinstance(value, list):
        if len(value) > maximum:
            _fail('source_collection_exceeds_limit')
        return value
    return None


def _external_references(value, flag):
    """Distinguish absent references, metadata and unresolved external evidence."""
    if not isinstance(value, dict):
        flag('external_property_references_invalid')
        return
    invalid, unresolved = False, False
    for name, reference in value.items():
        if name == 'properties':
            invalid |= not isinstance(reference, dict)
        elif name in EXTERNAL_ARRAYS:
            invalid |= not isinstance(reference, list)
            unresolved |= isinstance(reference, list) and bool(reference)
        elif name in EXTERNAL_OBJECTS:
            invalid |= not isinstance(reference, dict) or not reference
            unresolved |= isinstance(reference, dict) and bool(reference)
        else:
            invalid = True
    if invalid:
        flag('external_property_references_invalid')
    if unresolved:
        flag('external_properties_not_resolved')


def _result(value, run_index, result_index, descriptors, flag):
    row = {'run_index': run_index, 'result_index': result_index,
           'parsed_record_sha256': digest(value), 'rule_id': None, 'kind': 'unknown',
           'declared_level': 'unspecified', 'baseline_state': 'unspecified',
           'suppression_metadata': 'unavailable', 'suppression_states': []}
    if not isinstance(value, dict):
        flag('result_not_an_object', result_index)
        return row
    kind = value.get('kind', 'fail')
    row['kind'] = kind if kind in KINDS else 'unknown'
    if row['kind'] in ('fail', 'open', 'review', 'unknown'):
        flag('result_requires_review', result_index)
    level = value.get('level')
    row['declared_level'] = 'unspecified' if 'level' not in value else level if level in LEVELS else 'unknown'
    if row['declared_level'] == 'unknown':
        flag('result_level_invalid', result_index)
    if kind != 'fail' and level in ('note', 'warning', 'error'):
        flag('result_kind_level_conflict', result_index)
    rule_id, rule_index = value.get('ruleId'), value.get('ruleIndex')
    if _text(rule_id):
        row['rule_id'] = rule_id
    elif 'ruleId' in value:
        flag('rule_id_invalid', result_index)
    if 'ruleIndex' in value:
        if type(rule_index) is int and rule_index == -1:
            pass  # SARIF's explicit unknown-index sentinel is not Python's last array element.
        elif not _integer(rule_index, 0, len(descriptors) - 1) or descriptors[rule_index] is None:
            flag('rule_index_unresolved', result_index)
        elif row['rule_id'] is not None and row['rule_id'] != descriptors[rule_index]:
            flag('rule_id_index_disagree', result_index)
        else:
            row['rule_id'] = descriptors[rule_index]
    if 'rule' in value:
        flag('other_rule_reference_not_interpreted', result_index)
    if row['rule_id'] is None or row['rule_id'] not in descriptors:
        flag('rule_not_in_delivered_descriptors', result_index)
    if 'baselineState' in value:
        baseline = value['baselineState']
        row['baseline_state'] = baseline if baseline in BASELINES else 'unknown'
        flag('baseline_assertion_not_verified', result_index)
    suppressions = value.get('suppressions')
    if suppressions is not None:
        values = _list(suppressions, 100)
        row['suppression_metadata'] = 'available' if values is not None else 'invalid'
        if values is None:
            flag('suppressions_invalid', result_index)
        for item in values or []:
            if not isinstance(item, dict):
                row['suppression_states'].append({'kind': 'unknown', 'status': 'unknown'})
                flag('suppression_invalid', result_index)
                continue
            skind, status = item.get('kind'), item.get('status', 'unspecified')
            row['suppression_states'].append({
                'kind': skind if skind in ('inSource', 'external') else 'unknown',
                'status': status if status in ('accepted', 'underReview', 'rejected', 'unspecified') else 'unknown'})
            flag('suppression_requires_receiver_review', result_index)
    return row


def review(plan_raw, source_raw, *, plan_sha256):
    plan = validate_plan(plan_raw, plan_sha256)
    source = _document(source_raw)
    if (not isinstance(source, dict) or source.get('version') != '2.1.0'
            or not isinstance(source.get('runs'), list) or len(source['runs']) > 20):
        _fail('unsupported_source_envelope')
    findings, census, records, invocation_rows = [], [], [], []
    inline_external = source.get('inlineExternalProperties', [])
    if not isinstance(inline_external, list):
        findings.append({'code': 'inline_external_properties_invalid', 'run_index': None, 'result_index': None})
    elif inline_external:
        findings.append({'code': 'inline_external_properties_not_interpreted', 'run_index': None, 'result_index': None})
    for index in range(max(len(plan['runs']), len(source['runs']))):
        def flag(code, result=None):
            findings.append({'code': code, 'run_index': index, 'result_index': result})
        expected = plan['runs'][index] if index < len(plan['runs']) else None
        run = source['runs'][index] if index < len(source['runs']) else None
        if expected is None:
            flag('run_outside_receiving_plan')
        if not isinstance(run, dict):
            flag('planned_run_missing_or_invalid')
            census.append({'run_index': index, 'identity': 'unavailable', 'results_state': 'unavailable',
                           'result_occurrences': None, 'invocation_occurrences': None, 'missing_rule_descriptors':
                           expected['required_rule_ids'] if expected else []})
            continue
        tool = run.get('tool')
        driver = tool.get('driver', {}) if isinstance(tool, dict) else {}
        driver = driver if isinstance(driver, dict) else {}
        automation = run.get('automationDetails')
        automation = automation if isinstance(automation, dict) else {}
        identity = (expected is not None and driver.get('name') == expected['tool_name']
                    and driver.get(expected['version_field']) == expected['tool_version']
                    and (expected['automation_id'] is None or automation.get('id') == expected['automation_id']))
        if not identity:
            flag('declared_run_identity_mismatch')
        _external_references(run.get('externalPropertyFileReferences', {}), flag)
        rules = _list(driver.get('rules', []), 1000)
        if rules is None:
            flag('rule_descriptors_invalid')
        descriptors = [r.get('id') if isinstance(r, dict) and _text(r.get('id')) else None for r in rules or []]
        if None in descriptors or len(set(descriptors)) != len(descriptors):
            flag('rule_descriptors_invalid_or_ambiguous')
        missing = [r for r in expected['required_rule_ids'] if r not in descriptors] if expected else []
        if missing:
            flag('requested_rule_descriptors_missing')
        invocations = _list(run.get('invocations'), 100)
        if invocations is None or expected is not None and len(invocations) != expected['expected_invocations']:
            flag('invocation_census_missing_or_mismatched')
        for number, invocation in enumerate(invocations or []):
            success = invocation.get('executionSuccessful') if isinstance(invocation, dict) else None
            success = success if type(success) is bool else None
            if success is not True:
                flag('execution_failed_or_unknown')
            notification_counts = Counter()
            if isinstance(invocation, dict):
                for field in ('toolExecutionNotifications', 'toolConfigurationNotifications'):
                    notices = _list(invocation.get(field, []), 1000)
                    if notices is None:
                        flag('notification_array_invalid')
                    for notice in notices or []:
                        level = notice.get('level', 'warning') if isinstance(notice, dict) else 'unknown'
                        level = level if level in LEVELS else 'unknown'
                        notification_counts[level] += 1
                        if level in ('error', 'unknown'):
                            flag('error_or_unknown_notification')
                if 'processStartFailureMessage' in invocation:
                    flag('process_start_failure_reported')
                if 'exitSignalName' in invocation or 'exitSignalNumber' in invocation:
                    flag('process_termination_signal_reported')
            invocation_rows.append({'run_index': index, 'invocation_index': number,
                                    'execution_successful': success, 'notification_counts': dict(notification_counts)})
        results = _list(run.get('results'), 2000)
        state = 'missing' if 'results' not in run else 'null' if run['results'] is None else 'array' if results is not None else 'invalid'
        if results is None:
            flag('results_unavailable_or_invalid')
        if len(records) + len(results or []) > 2000:
            _fail('total_result_limit')
        parsed = [_result(value, index, number, descriptors, flag) for number, value in enumerate(results or [])]
        if len({r['suppression_metadata'] for r in parsed}) > 1:
            flag('mixed_suppression_metadata_availability')
        if any('baselineState' in r for r in results or [] if isinstance(r, dict)) and any(
                not isinstance(r, dict) or 'baselineState' not in r for r in results or []):
            flag('incomplete_baseline_declarations')
        records.extend(parsed)
        census.append({'run_index': index, 'identity': 'declared_match' if identity else 'mismatched',
                       'results_state': state, 'result_occurrences': len(results) if results is not None else None,
                       'invocation_occurrences': len(invocations) if invocations is not None else None,
                       'missing_rule_descriptors': missing})
    counts = Counter(r['kind'] for r in records)
    return {'report_version': 'aau-sarif-review/1.0', 'profile': PROFILE, 'plan_sha256': plan_sha256,
            'source_sha256': digest(source_raw), 'security_decision': 'not_assessed',
            'status': 'review_required' if findings else 'no_diagnostic_tripwires', 'exit_code': int(bool(findings)),
            'runs': census, 'invocations': invocation_rows, 'results': records, 'findings': findings,
            'result_kind_occurrences': {k: counts[k] for k in (*KINDS, 'unknown')}, 'boundary': BOUNDARY,
            'implementation_sha256': {n: digest(Path(__file__).with_name(n).read_bytes()) for n in (
                'sarif_review.py', 'agent_bom.py', 'grader_review.py', 'inspect_pack.py', 'intake_review.py',
                'report_html.py', 'authority_html.py')}}


def render_review(report):
    body = table('Declared run census, not verified execution',
                 ['Run', 'Identity', 'Results state', 'Result occurrences', 'Invocation occurrences', 'Missing descriptors'],
                 [(r['run_index'], r['identity'], r['results_state'], r['result_occurrences'],
                   r['invocation_occurrences'], ', '.join(r['missing_rule_descriptors'])) for r in report['runs']])
    body += table('Recorded invocation evidence', ['Run / invocation', 'Execution successful', 'Notification counts'],
                  [(f"{r['run_index']} / {r['invocation_index']}", r['execution_successful'],
                    str(r['notification_counts'])) for r in report['invocations']])
    body += table('Every supplied result occurrence; no severity or suppression filtering',
                  ['Run / result', 'Rule', 'Kind', 'Declared level', 'Baseline assertion', 'Suppression metadata / declarations'],
                  [(f"{r['run_index']} / {r['result_index']}", r['rule_id'], r['kind'], r['declared_level'],
                    r['baseline_state'], r['suppression_metadata'] + ': ' + str(r['suppression_states'])) for r in report['results']])
    body += table('Diagnostic tripwires', ['Code', 'Run', 'Result'],
                  [(r['code'], r['run_index'], r['result_index']) for r in report['findings']])
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f'<title>SARIF receiving review</title><style>{STYLE}</style></head><body><main>'
            '<h1>Few results do not prove a clean scan</h1><p class="notice">Security: not assessed. '
            'Suppression is not a waiver; an absent-baseline assertion is not a verified fix.</p>'
            f'<p>{escape(report["status"])}. Result occurrences: {len(report["results"])}. '
            f'Diagnostic tripwires: {len(report["findings"])}.</p>'
            f'<details><summary>Scope and handling limits</summary><p>{escape(BOUNDARY)}</p></details>{body}'
            '<p>Indexes are zero-based. Original messages, paths and fixes remain in source.sarif; '
            'they are not opened or executed. Keep the complete packet private pending disclosure review. '
            'Replay: aau sarif-review verify DIRECTORY --plan-sha256 INDEPENDENTLY_RETAINED_PIN.</p>'
            '</main></body></html>')


def payloads(plan_raw, source_raw, *, plan_sha256):
    report = review(plan_raw, source_raw, plan_sha256=plan_sha256)
    files = {'plan.json': plan_raw, 'source.sarif': source_raw, 'report.json': rendered(report),
             'review.html': render_review(report).encode()}
    files['manifest.json'] = rendered({'pack_version': 'aau-sarif-pack/1.0',
                                      'files_sha256': {n: digest(b) for n, b in sorted(files.items())}})
    if any(len(b) > MAX_JSON_BYTES for b in files.values()):
        _fail('output_exceeds_limit')
    return report, files


def create_pack(plan_raw, source_raw, directory, *, plan_sha256):
    if directory.exists() or directory.is_symlink():
        _fail('output_already_exists')
    report, files = payloads(plan_raw, source_raw, plan_sha256=plan_sha256)
    directory.mkdir(parents=True, exist_ok=False)
    for name, raw in files.items():
        with (directory / name).open('xb') as stream:
            stream.write(raw)
    return report


def verify_pack(directory, *, plan_sha256):
    files, directories = _capture(directory)
    if directories or set(files) != FILES:
        _fail('packet_inventory_invalid')
    report, expected = payloads(files['plan.json'], files['source.sarif'], plan_sha256=plan_sha256)
    if files != expected:
        _fail('packet_does_not_recompute')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau sarif-review', description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('create')
    create.add_argument('plan', type=Path)
    create.add_argument('source', type=Path)
    create.add_argument('--out', type=Path, required=True)
    verify = commands.add_parser('verify')
    verify.add_argument('directory', type=Path)
    for command in (create, verify):
        command.add_argument('--plan-sha256', required=True)
    demo = commands.add_parser('demo')
    demo.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'demo':
            from .sarif_demo import create_demo
            create_demo(args.out)
            print('Created synthetic SARIF deliveries, not real scans or security assessments.')
            return 0
        report = (create_pack(_read_request(args.plan), _read_request(args.source), args.out, plan_sha256=args.plan_sha256)
                  if args.command == 'create' else verify_pack(args.directory, plan_sha256=args.plan_sha256))
        print(f'{report["status"]}; {len(report["results"])} result occurrences; security not assessed.')
        return report['exit_code']
    except (ValueError, OSError, TypeError, KeyError, RecursionError, OverflowError):
        print('error: sarif_review_input_or_replay_rejected; no verified diagnostic claimed.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
