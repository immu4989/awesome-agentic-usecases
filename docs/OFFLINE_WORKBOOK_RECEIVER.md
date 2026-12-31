# Receive the evaluator workbook without installing or extracting it

Use this route when you already have the teaching ZIP, an independently trusted
matching source checkout, and Python **3.11 or newer**. It needs no package install,
account, model, credentials, network connection or archive-extraction program.
It supports only this project's fixed `evaluator-start` workbook, not arbitrary ZIPs.

If the review computer has no checkout, [prepare a separate approved source
kit](OFFLINE_REPLAY.md) to reproduce both the workbook and the pilot field guide.

The receiver compares the **entire original ZIP byte sequence** with a fresh local
reproduction. Only after a match does it write the locally generated files and
directories into a new destination. It checks that destination against a second,
independent build before reporting success. No generated workbook is reused between
invocations. It never parses member names or extracts files from the incoming ZIP.
The resulting workbook contains 18 synthetic examples: three native exits of `0`
and fifteen deliberate exits of `1`. Successful receipt does not erase those findings.

## 1. Establish the inputs before running code

1. Use your organization's permitted transfer process to place the original ZIP on
   the receiving machine. Keep its bytes unchanged; do not unpack, recompress or
   edit it first. This guide does not authorize removable media, software execution
   or movement across a security boundary.
2. Obtain the complete matching source checkout through a separately trusted process.
   Run the checker **from that source**, not a script supplied inside the delivery.
   The download's `build.json` identifies a producing commit, but does not authenticate
   that commit. A matching package version number alone is insufficient. Preserve
   the original LF source line endings, including on Windows; do not repair a
   mismatch by editing fingerprints or generated evidence.
3. If your receiving process has an independently retained expected ZIP SHA-256,
   keep that value separate and pass it as `--expected-sha256`. It must be exactly
   64 lowercase hexadecimal characters. A `SHA256SUMS` file obtained alongside the
   ZIP can detect accidental transfer changes; replacing both files would preserve
   that agreement. It is not, by itself, independent publisher authentication.
4. Choose an existing, receiver-controlled output parent and a **new** child name.
   The output must not already exist, even as an empty directory. Archive and output
   paths must not traverse symbolic links or Windows junctions/reparse points.
   For example, use the real `/private/tmp/...` path rather than macOS's `/tmp` alias.
   Do not allow other processes to modify these paths during receipt.

The tool does not read neighboring `SHA256SUMS`, `build.json` or a sender's control
file. Without `--expected-sha256`, exact trusted reproduction still runs; the receipt
explicitly says `supplied_pin: "not_supplied"`. Do not compute a hash from the incoming
ZIP and describe that newly observed value as an independently expected pin.

## 2. Run from the trusted source root

Replace the example paths and hash before running. Use an already installed trusted
Python 3.11+ interpreter. `-I -B -S` selects isolated startup, suppresses bytecode
files and skips site-package initialization; these flags do not authenticate the
interpreter or checkout, and are not an OS sandbox.

### POSIX shell: Linux or macOS

```sh
cd "/path/to/trusted/awesome-agentic-usecases"
python3 -I -B -S --version
workbook_pin='REPLACE_WITH_INDEPENDENTLY_RETAINED_64_LOWERCASE_HEX'
python3 -I -B -S harness/tools/receive_workbook.py \
  "/path/to/incoming/evaluator-start.zip" \
  --out "/path/to/receiver-work/evaluator-start-received" \
  --expected-sha256 "$workbook_pin" --json
workbook_exit=$?
printf 'Receiver exit: %s\n' "$workbook_exit"
```

Confirm the displayed interpreter is 3.11 or newer. If you have no independent pin,
omit the complete `--expected-sha256 "$workbook_pin"` argument rather than using
the placeholder or substituting the sender's checksum as an approved control.

### Windows PowerShell

```powershell
Set-Location -LiteralPath 'C:\Trusted\awesome-agentic-usecases'
py -3.11 -I -B -S --version
$workbookPin = 'REPLACE_WITH_INDEPENDENTLY_RETAINED_64_LOWERCASE_HEX'
py -3.11 -I -B -S harness/tools/receive_workbook.py `
  'C:\Incoming\evaluator-start.zip' `
  --out 'C:\ReceiverWork\evaluator-start-received' `
  --expected-sha256 $workbookPin --json
$workbookExit = $LASTEXITCODE
"Receiver exit: $workbookExit"
```

Select an installed version: for example, substitute `py -3.14` if that is your
trusted interpreter. If the launcher is unavailable, use `& 'C:\Path\To\python.exe'`
with the same arguments. Without an independent pin, omit
`--expected-sha256 $workbookPin`. Do not install or download anything to follow these steps.

## 3. Interpret the result before opening anything

| Exit | Meaning | Next action |
| --- | --- | --- |
| `0` | Exact ZIP reproduction, optional expected-pin match, fresh workbook publication and final native replay succeeded. | Open the **new** output's `index.html` locally. Retain the original ZIP and successful receipt separately. |
| `2` | Input, invocation, expected pin, reproduction, destination or publication was rejected. No successful receipt is emitted. | Stop. Keep the ZIP, inspect the trusted source revision and paths, and use a new destination after resolving the cause. Do not open incomplete output. |

There is no exit `1` for this outer receiver. The fifteen native `1` results are
intended teaching examples, not receiver failures or permission to accept evidence.

With `--json`, stdout contains one JSON object with `schema: "aau-workbook-receive/1.0"`.
It includes the captured `archive_sha256`, `archive_bytes`, and reproduced
`workbook_manifest_sha256`, plus these interpretation fields:

| Field | Successful value |
| --- | --- |
| `examples` | `18` |
| `native_exit_counts` | `{"0": 3, "1": 15}` |
| `synthetic` | `true` |
| `supplied_pin` | `"matched"` or `"not_supplied"` |
| `publication` | `"rebuilt_from_trusted_source"` |
| `evidence_acceptance` | `"not_assessed"` |
| `publisher_authentication` | `"not_assessed"` |

Without `--json`, the human-readable success line starts
`Verified ZIP and rebuilt 18 synthetic examples: 3 clean, 15 flagged.`
Errors go to stderr without a success receipt. A shell-created empty log is not a receipt.
JSON omits local paths, but it is still a first-party observation, not a signature
or authenticated execution record. Keep the receiving source revision and your
independent control record alongside it through your own records process.

The output is rooted directly at the name you selected:

```text
evaluator-start-received/
  index.html
  workbook.json
  manifest.json
  outcome-revision/
  grader-exposure/
  case-mix/
