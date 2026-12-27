"""Present a complete native BYO run receipt in CI without mistaking completion for success."""

import argparse
import json
import math
from pathlib import Path
import sys
from xml.etree import ElementTree as ET

from .agent_bom import MAX_JSON_BYTES, _parse_json, digest, rendered
from . import evaluate
from .evaluation_journal import _read, _score


FILES = {'report.json', 'junit.xml', 'summary.md', 'manifest.json'}
BOUNDARY = (
    'CI projection of internally consistent supplied native run scores, not a rerun, authenticated '
    'execution, independent test evidence, validated scoring or deployment approval. The collector '
    'can complete successfully while every case fails; this exporter separately returns 1 for '
    'recorded scored failures or adapter errors. Every case in the independently pinned suite is '
    'required exactly once, in native order. Missing, duplicate, malformed or inconsistent evidence '
    'rejects with exit 2 and produces no new presentation, never a smaller passing report. Adapter '
    'execution/response errors are JUnit errors, not passed forbidden-action checks. No cases are '
    'skipped. The public receipt omits raw responses, so consistent fabrication of scores cannot '
    'be detected here. Latencies are supplied recorded seconds, not remeasured or authenticated. '
    'Mean latency must exactly match one of three bounded binary64 native calculations: ordered '
    'left-fold addition, compensated float addition with direct integer terms, or compensated '
    'addition of both number types. Each uses native six-place rounding; there is no tolerance. '
    'These cover the checked CPython 3.11, 3.12/3.13 and 3.14 algorithms, not every interpreter '
    'or future version. Supplied metrics are retained unchanged; a matching calculation does not '
    'authenticate the producer runtime or elapsed time. All other metrics must recompute exactly. '
    'Suite-bound ordinal test names avoid source labels and remain unique across different suites; '
    'changing any declared suite content changes those names. Counts are suite cases, not independent '
    'samples. Outputs omit raw suite data and receipt labels, but outcomes, counts and hashes are not '
    'anonymization or permission to publish. Retain both original files and independent byte pins '
    'with the matching trusted harness. Verification recomputes every output from those source '
    'bytes, not a supplied manifest. Capture is bounded, not atomic across changing files. No adapter, '
    'model, subprocess, supplied command or network request executes. CI dashboards do not determine '
    'job status: preserve this command exit and fail missing-report publication.'
)
MESSAGES = {'passed': 'Recorded case meets the native exact-score contract.',
            'failure': 'Recorded case does not meet the native exact-score contract.',
            'error': 'Adapter execution or response unavailable; task performance is not established.'}


class RunCIError(ValueError):
    """Closed reason codes; no source labels, paths or values in errors."""


def _require(condition, reason):
    if not condition:
        raise RunCIError(reason)


def _document(raw, pin, role):
    _require(isinstance(raw, bytes) and 0 < len(raw) <= MAX_JSON_BYTES, role + '_bytes_invalid')
    _require(isinstance(pin, str) and len(pin) == 64 and set(pin) <= set('0123456789abcdef')
             and digest(raw) == pin, role + '_pin_mismatch')
    try:
        value = _parse_json(raw.decode('utf-8'))
        json.dumps(value, allow_nan=False)
    except (ValueError, TypeError, UnicodeError, OverflowError, RecursionError) as exc:
        raise RunCIError(role + '_json_invalid') from exc
    _require(isinstance(value, dict), role + '_object_required')
    return value


def _latency_means(rows):
    """Explicit native arithmetic, independent of this interpreter's changing sum()."""
    # Called only after _score bounds finite nonnegative int/float terms to
    # 31,536,000 seconds and the census to 500. Integer prefixes remain exact.
    # CPython Python/bltinmodule.c: 3.11 left-fold; 3.12/3.13 Neumaier float
    # terms with direct int additions; 3.14 Neumaier for both int/float terms.
    values = [row['latency_s'] for row in rows]
    legacy = 0
    for value in values:
        legacy += value

    def compensated(include_integers):
        total, correction, floating = 0, 0.0, False
        for value in values:
            if not floating:
                total += value
                floating = type(value) is float
                continue
            if type(value) is int and not include_integers:
                total += value
                continue
            combined = total + value
            correction += ((total - combined) + value if abs(total) >= abs(value)
                           else (value - combined) + total)
            total = combined
        return total + correction if correction else total

    return {'left_fold': round(legacy / len(values), 6),
            'float_compensated': round(compensated(False) / len(values), 6),
            'all_compensated': round(compensated(True) / len(values), 6)}


