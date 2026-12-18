"""Captured evidence integrity plus opt-in actual pinned-native verification."""

import base64
import json
import os
from pathlib import Path
import sys

import pytest

from aau_harness.agent_bom import AgentBomError
from aau_harness.artifact_verifier import (_run, digest, prepared_cosign, verify_bundle)

FIXTURE = Path(__file__).parent / 'fixtures/artifact/native-cosign-3.1.7'


def test_capture_inventory_and_recorded_negative_results():
    """Integrity of observed evidence is not a new signature-verification result."""
    receipt = json.loads((FIXTURE / 'capture.json').read_bytes())
    assert {p.name for p in FIXTURE.iterdir()} == set(receipt['files']) | {'capture.json'}
    for name, row in receipt['files'].items():
        raw = (FIXTURE / name).read_bytes()
        assert row == {'bytes': len(raw), 'sha256': digest(raw)}
        assert not name.endswith('.key')
        assert b'PRIVATE KEY' not in raw
    assert {row['case']: row['result']['exit_code'] for row in receipt['cases']} == {
        'valid': 0, 'same-label-other-artifact': 1, 'unknown-key': 1,
        'tampered-payload': 1, 'tampered-signature': 1, 'signed-unexpected-controls': 0,
    }


def test_unchanged_native_bundle_contract():
    bundle = json.loads((FIXTURE / 'source.bundle.json').read_bytes())
    assert set(bundle) == {'mediaType', 'verificationMaterial', 'dsseEnvelope'}
    assert bundle['mediaType'] == 'application/vnd.dev.sigstore.bundle.v0.3+json'
    assert set(bundle['verificationMaterial']) == {'publicKey'}
    envelope = bundle['dsseEnvelope']
    assert envelope['payloadType'] == 'application/vnd.in-toto+json'
    assert len(envelope['signatures']) == 1
    statement = json.loads(base64.b64decode(envelope['payload'], validate=True))
    assert statement['_type'] == 'https://in-toto.io/Statement/v0.1'
    assert statement['predicateType'] == 'https://slsa.dev/provenance/v1'
    assert statement['subject'][0]['digest']['sha256'] == digest((FIXTURE / 'artifact.bin').read_bytes())


def test_executable_stub_cannot_establish_verification(tmp_path):
    stub = tmp_path / 'cosign'
    stub.write_bytes(b'#!/bin/sh\nexit 0\n')
    stub.chmod(0o700)
    with pytest.raises(AgentBomError, match='size_or_type_mismatch'):
        with prepared_cosign(stub):
            pytest.fail('unreviewed executable was accepted')


def test_linked_executable_is_rejected(tmp_path):
    stub = tmp_path / 'cosign'
    stub.symlink_to(sys.executable)
    with pytest.raises(AgentBomError, match='must_be_regular'):
        with prepared_cosign(stub):
            pytest.fail('linked executable was accepted')


def test_fifo_executable_is_rejected_before_open_can_block(tmp_path):
    fifo = tmp_path / 'cosign'
    os.mkfifo(fifo)
    with pytest.raises(AgentBomError, match='must_be_regular'):
        with prepared_cosign(fifo):
            pytest.fail('FIFO executable was accepted')


@pytest.mark.parametrize('bundle,key,pin', [(b'', b'key', '0' * 64), (b'bundle', b'', '0' * 64),
                                         (b'bundle', b'key', 'A' * 64),
                                         (b'x' * 2_000_001, b'key', '0' * 64)])
def test_invalid_input_rejected_before_tool_execution(bundle, key, pin):
    with pytest.raises(AgentBomError, match='input_contract_invalid'):
        verify_bundle(bundle, key, pin, Path('/nonexistent'))


def test_internal_runner_has_no_ambient_credentials(tmp_path, monkeypatch):
    monkeypatch.setenv('AAU_SYNTHETIC_SECRET_SENTINEL', 'must-not-be-inherited')
    code, stdout, _ = _run([sys.executable, '-c', 'import os; print(dict(os.environ))'], tmp_path)
    assert code == 0 and b'AAU_SYNTHETIC_SECRET_SENTINEL' not in stdout


def test_internal_runner_bounds_output(tmp_path):
    with pytest.raises(AgentBomError, match='native_output_exceeds_limit'):
        _run([sys.executable, '-c', 'import sys; sys.stdout.write("x" * 100000)'], tmp_path)


@pytest.mark.parametrize('bundle,artifact,key,expected', [
    ('source.bundle.json', 'artifact.bin', 'public-key.pem', 0),
    ('source.bundle.json', 'other-artifact.bin', 'public-key.pem', 1),
    ('source.bundle.json', 'artifact.bin', 'unknown-key.pem', 1),
    ('tampered-payload.bundle.json', 'artifact.bin', 'public-key.pem', 1),
    ('tampered-signature.bundle.json', 'artifact.bin', 'public-key.pem', 1),
    ('unexpected-controls.bundle.json', 'artifact.bin', 'public-key.pem', 0),
])
def test_actual_pinned_native_verifier(bundle, artifact, key, expected):
    native = os.environ.get('AAU_COSIGN')
    if not native:
        pytest.skip('set AAU_COSIGN to the explicit prepared pinned binary for actual native verification')
    result = verify_bundle((FIXTURE / bundle).read_bytes(), (FIXTURE / key).read_bytes(),
                           digest((FIXTURE / artifact).read_bytes()), Path(native))
    assert result['exit_code'] == expected
    assert result['status'] == ('signature_and_subject_verified' if expected == 0 else 'verification_not_established')
    assert result['checks']['signer_identity'] == 'not_assessed'
    assert result['checks']['transparency_log'] == 'not_assessed'
    assert result['checks']['signing_time'] == 'not_assessed'
