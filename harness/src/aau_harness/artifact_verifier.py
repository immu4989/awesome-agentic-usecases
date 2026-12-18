"""Explicit, checksum-pinned Cosign execution for a local-public-key receiving profile.

This module does not implement cryptography, fetch trust material, authenticate a
person or organization, or interpret build-policy expectations. Only a reviewed
Cosign release can execute, from a private copy whose bytes match a built-in pin.
"""

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import selectors
import stat
import subprocess
import tempfile
import time

from .agent_bom import AgentBomError


VERSION = '3.1.7'
COMMIT = 'b885999ed48e497e2d8992e9bb89a3b69eedf687'
PROFILE = 'cosign-3.1.7-local-public-key/1.0'
PREDICATE_TYPE = 'https://slsa.dev/provenance/v1'
BINARIES = {
    ('Darwin', 'arm64'): ('cosign-darwin-arm64', 100_220_306,
                         'b631fe3891235e5359c0564b789b958862b36cb16ef476954caac7e57c150522', 'darwin/arm64'),
    ('Linux', 'x86_64'): ('cosign-linux-amd64', 147_611_357,
                         '51c91de4d1a42872db0067b48518175e8cb08f6c1d53c21bdc8cb1c552f53afe', 'linux/amd64'),
}
MAX_METADATA_BYTES = 2_000_000
MAX_NATIVE_OUTPUT_BYTES = 64_000
TIMEOUT_SECONDS = 30


def _fail(code):
    raise AgentBomError('artifact_verifier_' + code)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def platform_pin():
    pin = BINARIES.get((platform.system(), platform.machine()))
    if pin is None:
        _fail('unsupported_platform')
    return pin


def _run(command, directory, *, signing=False):
    """Bound both output streams during execution; inherit no ambient credentials."""
    environment = {'COSIGN_PASSWORD': ''} if signing else {}
    try:
        process = subprocess.Popen(command, cwd=directory, env=environment,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE)
    except OSError as error:
        raise AgentBomError('artifact_verifier_execution_unavailable') from error
    streams = {'stdout': bytearray(), 'stderr': bytearray()}
    deadline = time.monotonic() + TIMEOUT_SECONDS
    try:
        with selectors.DefaultSelector() as selector:
            for name in streams:
                stream = getattr(process, name)
                os.set_blocking(stream.fileno(), False)
                selector.register(stream, selectors.EVENT_READ, name)
            while selector.get_map():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    _fail('execution_timeout')
                for key, _ in selector.select(min(remaining, 0.2)):
                    chunk = os.read(key.fileobj.fileno(), 8192)
                    if not chunk:
                        selector.unregister(key.fileobj)
                        continue
                    streams[key.data].extend(chunk)
                    if len(streams[key.data]) > MAX_NATIVE_OUTPUT_BYTES:
                        _fail('native_output_exceeds_limit')
        try:
            code = process.wait(timeout=max(0.001, deadline - time.monotonic()))
        except subprocess.TimeoutExpired as error:
            raise AgentBomError('artifact_verifier_execution_timeout') from error
        if code not in (0, 1):
            _fail('unexpected_native_exit')
        return code, bytes(streams['stdout']), bytes(streams['stderr'])
    finally:
        if process.poll() is None:
            process.kill()
        process.wait()
        process.stdout.close()
        process.stderr.close()


@contextmanager
def prepared_cosign(cosign_path):
    """Copy, checksum, then execute a hardcoded release; never trust a receipt alone."""
    filename, size, checksum, native_platform = platform_pin()
    candidate = Path(cosign_path)
    if candidate.is_symlink():
        _fail('executable_must_be_regular')
    try:
        if not stat.S_ISREG(candidate.lstat().st_mode):
            _fail('executable_must_be_regular')
        descriptor = os.open(candidate, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
                             | getattr(os, 'O_NONBLOCK', 0))
    except OSError as error:
        raise AgentBomError('artifact_verifier_executable_unavailable') from error
    with os.fdopen(descriptor, 'rb') as source, tempfile.TemporaryDirectory(prefix='aau-cosign-') as work:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size != size:
            _fail('executable_size_or_type_mismatch')
        target = Path(work) / filename
        count, calculated = 0, hashlib.sha256()
        with target.open('xb') as destination:
            while chunk := source.read(1024 * 1024):
                count += len(chunk)
                if count > size:
                    _fail('executable_size_mismatch')
                calculated.update(chunk)
                destination.write(chunk)
        if count != size or calculated.hexdigest() != checksum:
            _fail('executable_sha256_mismatch')
        target.chmod(0o500)
        code, stdout, _ = _run([str(target), 'version', '--json'], work)
        try:
            version = json.loads(stdout)
        except (UnicodeError, ValueError) as error:
            raise AgentBomError('artifact_verifier_version_unreadable') from error
        if (code != 0 or not isinstance(version, dict) or version.get('gitVersion') != 'v' + VERSION
                or version.get('gitCommit') != COMMIT or version.get('platform') != native_platform):
            _fail('native_version_mismatch')
        yield target, Path(work), {
            'profile': PROFILE, 'version': VERSION, 'source_commit': COMMIT,
            'sha256': checksum, 'platform': native_platform,
        }


def _verify_bundle(bundle_raw, key_raw, artifact_digest, cosign_path):
    if (not isinstance(bundle_raw, bytes) or not 1 <= len(bundle_raw) <= MAX_METADATA_BYTES
            or not isinstance(key_raw, bytes) or not 1 <= len(key_raw) <= MAX_METADATA_BYTES
            or not isinstance(artifact_digest, str) or re.fullmatch('[0-9a-f]{64}', artifact_digest) is None):
        _fail('input_contract_invalid')
    with prepared_cosign(cosign_path) as (binary, work, identity):
        bundle, key = work / 'source.bundle.json', work / 'public-key.pem'
        bundle.write_bytes(bundle_raw)
        key.write_bytes(key_raw)
        command = [str(binary), 'verify-blob-attestation', '--bundle', str(bundle), '--key', str(key),
                   '--rekor-threshold=0', '--timestamp-threshold=0', '--check-claims=true',
                   '--type', PREDICATE_TYPE, '--digest', artifact_digest, '--digestAlg', 'sha256']
        code, stdout, stderr = _run(command, work)
        result = {
            'status': 'signature_and_subject_verified' if code == 0 else 'verification_not_established',
            'exit_code': code, 'verifier': identity,
            'checks': {
                'subject_digest': 'sha256:' + artifact_digest, 'predicate_type': PREDICATE_TYPE,
                'key_sha256': digest(key_raw), 'transparency_log': 'not_assessed',
                'signing_time': 'not_assessed', 'signer_identity': 'not_assessed',
            },
        }
        return result, stdout, stderr


def verify_bundle(bundle_raw: bytes, key_raw: bytes, artifact_digest: str, cosign_path: Path) -> dict:
    """Re-run native signature+subject verification against explicit local key bytes.

    Native exit one records that verification was not established. Missing or
    substituted tooling, timeouts and resource-limit failures raise AgentBomError.
    No stdout wording, key hint, supplier receipt or signature count proves trust.
    """
    return _verify_bundle(bundle_raw, key_raw, artifact_digest, cosign_path)[0]
