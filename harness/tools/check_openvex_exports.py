"""Check actual AAU OpenVEX exports against a separately prepared, pinned native validator."""

import argparse
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[2]
PROFILE = 'aau-openvex-native-check/1.0'
LIBRARY = 'github.com/openvex/go-vex'
VERSION = 'v0.2.10'
MODULE_SUM = 'h1:DD5yZjNdJ6eQRRDx13ZKSCka5RhOn7nMdsuCKIFMoXo='
MAX_BYTES = 2_000_000
BOUNDARY = (
    'Maintainer-run compatibility check of public synthetic AAU exports against go-vex v0.2.10, '
    'not universal schema conformance, independent reproduction, authenticated assertions, '
    'production remediation, security approval or deployment authorization. All native errors '
    'and warnings are retained. A structurally accepted fixed assertion does not establish a fix. '
    'The helper receives JSON bytes only and does not follow links, filter findings or call a model. '
    'Proxy-disabled execution is not an OS-enforced air gap.'
)


def _bytes(document):
    return (json.dumps(document, indent=2, sort_keys=True) + '\n').encode()


def _module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def corpus():
    """Use reviewed repository code and fixed synthetic examples, never supplied code."""
    fix = _module(ROOT / 'verified-fix-commons/aau_fix.py', 'aau_openvex_fix_probe')
    exchange = _module(ROOT / 'agent-incident-exchange/aau_incident_exchange.py',
                       'aau_openvex_exchange_probe')
    cases = []

    def add(name, document, expectation='clean', check=None, semantic_note=None):
        cases.append({'name': name, 'document': document, 'expectation': expectation,
                      'required_check': check, 'semantic_note': semantic_note})

    def fix_case(name, contract):
        receipt = fix.evaluate_contract(contract)
        document = fix.build_openvex(contract, receipt)
        row = document['statements'][0]
        semantics = (row['status'] == 'under_investigation'
                     and row['products'] == [{'@id': contract['vulnerability']['affected_component']}]
                     and row['vulnerability']['name'] == contract['vulnerability']['identifier']
                     and 'action_statement' not in row
                     and contract['change']['description'] in row.get('status_notes', ''))
        if not semantics:
            raise ValueError('fixture export inferred impact status or lost subject/change evidence')
        add(name, document)
        return document

    for name in ('ai-generated-dependency-upgrade', 'least-privilege-configuration',
                 'essential-service-compensating-control'):
        contract = fix.load_json(ROOT / 'verified-fix-commons/examples' / (name + '.json'))
        fix_case('fix-' + name, contract)
    failed = copy.deepcopy(contract)
    failed['cases'][0]['after']['vulnerable'] = True
    base = fix_case('fix-failed-regression', failed)

    original = exchange.load_json(ROOT / 'agent-incident-exchange/examples/reference-exchange.json')
    add('incident-reference', exchange.openvex_export(original))
    for status in sorted(exchange.STATUSES):
        candidate = copy.deepcopy(original)
        for entry in candidate['entries']:
            entry['status'] = status
        candidate['exchange_sha256'] = exchange.digest(
            {key: value for key, value in candidate.items() if key != 'exchange_sha256'})
        document = exchange.openvex_export(candidate)
        for entry, row in zip(candidate['entries'], document['statements'], strict=True):
            expected = 'under_investigation'
            if (row['status'] != expected or row['vulnerability']['name'] != entry['incident_id']
                    or status not in row.get('status_notes', '')
                    or entry['authority_boundary'] not in
                    (row.get('status_notes', '') + row.get('action_statement', ''))
                    or (expected != 'affected' and 'action_statement' in row)):
                raise ValueError('incident export inferred impact status or lost source status/authority')
        add('incident-' + status.replace('_', '-'), document)

    mutations = []

    def mutated(name, expectation, check):
        document = copy.deepcopy(base)
        mutations.append((name, document, expectation, check))
        return document

    mutated('missing-name', 'error', 'required')['statements'][0]['vulnerability'].pop('name')
    mutated('missing-product', 'error', 'product')['statements'][0].pop('products')
    mutated('invalid-status', 'error', 'status')['statements'][0]['status'] = 'approved'
    mutated('invalid-date', 'error', 'field-type')['timestamp'] = 'not-a-timestamp'
    mutated('invalid-purl', 'error', 'purl')['statements'][0]['products'][0]['@id'] = 'pkg:not a purl'
    mutated('unknown-context', 'warning', 'context')['@context'] = 'https://openvex.dev/ns/v9.0.0'
    mutated('unknown-field', 'warning', 'unknown-field')['unrecognized_aau_field'] = True
    mutated('empty-statements', 'warning', 'statements')['statements'] = []
    mutated('investigation-action', 'error', 'status')['statements'][0]['action_statement'] = 'Review it'
    mutated('unjustified-not-affected', 'error', 'status')['statements'][0]['status'] = 'not_affected'
    fixed_action = mutated('fixed-action', 'error', 'status')['statements'][0]
    fixed_action['status'], fixed_action['action_statement'] = 'fixed', 'Review it'
    for name, document, expectation, check in mutations:
        add(name, document, expectation, check)
    unsupported = copy.deepcopy(base)
    unsupported['statements'][0]['status'] = 'fixed'
    add('accepted-unsupported-fixed-claim', unsupported, semantic_note=(
        'The native validator accepts this constructed fixed assertion. Its acceptance cannot '
        'establish remediation: it was made by changing a failed-fixture document, without a fix. '
        'AAU exporter status assertions are tested separately above.'))
    return cases


