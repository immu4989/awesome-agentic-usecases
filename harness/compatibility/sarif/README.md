# Native SARIF fixture provenance

The two files in [the fixture directory](../../tests/fixtures/sarif/ruff-0.16.0/) are unmodified
stdout from the installed Ruff 0.16.0 formatter, invoked on fixed synthetic stdin. The captured
manifest records each original input, argument list, exit code and output SHA-256. The full
installed producer license is retained in `LICENSE.ruff`, including its third-party notices.

The finding example uses `print(missing_name)`; the empty example uses `print(1)`. No user source,
repository scan, credentials or model calls are involved. The fixed `/synthetic/aau-sarif/example.py`
filename avoids embedding maintainer paths. Ruff performs static analysis; the input is not executed.
This is a format-interoperability exercise, not vulnerability detection or independent reproduction.

From an independently reviewed installation of exactly Ruff 0.16.0:

```bash
python harness/compatibility/sarif/capture_ruff.py \
  --ruff /path/to/trusted/ruff \
  --license /path/to/installed/ruff-0.16.0.dist-info/licenses/LICENSE \
  --out /tmp/new-sarif-capture
```

The script refuses other producer versions and existing output directories. Review any differences
before updating fixtures. Neither these fixtures nor the script establishes a verified tool supply
chain, all-platform byte identity, a complete SARIF schema implementation or genuine supplier execution.
The runtime reviewer never calls this script or Ruff; normal tests consume only pinned saved bytes.

Observed behavior: both exports declare SARIF 2.1.0 and Ruff 0.16.0; neither supplies `invocations`.
The finding export has a driver F821 descriptor and one result with no explicit `kind`; the empty
export has no results. The reviewer preserves the missing execution evidence rather than manufacturing
success from either a zero result count or the recorded producer process exit code.

Primary references: [Ruff's configuration documentation](https://docs.astral.sh/ruff/configuration/)
documents its SARIF output option; [OASIS SARIF](https://docs.oasis-open.org/sarif/sarif/v2.1.0/sarif-v2.1.0.html)
defines the data format. Fixture and synthetic mutation tests complement, not replace, independent
producer coverage, schema validation, detection-method validation and real receiver evaluation.
