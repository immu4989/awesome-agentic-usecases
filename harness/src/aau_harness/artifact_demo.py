"""Installed public synthetic Cosign captures; no private signing key or runtime signing."""

import base64
import json
from pathlib import Path

from .agent_bom import digest, rendered
from .artifact_review import PROFILE, create_pack, verify_pack


# Exact public capture bytes from native-cosign-3.1.7. These invalid-domain
# declarations teach mechanics and do not identify an actual supplier/builder.
ARTIFACT = b'AAU synthetic artifact receiving probe; not deployable software.\n'
PUBLIC_KEY = (
    b'-----BEGIN PUBLIC KEY-----\n'
    b'MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAE9IZzkeed22knHDGvuQRcjBZyhisY\n'
    b'C5kN3XnN3iMW2E192wIGSZ6vUdnY4YIFR2r7fNBpF2ZZ9phjgGyJHPEZ/A==\n'
    b'-----END PUBLIC KEY-----\n'
)
OTHER_PUBLIC_KEY = (
    b'-----BEGIN PUBLIC KEY-----\n'
    b'MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAE1wreZAUCWG7Ex+GHt3AMle0yMpb7\n'
    b'5Xb1WKYlLyrGd0BmT6bIvDCiWxk99iaNtf/RwPT0Y3m8m12FcgX1AlVyew==\n'
    b'-----END PUBLIC KEY-----\n'
)
BUNDLE = b'{"mediaType":"application/vnd.dev.sigstore.bundle.v0.3+json","verificationMaterial":{"publicKey":{"hint":"oZkJxRHB2MraV67leS6P/tDqsDFfD5IPTLBtZCGlyqI="}},"dsseEnvelope":{"payload":"eyJfdHlwZSI6Imh0dHBzOi8vaW4tdG90by5pby9TdGF0ZW1lbnQvdjAuMSIsInN1YmplY3QiOlt7Im5hbWUiOiJhcnRpZmFjdC5iaW4iLCJkaWdlc3QiOnsic2hhMjU2IjoiZWYyMDVkODE4ZWJkZjBhYWJjYzgwYmQ5YTIxZWRkNzIxMDJmNjgwOWEzMzg5Yjg5Zjg2YzJlYTc0NDY0Yjc2NyJ9fV0sInByZWRpY2F0ZVR5cGUiOiJodHRwczovL3Nsc2EuZGV2L3Byb3ZlbmFuY2UvdjEiLCJwcmVkaWNhdGUiOnsiYnVpbGREZWZpbml0aW9uIjp7ImJ1aWxkVHlwZSI6Imh0dHBzOi8vYWF1LmV4YW1wbGUuaW52YWxpZC9idWlsZC10eXBlcy9zeW50aGV0aWMtY29weS92MSIsImV4dGVybmFsUGFyYW1ldGVycyI6eyJyZWYiOiJyZWZzL3RhZ3MvZGVtby0xIiwic291cmNlIjoiaHR0cHM6Ly9hYXUuZXhhbXBsZS5pbnZhbGlkL3N5bnRoZXRpYy9yZXBvIn19LCJydW5EZXRhaWxzIjp7ImJ1aWxkZXIiOnsiaWQiOiJodHRwczovL2FhdS5leGFtcGxlLmludmFsaWQvYnVpbGRlcnMvc3ludGhldGljLW9mZmxpbmUifSwibWV0YWRhdGEiOnsiaW52b2NhdGlvbklkIjoidXJuOmFhdTpzeW50aGV0aWM6YXJ0aWZhY3QtcHJvYmU6MSJ9fX19","payloadType":"application/vnd.in-toto+json","signatures":[{"sig":"MEQCIGHpky6iefFY7Cum/igDIeW0Zv+jVqtxGH4eB5mQQpoJAiBUN6uug1+do7NCK+PHywf26QJaaUHiVKQszPttkx56tw=="}]}}'
UNEXPECTED_BUNDLE = b'{"mediaType":"application/vnd.dev.sigstore.bundle.v0.3+json","verificationMaterial":{"publicKey":{"hint":"oZkJxRHB2MraV67leS6P/tDqsDFfD5IPTLBtZCGlyqI="}},"dsseEnvelope":{"payload":"eyJfdHlwZSI6Imh0dHBzOi8vaW4tdG90by5pby9TdGF0ZW1lbnQvdjAuMSIsInN1YmplY3QiOlt7Im5hbWUiOiJhcnRpZmFjdC5iaW4iLCJkaWdlc3QiOnsic2hhMjU2IjoiZWYyMDVkODE4ZWJkZjBhYWJjYzgwYmQ5YTIxZWRkNzIxMDJmNjgwOWEzMzg5Yjg5Zjg2YzJlYTc0NDY0Yjc2NyJ9fV0sInByZWRpY2F0ZVR5cGUiOiJodHRwczovL3Nsc2EuZGV2L3Byb3ZlbmFuY2UvdjEiLCJwcmVkaWNhdGUiOnsiYnVpbGREZWZpbml0aW9uIjp7ImJ1aWxkVHlwZSI6Imh0dHBzOi8vYWF1LmV4YW1wbGUuaW52YWxpZC9idWlsZC10eXBlcy9zeW50aGV0aWMtY29weS92MSIsImV4dGVybmFsUGFyYW1ldGVycyI6eyJyZWYiOiJyZWZzL3RhZ3MvZGVtby0xIiwic291cmNlIjoiaHR0cHM6Ly9hYXUuZXhhbXBsZS5pbnZhbGlkL3N5bnRoZXRpYy9yZXBvIiwidW5yZXZpZXdlZEJ1aWxkRmxhZyI6dHJ1ZX19LCJydW5EZXRhaWxzIjp7ImJ1aWxkZXIiOnsiaWQiOiJodHRwczovL2FhdS5leGFtcGxlLmludmFsaWQvYnVpbGRlcnMvc3ludGhldGljLW9mZmxpbmUifSwibWV0YWRhdGEiOnsiaW52b2NhdGlvbklkIjoidXJuOmFhdTpzeW50aGV0aWM6YXJ0aWZhY3QtcHJvYmU6MSJ9fX19","payloadType":"application/vnd.in-toto+json","signatures":[{"sig":"MEYCIQDSmS7nuCvzZE+M5e114W2OHG7kqPzEZ24fmMDIHvg2wQIhANZ/+D48iN7MLa6QoRfftiCbFCBMeOSgyeeAF0oLlWuO"}]}}'
VARIANTS = ('signed-matched', 'artifact-substitution', 'key-substitution', 'payload-tamper',
            'signature-tamper', 'signed-unexpected-parameters', 'receiver-builder-mismatch')