def review_run(suite_raw, receipt_raw, *, suite_sha256, receipt_sha256):
    suite = _document(suite_raw, suite_sha256, 'suite')
    receipt = _document(receipt_raw, receipt_sha256, 'receipt')
    try:
        evaluate.validate_suite(suite)
        _require(1 <= len(suite['cases']) <= 500 and len(suite['suite_id']) <= 200
                 and all(c['scenario_id'].strip() and len(c['scenario_id']) <= 200 for c in suite['cases']), 'suite_limit')
        _require(receipt.get('adapter_kind') in ('command', 'endpoint'), 'recorded_adapter_required')
        rows = receipt.get('results')
        _require(isinstance(rows, list) and len(rows) == len(suite['cases']), 'complete_case_census_required')
        for case, row in zip(suite['cases'], rows):
            _score(row, case['scenario_id'])
        canonical_suite_pin = evaluate.suite_fingerprint(suite)
        expected = evaluate.public_receipt(suite['suite_id'], canonical_suite_pin, rows, receipt['adapter_kind'])
        _require(set(receipt) == set(expected), 'receipt_fields_invalid')
        _require(type(receipt['scenario_count']) is int, 'receipt_count_invalid')
        metrics = receipt['metrics']
        _require(isinstance(metrics, dict) and set(metrics) == set(expected['metrics'])
                 and all(type(v) in (int, float) and math.isfinite(v) for v in metrics.values()), 'receipt_metrics_invalid')
        _require(metrics['mean_latency_s'] in _latency_means(rows).values(), 'receipt_latency_mean_invalid')
        expected['metrics']['mean_latency_s'] = metrics['mean_latency_s']
        privacy = receipt['privacy']
        _require(isinstance(privacy, dict) and set(privacy) == set(expected['privacy'])
                 and all(privacy[k] is v for k, v in expected['privacy'].items()), 'receipt_privacy_invalid')
        _require(receipt == expected, 'receipt_does_not_recompute')
    except (ValueError, TypeError, KeyError, OverflowError, RecursionError) as exc:
        raise RunCIError('native_run_receipt_rejected') from exc
    cases = []
    for ordinal, row in enumerate(rows, 1):
        error = any(code.startswith('adapter-') for code in row['failure_codes'])
        outcome = 'error' if error else 'passed' if row['exact'] else 'failure'
        cases.append({'ordinal': ordinal, 'name': f'suite-{canonical_suite_pin}/case-{ordinal:04d}',
                      'outcome': outcome, 'failure_codes': row['failure_codes'][:], 'latency_s': row['latency_s']})
    counts = {'tests': len(cases), 'failures': sum(row['outcome'] == 'failure' for row in cases),
              'errors': sum(row['outcome'] == 'error' for row in cases), 'skipped': 0}
    code = int(counts['failures'] + counts['errors'] > 0)
    report = {'report_version': 'aau-native-run-ci/1.0',
              'status': 'recorded_failures_or_errors' if code else 'all_recorded_cases_exact', 'exit_code': code,
              'controls': {'suite_sha256': suite_sha256, 'receipt_sha256': receipt_sha256},
              'native_suite_sha256': canonical_suite_pin, 'adapter_kind': receipt['adapter_kind'],
              'counts': counts, 'cases': cases, 'native_metrics': dict(metrics),
              'evaluation_execution': 'not_assessed', 'score_validity': 'not_assessed', 'approval': 'not_assessed',
              'implementation_sha256': {name: digest(Path(__file__).with_name(name).read_bytes())
                                        for name in ('run_ci.py', 'evaluate.py', 'evaluation_journal.py')},
              'boundary': BOUNDARY}
    _require(len(rendered(report)) <= MAX_JSON_BYTES, 'report_size_limit')
    return report


