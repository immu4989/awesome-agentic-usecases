"""Replay unchanged native synthetic CycloneDX inventories against explicit receiving plans."""

import argparse
import copy
import hashlib
import importlib.util
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DECISIONS = ('security_decision', 'software_identity', 'inventory_completeness',
             'signature_validation', 'minimum_elements_conformance')
REQUIRED_CODES = {
    'declared-leaf': {'lifecycle_evidence_unavailable', 'dependency_graph_unavailable'},
    'two-package': {'lifecycle_evidence_unavailable', 'subject_dependency_graph_node_absent'},
    'three-package-chain': {'lifecycle_evidence_unavailable', 'subject_dependency_graph_node_absent'},
    'wrong-root-version': {'lifecycle_evidence_unavailable', 'root_version_mismatch_or_missing'},
    'missing-required-component': {'lifecycle_evidence_unavailable', 'required_component_purl_missing'},
}
BOUNDARY = (
    'Maintainer-run interoperability, not independent reproduction, schema validation, '
    'authenticated provenance, inventory completeness, government adoption, or deployment '
    'approval. Receiving expectations are independent test constants, not inferred from '
    'the delivered inventory. Unchanged native inventories intentionally retain missing '
    'lifecycle and dependency-list evidence. A matched expectation means the diagnostic '
    'was reproducible, not that the software or inventory is safe or complete.'
)


def capture_module():
    spec = importlib.util.spec_from_file_location('aau_sbom_capture_probe',
                                                ROOT / 'harness/compatibility/sbom/capture.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def plan_for(name, as_of):
    probe = capture_module()
    if name not in probe.EXPECTED_PURLS:
        raise ValueError('no independently enumerated receiving plan for case')
    return {'plan_version': 'aau-sbom-review-plan/1.0',
            'profile': 'cyclonedx-1.7-receiver-scope/1.0',
            'expected_root': {'name': 'aau-synthetic-sbom', 'version': '1.0.0',
                              'purl': None, 'sha256': None},
            'accepted_lifecycle_phases': ['pre-build'], 'as_of': as_of,
            'max_age_seconds': 86400, 'required_component_purls': probe.EXPECTED_PURLS[name][:],
            'dependency_policy': 'explicit-direct-lists'}


def read_capture(directory):
    probe = capture_module()
    if directory.is_symlink():
        raise ValueError('capture directory must not be a symlink')
    report = json.loads(probe.bounded(directory / 'capture.json', 100_000))
    rows = report.get('cases')
    if (report.get('capture_version') != 'aau-native-sbom-capture/1.0'
            or report.get('config_sha256') != probe.CONFIG_SHA256
            or not isinstance(rows, list) or len(rows) != len(probe.INPUTS)
            or [row.get('case') for row in rows] != list(probe.INPUTS)):
        raise ValueError('capture manifest does not describe the fixed native corpus')
    result = {}
    for row in rows:
        name = row['case']
        folder = directory / name
        if folder.is_symlink() or (folder / 'input').is_symlink():
            raise ValueError('captured case directory must not be a symlink')
        source = probe.bounded(folder / 'bom.cdx.json', 4_000_000)
        native = probe.bounded(folder / 'bom.syft.json', 4_000_000)
        input_raw = probe.bounded(folder / 'input/package-lock.json', 16_000)
        if (probe.digest(source) != row.get('cyclonedx_sha256')
                or probe.digest(native) != row.get('syft_json_sha256')
                or probe.digest(input_raw) != probe.INPUTS[name]
                or row.get('input_sha256') != probe.INPUTS[name]
                or row.get('expectation_met') is not True or row.get('producer_exit') != 0):
            raise ValueError('captured input/output does not match recorded producer evidence')
        document = json.loads(source)
        if (document.get('bomFormat') != 'CycloneDX' or document.get('specVersion') != '1.7'
                or sorted(component['purl'] for component in document.get('components', []))
                != probe.EXPECTED_PURLS[name]):
            raise ValueError('captured inventory differs from fixed synthetic inventory')
        result[name] = source
    return result


def run(capture, output, as_of):
    from aau_harness.sbom_review import create_pack, verify_pack

    if output.exists() or output.is_symlink():
        raise ValueError('receiver output must be a new directory')
    probe = capture_module()
    sources = read_capture(capture)
    cases = [(name, plan_for(name, as_of), source) for name, source in sources.items()]
    base = plan_for('two-package', as_of)
    wrong_version = copy.deepcopy(base)
    wrong_version['expected_root']['version'] = '9.9.9'
    cases.append(('wrong-root-version', wrong_version, sources['two-package']))
    missing = copy.deepcopy(base)
    missing['required_component_purls'].append('pkg:npm/aau-synthetic-absent@9.0.0')
    cases.append(('missing-required-component', missing, sources['two-package']))
    results = []
    for name, plan, source in cases:
        plan_raw = probe.encoded(plan)
        pin = hashlib.sha256(plan_raw).hexdigest()
        folder = output / name
        report = create_pack(plan_raw, source, folder, plan_sha256=pin)
        replay = verify_pack(folder, plan_sha256=pin)
        codes = {finding['code'] for finding in report['findings']}
        accepted = (report == replay and report['exit_code'] == 1
                    and report['source_sha256'] == probe.digest(source)
                    and REQUIRED_CODES[name] <= codes
                    and all(report[field] == 'not_assessed' for field in DECISIONS))
        results.append({'case': name, 'plan_sha256': pin, 'source_sha256': probe.digest(source),
                        'expectation_met': accepted, 'finding_codes': sorted(codes),
                        'report': report, 'schema_validation': 'not_performed'})
    summary = {'probe_version': 'aau-native-sbom-receiver/1.0', 'boundary': BOUNDARY,
               'as_of': as_of, 'case_count': len(results), 'cases': results,
               'expectations_met': sum(row['expectation_met'] for row in results)}
    probe.write(output / 'receiver-check.json', probe.encoded(summary))
    print(f"Native SBOM receiving checks: {summary['expectations_met']}/{len(results)} expectations met.")
    return int(summary['expectations_met'] != len(results))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture', type=Path, required=True)
    parser.add_argument('--as-of', required=True, help='Independent receiving timestamp, UTC RFC3339 ending in Z')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    try:
        raise SystemExit(run(args.capture, args.out, args.as_of))
    except (OSError, ValueError, KeyError) as error:
        parser.exit(2, f'Native SBOM receiving check failed: {error}\n')