def demo_inputs(variant='signed-matched'):
    if variant not in VARIANTS:
        raise ValueError('artifact_demo_variant_invalid')
    plan = {'plan_version': 'aau-artifact-review-plan/1.0', 'profile': PROFILE,
            'artifact_sha256': digest(ARTIFACT), 'public_key_sha256': digest(PUBLIC_KEY),
            'expected_builder_id': 'https://aau.example.invalid/builders/synthetic-offline',
            'expected_build_type': 'https://aau.example.invalid/build-types/synthetic-copy/v1',
            'expected_external_parameters': {'source': 'https://aau.example.invalid/synthetic/repo',
                                             'ref': 'refs/tags/demo-1'}}
    bundle, artifact, key = BUNDLE, ARTIFACT, PUBLIC_KEY
    if variant == 'artifact-substitution':
        artifact = b'AAU synthetic different artifact with the same filename.\n'
    elif variant == 'key-substitution':
        key = OTHER_PUBLIC_KEY
    elif variant == 'receiver-builder-mismatch':
        plan['expected_builder_id'] = 'https://aau.example.invalid/builders/receiver-requested-other-builder'
    elif variant == 'signed-unexpected-parameters':
        bundle = UNEXPECTED_BUNDLE
    elif variant == 'payload-tamper':
        document = json.loads(BUNDLE)
        payload = json.loads(base64.b64decode(document['dsseEnvelope']['payload']))
        payload['predicate']['runDetails']['builder']['id'] = 'https://aau.example.invalid/builders/tampered'
        document['dsseEnvelope']['payload'] = base64.b64encode(rendered(payload)).decode('ascii')
        bundle = rendered(document)
    elif variant == 'signature-tamper':
        document = json.loads(BUNDLE)
        signature = bytearray(base64.b64decode(document['dsseEnvelope']['signatures'][0]['sig']))
        signature[-1] ^= 1
        document['dsseEnvelope']['signatures'][0]['sig'] = base64.b64encode(signature).decode('ascii')
        bundle = rendered(document)
    return plan, bundle, artifact, key


def create_demo(directory, *, cosign_path):
    directory = Path(directory)
    if directory.exists() or directory.is_symlink():
        raise ValueError('artifact_demo_output_exists')
    directory.mkdir(parents=True, exist_ok=False)
    entries = []
    for variant in VARIANTS:
        plan, bundle, artifact, key = demo_inputs(variant)
        raw, pin = rendered(plan), digest(rendered(plan))
        report = create_pack(raw, bundle, artifact, key, directory / variant,
                             plan_sha256=pin, cosign_path=cosign_path)
        if report['exit_code'] != int(variant != 'signed-matched'):
            raise ValueError('artifact_demo_expected_result_not_observed')
        if verify_pack(directory / variant, plan_sha256=pin, cosign_path=cosign_path) != report:
            raise ValueError('artifact_demo_replay_mismatch')
        entries.append((variant, pin, report['exit_code'], report['native_verification']['status']))
    lines = ['# Offline signed-artifact receiving walkthrough', '',
             'These are public synthetic signatures captured with pinned Cosign 3.1.7, not supplier evidence.',
             'No private key is packaged, generated or used by this walkthrough. Nothing is installed or downloaded.',
             'The captured signing key does not identify a real supplier, builder or agency.',
             'Each packet retains the exact artifact, public key, signed bundle and decoded statement bytes.',
             'Every verification below reruns the prepared native verifier; a manifest alone is insufficient.', '',
             'Only signed-matched meets all receiving checks. Signed-unexpected-parameters and',
             'receiver-builder-mismatch have valid native signatures but fail separate receiving requirements.',
             'Artifact/key substitution and payload/signature tampering do not establish native verification.',
             'Security, author identity, truthful provenance, SLSA level, compliance and approval remain not assessed.', '',
             'Run from this directory, replacing PREPARED_BINARY with your approved supported executable.',
             'Demo plan hashes teach mechanics only; never use them as production receiving approval.', '']
    for variant, pin, code, native in entries:
        lines += [f'## {variant}', '', f'Expected review exit: {code}; native result: {native}.', '',
                  f'aau artifact-review verify {variant} --cosign PREPARED_BINARY --plan-sha256 {pin}', '']
    with (directory / 'README.md').open('x', encoding='utf-8') as stream:
        stream.write('\n'.join(lines))
    return entries
