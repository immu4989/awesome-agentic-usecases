"""Run a pinned Syft binary against three fixed, synthetic, copied lockfiles only."""

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tarfile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FIXTURES = ROOT / 'harness/tests/fixtures/sbom'
CONFIG_SHA256 = 'cc0440d12a4d1c3f0c955c9c94198952f6babc016f8f7fb8c886c9be8d664597'
INPUTS = {
    'declared-leaf': '327508bf5213a67adc8a539736f4f1e145238ddee691d97f527114b7f2889315',
    'two-package': 'e0ef41d828d0b5910ec789b0907d7b9e3de1e544b52ee43915529ff0e88dd13f',
    'three-package-chain': '71f1d1ec6064861ebe0003ad003293dea32813d89a86c246aa597a96fdced880',
}
EXPECTED_PURLS = {
    'declared-leaf': ['pkg:npm/aau-synthetic-app@1.0.0'],
    'two-package': ['pkg:npm/aau-synthetic-app@1.0.0', 'pkg:npm/aau-synthetic-leaf@2.0.0'],
    'three-package-chain': ['pkg:npm/aau-synthetic-app@1.0.0', 'pkg:npm/aau-synthetic-leaf@2.0.0',
                            'pkg:npm/aau-synthetic-middle@3.0.0'],
}
BOUNDARY = (
    'Maintainer interoperability on three fixed synthetic lockfiles, not a complete SBOM '
    'for this repository, independent reproduction, package installation, vulnerability scan, '
    'schema validation, authenticated provenance, government adoption, or deployment approval. '
    'Only the JavaScript lockfile package cataloger is selected; file catalogers are explicitly '
    'excluded. Network-capable enrichment, filesystem caching and app updates '
    'are disabled in explicit config and credentials are not inherited; this is not an '
    'OS-enforced network air gap. Native UUIDs, timestamps, paths and output bytes are retained '
    'unchanged; byte-identical producer runs are not promised.'
)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def bounded(path, maximum):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > maximum:
        raise ValueError('missing, linked, or oversized input: ' + path.name)
    return path.read_bytes()


def write(path, raw):
    with path.open('xb') as stream:
        stream.write(raw)


def encoded(value):
    return (json.dumps(value, indent=2, sort_keys=True) + '\n').encode()


