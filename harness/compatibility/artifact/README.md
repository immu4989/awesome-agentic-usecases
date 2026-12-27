# Native artifact signature and subject verification

This explicit optional workflow uses **Cosign 3.1.7**, source commit
`b885999ed48e497e2d8992e9bb89a3b69eedf687`, to verify retained Sigstore bundles
against a receiver-selected local public key and a SHA-256 computed from the
received artifact bytes. The Python harness does not implement cryptography or
install anything automatically. Only the exact built-in release binary pins can
execute; an executable path or preparation receipt alone is not trusted.

## Observed native results

The checked-in macOS arm64 capture contains unchanged native bundles, public keys,
synthetic artifact bytes, exact invocation records, raw stdout/stderr, byte hashes,
and the complete upstream Apache-2.0 license. The private keys were generated in a
new temporary directory and removed with that directory; none is published.

| Case | Native verification |
| --- | --- |
| Original artifact, bundle and receiver key | Established |
| Same release label, different artifact bytes | Not established |
| Original bytes, unrelated receiver key | Not established |
| Payload changed without re-signing | Not established |
| Signature bytes changed | Not established |
| Validly signed unexpected build parameter | Established; separate build expectations must still reject it |

Cosign's native `--predicate --type slsaprovenance1` output uses in-toto
**Statement/v0.1** with the SLSA provenance v1 predicate. These producer bytes are
retained unchanged, not rewritten to Statement/v1. The native bundle media type is
`application/vnd.dev.sigstore.bundle.v0.3+json`; its single DSSE signature has no
keyid. The public-key hint is not treated as trusted key identity.

## Prepare and replay

Only preparation downloads public release bytes. If the server returns HTTP 502, 503 or
504 before transfer, preparation retries the same URL at most twice (2 and 5 seconds,
respecting longer numeric `Retry-After` values up to 30 seconds). Longer or unrecognized
instructions stop the download. Transfer errors, size mismatches and checksum mismatches
never retry. Discard incomplete preparation directories; start again with a new one.

From the repository root:

```sh
artifact_work=$(mktemp -d)
python3 harness/compatibility/artifact/prepare.py --out "$artifact_work/producer"
# macOS arm64; use cosign-linux-amd64 on Linux x86_64.
artifact_cosign="$artifact_work/producer/cosign-darwin-arm64"
python3 harness/tools/check_artifact_verifier.py \
  --capture harness/tests/fixtures/artifact/native-cosign-3.1.7 \
  --cosign "$artifact_cosign" --out "$artifact_work/replay"
AAU_COSIGN="$artifact_cosign" PYTHONPATH=harness/src \
  python3 -m pytest harness/tests/test_artifact_verifier.py -q
```

Default tests without `AAU_COSIGN` check fixture integrity and defensive boundaries;
they explicitly skip actual native cryptographic verification. Native replay runs
the verifier again rather than trusting a stored success or stdout message.

To produce a fresh capture with new throwaway keys:

```sh
python3 harness/compatibility/artifact/capture.py \
  --prepared "$artifact_work/producer" --out "$artifact_work/fresh-capture"
```

Every output directory must be new. Fresh keys and ECDSA signatures differ, so this
is reproducible diagnostic behavior, not byte-reproducible signing or builds.
The Linux binary is pinned and supported but the checked-in observed run is macOS.

## Deliberate trust boundary

Verification fixes `--check-claims=true`, the SLSA v1 predicate, a local public-key
file, and a locally computed artifact digest. `--rekor-threshold=0` and
`--timestamp-threshold=0` select **key-only verification**, not public-log or trusted
time verification. The reviewed fixed-key code path skips TUF fetching. Signing
uses `--use-signing-config=false --tlog-upload=false`; no service or credential is
configured. Execution inherits no environment credentials, uses private copied
inputs, and bounds time and each output stream. This is not an OS-enforced network
air gap. `--offline` alone is not used as proof of no network access.

A valid signature and matching subject establish only the stated key-and-byte
relationship. They do not establish a real person's or organization's identity,
builder truthfulness, build isolation, a SLSA level, provenance completeness,
software security, inventory completeness, conformance, procurement acceptance,
or deployment approval. Build controls are an independent receiving check.
The binary download is checksum-pinned, not independently release-signature verified.

Primary references: [release and checksums](https://github.com/sigstore/cosign/releases/tag/v3.1.7),
[fixed-key/TUF branching](https://github.com/sigstore/cosign/blob/v3.1.7/cmd/cosign/cli/verify/common.go),
[native subject verification](https://github.com/sigstore/cosign/blob/v3.1.7/cmd/cosign/cli/verify/verify_blob_attestation.go),
[SLSA receiving expectations](https://slsa.dev/spec/v1.2/verifying-artifacts),
[in-toto digest binding](https://github.com/in-toto/attestation/blob/main/spec/v1/statement.md),
and [DSSE verification and unauthenticated key hints](https://github.com/secure-systems-lab/dsse/blob/master/protocol.md).
