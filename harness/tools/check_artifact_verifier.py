"""Re-run pinned Cosign against captured positive and adversarial synthetic bundles."""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from aau_harness.artifact_verifier import _verify_bundle, digest

CASES = (
    ('valid', 'source.bundle.json', 'artifact.bin', 'public-key.pem', 0),
    ('same-label-other-artifact', 'source.bundle.json', 'other-artifact.bin', 'public-key.pem', 1),
    ('unknown-key', 'source.bundle.json', 'artifact.bin', 'unknown-key.pem', 1),
    ('tampered-payload', 'tampered-payload.bundle.json', 'artifact.bin', 'public-key.pem', 1),
    ('tampered-signature', 'tampered-signature.bundle.json', 'artifact.bin', 'public-key.pem', 1),
    ('signed-unexpected-controls', 'unexpected-controls.bundle.json', 'artifact.bin', 'public-key.pem', 0),
)


def read(path, maximum=2_000_000):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > maximum:
        raise ValueError('invalid capture member: ' + path.name)
    raw = path.read_bytes()
    if len(raw) > maximum:
        raise ValueError('capture member size changed: ' + path.name)
    return raw


def check(capture, cosign, output):
    if output.exists() or output.is_symlink():
        raise ValueError('probe output must be new')
    if capture.is_symlink() or not capture.is_dir():
        raise ValueError('capture must be a regular directory')
    receipt = json.loads(read(capture / 'capture.json'))
    files = receipt.get('files')
    if (receipt.get('capture_version') != 'aau-artifact-native-capture/1.0'
            or not isinstance(files, dict) or len(files) > 40
            or {p.name for p in capture.iterdir()} != set(files) | {'capture.json'}):
        raise ValueError('capture inventory invalid')
    for name, row in files.items():
        if Path(name).name != name or not isinstance(row, dict):
            raise ValueError('capture member declaration invalid')
        raw = read(capture / name)
        if row != {'bytes': len(raw), 'sha256': digest(raw)}:
            raise ValueError('capture member checksum mismatch: ' + name)
    output.mkdir(parents=True, exist_ok=False)
    results = []
    for name, bundle, artifact, key, expected in CASES:
        result, stdout, stderr = _verify_bundle(read(capture / bundle), read(capture / key),
                                                digest(read(capture / artifact)), cosign)
        (output / (name + '.stdout')).write_bytes(stdout)
        (output / (name + '.stderr')).write_bytes(stderr)
        results.append({'case': name, 'expected_native_exit': expected, 'result': result,
                        'expectation_reproduced': result['exit_code'] == expected})
    report = {'probe_version': 'aau-artifact-verifier-probe/1.0',
              'capture_sha256': digest(read(capture / 'capture.json')), 'cases': results,
              'all_expected_outcomes_reproduced': all(row['expectation_reproduced'] for row in results),
              'boundary': 'Native signature/subject interoperability; not build-policy acceptance, signer identity or deployment approval.'}
    (output / 'verifier-check.json').write_text(json.dumps(report, indent=2) + '\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture', type=Path, required=True)
    parser.add_argument('--cosign', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    try:
        report = check(args.capture, args.cosign, args.out)
        print(json.dumps({'all_expected_outcomes_reproduced': report['all_expected_outcomes_reproduced'],
                          'cases': len(report['cases'])}))
        raise SystemExit(0 if report['all_expected_outcomes_reproduced'] else 1)
    except (OSError, ValueError) as error:
        parser.exit(2, f'Artifact verifier probe failed: {error}\n')