def preparation_module():
    spec = importlib.util.spec_from_file_location('aau_syft_preparation', HERE / 'prepare.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def validate_prepared(directory):
    if directory.is_symlink():
        raise ValueError('prepared directory must not be a symlink')
    preparation = preparation_module()
    receipt_raw = bounded(directory / 'preparation.json', 32_000)
    receipt = json.loads(receipt_raw)
    target = preparation.ARCHIVES.get((preparation.platform.system(), preparation.platform.machine()))
    if target is None:
        raise ValueError('unsupported producer platform')
    filename, size, checksum = target
    archive = bounded(directory / filename, size)
    if len(archive) != size or digest(archive) != checksum:
        raise ValueError('prepared archive is not the reviewed release')
    binary = bounded(directory / 'syft', 200_000_000)
    license_raw = bounded(directory / 'LICENSE', 100_000)
    with tarfile.open(directory / filename, 'r:gz') as stream:
        for name, raw in (('syft', binary), ('LICENSE', license_raw)):
            members = [member for member in stream.getmembers() if member.name == name]
            if len(members) != 1 or not members[0].isfile() or members[0].size != len(raw):
                raise ValueError('prepared file not uniquely present in pinned archive')
            source = stream.extractfile(members[0])
            with source:
                archived_digest = hashlib.sha256()
                while chunk := source.read(1024 * 1024):
                    archived_digest.update(chunk)
                if archived_digest.hexdigest() != digest(raw):
                    raise ValueError('prepared file differs from pinned archive')
    expected = {'preparation_version': 'aau-syft-preparation/1.0', 'producer': 'Syft',
                'version': preparation.VERSION, 'source_commit': preparation.COMMIT,
                'archive': filename, 'archive_bytes': size, 'archive_sha256': checksum,
                'archive_url': preparation.RELEASE + filename,
                'binary_sha256': digest(binary), 'license_sha256': digest(license_raw)}
    if any(receipt.get(key) != value for key, value in expected.items()):
        raise ValueError('preparation receipt does not match pinned producer')
    return receipt_raw, license_raw


def environment(work):
    return {'PATH': os.defpath, 'LANG': 'C.UTF-8', 'TMPDIR': str(work)}


def capture(prepared, output):
    if output.exists() or output.is_symlink():
        raise ValueError('capture output must be a new directory')
    receipt_raw, license_raw = validate_prepared(prepared)
    prepared = prepared.resolve(strict=True)
    config_raw = bounded(HERE / 'syft.yaml', 16_000)
    if digest(config_raw) != CONFIG_SHA256:
        raise ValueError('configuration differs from reviewed pin')
    source_inputs = {}
    for name, pin in INPUTS.items():
        path = FIXTURES / name / 'package-lock.json'
        if path.parent.is_symlink():
            raise ValueError('synthetic fixture directory must not be a symlink')
        raw = bounded(path, 16_000)
        if digest(raw) != pin:
            raise ValueError('synthetic fixture differs from reviewed pin: ' + name)
        source_inputs[name] = raw
    output.mkdir(parents=True, exist_ok=False)
    output = output.resolve(strict=True)
    work = output / 'work'
    work.mkdir()
    env = environment(work)
    producer = prepared / 'syft'
    write(output / 'syft.yaml', config_raw)
    identity = subprocess.run([str(producer), 'version', '--config', str(output / 'syft.yaml'), '-o', 'json'], cwd=work, env=env,
                              capture_output=True, check=True, timeout=15)
    if len(identity.stdout) > 16_000:
        raise ValueError('producer identity output exceeds bounds')
    version = json.loads(identity.stdout)
    preparation = preparation_module()
    if version.get('version') != preparation.VERSION or version.get('gitCommit') != preparation.COMMIT:
        raise ValueError('producer identity does not match reviewed release')
    write(output / 'producer-version.json', identity.stdout)
    write(output / 'preparation.json', receipt_raw)
    write(output / 'SYFT-LICENSE', license_raw)
    rows = []
    for name, source_raw in source_inputs.items():
        folder = output / name
        source = folder / 'input'
        source.mkdir(parents=True)
        write(source / 'package-lock.json', source_raw)
        cdx = folder / 'bom.cdx.json'
        native = folder / 'bom.syft.json'
        command = [str(producer), 'scan', 'dir:' + str(source), '--config', str(output / 'syft.yaml'),
                   '--override-default-catalogers', 'javascript-lock-cataloger', '--select-catalogers=-file', '--base-path', str(source),
                   '--parallelism', '1', '--source-name', 'aau-synthetic-sbom', '--source-version', '1.0.0',
                   '-o', 'cyclonedx-json@1.7', '-o', 'syft-json=' + str(native)]
        with cdx.open('xb') as stdout, (folder / 'stderr.txt').open('xb') as stderr:
            result = subprocess.run(command, cwd=work, env=env, stdout=stdout, stderr=stderr,
                                    check=False, timeout=60)
        raw = bounded(cdx, 4_000_000)
        native_raw = bounded(native, 4_000_000)
        bounded(folder / 'stderr.txt', 1_000_000)
        document, native_document = json.loads(raw), json.loads(native_raw)
        actual = sorted(component['purl'] for component in document.get('components', []))
        catalogers = sorted({artifact['foundBy'] for artifact in native_document.get('artifacts', [])})
        configuration = native_document['descriptor']['configuration']
        used = sorted(configuration['catalogers']['used'])
        expected_used = ['javascript-lock-cataloger']
        network_disabled = (configuration['packages']['javascript']['search-remote-licenses'] is False
                            and configuration['packages']['javascript']['npm-base-url'] == 'https://example.invalid'
                            and configuration['archive']['include-indexed-archives'] is False
                            and configuration['archive']['include-unindexed-archives'] is False
                            and configuration['files']['selection'] == 'none')
        accepted = (result.returncode == 0 and document.get('bomFormat') == 'CycloneDX'
                    and document.get('specVersion') == '1.7' and actual == EXPECTED_PURLS[name]
                    and catalogers == ['javascript-lock-cataloger'] and used == expected_used
                    and network_disabled)
        rows.append({'case': name, 'command': command, 'input_sha256': INPUTS[name],
                     'cyclonedx_sha256': digest(raw), 'syft_json_sha256': digest(native_raw),
                     'expected_purls': EXPECTED_PURLS[name], 'observed_purls': actual,
                     'observed_catalogers': catalogers, 'producer_exit': result.returncode,
                     'observed_used_catalogers': used, 'selected_config_matches': network_disabled,
                     'expectation_met': accepted, 'schema_validation': 'not_performed'})
    report = {'capture_version': 'aau-native-sbom-capture/1.0', 'boundary': BOUNDARY,
              'config_sha256': CONFIG_SHA256, 'cases': rows, 'case_count': len(rows),
              'expectations_met': sum(row['expectation_met'] for row in rows)}
    write(output / 'capture.json', encoded(report))
    print(f"Native synthetic SBOM capture: {report['expectations_met']}/{len(rows)} expectations met.")
    return int(report['expectations_met'] != len(rows))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepared', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    try:
        raise SystemExit(capture(args.prepared, args.out))
    except (OSError, ValueError, KeyError, tarfile.TarError, subprocess.SubprocessError) as error:
        parser.exit(2, f'Native SBOM capture failed: {error}\n')