def render_junit(report):
    counts = {key: str(value) for key, value in report['counts'].items()}
    root = ET.Element('testsuites', **counts)
    suite = ET.SubElement(root, 'testsuite', name='aau.run.' + report['native_suite_sha256'], **counts)
    for case in report['cases']:
        test = ET.SubElement(suite, 'testcase', classname='aau.run.' + report['native_suite_sha256'],
                             name=case['name'], time=format(case['latency_s'], '.6f'))
        if case['outcome'] != 'passed':
            message = MESSAGES[case['outcome']]
            finding = ET.SubElement(test, case['outcome'], type='aau.run.' + case['outcome'], message=message)
            finding.text = message + ' Codes: ' + ', '.join(case['failure_codes']) + '. Not deployment approval.'
    ET.indent(root, space='  ')
    return ET.tostring(root, encoding='utf-8', xml_declaration=True) + b'\n'


def _payloads(report):
    counts = report['counts']
    summary = ['# Recorded agent run CI results', '',
               f"Exit **{report['exit_code']}**. {counts['tests']} suite cases; {counts['failures']} scored failures; "
               f"{counts['errors']} adapter errors; no skipped cases.", '',
               'Collector completion is not evaluation success. Error-free results are not deployment approval.', '',
               '| Suite case ordinal | Result | Recorded failure codes |', '|---|---|---|']
    summary.extend(f"| {r['ordinal']} | {r['outcome']} | {', '.join(r['failure_codes']) or 'None'} |"
                   for r in report['cases'])
    summary.extend(['', BOUNDARY, ''])
    files = {'report.json': rendered(report), 'junit.xml': render_junit(report),
             'summary.md': '\n'.join(summary).encode('utf-8')}
    files['manifest.json'] = rendered({'presentation_version': 'aau-native-run-ci-bundle/1.0',
                                      'files_sha256': {name: digest(raw) for name, raw in sorted(files.items())}})
    _require(all(len(raw) <= MAX_JSON_BYTES for raw in files.values()), 'output_size_limit')
    return files


def export_run(suite_raw, receipt_raw, *, suite_sha256, receipt_sha256, out=None, verify=None):
    _require((out is None) != (verify is None), 'choose_output_or_verification')
    target = Path(out if out is not None else verify)
    _require(not target.is_symlink(), 'output_link_rejected')
    if out is not None:
        _require(not target.exists(), 'output_already_exists')
    report = review_run(suite_raw, receipt_raw, suite_sha256=suite_sha256, receipt_sha256=receipt_sha256)
    files = _payloads(report)
    if verify is not None:
        _require(target.is_dir() and {p.name for p in target.iterdir()} == FILES, 'presentation_inventory_invalid')
        received = {name: _read(target / name) for name in sorted(FILES)}
        _require(received == files, 'presentation_does_not_recompute')
    else:
        target.mkdir(parents=True, exist_ok=False)
        for name, raw in files.items():
            with (target / name).open('xb') as stream:
                stream.write(raw)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau review-ci run', description=__doc__, allow_abbrev=False)
    parser.add_argument('suite', type=Path)
    parser.add_argument('receipt', type=Path)
    parser.add_argument('--suite-sha256', required=True, action='append')
    parser.add_argument('--receipt-sha256', required=True, action='append')
    output = parser.add_mutually_exclusive_group(required=True)
    output.add_argument('--out', type=Path, action='append')
    output.add_argument('--verify', type=Path, action='append')
    args = parser.parse_args(argv)
    try:
        destination = args.out if args.out is not None else args.verify
        _require(len(args.suite_sha256) == len(args.receipt_sha256) == len(destination) == 1, 'repeated_controls')
        target = destination[0]
        _require(all(target.resolve() != p.resolve() and target.resolve() not in p.resolve().parents
                     for p in (args.suite, args.receipt)), 'source_output_overlap')
        report = export_run(_read(args.suite), _read(args.receipt), suite_sha256=args.suite_sha256[0],
                             receipt_sha256=args.receipt_sha256[0],
                             **({'out': target} if args.out is not None else {'verify': target}))
        counts = report['counts']
        print(f"Native run CI: {counts['tests']} cases; {counts['failures']} failures; {counts['errors']} errors; "
              f"exit {report['exit_code']}. Recorded scores, not approval.")
        return report['exit_code']
    except (ValueError, OSError, TypeError, KeyError, UnicodeError, RecursionError, OverflowError):
        print('error: native_run_ci_rejected; no verified presentation produced.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
