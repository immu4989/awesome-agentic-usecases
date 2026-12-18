"""Produce and verify fixed synthetic attestations using only local throwaway keys."""

import argparse
import base64
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))
from aau_harness.artifact_verifier import (_run, _verify_bundle, digest, platform_pin,
                                         prepared_cosign)

ARTIFACT = b'AAU synthetic artifact receiving probe; not deployable software.\n'
OTHER_ARTIFACT = b'AAU different synthetic artifact with the same release label.\n'
PREDICATE = {
    'buildDefinition': {
        'buildType': 'https://aau.example.invalid/build-types/synthetic-copy/v1',
        'externalParameters': {'source': 'https://aau.example.invalid/synthetic/repo', 'ref': 'refs/tags/demo-1'},
        'resolvedDependencies': [],
    },
    'runDetails': {
        'builder': {'id': 'https://aau.example.invalid/builders/synthetic-offline'},
        'metadata': {'invocationId': 'urn:aau:synthetic:artifact-probe:1'},
    },
}
CASES = (
    ('valid', 'source.bundle.json', 'artifact.bin', 'public-key.pem', 0),
    ('same-label-other-artifact', 'source.bundle.json', 'other-artifact.bin', 'public-key.pem', 1),
    ('unknown-key', 'source.bundle.json', 'artifact.bin', 'unknown-key.pem', 1),
    ('tampered-payload', 'tampered-payload.bundle.json', 'artifact.bin', 'public-key.pem', 1),
    ('tampered-signature', 'tampered-signature.bundle.json', 'artifact.bin', 'public-key.pem', 1),
    ('signed-unexpected-controls', 'unexpected-controls.bundle.json', 'artifact.bin', 'public-key.pem', 0),
)


def rendered(value):
    return (json.dumps(value, indent=2) + '\n').encode()


def bounded(path, maximum=2_000_000):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > maximum:
        raise ValueError('missing, linked, or oversized input: ' + path.name)
    raw = path.read_bytes()
    if len(raw) > maximum:
        raise ValueError('input changed size: ' + path.name)
    return raw


def capture(prepared, output):
    if output.exists() or output.is_symlink():
        raise ValueError('capture output must be new')
    binary = prepared / platform_pin()[0]
    license_raw = bounded(prepared / 'LICENSE.cosign')
    if (len(license_raw) != 11_357
            or digest(license_raw) != 'c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4'):
        raise ValueError('upstream license pin mismatch')
    preparation_raw = bounded(prepared / 'preparation.json')
    output.mkdir(parents=True, exist_ok=False)
    (output / 'LICENSE.cosign').write_bytes(license_raw)
    (output / 'preparation.json').write_bytes(preparation_raw)
    (output / 'artifact.bin').write_bytes(ARTIFACT)
    (output / 'other-artifact.bin').write_bytes(OTHER_ARTIFACT)
    (output / 'predicate.json').write_bytes(rendered(PREDICATE))
    unexpected = json.loads(json.dumps(PREDICATE))
    unexpected['buildDefinition']['externalParameters']['unreviewedBuildFlag'] = True
    (output / 'unexpected-predicate.json').write_bytes(rendered(unexpected))
    generation = []
    # TemporaryDirectory removes only these newly generated synthetic private keys.
    with prepared_cosign(binary) as (native, work, identity):
        for name in ('synthetic', 'unknown'):
            prefix = work / name
            args = ['generate-key-pair', '--output-key-prefix', str(prefix)]
            code, stdout, stderr = _run([str(native), *args], work, signing=True)
            if code:
                raise ValueError('synthetic key generation failed')
            target = 'public-key.pem' if name == 'synthetic' else 'unknown-key.pem'
            (output / target).write_bytes(bounded(prefix.with_suffix('.pub')))
            (output / (name + '-keygen.stdout')).write_bytes(stdout)
            (output / (name + '-keygen.stderr')).write_bytes(stderr)
            generation.append({'operation': name + '-keygen', 'argv': args, 'exit_code': code})
        for predicate, bundle in (('predicate.json', 'source.bundle.json'),
                                  ('unexpected-predicate.json', 'unexpected-controls.bundle.json')):
            args = ['attest-blob', '--key', str(work / 'synthetic.key'),
                    '--predicate', str((output / predicate).resolve()), '--type', 'slsaprovenance1',
                    '--bundle', str((output / bundle).resolve()), '--use-signing-config=false',
                    '--tlog-upload=false', '--yes', str((output / 'artifact.bin').resolve())]
            code, stdout, stderr = _run([str(native), *args], work, signing=True)
            if code:
                raise ValueError('synthetic native signing failed: ' + stderr.decode(errors='replace'))
            (output / (bundle + '.stdout')).write_bytes(stdout)
            (output / (bundle + '.stderr')).write_bytes(stderr)
            generation.append({'operation': bundle, 'argv': args, 'exit_code': code})
    original = json.loads(bounded(output / 'source.bundle.json'))
    tampered = json.loads(json.dumps(original))
    payload = json.loads(base64.b64decode(tampered['dsseEnvelope']['payload'], validate=True))
    payload['predicate']['runDetails']['builder']['id'] += '/tampered'
    tampered['dsseEnvelope']['payload'] = base64.b64encode(rendered(payload)).decode()
    (output / 'tampered-payload.bundle.json').write_bytes(rendered(tampered))
    tampered = json.loads(json.dumps(original))
    signature = bytearray(base64.b64decode(tampered['dsseEnvelope']['signatures'][0]['sig'], validate=True))
    signature[-1] ^= 1
    tampered['dsseEnvelope']['signatures'][0]['sig'] = base64.b64encode(signature).decode()
    (output / 'tampered-signature.bundle.json').write_bytes(rendered(tampered))
    rows = []
    for name, bundle, artifact, key, expected in CASES:
        bundle_raw, artifact_raw, key_raw = (bounded(output / item) for item in (bundle, artifact, key))
        result, stdout, stderr = _verify_bundle(bundle_raw, key_raw, digest(artifact_raw), binary)
        if result['exit_code'] != expected:
            raise ValueError('native case did not reproduce expected outcome: ' + name)
        (output / (name + '.stdout')).write_bytes(stdout)
        (output / (name + '.stderr')).write_bytes(stderr)
        rows.append({'case': name, 'bundle': bundle, 'artifact': artifact, 'public_key': key,
                     'expected_native_exit': expected, 'result': result})
    files = {path.name: {'bytes': path.stat().st_size, 'sha256': digest(path.read_bytes())}
             for path in sorted(output.iterdir())}
    receipt = {
        'capture_version': 'aau-artifact-native-capture/1.0', 'verifier': identity,
        'generation': generation, 'cases': rows, 'files': files,
        'boundary': ('Synthetic local-key native interoperability only. No private key is retained. '
                     'No credentials are inherited and no signing, timestamp or transparency-log '
                     'service is configured. This is not an OS-enforced network air gap. '
                     'Positive signature verification is not build-policy acceptance, trusted signer '
                     'identity, public transparency, inventory completeness or deployment approval. '
                     'Fresh key generation and ECDSA signatures are not byte-reproducible.'),
    }
    (output / 'capture.json').write_bytes(rendered(receipt))
    print(json.dumps({'capture': str(output.resolve()), 'native_cases': len(rows),
                      'positive': 2, 'negative': 4, 'private_keys_retained': False}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepared', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    try:
        capture(args.prepared, args.out)
    except (OSError, ValueError) as error:
        parser.exit(2, f'Native artifact capture failed: {error}\n')