def check_result(raw, returncode):
    if len(raw) > MAX_BYTES:
        raise ValueError('native validation output exceeds bound')
    try:
        result = json.loads(raw)
    except (ValueError, UnicodeDecodeError) as error:
        raise ValueError('native helper did not return JSON') from error
    if (not isinstance(result, dict) or result.get('profile') != PROFILE
            or type(result.get('valid')) is not bool
            or type(result.get('errors')) is not int or type(result.get('warnings')) is not int
            or not isinstance(result.get('findings'), list)):
        raise ValueError('native helper response contract mismatch')
    counts = {'error': 0, 'warning': 0}
    for finding in result['findings']:
        if (not isinstance(finding, dict) or finding.get('severity') not in counts
                or not isinstance(finding.get('check'), str) or not finding['check']
                or not isinstance(finding.get('message'), str)):
            raise ValueError('native finding contract mismatch')
        counts[finding['severity']] += 1
    if (result['errors'] != counts['error'] or result['warnings'] != counts['warning']
            or result['valid'] != (counts['error'] == 0)
            or returncode != (1 if counts['error'] else 0)):
        raise ValueError('native finding counts or exit code disagree')
    return result


def matches(case, result):
    expectation = case['expectation']
    accepted = {'clean': result['errors'] == result['warnings'] == 0,
                'error': result['errors'] > 0,
                'warning': result['errors'] == 0 and result['warnings'] > 0}[expectation]
    required = case['required_check']
    return accepted and (required is None or any(row['check'] == required for row in result['findings']))


def run(validator, output):
    if output.exists() or output.is_symlink():
        raise ValueError('check output must be a new directory')
    if validator.is_symlink() or not validator.is_file() or not os.access(validator, os.X_OK):
        raise ValueError('validator must be a reviewed regular executable, not a symlink')
    validator = validator.resolve(strict=True)
    environment = {'PATH': os.defpath, 'LANG': 'C.UTF-8', 'GOTOOLCHAIN': 'local',
                   'GOPROXY': 'off', 'GOSUMDB': 'off', 'GOENV': 'off'}
    identity_run = subprocess.run([str(validator), '--version'], capture_output=True,
                                  env=environment, timeout=15)
    if identity_run.returncode != 0 or len(identity_run.stdout) > 10_000:
        raise ValueError('native helper identity unavailable')
    identity = json.loads(identity_run.stdout)
    if (not isinstance(identity, dict) or identity.get('profile') != PROFILE
            or identity.get('library') != LIBRARY or identity.get('version') != VERSION
            or identity.get('module_sum') != MODULE_SUM):
        raise ValueError('native helper library identity mismatch')
    cases, records = corpus(), []
    for case in cases:
        raw = _bytes(case['document'])
        if len(raw) > MAX_BYTES:
            raise ValueError('probe input exceeds bound')
        completed = subprocess.run([str(validator)], input=raw, capture_output=True,
                                   env=environment, timeout=15)
        result = check_result(completed.stdout, completed.returncode)
        records.append({key: value for key, value in case.items() if key != 'document'} | {
            'source_sha256': hashlib.sha256(raw).hexdigest(),
            'native_result': result, 'native_exit_code': completed.returncode,
            'expectation_met': matches(case, result),
        })
    report = {'report_version': 'aau-openvex-interoperability/1.0', 'boundary': BOUNDARY,
              'helper_identity': identity, 'helper_sha256': hashlib.sha256(validator.read_bytes()).hexdigest(),
              'cases': records, 'case_count': len(records),
              'expectations_met': sum(row['expectation_met'] for row in records)}
    output.mkdir(parents=True, exist_ok=False)
    for case in cases:
        with (output / (case['name'] + '.openvex.json')).open('xb') as stream:
            stream.write(_bytes(case['document']))
    with (output / 'compatibility.json').open('xb') as stream:
        stream.write(_bytes(report))
    print(f"OpenVEX native checks: {report['expectations_met']}/{report['case_count']} expectations met.")
    return 0 if report['expectations_met'] == report['case_count'] else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--validator', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    try:
        raise SystemExit(run(args.validator, args.out))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(2, f'OpenVEX compatibility check failed: {error}\n')