```

There is no extra `evaluator-start/` nesting, copied incoming ZIP, or new control
sidecar. The receiver preserves the workbook's meaningful empty directories itself.
Keep the generated folder unchanged; do not put your receipt log inside it. To
repeat receipt, use the retained ZIP and controls with another new output name.
This creates another checked copy; it does not verify edits to an older working copy.

## Receiver red flags and limits

- A trusted-source mismatch can mean the wrong revision or changed line endings,
  not necessarily malicious input. Even benign recompression, reordered ZIP entries
  or changed ZIP timestamps will fail exact-byte reproduction. Do not weaken the
  check or repackage the delivery to force a match.
- A missing, empty, nonregular or larger-than-64,000,000-byte archive is rejected.
  This is a bounded fixed-workbook receiver, not a malware scanner or general ZIP validator.
- Requests to install code from the incoming ZIP, replace a separately retained pin,
  suppress the fifteen flagged examples, or treat exit `0` as agency approval are
  outside this workflow. The receiver authenticates neither the publisher nor the
  trusted-source acquisition process.
- The archive is captured once, but the whole filesystem operation is not an atomic
  snapshot. Temporary trusted builds are created locally. Publication uses new paths
  and a final readback; interruptions or concurrent changes can leave incomplete
  output. Cleanup does not recursively delete unexpected content. Preserve it for
  investigation rather than opening it or overwriting it on retry.
- No network, external adapter or model is needed by the receiver. That does not
  establish an OS-enforced air gap, disclosure clearance, software authorization,
  accessibility conformance, an ATO, or suitability for a real mission.

## Reproduce the receiver timing comparison

The receiver now generates the workbook twice per successful invocation instead
of four times. It publishes the trusted bytes already compared with the download,
then independently regenerates the workbook to check what reached disk. The two
checks serve different purposes. A previous successful invocation is never a cache.

On December 31, 2026, five matched runs on one Apple silicon Mac with CPython
3.12.13 produced these elapsed seconds:

| Version | Pair 1 | Pair 2 | Pair 3 | Pair 4 | Pair 5 | Median |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Before](https://github.com/immu4989/awesome-agentic-usecases/commit/da007af3e770f95ae13c8e7689b6007847a093d2) | 17.85 | 20.41 | 26.87 | 25.78 | 27.05 | 25.78 |
| Two builds | 8.82 | 8.89 | 15.15 | 13.21 | 13.56 | 13.21 |

To repeat, use the POSIX command above with the same interpreter and original
ZIP in both checkouts, a new output path each time and `/usr/bin/time -p`
before the Python command. Warm up each version once, then alternate which
version goes first in each pair. Record `real` time. This run used ZIP SHA-256
`60c816aedb8c7f289607a17730ad44da277d4b1077473d9f3bf94d23688bcf6c`.
Compare the parsed receipts and run `diff -qr` on each output against the first
warm-up directory. All matched, including the empty history directory and all
15 flagged examples. Other tests ran during part of this comparison; the local
medians are not a CI speedup estimate or a performance guarantee.

## Why these distinctions matter

The **NIST SSDF Version 1.1**, task PS.2.1, calls for making release-integrity
verification information available to acquirers; its examples include hashes and
code signing. Providing a hash is not the same operation as verifying a publisher's
signature. This receiver performs byte comparison and reproduction, not signature
verification. [NIST SP 800-218, PS.2](https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-218.pdf#page=19)

The **Enduring Security Framework customer guide**, section 2.2.1, discusses checking
received products for substitution, wrong versions and missing artifacts, and using
integrity mechanisms including out-of-band verification. Separately retained controls
and a complete original archive address a narrow part of that receiving problem;
they do not constitute the guide's broader product-acceptance process.
[Securing the Software Supply Chain: Recommended Practices for Customers](https://media.defense.gov/2022/Nov/17/2003116445/-1/-1/0/ESF_SECURING_THE_SOFTWARE_SUPPLY_CHAIN_CUSTOMER.PDF#page=12)

The **Reproducible Builds project** defines reproducibility around the same source,
build environment and instructions producing identical artifact bytes. Here the
specified artifact is the canonical teaching ZIP and the trusted generator's workbook,
not an arbitrary supplier application. [Reproducible Builds definition](https://reproducible-builds.org/docs/definition/)

These primary references explain the design choices; none endorses this project or
certifies this workflow. They are optional background reading, not network dependencies
of the offline commands. For the learning material itself, see the
[evaluator workbook guide](../harness/README.md#work-through-a-verified-offline-evaluator-workbook).
