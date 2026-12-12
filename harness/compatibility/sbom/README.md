# Native SBOM receiving interoperability

Can a receiver reproduce the gaps in an **unchanged producer-generated inventory**?
This optional check runs pinned Syft against three tiny synthetic lockfiles, then
replays its CycloneDX 1.7 bytes against independently stated receiving expectations.
It does not scan this repository, the host, a home directory, containers, or installed
packages. It never installs the synthetic packages or runs package scripts.

The existing Agent Capability BOM exporter is a scope-limited projection. These
fixtures exercise a separate native producer path; they do not turn that projection
into a full software inventory.

## Observed result, not a completeness score

The checked-in macOS arm64 capture found the expected packages in all three cases.
The five receiving checks reproduced the expected diagnostics, including two changed
receiving expectations. Every native document still requires review under this
particular receiving plan:

| Synthetic input | Native package inventory | Native dependency evidence |
| --- | --- | --- |
| Declared leaf | Application package only | No `dependencies` property, despite the input declaring no dependencies |
| Two packages | Application and leaf | Application → leaf; no explicit leaf node |
| Three-package chain | Application, middle, leaf | Application → middle → leaf; no explicit leaf node |

All three native documents omit lifecycle evidence. Their declared root describes
the scanned directory (`aau-synthetic-sbom`, version `1.0.0`), not an authenticated
release artifact. The receiver expects `pre-build` evidence and explicit direct
dependency lists. It reports the missing evidence without inventing lifecycle
metadata, treating absence as an explicit leaf, flattening transitive dependencies,
or modifying the producer's bytes. Wrong root version and missing required package
controls must also produce their specific findings; an unrelated error is not enough.

The captured inventories and companion Syft JSON retain native UUIDs, timestamps,
temporary paths, relationships, configuration, and tool identity. Their byte digests
are recorded. Fresh producer runs can differ: this is reproducible **diagnostic
behavior**, not a claim of byte-reproducible Syft output or reproducible binary builds.

## Replay the captured evidence without a native tool

From the repository root:

```sh
sbom_work=$(mktemp -d)
PYTHONPATH=harness/src python3 harness/tools/check_sbom_receiver.py \
  --capture harness/tests/fixtures/sbom/native-syft-1.57.2 \
  --as-of 2026-12-12T23:59:59Z \
  --out "$sbom_work/review"
python3 -m pytest harness/tests/test_sbom_interoperability.py -q
```

The as-of timestamp is an explicit receiving control, not inferred from delivered
metadata. Each report packet retains the exact plan, original CycloneDX bytes, HTML,
JSON report, and hashes. Its replay recomputes those outputs using the plan pin.
`receiver-check.json` records the required findings and full reports. A successful
probe means all five **expected review-needed results** were reproduced, not that
five inventories passed an acquisition or security gate.

## Optional fresh producer run

Only the preparation step downloads anything. The same commands support macOS arm64
and Linux x86_64; the checked-in evidence records macOS arm64, not an observed Linux
run. No global installation or additional Python dependency is required.

```sh
sbom_work=$(mktemp -d)
python3 harness/compatibility/sbom/prepare.py --out "$sbom_work/producer"
python3 harness/compatibility/sbom/capture.py \
  --prepared "$sbom_work/producer" --out "$sbom_work/capture"
PYTHONPATH=harness/src python3 harness/tools/check_sbom_receiver.py \
  --capture "$sbom_work/capture" \
  --as-of "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
  --out "$sbom_work/review"
```

Every output target must be new. The producer archive is size/hash checked before
bounded regular-file extraction. Before execution, capture checks the executable and
license against the pinned archive, checks the version/source commit, and copies only
the three hash-pinned input lockfiles into new directories. It does not accept an
arbitrary scan target. Retain the prepared archive to repeat the producer check.

The exact producer invocation is recorded for each case. Its essential controls are:

```text
syft scan dir:<copied-synthetic-directory>
  --config <copied-reviewed-syft.yaml>
  --override-default-catalogers javascript-lock-cataloger
  --select-catalogers=-file
  --base-path <same-copied-synthetic-directory>
  --parallelism 1
  --source-name aau-synthetic-sbom --source-version 1.0.0
  -o cyclonedx-json@1.7 -o syft-json=<new-native-diagnostic-file>
```

The explicit config disables update checks, enrichment, filesystem caching, archive
search, and remote JavaScript licenses. The child receives only `PATH`, `LANG`, and a
temporary `TMPDIR`: no inherited credentials, `SYFT_*` overrides, or replacement
`HOME`. The native diagnostic must report exactly the JavaScript lockfile cataloger,
remote licenses disabled, archive search disabled, and file selection disabled.
This is application-level configuration, **not an OS-enforced network air gap**.

## Provenance and boundaries

Pinned upstream producer: [Syft v1.57.2](https://github.com/anchore/syft/releases/tag/v1.57.2),
source commit `1a72047fd46c72e0a12ee77e24b23d2316753d08`.
The official release API digest and
[release checksums](https://github.com/anchore/syft/releases/download/v1.57.2/syft_1.57.2_checksums.txt)
agreed when reviewed:

| Archive | Bytes | SHA-256 |
| --- | ---: | --- |
| `syft_1.57.2_darwin_arm64.tar.gz` | 28,288,967 | `38afbcc03a9d9afac2d7572432fd2c435e051e03930582ea90f4710ffb515224` |
| `syft_1.57.2_linux_amd64.tar.gz` | 31,486,443 | `ad92bd3ec1b94a3df01d4d0aec199afa9c42b72e86da436ff5f837914d32706b` |

The full upstream Apache-2.0 license is retained as `SYFT-LICENSE` in each capture,
including the [checked-in evidence](../../tests/fixtures/sbom/native-syft-1.57.2/).
Preparation records its digest and the executable digest. The checksum comparison
does not independently verify a release signature or establish publisher authority.
The lockfile inputs are synthetic test data, not downloaded dependencies.

Primary implementation references:

- [Pinned CycloneDX version support](https://github.com/anchore/syft/blob/1a72047fd46c72e0a12ee77e24b23d2316753d08/syft/format/internal/cyclonedxutil/versions.go).
- [Pinned lockfile parser](https://github.com/anchore/syft/blob/1a72047fd46c72e0a12ee77e24b23d2316753d08/syft/pkg/cataloger/javascript/parse_package_lock.go).
- [Pinned dependency conversion](https://github.com/anchore/syft/blob/1a72047fd46c72e0a12ee77e24b23d2316753d08/syft/format/common/cyclonedxhelpers/to_format_model.go).
- [Pinned cache controls](https://github.com/anchore/syft/blob/1a72047fd46c72e0a12ee77e24b23d2316753d08/cmd/syft/internal/options/cache.go).
- [Explicit configuration precedence](https://oss.anchore.com/docs/reference/configuration/) and [cataloger selection](https://oss.anchore.com/docs/guides/sbom/catalogers/).

This probe checks declared CycloneDX format/version and fixed inventory expectations;
**it does not run a full CycloneDX schema validator**. The receiver is a bounded
receiving profile, not a standards conformance validator. Security, software identity,
inventory completeness, signature validation, and minimum-elements conformance remain
`not_assessed`. No vulnerability findings are suppressed, no supplier claims are
authenticated, and no government adoption or deployment approval is implied.
