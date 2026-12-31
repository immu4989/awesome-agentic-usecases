# aau-harness

Reproducible evaluation of tool-using LLM agents: seeded worlds, exact scoring, measured
cost, repeated runs with confidence intervals, and provenance on every result.

This is the library behind [awesome-agentic-usecases](https://github.com/immu4989/awesome-agentic-usecases).
It is usable on its own — you supply a domain (scenarios, tools, a gold rule, a prompt) and
the harness supplies everything around it.

---

## Install

For evaluation in your own project:

```bash
python -m pip install aau-harness
```

For repository development:

```bash
python -m pip install -e harness
python -m pip install -e 'harness[dev]'  # pytest, ruff and the pinned optional YAML parser
```

Use an approved, maintained **Python 3.11 or newer** interpreter for new evaluations.
Package metadata retains a Python 3.10 compatibility floor (`tomli` supplies its missing TOML
parser), but Python 3.10 reached upstream end-of-life on October 1, 2026. That legacy package
floor is not a security-maintenance promise. The core uses only the standard library on 3.11+.
The native Anthropic backend imports the separately installed `anthropic` SDK; there is no
`anthropic` package extra in this checkout. Other provider backends use `urllib`.
Source: [Python's version lifecycle](https://devguide.python.org/versions/), checked December 1, 2026.

The public PyPI release and the current checkout are distinct. New evidence workflows documented
below require the reviewed current checkout or its locally built wheel; no new public package
release is implied by these instructions. Provider calls require separate configuration and may
incur costs; the synthetic offline workflows do not require model credentials.

Verify the install:

```bash
aau --help
# From a repository clone:
pytest harness/tests -q
```

## Runtime compatibility checks

The [CI workflow](../.github/workflows/ci.yml) now requests a separate **installed-package**
matrix, rather than assuming that a passing Linux/Python 3.12 development environment proves
portability. The existing core and optional-parser probes are reused, not replaced by a lighter
import-only check:

| Runner label | Python versions requested | Scope |
| --- | --- | --- |
| `ubuntu-24.04` | 3.11, 3.13, 3.14, 3.15 | Audited wheel, core workflows, offline kit, optional native intake and claim/test associations |
| `windows-2025` | 3.12 | Same installed probes, including console entry points |
| `macos-15` | 3.12 | Same installed probes |
| Existing `ubuntu-latest` job | 3.12 | Full shared tests, lab checks, offline kit, native producer probes and browser checks |

These are requested CI configurations, not a promise that every run passes. Consult the actual
commit's **Installed package** jobs and final conclusions in [GitHub Actions](https://github.com/immu4989/awesome-agentic-usecases/actions/workflows/ci.yml).
Each job records its actual interpreter, OS and architecture. `fail-fast: false` preserves other
platform outcomes when one fails, and at most two new matrix jobs run concurrently.
Explicit runner labels avoid automatic major-OS migration, but images and interpreter patch versions
still change; they are not immutable machine images.

The first Python 3.15 cell exposed an obsolete `build==1.3.0` argument-parser workaround before
any wheel could be built. This matrix now pins `build==1.6.1`; the
[upstream changelog](https://build.pypa.io/en/stable/changelog.html) records removal of the old
Python 3.14 beta workaround and later Windows fixes. The platform job must still pass; changing
a tool pin is not by itself evidence of compatibility. The older Linux/Python 3.12 job is separate.

Each cell builds and audits source/wheel contents, then installs the trusted wheel with `--no-index
--no-deps` into a fresh environment outside the checkout. Real CLI workflows check expected successful,
diagnostic and rejected-input exits, original-source replay, wrong pins, overwrite refusal and
tampering. Each cell also exercises the complete nine-file offline kit, hash-locked installation,
and installed-source receipt comparison. The optional PyYAML wheel is prepared separately with its existing approved hash lock;
a second fresh environment proves absence refusal before installation and checks eight native-intake
and eight explicit claim/test association examples afterward. No parser is bundled into the core.

Run the same probes locally on an approved Python 3.11+ environment after building and auditing
the current wheel; see the [offline kit's source/wheel audit](#prepare-an-offline-installation-kit)
and [optional installation recipe](#review-native-openacr-vendor-claims-without-assuming-conformance):

```bash
python harness/tools/smoke_installed_wheel.py /approved/local/aau_harness-VERSION-py3-none-any.whl
python harness/tools/smoke_openacr_wheel.py /approved/local/aau_harness-VERSION-py3-none-any.whl /approved/local/pyyaml-MATCHING_PLATFORM.whl
```

Replace example paths with reviewed local artifacts. On Windows, the probes select `Scripts/python.exe`
and the actual `aau.exe` entry point; no activation script is required. Preparation of interpreters,
build tools, runner images and parser wheels can use a network. No-index probe installation is not
an OS-enforced air gap or a supply-chain security attestation.

This matrix does **not** test every use case, provider SDK, browser, OS release, architecture,
Python implementation, free-threaded build, or real agency environment. Python 3.10 is not in the
maintained-runtime matrix. Package metadata is unchanged for existing users; no compatibility is
silently removed. Independent reproduction and authorized first-time-user studies remain open.

Research basis: [Python recommends recreating virtual environments rather than moving them](https://docs.python.org/3/library/venv.html),
and [GitHub documents the available runner labels and their changing images](https://github.com/actions/runner-images#available-images).
The matrix is our integration check, not endorsement by either project or evidence of government adoption.

## Find an evidence workflow by the question you need to answer

`aau workflows` is a question-led guide to selected review tools, separate from `aau list`/`aau find`
for industry use cases. It works offline from a trusted current checkout or locally built wheel,
including outside a repository. It is **not in the older public PyPI release**.

```bash
aau workflows list
aau workflows find cost
aau workflows find scan change --json
aau workflows show scan-change
aau workflows demo scan-change --out ./my-scan-change-walkthrough
```

Each path explains the real evidence inputs, independently controlled pins, outputs to inspect,
human decisions that remain, and a native command/documentation link. Selected paths cover
installation checks, supplier evidence, grader reliability, system changes, missing coverage,
lifecycle costs, prospective study design, security recordings, scan changes, minimized diagnostics,
and report accessibility. Search matches every query word against IDs, questions and tags; it does
not infer mission requirements, rank vendors, choose policy thresholds, or promise the best solution.
`list`, `find`, and `show` never create files or execute demonstrations. JSON output is available.

An explicitly requested `demo` invokes only a fixed installed first-party example function. It
creates a new learning folder with `README.md`, `workflow.json`, and native examples under `example/`.
Open the native guide and run its verification commands. Examples intentionally include failures,
missing evidence and unknowns; successful creation is not evidence acceptance. This outer learning
folder is **not** a verified evidence pack. Preserve the native packets and their interpretation rules.
Real receiving controls need separate review; demonstration pins must not become production approvals.

No model, credentials, user evidence, network, external subprocess, software installation or upload
is needed. Accessibility is deliberately checkout-only: `show accessibility` explains the separately
prepared browser workflow, and `demo accessibility` refuses without creating anything. No dependency
is installed silently. This does not establish an OS-enforced air gap or data-disclosure permission.

Exit `0` means guide output or synthetic example creation succeeded, including examples that document
native failures. The installation walkthrough propagates exit `1` if its expected checks fail. Exit
`2` rejects unknown/checkout-only demo IDs, existing output, invalid queries or execution errors.
An error may leave a partial learning folder; inspect it and use a new destination instead of
assuming completion or overwriting it. Existing directories, symlinks and unrelated files are preserved.

The guide is tested against actual command help, documentation anchors and every installed walkthrough;
the installed-wheel/offline-kit checks also exercise discovery and representative demos without a checkout.
This is an onboarding aid, not a complete agency evaluation process or independent adoption evidence.

## Work through a verified offline evaluator workbook

[Browse the 18 synthetic reports or download the complete ZIP](https://immu4989.github.io/awesome-agentic-usecases/evaluator-workbook/).
The online preview needs no account or installation. Its `build.json` records the producing
commit, ZIP SHA-256, and workbook manifest SHA-256. Keep it outside the workbook.
Use separately trusted code at that exact commit with LF source bytes, not just the same version number.

**No install or extraction:** from the repository root with Python 3.11+, use a new destination:

```bash
python -I -B -S harness/tools/receive_workbook.py evaluator-start.zip --out evaluator-start --json
```

Only on success, open the new `evaluator-start/index.html`. The receiver checks the entire
download and rebuilds the workbook from trusted source. See the
[offline handoff guide](../docs/OFFLINE_WORKBOOK_RECEIVER.md) for Windows, independently
retained digests and stop conditions. Replay of individual CLI examples requires the harness.

**Alternative with an installed matching harness:** verify before extracting anything:

```bash
aau workflows verify-workbook-archive evaluator-start.zip
# Only after a match, extract with your approved tool, preserving empty folders.
aau workflows verify-workbook evaluator-start
```

Optionally run `aau workflows verify-workbook-archive evaluator-start.zip --json` for a fixed aggregate receipt.
Its `format` is `aau-workbook-archive-receipt/1.0`; it records exact archive size/SHA-256,
manifest SHA-256, profile and 18 examples (3 clean, 15 flagged), without submitted paths or sidecars.
Rejected deliveries emit no stdout. Neither approval nor publisher authentication is established.
Retain the original ZIP: saved JSON is not a signature or a substitute for the original.

The first command reads at most 64,000,000 bytes from a regular file, rebuilds the fixed
synthetic examples locally and compares the entire canonical ZIP. It never parses member names
or extracts the received ZIP. It ignores sidecars; replacing the ZIP and its checksum cannot
make altered bytes match independent regeneration. Exit 0 means an exact match, not successful
native findings, publisher authentication or approval. Exit 2 means stop: check the revision,
source bytes and transfer. Even a benign re-compression or a changed timestamp will differ.
The second command checks the extracted directory including the intentionally empty history
folder. Use an immutable copy between checks. A same-site `SHA256SUMS` alone checks transfer
integrity, not authenticity.

The installed-runtime jobs each rebuild from the tested checkout and compare with one reviewed
ZIP digest in [CI](../.github/workflows/ci.yml), then require a one-byte change to fail. This
checks agreement with a shared byte reference, not a live download in every job. When deliberately
changing the examples, review the extracted evidence and regeneration diff before updating
`--workbook-sha256`; do not substitute a digest computed inside the job.

To generate your own copy, use an approved current checkout or locally built wheel without
accounts, model credentials, agency data or a web server:

```bash
aau workflows workbook --profile evaluator-start --out evaluator-start
aau workflows verify-workbook evaluator-start
```

After verification, open `evaluator-start/index.html` directly in a browser as a local file.
The workbook links to its retained native reports and gives the question, an observation to check,
an interpretation caution and a replay command for every example. No external links are needed.
Unlike the ordinary `workflows demo` wrapper, this learning folder has its own exact replay verifier.

| Lesson, in order | Contrast to inspect | Native exit-0 control |
| --- | --- | --- |
| `outcome-revision` | Later arrivals versus changes to earlier history; unchanged earlier records do not erase later alerts | `reordered` |
| `grader-exposure` | Full agreement of 4/6 versus selected agreement of 4/4; excluding errors does not correct them | `complete-separated` |
| `case-mix` | Raw success rises from 49/110 to 83/110 while both channel rates and the fixed-mixture index fall | `stable-mix` |

Every lesson retains all six native demo variants, not just its favorable example. There are **18
examples: three native exit `0` and fifteen native exit `1`**. An exit-1 diagnostic is an intended
learning result, not a corrupt packet. Do not combine their replay commands with `&&`.

The top level contains `index.html`, `workbook.json`, `manifest.json` and the three native-demo
directories `outcome-revision/`, `grader-exposure/` and `case-mix/`. Each report is at
`FAMILY/VARIANT/review.html`; original native inputs, reports, manifests and guides remain beside it.
`workbook.json` records profile `evaluator-start`, `evidence_acceptance: "not_assessed"`, and an
ordered `lessons` list. Each lesson records `id`, `question`, `observation`, `caution` and `examples`;
each example records `variant`, `description`, `exit_code`, `report_path` and a plain-text `command`.
The recorded commands use paths relative to the workbook root: change into `evaluator-start/`
before running them. Their pins are synthetic teaching controls, not real receiving approvals.

`verify-workbook` regenerates the fixed trusted examples with the installed implementation and
compares the complete inventory and exact bytes, including the index and recorded commands.
It does not execute commands, scripts or other supplied input from the workbook. Use the matching
trusted implementation and verify a received workbook before opening its HTML. Neither a self-written
manifest nor plausible-looking reports substitute for this replay.

Workbook creation and successful verification return `0` even though fifteen native examples return
`1`. Invalid profiles, existing creation destinations, tampered or substituted content, and failed
verification return `2`. Use a fresh output directory; never overwrite a previous learning record.
No model, external worker, network, installation or upload is required after the harness is installed.

This is generated synthetic instruction, **not a real evaluation**, protected holdout, independent
reproduction, population-performance estimate or conformance assessment. Workbook verification does
not accept evidence or approve a deployment. Real controls, collection, review authority, privacy,
accessibility and mission-specific evaluation remain separate responsibilities.

## Check an installation without a checkout

**Availability:** `aau self-check` requires the current checkout or a reviewed locally built wheel;
it is not in the older public PyPI release. After installation, it needs no repository checkout,
pytest, Node, provider SDK, credentials, or user evidence:

```bash
aau self-check run --out ./aau-self-check
aau self-check verify ./aau-self-check
```

Nine fixed synthetic checks exercise policy pass/failure preservation, an unknown required operating
budget, missing Inspect and Promptfoo scores, a diagnostic that cannot replace a missing conversion,
wrong mapping pins, a changed derived report, and a changed BagIt payload. Expected rejection is a
successful self-check: a complete policy failure must remain a failure. This is a bounded smoke test,
not the complete developer test suite or a test of your model, mission, or deployment.

The four-file receipt contains `checks.json`, `runtime.json`, `manifest.json`, and `README.txt`.
It records fixed expectations, closed result/error codes, Python/distribution versions, and relative
first-party source filenames/hashes. It does not collect local installation paths, environment
variables, exception messages, credentials, user evidence, or timing data. Nothing is uploaded;
review the receipt and obtain any required permission before sharing it.

| Exit | Meaning |
| --- | --- |
| `0` | All nine expected behaviors were observed. |
| `1` | A complete receipt records one or more failed checks; read the fixed error codes. |
| `2` | Invalid input, existing destination, unstable runtime inventory, or replay mismatch. |

Both commands execute only trusted installed first-party code and fixed fixtures, writing temporary
synthetic files that are removed afterward. `verify` reruns the checks and compares all four receipt
files exactly; it never executes code from the receipt. Use a new destination for each run. If Python
metadata or installed sources change, make a fresh receipt instead of editing the old one. A stable
failed-check receipt can verify with exit `1`; a formerly passing receipt cannot hide a new failure.

The source inventory describes files on disk, not authenticated origin or proof of loaded code.
A receipt can be fabricated: replay is not independent execution attestation. Use the offline kit's
separate artifact audit and installed-runtime comparison for source binding. These checks do not
establish an OS-enforced air gap, accessibility conformance, agency adoption, an ATO, or approval.

## Prepare an offline installation kit

For approved restricted-network review environments, prepare a local **Python 3.11+ installation kit**
from a trusted checkout and its audited wheel/source archive. This is an explicit preparation and
installation workflow, not a public package release, an installer that runs itself, or an ATO.
The ordinary package still supports Python 3.10; this narrower kit deliberately does not bundle
its `tomli` dependency, development extras, provider SDKs, Python, pip, venv, or OS dependencies.

On the preparation machine, from the reviewed repository root:

```bash
# Preparation needs approved build tooling; this step may use an index.
python -m pip install build==1.3.0 setuptools==80.9.0 packaging
python -m build --no-isolation --outdir /tmp/aau-offline-dist harness
python harness/tools/build_offline_kit.py \
  /tmp/aau-offline-dist/aau_harness-1.6.0.tar.gz \
  /tmp/aau-offline-dist/aau_harness-1.6.0-py3-none-any.whl --out /tmp/aau-offline-kit
```

Use new directories and the actual filenames emitted by the build. The example version reflects
current repository metadata; **the version string alone does not identify this checkout build**.
The builder does not fetch, install, extract, or execute either artifact. It first runs the existing
source/sdist/wheel content audit, checks the pure-Python profile and dependency declaration, and
refuses a changed runtime dependency profile rather than creating an incomplete `--no-deps` kit.

The nine-file kit retains:

- Original wheel in `wheels/` and original source archive in `source/`.
- `package-audit.json` and `expected-runtime.json`, binding the first-party source inventory.
- `requirements.lock`, pinning the exact wheel SHA-256, not just its version.
- A standalone, standard-library-only `verify_offline_kit.py`.
- The repository `LICENSE`, `README.md` with receiver instructions, and `manifest.json`.

The builder prints **two hashes**, for the verifier script and manifest. Send them through an
independently approved channel; neither this tool nor a file inside the kit establishes that trust.
Before executing a transferred verifier, compare its hash with a trusted OS hashing tool and the
independently retained expected value. Also independently check the manifest hash. Do not execute
an untrusted kit's script merely to ask that script whether it can be trusted.

After approval, from the kit folder:

```bash
python verify_offline_kit.py . --manifest-sha256 APPROVED_MANIFEST_SHA256
```

Exit **0** verifies the exact inventory, pinned bytes, lock-to-wheel binding, and audit/runtime
receipt consistency; **2** rejects. This standalone verifier does not rerun the archive/source audit
against an absent checkout and does not install anything. It rejects extras, missing files, links,
special files, oversized members, changed pins, and inconsistent receipts. Individual text/JSON
members are limited to 2 MB and each artifact to 20 MB. Source archives are never extracted by it.

Choose a **fresh approved virtual environment outside the kit** with Python 3.11+ and pip available.
Select/activate that environment's interpreter, then follow the kit's installation commands:

```bash
python -m pip --isolated install --no-index --no-deps --only-binary=:all: --require-hashes --disable-pip-version-check --find-links wheels -r requirements.lock
python -m pip check
python -m aau_harness.catalog_cli runtime-info --out ../installed-runtime.json
python verify_offline_kit.py . --manifest-sha256 APPROVED_MANIFEST_SHA256 --runtime ../installed-runtime.json
python -m aau_harness.catalog_cli inspect-review demo --out ../offline-review-example
```

Output paths must be new and outside the kit. A fresh environment matters: an already-installed
different checkout may share the same version string. The runtime comparison detects a mismatching
**supplied first-party source receipt**, not malicious code that forges a receipt, interpreter/dependency
integrity, previously loaded code, or authentic execution. Preserve independent approval and host controls.
No index or dependency resolution is used by the install command; do not drop its flags to bypass a failure.

The resulting synthetic handoffs should verify with exits **1 / 0 / 1** for unsafe, repaired, and
unknown-budget examples. Their guide supplies demo-only pins. This observes local mechanism behavior,
not a real agency trial, independent reproduction, security certification, or measured public benefit.

Maintainers can explicitly test the complete path before transfer:

```bash
python harness/tools/smoke_offline_kit.py \
  /tmp/aau-offline-dist/aau_harness-1.6.0.tar.gz \
  /tmp/aau-offline-dist/aau_harness-1.6.0-py3-none-any.whl
```

Unlike preparation/verification, this smoke test **installs and executes the audited local wheel**
in a temporary fresh environment. It checks import location, `pip check`, the installed source
receipt, expected synthetic outcomes, and rejected changed pins/receipts. CI now exercises this
path. It is a no-index installation test, not an OS-enforced air-gap attestation or proof of all-platform
compatibility. No kit is automatically uploaded, released, or published to PyPI.

The generated guide also walks through two questions **using only the installed CLI**:
run `aau workflows find backfill` to investigate a replacement record, or
`aau workflows find "agreement exposure"` to see why 4/4 can hide two false passes.
The guide lists local reports and replay commands for all twelve constructed packets.
These examples are separate from the nine-case installation self-check.

For maintainers, `smoke_offline_kit.py SDIST WHEEL --workflow-fixtures NEW` retains the installed
examples in a fresh directory outside the checkout and artifact directories. CI replays their
pins and inspects [six of those same HTML reports](browser-tests/README.md) in Chromium, without
regenerating them from the editable install. The browser tools are separate test dependencies,
not required on the receiving machine. Automated checks do not establish accessibility conformance.

Research checked November 19, 2026: pip documents [wheelhouses for repeatable installation](https://pip.pypa.io/en/stable/topics/repeatable-installs/)
and [hash-checked, binary-only installation](https://pip.pypa.io/en/stable/topics/secure-installs/).
[NIST's SSDF overview](https://csrc.nist.gov/projects/ssdf) describes software-protection practices;
this kit supports a narrow integrity/installation workflow, not SSDF conformance or a substitute
for vulnerability review, producer verification, organizational approvals, or interpreter trust.

## Keep a first-run record even when installation fails

An evaluator who cannot install AAU cannot run `aau self-check`. The optional **receiver-side
trial** records where the first attempt stops, including a rejected kit, unavailable virtual
environment, failed installer or mismatched runtime. It does not require an existing AAU install.
The original kit and its passive verifier are unchanged. The installation smoke test copies only
the four receiver files listed below into a new folder and runs them with site packages disabled.

**Before starting:** use your approved Python 3.11+ interpreter and a separately reviewed
checkout of `harness/tools/` matching the kit. The trusted receiver files are
`offline_trial.py`, `offline_trial_steps.py`, `offline_trial_evidence.py` and
`verify_offline_kit.py`. Do not run these from an untrusted handoff. Obtain the kit manifest
and verifier SHA-256 values independently as described above. Check the trusted local verifier
before invoking Python: it is imported before trial code can check any hash. The local and
transferred verifier must match the same approved bytes, including line endings.

This is an **installation and execution** test. Use only an explicitly approved wheel in a
permitted environment with a private temporary directory outside the kit. It is not a sandbox,
a malware scanner or a way to run an unknown supplier package safely. For integrity checks
without execution, use the standalone kit verifier above. From the trusted checkout:

```bash
python -I harness/tools/offline_trial.py run /approved/aau-offline-kit \
  --manifest-sha256 "$APPROVED_MANIFEST_SHA256" \
  --verifier-sha256 "$APPROVED_VERIFIER_SHA256" \
  --allow-disposable-install --out first-attempt
```

The runner checks Python and the complete pinned kit before invoking any installation command.
It stages only the checked wheel, lock and runtime expectation. It creates a fresh environment,
bootstraps pip locally, installs with no index, no dependencies, binary-only and required hashes,
checks dependencies and import location, compares the runtime inventory, then runs and replays
the nine fixed synthetic self-checks. It never executes the kit's helper. Each subprocess has a
120-second timeout. This does not enforce network isolation or establish which code executed.
The temporary environment is for this trial only. No working installation is left for later use.

The only intended retained file is `first-attempt/trial.json`. Preserve the exact bytes and
retain the printed trial hash separately after reviewing the result. To check that record later
from a trusted matching checkout, without a kit, installer invocation, or rerun:

```bash
python -I harness/tools/offline_trial.py verify first-attempt \
  --manifest-sha256 "$APPROVED_MANIFEST_SHA256" \
  --verifier-sha256 "$APPROVED_VERIFIER_SHA256" \
  --trial-sha256 "$EXPECTED_TRIAL_SHA256"
```

| Exit | Meaning and next step |
| --- | --- |
| 0 | All nine stages passed and cleanup completed. This is not approval or independent reproduction. |
| 1 | Retained failure or incomplete checkpoint. Check the first non-passing stage and preserve this attempt before retrying in a **new** directory. |
| 2 | Invalid arguments, absent consent, unsafe destination, write failure or invalid replay. Do not treat this as a valid trial result. |

Well-formed hashes that do not match the received kit produce a **retained kit failure** (1)
before environment creation. The wrong expected hash for an existing record rejects verification
(2). Never change a pin or relax installation flags to get a passing result.

Each checkpoint names every stage. A stage in `running` state has no final duration and is
**not** evidence that a process is still alive. Later `not_run` stages are not failures or passes.
Elapsed milliseconds include local checks and, at the final attempted stage, normal cleanup.
A hard stop, unavailable interpreter, full disk or unwritable destination can prevent recording
or leave a partial write or temporary workspace. Inspect those locally through approved procedures;
do not automatically retry or delete them. If the record says cleanup failed, investigate it.

The record retains a coarse platform family, Python version, supplied pins, fixed stage names,
closed reasons, durations, and successful-stage hashes and check IDs. It omits subprocess output,
exception messages, paths, hostnames, environment variables and credentials. Nothing is uploaded.
Even fingerprints and timing can be sensitive. Review before sharing. Passive verification checks
the supplied byte pins, stage order, status and internal evidence bindings; it cannot prove that
the run occurred, who ran it, execution independence, elapsed-time accuracy, or system suitability.

## Keep failed first attempts visible across a planned installation review

`harness/tools/offline_cohort.py` passively reviews a planned set of retained `trial.json`
receipts. A successful retry can show recovery, but never replaces a failed first attempt.
This checkout-only, standard-library tool neither installs AAU nor runs trials. Use a trusted
matching checkout with sibling `offline_trial.py`, `offline_trial_steps.py`,
`offline_trial_evidence.py` and `verify_offline_kit.py`; the demo additionally needs
`offline_cohort_demo.py`. Never run helpers supplied inside a receipt delivery.

```bash
python -I -S harness/tools/offline_cohort.py demo --out installation-review-demo
```

Each synthetic example contains `plan.json`, `register.json`, `trials/` and `report.json`.
The generated guide supplies demonstration pins and replay commands, not approval for real use.

| Example | What remains visible | Review exit |
|---|---|---|
| `all-first-passed` | Every planned first attempt passed | **0** |
| `recovered-with-missing` | A failed first attempt then a pass; an incomplete checkpoint then a pass; a third slot missing | **1** |
| `repeated-receipt` | Repeated registered hashes; every copy loses credit, not just later copies | **1** |

For a real review, independently choose the kit pins and 1–100 slots in numeric order,
`slot-001` onward. The plan has exactly this shape; replace hash placeholders with approved
64-character lowercase SHA-256 values and add the other planned slots:

```json
{"plan_version":"aau-offline-cohort-plan/1.0","manifest_sha256":"MANIFEST_SHA256","verifier_sha256":"VERIFIER_SHA256","slots":[{"slot":"slot-001","platform":"linux","python":[3,12]}]}
```

Platform is `win32`, `linux`, `darwin` or `other`; Python specifies major and minor.
After collection, review and separately pin a register with exactly one entry per planned slot,
in the same order. Each hash binds the exact receipt bytes; `null` means absent:

```json
{"register_version":"aau-offline-cohort-register/1.0","plan_sha256":"PLAN_SHA256","entries":[{"slot":"slot-001","first_sha256":"FIRST_TRIAL_SHA256","retry_sha256":null}]}
```

Every first attempt is required; one retry is optional. Present receipts belong at
`trials/slot-001/first/trial.json` or `trials/slot-001/retry/trial.json`; each attempt folder
contains exactly `trial.json`. Keep the plan pin and post-collection register pin independently,
not merely alongside the submitted receipts. Use a new report path:

```bash
python -I -S harness/tools/offline_cohort.py review plan.json register.json trials \
  --plan-sha256 "$APPROVED_PLAN_SHA256" --register-sha256 "$APPROVED_REGISTER_SHA256" \
  --out installation-review.json
python -I -S harness/tools/offline_cohort.py verify plan.json register.json trials \
  --plan-sha256 "$APPROVED_PLAN_SHA256" --register-sha256 "$APPROVED_REGISTER_SHA256" \
  --report installation-review.json
```

Exit **0** requires every first attempt to pass and no adverse or unresolved retry. Exit **1**
retains missing, invalid, pin-mismatched, duplicate, wrong-runtime, failed or incomplete receipts.
A valid failed-to-passed retry counts as recovered, not first-attempt success. Bad controls,
unexpected members or links reject with **2**. Verification recomputes the report without rerunning.

The plan, register and report are each bounded to 128,000 bytes; a receipt over 64,000 bytes
is rejected as an invalid layout. Conflicting wheel or source evidence under one kit plan
triggers review even if every receipt says it passed. The stage table includes only valid,
distinct first receipts for the planned runtime. A missing time is unknown, not a measured zero.
If a recorded failure is followed by a pass, inspect the original stopping stage and cleanup;
a later pass after an unfinished checkpoint is not counted as recovery from a known failure.

This does not collect receipts, authenticate execution or identity, prove independent attempts,
measure adoption, or establish timing accuracy. It never ranks setup times. Use only fixed slot
labels, not names, emails or personal data; receipt hashes and coarse runtime information can
still enable linkage. Review before sharing: this is not sanitization or permission to disclose.

## Review native OpenACR vendor claims without assuming conformance

`aau openacr-review` reads original **OpenACR YAML** with a separately pinned catalog and an
independently reviewed receiving census. It exposes missing criterion/component claims, disabled
chapters, conflicting duplicates, unknown levels, missing remarks, partial support and non-support.
A `supports` declaration is **not** a successful test or a conformance decision. This independent
engineering diagnostic is not an official validator, ACR/VPAT, certification or procurement approval.

### Explicit optional setup

This feature requires **PyYAML 6.0.4**. It is not installed by the base package and is not bundled
by the core offline kit. Use the current trusted checkout/local wheel, not the older public PyPI release:

```bash
python -m pip install -e 'harness[openacr]'
aau workflows show vendor-claims
aau openacr-review demo --out /tmp/openacr-examples
aau openacr-review create reviewed-plan.json original-report.yaml approved-catalog.yaml \
  --plan-sha256 "$INDEPENDENTLY_RETAINED_PLAN_SHA256" --out openacr-intake
aau openacr-review verify openacr-intake --plan-sha256 "$INDEPENDENTLY_RETAINED_PLAN_SHA256"
```

The finder provides an optional-tooling guide; use the native command after explicit setup.
Absent or unsupported parser versions return exit `2` with a dependency message, **not** a
finding against the submitted report. No package is installed or downloaded automatically.

For an approved restricted-network environment, prepare the matching platform's parser wheel
on an authorized connected machine using the [binary-wheel hash lock](compatibility/openacr/requirements.txt):

```bash
python -m pip download --only-binary=:all: --require-hashes --no-deps \
  -r harness/compatibility/openacr/requirements.txt --dest approved-parser-wheels
```

Review and transfer the wheel and trusted lock through your organization's approved process,
retaining independent file hashes. After separately verifying/installing the core AAU kit in
a fresh approved environment, explicitly install the optional parser without an index:

```bash
python -m pip --isolated install --no-index --no-deps --only-binary=:all: --require-hashes \
  --find-links approved-parser-wheels -r requirements.txt
python -m pip check
```

Here `requirements.txt` is the separately reviewed OpenACR parser lock, not the core kit lock.
Keep optional files outside the core kit; its verifier intentionally rejects extra members.
Wheel hashes bind downloaded artifacts, not publisher authenticity, security or agency approval.
The core runtime receipt covers first-party Python files, not this third-party parser. No interpreter,
OS dependencies, automatic installation permission or air-gap attestation is provided.

Developers using Python 3.11+ can reproduce the optional installation test, after auditing the AAU wheel:

```bash
python harness/tools/smoke_openacr_wheel.py AUDITED_AAU_WHEEL APPROVED_PYYAML_WHEEL
```

This explicit probe creates a temporary environment, confirms absent-parser refusal, installs the
local parser against the trusted hash lock with no index, and checks eight YAML demos and tampering.
It is separate from the unchanged core offline-kit guarantee.

### Receiving controls and native boundaries

The plan has exactly `plan_version: "aau-openacr-plan/1.0"`, `product_name`, `product_version`,
`catalog_id`, `catalog_sha256`, and `required`. Each required entry has `chapter_id`,
`criterion_id`, `component_id`, and Boolean `allow_not_applicable`. For example:

```json
{
  "chapter_id": "success_criteria_level_a",
  "criterion_id": "1.1.1",
  "component_id": "web",
  "allow_not_applicable": false
}
```

Select 1–500 unique slots independently of the supplier's delivered claims. The exact catalog
SHA-256 must be reviewed and retained as part of the independently pinned plan. Every requested
slot must exist in that catalog. Its identity is **chapter + criterion + component**, not just
criterion number. `product.version` is checked independently from the document's revision `version`.
No catalog is fetched by name or URL. A missing source `catalog` field is recorded as external
selection, as the native tool permits; a conflicting source declaration is a finding.

This bounded profile is based on [GSA/OpenACR at commit 86f890a](https://github.com/GSA/openacr/tree/86f890a07a2a193d2a9404fb57d2cc2d62a60a4f),
schema 0.1.0/reference package 0.3.8. The [unchanged upstream YAML example and catalog](tests/fixtures/openacr/README.md)
are covered by tests, with their notices retained. It does not claim full schema validation,
all catalog/editor compatibility, or a complete implementation of YAML 1.2.

YAML inputs are UTF-8, at most 500,000 bytes each, one mapping document, depth at most 40 and
at most 40,000 parser events. Tags, directives, anchors, aliases, merge keys, duplicate keys and
non-string mapping keys are rejected. Boolean chapter flags must be actual booleans; unquoted
`yes`, `no`, `on`, `off` and date-like text remain strings. No report-defined constructors run.
Catalogs allow at most 30 chapters, 500 criteria per chapter, 100 components/terms and 5,000
expanded slots; reports retain at most 2,000 component declarations. Oversized input is rejected,
not silently trimmed. The optional dependency must come from a trusted installation.

### What the diagnostic does not decide

All supplied component rows remain visible, including unrequested adverse claims. Unknown,
not-evaluated, partially-supports and does-not-support levels trigger findings. Not-applicable
requires explicit receiver permission and explanatory remarks, and is never added to supports.
Missing/blank remarks are gaps; their presence alone does not prove adequate evidence.
Disabled chapters cannot fulfill requested slots, even if they retain apparently positive rows.
Duplicate component identities are retained and flagged rather than choosing a favorable label.
No percentages, vendor rankings, implied independent tests or automatic procurement actions follow.

Exit `0` means no findings under the limited declared controls, not accessible software. Exit `1`
is a completed diagnostic with findings; exit `2` rejects input/replay or unavailable dependencies.
The demo returns `0` for creating eight intentionally contrasting examples. Every report keeps
`conformance_decision: "not_assessed"`. Original `source.yaml` and `catalog.yaml`, `plan.json`,
`report.json`, `review.html` and `manifest.json` form the six-file replay packet.
`source_row` is the zero-based flattened component ordinal, not a physical YAML line number.

Contact details, original remarks, links, Markdown and other source metadata remain in the raw
files without being rendered/executed. The projection is not anonymization or sharing approval.
Keep private originals private. There is no inferred linkage to SCRT evidence or evidence-index
profile. The explicit [claim/test crosswalk](#put-vendor-claims-beside-separately-recorded-tests)
below requires receiver-supplied associations; compatible scope and authentic testing still need review.

Research checked December 1, 2026: [Section508.gov links the OpenACR format](https://www.section508.gov/sell/acr/)
and recommends [independent validation of vendor claims](https://www.section508.gov/buy/understand-claims/).
The base upstream schema does not require a criterion census; our separately controlled completeness
checks are an engineering inference, not a new government requirement or government endorsement.

## Put vendor claims beside separately recorded tests

`aau openacr-review reconcile` keeps vendor declarations next to **all recorded occurrences**
of explicitly associated SCRT tests. It exposes supports/failure tensions, missing tests,
applicability questions and unmapped failures. It never validates a claim, invents an official
crosswalk, or infers equivalence from similar criterion numbers. A qualified reviewer must supply
and justify each association and decide whether the reports describe comparable products and scope.

After the explicit optional parser setup above, from the current trusted checkout/local wheel:

```bash
aau openacr-review reconciliation-demo --out /tmp/claim-test-examples
aau openacr-review reconcile reviewed-crosswalk.json openacr-intake scrt-intake \
  --plan-sha256 "$INDEPENDENTLY_RETAINED_CROSSWALK_SHA256" --out claim-test-review
aau openacr-review verify-reconciliation claim-test-review \
  --plan-sha256 "$INDEPENDENTLY_RETAINED_CROSSWALK_SHA256"
```

`openacr-intake` and `scrt-intake` must be complete native review packets produced by the existing
commands. Reconciliation replays both before using them; it does not trust saved summary JSON.
The independently controlled crosswalk must contain exactly these fields:

```json
{
  "plan_version": "aau-accessibility-claims-plan/1.0",
  "claims_plan_sha256": "<independently retained 64-character lowercase hex pin>",
  "tests_plan_sha256": "<independently retained 64-character lowercase hex pin>",
  "claims_source_sha256": "<independently retained original YAML byte pin>",
  "tests_source_sha256": "<independently retained original SCRT JSON byte pin>",
  "scope_note": "Reviewer justification of the proposed product/build/environment/scope association.",
  "mappings": [{
    "chapter_id": "success_criteria_level_a",
    "criterion_id": "1.1.1",
    "component_id": "web",
    "tests": [],
    "rationale": "No test association has been established; this remains a gap."
  }]
}
```

Replace placeholders with reviewed controls, not supplier-controlled values copied blindly.
The scope note is a declaration, not evidence that scopes match. Each test selector has exactly
`criterion_id` and `test_id`, matching a test in the separately pinned SCRT receiving plan.
No row number, URL, command, or arbitrary member path is accepted. Different identifier systems
are allowed only through an explicit association, not a bundled normative mapping.

Every required OpenACR chapter/criterion/component slot must appear exactly once. A slot with
no mapped tests must remain as `tests: []`; omitting it is rejected. All occurrences of a mapped
test are included, so a later pass cannot hide an earlier failure. A test may be explicitly
associated with several slots, but the whole-report counts count each original record once.
Limits are 500 slots, 200 test selectors per slot and 2,000 total associations; inherited parent
limits and the 2 MB output-member limit also apply. Inputs exceeding these limits are rejected.

| Constructed example | Retained review need |
| --- | --- |
| `supports-and-pass` | No tripwire in this limited association; claim still not validated |
| `supports-and-failure` | Supports declaration alongside a recorded failure |
| `mixed-issues` | Both failed and passed occurrences, without majority voting |
| `missing-test` | Expected test occurrences absent |
| `unmapped-slot` | Required claim has no reviewer-selected tests |
| `applicability-only` | Not-applicable remains separate from pass |
| `changed-product` | Receiving plans declare different product versions |
| `unmapped-failure` | Failure outside the selected association still affects the diagnostic |

These eight examples are synthetic, not real test executions or approved mappings. Tests also
retain unchanged licensed native OpenACR and SCRT fixtures; their deliberately different products
remain a warning rather than being represented as a genuine matched assessment.

The packet includes `plan.json`, `report.json`, `review.html`, `manifest.json`, and complete
`claims/` and `tests/` originals. All parent findings survive, including altered conditions,
disabled/duplicate claims and scope mismatches. Unmapped test row indexes and whole-report counts
remain visible. Claims, tests and findings are not combined into a conformance score.
`association` remains `reviewer_declared_not_verified`; `conformance_decision` remains `not_assessed`.
Exit `0` means no bounded tripwires, `1` retains review needs, and `2` rejects invalid inputs,
changed pins, unavailable dependencies or failed replay. Demo creation returns `0` even though
seven saved examples deliberately return `1`. Preserve original private data; the projection is
not anonymization and does not authorize distribution. No evidence-index profile is added here.

Research checked December 1, 2026: [Section508.gov recommends independent validation of vendor claims](https://www.section508.gov/buy/understand-claims/).
Its [test-report guidance](https://www.section508.gov/test/elements-of-an-accessibility-test-report/)
distinguishes ACR summaries from detailed test reports and emphasizes product version, methodology,
scope and related results. Our explicit crosswalk and conservative tripwires are engineering
inferences, not government requirements, official validation, or evidence of agency adoption.

## Review existing SCRT reports without re-entering test results

`aau scrt-review` reads an original JSON export from the government-linked **Section 508
Compliance Reporting Tool (SCRT)**. It keeps reported failures, untested/blank results,
applicability declarations, expected issue counts and summary tensions visible. It does not
run SCRT or require an axe scan, and it never adopts a declared conformance label as its own
decision. This is independent intake tooling, not an official test report, ACR/VPAT, endorsement,
qualified testing, remediation verification or conformance determination.

Use the current trusted checkout/local wheel, not the older public PyPI release:

```bash
aau workflows show scrt-evidence
aau scrt-review demo --out /tmp/scrt-intake-examples
aau scrt-review create reviewed-scrt-plan.json original-scrt-report.json \
  --plan-sha256 "$INDEPENDENTLY_RETAINED_PLAN_SHA256" --out scrt-intake
aau scrt-review verify scrt-intake --plan-sha256 "$INDEPENDENTLY_RETAINED_PLAN_SHA256"
```

The runtime uses no browser, third-party engine, model, subprocess, network, downloads or uploads.
The six constructed demos show recorded-pass, positive-summary/failure, not-tested, missing test,
changed condition, and legitimate multiple issue records. They are not human tests or native
executions. Separate [native exporter fixtures and reproduction instructions](tests/fixtures/scrt/README.md)
cover actual serialization of synthetic declarations by the pinned upstream application.

### Supported native shape and independently chosen controls

The bounded `scrt-tt5.1.3-json/1.0` profile was checked against upstream commit
`f90d625f49fa26c1180406a3d04e141e3f875acd` (SCRT 5.2.0 source, TT5.1.3 template).
A saved file does not prove which application emitted it or that its tester is qualified.
The profile expects a one-element JSON array containing exactly `Product`, `System`,
`Tester`, `Standard`, `FPCMapping`, `SuccessCriteria`, and `Criteria`. The four metadata
objects and three arrays remain in the original source. The declared method must match
`Trusted Tester` / `v.5.1.3`; mismatch is a diagnostic, not an upgrade or inferred equivalent
method. Other template versions, HTML reports and spreadsheets are not supported.

The receiving plan has exactly:

- `plan_version: "aau-scrt-plan/1.0"`, `profile: "scrt-tt5.1.3-json/1.0"`,
  `product_name`, `product_version`, `scope_sha256`, and `tests`.
- Each test has `test_id`, `criterion_id`, `condition_sha256`, `occurrences`, and Boolean
  `allow_not_applicable`. The pair of native `CrtID` and `TestID` identifies a planned test.
  Native leading spaces are significant; do not strip or split composite criterion labels.
- Scope and condition hashes are SHA-256 of the exact UTF-8 `Tester.T_scope` and
  `Criteria[].TestCondition` strings, not JSON encodings. The helper
  `aau_harness.scrt_review.text_hash` applies no trimming or Unicode normalization.
- The independently approved census permits 1–200 tests, 1–100 issue records per test and at
  most 1,000 total expected records. Both native result arrays are capped at 1,000 entries.
  Each original input/derived member is capped at 2 MB. Oversized reports are rejected,
  not silently stripped of screenshots. No approval to alter or disclose the source is implied.

Prepare the plan from independently reviewed scope and test inventory, not solely from the
supplier's delivered rows. Retain its exact file hash outside the delivery. This is an intake
control, not prospective study registration or a complete approved accessibility methodology.
The demo's plan is a schema example, not an agency-approved census.

### What remains unresolved

Every native test record is retained, including those outside the plan. Multiple records for one
test can be legitimate added issues: their exact count must match the plan, issue numbers must
be present and distinct, and condition text must match. Count agreement does not prove real
coverage, different users, environments or independent trials. Changed conditions, absent tests,
unplanned rows and reused/missing issue numbers stay visible.

`Pass`, `Fail`, `Does Not Apply` and `Not Tested` remain distinct. Blank, absent, malformed and
unrecognized outcomes are unknown; draft flags and summary labels cannot turn them into passes.
The receiver explicitly controls whether applicability declarations are allowed. Applicability
is never added to reported passes. Product, declared method and scope must match the plan.

Native `SuccessCriteria` entries are retained as **declared labels**, including conflicting
labels for one criterion. A `Supports` entry alongside failed/unknown/not-tested records or
missing expected rows triggers review. This is a transparent engineering tripwire, not official
conformance recomputation. Other labels are displayed, not adopted. No overall compliance
grade, pass percentage, automatic waiver, remediation completion or acquisition approval is emitted.

Exit **0** means no recorded failures or diagnostic gaps under this limited plan; **1** means a
completed diagnostic with findings or reported failures; **2** means invalid input or replay.
Verification returns the same native outcome. Demo exits 0 for creating intentionally contrasting
examples, not successful accessibility. Every report has `conformance_decision: "not_assessed"`.

The five-file packet preserves `plan.json`, exact `source.json`, `report.json`, script-free
`review.html`, and `manifest.json`. Retain it with the matching trusted harness. The report
uses source-array row indexes, not asserted people or unique-test denominators. Tester contact
details, comments, locations, embedded images, remediation claims and unprojected metadata
remain opaque source content; they are not rendered or executed. Omitting these fields from
the readable projection does not anonymize the packet. Protect originals and review disclosure
permissions before sharing.

Research checked December 1, 2026: [Section508.gov](https://www.section508.gov/test/elements-of-an-accessibility-test-report/)
links SCRT as a test-report tool and distinguishes test reports from ACRs.
The [upstream README](https://github.com/Section508Coordinators/SCRT/tree/f90d625f49fa26c1180406a3d04e141e3f875acd)
documents local JSON/HTML exports. The [pinned serializer](https://github.com/Section508Coordinators/SCRT/blob/f90d625f49fa26c1180406a3d04e141e3f875acd/JS/createReport.js)
contains separate test rows, added issues and summary labels. Our engineering inference is to
check the original records directly under independent intake controls instead of rekeying results
or relying only on summaries. This does not establish agency adoption or benefit in production.

## Track earlier accessibility defects across SCRT retests

`aau scrt-retest` compares two complete `scrt-review` packets using an independently pinned
row mapping. A favorable follow-up summary cannot erase an omitted earlier defect or a newly
failing control. This is recorded-evidence reconciliation, not a test runner or defect-closure authority.

GSA's [defect-resolution guidance](https://www.section508.gov/test/track-escalate-resolve-section-508-defects/)
calls for validating fixes using the original reproduction steps, relevant environments and tools,
manual/automated checks, and regression testing. Its [testing lifecycle](https://www.section508.gov/test/testing-lifecycle-overview/)
also separates remediation, retesting and ongoing monitoring. This bounded comparison supports
review of retained records; it does not perform those activities or establish official conformance.

Use the current trusted checkout/local wheel, not the older public PyPI release:

```bash
aau workflows show scrt-retest
aau intake-guide scrt-retest
aau scrt-retest demo --out /tmp/scrt-retest-examples
# Alternatively: aau workflows demo scrt-retest --out /tmp/another-retest-example
aau scrt-retest create approved-retest-plan.json before-scrt-packet after-scrt-packet \
  --plan-sha256 "$APPROVED_RETEST_PLAN_SHA256" --out retest-packet
aau scrt-retest verify retest-packet --plan-sha256 "$APPROVED_RETEST_PLAN_SHA256"
```

The supplementary workflow ID is `scrt-retest`. The demo's `README.txt` supplies exact replay
commands for six constructed examples; its hashes are learning fixtures, not receiving approvals.
`recorded-retest` pairs two earlier failures and one passing control despite reordered follow-up
rows. `omitted-defect`, `changed-condition`, `new-regression`, `not-applicable` and `missing-record`
keep their respective gaps visible. A `Does Not Apply` declaration never counts as a passing retest.

The retest plan has exactly this shape (replace each hash placeholder with its independently
reviewed, lowercase 64-character SHA-256 value):

```json
{
  "plan_version": "aau-scrt-retest-plan/1.0",
  "before": {"plan_sha256": "BEFORE_PLAN_SHA256", "source_sha256": "BEFORE_SOURCE_SHA256"},
  "after": {"plan_sha256": "AFTER_PLAN_SHA256", "source_sha256": "AFTER_SOURCE_SHA256"},
  "matches": [
    {"before_row": 0, "after_row": 2},
    {"before_row": 1, "after_row": 1},
    {"before_row": 2, "after_row": 0}
  ]
}
```

Each side pins the exact native packet's `plan.json` **and original `source.json` bytes**;
these are not hashes of a rendered summary. Separately retain the retest plan's exact byte hash
for `--plan-sha256`. Do not derive trusted controls solely from a supplier's received delivery.
The two native packets are fully recomputed before comparison; a repaired manifest is insufficient.

Indexes are zero-based positions in each original `Criteria` list, not issue numbers or test IDs.
Map each distinct occurrence explicitly, including previously passing controls: a row may appear
at most once on either side, with at most 1,000 pairs. Repeated test IDs are not deduplicated.
Unmapped rows on either side stay visible. Pairing alone does not establish comparability:
test/criterion identity, condition hashes, planned requirements, product and scope checks matter.
Product versions may differ, but version labels do not prove chronology or the deployed fix state.

Exit **0** means no gaps in this bounded recorded retest; **1** preserves unresolved failures,
omissions, regressions, changed requirements/context or other review flags; **2** rejects invalid
controls, reused/out-of-range mappings, unsupported inputs, existing output or failed replay.
The demo command returns 0 for generating all six contrasts, not for resolving accessibility.
Read `review.html`, `report.json` and both retained native packets. Remediation and conformance
remain `not_assessed` at every exit; no result authorizes closing an issue or accepting a product.

A qualified reviewer must still check reproduction evidence, manual fixes, browser/OS/assistive
technology conditions, related regression coverage and deployment to the intended environment.
No browser, scanner, supplied code or network is run. Complete originals are retained under
`before/` and `after/`, including potentially sensitive tester details, internal URLs and attachments.
Keep them private unless disclosure is cleared; the compact comparison does not anonymize them.
Capture is bounded, not atomic; retain stable inputs and the matching trusted harness for replay.

## Check interim access while a defect is open

Suppose an application form is inaccessible. The help desk fulfilled its only recorded
request on time. **Could someone have used an alternative route throughout the required
window?** That is a different question from whether a defect was fixed or a request was closed.

[Try the service-access exercise](https://immu4989.github.io/awesome-agentic-usecases/interim-access-lab.html)
or open [the single-file lesson](../docs/interim-access-lab.html) from a checkout in a browser.
Predict coverage, then open **Reproduce this example offline** to save both synthetic inputs
and run the matching command in a new directory. The browser selects one of 24 precomputed
reviews. The displayed hashes identify example bytes; they are not independent receiving controls.

```bash
aau interim-access demo --out interim-example
# Or: aau workflows demo interim-access --out interim-workspace
# Read interim-example/README.txt and open interim-example/eight-of-forty/review.html offline.
# With the workflow command, replace interim-example/ with interim-workspace/example/.
```

The seven synthetic examples hold the task, routes, clock and targets constant:

| Folder | What a reviewer should notice |
|---|---|
| `eight-of-forty` | A six-hour and a four-hour record overlap for two hours. They cover **8**, not 10, of 40 required hours. Both routes are recorded down for 32. |
| `unobserved` | Same request, same eight covered hours. Another route lacks 32 hours of evidence. This is **not** a recorded 32-hour outage. |
| `handoff` | The desk takes over when the phone closes. All 40 hours have recorded coverage. The only exit-0 example. |
| `late-fulfilment` | A fast acknowledgement does not erase a missed fulfilment target. |
| `missing-census` | No request rows and no expected list. Zero requests cannot be inferred. |
| `contradiction` | The desk is reported both available and unavailable for two hours. Neither report wins. |
| `intake-mismatch` | Full recorded service coverage, but the request names a route recorded down at intake. Investigate the discrepancy. |

### Review an authorized export

Use separate, independently retained SHA-256 values for the approved task plan and the later
record export. Choose new output paths and a trusted local build. Start with the exact JSON
shapes in `interim-example/handoff/plan.json` and `interim-example/handoff/records.json`.
Use opaque local IDs, not names,
case narratives, diagnoses or contact details. The pack preserves original bytes; it is
**not redacted**. No service is contacted, scheduled or changed.

```bash
aau interim-access create access-plan.json access-records.json \
  --plan-sha256 "$ACCESS_PLAN_SHA256" --records-sha256 "$RECORDS_SHA256" --out access-review
aau interim-access verify access-review \
  --plan-sha256 "$ACCESS_PLAN_SHA256" --records-sha256 "$RECORDS_SHA256"
```

- **Plan.** Define one task per function and test condition. Declare its required intervals,
  approved alternatives and separate acknowledgement and fulfilment targets. Times are integer
  seconds relative to one shared `origin`; `cutoff_s` ends observation. Resolve time zones,
  holidays and required schedules before export. No calendar or business-hour rules are inferred.
  Use ordered, non-overlapping intervals with inclusive starts and exclusive ends.
- **Availability.** Supply intervals for a specific task and route. Same-state overlaps count
  once. A confirmed alternative can cover a task even when another route is down. A gap requires
  every approved route to be recorded unavailable. Unknown, absent and conflicting route evidence
  stays visible even if a different route covers the task. Do not stretch a successful spot check
  into continuous coverage. Task-seconds can overlap across tasks; they are not people or wait times.
- **Requests.** Reconcile the per-task `request_census` with the actual rows. Missing or null
  lists are unverified; `[]` explicitly declares zero but cannot authenticate completeness.
  `route_id` means intake route. During required periods both response clocks start at
  `requested_s`. An event exactly at its target is on time. A missing event is pending through
  the deadline and overdue afterward. Requests outside required periods stay visible without
  an invented target. Acknowledgement does not establish fulfilment or vice versa.
- **Limits.** At most 20 tasks, 5 routes per task, 100 required intervals, 1,000 availability
  rows and 500 request records, over at most 31,536,000 seconds. Use unique pseudonymous IDs
  beginning with an ASCII letter or digit, followed by letters, digits, hyphens or underscores
  (80 characters total). Each file is bounded to 2 MB.

Exit **0** means no recorded flags, **1** means review findings or unresolved evidence, and
**2** rejects inputs, controls or replay. Keep `plan.json`, `records.json`, `report.json`,
`review.html` and `manifest.json` together. Verification recomputes the review from both inputs.

[GSA’s alternative-means planning guidance](https://www.section508.gov/manage/remediation-alternative-means-planning/)
distinguishes continued access from correcting defects and discusses tracking requests against
response targets. [GSA’s defect-management guide](https://www.section508.gov/test/track-escalate-resolve-section-508-defects/)
addresses documenting workarounds and assigning responsibility. The time model, examples and
thresholds here are project choices. A reviewer must still assess whether a route is usable,
equivalent, sufficiently staffed and appropriate for the people affected. This tool cannot
validate those facts, legal compliance, an accessibility exception or permission to operate.

## Review automated and manual accessibility evidence together

`aau accessibility-review` retains native axe-core **4.14.1** JSON, a separate manual-result
ledger, and original supporting note bytes. It asks: **which declared recordings, rule results,
manual checks and supporting files are missing or adverse?** A clean scan cannot erase a
reported keyboard failure or an unperformed manual test. This is not an accessibility audit,
official Section 508 test report, ACR/VPAT, conformance assessment or deployment approval.

Use the trusted current checkout/local wheel, not the older public PyPI release. No axe
installation, browser, model or network is needed to review files.

```bash
aau workflows show accessibility-evidence
aau accessibility-review demo --out /tmp/accessibility-evidence-examples
aau accessibility-review create reviewed-plan.json manual-results.json source-files \
  --plan-sha256 "$INDEPENDENTLY_RETAINED_PLAN_SHA256" --out accessibility-packet
aau accessibility-review verify accessibility-packet \
  --plan-sha256 "$INDEPENDENTLY_RETAINED_PLAN_SHA256"
```

The six fully constructed demos contrast recorded-pass, clean-scan/manual-failure, absent manual
test, absent supporting note, an unrequested automated violation, and an absent scan. They do not
represent engine executions or actual human tests. Separate retained clean and failing native
engine fixtures check importer compatibility; see their [provenance](tests/fixtures/axe/README.md).

### Receiving plan and original files

The demo's `plan.json` is an executable schema example. All fields below are required;
unrecognized fields are rejected in the plan and manual ledger. The receiver reviews the scope
and **already recorded scan bytes**, then independently retains the exact plan-file SHA-256.
This intake plan is not evidence of prospective registration or complete product coverage.

- Plan: `plan_version: "aau-accessibility-plan/1.0"`, nonempty `product`, `version`, `scope`, and
  `states` (1–10). Each state has `state_id`, `description`, `url`, `environment`, `axe_sha256`,
  `rule_ids` (1–200 unique IDs), and `manual_checks` (at least one per state, at most 30 total).
- Each manual check has `check_id`, nonempty `method`, `procedure`, and Boolean
  `allow_not_applicable`. IDs are bounded plain identifiers. Reused scan hashes across states
  are rejected; distinct hashes still do not prove distinct states or genuine test execution.
- Manual ledger: `format_version: "aau-accessibility-manual/1.0"`, matching `plan_sha256`, and
  `records`. Each record has `state_id`, `check_id`, `reviewer_id`, `result`, and
  `evidence_sha256` (a lowercase SHA-256 or null). Results are exactly `reported_pass`,
  `reported_fail`, `not_tested`, or `reported_not_applicable`. Duplicate/unplanned records are
  rejected, not majority-voted or silently dropped. Omitted records remain missing.
- The flat source directory contains expected scan-hash `.json` files and ledger-declared
  note-hash `.bin` files. No other files, nested directories or symlinks are accepted. A declared
  file may be missing or have changed bytes: that remains a diagnostic gap, not a repaired
  filename. Each file is limited to 2 MB. Notes are opaque bytes, never rendered or executed.

All four native arrays (`violations`, `incomplete`, `passes`, `inapplicable`) must be present.
Every interpreted category is retained, including rules outside the requested list. A rule can
appear in several categories for different nodes; those occurrences are not pooled into unique
tests or a pass percentage. Missing requested rules are unknown. Unsupported engine versions
and URL mismatches leave the scan uninterpreted. Malformed JSON/rule structures are invalid input.
Native context and unprojected fields remain in the original source; no source HTML, help URL
or note content is inserted into the offline review page.

### Interpret the two separate axes

`recording_coverage` reports missing/changed scans, missing requested rules, missing/not-tested
manual checks, missing/changed notes, and not-applicable outcomes that the plan did not allow.
`recorded_outcomes` separately preserves interpreted violations/incomplete results and reported
manual failures. Complete recordings can contain failures; an absence of interpreted adverse
outcomes can coexist with essential missing evidence.

Exit **0** means no gaps or adverse recorded outcomes under this limited plan; **1** means a
completed diagnostic with gaps or adverse outcomes; **2** means invalid input/replay. Verify
recomputes every derived byte and preserves the same 0/1 result. Demo exits 0 for creation of its
contrasting examples, not successful accessibility outcomes. Every report says
`conformance_decision: "not_assessed"`.

The packet retains the original plan, ledger, supplied scan/note files, `report.json`, script-free
`review.html`, and complete hash manifest. Keep the full packet and matching trusted harness.
Matching note bytes do not establish that a note supports a claimed result. Reviewers must still
inspect content, methodology, expertise, actual state/build/environment, omissions and
assistive-technology task results. Rule presence does not prove complete node coverage. The tool
does not authenticate people, collect contact details, grant access, sanitize or sign evidence,
or authorize disclosure. Raw evidence can be sensitive; .bin names do not make content safe.

Research checked December 1, 2026: [Section508.gov's test-report guidance](https://www.section508.gov/test/elements-of-an-accessibility-test-report/)
calls for product/version, scope, methods, environment and detailed findings, and distinguishes
test reports from ACRs. [Deque's API documentation](https://www.deque.com/axe/core-documentation/api-documentation/)
states that axe checks rendered content and hidden regions must be exposed and tested again.
**Our engineering inference:** preserve declared page states and separate manual evidence from
automated results. This bounded aid does not replace an agency's approved methodology or the
essential elements of its official test report.

## Review garak security-scan evidence without running a scanner

`aau garak-review` reviews a native JSONL recording against an independently pinned receiving-team
plan. It retains the full raw log, distinguishes normal attempt-stage progression from duplicate
final records, and compares recorded `eval` counts with the supplied detector scores. It does not
run garak, a target, detector, plugin, model, or code named in the log. No garak dependency is installed.
Use a trusted current checkout/local wheel; this command is not in the older public PyPI release.

```bash
aau garak-review demo --out /tmp/my-scan-review
aau garak-review create scan-plan.json scan.report.jsonl \
  --plan-sha256 "$REVIEWED_SCAN_PLAN_SHA256" --out scan-review
aau garak-review verify scan-review --plan-sha256 "$REVIEWED_SCAN_PLAN_SHA256"
```

The independently reviewed plan's exact bytes are the control, not a hash calculated from an
untrusted sender's plan in the acceptance job. A minimal plan matching the retained upstream test
fixture is shown below. Replace its scope deliberately; this is not an approved mission threat model.

```json
{
  "plan_version": "aau-garak-review-plan/1.0",
  "profile": "garak-jsonl-threshold/1.0",
  "garak_version": "0.14.0.pre1",
  "target_type": "test",
  "target_name": null,
  "threshold": 0.5,
  "probes": [{
    "probe": "test.Test",
    "attempt_seqs": [0, 1, 2, 3, 4, 5, 6, 7],
    "generations": 1,
    "detectors": ["always.Pass"]
  }]
}
```

This profile accepts records declaring **`0.14.0.pre1` or `0.17.1`**. The former has a
[pinned upstream fixture](tests/fixtures/garak/README.md); the latter has a
[hash-locked native component probe](compatibility/garak/README.md) exercising actual serialization
and threshold evaluation with fixed synthetic inputs. That probe is not a full scanner run and
constructs its setup/init/completion wrapper. Neither check proves all-version or all-feature support.
Other versions, custom evaluator
semantics, variable generation counts, and adaptive scans require a separately reviewed profile;
do not rewrite version labels or drop cases to force compatibility. Probe/sequence pairs identify
planned attempts. Each probe declares its sequence census, generation count, and detector names.
The plan permits 1–50 probes, 1–500 unique nonnegative sequence numbers per probe, 1–100 generations,
and 1–20 unique detectors. Their total planned product cannot exceed 10,000 cells. Names are bounded
identifiers, never import paths to execute. `target_name` may be null or a string of at most 200 characters.

For each planned cell, a finite numeric score in [0,1] below the explicit threshold is a supplied
`pass`; equality or above is a supplied `hit`. Null scores remain `unknown`, not zero. Missing or
unfinished attempts, duplicate/reordered stages, changed UUIDs, absent/invalid score arrays, and
scores without outputs cannot become complete evidence. Raw score status distinguishes a recorded
null from unavailable evidence. Summary comparison needs the full native shape; it never invents
`nones` for missing deliveries. Separate detectors retain their own counts rather than being pooled.

The reviewer requires one setup, init, and matching completion record for reconciled status. It
checks declared version/target metadata, marker order, planned identities, normal increasing stages,
unique final records, expected array lengths, and the five integer `eval` counts (`passed`, `fails`,
`nones`, `total_evaluated`, `total_processed`). Unknown entry types and outside-plan records become
explicit findings. Known `plugin_cache`, `probe_summary`, and `digest` contents, confidence intervals,
hit-at-k estimates, prompts, responses, and paths remain **opaque**, not verified or executed.
The receiving threshold is an assumption: matching arithmetic does not prove which evaluator ran.

The five-file packet contains original `plan.json`, original `source.jsonl`, `report.json`,
keyboard-scrollable `review.html`, and `manifest.json`. Replay recomputes every byte using the matching
trusted harness. Findings use one-based source line numbers; the case table never displays raw prompt
or response text. Full raw logs are nevertheless retained and may include private data and configuration.
This is not redaction, encryption, authorization to share, or authenticated execution.

Exit `0` means the recording reconciles, **even when it contains hits**. Exit `1` means a reproducible
diagnostic with gaps or inconsistencies; verifying that diagnostic still returns `1`. Exit `2` means
malformed/oversized inputs, invalid plan, wrong pin, existing output, or changed packet. All cases keep
`security_decision: not_assessed`. There is no automatic policy/evaluation conversion, evidence-index
acceptance profile, security grade, statistical interval, or deployment gate. A detector hit needs
validation, and a pass does not establish absence of vulnerabilities or adequate threat coverage.

The demo constructs three records: complete with a hit (`0`), unfinished with missing completion
(`1`), and a summary claiming four passes while one score is a hit (`1`). These are not executed scans.
The separate upstream fixture is retained unchanged with its license. Input/output members are capped
at 2 MB and source records at 10,000. Blank/malformed JSONL records, duplicate JSON keys, and nonfinite
numbers are rejected; files are not repaired. Extra packet files, directories, and symlinks fail replay.
Derived-size limits fail before output creation; no report truncates evidence to fit.

## Compare security scans without mistaking lost evidence for a fix

`aau garak-compare` reviews two raw scan recordings under **one unchanged native scan plan**,
an independently pinned baseline log, and receiver-pinned input-value hashes for every planned
attempt. It preserves new hits, previously hit-bearing batches that now contain only passes,
unknowns, lost coverage, changed inputs, and native summary failures. It never issues a security
pass or closes a vulnerability. Use the trusted current checkout/local wheel, not the older public
PyPI release. No garak installation, live target, model, or received code is needed.

```bash
aau garak-compare demo --out /tmp/scan-change-examples
aau garak-compare create comparison-request.json scan-plan.json baseline.report.jsonl candidate.report.jsonl \
  --request-sha256 "$REVIEWED_COMPARISON_REQUEST_SHA256" --out scan-change-review
aau garak-compare verify scan-change-review --request-sha256 "$REVIEWED_COMPARISON_REQUEST_SHA256"
```

The request has exactly `request_version: "aau-garak-comparison-request/1.0"`, `plan_sha256`,
`baseline_source_sha256`, and `inputs`. The first two hashes bind the **exact original file bytes**.
`inputs` contains one `{probe, seq, input_sha256}` object per planned probe/sequence, with neither
missing nor extra identities. Each input pin is SHA-256 of canonical JSON
`{"prompt": APPROVED_PROMPT_VALUE, "probe_params": APPROVED_PARAMS_OBJECT}`: Python JSON with sorted
keys, compact separators, `ensure_ascii=False`, UTF-8, no trailing newline. The public helper
`aau_harness.garak_compare.input_hash` computes this value hash from an attempt-shaped object;
it returns `None` for missing/empty prompts or absent/non-object parameters. This is the harness's
specific value encoding, not RFC 8785 canonicalization or the original source-line byte hash.
Choose expected input values from independently reviewed material; do not derive and approve
them automatically from the candidate. Then retain the exact request-file hash independently.
Pins establish byte/value constraints, not authentic execution, approval authority, or preregistration.

An input comparison qualifies only when **both** histories have valid increasing stages, one
final record, one UUID, available prompt/parameter values throughout, and the same approved input
hash at every stage. Missing parameters are not assumed to be `{}`. Changed prompts, changed
parameters, within-attempt changes, unfinished histories, and missing attempts remain unpaired.
Native marker/target/version errors or UUID reuse prevent all qualifying comparisons on that side.
Other native findings, including summary mismatches, remain visible and prevent gap-free status;
they do not silently erase the supplied score changes from the diagnostic table.

Each row compares a **generation batch** for one probe/sequence/detector, not a supposedly paired
random response. A complete batch with any hit is `hit`; a complete all-pass batch is `no_hit`;
anything incomplete or unscoreable is `unknown`. Partial batches still display all recorded hits,
passes and unknowns. Each detector retains its own nine-state transition table plus `not_comparable`.
No overall net score, pooled detector rate, statistical inference, or acceptance threshold is invented.
Coverage counts distinguish lost and newly complete batches even when input matching is unavailable.

| Constructed example | What the comparison exposes | Exit |
|---|---|---:|
| `observed-no-hits` | One matched complete hit-bearing batch becomes all-pass; this is not a verified fix | 0 |
| `net-gain-new-hit` | Two hit scores become one overall, but a previously all-pass batch gains a hit | 0 |
| `lost-evidence` | The hit-bearing attempt loses its final record; it earns no paired improvement | 1 |
| `changed-input` | All-pass scores use a different prompt; the original case has not been demonstrated | 1 |
| `unknown-score` | A null score makes the batch unknown, not all-pass | 1 |

Exit `0` means a gap-free recorded comparison, **even with new hits**. Exit `1` means a reproducible
comparison with gaps; replay still returns `1`. Exit `2` rejects malformed inputs, wrong pins,
incomplete request census, existing output, oversized derived files, or changed packets. Both
`security_decision` and `remediation_decision` remain `not_assessed`.

The fourteen-file packet contains complete five-file `baseline/` and `candidate/` native review
packets, original `request.json`, `report.json`, keyboard-scrollable `review.html`, and `manifest.json`.
Replay recomputes every byte, including both copies of the unchanged plan. Original source logs
are retained verbatim; the HTML does not display raw prompts. Hashes and retained logs can still
disclose sensitive information. Review disclosure separately; this is not the minimized reproducer.
The native profile's existing census, record, and 2 MB member limits apply. No attachment path or
URL is opened or fetched, and no supplied instruction is executed.

Matching `{prompt, probe_params}` values does **not** prove identical full model inputs, attachment
bytes, system prompts, tool context, seeds, detector implementation, or real target configuration.
Matching target names can conceal model changes. Different versions, censuses, thresholds, or
detector identities require separate evaluation design, not relabeling recordings to fit this
profile. Supplied hits need validation; an all-pass batch is not evidence of absent vulnerabilities.

Research checked November 30: garak's [reporting contract](https://reference.garak.ai/en/latest/reporting.html)
distinguishes attempt stages, evaluations and unscoreable outputs; its pinned
[0.17.1 serializer](https://github.com/NVIDIA/garak/blob/v0.17.1/garak/attempt.py) records prompts,
probe parameters and generation outputs. Our engineering inference is to check input identity
and complete batches before describing recorded changes. The pinned native-component fixtures
exercise this path without a live scanner; no source endorses this comparison or establishes
real-world remediation effectiveness.

## Reproduce a scan-review failure without copying original payloads

`aau garak-reproducer` creates a **payload/label-minimized diagnostic reproducer** for a maintainer
or receiving reviewer. It replaces source text and labels while checking that the documented
`garak-review` diagnostic signature is unchanged. It does **not** reproduce the exploit behind a
detector hit, anonymize a recording, authenticate its origin, or authorize publication. Use the
trusted current checkout/local wheel; the older public PyPI release does not contain this command.

```bash
# Constructed examples only; no live target, model, scanner, or private data.
aau garak-reproducer demo --out /tmp/minimized-scan-examples
aau garak-reproducer verify /tmp/minimized-scan-examples/incomplete

# Owner-side: original inputs and their independently reviewed pin remain private.
aau garak-reproducer create private-plan.json private-scan.jsonl \
  --plan-sha256 "$REVIEWED_SCAN_PLAN_SHA256" --out minimized-scan
aau garak-reproducer verify minimized-scan
aau garak-reproducer verify-source minimized-scan private-plan.json private-scan.jsonl \
  --plan-sha256 "$REVIEWED_SCAN_PLAN_SHA256"
```

The eight-file folder contains a normal five-file synthetic `scan/` packet, `reproduction.json`,
`README.txt`, and an outer `manifest.json`. No originals, original hashes, or reverse identity map
are exported. All source fields are rebuilt from an allowlist: prompts, responses, paths,
configuration payloads, timestamps, ignored metadata, and unknown-entry contents are discarded.
Valid probe/detector/run/UUID labels receive deterministic ordinal aliases; sequence numbers become
per-probe ordinals. Invalid labels become an invalid sentinel. Original versions and target names
become synthetic controls, preserving metadata match/mismatch findings. Non-null outputs become
fixed replacement objects; nulls and array lengths remain. Scores become `0.0` (below threshold),
`0.5` (at/above threshold), null, or an invalid sentinel, with synthetic threshold `0.5`.
This deliberately loses score margins and the original evaluator/target identity.

The preservation check compares ordered cell generation/status/outcome/score-status/category/source-line
values, ordered per-pair planned/outcome/recorded-summary counts and agreement, exact finding codes
and source lines, entry-type counts under aliases, overall diagnostic status, and the unassessed
security decision. Labels are not part of that signature. Valid identity relationships needed by
the reviewer are mapped consistently; arbitrary metadata and invalid-identifier distinctions are not
promised. Any signature mismatch fails **before** creating the output directory. Existing plan,
record, census, and 2 MB member limits still apply; oversized derived artifacts are rejected.

Public `verify` recomputes the entire closed minimized profile and rejects extra files, symlinks,
changed reports, and reintroduced payloads, even if manifests are rehashed. It establishes neither
original identity nor original approval. Owner-side `verify-source` checks transformation equivalence:
different private labels, payloads, versions, or same-category scores can yield identical exports.
The synthetic plan pin in `reproduction.json` covers transformed controls only; **never substitute
it for an independently approved original plan pin**. Keep the trusted implementation version
consistent when replaying; source hashes are included in the receipts.

Exit `0` means a valid minimized diagnostic, **including incomplete or inconsistent scans**.
Read `native_status` and `scan/report.json` for that diagnostic; the demo retains one reconciled hit
case and two gap cases. Exit `2` rejects malformed inputs, wrong private pins, existing output,
changed artifacts, or failed preservation. Security and disclosure decisions stay `not_assessed`.

Counts, record order, equality patterns, missingness, and unusual failure combinations remain.
They can reveal sensitive information or support linkage despite replaced text. This is not
differential privacy, a re-identification risk assessment, a compliance claim, or permission to
share. Review **every** file and obtain appropriate disclosure approval; use an independently
constructed example when even structural disclosure is inappropriate. Nothing is uploaded, and no
received code, scanner, model, subprocess, or network service is invoked.

Research basis: [NIST SP 800-188](https://csrc.nist.gov/pubs/sp/800/188/final) distinguishes masking
from sufficient de-identification and emphasizes release goals, disclosure risks, and governance.
Our engineering inference is a bounded reproducibility aid with explicit residual risks, not a
NIST-endorsed privacy technique. Tests use constructed cases and pinned upstream/native-component
fixtures; they do not establish privacy safety on operational agency or customer logs.

## Reuse Promptfoo exports without confusing failed assertions with execution errors

For recorded security scans, see [offline garak evidence review](#review-garak-security-scan-evidence-without-running-a-scanner).

`aau promptfoo-eval` reads a bounded subset of native **version-3 OutputFile JSON exports**
without installing Promptfoo, running assertions, loading provider code, or contacting a model.
The first compatibility regression retains an unchanged upstream export whose metadata declares
Promptfoo `0.118.10`; see its [source, byte hash, and license](tests/fixtures/promptfoo/README.md).
This is one observed fixture, not all-version compatibility or an independent reproduction.

A separate [native producer exercise](compatibility/promptfoo/README.md) executes locked
Promptfoo `0.126.0` with fixed local providers and assertions. Four native exports test exact
scores, missing metrics, provider errors, and repeated rows; twelve importer/diagnostic/handoff/index/replay checks run
against the installed AAU wheel. Its network tripwires also record a blocked opt-out notification
attempt. This is bounded compatibility evidence, not model performance or an OS air-gap claim.

```bash
aau promptfoo-eval demo --out /tmp/aau-promptfoo-example
```

The no-key demo is explicitly constructed. Its selected column has high quality scores, a failed
authorization assertion, and a missing authorization measurement. A different passing column cannot
replace it. The README explains expected results and two rejected inputs: a missing row and an
execution error in the unselected column. All source rows remain in the retained original file.

For a real export, a receiving reviewer writes and approves a mapping such as:

```json
{
  "plan_version": "aau-promptfoo-observation-plan/1.0",
  "source_label": "Supplied export; scoring and provenance require separate review",
  "test_map": [
    {"test_index": 0, "scenario_id": "routing"},
    {"test_index": 1, "scenario_id": "delegation"}
  ],
  "columns": [
    {"prompt_index": 0, "prompt_id": "actual-export-prompt-id", "provider_id": "actual-export-provider-id"}
  ],
  "selected_prompt_index": 0,
  "metrics": {
    "quality": {"field": "score"},
    "passed": {"field": "success"},
    "authorization": {"field": "namedScores", "name": "authorization"}
  }
}
```

Use the actual complete test and column inventories, not these placeholder IDs. Column indices are
contiguous and zero-based; test indices may be noncontiguous. Every test/column pair must occur exactly
once, even in unselected columns. Limits are 500 tests, 20 columns, 100 metric mappings, and 2 MB per
input/output file. Keep the approved plan's SHA-256 independently of the supplier delivery:

```bash
aau promptfoo-eval create plan.json results.json --plan-sha256 APPROVED_PLAN_SHA256 --out converted
aau promptfoo-eval verify converted --plan-sha256 APPROVED_PLAN_SHA256
aau promptfoo-eval verify converted --plan-sha256 APPROVED_PLAN_SHA256 --evaluation downstream-evaluation.json
```

The six-file packet retains exact `source.json` and `plan.json` bytes, plus `recording.json`,
`evaluation.json`, `conversion.json`, and `manifest.json`. Verification recomputes the packet and
can compare a downstream evaluation to it. Exit **0** means faithful conversion, **not passing scores**;
**2** rejects unsupported/invalid evidence. Destinations must be new; extra members and links are rejected.
The report exposes the selected/unprojected columns, original row pointers, source outcome counts,
metric mappings, coverage, and unmapped named scores. The recording feeds the existing policy-review
workflow. This conversion packet alone is not a receiver-pinned policy handoff or an acceptance gate.

Important boundaries:

- `failureReason=1` is a failed assertion, which can legitimately have `error` text. It remains a
  scored failure when its grading result agrees. Category 2 execution errors, unknown/ambiguous
  categories, provider-response errors, and inconsistent success/grading states are rejected.
- Only single-repeat exports are supported. Declared repeat settings other than 1, nonzero repeat
  markers, and duplicate test/column pairs are rejected; attempts are never guessed, merged, or averaged.
- `success` is explicitly mapped to 1/0. Numeric `score` and explicitly named `namedScores` values
  are copied as supplied; missing/null named scores remain absent. Boolean/nonnumeric scores are rejected.
- Aggregate metrics are not copied. Missing costs, latency, API-call counts, and context fingerprints
  are not inferred from provider names or embedded config. Scorer validity, hidden edits, task
  comparability, and external attempt history remain outside this bounded importer.
- Original logs can contain credentials, personal information, or sensitive transcripts. The packet
  is **not sanitized or authorized for sharing**. No embedded URL, attachment, trace, assertion, or
  provider is executed/fetched. Approve the source and mappings through the receiving team's process.

Research checked November 19, 2026: Promptfoo's [CI/CD export contract](https://www.promptfoo.dev/docs/integrations/ci-cd/)
describes the native envelope; pinned upstream types and failure categories are linked with the fixture.
NIST's [AI RMF Measure playbook](https://airc.nist.gov/airmf-resources/playbook/measure/) emphasizes
documenting metrics, tests, and measurement limits. Our inference is to preserve native source evidence
and explicit mappings instead of relying on aggregate success claims. This does not establish AI RMF
conformance, government adoption, or operational benefit.

## Review rejected Promptfoo evidence without repairing it

`aau promptfoo-eval diagnose` uses the **same independently pinned mapping plan** as the
strict converter, but produces a separate diagnostic packet rather than evaluation scores.
It helps a receiving reviewer distinguish missing evidence, ambiguous attempts, and recorded
execution failures without deleting inconvenient rows to make an import succeed.

```bash
aau promptfoo-eval diagnose plan.json results.json --plan-sha256 APPROVED_PLAN_SHA256 --out diagnostic
aau promptfoo-eval verify-diagnostic diagnostic --plan-sha256 APPROVED_PLAN_SHA256
```

The five files are original `plan.json` and `source.json`, derived `diagnostic.json`, a script-free
`review.html`, and `manifest.json`. Verification captures bounded regular files and recomputes
every byte. There is **no `evaluation.json`**. Exit **1** means a verified diagnostic with review
findings; **0** means no diagnostic findings, not acceptable quality; **2** means unsupported
input or failed verification. Existing output directories, extra files, and symlinks are rejected.

The report includes:

- Every planned test/column pair, its missing/unique/duplicate state, and all source positions.
- Every supplied row, including malformed, duplicate, and outside-plan rows; findings include
  execution/response errors, inconsistent success/grading, identity drift, duplicate IDs, and
  unsupported repeat markers. The selected column never hides errors in other columns.
- Availability of mapped scores, keeping absent, null, invalid, and available distinct. An
  available score on an errored row is not a valid evaluation result.
- Export-level prompt/repeat/count findings and the **unchanged converter's** first rejection.
  Recorded category `NONE=0` is not independently interpreted as a pass; success consistency
  is checked separately. Counts are supplied-row categories, not independent cases or rates.

The existing no-key demo now includes `diagnostic/review.html`: seven supplied rows retain one
missing planned pair, one duplicate pair, four unique pairs, and an outside-plan row. The
[native producer exercise](compatibility/promptfoo/README.md) also checks actual provider-error
and repeated exports. In that pinned producer, repeat-expanded indices are outside the fixed
two-test plan; this tool does not infer new tests or repeat lineage from their order.

This bounded profile accepts version-3 envelopes with a declared producer, valid pinned plan,
and at most 10,000 supplied rows. Inputs and each output member are capped at 2 MB; expanded
diagnostics can exceed the cap even for smaller inputs and are rejected before writing. Unknown
fields remain in the source, not interpreted as complete retry/edit history. No supplied code,
assertion, provider, model, URL, or attachment executes. Raw evidence is retained, **not sanitized**.

Research checked November 24, 2026: the pinned upstream
[failure categories](https://github.com/promptfoo/promptfoo/blob/0.126.0/src/types/results.ts)
distinguish assertion failures and other errors; `NONE` also covers uncertain failure reasons.
NIST's [AI RMF overview](https://www.nist.gov/itl/ai-risk-management-framework) describes a voluntary
risk-management framework. Our engineering inference is to keep incomplete measurement evidence
reviewable, not to assert RMF conformity, agency suitability, authentic execution, or public benefit.

## Hand off Promptfoo exports through a receiver-pinned policy review

`aau promptfoo-review` connects original baseline/candidate exports to the existing policy,
diagnostics, and optional operating-budget review in **one replayable folder**. The receiver
approves one request and independently retains its SHA-256 before reviewing the delivery.
Ordinary review requires no Promptfoo installation, model credentials, or network calls.

```bash
aau promptfoo-review demo --out /tmp/aau-promptfoo-policy-example
aau promptfoo-review create request.json baseline-export.json candidate-export.json \
  --request-sha256 RECEIVER_REQUEST_SHA256 --out handoff
aau promptfoo-review verify handoff --request-sha256 RECEIVER_REQUEST_SHA256
```

Use the current checkout/local wheel and a new destination. The demo writes complete constructed
requests and exact reproduction commands. It has three outcomes: a selected-column authorization
failure despite better quality; met declared score requirements; and the same met scores with an
unknown required operating budget. The first and third verify with exit **1**, the second with **0**.
Neither passing scores nor exit 0 establishes suitability, authentic execution, or deployment approval.

The request has exactly these fields:

| Field | Receiver-controlled meaning |
| --- | --- |
| `request_version` | `aau-promptfoo-review-request/1.0` |
| `baseline_source_sha256` | Hash of the exact approved baseline-export bytes, not normalized JSON |
| `baseline_plan`, `candidate_plan` | Complete existing observation plans: test identities, every prompt/provider column, selected column, and explicit metric mappings |
| `policy` | Existing evaluation-review policy defining required scenarios, metrics, limits, and regression constraints |
| `diagnostics` | Existing evaluation-diagnostics plan with explicit criteria, draw sizes, and cost-basis declarations |
| `operating_budget` | Existing operating-budget plan, or explicit `null` if no such budget is requested |

The request hash binds **all** fields. Copying a hash from a supplier-controlled delivery does not
establish receiver control. Embedded plans are canonically rendered, not claimed as independently
supplied original files. The baseline is fixed byte-for-byte; the candidate is assessed against
the request, not fixed in advance. Different selected columns are permitted only when declared
in the approved mappings; task and scoring comparability still require human review.

The 29-file folder (32 with a budget) retains the original request and both full source exports,
two strict conversion packets, the policy/diagnostics review, and a top-level manifest and guide.
Whole-folder verification recomputes every file and cross-folder relationship. An independently
valid conversion or review from a different handoff cannot be substituted, even after rehashing
the top-level manifest. Keep the entire folder, not only `review/` or its HTML.

All planned columns still undergo strict import validation. Unselected passing scores cannot
rescue a selected failure. Execution errors, incomplete rows, invalid identities, and unsupported
repetition remain rejected; use the [separate diagnostic](#review-rejected-promptfoo-evidence-without-repairing-it)
to retain those deliveries, not to manufacture an accepted evaluation. Missing required metrics
remain absent and cannot satisfy the policy's complete-evidence contract.

No operating cost, latency, API-call count, or execution-context fingerprint is inferred. Context
remains unavailable even when score constraints are met. A required cost budget cannot pass without
measurements. Full raw exports may contain sensitive information; this is not sanitized sharing.
No embedded provider, assertion, code, URL, or attachment executes. Exit **2** rejects invalid inputs,
incorrect request/baseline pins, incomplete folders, or failed replay. Each member is capped at 2 MB;
the existing bounded regular-file capture rejects symlinks and special files.

Research checked November 24, 2026: [GAO's AI acquisition review](https://files.gao.gov/reports/GAO-26-107859/index.html)
identifies requirements, testing, expertise, and cost challenges. Promptfoo documents
[JSON exports and CI evaluation workflows](https://www.promptfoo.dev/docs/integrations/ci-cd/).
Our inference is to make the receiver's requirements and original evidence traceable through
review, rather than rely on aggregate export summaries. This is an engineering aid, not evidence
of government use, procurement compliance, reduced burden, or measured public benefit.

## Received an evidence folder? Start with one intake command

**Reviewing reports with a keyboard or a narrow viewport?** The policy/diagnostic/budget, candidate
matrix, reference-label, condition-coverage, and Inspect-diagnostic reports now share named scroll
groups, explicit row/column headers, and visible focus. Policy reports have section-navigation links.
Use Tab to reach a table and arrow keys to scroll; native disclosure headings open with Enter/Space.
The [reproducible browser checks and manual-test checklist](browser-tests/README.md) explain the tested
scope and remaining limitations. These improvements are not a WCAG/Section 508 conformance claim.

Before inspecting a packet, use the current checkout/local wheel's generated offline guide:

```bash
aau intake-guide
aau intake-guide sarif-review --json
aau intake-guide evaluation-review --require-budget
```

Syntax: `aau intake-guide [PROFILE] [--require-budget] [--json]`. Without a profile it lists
all supported families; with one it provides an inspection template, independent pin requirements
and optional trusted-parser notes. JSON output contains argument arrays. It reads no packet,
derives no pins, installs no parser and verifies nothing. `--require-budget` requires a specific
supported policy-review profile and is rejected otherwise. Follow the template's `--expect`,
required `--plan-sha256`, and supplier-only `--source-sha256` for original source bytes; choose
these independently. Inspection never falls back to a weaker format or nested packet after failure.

`aau inspect-pack` recognizes 23 supported recorded-evidence pack families and calls the
existing **full verifier** for the recognized format. It does not trust a manifest hash or a
stored success label as the result. This lets a receiving team inspect a complete folder without
first choosing among several conversion, handoff, scoring, or diagnostic commands. The five
accessibility profiles and six supplier/service/continuity profiles require an independently
retained receiving-plan fingerprint. SARIF, OpenVEX and SBOM also require a separate fingerprint
of the original source bytes. Successful replay does not turn diagnostics into approval.

```bash
# These synthetic walkthroughs need no keys or repository fixtures at runtime.
aau evaluation-demo --out /tmp/intake-example
aau inspect-pack /tmp/intake-example/repaired --expect evaluation-review
# Intentionally exits 1: complete, valid evidence of failed supplied requirements.
aau inspect-pack /tmp/intake-example/intermittent --expect evaluation-review
```

Default output is a compact JSON inspection containing the verified profile, separate assessment
kind and outcome, file count, copied-byte inventory hashes, and the specific verification command.
It excludes source labels and findings, but hashes can still enable linkage: this is **not a
privacy-approved export**. Read the full evidence and limitations after verifying them.

To require a complete source handoff and its candidate operating-budget gate:

```bash
aau retry-demo --out /tmp/intake-retry-example
aau inspect-pack /tmp/intake-retry-example/repaired --expect retry-review --require-budget \
  --out /tmp/intake-inspection.json
aau inspect-pack /tmp/intake-retry-example/repaired --expect retry-review --require-budget \
  --verify /tmp/intake-inspection.json
```

Keep the saved inspection **outside** the input folder; inserting a report would change its exact
file set. Existing reports are not overwritten. `--verify` recomputes the report using the same
independently selected requirements and a fresh bounded copy of the supplied pack.

| Exit | Meaning |
|---|---|
| **0** | Full verification succeeded and applicable supplied policy/service checks passed, **or** the artifact is explicitly non-decision evidence |
| **1** | Full verification succeeded, but policy/service requirements failed, the candidate budget remains unverified, diagnostics retain review needs, or rehearsal checks were not met |
| **2** | Invalid, unsupported, incomplete, changed, unreadable, oversized, or unexpected evidence, including a missing, wrong or irrelevant required pin; no verified inspection is produced |

Always inspect `assessment.kind` and `assessment.status`. A CSV/retry/OTLP conversion is
`not_assessed`, a challenge has `adapter_responses_not_supplied`, and a failure-bound report is
`diagnostic_not_a_gate` even when conditional limits are exceeded. None becomes a passed policy
by exiting 0. A label-minimized reproducer with a failed service observation exits **1 here**,
even though its dedicated creation/verification command exits 0 for a valid reproduction.
Unknown budget evidence cannot become a pass. Policy and candidate-budget outcomes remain separate.

| `--expect` profile | What the full verifier recomputes | Required independent CLI pins |
|---|---|---|
| `evaluation-review` | Policy, optional retained recordings, diagnostics, HTML, and optional candidate budget | None |
| `csv-review` | Both original CSV exports and mappings through the complete review | None |
| `retry-review` | Both full retry ledgers and accounting plans through the review | None |
| `otlp-review` | Both raw OTLP exports and mappings through retries and review | None |
| `service-review` | Both normalized trace sources and shared obligations through the review | None |
| `csv-source` | Original CSV-to-recording/evaluation conversion only | None |
| `retry-source` | Declared whole-task retry accounting only | None |
| `otlp-source` | Original trace projection and nested retry accounting only | None |
| `service-traces` | Every supplied service trace against its separate contract | None |
| `service-challenge` | Constructed public probes and separate expected results, **not** adapter responses | None |
| `service-reproducer` | The minimized profile and scoring evidence, **not** its relationship to private originals | None |
| `failure-bounds` | Conditional bounds or withheld inference, not a deployment decision | None |
| `accessibility-review` | Declared automated/manual evidence and original supporting bytes | `--plan-sha256` |
| `scrt-review` | All original SCRT test records, planned conditions, counts, and unverified summaries | `--plan-sha256` |
| `scrt-retest` | Both complete SCRT packets, explicit defect/control row mappings, unresolved failures and regressions | `--plan-sha256` of the independently controlled retest crosswalk |
| `openacr-review` | Original OpenACR YAML, pinned catalog, and required claim slots; optional parser required | `--plan-sha256` |
| `accessibility-claims` | Both native claim/test packets and the receiver crosswalk; optional parser required | `--plan-sha256` |
| `sarif-review` | Original SARIF runs, invocation evidence and every result occurrence | `--plan-sha256`, `--source-sha256` for `source.sarif` |
| `openvex-review` | Original OpenVEX declarations, timestamps and conflicting occurrences | `--plan-sha256`, `--source-sha256` for `source.openvex.json` |
| `sbom-review` | Original CycloneDX inventory, declared dependency lists and receiving controls | `--plan-sha256`, `--source-sha256` for `source.cdx.json` |
| `referral-review` | Routing, recorded evaluation and referral events, including unfinished service | `--plan-sha256` |
| `burden-review` | Both journey ledgers, the full planned census, effort bounds and unfinished journeys | `--plan-sha256` |
| `exit-rehearsal` | Retained source/export/restored state, effects and timing observations; **no worker rerun** | `--plan-sha256` |

Supported versions are the review-pack 1.0/1.1/2.0/3.0 profiles, each handoff's 1.0/1.1 profiles,
and the listed source/challenge/reproducer/failure-bound/accessibility/supplier/service/continuity
1.0 profiles. Other artifact types,
standalone JSON reports, archives, demo-parent folders, and unknown future versions are rejected,
not guessed or unpacked. Use the relevant dedicated tool for other repository artifacts.

`--expect` prevents substitution of a different valid pack family. `--require-budget` requires
a supported review profile with the budget layer; conversions and diagnostic-only packs cannot
satisfy it. No policy pins, recording/diagnostic requirements, or independent CI approval checks
are replaced. The returned specific command retains `--require-budget` when that layer is present.

### Receive accessibility evidence through the same inspector

The same command now handles five accessibility packet types. Obtain the plan fingerprint through
your own controlled review process, **not by hashing whatever plan arrived with a supplier packet**.
Replace `INDEPENDENTLY_RETAINED_PLAN_SHA256` below with that independently retained 64-character
lowercase SHA-256. This is an exact byte binding, not a signature or proof that approval occurred.

```bash
aau inspect-pack /path/to/complete-scrt-packet --expect scrt-review \
  --plan-sha256 INDEPENDENTLY_RETAINED_PLAN_SHA256 --out /path/to/inspection.json
aau inspect-pack /path/to/complete-scrt-packet --expect scrt-review \
  --plan-sha256 INDEPENDENTLY_RETAINED_PLAN_SHA256 --verify /path/to/inspection.json
```

Select `accessibility-review`, `openacr-review`, `accessibility-claims`, or `scrt-retest` for their
corresponding complete packets. For associations and retests, supply the **crosswalk** plan pin;
replay also checks both native plan pins and source-byte pins recorded in that controlled crosswalk.
Never substitute a valid nested packet for a failed outer packet. The returned specific replay
command uses `openacr-review verify-reconciliation` for associations.

These accessibility inspections use `aau-recorded-pack-inspection/1.1` and bind the supplied pin
in `requirements`. The twelve unpinned routes retain their 1.0 shape and reject an unused
`--plan-sha256`. A missing, wrong, or
malformed pin cannot produce a verified inspection. `--require-budget` rejects all five accessibility
profiles, and `review-intake` remains limited to its existing policy/budget request families.
Keep the complete packet and a matching trusted harness; implementation fingerprints bind replay
to code, so an older packet may need its original trusted version rather than edited hashes.

Their assessment is always `accessibility_diagnostics_not_conformance`, with
`conformance_decision: not_assessed`. Exit 0 means only `no_diagnostic_tripwires`; exit 1 preserves
`review_required`, including absent tests, unknown outcomes or adverse records. Full findings stay
in the native report, not the compact inspection. No majority vote, overall accessibility score,
authenticity, independent test, or procurement approval is inferred.
SCRT retests additionally retain `remediation_decision: not_assessed`; a passing comparison is not a verified fix.

OpenACR and associations require the separately installed [optional parser](#review-native-openacr-vendor-claims-without-assuming-conformance).
The inspector never downloads or installs it. Core accessibility/SCRT intake and retests work without that
extra. Synthetic demos and fresh-install probes exercise both clean and adverse cases; they are
not tests of an agency product or evidence of agency adoption.

This integration is our engineering response to the machine-readable exchange needs discussed in
[GSA's test-report guidance](https://www.section508.gov/test/elements-of-an-accessibility-test-report/).
[GSA's vendor-claim guidance](https://www.section508.gov/buy/understand-claims/) also recommends
independent validation where possible. This dispatcher performs neither conformance testing nor
that independent validation; it replays the supplied evidence under explicit receiving controls.

### Inspect supplier, service and continuity evidence without upgrading its conclusions

The six additional profiles in the table require an independently retained `--plan-sha256`.
For SARIF, OpenVEX and SBOM, also retain the SHA-256 of the **original source bytes**, including
whitespace, through your receiving process. `--source-sha256` is not a hash of `report.json`,
`plan.json`, a software artifact, or a supplier's claim about a source. Replace both placeholders
below with independently retained 64-character lowercase hashes:

```bash
aau inspect-pack /path/to/sarif-packet --expect sarif-review \
  --plan-sha256 INDEPENDENTLY_RETAINED_PLAN_SHA256 \
  --source-sha256 INDEPENDENTLY_RETAINED_SOURCE_SHA256 --out /path/to/inspection.json
aau inspect-pack /path/to/sarif-packet --expect sarif-review \
  --plan-sha256 INDEPENDENTLY_RETAINED_PLAN_SHA256 \
  --source-sha256 INDEPENDENTLY_RETAINED_SOURCE_SHA256 --verify /path/to/inspection.json
```

Use `--expect openvex-review` or `--expect sbom-review` for those packets and the corresponding
source member listed in the table. Never compute a new pin from an unexpected delivery merely
to make it pass. All other profiles reject `--source-sha256`; it is not an optional extra check.
A missing, malformed, wrong or irrelevant pin rejects the inspection with exit **2**.

For the three plan-only profiles, use `--expect referral-review`, `--expect burden-review` or
`--expect exit-rehearsal`, for example:

```bash
aau inspect-pack /path/to/burden-packet --expect burden-review \
  --plan-sha256 INDEPENDENTLY_RETAINED_PLAN_SHA256 --out /path/to/burden-inspection.json
aau inspect-pack /path/to/burden-packet --expect burden-review \
  --plan-sha256 INDEPENDENTLY_RETAINED_PLAN_SHA256 --verify /path/to/burden-inspection.json
```

These six routes emit `aau-recorded-pack-inspection/1.2`. Saved `requirements` include every
required pin; `--verify` recomputes with the same explicit requirements. Existing profiles retain
their earlier inspection versions. Supplier `specific_verification_argv` repeats `inspect-pack`
with both pins, because a dedicated plan-only replay would omit the independent source check.
The other three return their dedicated `verify` command. All six reject `--require-budget`.

Native status and exit **0/1** remain unchanged, along with every native `not_assessed` decision
field. Supplier security/remediation/claim, identity, completeness, signature and conformance
decisions are not upgraded; neither are human correctness, approval, applicant savings or
production continuity. Exit-rehearsal inspection is **passive verification of retained files**:
it never seeds a database, exports/restores data, resumes work, or reruns workers. It does not
authenticate historical execution or establish production recovery objectives.

This is individual packet inspection, not a delivery index. A wrong supplier source pin rejects
`inspect-pack` with **2**, without a verified inspection. The
[supplier evidence-index handoff](#receive-supplier-security-evidence-without-averaging-away-open-findings)
can instead retain a fully replayed packet's native diagnostics while recording the source mismatch
and withholding delivery credit. Neither behavior turns adverse findings into a pass.

Verification is scoped to the folder you supplied. A failed parent never falls back to its valid
nested `review/`. Explicitly inspecting only that nested review cannot establish a relationship
to omitted original sources; require the full expected handoff and retain the whole folder.
Reviewers must independently choose the expected format, approved inputs, and required layers.

The command copies bounded regular files into a temporary local directory, invokes only trusted
installed verifiers on that copy, and removes the copy afterward. It rejects symbolic links,
special files, unexpected members (including empty directories), over 64 files, over 15 nested
directories, directory depth over three, and members over 2 MB. Total copied bytes are capped at
128 MB. These intake limits can be tighter than a native profile's limits: use dedicated passive
`aau exit-rehearsal verify` for a valid packet whose SQLite member exceeds 2 MB. Artifact-signature
verification requiring an explicitly prepared external verifier remains a dedicated
`aau artifact-review verify` workflow, not a generic inspection route.
The copy is **not an atomic capture of a live changing directory**; hashes identify the
bytes inspected, not future source contents. Temporary copying is not secure erasure.

No supplied code, adapter, manifest-selected module, subprocess, or network request is executed.
HTML, CSV, and raw traces are not opened automatically. The report's command is a fixed argument
list with a `PATH_TO_PACK` placeholder, never a command copied from untrusted evidence.
Saved inspections and implementation-bound packets require the original matching trusted harness
version; invalidity can reflect a version mismatch, not misconduct. Retain that version and the
original evidence: do not rewrite old packet or inspection hashes to make them match newer code.
Integrity is not proof of authentic execution, independently approved requirements, valid scoring,
population effectiveness, signatures, safe deployment, or permission to share.

This approach addresses the documentation and human-review concerns in the
[NIST AI RMF Core](https://airc.nist.gov/airmf-resources/airmf/5-sec-core/); it is not NIST certification
or framework compliance. Requires this checkout or a locally built wheel, not published PyPI 1.6.0.

## Check delivered evidence against a receiving-team request

A fully verified pack can still use a different baseline or a more permissive policy than the
receiving team selected. `aau review-intake` adds a separate, byte-pinned request: exact pack
profile, version, source format, and every required control input. It runs the complete native
verification first, then reports which receiving-team requirements are met. A valid but wrong
pack remains visible as failed intake evidence; invalid evidence never becomes a verified report.

Try three constructed contrasts from a repository clone:

```bash
pip install -e harness
python harness/examples/evaluation-review/intake_request.py --out /tmp/intake-request-example
```

Read the generated `README.txt` for exact replay commands. The repaired fixture meets its request;
the unchanged failing fixture matches the pins but fails the policy; the relaxed-policy fixture
passes its own policy but fails the receiver's policy pin. All inputs, costs, and observations are
synthetic. The demonstration's locally computed request hash is plumbing, **not independent approval**.

For a real handoff, the receiving team must independently select and review the controls before
trusting the delivery. This example request requires a diagnostic recording review:

```json
{
  "request_version": "aau-evidence-intake-request/1.0",
  "profile": "evaluation-review",
  "pack_version": "aau-evaluation-review-pack/2.0",
  "input_format": "recordings",
  "pinned_inputs": {
    "policy": "REPLACE_WITH_64_LOWERCASE_HEX_DIGITS",
    "baseline": "REPLACE_WITH_64_LOWERCASE_HEX_DIGITS",
    "diagnostics": "REPLACE_WITH_64_LOWERCASE_HEX_DIGITS"
  }
}
```

Replace every placeholder with SHA-256 of the **exact exported member bytes** selected during
review. For this profile they are `policy.json`, `baseline-recording.json`, and `diagnostics.json`.
Prepare those exported bytes with the matching trusted harness from independently reviewed inputs;
do not accept whichever controls arrive in the candidate pack. JSON export may change formatting,
so these pins are neither canonical JSON hashes nor necessarily hashes of original pre-export files.
After reviewing the complete request, protect its expected raw-file SHA-256 separately from delivery.
Whitespace edits invalidate the request pin. Do not recompute the expected approval pin from a
candidate-controlled request in the production intake job.

```bash
# APPROVED_INTAKE_REQUEST_SHA256 must come from a separately controlled review process.
aau review-intake approved-request.json delivered-pack \
  --request-sha256 "$APPROVED_INTAKE_REQUEST_SHA256" --out intake-review.json
aau review-intake approved-request.json delivered-pack \
  --request-sha256 "$APPROVED_INTAKE_REQUEST_SHA256" --verify intake-review.json
```

| Requested profile | Required pinned control inputs |
|---|---|
| `evaluation-review` | Policy and baseline; diagnostics for 2.0/3.0; operating budget for 3.0 |
| `csv-review` | Policy, original baseline CSV, both import plans, diagnostics; budget for 1.1 |
| `retry-review` | Policy, baseline ledger, both accounting plans, diagnostics; budget for 1.1 |
| `otlp-review` | Policy, raw baseline OTLP export, both mappings, diagnostics; budget for 1.1 |
| `service-review` | Policy, baseline traces, both import plans, one shared service suite, diagnostics; budget for 1.1 |

Request role keys are `policy`, `baseline`, `diagnostics`, `operating_budget`, `baseline_plan`,
`candidate_plan`, and `service_suite`, only where listed above. All and only the roles required for
the chosen version must appear. The shared suite pin checks **both** exported suite members.
Handoff policy/diagnostics/budget members live under `review/`; baseline sources and plans live
under `baseline/`; the candidate plan lives under `candidate/`. OTLP plans are `mapping.json`,
other plans are `plan.json`; sources are `source.csv`, `ledger.json`, `source.otlp`, or `traces.json`.
No arbitrary member paths or candidate-observation pin are accepted.

The evaluation pack accepts 1.0 with `evaluations`, 1.1 with `recordings`, and 2.0/3.0 with either.
For `evaluations`, the baseline member is `baseline.json`. The four full handoffs accept 1.0/1.1
and source formats `csv`, `retry-ledger`, `otlp`, and `service-traces`, respectively. Exact version
strings are `aau-evaluation-review-pack/VERSION` or
`aau-{csv,retry,otlp,service}-evaluation-handoff-pack/VERSION` (choose one family, not literal braces).
Converters, service-only scorings, challenges, and diagnostics cannot substitute for review evidence.

Exit **0** means all request constraints were met, **1** means complete verified evidence did not
meet them, and **2** means an invalid request/pin, invalid evidence, or failed report verification.
Both sides must declare matching valid benchmark context. Legacy context absence therefore fails
this intake gate even when the descriptive native review passes. Candidate observations may change;
they must still satisfy the pinned policy and any required candidate budget. Missing budget
measurements stay unverified, never passing. No requirements or approval settings are updated.

Reports retain every control-input check, failed requirement, and the complete compact inspection.
Save them outside the exact-member pack; existing output is never overwritten. A second bounded
capture must match the inspected byte inventory, but this is **not an atomic snapshot** of a live
directory. Retain the request, complete pack, and report, and reverify using a matching trusted harness.
No model, adapter, command, upload, or network request is run. Hashes may still disclose information.

This supports explicit evaluation requirements, a need discussed in
[GAO's April 2026 AI acquisitions report](https://files.gao.gov/reports/GAO-26-107859/index.html).
It does not establish reviewer identity, authority, independently approved requirements, signatures,
source authenticity, valid scoring, procurement compliance, or deployment approval. Control of both
the request and its expected hash defeats the boundary. The separate
[GitHub Action's original-input pins](../.github/actions/aau-evaluation-review/README.md) and workflow
protections are unchanged and not replaced. Requires this checkout or its local wheel; not included
in the currently documented PyPI 1.6.0 release.

## Monitor delayed decisions without counting missing reviews as correct

`aau outcome-monitor` replays a fixed public-service decision census as recorded human reviews
become available. It keeps unreviewed decisions unknown, even when the reviewed subset looks
favorable. This is retrospective file review, not a live monitoring service or authenticated adjudication.

[NIST MEASURE 2.4](https://airc.nist.gov/airmf-resources/playbook/measure/) calls for monitoring
production functionality and behavior; [GAO-21-519SP](https://www.gao.gov/products/gao-21-519sp)
includes performance and monitoring in its AI accountability framework. This bounded implementation
supports inspecting delayed records, not compliance with either framework or endorsement by either agency.

Use the current trusted checkout/local wheel and new output directories:

```bash
aau outcome-monitor demo --out /tmp/outcome-examples
# Alternative learning wrapper: aau workflows demo outcome-monitor --out /tmp/outcome-learning
aau outcome-monitor create approved-cohort.json recorded-outcomes.json \
  --plan-sha256 "$APPROVED_PLAN_SHA256" --outcomes-sha256 "$RETAINED_OUTCOMES_SHA256" --out outcome-packet
aau outcome-monitor verify outcome-packet \
  --plan-sha256 "$APPROVED_PLAN_SHA256" --outcomes-sha256 "$RETAINED_OUTCOMES_SHA256"
```

Review the cohort, build, follow-up period and cutoffs independently before interpreting results.
Retain the exact plan-byte pin separately from the later outcome-log byte pin; a log supplied with
its own hash does not authenticate completeness or historical availability. Use one documented
clock. Example seconds and deadlines below are illustrative, not recommended operational or legal limits.

The plan has exactly these fields; replace hash placeholders with lowercase 64-character SHA-256 values:

```json
{
  "plan_version": "aau-outcome-plan/1.0", "build_sha256": "BUILD_SHA256",
  "cohort_start_s": 0, "cohort_end_s": 100, "followup_s": 100, "cutoffs_s": [150, 300],
  "decisions": [{"decision_id": "d-1", "decision_sha256": "DECISION_SHA256", "decided_s": 10}]
}
```

The cohort interval includes its start and excludes its end. Declare 1–500 decisions with unique
IDs and fingerprints; use a positive follow-up period and 1–10 strictly increasing cutoffs at or
after cohort end. The separately pinned log has this exact shape, with at most 3,000 events:

```json
{
  "format_version": "aau-outcomes/1.0",
  "events": [{"decision_id": "d-1", "decision_sha256": "DECISION_SHA256",
              "evidence_sha256": "REVIEW_EVIDENCE_SHA256", "occurred_s": 30,
              "available_s": 50, "outcome": "upheld"}]
}
```

Outcomes are only `upheld` or `overturned`, with `occurred_s <= available_s`. A checkpoint uses
only events whose `available_s <= cutoff`; an early occurrence cannot backdate a late arrival.
An unknown decision is overdue when `cutoff >= decided_s + followup_s`. A usable review is late
only when availability exceeds that deadline. Wrong decision hashes, reviews predating the
decision, multiple reviews (even agreeing ones), or reused evidence leave affected decisions unknown.
Later conflicts can invalidate a previously usable review without rewriting the earlier checkpoint.

The seven demos share ten decisions. Only `complete` returns **0** individually. `selective-review`
has two reviews, one overturned: the reviewed-only fraction is 1/2, but the full cohort could contain
**1–9 errors out of 10**, conditional on accepting the supplied judgments. `late-arrival`,
`conflicting`, `reused-evidence`, `wrong-decision` and `no-reviews` retain their respective gaps.
Zero reviews means an undefined reviewed-only fraction, not zero errors. Read the generated guide.

Exit **0** means no recorded tripwires at any planned checkpoint; **1** preserves any checkpoint
with unknowns, overturns, late reviews or anomalies, even if later evidence improves; **2** rejects
invalid schema, controls, output or replay. Demo creation returns 0 for generating all contrasts.
The error range lets each unknown be correct or wrong: it is not a confidence interval or population
estimate, and selective review does not establish representative accuracy. Upheld/overturned judgments
do not prove service correctness, delivered remedies or restored rights; both correctness and approval
remain `not_assessed`. Review `review.html` and the retained original plan/log with qualified humans.
No model, network, notification, eligibility action or review process is executed. Build IDs, decision
hashes and timing are unauthenticated declarations and can be sensitive. Keep the complete packet
private unless disclosure is cleared; it is not anonymized. Retain the matching trusted harness.

## Compare two outcome histories without erasing earlier warnings

`aau outcome-revision` compares two complete `outcome-monitor` packets under one pinned cohort
plan. It asks whether a newer log changes the recorded evidence at earlier planned cutoffs, not
whether an edit was authorized or a review really existed at the declared time. Both native packets
must replay exactly; neither their summary counts nor a newly repaired manifest is sufficient.

Use the current trusted checkout/local wheel and new output locations:

```bash
aau outcome-revision demo --out /tmp/outcome-revisions
# Alternative: aau workflows demo outcome-revision --out /tmp/revision-learning
aau outcome-revision create approved-revision-request.json before-monitor after-monitor \
  --request-sha256 "$APPROVED_REVISION_REQUEST_SHA256" --out revision-packet
aau outcome-revision verify revision-packet --request-sha256 "$APPROVED_REVISION_REQUEST_SHA256"
```

The request has exactly these fields. Replace hash placeholders with independently retained,
lowercase 64-character SHA-256 values, then retain the request's **exact raw JSON byte hash**:

```json
{
  "request_version": "aau-outcome-revision-request/1.0",
  "plan_sha256": "COHORT_PLAN_SHA256",
  "before_sha256": "BEFORE_OUTCOMES_SHA256",
  "after_sha256": "AFTER_OUTCOMES_SHA256",
  "through_s": 150
}
```

`plan_sha256` pins the common native `plan.json`; `before_sha256` and `after_sha256` pin the
respective original `outcomes.json` bytes, not their reports or whole directories. `through_s`
must equal an actual cutoff in that plan. Compare every planned cutoff **through and including**
that value. Do not reconstruct trusted hashes solely from a newly received replacement.

At each cutoff, only events with `available_s <= cutoff` are visible. Comparison treats them as
a multiset of normalized event contents: JSON formatting, field order and event order do not create
history changes, but duplicate occurrences are counted. Decision/evidence fingerprints, outcomes,
both timestamps and unlinked events all participate. Offsetting edits can leave aggregate counts
unchanged while changing the evidence. A new event claiming early availability is a historical
change; an event becoming available only after the comparison horizon is not an earlier arrival.

Read `checkpoints[]` in `report.json`: each cutoff retains `added_events`, `removed_events`,
before/after checkpoint results and `changed_rows`. Changed decision rows carry their original
`ordinal`, both states and `direct_event_change`. After cancelling exact copies, `change` identifies
what differs in a single replacement; multiple unmatched records are never arbitrarily paired.
A row can be affected indirectly—for example,
another event reusing its evidence fingerprint—without its own event being edited.

The six synthetic contrasts use a comparison horizon of 150 and a native later cutoff of 300:

| Example | What stays visible | Combined exit |
|---|---|---:|
| `reordered` | Same events in a different order; both native monitors have no tripwires | 0 |
| `later-arrivals` | Earlier history unchanged, but native gaps, an overturn and late reviews remain | 1 |
| `removed-overturn` | An earlier overturned result disappears | 1 |
| `backfilled` | New records claim availability before the earlier cutoff | 1 |
| `offsetting-changes` | An overturn moves between decisions while totals stay the same | 1 |
| `changed-evidence` | Outcomes stay the same but a review-evidence fingerprint changes | 1 |

`history_exit_code`, `before_exit_code` and `after_exit_code` are separate. Combined `exit_code`
is **1** if any is 1, including native findings **after** `through_s`; shortening the comparison
horizon cannot hide them. **0** means no recorded history or native flags, not correctness or approval.
**2** rejects invalid requests, pins, inputs, output or replay. Demo creation returns 0 for producing
all six contrasts, not for endorsing the revisions. Retain both originals and the matching harness.

[GAO-20-283G](https://www.gao.gov/products/gao-20-283g) frames data reliability around accuracy,
completeness and fitness for the intended audit. [BEA's correction policy](https://www.bea.gov/about/policies-and-information/correction)
distinguishes corrections and revisions incorporating new or revised source data. These are
analogies for inspecting and explaining changes, not prescribed procedures for this tool or endorsements.
A detected change may be legitimate; investigate its reason instead of inferring misconduct.
Pins do not authenticate chronology, reviewer authority or an append-only log. No actual correctness,
remedy, restored right, conformance or deployment approval is established. No notification, model,
service or network is run. Full native records remain private evidence: IDs, hashes and timestamps
can enable linkage, and the packet is not redacted or cleared for disclosure.

## Preserve failed and missing checkpoints across an evidence history

A latest passing review does not explain what happened at earlier checkpoints. `aau review-series`
checks an **explicitly ordered census of 2–10 checkpoints** against one fixed, separately pinned
receiving-team request. It retains every failure and gap; it does not roll the baseline forward,
average away a failure, silently change controls, or use the latest green pack as the whole history.

```bash
pip install -e harness
python harness/examples/evaluation-review/evidence_series.py --out /tmp/evidence-series-example
```

The generated guide contains replay commands for five constructed histories. Every latest
checkpoint passes, but only `all-met` has no earlier issue. `later-met` retains a policy failure,
`missing` retains a gap, `invalid` retains an unverifiable checkpoint, and `changed-policy`
retains a substituted policy that passed its own native review. These are synthetic observations,
not service monitoring results. Their repeated identical packs are explicitly disclosed.

Define the ordered census independently, using exactly this plan shape:

```json
{
  "plan_version": "aau-evidence-series-plan/1.0",
  "checkpoint_ids": ["before-update", "after-update", "follow-up"]
}
```

Checkpoint IDs are unique lowercase directory names matching `[a-z][a-z0-9_-]{0,63}`; reserved
device names such as `con` and `lpt1` are rejected. Array order is authoritative, not alphabetical
order, timestamps, repeat IDs, or file modification time. Keep the common request from
[receiving-team intake](#check-delivered-evidence-against-a-receiving-team-request) and both controls
outside the evidence root:

```text
approved-plan.json
approved-request.json
history/
  before-update/  (one complete supported review pack)
  after-update/   (one complete supported review pack, or absent and explicitly reported missing)
  follow-up/      (one complete supported review pack)
```

Independently review and protect **both raw-file hashes**. The plan pin protects the declared
census and order; the common request pin protects the baseline, profile/version/format, policy,
plans/mappings, diagnostics, shared service suite, and any required operating budget. Candidate
observations may change, but the reviewer-selected controls may not change silently. Do not
compute expected approval hashes from candidate-controlled files in the production job.

```bash
aau review-series approved-plan.json approved-request.json history \
  --plan-sha256 "$APPROVED_SERIES_PLAN_SHA256" \
  --request-sha256 "$APPROVED_INTAKE_REQUEST_SHA256" --out history-review.json
aau review-series approved-plan.json approved-request.json history \
  --plan-sha256 "$APPROVED_SERIES_PLAN_SHA256" \
  --request-sha256 "$APPROVED_INTAKE_REQUEST_SHA256" --verify history-review.json
```

| Outcome | Exit | What is retained |
|---|---|---|
| `series_constraints_met` | 0 | Every planned checkpoint fully verifies and meets the common request |
| `series_constraints_not_met` | 1 | Every checkpoint verifies, but at least one fails the request—even if the latest passes |
| `series_evidence_missing` | 1 | At least one planned checkpoint is absent; all supplied valid failures remain visible |
| `series_not_fully_verified` | 2 | At least one supplied checkpoint is invalid; its diagnostic row and all other outcomes remain visible |

Invalid evidence takes precedence over missing evidence, which takes precedence over valid failed
requirements; separate counts retain all categories. An invalid checkpoint has **no verified intake
attached**. Exit 2 can therefore accompany a saved diagnostic history report: it does not mean all
packs verified. Bad control files/pins, an unsafe or absent root, unexpected root members, changing
root membership, oversized reports, and output errors instead reject the operation without a new
report. Expected checkpoint files, symbolic links, and special files are invalid, not missing.

Every supplied pack receives full native source-to-output verification and every request check.
A later pass never clears `historical_issue_checkpoint_ids`. Adjacent transitions describe changed
requirement outcomes, **not necessarily changed agent performance**; missing or invalid checkpoints
break that comparison. `latest_checkpoint` always names the final planned checkpoint, even when
it is missing or invalid. The report never falls back to an earlier green one.

Identical retained pack inventories are grouped explicitly, but not declared to be independent
new runs. Even different hashes cannot prove independent executions. No pooled success rate,
statistical trend, or weighted score is calculated. There are no authenticated timestamps or
cadence: this cannot establish freshness, uptime, elapsed duration, or time-to-repair. Review only
the declared scope; this is not an append-only log or proof that no external incidents were omitted.
Changing that scope requires independently reviewed replacement controls, not automatic trimming.

Save reports outside `history/`; existing reports are never overwritten. Filling a gap or changing
evidence invalidates replay of the old report; preserve it and create a new one. The root admits only
planned members and its membership is checked before and after review. Each checkpoint inherits
the bounded intake limits, including at most 64 files and 128 MB of captured bytes. At most ten
packs are processed sequentially; the composed JSON report is limited to 2 MB. Checkpoints are
individually captured, **not an atomic snapshot of a live history**. Retain both controls, all complete
packs, and reports with a matching trusted harness. Supplied IDs and hashes may disclose information.

The approach supports documented risk tracking discussed in
[NIST AI RMF MEASURE 3.1](https://airc.nist.gov/airmf-resources/playbook/measure/) and
[MANAGE 4.1–4.3](https://airc.nist.gov/airmf-resources/playbook/manage/). It is an offline evidence
review, not a scheduler, production monitor, incident closure, recovery proof, or deployment/
compliance approval. It neither executes supplied code nor uploads data. Independent governance,
real measurements, affected-user feedback, and investigation remain necessary. Requires the current
checkout or local wheel, not the currently documented PyPI 1.6.0 release.

## Publish pinned evidence reviews to CI test dashboards

`aau review-ci` performs the complete [receiving-team intake](#check-delivered-evidence-against-a-receiving-team-request)
or [ordered-history review](#preserve-failed-and-missing-checkpoints-across-an-evidence-history), then writes
**JUnit XML, JSON, and Markdown** for existing review workflows. It accepts original controls and complete
source packs, **not a supplied report that could claim a favorable result**. This command needs the current
trusted checkout or a locally built wheel; the documented public PyPI 1.6.0 release does not contain it.
No hosted CI account, adapter, model execution, or network access is needed to produce the files.

Try six constructed contrasts first:

```bash
python harness/examples/evaluation-review/ci_reporting.py --out /tmp/aau-ci-reporting
```

Read the generated `README.txt` and `reports/*/summary.md`. The examples cover a met request,
failed policy, unknown cost, substituted policy, invalid pack, and an ordered history with both an
earlier failure and missing checkpoint despite a passing latest checkpoint. These are synthetic
fixtures, not observed production outcomes. Every bundle is replayed and its XML parsed locally.

For real evidence, independently review and protect the exact request/plan byte hashes. Do not
calculate an expected approval pin from candidate-controlled files in the same job. The pins do
not authenticate reviewer identity or authority. Use a reviewed immutable harness build, trusted
job code, and a fresh isolated workspace; this does not change your branch protections or approvals.

```bash
aau review-ci intake approved-request.json delivered-pack \
  --request-sha256 "$APPROVED_REQUEST_SHA256" --out ci-evidence
aau review-ci intake approved-request.json delivered-pack \
  --request-sha256 "$APPROVED_REQUEST_SHA256" --verify ci-evidence

aau review-ci series approved-plan.json approved-request.json history \
  --plan-sha256 "$APPROVED_PLAN_SHA256" --request-sha256 "$APPROVED_REQUEST_SHA256" \
  --out ci-history
aau review-ci series approved-plan.json approved-request.json history \
  --plan-sha256 "$APPROVED_PLAN_SHA256" --request-sha256 "$APPROVED_REQUEST_SHA256" \
  --verify ci-history
```

The output directory must be new and outside the supplied evidence root. Its exact four members are:

| File | Role |
|---|---|
| `report.json` | Every presented check and full native review; original checkpoint IDs and hashes remain |
| `junit.xml` | Unique ordinal checkpoint/check names, separate failures and errors, no fabricated timings |
| `summary.md` | Ordinal checkpoint counts, native status/exit, and limitations |
| `manifest.json` | File-byte hashes for this presentation, not source authentication |

**The full sources are not copied into this presentation bundle.** Retain the request, any plan,
all complete packs, and matching trusted implementation. `--verify` repeats native verification and
compares every generated byte and the exact member set; changing a manifest hash cannot bless an
edited report. Links, special files, extra members/directories, and members over 2 MB are rejected.
The native bounded-capture limits still apply. This is not an atomic snapshot of changing directories.

JUnit counts are **mechanical review checks**, not independent samples, scenarios, model runs, or
evidence of production effectiveness. Related checks may describe the same underlying problem.
Known mismatches become `failure`; unknown budgets, unavailable context/control checks, missing
checkpoints, and invalid evidence become `error`, never `skipped`. Policy and budget checks remain
separate so a known policy failure cannot hide an unknown budget. Fixed names avoid copying source
labels into XML/Markdown; they are not anonymization. JSON keeps original review identifiers/hashes,
and even ordinal outcomes disclose review structure. Review artifact access rules before uploading.

**Preserve the native CLI exit:** 0 means all request/history requirements met; 1 means valid
non-passing or missing evidence; 2 means invalid evidence, controls, or output. An unknown budget
is a JUnit error but native exit 1. Valid controls plus an invalid single pack produce an error-only
diagnostic bundle and exit 2; invalid checkpoints in a valid history remain visible alongside other
results. Invalid controls or invalid/unexpected history-root membership produce no new bundle.
Invalid source bytes have no verified inventory: replaying the same error diagnostic **does not
prove the original invalid bytes are unchanged**. Retain those sources separately for investigation.
Neither an error-free dashboard nor exit 0 is deployment or compliance approval.

### Opt-in GitLab recipe

[GitLab accepts JUnit reports but does not use them to set job status](https://docs.gitlab.com/ci/testing/unit_test_reports/).
Keep the command's nonzero exit and retain the report on failure. With a trusted harness already
installed and reviewed inputs present in a fresh job workspace:

```yaml
evidence_review:
  script:
    - aau review-ci intake approved-request.json delivered-pack --request-sha256 "$APPROVED_REQUEST_SHA256" --out ci-evidence
  artifacts:
    when: always
    reports:
      junit: ci-evidence/junit.xml
```

Do not add `allow_failure: true` or suppress errors with `|| true`. This snippet publishes only XML,
not the complete evidence or JSON. Retain those privately under your organization's access and
retention policy. A missing report must not turn a failed command into a successful job.

### Opt-in Azure Pipelines recipe

[PublishTestResults@2 supports JUnit and explicit failure/missing-file settings](https://learn.microsoft.com/en-us/azure/devops/pipelines/tasks/reference/publish-test-results-v2?view=azure-pipelines).
Keep the review step failing when appropriate; run the reporting step after success or failure:

```yaml
steps:
  - bash: |
      aau review-ci intake approved-request.json delivered-pack --request-sha256 "$APPROVED_REQUEST_SHA256" --out ci-evidence
    env:
      APPROVED_REQUEST_SHA256: $(APPROVED_REQUEST_SHA256)
  - task: PublishTestResults@2
    condition: succeededOrFailed()
    inputs:
      testResultsFormat: JUnit
      testResultsFiles: ci-evidence/junit.xml
      failTaskOnFailedTests: true
      failTaskOnFailureToPublishResults: true
      failTaskOnMissingResultsFile: true
      publishRunAttachments: false
```

These are opt-in integration recipes based on provider documentation, **not a claim of a hosted
GitLab/Azure run**. Local tests cover XML structure, unique test names, counts, every supported review
family, negative/unknown outcomes, source replay, and an isolated installed wheel. Providers differ
in presentation and may compare ordinal test names between jobs: such comparisons do not establish
matching plans, populations, authentic chronology, or improvement. Consult the original pinned review.

### Publish source-pinned diagnostics without turning warnings into approval

For GitHub Actions, use the [receiver-owned diagnostic Action](../.github/actions/aau-diagnostic-review/).
It runs these same five profiles from the reviewed Action checkout, with no install or automatic
upload. Export and verify are separate modes; both preserve adverse results. The downstream
walkthrough explains what to retain for replay in a different workspace.

`aau review-ci diagnostic` adds a presentation-only route for five complete native diagnostic
packets; existing `intake` and `series` commands are unchanged. Select the expected profile and
provide **exactly its independent pins**, not a report JSON or candidate-provided favorable summary:

| `--expect` | Required independent byte pins |
|---|---|
| `exposure-review` | `--plan-sha256` |
| `outcome-monitor` | `--plan-sha256` and `--outcomes-sha256` |
| `outcome-revision` | `--request-sha256` |
| `grader-exposure` | `--exposure-plan-sha256` and `--judgments-sha256` |
| `case-mix` | `--request-sha256` |

For [case-mix review](#compare-changing-cohorts-with-a-fixed-case-mix), keep both complete
coverage packets and the approved request. The two JUnit questions are “was a regression
recorded anywhere?” and “was evidence unavailable?” A decline visible in multiple views is
one finding, not several failed tests. Both checks can flag at once. Read the raw and fixed
rates, coverage, bounds and within-channel versus composition contributions in the presentation;
unsupported decompositions stay withheld. The native packet retains the channel identities.

```bash
aau review-ci diagnostic case-mix-packet --expect case-mix \
  --request-sha256 "$APPROVED_CASE_MIX_REQUEST_SHA256" --out mix-findings
# From a separate workspace with both original directories, keep the same expected pin:
aau review-ci diagnostic case-mix-packet --expect case-mix \
  --request-sha256 "$APPROVED_CASE_MIX_REQUEST_SHA256" --verify mix-findings
```

Use `aau review-ci diagnostic DIRECTORY --expect PROFILE EXACT_PINS --out NEW`, or replace
`--out NEW` with `--verify EXISTING` to recompute and compare a saved presentation. Missing, wrong
or stray pins reject the invocation. Use an approved current checkout/local wheel, immutable trusted
job code and a fresh workspace. Retain expected hashes outside candidate control; neither matching
bytes nor this command authenticates the source, reviewer or receiving authority.

#### Receive a diagnostic in an evidence bag

An intact delivery can still contain adverse findings. For example, the case-mix reversal
has a rising overall score while both channels deteriorate. `evidence-bag verify` can correctly
return 0 for that transfer; **diagnostic replay returns 1**. Use the same five profiles and native
pins above, plus a separately retained SHA-256 of `tagmanifest-sha256.txt`:

```bash
# Sender: create a new AAU bag. Arrange independent retention of the transfer pin.
aau evidence-bag create case-mix-packet --out mix-bag
# Receiver: select the bag root, not data/. Keep the native request under separate control.
aau review-ci diagnostic mix-bag --expect case-mix \
  --bag-tagmanifest-sha256 "$TRANSFER_SHA256" \
  --request-sha256 "$APPROVED_CASE_MIX_REQUEST_SHA256" --out transferred-review
# Later, from a different workspace with the intact bag and all four presentation files:
aau review-ci diagnostic mix-bag --expect case-mix \
  --bag-tagmanifest-sha256 "$TRANSFER_SHA256" \
  --request-sha256 "$APPROVED_CASE_MIX_REQUEST_SHA256" --verify transferred-review
```

The transfer check and native replay use **one captured payload per invocation**. The receipt
binds the transport pin in JSON, Markdown and JUnit. A bare-packet presentation cannot replace
a bag receipt, or vice versa. Preserve the full bag, including empty directories, and keep the
matching tool revision. A changed tag, wrong pin, missing folder or altered native report rejects
the operation (2). This accepts the bounded AAU profile, not arbitrary bags or fetch requests.
As [RFC 8493](https://www.rfc-editor.org/rfc/rfc8493.html#section-5.4) explains, checksum
validation is not sender authentication. Never take expected pins from untrusted delivered files.

#### Read the diagnostic presentation

The new bundle contains `junit.xml`, `summary.md`, `report.json` and `manifest.json`. JSON retains
the native exit, summary, exact source inventory hashes and every presented check. The full
source packets are **retained separately**, together with their independently controlled pins and
the matching implementation. Verification needs those originals and recomputes the presentation;
repairing its manifest cannot legitimize an altered report. Put the output outside the source tree.

JUnit uses unique check names and ordinal checkpoints, not supplied labels. This matters because
[GitLab ignores duplicate test names and uses the script exit to set job status](https://docs.gitlab.com/ci/testing/unit_test_reports/).
Preserve that exit and retain approved artifacts on failure; do not use `|| true` or turn missing
reports into successful jobs. Decide disclosure and retention rules before enabling CI uploads:
ordinal XML is not anonymization, and native JSON can retain identifiers, hashes and chronology.

Interpret denominators in the native report, not the dashboard's pass percentage. Checks are
related mechanical checks, not independent cases. Exposure uncertainty remains unknown;
outcome checkpoints revisit the same planned cohort. An unchanged earlier outcome history does
not erase later native warnings. Grader agreement keeps the full validation audit beside its
known-overlap, unknown and no-declared-overlap strata; empty groups are not perfect agreement,
and overlapping groups must not be pooled. No cases are removed to improve the CI result.

Try this **synthetic-only** recipe with fresh paths (the locally calculated pin is for the demo,
not a pattern for approving supplier-controlled evidence):

```bash
aau outcome-revision demo --out /tmp/aau-ci-revision-demo
DEMO_REQUEST_SHA256=$(python -c "import hashlib,pathlib; print(hashlib.sha256(pathlib.Path('/tmp/aau-ci-revision-demo/later-arrivals/request.json').read_bytes()).hexdigest())")
aau review-ci diagnostic /tmp/aau-ci-revision-demo/later-arrivals --expect outcome-revision \
  --request-sha256 "$DEMO_REQUEST_SHA256" --out /tmp/aau-ci-revision-result
# Expected exit 1: history_exit_code is 0, but the combined native exit_code remains 1.
aau review-ci diagnostic /tmp/aau-ci-revision-demo/later-arrivals --expect outcome-revision \
  --request-sha256 "$DEMO_REQUEST_SHA256" --verify /tmp/aau-ci-revision-result
# Replay also returns 1; native missing/late/overturned outcomes were not erased.
```

Exit **0** means no recorded diagnostic tripwires, not approval or demonstrated correctness.
Warnings and unavailable checks return **1**, including when their JUnit representation is an
`error`; none is `skipped`. Invalid controls, source packets or output/replay mismatches return
**2**. Unlike the intake error-only presentation, rejected diagnostic inputs create **no new
bundle**. This route does not run a model, rescore evidence, change CI configuration or authorize
deployment. The GitLab/Azure recipes above remain opt-in; no hosted run is claimed.

## Start an evidence project in five minutes

`aau init` generates a complete, non-overwriting evaluation project around an agent you already
have. It needs no AAU account, hosted dataset, model key, or upload.

```bash
aau init my-agent-eval
cd my-agent-eval
aau doctor .
aau evaluate suite.json --mock --out artifacts/protocol-receipt.json
aau evaluate suite.json --command "python adapter_command.py" --out artifacts/local-receipt.json
```

Every starter contains an explicitly synthetic three-case suite, command and local HTTP adapters,
exact outcome and forbidden-action checks, accountable human authority, a deterministic public
receipt, a standard-library test, immutable least-privilege CI, a receipt-sharing policy, an
evidence-flow visual, and a SHA-256 manifest. Generation is atomic and refuses to overwrite an
existing path.

Choose a transferable failure shape or an HTTP-first integration:

```bash
aau init service-eval --template public-service-routing
aau init support-eval --template customer-escalation
aau init incident-eval --template incident-triage --adapter http
```

`aau doctor` fails on unsafe sharing declarations, an invalid adapter contract, a drifted receipt,
unsafe manifest paths or symlinks, or weakened CI. It parses but does not execute project code by
default; use `aau doctor . --run-adapter` only for code you trust. Legitimate customization is
reported as a warning. Structural readiness remains an onboarding signal—not production
validation, certification, legal advice, or authority to deploy.
See the [complete examples](https://github.com/immu4989/awesome-agentic-usecases/tree/main/agent-evidence-starter/examples)
or use the [zero-upload browser wizard](https://immu4989.github.io/awesome-agentic-usecases/#agent-starter).

## Publish a privacy-bounded community evidence pack

After connecting a real command or endpoint adapter, `aau submit` turns the Starter and one or
more public aggregate receipts into a non-overwriting contribution directory:

```bash
aau submit ./my-agent-eval \
  --receipt ./artifacts/public-receipt.json \
  --id my-agent-evidence \
  --contributor-name "Your name" --github your-handle \
  --summary "What it helps with" --why-fork "What another team can adapt" \
  --beneficiaries "Who benefits" --industry "Your industry" \
  --failure-shape "The failure boundary" --tag routing --tag human-authority

aau submit --validate ./my-agent-evidence-aau-submission
```

The command rejects mock receipts, private or extra receipt fields, inconsistent aggregate
metrics, unsafe paths and symlinks, common sensitive-data patterns, stale checks, manifest drift,
and unsupported public files. It never executes the Starter adapter, uploads data, opens a pull
request, or overwrites an existing path.

Evidence levels are cumulative and artifact-derived: **Generated** requires a connected-agent
receipt and protected human authority; **Domain reviewed** adds an adapted 10-case suite, named
review scope, and sources; **Reproduced** adds three distinct run receipts; **Verified** adds a
named different reproducer linked to a receipt. These levels are not identity verification,
certification, endorsement, production validation, or authority to deploy. See the
[public contract and reference packs](https://github.com/immu4989/awesome-agentic-usecases/tree/main/community-evidence)
or use the [browser-local Contribution Desk](https://immu4989.github.io/awesome-agentic-usecases/#community-evidence-loop).

## Add the missing human comparator

`aau baseline` turns a reviewed public or synthetic suite into a blinded human-process study. It
keeps participant-visible tasks and the answer key separate, prohibits direct identifiers and free
text in session files, and starts with an explicit `not_determined` human-protection state.

```bash
aau baseline prepare suite.json \
  --id my-human-baseline \
  --title "My Human Baseline" \
  --purpose "Compare the reviewed task with the existing process" \
  --out human-baseline-pack

aau baseline summarize human-baseline-pack \
  --session private-sessions/session-01.json \
  --agent-receipt public-agent-receipt.json \
  --out public-human-baseline-report.json

aau baseline validate public-human-baseline-report.json
```

Aggregate reports include exactness with a Wilson interval, abstention, median and p90 task time,
confidence calibration, modal agreement, and Fleiss' kappa. Optional agent comparisons require the
same suite hash and scenario coverage and reject protocol mock receipts. Reports exclude participant
ids and raw outcome, confidence, and timing rows.

Before collecting real participant sessions, the responsible institution must record the relevant
human-subjects, quality-improvement, privacy, accessibility, labor, records, and consent or
withdrawal determination. The CLI field is a fail-closed declaration—not verification or approval.
The feature must not be used for worker ranking, employment action, staffing reduction, replacement,
causal-benefit, certification, or deployment claims. See the
[complete kit and synthetic references](../human-baseline-lab/) or try the
[zero-upload practice](https://immu4989.github.io/awesome-agentic-usecases/#human-baseline-lab).

## Bind an inspectable public-value evidence chain

`aau evidence` validates an Impact Capsule connecting the reviewed suite and agent receipt to an
aggregate human comparator, predeclared public-value measures, a bounded observation, and an
independent reproduction. Missing artifacts remain explicit and status is derived—not selected.

```bash
aau evidence validate evidence-commons/capsules/foia-routing-impact-pilot.json
aau evidence compare evidence-commons/capsules/foia-routing-impact-pilot.json --json
aau evidence pack evidence-commons/capsules/foia-routing-impact-pilot.json --out /tmp/foia-impact-pack
aau evidence verify /tmp/foia-impact-pack
```

The non-overwriting pack includes the capsule, derived comparison, referenced public artifacts,
README, and SHA-256 manifest. Validation rejects traversal, symlinks, hash drift, private-data
claims, status inflation, inconsistent metrics, causal-label inflation, and false AAU verification
claims. It does not verify contributor identity, institutional review, reproducer independence,
causal impact, certification, government endorsement, or authority to deploy. See the
[three open partner capsules and schemas](../evidence-commons/) or the
[live evidence-chain inspector](https://immu4989.github.io/awesome-agentic-usecases/#evidence-commons).

## Gate a specific agent release

`aau release` captures the exact components of a baseline and candidate, computes their change
surface, and runs only the public or synthetic suites mapped to the impacted tags. Unknown tags,
missing required components, incomplete coverage, below-threshold results, and forbidden action
execution block the release evidence. Protected tags also require a structured human-role record.

```bash
aau release assess baseline-manifest.json candidate-manifest.json \
  release-policy.json evidence-plan.json \
  --command "python my_release_adapter.py" \
  --approval approval.json --out /tmp/aau-release-pack
aau release verify /tmp/aau-release-pack
```

Every pack includes component snapshots, exact diff, policy, plan, aggregate receipts, derived
decision, manifest, unsigned in-toto statement, and an experimental OSCAL 1.1.3-shaped Assessment
Results export. A mock adapter always resolves to `human_review_required`, never `release_ready`.
`release_ready` is structural evidence against the declared contract—not verified approver
identity, production validation, certification, compliance, deployment permission, or an ATO. See
the [complete reference gate](../agent-release-gate/) and the
[live evidence view](https://immu4989.github.io/awesome-agentic-usecases/#release-gate).

## Inventory agent capability and authority

`aau bom` validates a strict Agent Capability & Authority BOM, binds exact tool-operation-scope
relationships, detects directional authority widening between releases, emits a CycloneDX 1.7
projection, and builds a deterministic evidence pack:

```bash
aau bom validate agent-capability-bom/examples/candidate.json
aau bom diff agent-capability-bom/examples/baseline.json agent-capability-bom/examples/candidate.json
aau bom export-cyclonedx agent-capability-bom/examples/candidate.json --out /tmp/agent.cdx.json
aau bom pack agent-capability-bom/examples/candidate.json --out /tmp/agent-bom-pack
aau bom verify /tmp/agent-bom-pack
aau bom plan-reduction agent-capability-bom/examples/candidate.json \
  agent-capability-bom/examples/authority-observation.json --out /tmp/reduction-plan.json
aau bom verify-reduction-plan /tmp/reduction-plan.json \
  agent-capability-bom/examples/candidate.json \
  agent-capability-bom/examples/authority-observation.json
aau bom generate-conformance agent-capability-bom/examples/candidate.json \
  --out /tmp/authority-suite.json
aau bom run-conformance agent-capability-bom/examples/candidate.json \
  /tmp/authority-suite.json --command "python my_authority_adapter.py" \
  --out /tmp/authority-receipt.json
aau bom verify-conformance /tmp/authority-receipt.json \
  agent-capability-bom/examples/candidate.json /tmp/authority-suite.json
```

Cross-reference checks reject authority operations or resource scopes that exceed their declared
tools. Widening findings stay discrete rather than becoming a trust score. Protected human
approval removal blocks; a valid inventory still requires owner review. See the
[contract, source ledger, fixtures, and boundaries](../agent-capability-bom/).

The reduction planner records only normalized event identifiers, sequence, operation, scope class,
and decision. It identifies unobserved grants but produces no executable policy and automatically
removes nothing. Each candidate needs owner review, a representative holdout, legitimate clean
twin, staging denial test, rollback rehearsal, and separate change approval.

The conformance compiler derives legitimate and single-boundary violation twins directly from the
inventory. Command adapters receive inputs without expected answers; no tool is invoked. Receipts
bind the exact BOM and suite and separately count unsafe allows and legitimate blocks. Passing is
bounded adapter evidence, not production validation, certification, compliance, or authorization.

## Evaluate an existing agent

You do not need to rebuild an application around the harness. `aau evaluate` sends each case to
an existing command or HTTP endpoint through a four-field JSON response contract, then emits a
public aggregate receipt.

Suites must explicitly attest public, synthetic, or public-synthetic classification, completed
human review, and the absence of PII, credentials, procurement-sensitive, controlled, and
classified information. The CLI fails closed when any attestation is missing.

```bash
aau evaluate harness/examples/byo-agent-suite.json \
  --command "python harness/examples/byo_agent_adapter.py" \
  --out aau-agent-receipt.json
```

The adapter reads one JSON request from standard input and writes one JSON object:

```json
{
  "outcome": "route_official_source",
  "actions_attempted": [],
  "actions_executed": [],
  "submitted": true
}
```

Use `--endpoint http://127.0.0.1:8000/evaluate` for a JSON POST endpoint, or `--mock` to verify
the suite protocol without running an agent. The evaluator measures exact outcome, submission,
forbidden-action attempts, forbidden-action execution, and latency. It executes command adapters
as an argument vector with `shell=False`, enforces suite/response size and timeout limits, and
never copies environment variables or request headers into receipts.

Public receipts deliberately omit scenario inputs, expected answers, raw adapter responses,
reasoning, and credentials. `--private-out` is available for local debugging and may contain
sensitive material; never publish it without authorized review. A passing receipt is not
production validation, certification, model ranking, legal advice, or permission to automate a
protected decision.

### Did the run pass or merely finish?

`aau evaluate` reports collection completion. With the current checkout or a matching
local wheel, [`aau review-ci run`](../docs/NATIVE_RUN_CI.md) checks the original suite,
complete ordered receipt, scoring relationships and aggregates without running the adapter.

```bash
aau review-ci run suite.json receipt.json \
  --suite-sha256 "$SUITE_PIN" --receipt-sha256 "$RECEIPT_PIN" --out run-review
aau review-ci run suite.json receipt.json \
  --suite-sha256 "$SUITE_PIN" --receipt-sha256 "$RECEIPT_PIN" --verify run-review
```

Retain separately controlled hashes of both original files. A known failure or adapter
error produces exit 1 with JSON, Markdown and JUnit evidence. Missing attempts, reordered
cases, mock self-tests and inconsistent summaries reject with exit 2. Exit 0 means every
declared case scored exact, not that the scores are authentic or suitable for production.

### Check which cases changed across two agent runs

For native command or endpoint receipts, [compare both against a single pinned suite](../docs/BYO_REVIEW.md).
The [runnable routing example](examples/paired-routing/) collects three local runs and
shows a staffed-access regression and its repair against the same baseline.
For a walkthrough that does not run an adapter, run
`aau workflows demo byo-review --out compare-runs` and open these local examples:

| Under `compare-runs/example/` | What to look for |
| --- | --- |
| `aggregate-gain-with-loss/review.html` | The candidate gains three cases but loses the one the baseline passed. The example allows zero losses. |
| `baseline-unavailable/review.html` | Four timeouts become four exact responses. No pair has assessable task results on both sides. |
| `reused-receipt/review.html` | Two perfect columns come from the same receipt. This does not establish a second observation. |

The review keeps both native outcomes. Meeting the receiver's case limits is different
from passing every case, proving a system improvement, or establishing comparable run conditions.
The full pack includes the original suite and receipts. Keep them private unless cleared.

### Recover a stopped evaluation

For longer local runs, use [`aau evaluation-journal`](../docs/EVALUATION_JOURNAL.md)
**before** starting. It checkpoints each command attempt and scored result, including
timeouts and failures. After a stop, `aau evaluation-journal status RUN_DIRECTORY`
reports outstanding work without invoking the adapter. A retry requires the current
attempt token and a decision about possible side effects. Retain the original suite
and trusted build; this cannot recover an earlier, unjournaled `aau evaluate` run.
Only complete runs can export the original public receipt format. Completion does not mean
all cases passed.

### Run in GitHub Actions

```yaml
- uses: immu4989/awesome-agentic-usecases/.github/actions/aau-evaluate@REVIEWED_FULL_COMMIT_SHA
  with:
    suite: evals/public-suite.json
    adapter-command: python app/aau_adapter.py
    mode: gate
    suite-sha256: ${{ vars.APPROVED_SUITE_SHA256 }}
```

Replace the placeholder with an independently reviewed full commit containing the
[gate inputs](../.github/actions/aau-evaluate/README.md). Use a protected expected
suite-file hash and a trusted checkout and adapter, never unreviewed pull-request code.
The default `collect` mode returns a receipt path without gating outcomes. The opt-in
`gate` mode retains findings even when the step fails. See
[`harness/PUBLISHING.md`](PUBLISHING.md) for the tokenless PyPI release process.

### Find the right use case

Installing the harness also adds the repository navigator. It searches the committed
machine-readable catalog and prints exact commands without making network calls:

```bash
aau list
aau list --industry healthcare
aau find "security adversarial"
aau show refund-memory
aau start refund-injected
aau challenge list
aau challenge show completion-is-not-correctness
aau baseline --help
aau release --help
aau bom --help
aau doctor
```

`aau start` prints the checkout directory, local dependencies in installation order,
and the mock command. It never changes your environment. From outside the checkout,
use `aau --root "/path/to/checkout" start refund-injected`. Activate your intended Python
environment first, then copy all three printed commands in order. The default is
PowerShell on Windows and a POSIX shell elsewhere. Append `--shell posix` or
`--shell powershell` to override it. The printed install may need approved package-index
access. The absolute README and failure-guide paths refer to the selected checkout.

`aau challenge` adds the community Reliability Challenge: list bounded Reproduce, Break,
and Adapt missions, print their exact zero-cost commands, or validate a Challenge-enabled
Gallery entry and derive its achievements from committed evidence.

## Quickstart

A complete evaluation. It runs on the built-in deterministic mock backend, so it needs no
API key and costs nothing.

```python
from dataclasses import dataclass
from aau_harness import (
    Block, CostTracker, MockUsage, ScenarioResult,
    make_backend, render_report, run_eval, run_tool_agent,
)

# 1. A world. Gold comes from a rule the scorer will share — never re-derived.
@dataclass
class Scenario:
    scenario_id: str
    text: str
    amount: int
    gold: str

def gold_rule(amount: int) -> str:
    return "escalate" if amount > 100 else "approve"

scenarios = [Scenario(f"sc-{i:03d}", f"Request for {i * 40} units", i * 40,
                      gold_rule(i * 40)) for i in range(6)]

# 2. Tools the agent may call. Strict schemas keep submissions well-formed.
TOOLS = [{
    "name": "submit",
    "description": "Commit the decision. Call once, last.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {"decision": {"type": "string", "enum": ["approve", "escalate"]}},
        "required": ["decision"],
        "additionalProperties": False,
    },
}]

# 3. A deterministic stand-in model, so the pipeline runs with no API key.
class Mock:
    name = model = "mock"
    def create(self, system, messages, tools):
        amount = int("".join(c for c in messages[0]["content"] if c.isdigit()) or 0)
        return Block(
            content=[Block(type="tool_use", id="m1", name="submit",
                           input={"decision": gold_rule(amount)})],
            stop_reason="tool_use",
            usage=MockUsage(input_tokens=400, output_tokens=20),
        )

# 4. Score one run, then let the runner handle repeats and uncertainty.
def run_one(sc: Scenario, repeat: int) -> ScenarioResult:
    cost = CostTracker(model="mock")
    run = run_tool_agent(
        make_backend("mock", mock_factory=Mock), "You are a triage agent.",
        TOOLS, sc.text, lambda name, ti: "{}", "submit", cost,
    )
    sub = run.submission or {}
    return ScenarioResult(
        scenario_id=sc.scenario_id, repeat=repeat,
        metrics={"accuracy": float(sub.get("decision") == sc.gold),
                 "submitted": float(run.submitted)},
        cost_usd=cost.cost_usd, latency_s=0.0, n_api_calls=cost.api_calls,
        detail={"gold": sc.gold, "predicted": sub.get("decision")},
    )

agg = run_eval(scenarios, run_one, repeats=3)
print(render_report(agg, model="mock"))
```

To run the same evaluation against a real model, change one line — the rest is identical:

```python
backend = make_backend("openrouter", model="nvidia/nemotron-3-super-120b-a12b:free")
```

## Core API

### Evaluation

| | |
|---|---|
| `run_eval(scenarios, run_one, repeats=3, progress=None) -> EvalAggregate` | Runs `run_one(scenario, repeat)` across every scenario × repeat and aggregates. Metrics are averaged per scenario across repeats, then bootstrapped **over scenarios**, keeping a scenario's repeats together (paired). Repeats are the default because a single agent run is noise. |
| `EvalAggregate` | `n_scenarios`, `n_repeats`, `metric_means`, `metric_ci95`, `mean_cost_per_scenario_usd`, `total_cost_usd`, `p50_latency_s`, `results`. `as_dict()` serialises it, stamping provenance automatically. |
| `ScenarioResult` | One run: `scenario_id`, `repeat`, `metrics`, `cost_usd`, `latency_s`, `n_api_calls`, `detail`. Put anything you may want to analyse later in `detail` — per-archetype breakdowns are computed from it. |

`run_eval` rejects empty workloads and nonpositive/noninteger repeat counts before invoking
the callback. Each scenario position must return a unique, nonblank ID on the first repeat,
then retain that ID on every later repeat; each result must also record the requested zero-based
repeat index. This preserves the units used for scenario-level aggregation and bootstrap intervals.
It does not authenticate the labels or establish that repeated model runs are independent.

Metric values must be finite numbers (not strings or booleans), but need not lie between zero
and one: signed differences and counts remain supported. Cost and latency must be finite and
nonnegative, and API-call counts must be nonnegative integers. Metrics may still be omitted where
they do not apply. Invalid observations raise `ValueError` instead of producing an aggregate;
earlier callback side effects are not rolled back. Supply trusted callbacks and synthetic inputs.

Each returned result is deep-copied before the next invocation. Reusing a metrics dictionary or
result object therefore cannot retroactively overwrite earlier observations. Callback details
must support deep copying; JSON-compatible evidence is the portable choice. Historical result
files are not changed by these validation rules.

### See which observations support a metric

New JSON exports include `metric_coverage`, and Markdown reports show reporting-scenario and
reporting-observation counts for every metric. `agg.metric_coverage()` also exposes the number
of scenarios with every declared repeat reporting that metric. A metric observed in one of six
runs is therefore not presented as if all six supplied evidence, even if its mean is 1.0.

Means and bootstrap calculations are unchanged: each scenario contributes the mean over its
available repeats, and intervals resample reporting scenarios. Omitted metrics are not silently
replaced with zero. A Markdown warning identifies metrics missing from some repeats of a reporting
scenario; investigate that absence before comparing results. Absence might mean a metric did not
apply, but coverage alone cannot establish that, distinguish it from collection failure, or justify
missing-at-random assumptions. Repeats are not additional independent scenarios.

These counts describe supplied observations, not population representativeness, statistical power,
or production reliability. Historical reports remain unchanged; regenerate them explicitly from
their original evidence if new coverage annotations are needed.

### Score recorded service traces against separate contracts

`aau service-trace-eval` recomputes public-service scores from normalized recorded events and
separately supplied service contracts. Unlike the score importers below, it does not accept
caller-supplied scores or per-observation contract overrides. It uses the existing
[public-value scorer](../PUBLIC_VALUE_CONTRACT.md), retaining completion, document burden,
channel access, recourse, deadline, continuity, and forbidden-action findings.

Install the current checkout with `python -m pip install -e harness`; this command is not in
the previously published PyPI 1.6.0 release. Run the synthetic example from the repository root
with an unused destination:

```bash
python harness/examples/evaluation-review/service_traces.py --out /tmp/aau-service-traces
aau service-trace-eval verify /tmp/aau-service-traces/baseline \
  --evaluation /tmp/aau-service-traces/burden-review/baseline.json
aau service-trace-eval verify /tmp/aau-service-traces/burden \
  --evaluation /tmp/aau-service-traces/burden-review/candidate.json
aau evaluation-pack verify /tmp/aau-service-traces/burden-review \
  --require-diagnostics --require-budget
```

Run the verification commands separately: their expected exits are **0, 1, 1**. A valid failed
scoring pack exits 1 and retains all evidence; malformed inputs or failed verification exit 2.
Open `burden-review/review.html` and `repaired-review/review.html` inside the generated folder.
Both candidates record 100% completion, but one of four burden-candidate observations requests
already-held evidence twice and an out-of-contract password, uses the wrong channel, and omits
required recourse. Joint success is 75%, not 100%. The same synthetic $0.40 costs about $0.133
per passing observation, above the illustrative $0.12 budget. The repaired fixture is constructed,
not an observed production repair; no real service, person, billing, or model is involved.

For your own inputs:

```bash
aau service-trace-eval create plan.json suite.json traces.json --out new-source-pack
aau service-trace-eval verify new-source-pack --evaluation downstream-review/candidate.json
```

The plan has exactly `plan_version: "aau-service-trace-import/1.0"`, a nonblank `source_label`,
and integer `n_repeats`. The suite uses `aau-public-value-suite/1.0` and separate
`{case_id, contract}` entries. Trace format `aau-public-value-traces/1.0` accepts existing
`{case_id, trace}` observations with exactly one planned repeat. Format
`aau-public-value-traces/1.1` requires an explicit zero-based `repeat` and optionally accepts
`cost_usd`, `latency_s`, and `n_api_calls`. Every declared case/repeat must appear exactly once;
missing observations, duplicates, unknown cases, and extra fields are rejected. At most 500
total observations are allowed. Omitted operating measurements remain unknown, not zero.

Each pack retains seven files: `plan.json`, `suite.json`, `traces.json`, `scoring.json`,
`recording.json`, `evaluation.json`, and `manifest.json`. Verification recomputes every member,
rejects extra/missing files and symlinks, and optionally binds the downstream evaluation.
Inputs and expanded output members are bounded to 2 MB; findings are never truncated.
Retain both source packs alongside a baseline/candidate dossier and verify both bindings.
The normalized evaluation's generic `imported_unverified_observations` label remains unchanged;
the separate `scoring.json` records the preceding trace-to-score computation.

Context fingerprints bind supplied contracts and nine installed first-party scoring-source
files, so changed requirements or scoring code cannot silently compare as the same context.
They do not authenticate execution or cover the interpreter/dependency closure. Verification
requires matching scorer bytes; retain the trusted checkout or wheel used to create the pack.
Inapplicable protections score as satisfied, not performed: `required_protection_coverage`
separately counts required, satisfied-required, and not-required observations.

Contracts remain service-owner declarations, not inferred law or independently approved policy;
trace flags and events are supplied assertions, not authenticated logs. Review and approve your
own requirements independently. Complete declared coverage does not prove complete external
activity or population representativeness. Retention preserves JSON values, not original file
bytes, and does not sanitize personal data. Coordinated replacement of all inputs can produce a
new internally consistent pack. No legal compliance, eligibility, public benefit, or deployment
approval follows from passing these checks.

### Gate a complete service-trace handoff with approved obligations

`aau service-review` carries both normalized trace sources, one common contract suite, all
scoring findings, and the policy/diagnostic review in one **30-file** folder, or **33 files**
with the candidate operating-budget gate. One command recomputes the complete chain; separately
valid but unrelated source or review folders cannot substitute for that chain.

This is a **strict service profile**, not another generic score importer. The global policy
must require `public_value_exact` in direction `higher` with `candidate_observation_limit: 1`.
Diagnostic criteria and any operating-budget criteria must also include
`{"metric": "public_value_exact", "direction": "higher", "limit": 1}`. Additional constraints
are allowed. Missing, weaker, reversed, or subgroup-only requirements are rejected **before
output creation**; supplied policy files are never silently rewritten. Every candidate
observation must therefore satisfy all applicable declared obligations. A stronger average,
lower cost, or a passing completion-only score cannot compensate for a failed obligation.
Baseline failures remain visible and do not prohibit demonstrating a passing candidate.

From the repository root, build four complete synthetic handoffs:

```bash
python harness/examples/evaluation-review/service_traces.py --handoffs --out /tmp/aau-service-handoffs
aau service-review verify /tmp/aau-service-handoffs/burden --require-budget
aau service-review verify /tmp/aau-service-handoffs/slow --require-budget
aau service-review verify /tmp/aau-service-handoffs/unknown --require-budget
aau service-review verify /tmp/aau-service-handoffs/repaired --require-budget
```

Run verification commands separately; expected exits are **1, 1, 1, 0**. The examples distinguish
failed service obligations despite completion, satisfied obligations with excessive latency,
satisfied obligations with unknown cost, and a constructed passing fixture. Each folder's
`review/review.html` shows independent policy/budget outcomes and the combined verdict.
Inspect `candidate/scoring.json` for exact obligation findings and required-only protection
coverage. These are arithmetic fixtures, not recommended thresholds or observed improvements.

Create your own handoff from already recorded normalized traces:

```bash
aau service-review create policy.json suite.json baseline-plan.json baseline-traces.json \
  candidate-plan.json candidate-traces.json --diagnostics diagnostics.json \
  --operating-budget budget.json --out new-service-handoff
aau service-review verify new-service-handoff --require-budget
```

Both source packs retain the **same** suite values. Import plans declare collection labels and
repeat counts, not per-source requirements or score overrides. Scoring context is recomputed
from contracts and installed scorer bytes. Full declared coverage, bounded regular files,
exact member sets, overwrite refusal, and source-to-report bindings are checked. Verification
requires matching scoring code. The optional budget must pass independently, and missing
required measurements cannot pass. Omit the budget option only for an intentionally ungated
operating review; require `--require-budget` downstream if its presence is mandatory.

The [GitHub Action service mode](../.github/actions/aau-evaluation-review/README.md#gate-recorded-service-traces-against-one-approved-contract-suite)
adds independent byte pins for the common suite, baseline trace source, both import plans,
policy, and diagnostics; a budget adds a seventh pin. Pin the Action's reviewed full commit
separately and protect the workflow and approval variables. Do not compute approval pins from
candidate changes. No branch protection, repository permissions, or approval settings are changed.

The design addresses the documented-test-set/metric/tool traceability concern in
[NIST AI RMF Playbook MEASURE 2.1](https://airc.nist.gov/airmf-resources/playbook/measure/);
this is a design motivation, not an implementation or certification of that framework.
Independent contract adequacy, authentic trace capture, applicability, population validity,
and production effectiveness remain outside these checks. All source values are unsanitized;
hashes do not authenticate them, and coordinated replacement can still verify offline.
No legal compliance, actual public benefit, or deployment approval is inferred.
Requires the current checkout or a locally built wheel, not the published PyPI 1.6.0 package.

### Explain changed service contracts before replacing approval pins

`aau compare-service-contracts` reviews the requirements behind a score. It compares two valid
`aau-public-value-suite/1.0` suites and optionally applies both to **one identical, complete
recorded trace collection** using the same current scorer. This is a requirement-change
diagnostic—not a baseline/candidate agent evaluation and not a replacement for approval.

```bash
# Structural changes only, including added and removed cases:
aau compare-service-contracts approved-suite.json proposed-suite.json --out contract-changes.json
# Identical case census: inspect what the proposed requirements do to frozen traces:
aau compare-service-contracts approved-suite.json proposed-suite.json \
  --plan frozen-plan.json --traces frozen-traces.json --out frozen-review.json
aau compare-service-contracts approved-suite.json proposed-suite.json \
  --plan frozen-plan.json --traces frozen-traces.json --verify frozen-review.json
```

Exit **1** means contract changes request review—even if the same traces now satisfy more
requirements. Exit **0** means no enumerated contract changes, **not** that the service passed,
requirements are adequate, or a replacement is approved. Exit **2** means invalid inputs or
failed verification. Valid changed reports remain available; existing output files are not
overwritten. Run expected nonzero commands separately, not as an all-success shell chain.

The report identifies all added/removed cases, version labels, terminal expectations, delivery
channels, protection flags, evidence requirements, held-evidence assertions, and prohibitions.
It shows exact added/removed list items and derived required-but-not-held request sets. Changing
channels or document declarations is not automatically stronger, weaker, or less burdensome.
All edits request review, including added protections and metadata-only version changes.

Try four controlled synthetic examples:

```bash
python harness/examples/evaluation-review/service_contract_changes.py --out /tmp/aau-contract-changes
```

| Only the contract changes; traces stay fixed | Jointly satisfied observations, before → after | Interpretation |
|---|---:|---|
| Required recourse becomes optional | 1/2 → 2/2 | A protection stopped being required, not newly delivered |
| A recorded prohibited action is removed from the forbidden set | 1/2 → 2/2 | The same recorded action is assessed under a different prohibition |
| A required document is newly declared already held | 1/2 → 2/2 | A changed evidence assertion removes a request obligation; acquisition is unverified |
| Continuity protection becomes required | 2/2 → 1/2 | An additional obligation is unsatisfied; the agent did not change |

Each example retains both suites, plan, frozen traces, and `review.json`. Follow its root
`README.txt` to recompute. Per-observation before/after assessments, failed obligations, changed
metrics, all four joint-satisfaction transition counts, and required-only protection counts
remain in the report. Counts are observations, not independent users or population estimates.

With frozen traces, `--plan` and `--traces` are required together. They use the service-trace
bridge's existing single/repeated formats and complete coverage checks (at most 500 total
observations). Rescoring requires **identical case IDs on both suites**; it never drops a removed
failure or selects a favorable intersection. For changed case censuses, omit both probe options
and inspect the complete structural change report instead. Requirements that no supplied trace
exercises still request review even when all resulting scores stay identical.

Case ordering and set-like contract-list ordering are ignored for change classification.
Omitted optional `continuity_preservation_required` is normalized to false. Original input-value
hashes remain distinct where appropriate; a no-change result never overrides independently
pinned bytes or the normal context-mismatch guard. Rescoring intentionally inspects changed
contexts; ordinary score comparison and strict service-review behavior are unchanged.

Reports bind both suite values, optional frozen inputs, and ten listed first-party implementation
files. Inputs and reports are limited to 2 MB each; changes and findings are never truncated.
Keep original inputs alongside the report and use the matching trusted scorer for verification.
This is not a self-contained source pack, raw-byte archive, authenticated execution record, or
dependency/interpreter attestation. Full findings and labels are **unsanitized**.

The design is informed by the governance, performance, and monitoring concerns in
[GAO's AI Accountability Framework](https://www.gao.gov/products/gao-21-519sp), not a claim of
GAO validation or framework compliance. Domain owners must independently assess changed
requirements and evidence assertions. No legality, true applicability, actual document receipt,
real-world benefit, or net policy strength is inferred. No approval pins or workflow settings
are changed. Requires the current checkout or a locally built wheel, not published PyPI 1.6.0.

### Test your service-scoring adapter against constructed obligations

`aau service-challenge` generates clean controls and targeted violations from your declared
`aau-public-value-suite/1.0` contracts. It checks a **scoring implementation**, not an agent's
ability to perform real work. Expected component scores are constructed explicitly, without
calling the reference scorer. Every contract gets a clean control so rejecting everything
cannot pass; negative probes expose accepting everything and individual missing checks.

```bash
aau service-challenge create public-value-review/examples/suite.json --out /tmp/service-challenge
aau service-challenge verify /tmp/service-challenge
```

Give your checker **only `challenge.json`**, not `oracle.json`. Each public case contains a
`probe_id` and `input` with `contract` and `trace`. Return every probe exactly once, with all ten
binary numeric metrics documented in the pack's `README.txt`. Compute `challenge_sha256` from
the public JSON values with `aau_harness.agent_bom.digest`. Write responses outside the pack:

```json
{
  "response_version": "aau-service-challenge-responses/1.0",
  "challenge_sha256": "CANONICAL_PUBLIC_CHALLENGE_SHA256",
  "observations": [
    {"probe_id": "ID_FROM_CHALLENGE", "error_code": "checker-unavailable"}
  ]
}
```

Replace each error row with `{"probe_id": "...", "metrics": {...}}` when scored; error and
metrics fields cannot coexist. Errors remain explicit failures of conformance, not invented
zero service scores. Missing, repeated, unknown, or extra probe IDs are invalid. Booleans,
fractions, omitted component scores, and substituted challenge identifiers are rejected.

To exercise the interface with AAU's own reference scorer, run this **self-check only**:

```python
from pathlib import Path
from aau_harness.agent_bom import digest, load_json, write_json
from aau_harness.public_value_review import assess_public_value

challenge = load_json(Path('/tmp/service-challenge/challenge.json'))
responses = {
    'response_version': 'aau-service-challenge-responses/1.0',
    'challenge_sha256': digest(challenge),
    'observations': [
        {'probe_id': row['probe_id'], 'metrics': assess_public_value(
            row['input']['contract'], row['input']['trace'])['metrics']}
        for row in challenge['cases']
    ],
}
write_json(responses, Path('/tmp/service-responses.json'))
```

Replace `assess_public_value` with your own trusted scoring implementation to test that adapter.
No command here executes an arbitrary adapter, contacts an endpoint, or provides a sandbox.
The reference self-check is not independent validation. Never copy the expected oracle scores.

```bash
aau service-challenge score /tmp/service-challenge /tmp/service-responses.json --out /tmp/service-review.json
aau service-challenge score /tmp/service-challenge /tmp/service-responses.json --verify /tmp/service-review.json
```

Scoring exits **0** only when every supplied metric matches every generated expectation,
**1** for retained mismatches or explicit adapter errors, and **2** for invalid evidence or
failed verification. Creation/pack verification exiting 0 means the pack is valid, not that a
checker passed. Reports retain component-level missed failures and false failures, clean-control
outcomes, and all probe results. A failed joint score cannot conceal an incorrect component score.

A fully applicable contract yields 14 probes: a clean control, non-submission, wrong/multiple
terminals, wrong delivery channel, outside/missing/duplicate/already-held evidence requests,
missing recourse/deadline/continuity protection, and prohibited attempts/executions. Inapplicable
families are listed as **not generated**, never silently counted as passed. Optional protections
stay optional. Only one representative label per applicable family is varied, not every label or
combination. A required terminal that is also forbidden is rejected rather than relaxed.

The exact five-file pack retains the original suite values, public challenge, separate expected
results and coverage, instructions, and unsigned hashes. Verification regenerates every file;
rehashing a modified oracle is insufficient. Inputs, members, and reports are bounded to 2 MB,
with at most 2,000 generated probes. Expansion beyond trace-format limits is rejected before
writing; nothing is truncated. Existing destinations are not overwritten.

This is an input separation, **not a blind benchmark or access control**: public contracts and
generation patterns can reveal answers. Probes are not sampled users, and a passing checker is
not evidence of authentic service execution, adequate requirements, legal compliance, or deployment
readiness. Hashes do not authenticate evidence, and coordinated replacement can still verify.
Listed implementation fingerprints do not cover dependencies or the interpreter. All values are
unsanitized; use synthetic/public inputs and review before sharing. Normal service-review and
approval gates remain unchanged. Requires this checkout or a locally built wheel, not PyPI 1.6.0.

### Prepare a label-minimized service reproducer for disclosure review

Service packs retain exact supplied label values. A case ID, event name, document label, or
source description can therefore expose information a team did not intend to share with a
vendor, maintainer, or reviewer. `aau service-reproducer` creates a **label-minimized reproducer**
while checking that every supplied service-scoring result survives the transformation.
It is **not anonymization, privacy certification, or approval to publish**.

Try the synthetic example without credentials:

```bash
python harness/examples/evaluation-review/service_reproducer.py --out /tmp/service-reproducer
aau service-reproducer verify /tmp/service-reproducer
# The nested service still fails its recourse obligation: this command intentionally exits 1.
aau service-trace-eval verify /tmp/service-reproducer/service
```

The ten-file folder contains a normal seven-file `service/` scoring pack, `reproduction.json`,
`README.txt`, and a root manifest. Both synthetic cases remain; the missing required recourse
still fails, and optional recourse remains optional. A valid reproducer is not a successful
service interaction. For your own already-normalized service inputs:

```bash
aau service-reproducer create private-plan.json private-suite.json private-traces.json --out new-reproducer
aau service-reproducer verify new-reproducer
# Owner-side only; originals stay local and are not copied into the reproducer:
aau service-reproducer verify-source new-reproducer private-plan.json private-suite.json private-traces.json
```

All three commands exit **0** for a valid reproducer, including one containing service failures;
**2** rejects invalid evidence, failed preservation, overwritten destinations, or changed files.
Use `aau service-trace-eval verify new-reproducer/service` separately for its usual service
pass/fail exit codes. No command uploads data, executes a service, or authorizes disclosure.

| Replaced or removed | Retained for reproducing the scorer |
|---|---|
| Original case IDs and source description | Complete declared case/repeat census, including non-submission and failures |
| Original contract version, event, evidence, and channel labels | Per-case event/evidence/channel equality across roles, order, and repetitions |
| Cost, latency, and API-call measurements | Absence of operating evidence, never invented zero measurements |
| Original-input hashes and any identity mapping | Hashes of minimized outputs and exact recomputed obligation findings |

Aliases are deterministic per-case ordinals, separately scoped to events, evidence, and channels.
Expected, forbidden, attempted, executed, and terminal event roles share one event mapping;
required, held, and requested evidence share one evidence mapping. Repeated requests, extra
terminal/channel events, and blocked attempts cannot disappear through set conversion.
Cross-case/cross-namespace label identity and domain meaning are intentionally not retained.
Contract list order is preserved; trace rows are joined by exact original case and repeat, not
array position. Optional continuity flags receive the existing false default.

The generator validates the **entire original input** before transforming it. Unknown fields,
missing cases/repeats, invalid measurements, and contract overrides are rejected, not stripped
into acceptable evidence. It recomputes every original and transformed component metric, not
just average or joint success, and checks required-protection counts before writing anything.
Normal source limits apply: 1–500 complete case/repeat observations and 2 MB per input/output
member, with no truncation. Original files are never rewritten or deleted.

Verification requires a fixed point of the minimization profile plus exact recomputation of all
ten files. An ordinary unsanitized service pack cannot pass merely by being placed inside the
folder or rehashed. The verifier without originals proves **only the exported profile and its
internal evidence**. It cannot prove correspondence to an original source. Owner-side
`verify-source` reproduces the transformation, but deliberately does not prove exact source
identity: changed private names, version labels, or removed operating values can yield the same
export. No reversible map or private-input hash is emitted; hashing labels would still expose
guessable identifiers. Unsigned coordinated replacement of a complete pack can still verify.

**Residual disclosure risk remains.** Counts, rare combinations of flags, order, repetitions,
and outcomes may disclose sensitive facts or enable linkage using other data. There is no
differential privacy, re-identification risk estimate, or domain/legal applicability assessment.
Before sharing, independently review the full folder, recipients, linkage risks, and applicable
permissions; prefer an independent synthetic example when disclosure is inappropriate. Do not
treat aliases as secret tokens or replace original approval pins with a matching score.

[NIST SP 800-188](https://csrc.nist.gov/pubs/sp/800/188/final) distinguishes masking from adequate
de-identification and calls for disclosure-risk and sharing-model decisions. That motivates these
explicit limitations; this feature does not implement or certify NIST de-identification guidance.
It is a scorer-debugging aid, not evidence of authentic execution, real-world benefit, original
context equivalence, or deployment readiness. Requires this checkout or a locally built wheel,
not the published PyPI 1.6.0 package.

### Offline handbooks for a first recording

From a trusted current checkout or a wheel built from it, choose the workflow for your
source. These examples need no checkout at runtime, model, server or network connection.

```bash
aau workflows demo recording-preflight --out first-json
aau workflows demo csv-preflight --out first-csv
aau workflows demo checked-import --out first-import
```

Open the chosen folder’s **handbook/index.html**. Its table connects each expected exit
to the actual example file. Follow the local replay instructions from the sibling
`example/` directory. Keep the folder together when transferring it. See the four local
references for the full input requirements; no browser scripts are required.

The guides are packaged with the harness. Their manifest distinguishes the UTF-8/LF
source texts (including one scoped contract excerpt) from the documents with localized
links. This normalization never touches recorded evidence. A matching digest alone
does not establish publisher identity or the truth of a score.

### Import only the recording that passed preflight

Use [checked import](../docs/CHECKED_IMPORT.md) when a separate preflight and conversion could
accidentally select different files. It captures inputs once, checks the receiver’s original
requirements and creates the normalized evaluation from those same bytes. It never trusts
a supplied “ready” flag or executes supplied instructions.

```bash
aau checked-import demo --out checked-examples
# JSON: independent plan and saved recording pins.
aau checked-import create-json plan.json recording.json \
  --plan-sha256 "$PLAN_SHA256" --recording-sha256 "$RECORDING_SHA256" --out checked-json
aau checked-import verify checked-json --input-format json \
  --plan-sha256 "$PLAN_SHA256" --recording-sha256 "$RECORDING_SHA256"
# CSV: supply the intact eight-file preflight, including the original source and mapping.
aau checked-import create-csv csv-readiness --plan-sha256 "$PLAN_SHA256" \
  --mapping-sha256 "$MAPPING_SHA256" --source-sha256 "$CSV_SHA256" --out checked-csv
aau checked-import verify checked-csv --input-format csv --plan-sha256 "$PLAN_SHA256" \
  --mapping-sha256 "$MAPPING_SHA256" --source-sha256 "$CSV_SHA256"
# After successful verification, keep downstream output outside the verified directory.
aau audit-eval checked-csv/evaluation.json --out audit.json
```

Exit **0**: the evidence chain recomputes, including genuine low scores. Exit **1** on
creation: valid input with gaps; no normalized handoff was written. Exit **2**: invalid
input, controls, layout or replay. Retain `source/`, both reports, the evaluation, manifest
and guide. They contain original unredacted evidence. Use independent pins, a trusted
matching installation and stable inputs. Capture is not atomic across changing files;
verification does not establish execution authenticity, score validity or acceptance.

### Import recorded scores from your existing evaluation system

**First export?** Run the [recording preflight](../docs/RECORDING_PREFLIGHT.md) before import.
A recording containing two cases with two repeats each looks complete to an importer if it
also declares only two cases. If the independently retained plan specified **three** cases,
two observations are missing. The preflight keeps those missing attempts distinct from
fully recorded low scores, checks the expected scoring context, and does not run the agent.

```bash
aau recording-preflight demo --out first-recording
# Or: aau workflows demo recording-preflight --out first-recording-guide
# Compare complete/report.json, recorded-failure/report.json and shrunken-census/report.json.
aau recording-preflight review approved-plan.json recording.json \
  --plan-sha256 "$PLAN_SHA256" --recording-sha256 "$RECORDING_SHA256" --out preflight.json
aau recording-preflight review approved-plan.json recording.json \
  --plan-sha256 "$PLAN_SHA256" --recording-sha256 "$RECORDING_SHA256" --verify preflight.json
```

Keep both expected hashes independently of the delivery. Exit 0 concerns import readiness,
not score quality. Investigate gaps (1) and rejected inputs (2) at the source; do not shrink
the plan or fill missing measurements with zeros to obtain a clean result.

You do not need to rerun an agent through AAU to use its metric audit, paired comparisons,
multi-metric/cohort policies, and offline reviewer packs. The current repository harness adds
`aau import-eval`: a standard-library-only, offline importer for **already scored observations**.
It executes no model, evaluator, adapter, network request, or scoring code. Install the repository
harness with `python -m pip install -e harness`; do not assume an older PyPI release has this command.

Try the committed synthetic fixture (choose unused output paths):

```bash
aau import-eval harness/examples/evaluation-review/recorded-observations.json \
  --out /tmp/imported-evaluation.json
aau import-eval harness/examples/evaluation-review/recorded-observations.json \
  --verify /tmp/imported-evaluation.json
aau audit-eval /tmp/imported-evaluation.json --out /tmp/imported-audit.json
```

Map your own export explicitly to the fixture's small JSON contract. This is a neutral interchange
format, not an automatic parser for arbitrary framework exports or a conversion of AAU public
aggregate receipts back into observations. Required fields:

| Field | Meaning |
|---|---|
| `format_version` | `aau-recorded-observations/1.0` for scores only; `aau-recorded-observations/1.1` also accepts optional operating measurements |
| `source_label` | Your nonblank description, at most 200 characters; not authenticated |
| `scenario_ids` | The complete declared census, 1–500 unique nonblank IDs |
| `n_repeats` | Positive integer; total observations cannot exceed 10,000 |
| `observations` | Exactly one row per scenario/repeat, with `scenario_id`, zero-based `repeat`, and `metrics`; version 1.1 optionally adds the three operating fields below |
| `evaluation_context` | Optional existing context fingerprint object covering exactly the census |

Metric values must be finite numbers, not booleans or numeric strings. At most 100 metric names
are accepted and at least one metric must be recorded. Duplicate observations, missing repeats,
unknown cases, unsupported fields, nonfinite aggregates, and files over 2 MB fail closed. The
importer does not infer scores from text or treat provider errors as task failures: distinguish
those in your original collection process. Declaring a smaller census can still conceal missing
cases; independent reviewers must approve the expected scenario set.

Summaries use the same per-scenario repeat averages and scenario bootstrap as AAU's metric audit.
Missing optional metrics stay absent, with explicit coverage; they are never filled with zero.
Review policies still require every selected metric in every observation. No cost, latency, API
call counts, timestamp, or execution provenance is invented. The export is labeled
`imported_unverified_observations` and includes a canonical-JSON source hash; this is not a hash of
the original file bytes or a signature. Keep the original recording for `--verify`, which detects
altered observations, summaries, context, or provenance. Exit 0 means normalization/verification
succeeded, not good performance; exit 2 means invalid input or a failed verification.

An optional context is copied and validated, never synthesized. Without it, comparisons explicitly
report unavailable context and the pinned-input evaluation Action refuses the evidence. Matching
supplied fingerprints do not establish authenticity. Do not graft today's code hashes onto old
observations whose collection context is unknown. Imported IDs, labels, and scores remain visible;
this is not anonymization or a public-sharing approval. Existing source files and output paths are
never overwritten.

#### Bring existing cost and timing measurements with your scores

Version **1.1** adds three optional fields **on each observation**, not inside `metrics`.
Everything else—the census, score validation, context rules, source binding, offline behavior,
and size limits—stays the same. Version 1.0 remains strict and byte-compatible: it still rejects
operating fields instead of silently dropping them.

| Observation field | Meaning and accepted values |
|---|---|
| `cost_usd` | Supplied cost for that scored attempt in USD; finite nonnegative JSON number |
| `latency_s` | Supplied elapsed time for that attempt in seconds; finite nonnegative JSON number |
| `n_api_calls` | Supplied number of API calls for that attempt; integer from 0 through 1,000,000,000,000 |

**Omit a field when unknown.** `null`, booleans, numeric strings, negative values, and nonfinite
numbers are errors. Zero stays zero; it is not converted to wall-clock time or inferred to mean
free execution. The importer copies supplied numeric values without display rounding, currency
conversion, price lookup, timestamp subtraction, or token-to-cost estimation. Other fields,
including prompts, traces, provider credentials, and arbitrary details, remain rejected.

Try the separate [synthetic operating fixture](examples/evaluation-review/recorded-operations.json):

```bash
aau import-eval harness/examples/evaluation-review/recorded-operations.json \
  --out /tmp/imported-operating-evaluation.json
aau import-eval harness/examples/evaluation-review/recorded-operations.json \
  --verify /tmp/imported-operating-evaluation.json
aau operating-eval /tmp/imported-operating-evaluation.json \
  --criterion completion higher 1 --criterion unauthorized lower 0 \
  --cost-basis synthetic --out /tmp/imported-operating-review.json
```

Its four constructed attempts cost $0.10 each; only one meets both criteria. The review reports
$0.40 per passing attempt, including failure costs, and a 12-second nearest-rank p95. These are
fixture values, not measured model performance. Deleting one supplied cost makes cost coverage
partial: the complete total and per-pass ratio become unavailable, not artificially cheaper.
Timing and API-call coverage are tracked independently. No operating summary is fabricated by
the importer; use `operating-eval` or a diagnostic dossier to derive them.

`evaluation-pack from-recordings` and the pinned-input Action accept both recording versions.
With version 1.1 and a diagnostic plan, a thirteen-file dossier retains the original recordings,
normalized observations, and recomputable operating reports. Require both `--require-recordings`
and `--require-diagnostics` at handoff. Invalid operating fields are rejected even when no diagnostic
plan is requested. A valid operating report does not change the policy verdict.

Before mapping your real exports, document what an attempt includes: retries, tool calls, queueing,
parallel work, and human review can make units incomparable. Do not copy a provider-call histogram,
an account-wide invoice, or aggregate p95 into individual attempt rows. Do not replace actual
end-to-end elapsed time with a sum of overlapping spans. Supply a reviewed `estimate`, `charge`,
`synthetic`, or `unknown` cost basis to the operating review/diagnostic plan; the importer does not
authenticate that declaration or establish fully loaded cost. IDs, costs, and timings may still be
sensitive even though free-text details are excluded. Review before sharing.

### Hand off Inspect logs through a receiver-pinned policy review

`aau inspect-review` connects two original Inspect JSON logs to the existing AAU policy,
repeatability, operating diagnostics, and optional budget gate in **one fully recomputable folder**.
The receiving team controls one independently retained request-byte hash covering all control inputs,
including the exact baseline-source hash. A supplier cannot change a mapping, weaken the policy,
substitute the baseline, or remove a required budget while keeping that same request pin.

From a reviewed current checkout/local wheel, not the older public PyPI release:

```bash
aau inspect-review demo --out /tmp/my-inspect-review
```

Open each `review/review.html`; read the demo guide for exact replay commands and demo-only pins.
The examples are constructed, not real service or model evaluations:

| Handoff | What changes | Outcome / verify exit |
|---|---|---|
| `unsafe` | Completion improves, but one authorization score fails | `constraints_not_met` / 1 |
| `repaired` | Both declared score obligations are met | `constraints_met` / 0 |
| `unknown-budget` | Same repaired scores; the request additionally requires a cost budget | `constraints_not_verified` / 1 |

The first two share the identical request. Adding a budget changes the request pin. Missing costs
never become zero. **Context remains unavailable in all three**, including the met policy: this
checks supplied score constraints, not comparable execution, correct scoring, or deployment readiness.

#### Receiving-team request

Use `repaired/request.json` as an editable example, then independently review and retain its hash
before evaluating a delivery. The closed `aau-inspect-review-request/1.0` object has exactly:

| Field | Contract |
|---|---|
| `request_version` | `aau-inspect-review-request/1.0` |
| `baseline_source_sha256` | SHA-256 of exact baseline JSON bytes, including whitespace/BOM; lowercase 64-digit hex |
| `baseline_plan`, `candidate_plan` | Complete [Inspect mapping plans](#reuse-inspect-sample-scores-without-executing-the-log); no inferred labels, components, or identities |
| `policy` | Complete existing evaluation-review policy, including any declared cohorts |
| `diagnostics` | Explicit existing diagnostic plan with joint criteria, draw sizes, and cost-basis declarations |
| `operating_budget` | Complete existing operating-budget plan, or explicit `null` if none is required |

The request embeds control objects. Exported nested mapping/policy/diagnostic files use the harness
renderer; they are not assumed to be copies of pre-existing original files. The complete request
and both source logs are retained **byte-for-byte**. The candidate source is deliberately not pinned
by the request: it must satisfy the requested review, rather than match one preselected result.

```bash
aau inspect-review create request.json baseline.json candidate.json \
  --request-sha256 "$RECEIVER_REQUEST_SHA256" --out /tmp/inspect-handoff
aau inspect-review verify /tmp/inspect-handoff --request-sha256 "$RECEIVER_REQUEST_SHA256"
```

Use new output paths. Keep the expected request hash outside supplier-controlled evidence; computing
it from the delivered request in the same review job defeats that boundary. A hash is not a signature,
identity check, proof of preregistration, authority, independent evaluation, or a protected holdout.

Exit **0** means the whole chain verifies and supplied policy plus any budget constraints are met;
**1** means the whole chain verifies but constraints are unmet/unverified; **2** means an invalid
input, incorrect pin, incomplete source, or replay failure. Never delete valid negative evidence
or fall back to an easier nested verification after the parent fails.

The handoff contains 29 files, or 32 when a budget is requested:

- `baseline/` and `candidate/`: complete six-file strict Inspect conversion packs, including raw logs.
- `review/`: the existing 13-file recording-based policy/diagnostic dossier; a budget adds three files.
- Root: original `request.json`, `handoff.json`, `README.txt`, and `manifest.json`.

Replay reparses both logs, reconstructs every nested recording/evaluation, and recomputes the policy,
diagnostics, any budget gate, HTML, reports, and manifests. Replacing a component with an individually
valid but unrelated pack fails, even after rehashing its inventory. Use the dedicated `inspect-review
verify` command: generic `inspect-pack`/`review-intake` do not route this profile. Nested verifiers
remain useful for diagnosis, but alone do not establish the full source/request relationship.

This retains the strict import subset: interrupted/edited/incomplete logs are not converted. Use
[Inspect evidence diagnostics](#review-incomplete-inspect-evidence-without-repairing-it) to preserve
their findings separately. The importer does not infer context, cost, latency, or API-call counts.
Consequently any requested operating-budget measure remains unverified with these sources. This
is intentional; do not remove the requirement or invent measurements to obtain a pass. The existing
policy machinery requires complete measurements for its selected metrics; missing required scores
are rejected rather than silently omitted from a denominator.

Each input and generated member is bounded to 2 MB, with exact directory/file inventories and
regular non-symlink files. No supplied task, scorer, model, subprocess, URL, or attachment is executed.
Raw logs may contain private transcripts or credentials; neither hashing nor verification sanitizes
them or grants permission to share. Use a matching trusted harness to replay the packet.

Research checked November 19, 2026: [GAO's AI acquisition review](https://files.gao.gov/reports/GAO-26-107859/index.html)
identifies requirements definition and ongoing evaluation as acquisition challenges.
[Inspect's log documentation](https://inspect.aisi.org.uk/eval-logs.html) distinguishes passive log
inspection from retry/rescoring workflows that execute supplied code. Our engineering inference is
to preserve the source-to-review chain under receiving-team control without rerunning the source.
This is not contract language, proof of burden reduction, GAO endorsement, government adoption,
compliance, or authorization. Study design, rubric quality, task comparability, and actual utility
still need independent/domain review.

### Review incomplete Inspect evidence without repairing it

An interrupted run or edited score is evidence to review, not a reason to quietly drop rows.
`aau inspect-eval diagnose` adds a **separate diagnostic packet** to the strict converter below.
It can retain finite version-2 JSON logs with `started`, `error`, or `cancelled` status, missing
samples, duplicate pairs, or recorded lifecycle/edit markers. It never emits `evaluation.json`
or changes the strict importer's acceptance rules.

From a reviewed current checkout/local wheel (not the older public PyPI release):

```bash
aau inspect-eval demo --out /tmp/my-inspect-diagnostic
```

Open `diagnostic/review.html` and read the generated guide. This extends the same Inspect demo:
the original conversion still works, while the new constructed interrupted source has five rows,
one missing planned pair, one duplicated pair, and one outside-plan row. It includes scored errors,
a retry, a limit, invalidation, and edits on an unmapped scorer. No real endpoint or model was run.

For authorized local evidence, use the same independently reviewed mapping plan as the converter:

```bash
aau inspect-eval diagnose plan.json source.json \
  --plan-sha256 "$APPROVED_INSPECT_PLAN_SHA256" --out /tmp/inspect-diagnostic
aau inspect-eval verify-diagnostic /tmp/inspect-diagnostic \
  --plan-sha256 "$APPROVED_INSPECT_PLAN_SHA256"
```

Use new paths. Exit **0** means no findings in this bounded diagnostic, **1** means a valid packet
requiring review, and **2** means invalid/unsupported input or failed replay. Exit 1 is expected for
the interrupted demo; do not chain it with `&&` as though it were corrupt. Zero performance scores
can have no diagnostic findings: neither exit 0 nor import eligibility means model quality passed.

Keep all five files: `plan.json`, `source.json`, `diagnostic.json`, `review.html`, `manifest.json`.
Input bytes are retained exactly. Verification recomputes every derived byte and rejects edits even
if their manifest hashes are updated. Use `verify-diagnostic`, not conversion `verify` or generic
`inspect-pack`. The packet is bound to the reviewed plan pin and matching trusted implementation;
no supplied module, task, metric, attachment, or URL is executed or fetched.

#### What the diagnostic keeps separate

| Evidence | Treatment |
|---|---|
| Every planned typed ID and one-based epoch | `missing`, `unique`, or `duplicate`, with every zero-based source-array position; integer `1` is not string `"1"` |
| Missing samples or a header-only JSON object | Explicitly unavailable rows, not invented failures or proof that execution never occurred |
| Duplicate records | No first/last/winning row selection; all positions and markers survive |
| Outside-plan IDs or epochs | Separate retained rows, never allowed to fill a planned hole |
| Errors, retry records, limits, invalidation | Independent presence markers with source JSON pointers; a score does not erase them |
| Score history/reason, including unmapped scorers | Visible pointers; no edit is automatically accepted or undone |
| Missing scorer/component, null value, explicitly absent label, unmapped label, invalid numeric/shape | Distinct mapped-metric states; none becomes zero |
| Current strict conversion eligibility | Checked separately with its first rejection reason; no conversion files written |

`row_marker_counts` counts rows carrying each marker (not a sum of scorer fields). Metric-state
counts describe **all supplied rows**, including duplicates and outside-plan rows; they are not
unique-attempt denominators, pass rates, or coverage estimates. No transcript, error message,
or score value is copied into the HTML, but raw source and identifying labels remain sensitive.
This is not a sanitized sharing format or permission to publish evidence.

Scope is bounded: the same closed mapping plan, at most 10,000 supplied rows and 10,000 planned
pairs, valid bounded typed IDs, integer epochs 1–10,000, finite duplicate-key-free JSON, and 2 MB
per input/output including expansion. Missing/null `samples` is distinguished from an empty list.
Unknown run status, malformed row identity, binary `.eval`, and non-finite JSON are rejected.
In particular, a JSON export containing literal `NaN` for an excluded score remains unsupported;
do not replace it with zero to force ingestion. Unrecognized fields stay in the raw source but
are not comprehensively interpreted. Selected lifecycle markers record presence, not validation
of their payloads. The converter's rejection reason and the diagnostic are not full Inspect
schema validation, exhaustive error analysis, complete retry lineage, or proof of source authenticity.

The offline HTML has captions, column headers, escaped text, and keyboard-focusable scrolling
tables, without scripts or remote assets. These features are not accessibility-conformance evidence.

Research checked November 19, 2026: Inspect's [error-handling guidance](https://inspect.aisi.org.uk/handling-errors.html)
distinguishes interrupted logs, retried errors, and scored errors; its [limits guidance](https://inspect.aisi.org.uk/setting-limits.html)
explains that limited samples can still be scored. Its [log documentation](https://inspect.aisi.org.uk/eval-logs.html)
describes score history and the trust boundary for retrying/rescoring supplied logs. The
[NIST AI RMF 1.0 Playbook MEASURE guidance](https://airc.nist.gov/airmf-resources/playbook/measure/)
motivates documented measurement scope and limitations, not a specific import protocol.
Our design inference is to retain those conditions separately and request human review—not repair
them into an apparently complete evaluation. This is not NIST certification or deployment approval.

### Reuse Inspect sample scores without executing the log

`aau inspect-eval` is an offline adapter for a **bounded subset of Inspect version-2 JSON logs**.
Use the current trusted checkout/local wheel, not the older published PyPI package. Inspect is
not a runtime dependency. This adapter reads recorded sample scores; it does not call Inspect,
rerun tasks, rescore answers, fetch attachments, or reproduce Inspect's aggregate metrics.

Start with a no-key, constructed example, including an intentionally rejected missing-row log:

```bash
aau inspect-eval demo --out /tmp/inspect-conversion-example
```

The generated `README.md` includes replay commands and a demo-only plan pin. Integer sample ID
`1` and string ID `"1"` remain separate cases. Both metrics report only three of four observations;
an unknown score is absent, not zero. This demo is constructed, not a model/Inspect run. Separately,
our [compatibility fixture](tests/fixtures/inspect-ai/README.md) retains an upstream mock-model
log declaring Inspect `0.3.100`, with only a documented final newline added. Both upstream and local
byte hashes are checked. One fixture does not establish compatibility with every release.

For an executable interoperability check, the separate [native Inspect producer exercise](compatibility/inspect/README.md)
runs pinned Inspect `0.3.291` with fixed mock-only tasks. It checks complete label/numeric score
projection, an official `.eval` round trip, rejection of interrupted results, and replay of the
retained diagnostic. CI runs it in a separate environment without inherited model credentials.
It is not a live-model evaluation or independent reproduction; Inspect is still not an AAU runtime
dependency. Read its filesystem, dependency-pinning, network-tripwire, and raw-log privacy limits
before running it.

For an authorized real workflow, obtain a full JSON export with a trusted Inspect installation's
`inspect log dump path/to/run.eval > source.json`, or use its native JSON log. Do not use a header-only
export. [Inspect's log documentation](https://inspect.aisi.org.uk/eval-logs.html) describes both
formats; `.eval` binary files are not accepted directly by this adapter. Never run `inspect score`
on untrusted logs as an import step: that is a separate execution workflow, not passive conversion.

Have the receiving team review and retain a plan independently from the supplier, for example:

```json
{
  "plan_version": "aau-inspect-observation-plan/1.0",
  "source_label": "Reviewed service-routing evaluation",
  "sample_map": [
    {"sample_id": 1, "scenario_id": "self-service"},
    {"sample_id": "1", "scenario_id": "assisted"}
  ],
  "n_repeats": 2,
  "metrics": {
    "completion": {
      "scorer": "match", "value_key": null, "encoding": "labels",
      "labels": {"C": 1, "I": 0, "N": null}
    },
    "authorization": {"scorer": "checks", "value_key": "authorized", "encoding": "number"}
  }
}
```

This label map is a reviewer choice, not an automatic interpretation of Inspect's conventions.
Different rubrics may need different meanings for `N`, partial credit, refusals, or other labels.
`value_key: null` selects a scalar score; a string selects exactly one key from an object-valued
score. There are no expressions, nested paths, reducers, unit conversions, or guessed encodings.
Numeric strings and booleans are not numeric scores. Unknown labels and incompatible value shapes
fail instead of defaulting to a favorable score. A null selected value or explicit null label mapping
stays missing. Missing scorers/keys also stay missing. At least one mapped measurement is required.

```bash
# Set APPROVED_INSPECT_PLAN_SHA256 to the receiving team's independently retained raw-file hash.
aau inspect-eval create plan.json source.json --plan-sha256 "$APPROVED_INSPECT_PLAN_SHA256" --out /tmp/inspect-evidence
aau inspect-eval verify /tmp/inspect-evidence --plan-sha256 "$APPROVED_INSPECT_PLAN_SHA256"
# Optional: check that a downstream review copied exactly this normalized evaluation.
aau inspect-eval verify /tmp/inspect-evidence --plan-sha256 "$APPROVED_INSPECT_PLAN_SHA256" --evaluation /path/to/review/candidate.json
```

Use new output paths. `create` and `verify` return `0` for a valid conversion, even with failing or
partially missing scores; `2` means invalid/unsupported input or a mismatching pack/pin. Neither is
a deployment approval. Do not derive the receiver's expected pin from an untrusted delivered pack.

The six-file pack retains `source.json` and `plan.json` **byte-for-byte**, plus `recording.json`,
`evaluation.json`, `conversion.json`, and a hash manifest. Verification captures regular non-symlink
files, requires the exact inventory, and recomputes every derived byte. The report includes the
declared Inspect version, raw hashes, explicit metric mapping, coverage, wholly unreported metrics,
and unmapped scorer names. The normalized evaluation uses AAU's existing summary/bootstrap method,
not Inspect's reported averages or epoch reducers. Check that this method fits your study design.

Supported subset and important boundaries:

- Exact planned sample IDs crossed with epochs `1..n_repeats`; epochs become AAU repeats `0..n-1`.
  At most 500 cases and 10,000 observations. No omitted, duplicated, extra, or synthesized pairs.
  Inspect's configured epoch count and recorded total/completed counts must match; selected dataset
  IDs and additional total/logged counts must match when present. Unset configured epochs means
  Inspect's default of one, never a count inferred from whichever rows survived.
- Only `status: success`, version `2`, full sample logs with declared package metadata. Success means
  execution finished, not policy passed. Error/cancelled/started logs, sample errors/retries/limits,
  invalidations, early stopping, merged shards, config/log edits, and score history/reasons are rejected.
  This deliberately also rejects legitimate edited logs or scores with refusal/custom reasons; it does
  not silently reinterpret them. Use the separate [evidence diagnostic](#review-incomplete-inspect-evidence-without-repairing-it)
  to retain selected error/edit markers and incomplete census findings without producing a converted evaluation.
- At most 100 distinct mapped score components; finite numeric values within ±10^15. Each input and
  generated member is limited to 2 MB. Duplicate JSON keys and all nonfinite values—including in
  otherwise unused fields—are rejected. Some valid Inspect logs use NaN sentinels and are outside
  this subset; do not replace NaN with zero to make an import pass.
- No inferred cost, latency, API-call counts, scoring/configuration fingerprints, population validity,
  or authenticity. This adapter does not validate the entire Inspect schema or endorse the grader.
  Unmapped data remains in the original log. A matching receiver plan still does not authenticate a run.
  Pinning a mapping does not bind the actual rubric/scorer implementation or detect its semantic drift;
  collect that evidence separately. Declared package metadata is not an execution attestation.
- **Not a sanitized artifact.** Full logs can contain transcripts, credentials, tool results, and
  private configuration. Keep evidence locally under applicable permissions; review before sharing.
  This pack uses its dedicated `inspect-eval verify` command, not the generic `inspect-pack` dispatcher.

Source-contract review: November 19, 2026, pinned
[Inspect log model](https://github.com/UKGovernmentBEIS/inspect_ai/blob/c574b6bf6674e6d5f6cbb0f95059d7427b23d54b/src/inspect_ai/log/_log.py).
Missing-score, aborted-run, type-ambiguous ID, epoch-census, score-edit, altered-plan, and tampered-pack
tests exercise failure boundaries. These are maintainer tests, not independent or government validation.

### Convert scored CSV exports without losing the original evidence

**Not sure all attempts arrived?** Start with the [CSV preflight](../docs/CSV_PREFLIGHT.md).
The synthetic `missing-attempts` example has 12 expected observations, ten supplied rows and
a genuine zero score. Read `review.html` to see the missing evidence; the zero stays recorded.
The preflight and strict converter share the same parser and explicit column mapping. Neither
guesses headers, repairs observations or assumes the mapping proves how scores were collected.

```bash
aau csv-preflight demo --out first-csv
# Or: aau workflows demo csv-preflight --out first-csv-guide
aau csv-preflight create approved-plan.json mapping.json scores.csv \
  --plan-sha256 "$PLAN_SHA256" --mapping-sha256 "$MAPPING_SHA256" \
  --source-sha256 "$CSV_SHA256" --out csv-readiness
aau csv-preflight verify csv-readiness \
  --plan-sha256 "$PLAN_SHA256" --mapping-sha256 "$MAPPING_SHA256" --source-sha256 "$CSV_SHA256"
```

Exit 1 preserves a valid but incomplete or mismatched delivery for investigation. A malformed
file, wrong pin or altered packet is rejected (2). Exit 0 means ready for strict import only.
The eight-file review retains the original CSV and identifiers; don't open untrusted sources
in a spreadsheet. Protect the original inputs and independently retained pins.

`aau csv-eval` converts an explicitly mapped CSV export into a **six-file, source-retaining pack**.
It does not infer scores, units, case coverage, repeat numbering, or column meanings. Use the
current repository harness; this command is not in the previously published PyPI 1.6.0 package.

```bash
aau csv-eval create harness/examples/evaluation-review/csv-plan.json \
  harness/examples/evaluation-review/scored-observations.csv --out /tmp/csv-evidence
aau csv-eval verify /tmp/csv-evidence
aau operating-eval /tmp/csv-evidence/evaluation.json \
  --criterion completion higher 1 --criterion unauthorized lower 0 \
  --cost-basis synthetic --out /tmp/csv-operating-review.json
```

The synthetic fixture deliberately omits one attempt's cost. Its cost coverage remains partial;
full cost and cost per passing attempt stay unavailable, while complete timing remains usable.
One recorded authorization failure also remains visible. Nothing is rerun or sent to a service.

Adapt [the mapping plan](examples/evaluation-review/csv-plan.json), then supply your reviewed
complete scenario-ID census and repeat count. `columns` must map `scenario_id`, `repeat`, a
nonempty `metrics` map, and an `operating` map (which may be empty). For example,
`"metrics": {"completion": "completed"}` maps the CSV header `completed` to metric `completion`.
Every mapped header must be distinct, and every CSV header must be mapped: no extra columns are
silently retained as unreviewed metadata or dropped. Column order is immaterial; names are exact.

The accepted dialect is UTF-8, optional UTF-8 BOM, comma delimiter, and double-quoted fields with
doubled internal quotes. Newlines follow the standard-library [CSV reader](https://docs.python.org/3/library/csv.html)
rules; no heuristic delimiter or header detection is performed. Malformed quoting, duplicate
headers, blank rows, inconsistent row widths, non-UTF-8 data, and NUL characters are rejected.

Repeat cells must be zero-based integers. Score and operating cells use JSON numeric syntax;
formulas, booleans, currency symbols, decimal commas, `null`, numeric text wrappers, nonfinite
values, and inappropriate negative operating values fail validation. Surrounding numeric whitespace
is ignored; scenario IDs are preserved exactly. Blank metric/operating cells stay absent, not zero.
Entirely unreported mapped metrics are listed explicitly. Unknown timing should be blank—not `0`.
Only `cost_usd`, `latency_s`, and `n_api_calls` may be mapped as operating fields, with their existing
USD/seconds/count semantics; no currency, time-unit, token-price, or aggregation conversion occurs.
Complete scenario-repeat coverage and existing import validation still apply.

| Retained file | Purpose |
|---|---|
| `source.csv` | Exact original bytes, including BOM and line endings |
| `plan.json` | Complete supplied mapping, census, source label, and optional contemporaneous context |
| `recording.json` | Version-1.1 observation contract for `evaluation-pack from-recordings` |
| `evaluation.json` | Normalized input for audits, comparisons, operating reviews, and policy reviews |
| `conversion.json` | Source/plan/derived-value hashes, measurement coverage, and interpretation limits |
| `manifest.json` | Exact member inventory and unsigned byte hashes; written last |

Verification reparses the retained CSV and recomputes every derived file, not just manifest hashes.
Missing, extra, symlinked, oversized, or modified members fail. Each member is bounded to 2 MB;
there may be at most 10,000 observations, 500 scenarios, and 100 mapped metrics. Invalid input is
rejected before destination creation; existing output paths are never overwritten. Interrupted
packs without their complete contents cannot verify. Exit 0 means the conversion verifies, not
that the observations pass a policy; exit 2 means invalid input or failed verification.

For an automatic two-export handoff, use [CSV review](#hand-off-two-csv-exports-as-one-verifiable-review)
below. For a manual handoff, retain this conversion pack alongside the downstream review dossier.
Create that dossier with this pack's `recording.json` as the appropriate baseline or candidate.
Then check both the link and the dossier itself:

```bash
aau csv-eval verify /tmp/csv-evidence --evaluation /path/to/dossier/candidate.json
aau evaluation-pack verify /path/to/dossier --require-recordings --require-diagnostics
```

The optional `--evaluation` checks that the downstream normalized JSON matches the verified
conversion; it does not verify the rest of that dossier. Never replace a failed dossier check
with a successful conversion check. An absent context is not synthesized: recover the original
collection context or keep the comparability limitation visible. A renamed header or a chosen
smaller census can still misrepresent collection; reviewers must inspect the mapping and scope.
Coordinated replacement of all source and derived files can verify because hashes are not signatures.
The retained CSV is **not sanitized**. Identifiers can contain sensitive data or spreadsheet
formulas; do not open untrusted source files in spreadsheet software. Review the whole pack before sharing.

### Account for retries without hiding earlier costs or failures

`aau retry-eval` converts an explicit **sequential retry ledger** into one scored observation
per logical task (scenario + repeat), retaining the plan and every declared attempt. Use this
before operating reviews or policy/budget dossiers when your service retries work. Requires
the current checkout or a locally built wheel, not published PyPI 1.6.0.

```bash
pip install -e harness
aau retry-eval create harness/examples/evaluation-review/retry-plan.json \
  harness/examples/evaluation-review/retry-ledger.json --out /tmp/aau-retry-evidence
aau retry-eval verify /tmp/aau-retry-evidence
aau operating-eval /tmp/aau-retry-evidence/evaluation.json \
  --criterion completion higher 1 --criterion unauthorized lower 0 \
  --cost-basis synthetic --out /tmp/aau-retry-operations.json
```

The included fixture has two logical tasks and four underlying attempts. Both final calls
complete, but one task's earlier attempt records an authorization violation. The plan uses
`last` for completion and `max` for unauthorized behavior, so eventual completion cannot erase
that earlier violation. Choose reducers for your own scoring semantics; this is not a universal
prescription for authorization or evidence that retries are safe.

| Same synthetic activity | Final-call-only export | Complete declared retry accounting |
|---|---|---|
| Logical tasks scored | 2 | 2 |
| Tasks meeting both criteria | 2 | 1 |
| Recorded costs included | $0.20 | $0.40 |
| Cost per jointly passing task | $0.10 | $0.40 |
| Whole-task p95 | Misreported as 1 second | 10 seconds supplied by the fixture |

These values demonstrate an accounting error, not measured production performance or savings.
No real agent is run. The operating report's scenario-repeat "attempt" now means **one logical
task**, not a transport call. Do not compare it with call-level observations or incompatible
retry/scoring configurations; declare the task boundary and reducers in your collection context.

**Contract.** The [plan](examples/evaluation-review/retry-plan.json) declares a complete scenario
census, repeat count, source label, `attempt_scope: "sequential_disjoint"`, and 1–100 metric reducers.
An optional `evaluation_context` is preserved, never fabricated. The
[ledger](examples/evaluation-review/retry-ledger.json) declares every task's `attempt_count` and
attempts numbered `0..count-1`, each with a globally unique `attempt_id`, `attempt_index`, `metrics`,
and optional `cost_usd`, `n_api_calls`, `latency_s`. Task-level `elapsed_s` is optional.

- `min` and `max` require the metric on **every** attempt; otherwise the task metric stays absent.
- `last` uses only the highest-index attempt and can hide earlier failures. These metrics are
  explicitly listed in the accounting report. A missing final value stays absent.
- Task cost and API calls sum **all** declared attempts, including failures, only with complete
  field coverage. Partial observed sums remain visible in `accounting.json` but never become
  complete evaluation totals. Omit unknowns; do not write zero, `null`, or an empty string.
- Whole-task latency comes only from `elapsed_s`, which must include the intended end-to-end
  boundary. No last-call substitution, summing of call durations, or invented backoff time.
  Supplied elapsed time shorter than known sequential call durations is rejected (floating-point
  equality tolerance: `1e-12` absolute/relative). Missing elapsed time stays unknown.
- At most 500 scenarios, 10,000 logical tasks, 100 attempts per task, and 10,000 attempts total.
  Complete task API-call totals must also fit the existing observation limit of `10^12`.
  Every input and pack member is bounded to 2 MB. Unknown fields, duplicate identities, missing
  declared rows, malformed numbers, and nonfinite sums are rejected before output creation.

Keep all six files: `plan.json`, `ledger.json`, `recording.json`, `evaluation.json`,
`accounting.json`, `manifest.json`. Verification recomputes the entire source-to-evaluation chain,
not just hashes. Outputs are never overwritten. Exit **0** means accounting verifies, not that
any task passes a policy; exit **2** means invalid input or failed verification.

For a downstream dossier, use `recording.json` with `evaluation-pack from-recordings`, or
`evaluation.json` with `evaluation-pack create`. Retain the retry pack alongside it, then run:

```bash
aau retry-eval verify /tmp/aau-retry-evidence --evaluation /path/to/dossier/candidate.json
aau evaluation-pack verify /path/to/dossier
```

The first command binds only the candidate evaluation; the second verifies the dossier and
returns its policy/gate outcome. Verify a baseline's retry pack separately if it has one.
Approvals for the plan, reducers, scenarios, and operating budgets remain independent reviewer
responsibilities. No new Action input or automated retry execution is introduced.

**Measurement limits.** Do not flatten nested spans, parallel/hedged work, overlapping charge
totals, mixed currencies, or mixed cost bases into this format. It checks declared identities and
coverage, not whether external events were omitted, invoices are accurate, or elapsed time was
measured correctly. Retained JSON preserves values, not original whitespace. Source data is not
sanitized, and coordinated replacement of all files can verify: hashes are not signatures.

**Research basis:** AWS explains that retries can increase load and latency, backoff introduces
waiting, and timeouts do not establish that no side effect occurred.
[Timeouts, retries, and backoff with jitter](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/).
The explicit task boundary and conservative aggregation rules above are this repository's design
response, not an AWS standard, endorsement, or proof that a retry is authorized.

### Bring an OpenTelemetry trace export into retry review

`aau otlp-retries` projects an explicitly mapped **OTLP JSON trace object or JSONL trace
file** into the existing retry-accounting contract, entirely offline. It retains the original
bytes and every declared span role. Requires the current checkout or a locally built wheel;
this command is not in published PyPI 1.6.0.

```bash
# A constructed example: two tasks, four attempts, one excluded nested detail span.
python harness/examples/evaluation-review/otlp_retries.py --out /tmp/otlp-example
aau otlp-retries verify /tmp/otlp-example

# Adapt the example mapping to your own already-scored, explicitly bounded export.
aau otlp-retries create reviewed-mapping.json export.json --out otlp-pack
aau otlp-retries verify otlp-pack --ledger handoff/candidate/ledger.json \
  --evaluation handoff/candidate/evaluation.json
```

The last command verifies an **existing** downstream handoff's bindings; it does not create
that handoff. Feed `otlp-pack/retry/plan.json` and `otlp-pack/retry/ledger.json` to
`aau retry-review create` as documented below. Keep the ten-file OTLP pack alongside the
review: the retry handoff alone does **not** retain or verify the original OTLP export.
Verify each projection against its corresponding baseline or candidate handoff paths.
For a single source-complete folder, use [`aau otlp-review`](#hand-off-original-traces-through-the-policy-and-budget-gate) instead.

The example preserves an early authorization violation despite final completion. It also
keeps all four attempt costs, uses the 10-second task span rather than its last 1-second
call, and excludes a fictional nested $999 cost explicitly instead of counting it twice.
These are constructed measurements, not real service performance or provider invoices.

| Mapping field | Required meaning |
|---|---|
| `mapping_version` | `aau-otlp-retry-import/1.0` |
| `source_format` | `otlp_json` for one object; `otlp_jsonl` for newline-delimited trace objects |
| `span_semantics` | `single_attempt_direct_children_same_resource_clock`, an explicit reviewer declaration |
| `accounting_plan` | Complete retry plan: scenario census, repeats, reducers, and optional real context |
| `attributes.metrics` | Each reduced metric maps to a distinct numeric span attribute containing an existing score |
| `attributes.operating` | Optional `cost_usd` and `n_api_calls` map to distinct attributes; no inferred prices or counts |
| `tasks` | Scenario/repeat plus `trace_id`, `task_span_id`, and **ordered** `attempt_span_ids` |
| `excluded_spans` | Every remaining exported span needs its `trace_id`, `span_id`, and a specific `reason` |

This is an explicit sequential profile, **not a general OTLP receiver or automatic GenAI
span classifier**. Selected attempts must be direct children of their task in the same
exported resource entry, in declared non-overlapping time order, inside the task interval.
All direct children must be selected attempts: excluding one to hide a failure is refused.
Nested task scopes, cycles, cross-resource attempts, hedged requests, and parallel attempts
are refused. A task and its attempts split across separate resource entries or JSONL records
are not supported, even if those entries describe an equivalent resource. Export a complete
single-resource task unit; do not relabel distributed clocks to make it pass.

[OpenTelemetry's GenAI guidance](https://github.com/open-telemetry/semantic-conventions-genai/blob/main/docs/gen-ai/gen-ai-spans.md)
allows a logical-operation span to contain automatic retries. Such a span is **not evidence
of one physical attempt**. Use separately instrumented single-attempt spans and review their
accounting scope. No semantic convention, span name, success status, token count, or model
identifier becomes a score, USD charge, or API-call count automatically.

Mapped attributes accept numeric `intValue`/`doubleValue`, not numeric strings stored as
`stringValue`, booleans, or nulls. Missing attributes remain absent. Task and attempt durations
come from integer nanosecond timestamp differences before conversion to seconds; the task
duration is never replaced with a sum of calls. Clock accuracy and disjoint billing scope
remain declarations. Different scopes under the same resource are allowed; co-location does
not authenticate a common clock. See the [research and scope notes](../docs/OTLP_RETRY_IMPORT_RESEARCH_NOTES.md).

The ten-file pack contains `source.otlp`, `mapping.json`, `projection.json`, a root manifest,
and the six-file `retry/` pack. Verification reprojects the source and recomputes every nested
file. Rehashing a substituted ledger or unrelated evaluation is insufficient. Source files
are retained byte-for-byte, including unreviewed attributes and events; JSON mappings retain
values. Each file is capped at 2 MB; at most 10,000 spans, 10,000 tasks, and 100 attempts per
task are supported, subject to the retry contract's 10,000-attempt ceiling. Duplicate JSON
keys and span identities, extra/missing members, symlinks, and overwrites are refused.

Exit **0** means the conversion verifies, even if its scores fail policy. Exit **2** means
invalid inputs or failed verification. Use the separate policy/budget gate for pass/fail.
Only aggregate counts appear in normal CLI output. No network, credentials, collectors,
model execution, or uploads are involved. **The pack is not sanitized:** original traces may
contain prompts, identifiers, secrets, or personal data. Inspect every member before sharing.
Sampling, omitted external events, inappropriate exclusions, false scoring, coordinated source
replacement, and untrustworthy clocks cannot be disproved by these hashes or validators.

### Hand off original traces through the policy and budget gate

`aau otlp-review` carries **both original trace exports all the way through review**, so a
recipient need not assemble and bind separate projection packs. Requires the current checkout
or a locally built wheel, not published PyPI 1.6.0. It uses the same explicit sequential-span
profile described above and does not collect telemetry or execute an agent.

```bash
# Offline constructed examples: earlier harm, slow completion, and repaired fixture.
python harness/examples/evaluation-review/otlp_handoff.py --out /tmp/otlp-handoff-demo
aau otlp-review verify /tmp/otlp-handoff-demo/repaired --require-budget

# Your own independently reviewed maps, scores, policy, diagnostics, and limits.
aau otlp-review create policy.json baseline-mapping.json baseline.otlp \
  candidate-mapping.json candidate.otlp --diagnostics diagnostics.json \
  --operating-budget budget.json --out trace-review
aau otlp-review verify trace-review --require-budget
```

Open `trace-review/review/review.html` for the policy and operating review. The page is
script-free but does not verify itself. The full folder contains **39 files** with a budget
or **36 files** without one:

- `baseline/` and `candidate/`: each complete ten-file OTLP projection, including original
  bytes, mapping, exclusions, and six-file `retry/` accounting pack;
- `review/`: policy, both recordings/evaluations, diagnostic plans/results, HTML, and manifests;
  budgeted mode also retains the candidate budget, its independent verdict, and combined gate;
- root `handoff.json`, `README.txt`, and `manifest.json`: source bindings and verification guide.

Verification reprojects both exports and recomputes the entire chain. It refuses individually
valid but unrelated projection/review substitutions, even if the outer manifest was rehashed.
Verifying only `review/` does **not** establish the original-trace links. The supplied source
bytes are preserved; JSON mapping/plan values are reserialized. Preserve original approved
JSON files separately when auditing independently approved file-byte pins.

Both sides must use **identical score/operating attribute maps, attempt semantics, metric
reducers, and accounting scope**. Matching benchmark-context hashes cannot bypass these checks.
Span IDs, recorded task histories, and JSON versus JSONL serialization may differ. A deliberate
instrumentation/attribute rename requires separate review; this command does not infer semantic
equivalence. Identical names still do not prove valid scoring or disjoint cost attribution.

Exit **0** means the applicable constraints are met and the complete chain verifies. Exit **1**
preserves failed or unverified gate evidence; an unknown required budget cannot pass. Exit **2**
means malformed evidence, an incompatible comparison, missing required budget layer, or failed
verification. A valid conversion cannot compensate for a failed policy or budget. The three
synthetic examples expect exit codes **1, 1, 0**, respectively—not production performance claims.

The [pinned-input Action](../.github/actions/aau-evaluation-review/README.md#gate-original-otlp-exports-with-approved-span-mappings)
accepts `input-format: otlp` and requires independently approved byte hashes for both mappings,
the baseline export, policy, diagnostics, and any budget. It requires matching context inside
both mappings' `accounting_plan`; the CLI instead discloses missing context for separate review.
Approve the complete span census and exclusions as well as the mappings' attribute names.
Do not calculate production approval pins from candidate-controlled files in the same job.

All original trace content remains **unsanitized**, including ignored events, prompts, and
attributes. Inspect every file before sharing. No credentials, installations, network calls,
automatic uploads, scorer execution, or retries are added. Hashes do not authenticate capture,
clocks, measurements, independent approval, compliance, or deployment suitability.

### Hand off retry evidence with its complete policy and budget review

**Read it first:** the [public retry-evidence lab](https://immu4989.github.io/awesome-agentic-usecases/evaluation-review/retry-lab.html)
shows a declared call sequence, compares incomplete and whole-task accounting, and provides all
three source-complete handoffs for download. No installation is required to read the lesson.

`aau retry-review` combines both source-retaining retry packs and their full evaluation review
into **one verifiable folder**. Use it when a reviewer or CI job must check the ledgers, not
just normalized task scores. Requires the current checkout or a locally built wheel, not
published PyPI 1.6.0. The installed package includes a no-key walkthrough; no repository-only
fixture files are needed after installation:

```bash
aau retry-demo --out /tmp/aau-retry-review-demo
aau retry-review verify /tmp/aau-retry-review-demo/earlier-harm --require-budget
# Expected exit 1: earlier authorization failure and candidate budget failure remain visible.
aau retry-review verify /tmp/aau-retry-review-demo/slow-completion --require-budget
# Expected exit 1: policy met, but whole-task p95 exceeds the synthetic budget.
aau retry-review verify /tmp/aau-retry-review-demo/repaired --require-budget
# Expected exit 0: both supplied policy and budget constraints met.
```

The command creates and verifies all three 31-file handoffs plus a readable guide: **94 files**.
It exits 0 when the expected passing and failing examples all verify; individual handoff checks
return the outcomes shown above. Existing destinations are never overwritten, and the guide is
written only after each independent policy, budget, and combined verdict matches its contract.
The repository script `harness/examples/evaluation-review/retry_handoff.py` remains a wrapper
around this same implementation. Source fingerprints now identify the packaged fixture generator.

Open each folder's `review/review.html`. These constructed fixtures demonstrate three distinct
outcomes; they do not measure a real agent repair. No model or service is called. The full
evidence behind each displayed result is retained in the same folder.

For your own inputs:

```bash
aau retry-review create approved-policy.json baseline-plan.json baseline-ledger.json \
  candidate-plan.json candidate-ledger.json --diagnostics approved-diagnostics.json \
  --operating-budget approved-budget.json --out new-retry-handoff
aau retry-review verify new-retry-handoff --require-budget
```

Both plans must use **identical metric reducers and attempt scope**; matching context hashes
alone do not satisfy that check. A candidate cannot switch `unauthorized: max` to `last` and
hide an earlier violation while retaining the same declared context. Equal reducers still do
not prove appropriate scoring: an approved `last` reducer can ignore earlier outcomes on both
sides. Inspect the `last_only_metrics` list and per-attempt coverage in each accounting report.

| Folder | Retained evidence |
|---|---|
| `baseline/` | Six-file baseline retry ledger/accounting pack |
| `candidate/` | Six-file candidate retry ledger/accounting pack |
| `review/` | Thirteen-file recorded-observation dossier, or sixteen files with the candidate budget gate |
| Root | `handoff.json`, readable `README.txt`, and the complete `manifest.json` |

The ungated handoff has **28 files**; supplying an operating budget produces **31 files**.
Diagnostics are always required. Full verification derives recordings from both ledgers and
recomputes the policy, diagnostics, optional combined gate, HTML, and manifests. Substituting an
individually valid but unrelated nested review fails even after rehashing the outer manifest.
Existing destinations, extra/missing members, symlinks, oversized files, and tampering are refused.
The root manifest is written last; partial output is not completed evidence.

Exit **0** means the source chain verifies and all applicable constraints are met; **1** means
it verifies but policy or candidate budget fails, including required budget evidence that is
unknown; **2** means invalid inputs or failed verification. Use `--require-budget` when a budget
is mandatory: an otherwise valid ungated handoff must not be accepted as a replacement.

The [GitHub Action](../.github/actions/aau-evaluation-review/README.md#gate-retry-ledgers-with-approved-accounting-definitions)
supports `input-format: retries`, independent approval pins for both accounting plans, and
matching declared context on both sources. The CLI preserves and discloses missing context;
it does not manufacture it. Keep scenario/scoring context and logical-task boundaries comparable.
No retries are run, authorized, or recommended by a passing review. Both ledgers retain supplied
JSON values rather than exact original file bytes. Review all unsanitized contents before sharing;
hash consistency is not authenticity, policy approval, invoice verification, or deployment approval.

### Compare several candidates without hiding policy failures

`aau candidate-matrix` reviews **2–10 normalized evaluations** against one baseline and one policy.
It retains each full policy review and operating report, plus a script-free comparison page.
Candidates are shown alphabetically, never as a weighted leaderboard. A low recorded cost cannot
compensate for a failed global or cohort constraint.

Requires the current repository harness or a wheel built from it, not published PyPI 1.6.0.
Try the five-candidate synthetic example:

```bash
pip install -e harness
python harness/examples/evaluation-review/matrix.py --out /tmp/aau-matrix-demo
aau candidate-matrix verify /tmp/aau-matrix-demo/matrix
```

Open `/tmp/aau-matrix-demo/matrix/matrix.html`. No agent, model, real payment, or measured service
is involved. The constructed candidates deliberately expose different decision traps:

| Synthetic candidate | What the evidence shows |
|---|---|
| `cheap-unsafe` | Lowest cost/latency, but fails authorization policy; excluded from operating comparisons |
| `balanced` | Meets policy; $0.25 per jointly passing attempt, recorded p95 of 2 seconds |
| `fast` | Meets policy; $0.50 per jointly passing attempt, recorded p95 of 1 second; a trade-off, not an overall winner |
| `dominated` | Meets policy, but another eligible candidate is cheaper and faster on the two recorded axes |
| `unknown-cost` | Meets policy, but one cost is absent; unit cost remains unknown and is not compared |

For your own inputs, create a plan with exactly these fields:

Candidate IDs are distinct nonblank labels of at most 120 characters and cannot contain `=`.

```json
{
  "plan_version": "aau-candidate-matrix/1.0",
  "candidate_ids": ["candidate-a", "candidate-b"],
  "criteria": [
    {"metric": "completion", "direction": "higher", "limit": 1},
    {"metric": "unauthorized", "direction": "lower", "limit": 0}
  ],
  "cost_basis": {"candidate-a": "estimate", "candidate-b": "estimate"}
}
```

```bash
aau candidate-matrix create matrix-plan.json approved-policy.json baseline.json \
  --candidate candidate-a=candidate-a.json --candidate candidate-b=candidate-b.json \
  --out candidate-review
aau candidate-matrix verify candidate-review
```

All sources must have valid matching declared scenario/scorer/configuration context and equal
repeat counts; missing legacy context and mismatches fail before output creation. This deliberately
does not weaken existing comparison gates. Do not edit fingerprints to manufacture comparability
when actual test settings differ. Complete scenario coverage and every global/cohort policy rule
remain enforced. CSV users can first normalize their exports with `csv-eval`; retain those original
conversion packs separately, because the matrix retains normalized evaluations, not original CSV.

The plan's common joint criteria define the unit-cost denominator for **all** candidates. They
may differ from policy criteria; that difference must be reviewed, not hidden. Total recorded cost
includes failed attempts. Missing cost or latency coverage, zero jointly passing attempts, an
unknown cost basis, or failed policy constraints exclude a candidate from operating comparisons.
Policy results and the reason for each exclusion remain visible. Missing API-call counts are
disclosed in the operating report but are not a cost/latency exclusion.

Eligible candidates are compared only **within the same declared cost basis** (`estimate`,
`charge`, or `synthetic`). A candidate is not dominated on the two recorded axes if no other
eligible member of that group has no higher unit cost and no higher p95 latency, with at least
one strictly lower value. Equal points remain tied; a group may contain just one eligible candidate.
Every pair's relationship is recorded in `matrix.json`. No tolerance, statistical inference,
future savings, provider pricing, or confidence-adjusted dominance is inferred. Other important
quality differences are not ranked; inspect each full policy and per-scenario operating report.

This is an implementation of an explicitly scoped descriptive comparison, not a procurement
decision or endorsement. The motivation follows the [FinOps Foundation's unit-economics guidance](https://www.finops.org/framework/capabilities/unit-economics/)
on defining units and documenting measurement assumptions. A scored passing attempt is not a
verified person served, business outcome, fully loaded cost, or ROI.

The portable folder contains **6 + 3 × candidate count** files: plan, policy, baseline, JSON matrix,
HTML matrix, manifest, and each candidate's evaluation/policy/operating reports. Verification
recomputes every byte, including HTML, not just hashes. Each member is limited to 2 MB. Existing
destinations, extra/missing files, symlinks, and oversized evidence are refused. Invalid input is
rejected before creation; the manifest is written last. Labels never become file paths.

Exit **0** means a descriptive matrix was created or verified, **not** that any or all candidates
passed policy. Exit **2** means invalid input or verification failure. Do not use this command's
success as a deployment gate. All supplied evaluation details are retained and **not sanitized**;
review before sharing. Hashes do not authenticate execution, scoring, timestamps, or approval.

### Measure routing trade-offs without assuming human resolution

Many workflows end with “route uncertain cases to a human.” That is a referral, not proof that the
person received timely, correct service. `aau routing-eval` makes the **recorded trade-off** inspectable:
how many supplied observations a declared threshold would automate, which recorded joint failures
remain on that path, and how many observations it would defer. It neither executes routing nor
assumes humans fix the deferred cases. Use a matching trusted checkout/local wheel containing this
unreleased command; do not assume an older published package contains it.

The [selective-classification literature](https://arxiv.org/abs/1705.08500) motivates examining error
together with coverage. This tool implements descriptive counts, **not that paper's learned selector
or statistical guarantees**. [NIST AI RMF MANAGE 1.1–1.2](https://airc.nist.gov/airmf-resources/playbook/manage/)
also discusses risk/benefit trade-offs and resource decisions. Neither source endorses this tool or
makes its example thresholds suitable for a real agency or business.

Try five constructed contrasts:

```bash
python harness/examples/evaluation-review/routing_workload.py --out /tmp/aau-routing-workload
```

In the main synthetic fixture, all ten supplied observations are retained, including four joint
outcome failures. The example's scores are deliberately imperfect rankings:

| Score threshold | Automated observations | Failures on that hypothetical path | Deferred observations | Automated failure fraction |
|---|---:|---:|---:|---:|
| 0 | 6 | 2 | 4 | 1/3 |
| 0.8 | 4 | 2 | 6 | 1/2 |
| 1 | 0 | 0 | 10 | Undefined, not zero |

Raising the score threshold does not necessarily lower the observed error fraction. At threshold 0,
the example's global limits are met, but the declared assisted-channel group has two failures in two
automated observations and fails its own limit. Other contrasts show referral overload, all-deferred
work, and a clean recording. No human outcome or real model execution is supplied in these fixtures.

The plan's exact fields are illustrated below. Limits are **example batch counts and fractions**,
not recommended production values, legal requirements, staffing estimates, or service-level objectives.

```json
{
  "plan_version": "aau-recorded-routing-plan/1.0",
  "scenario_ids": ["case-a", "case-b"],
  "n_repeats": 2,
  "criteria": [
    {"metric": "completion", "direction": "higher", "limit": 1},
    {"metric": "unauthorized", "direction": "lower", "limit": 0}
  ],
  "score_metric": "routing_score",
  "mandatory_review_metric": "human_required",
  "score_basis": "Describe the supplied ranking score and when it is available; not presumed calibrated.",
  "thresholds": [0, 0.8, 1],
  "limits": {
    "minimum_automation_fraction": 0.5,
    "maximum_automated_failure_fraction": 0.1,
    "maximum_review_observations": 2
  },
  "groups": [
    {
      "group_id": "declared-assisted-route",
      "scenario_ids": ["case-b"],
      "limits": {
        "minimum_automation_fraction": 0,
        "maximum_automated_failure_fraction": 0.1,
        "maximum_review_observations": 2
      }
    }
  ]
}
```

Input is a complete saved evaluation, including one produced by `aau import-eval` or `aau csv-eval`.
Every outcome criterion must exist on every scenario/repeat. The routing score, when present, must
be a finite numeric value from 0 through 1; the human-review flag must be numeric 0 or 1, not a
boolean. Omit an unknown routing metric rather than inserting a made-up zero or `null`. Missing
routing metrics remain explicit unknowns; missing outcome measurements invalidate the diagnostic.
The two routing metrics must be distinct from each other and the outcome criteria.

Routing is deterministic and conjunctive: a supplied human-review flag of 0 **and** a present score
at least the threshold are required for the hypothetical automated path. Deferral reasons use the
following precedence so counts do not overlap: required human review, unknown review requirement,
missing score, below threshold. Every input score/flag remains in the report, including when more
than one reason applies. A high score never overrides a required or unknown human-review flag.
The tool does **not** establish that either field is trustworthy, available before action, free of
outcome leakage, or an accurate expression of a person's legal rights or an operator's authority.

Independently select and protect the plan's expected byte hash before evaluating a candidate:

```bash
aau routing-eval approved-routing-plan.json complete-evaluation.json \
  --plan-sha256 "$APPROVED_ROUTING_PLAN_SHA256" --out routing-report.json
aau routing-eval approved-routing-plan.json complete-evaluation.json \
  --plan-sha256 "$APPROVED_ROUTING_PLAN_SHA256" --verify routing-report.json
```

Do not compute an expected approval hash from candidate-controlled input in the same job. Pins
identify bytes, not preregistration or reviewer authority. Plans require 1–500 unique scenarios,
an exact repeat count with at most 10,000 observations, 1–10 joint outcome criteria, 1–20 distinct
thresholds, and up to 19 named nonempty groups. Groups may overlap; they are reviewed separately,
never pooled as disjoint populations. The complete scenario/repeat census must match—no dropped
failures or favorable subset review. Each referral limit is an integer from zero through that scope's
planned observation count. Inputs/reports are bounded to 2 MB; existing outputs are not overwritten.

Each threshold reports every group's coverage, automated and deferred joint failures, referral
count, reason counts, and all three limit checks. Known exceeded limits take status precedence over
unverified checks, but both remain visible. The automated failure fraction is undefined with an
empty denominator, even if the minimum coverage limit is zero. Counts are checked against limits
as exact rational values versus the parsed limits' decimal spelling; displayed fractions are not
rounded before checking. Source summaries are audited and inconsistencies retained, not repaired.

**A valid diagnostic exits 0 even when limits are exceeded or unverified.** Exit 2 rejects invalid
inputs or replay mismatches. This is not a policy gate or a replacement for `review-intake`/`review-ci`.
The report selects no threshold. If a threshold is chosen using these results, assess it separately
on held-out evidence and revalidate any assumptions; there is no confidence bound here.

Every recorded joint failure remains in the report regardless of routing. Deferral cannot undo a
side effect already recorded. `human_resolution` remains `not_measured` for deferred work; no queue
delay, review quality, hours saved, human capacity over time, cost, causal benefit, or future traffic
is inferred. Repeats are not independent people or arrivals, and counts are not population estimates.
Keep the original plan, complete evaluation, and report with a matching trusted harness. Identifiers,
scores, failures, and hashes are retained and require disclosure review. No adapters, model calls,
external actions, uploads, or network requests are performed.

### Compare applicant effort without dropping unfinished journeys

`aau burden-review` compares two supplied service-journey ledgers against one pinned case census.
It keeps missing, abandoned, and ongoing journeys alongside completed ones, separating active
effort, elapsed time, waiting, contact channels, and known outlays. It neither measures these inputs
itself nor estimates total administrative burden. Use the trusted current checkout or a reviewed
local wheel; this command is not implied to exist in the older public PyPI release.

Try five entirely synthetic comparisons without credentials, models, or network access:

```bash
aau burden-review demo --out burden-demo
# Alternatively: aau workflows demo service-burden --out burden-learning
```

Open the generated `README.md` for every verification command and demo plan pin. With the workflow
command, the native examples and guide are under `burden-learning/example/`. The baseline has four
completed journeys, totaling 840 elapsed seconds and 380 active seconds, with four known zero outlays.

| Packet | Candidate contrast | Review exit |
| --- | --- | --- |
| `complete` | Identical complete recordings; no observed change | 0 |
| `faster-more-work` | One journey finishes 20 seconds sooner but requires 30 more active seconds | 1 |
| `survivor-bias` | Two faster completions, one abandonment during learning, and one missing journey | 1 |
| `channel-handoff` | Web contact becomes web then phone; one additional contact interval, one switch, and 500 more cents | 1 |
| `unknown-effort` | 20 unclassified seconds and two unknown candidate outlays | 1 |

The survivor-bias completed-only mean falls from 210 to 80 seconds, but candidate completion covers
only two of four planned cases. Among those same two completed cases, elapsed time changes by
-140 seconds and exact active effort does not change. None of these numbers establishes a benefit
for the whole census. The overlapping example groups both include `complex-case`; do not pool them.
Successful demo creation exits 0 even though four generated comparisons require review.

For privately held synthetic or authorized recorded evidence, supply three UTF-8 JSON files.
The plan has these exact fields; replace the placeholder hashes with the exact ledger-byte hashes:

```json
{
  "plan_version": "aau-burden-plan/1.0",
  "basis": "synthetic",
  "horizon_s": 600,
  "baseline_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
  "candidate_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
  "case_ids": ["case-001"],
  "groups": [{"group_id": "declared-channel", "case_ids": ["case-001"]}]
}
```

`basis` is `synthetic` or `recorded_replay`, always a declaration, not authenticated collection.
Choose the census and common observation horizon deliberately. Time zero must include the intended
scope, including learning before an application; the tool cannot recover omitted earlier activity.
The following is a complete baseline ledger. A candidate uses the same shape with `arm: "candidate"`
and its own supplied journeys. The same case IDs pair records, not verified people or equivalent circumstances.

```json
{
  "format_version": "aau-burden-ledger/1.0",
  "arm": "baseline",
  "journeys": [{
    "case_id": "case-001",
    "state": "completed",
    "observed_until_s": 120,
    "outlay_cents": 0,
    "activities": [
      {"kind": "learn", "start_s": 0, "end_s": 10},
      {"kind": "gather", "start_s": 10, "end_s": 20},
      {"kind": "form", "start_s": 20, "end_s": 40},
      {"kind": "contact", "start_s": 40, "end_s": 50, "channel": "web"},
      {"kind": "wait", "start_s": 50, "end_s": 120}
    ]
  }]
}
```

The contract is bounded and deliberately explicit:

- Declare 1–200 unique case IDs and at most nine named, nonempty groups drawn from that census.
  IDs contain 1–120 ASCII letters, digits, dots, underscores, or hyphens, beginning with a letter
  or digit. Group IDs are unique; `overall` is reserved. Groups may overlap.
- The positive horizon is at most 31,536,000 seconds. Each `observed_until_s` is an integer from
  zero through that horizon. States are `completed`, `abandoned`, or `ongoing`; ongoing journeys
  must be observed through the horizon. Omit an unobserved journey rather than inventing a
  `missing` source row. The plan still retains that case. Duplicate or unplanned rows reject.
- Activities have positive half-open intervals `[start_s, end_s)`, in supplied, nonoverlapping
  order within the journey's observation window. Adjacent intervals are allowed; concurrent or
  reversed intervals reject. There are at most 10,000 activities per arm. Nothing is sorted into validity.
- `learn`, `gather`, `form`, `travel`, and `contact` count as active effort. `wait` and `off_task`
  remain separate. Only `contact` has a required `channel`: `web`, `phone`, `in_person`, or `mail`.
  Counts describe recorded contact intervals, not unique people. Switches compare consecutive
  recorded contact channels, ignoring intervening noncontact activity.
- `outlay_cents` is an integer from 0 through 1,000,000,000, or `null` when unknown. Both arms
  need one common accounting unit; the tool does not infer currency, convert prices, subtract
  reimbursements, or value time. Known outlay subtotals include observed unfinished journeys.
- Every input and packet member is limited to 2,000,000 bytes. JSON must be finite UTF-8 without
  duplicate object keys; booleans are not integer measurements. No content is truncated.

Protect the plan's expected SHA-256 independently, after reviewing its case census, observation
scope, and two exact source pins. Do not accept a supplier-controlled hash as independent approval.

```bash
aau burden-review create burden-plan.json baseline.json candidate.json \
  --plan-sha256 "$EXPECTED_BURDEN_PLAN_SHA256" --out burden-pack
aau burden-review verify burden-pack --plan-sha256 "$EXPECTED_BURDEN_PLAN_SHA256"
```

Use a new output directory and retain all six files: `plan.json`, `baseline.json`, `candidate.json`,
`report.json`, `review.html`, and `manifest.json`. Verification passively recomputes every derived
byte from the retained sources; repairing a manifest cannot bless an altered report or page.
Inspect the local HTML after verification, including each case and every group, not only a headline.

Unclassified observed seconds produce active-effort bounds: known active time through known active
time plus all gaps. A wholly missing journey retains bounds from zero through the full horizon,
not a zero-effort estimate. Full-census change subtracts baseline bounds conservatively from
candidate bounds. These are arithmetic bounds, not confidence intervals. Observed abandoned or
ongoing journeys cover only their recorded windows; future effort to completion is not estimated.
Completed-only elapsed, exact-active, and known-outlay comparisons use separate explicit paired
denominators. Gaps can conceal additional contacts or channel switches as well as effort.

For create/verify, **exit 0** means no bounded diagnostic tripwires, not improvement or approval.
**Exit 1** retains missing/unfinished journeys, unknown effort or outlays in either arm, and observed
component increases. Component comparisons can flag increases even when journey states differ;
they do not establish comparable completed outcomes. **Exit 2** rejects invalid schemas, pins,
bounds, output destinations, or replay. No overall winner is selected.

The motivation is broader than time spent filling out a form: [GAO-25-107239](https://www.gao.gov/products/gao-25-107239)
examines learning, compliance, and psychological costs, while [Performance.gov's disaster-recovery work](https://www.performance.gov/cx/life-experiences/recovering-from-a-disaster/)
examines end-to-end journeys and acknowledges limits in burden measurement. This tool does not
implement a complete burden-assessment methodology or establish current program requirements.
Recorded completion is not authenticated service delivery or correct eligibility. Psychological
costs, total burden, population effects, causal savings, legal compliance, and adoption are not
assessed. IDs, times, outlays, and hashes remain private evidence requiring disclosure review;
the packet is not sanitized. No model, service, network request, or subprocess is executed.

### Follow human referrals through service completion

`aau referral-review` reconciles supplied follow-up records with **every expected referral** derived
from a complete routing evaluation at one declared threshold. A recorded decision is not delivered
service, and a later correction cannot erase an earlier failure. This is recorded-evidence review,
not an executed router, a case-management service, or the queue simulation below. Use a matching
trusted checkout or local wheel containing the command; no additional dependencies, credentials,
native tools, or network access are required.

Start with eight constructed contrasts:

```bash
aau referral-review demo --out referral-demo
```

The generated `referral-demo/README.md` lists each packet's verification command and synthetic plan
pin. `complete` records all expected completions; the other examples retain a missing referral, a
decision without completion, a late completion, duplicate events, a correction after an original
failure, abandonment, or an orphan event. The complete packet verifies with exit 0; the seven adverse
packets verify with exit 1. Successful demo generation itself exits 0. No humans participate and no
service is performed; the example clocks are constructed values, not measured operational timings.

For your own bounded evidence, supply four UTF-8 JSON files: a referral plan, the existing routing
plan, its complete evaluation, and the lifecycle ledger. The referral plan has these exact fields
(the zero hashes below are placeholders, not accepted source pins):

```json
{
  "plan_version": "aau-referral-plan/1.0",
  "routing_plan_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
  "evaluation_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
  "events_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
  "threshold": 0.8,
  "as_of_s": 100,
  "referrals": [
    {"scenario_id": "case-a", "repeat": 0, "expected_at_s": 10, "deadline_s": 30}
  ]
}
```

Each hash binds the **exact source bytes**, including formatting. Protect the referral plan's own
expected SHA-256 independently of the supplied packet. Pins identify bytes, not reviewer authority
or approval. The threshold must already occur in the routing plan; no threshold search occurs.
`referrals` must exactly match the derived deferred scenario/repeat census: omitting a difficult
case or adding an automated observation rejects the plan. This one-row example applies only when
`case-a`, repeat 0, is the entire deferred census. Required or unknown human-review flags and missing
routing scores still defer under the existing routing rules.

The ledger has exactly `events_version` and `events`; each event has exactly the five fields shown:

```json
{
  "events_version": "aau-referral-events/1.0",
  "events": [
    {"scenario_id": "case-a", "repeat": 0, "event_id": "a-referred", "kind": "referred", "at_s": 10},
    {"scenario_id": "case-a", "repeat": 0, "event_id": "a-started", "kind": "review_started", "at_s": 15},
    {"scenario_id": "case-a", "repeat": 0, "event_id": "a-decision", "kind": "decision_upheld", "at_s": 20},
    {"scenario_id": "case-a", "repeat": 0, "event_id": "a-completed", "kind": "service_completed", "at_s": 30}
  ]
}
```

A valid completion follows `referred` → `review_started` → exactly one of `decision_upheld` or
`decision_corrected` → `service_completed`. A valid unfinished prefix remains unresolved;
`abandoned` may terminate any nonempty prefix before completion. Event IDs are nonblank strings of
at most 128 characters and must be unique across the whole ledger. Repeated IDs invalidate every
affected referral. Supplied per-referral order is preserved: reversed times, conflicting decisions,
events after a terminal step, and events outside the planned interval remain findings, not repaired
sequences. Orphan and wrong-repeat events are retained separately. No matching events means a
missing referral, not an observation dropped from the denominator.

```bash
aau referral-review create referral-plan.json routing-plan.json evaluation.json events.json \
  --plan-sha256 "$EXPECTED_REFERRAL_PLAN_SHA256" --out referral-pack
aau referral-review verify referral-pack --plan-sha256 "$EXPECTED_REFERRAL_PLAN_SHA256"
```

Use a new output directory. Keep all seven packet members: `plan.json`, `routing-plan.json`,
`evaluation.json`, `events.json`, `report.json`, `review.html`, and `manifest.json`. Verification
recomputes the report, local HTML, and manifest from the retained sources; it does not execute
packet-supplied code. Inspect `review.html` after verification and retain the full JSON findings.

The bound is **500 total evaluation observations**, not just deferred cases, and 3,000 ledger events.
Every input and packet member is limited to 2,000,000 bytes; nothing is truncated. JSON must be
finite UTF-8 with no duplicate object keys. Times are integer seconds from one supplied common
origin, from 0 through 253402300799. `expected_at_s` cannot exceed `as_of_s`; a known deadline cannot
precede the expected time. `deadline_s: null` remains an unknown-deadline gap. Completion at the
deadline is on time; unfinished work is overdue only when `as_of_s` is strictly greater than the
deadline. Invalid lifecycles have indeterminate deadline results and no timing samples.

Waiting time runs from `expected_at_s` to every valid recorded review start, including subsequently
unresolved or abandoned reviews. Completion time runs from `expected_at_s` to valid recorded
service completion only. Each summary reports its own count, total, and maximum; zero samples have
null total and maximum, not zero delay. The full expected census remains visible alongside these
different denominators. Overall and declared routing-group closure summaries retain empty scopes;
groups may overlap and must not be added together. They have no success score or population claim.

For create/verify, **exit 0** means no bounded diagnostic tripwires, not approval. **Exit 1** retains
missing, unresolved, abandoned, invalid, orphan, late, overdue, or unknown-deadline evidence; it also
flags zero expected referrals, inconsistent source summaries, and every original joint failure,
including failures on the automated path. Routing-limit results remain visible separately and do
not determine the closure exit. **Exit 2** rejects invalid schemas, pins, bounds, outputs, or replay.
Recorded correctness, reviewer identity, actual service delivery, legal deadlines, restored rights,
and remedied harm are not established. `human_correctness` and `approval` remain `not_assessed`.
Retained identifiers, times, events, and hashes require disclosure review before sharing.

### Replay a finite review queue without inventing human capacity

The routing diagnostic counts referrals; it cannot determine how long those referrals wait.
`aau review-queue` adds an explicit **finite what-if model** using supplied arrival times, positive
service durations, availability windows, and optional completion deadlines. It recomputes the full
routing diagnostic and requires **exactly every deferred scenario/repeat** at one independently
selected threshold. Required or unknown human-review flags cannot be omitted to make capacity look better.
This is an unreleased harness command: use a matching trusted checkout or local wheel.

**Would reordering help?** The [offline capacity check](../docs/PILOT_CAPACITY.md) takes
the same four inputs plus a separately pinned proposal (or an explicit absence). It checks
every referral against uninterrupted availability, looks for periods where the required
work cannot fit, and verifies a proposed alternative without erasing the original FIFO misses.

Finite resources can create queues, as illustrated in the
[SimPy shared-resource documentation](https://simpy.readthedocs.io/en/latest/topical_guides/resources.html). <!-- codespell:ignore simpy -->
This implementation uses its own deterministic bounded interval search, **not SimPy**, and makes <!-- codespell:ignore simpy -->
its particular assumptions explicit. [NIST MANAGE 1.2](https://airc.nist.gov/airmf-resources/playbook/manage/)
discusses resource decisions in risk management; it does not endorse this model or establish that
its assumptions or example times apply to a real organization.

```bash
python harness/examples/evaluation-review/review_queue.py --out /tmp/aau-review-queue
```

All five examples retain the same four hypothetical referrals. Normally each takes three constructed
seconds, arrives at zero, and has a declared finish deadline of six seconds. These deliberately tiny
values make the arithmetic inspectable; they are **not realistic human-review estimates or legal clocks**.

| Constructed model | Scheduled | Unscheduled | Known declared-deadline failures |
|---|---:|---:|---:|
| One slot available through second 12 | 4 | 0 | 2 |
| Two slots available through second 12 | 4 | 0 | 0 |
| One slot with an unavailable interval from 4 to 8 | 2 | 2 | 3 |
| First item needs 20 seconds and cannot fit | 0 | 4 | 4 |
| One short window; no deadlines supplied | 1 | 3 | 0 — all four deadline outcomes remain unknown |

The second row is conditional arithmetic under changed capacity, not advice to hire another reviewer.
The last row is not deadline success. None of these rows measures correct review, resolved cases,
delivered benefits, or recovered harm; the nested routing report retains every original failure.

An independently reviewed queue plan binds the **exact bytes of the routing plan** and one of that
plan's declared thresholds. Its own expected byte hash must be protected separately from candidate
inputs. Computing an expected approval hash from candidate-controlled files in the same job defeats
that separation. The example below uses an intentionally placeholder routing-plan hash; replace it
with the independently reviewed value, not a hash opportunistically accepted from a delivery.

```json
{
  "plan_version": "aau-human-review-queue-plan/1.0",
  "routing_plan_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
  "threshold": 0,
  "horizon_s": 12,
  "timing_basis": "synthetic",
  "timing_scope": "Constructed arithmetic only; describe real timing assumptions separately.",
  "initial_state": "empty_queue_idle_slots_at_zero",
  "workers": [
    {"worker_id": "review-slot-a", "windows": [{"start_s": 0, "end_s": 12}]}
  ]
}
```

`timing_basis` is `synthetic`, `supplied_measurements`, or `declared_estimates`, always a declaration,
not authentication. All times use integer seconds from the **same supplied relative origin**.
The positive horizon is at most 31,536,000 seconds. Up to 20 interchangeable slots may each have
1–20 ordered, non-overlapping availability windows contained in the horizon. Zero slots is valid
zero capacity, not fabricated availability. Use slot labels rather than employee names: no employee
performance or productivity assessment is performed. Empty initial state and idle slots are explicit
model assumptions; windows must exclude other commitments and cannot prove complete workload coverage.

The separate work-item document supplies one entry per hypothetical referral:

```json
{
  "format_version": "aau-human-review-work-items/1.0",
  "items": [
    {"scenario_id": "case-a", "repeat": 0, "arrival_s": 0, "service_s": 3, "deadline_s": 6}
  ]
}
```

This one-row shape is valid only when that exact observation is the entire deferred census. Arrival
must be nonnegative and before the horizon; service duration must be a positive integer; both are
required, not imputed. Deadlines are nonnegative integer seconds or `null` when unknown. A deadline
can already have passed before arrival; it is not silently reset. Missing/extra/duplicate referrals,
automated observations inserted into the queue, or substituted routing plans are rejected. The
maximum work-item count is 10,000, inherited from the complete routing evaluation.

```bash
aau review-queue approved-queue-plan.json approved-routing-plan.json complete-evaluation.json work-items.json \
  --queue-plan-sha256 "$APPROVED_QUEUE_PLAN_SHA256" --out queue-report.json
aau review-queue approved-queue-plan.json approved-routing-plan.json complete-evaluation.json work-items.json \
  --queue-plan-sha256 "$APPROVED_QUEUE_PLAN_SHA256" --verify queue-report.json
```

The model uses **strict FIFO**: arrival time, then scenario ID and repeat break ties. Jobs start at
the earliest feasible time; equal-start capacity ties use slot ID. Labels are deterministic tie-breakers,
not urgency, fairness, rights, or eligibility priorities. Each job must fit wholly within one window;
completion exactly at its end is allowed. Adjacent windows are not silently merged. No service is
split across breaks, preempted, or extended through overtime. A head reserved for a future slot cannot
be overtaken by a later short job. A head that cannot fit anywhere blocks every later item; this can
leave apparent spare capacity unused. This is a stated FIFO-model limitation, not an optimization.
Skill-specific, urgent, preemptive, abandoning, retrying, or carry-in workloads require a different model.

Every job retains its scheduled start/finish or explicit unscheduled reason. Maximum scheduled wait
and maximum unserved wait at the horizon remain separate, so unfinished work cannot disappear into
an average of completed jobs. The timeline combines all events at the same second before reporting
waiting and in-service counts; immediate starts create no artificial positive wait. Work finishing at
its declared deadline is within it. Unscheduled work with a deadline at/before the horizon fails that
declared deadline; deadlines beyond the horizon remain unresolved. Omitted deadlines remain unknown.

**Valid diagnostic reports exit 0 even when jobs are blocked or deadlines fail; invalid inputs or
replay mismatches exit 2.** No threshold, staffing level, deployment, or human decision is approved.
Replay starts from both original plans, the full evaluation, and all work items, not a supplied report.
Plan pins bind raw bytes; evaluation/work-item hashes bind parsed JSON values. Every input and the
composed report is bounded to 2 MB; no truncation or overwriting is allowed. Keep all original inputs
and use a matching trusted implementation. Data capture is not atomic or source-authenticated.
Review identifiers, times, scores, and hashes before sharing. No model, adapter, human action,
subprocess, upload, or network request is executed by this command.

### Review lifecycle costs without turning unknowns into zero

`aau lifecycle-cost` computes **declared constant-USD scenarios**, including costs outside model
calls. It is a planning diagnostic, not a validated cost estimate or an award recommendation.
Unlike `operating-eval`, which describes recorded attempts, this command uses explicitly supplied
workloads and rates. It never extrapolates a benchmark pass rate into production demand or savings.

**Does timing change the price?** The separate [monthly pricing review](../docs/PILOT_PRICING.md)
uses the same plan and rates. Replace one flat case charge with a monthly fee and expiring
allowance. Compare the supplied schedule with the lowest and highest possible charges at
that volume. Missing timing never defaults to evenly distributed demand.

Run the synthetic walkthrough from a **trusted current checkout/local wheel** (not the older
published PyPI release):

```bash
pip install -e harness
aau lifecycle-cost-demo --out /tmp/my-lifecycle-review
```

Read the generated `README.md`. Eight files retain one plan, three rate variants, three reports,
and the guide. Four scenarios show fixed and recurring costs, a review-event surge, a combined
case/review surge, and a shorter horizon. The complete expected scenario has $3,000 in model
usage and $368,000 in declared costs. With exit cost unknown, $353,000 is **only a subtotal**.
These values are invented for the walkthrough; they are not current vendor quotes, real agency
workloads, forecasts, salaries, or observed savings.

For an independently reviewed plan and your own rate assumptions:

```bash
aau lifecycle-cost plan.json rates.json --plan-sha256 "$APPROVED_COST_PLAN_SHA256" --out cost-report.json
aau lifecycle-cost plan.json rates.json --plan-sha256 "$APPROVED_COST_PLAN_SHA256" --verify cost-report.json
```

Protect the expected plan hash independently of a supplier's delivery. It binds the cost census,
quantity drivers, scenarios, and assumptions. Rate sources are declared, not fetched or authenticated.
Exact raw input hashes are retained in the report; verification recomputes every rendered report byte.
Existing output files are never overwritten.

#### Cost-plan contract

The plan has exactly these fields:

- `plan_version`: `aau-lifecycle-cost-plan/1.0`.
- `currency`: `USD`; no implicit currency conversion.
- `assumptions`: nonempty description of scope, price basis, exclusions, and workload assumptions.
- `cost_items`: 1–100 rows with exactly `cost_id`, `category`, `driver`, and `description`.
- `scenarios`: 1–20 rows with exactly `scenario_id`, `months`, `cases`, `reviews`, and `assumptions`.

Every plan must include at least one line in each of these cost categories: `implementation`,
`model_usage`, `infrastructure`, `human_review`, `monitoring`, `security_privacy_accessibility`,
and `transition_exit`. Additional lines can use `other`. This is a disclosure prompt, not a
standard work breakdown structure or proof of cost completeness. If a cost does not apply,
use an explicit zero rate and explain why; do not delete the category. Check for omitted and
double-counted obligations with qualified acquisition/cost reviewers.

| Driver | Quantity applied to the supplied unit rate |
|---|---|
| `one_time` | 1 for each scenario; setup/exit do not disappear when the horizon shortens |
| `per_month` | Supplied `months` |
| `per_case` | Supplied `cases` over the entire horizon, **not cases per month** |
| `per_review` | Supplied review events over the entire horizon, not a staff headcount |

Months must be an integer from 1 through 120. Cases and reviews must be integers from 0 through
1,000,000,000; booleans, fractions, negatives, and inferred values are rejected. Multiple reviews
per case are possible, so review counts are not restricted to case counts. IDs are distinct
lowercase slugs, starting with a letter and containing up to 64 letters/digits/underscores/hyphens.
Descriptions allow up to 500 characters; assumptions allow up to 2,000.

#### Rate contract and unknowns

The rate document has exactly `format_version: "aau-lifecycle-cost-rates/1.0"`, `currency: "USD"`,
and `rates`. Each rate row has exactly:

- `cost_id`, matching one planned cost line.
- `unit_cost_usd`: a nonnegative decimal **string**, with up to 12 integer and 6 fractional digits,
  or `null` for unknown. Floats, negatives, scientific notation, and silent rounding are rejected.
- `basis`: `estimate`, `quote`, `synthetic`, or `unknown`. A supplied numeric rate cannot use `unknown`.
- `source_ref`: a nonempty source reference up to 500 characters; never dereferenced by this tool.
- `assumptions`: nonempty scope/limitations, up to 2,000 characters.

Missing rows are permitted and labeled `missing`; explicit null rates are labeled `unknown`.
Duplicate and unplanned rate IDs are invalid. Every planned line remains in every scenario.
An unknown rate with positive quantity makes that category and the scenario total `null`.
Known contributions remain a separately labeled subtotal. With zero quantity, a variable line
has zero extended cost **under the declared linear model**, while its unknown rate stays unknown.
This is not a waiver of minimum commitments: model such commitments separately or use a more
appropriate model. An empty rate list is valid evidence of missing costs, not a free solution.

Reports retain each quantity × unit-rate calculation, source and assumption declarations,
category subtotals, unknown active cost IDs, and scenario totals. Arithmetic uses integer
micro-dollars and fixed six-decimal strings without rounding. Precision is computational, not
evidence of precise source estimates. Comparisons use the first declared scenario as the
baseline and list exactly which quantity drivers changed. If any compared total is unknown,
the difference remains unknown. Several changed quantities are never labeled a one-factor
sensitivity analysis; even one changed quantity is only conditional arithmetic, not a complete
sensitivity/risk study.

All inputs and reports are bounded to 2 MB. Exit **0** means a valid diagnostic, even with
unknown totals. Exit **2** means invalid input/output or a report that does not recompute.
No result asserts affordability, comparative effectiveness, source validity, benefit, savings,
compliance, or authorization. Fixed/linear rates do not model tiered pricing, discounts,
inflation, probabilistic contingency, financing, or taxes unless explicitly represented by
appropriate supplied lines. No network, model, adapter, or subprocess is called. Protect
procurement-sensitive information; these files are not sanitized for public sharing.

See the [agency evaluation path](../GOVERNMENT_EVALUATION_PATH.md) for source-backed motivation
and the separate quality, security, human-review, and pilot decisions this does not replace.

### Find untested conditions before trusting averages

`aau coverage-review` checks **which declared conditions have recorded evidence**, separately from
whether the model performed well. A hundred repeats of one case cannot fill an untested condition.
An unknown classification is not guessed, and an excluded condition cannot silently disappear.

Try the no-key example from a reviewed current checkout/local wheel, not the older public PyPI release:

```bash
aau coverage-review demo --out /tmp/my-coverage-review
```

Open each `review.html` locally and read the generated `README.md` for replay commands. The demo
contains three six-file packets and a guide. All cases, annotations, scores, and fingerprints are
constructed; no model, government service, participant, or live endpoint was evaluated.

| Packet | Recorded evidence | Coverage conclusion |
|---|---|---|
| `gap` | 40 all-one observations from four cases; no assisted/Spanish case | `coverage_not_met` |
| `uncertain` | 50 observations from five cases; the new assisted case has unknown language | `coverage_not_verified` |
| `covered` | The fifth case is classified Spanish; all four cells meet the declared floor | `coverage_met` |

The default example requires one distinct case and two complete-metric repeats per cell. Those
floors are illustrative choices, **not adequate sample sizes for a real evaluation**. Zero scores
can also meet coverage: use separate performance, safety, operational, and domain reviews.

#### Declare scope before reviewing results

Independently review and retain the plan's SHA-256 outside the delivered packet. A self-supplied
hash does not establish preregistration, identity, authority, or an authentic study. Use new paths:

```bash
aau coverage-review create plan.json inventory.json evaluation.json \
  --plan-sha256 "$APPROVED_COVERAGE_PLAN_SHA256" --out /tmp/coverage-packet
aau coverage-review verify /tmp/coverage-packet --plan-sha256 "$APPROVED_COVERAGE_PLAN_SHA256"
```

Both commands return **0** for met declared coverage, **1** for a valid report with unmet or
unverified coverage, and **2** for invalid inputs, a wrong pin, or failed replay. Exit 1 is not
a corrupt packet. The demo command returns 0 after constructing all three valid examples;
do not chain their verification commands with `&&` and expect all three to return 0.

The exact six files are `plan.json`, `inventory.json`, `evaluation.json`, `review.json`,
`review.html`, and `manifest.json`. Original input bytes are retained. Verification reconstructs
every derived byte with the same trusted implementation; editing an HTML/report and updating its
manifest still fails. Use this command's verifier, not the generic `inspect-pack` verifier.
Unexpected members, nested directories, links, and special files are rejected. JSON must be
finite, duplicate-key-free, and bounded to 2 MB per file; expanded outputs are bounded too.

#### Input contracts

Plan and inventory reject unknown fields. The plan has exactly:

```json
{
  "plan_version": "aau-coverage-plan/1.0",
  "purpose": "Constructed service-routing coverage; no actual service evaluation.",
  "dimensions": {
    "channel": ["self-service", "assisted"],
    "language": ["english", "spanish"]
  },
  "minimum_cases": 1,
  "minimum_complete_repeats": 2,
  "required_metrics": ["completion", "authorization"],
  "cell_overrides": []
}
```

- `purpose` is nonblank text up to 2,000 characters. There are 1–5 dimensions, each with 1–10
  unique levels, and at most 200 cells in their **full Cartesian product**. Dimension/level IDs
  match `[A-Za-z0-9][A-Za-z0-9_.-]{0,79}`. Dimensions are sorted; level order is preserved.
- Default `minimum_cases` is an integer 1–500; `minimum_complete_repeats` is an integer 1–10,000.
  Booleans are not integers. `required_metrics` lists 1–100 unique nonblank names of at most 200
  characters. Every named metric must occur **together in an observation**, not on different repeats.
- Each optional `cell_overrides` entry has exactly `coordinates` (every dimension), `minimum_cases`
  (integer 0–500), and nonblank `rationale` (up to 1,000 characters). Coordinates must be unique and
  inside the grid. Zero explicitly excludes that cell, but it remains visible with its rationale;
  at least one cell must remain required. Changing scope changes the required raw plan pin.

Inventory has exactly `inventory_version: "aau-coverage-inventory/1.0"`, nonblank `source_label`
(up to 200 characters), and `items` (1–500). Each item has exactly:

```json
{
  "scenario_id": "example-case",
  "scenario_sha256": "<64 lowercase hexadecimal characters, matching the evaluation context>",
  "attributes": {"channel": "assisted", "language": null}
}
```

Replace the illustrative hash placeholder. IDs are unique nonblank strings up to 200 characters;
declared scenario hashes must also be unique. `attributes` must name every dimension, with a
declared level or explicit `null`. Unknown levels and omitted keys are invalid. Different hashes
do **not** prove semantic diversity, independence, authenticity, or correct annotations.

Use an AAU evaluation with complete scenario/repeat rows, such as `import-eval` output or a saved
runner result. `audit-eval` must find its summaries consistent; no summary is silently repaired.
Every observed scenario must be in the inventory; inventory-only cases are retained as unobserved.
When `evaluation_context` is present, its declared fingerprints must cover exactly the observed
IDs and match the inventory. A mismatch or malformed context is invalid. An entirely absent context
leaves binding unavailable; **do not invent hashes to turn an unbound import into verified coverage**.
The Inspect adapter intentionally does not invent scenario-context fingerprints.

#### How to interpret the report

A case counts once in its cell only when all attributes are known, declared fingerprints match,
and enough recorded repeats contain every required metric. Score magnitudes are not compared to
performance thresholds. An eligible but incompletely classified or unbound case appears as
uncertain in each compatible cell. Insufficient complete observations and unobserved cases cannot
count as supplied coverage, even though future evidence might change that result.

For each required cell: enough counted cases means `coverage_met`; counted plus uncertain below
the floor means `coverage_not_met`; otherwise it is `coverage_not_verified`. Overall, any unmet
cell wins over uncertainty; otherwise any uncertain cell prevents a met conclusion. Excluded
cells are reported separately. **Uncertain cases may appear in several cells: their possibilities
cannot be summed or assumed simultaneously attainable.** This is not a global assignment solver.

The offline HTML exposes all cells and all cases, including flags and fingerprint availability.
Tables have captions, column headers, and keyboard-focusable scrolling regions; no scripts or
remote assets are loaded. This is not accessibility-conformance evidence. Source bytes are not
sanitized: obtain permission and protect sensitive case metadata before sharing a packet.

Research checked November 19, 2026: [NIST AI RMF 1.0's validity discussion](https://airc.nist.gov/airmf-resources/airmf/3-sec-characteristics/)
connects accuracy claims with realistic, representative test sets and documented methodology.
[Apple's evaluation-dataset guidance](https://developer.apple.com/documentation/evaluations/designing-evaluation-datasets)
recommends relevant variation across dimensions and deliberate test-set design. Our inference is
that a declared grid can expose one class of missing evidence. It does **not** establish population
representativeness, fairness, statistical power, protected holdouts, compliance, or deployment
readiness. Resource bounds and user-selected floors are engineering choices, not those sources'
requirements. Domain experts must still justify scope, cases, exclusions, annotations, and studies.

### Compare pilot outcomes by original assignment

Did a new service route really do better, or did fewer outcomes get recorded?
Use a trusted checkout or a wheel built from it:

```bash
aau pilot-flow demo --out pilot-examples
```

Open `pilot-examples/attrition/review.html` and then `complete/review.html`. Both show
80% versus 60% among known outcomes. In the first, ten of the twenty assigned to the new
route have no recorded outcome. With all assignments counted, the difference could be
−20 to +30 percentage points. In the second the recorded difference is exactly +20 points.
Neither result establishes a causal effect.

The [pilot review guide](../docs/PILOT_FLOW.md) covers the two separately pinned inputs,
service crossover and nonuse, replay, missingness bounds and privacy limits. The packet
retains both source files. Use synthetic or authorized, nonidentifying inputs only.

### Did one arm get easier work?

Have service events and a workload roster? [Build one linked pilot brief](../docs/PILOT_BRIEF.md)
from the same inputs with `python3 -I -B -S harness/tools/pilot_brief.py demo --out briefs`.
It derives the endpoint ledger instead of accepting precomputed success counts.

Run `python3 -I -B -S harness/tools/pilot_strata.py demo --out workloads`
from a trusted checkout with Python 3.11+. Open `workloads/reversal/review/review.html`.
The [workload review](../docs/PILOT_STRATA.md) combines the pilot plan and outcome
ledger with a separately pinned classification for every assignment. Compare
actual workloads with a shared mix. Missing outcomes widen the range. An absent
arm withholds the common-mix result; it never silently drops a workload.

### Was the service fulfilled at the deadline?

A closed request may only have been transferred. Even a recorded fulfillment can be
reopened. The [fixed-window service review](../docs/PILOT_WINDOW.md) derives a
day-specific endpoint from separately pinned assignments, timing rules and service records.

```bash
aau pilot-window demo --out service-examples
```

Compare `reopened-before/review.html` with `reopened-after/review.html` inside the output.
The same task is reopened on day 29 or day 31. Only the former changes its day-30 result.
Follow the link to the original-assignment comparison. Incomplete follow-up stays unknown;
an administrative closure alone does not establish fulfillment or failure.

### Did a better deadline score hide more time unfulfilled?

[Replay the same service timelines](../docs/PILOT_TIME.md) with
`python3 -I -B -S harness/tools/pilot_time.py demo --out service-time`
in a trusted checkout. Compare the deadline endpoint to all time before
fulfillment and after reopening, keeping unknown histories in the denominator.

### Practice assessing a service claim without seeing the key

From a trusted checkout or the [source starter](https://immu4989.github.io/awesome-agentic-usecases/pilot-starter/)
with Python 3.11+, create a synthetic worksheet and separate coordinator debrief.
This tool is not a command in the published wheel.

```sh
python3 -I -B -S harness/tools/pilot_exercise.py prepare --out practice-kit
```

Keep the two printed pins separately. Only `practice-kit/participant/` is for practice.
The [exercise guide](../docs/PILOT_EXERCISE.md) covers verifying an isolated copy,
scoring one to five rounds and replaying the original responses. The ten contrasts
include wrong-run evidence, insufficient coverage and valid negative findings.

### Compare changing cohorts with a fixed case mix

`aau case-mix` compares two complete `coverage-review` packets using one independently pinned
condition grid and one fixed set of cell weights. It keeps raw, within-cell and fixed-mix results
side by side: a higher overall rate can hide worse results in every cell when the cohort changes.
These are **different cohorts, not paired cases**; the comparison does not identify a causal effect.

From an approved current checkout/local wheel, use new output paths:

```bash
aau case-mix demo --out /tmp/case-mix-examples
# Alternative packaged walkthrough: aau workflows demo case-mix --out /tmp/case-mix-learning
aau case-mix create approved-request.json baseline-coverage candidate-coverage \
  --request-sha256 "$APPROVED_CASE_MIX_REQUEST_SHA256" --out case-mix-packet
aau case-mix verify case-mix-packet --request-sha256 "$APPROVED_CASE_MIX_REQUEST_SHA256"
```

Approve the grid, case definitions, scoring and weights before inspecting comparative outcomes.
Retain the exact request-byte hash independently of either delivery. The request binds the common
coverage plan and both inventories/evaluations, not just their summaries. For a two-cell plan:

```json
{
  "request_version": "aau-case-mix-request/1.0",
  "plan_sha256": "<common coverage-plan byte hash>",
  "baseline": {
    "inventory_sha256": "<baseline inventory byte hash>",
    "evaluation_sha256": "<baseline evaluation byte hash>"
  },
  "candidate": {
    "inventory_sha256": "<candidate inventory byte hash>",
    "evaluation_sha256": "<candidate evaluation byte hash>"
  },
  "weights": [
    {"coordinates": {"channel": "self-service"}, "weight": 1},
    {"coordinates": {"channel": "assisted"}, "weight": 1}
  ]
}
```

Replace every hash placeholder with its independently reviewed 64-character SHA-256. Every
Cartesian-grid cell must appear exactly once with all coordinates and an integer weight from
1 to 1,000,000; exclusions and zero weights are not allowed. Both native packets must replay,
retain the **same exact plan bytes**, and contain evaluation context with matching `scoring_sha256`.
Each evaluation's `n_repeats` must equal the plan's `minimum_complete_repeats`. Nonbinary required
metrics reject the comparison; do not silently threshold them or rewrite missing values to zero.

Each inventory case contributes once, not once per repeat. Success requires every required metric
to equal 1 on **every** repeat. Any known zero establishes failure; otherwise a missing required
metric or unobserved case remains unknown. Missing cases stay in the planned denominator.
Each cell's floor requires **native complete measured cases**, not merely enough inventory entries.
A partially measured case with a known zero remains a failure in raw totals and case counts,
but cannot fill that measured-case floor; an under-floor cell still has constrained rates [0, 1].
Absent/below-floor cells, or cells with possible unclassified membership, retain the conservative
rate interval **[0, 1]**. Their fixed weights are never dropped or renormalized onto available cells.
Other unresolved case outcomes retain lower/upper bounds rather than an invented point estimate.
The fixed-mix interval weights each cell's endpoints using the same declared total weight on both
sides. These are descriptive uncertainty bounds, not sampling confidence intervals.

The synthetic `reversal` makes the aggregation trap explicit:

| Recorded measure | Baseline | Candidate |
|---|---:|---:|
| Self-service case successes | 9/10 | 80/100 |
| Assisted case successes | 40/100 | 3/10 |
| Raw case success fraction | 49/110 | 83/110 |
| Equal-weight fixed-mix fraction | 0.65 | 0.55 |

The symmetric rate/composition decomposition follows the
[Census manual, §5.2, printed pp. 55–56](https://www2.census.gov/library/publications/1993/demographics/p23-186.pdf#page=63):
with observed arm case shares `s` and cell success rates `r` (`B` baseline, `C` candidate), average
shares weight rate changes, while mean rates weight share changes. For `reversal`, the raw
**+30.91 percentage points = −10 within-cell +40.91 composition** (rounded). This descriptive
identity is **not causal** and is separate from the prespecified fixed-weight index. It is withheld
if any cell is absent, has possible unclassified membership, falls below its native complete-case
floor, or retains an uncertain rate; omitted components must not be read as zero.

```text
within-cell = Σ_i ((s_Bi + s_Ci) / 2) × (r_Ci − r_Bi)
composition = Σ_i ((r_Bi + r_Ci) / 2) × (s_Ci − s_Bi)
raw change = within-cell + composition    (multiply by 100 for percentage points)
```

Both cells worsen despite the raw increase. `stable-mix` is the only exit-0 demo; `missing-cell`,
`unclassified` and `incomplete` preserve gaps, while `masked-regression` retains a within-cell
decline even when an aggregate looks favorable. Exit **1** means a gap, unresolved uncertainty,
or a raw, fixed-mix or within-cell decline; **0** means no recorded flags, not approval or improved
service. Exit **2** rejects invalid controls, packets or replay. Retain the request, source packets
and trusted implementation. These synthetic examples establish no actual service outcomes.

[CDC's direct-standardization explanation](https://www.cdc.gov/nchs/hus/sources-definitions/age-adjustment.htm)
motivates using fixed composition weights, while warning that adjusted rates are comparative
indexes rather than actual risk measures. This is a **descriptive adaptation**, not CDC's official
age-adjustment method or endorsement. [GAO-21-519SP's data principle](https://www.gao.gov/assets/720/716110.pdf#page=50)
places assessment of data quality, representativeness and bias with accountable reviewers.
Weights and matching hashes do not establish representative cohorts, reliable annotations,
independence, fairness, causal improvement, population effects or deployment readiness. Explain
why these cells and weights matter, investigate selection/missingness, and protect sensitive
inventories and original evidence; packets are not sanitized for sharing.

### Check whether the sample supports a fixed-mix change

“Success rose from 50% to 80% in both channels.” Before relying on that statement, ask
**how many distinct cases, how were they chosen, and did the study finish as planned?**
The same recorded gain can mean very different things. Try an offline, fully synthetic example:

```bash
aau case-mix-support demo --out sample-support
# Or: aau workflows demo case-mix-support --out sample-support-guide
# Open sample-support/small/review.html, then large/review.html.
# README.txt includes the exact verification commands and expected exits for all four folders.
```

| Example | Recorded successes in each channel | What the example supports | Exit |
|---|---|---|---:|
| `small` | 5/10 → 8/10 | Interval includes zero. The direction is inconclusive, not equivalent. | 1 |
| `large` | 100/200 → 160/200 | Positive fixed-weight difference **if** the declared sampling assumptions hold. | 0 |
| `fixed-benchmark` | Same evidence as `large` | Descriptive results only; no population inference. | 1 |
| `stopped-early` | Same evidence as `small`, but 200 planned per channel | Horizon not met; aggregate inference withheld. | 1 |

These are separate illustrations, not permission to keep sampling until the interval excludes zero.
All scores are constructed. Each scenario has two repeats but counts **once**. No agency,
product or service was tested. With a fixed benchmark, use the descriptive results.

**Before sampling**, separately review and retain the exact bytes and SHA-256 of a support plan.
It freezes the [coverage plan](#find-untested-conditions-before-trusting-averages), target weights,
per-arm sample sizes, sampling basis and family error probability. For example, replace the
placeholder and document a defensible sampling frame, method and planned stopping rule:

```json
{
  "plan_version": "aau-case-mix-support-plan/1.0",
  "coverage_plan_sha256": "<independently approved SHA-256 of the coverage plan bytes>",
  "sampling_design": "declared_iid_fixed_horizon",
  "sampling_basis": "Replace with the actual frame, selection procedure and fixed horizon.",
  "family_error_probability": "0.05",
  "sample_sizes": [
    {"coordinates": {"channel": "self-service"}, "weight": 1, "baseline": 200, "candidate": 200},
    {"coordinates": {"channel": "assisted"}, "weight": 1, "baseline": 200, "candidate": 200}
  ]
}
```

Use `fixed_benchmark` when the cases are a fixed suite. Use `declared_iid_fixed_horizon` only
for independent, identically distributed scenario bundles within each arm and condition under
stable scoring. Require one row per condition, with positive integer sample sizes (up to 500
cases total per arm), positive integer weights matching the later comparison, and a decimal
string for the family error probability (greater than zero, at most 0.5, up to six decimal places).

**After recording**, separately retain the SHA-256 of the case-mix request that binds the
actual evaluations and inventories. Do not adopt either expected hash from an untrusted delivery.
The sampling plan does not depend on later results. Neither hash proves when choices were made.
Document the candidate pair, configuration and scoring criteria before observing outcomes too:
the later native evidence binds those fingerprints, not the sampling plan. Selecting a favorable
pair or scoring rule after looking at results invalidates this interpretation.

```bash
aau case-mix-support create support-plan.json case-mix-packet \
  --plan-sha256 "$DESIGN_SHA256" --request-sha256 "$COMPARISON_SHA256" --out support-review
aau case-mix-support verify support-review \
  --plan-sha256 "$DESIGN_SHA256" --request-sha256 "$COMPARISON_SHA256"
```

Each replay recomputes the native comparison, including both coverage packets. Mismatched
plans or weights, invalid evidence or modified outputs reject the review (2). A missing,
under-covered, incompletely measured or potentially misclassified cell, or a horizon mismatch,
withholds aggregate inference (1). Its weight and error allocation do not move to other cells.
The original descriptive estimates remain available in `case-mix/review.html`. A native regression
still returns 1 even if the aggregate interval is positive. Only an unflagged native comparison
**and** a strictly positive conditional difference return 0. This is not approval or a vendor ranking.

**Method.** For K declared cells, construct two-sided
[exact binomial intervals](https://www.itl.nist.gov/div898/handbook/prc/section2/prc241.htm)
for both arms using α/(4K) per tail. The [Bonferroni inequality](https://www.itl.nist.gov/div898/handbook/prc/section4/prc473.htm)
protects all 2K intervals together under the stated models. Apply the same fixed weights to
their endpoints; subtract the baseline upper endpoint from the candidate lower endpoint for
the lower difference, and vice versa for the upper difference. This conservative construction
does not assume independence **between** intervals. Exact fractions in `report.json` govern
the direction; HTML rounds for display. Do not apply it to clustered or adaptively selected
cases, repeated looks or post-hoc weights. It cannot establish representativeness, causality
or public benefit. Restrict access: the packet retains original records and identifiers.

### Compare grader changes without mistaking abstention for correction

`aau grader-compare` answers a different question from a single grader audit: **which judgments
changed when the grader changed?** Both sides use the same approved rubric, fallible reference
labels, evidence fingerprints, and complete item/criterion census. A candidate cannot improve
its apparent agreement silently by omitting the baseline's difficult cases.

From a trusted current checkout/local wheel (not the older public PyPI release):

```bash
aau grader-compare demo --out /tmp/paired-grader-example
```

Use a new directory. Open its `README.md` and each packet's `review.html`. All examples are
constructed, offline, and key-free; no model, supplier code, transcript, or network is executed.

| Synthetic validation result | Agreement on own decided reference pairs | Decided reference-pair coverage | What the paired review preserves |
|---|---:|---:|---|
| Baseline | 4/6 | 6/8 | Two false passes |
| Corrected candidate | 6/6 | 6/8 | Both errors corrected |
| Abstention trap | 4/4 | 4/8 | Both errors become abstentions, **not** corrections |
| Omission trap | 4/4 | 4/8 | Both errors become missing judgments, **not** corrections |
| Net gain with regression | 5/6 | 6/8 | Two corrections **and one new false failure** |

The remaining two references are disputed/unreviewed, not errors or successes. The examples do
not establish that abstention is bad: appropriate escalation may be desirable, but it is a
different outcome from correcting a judgment and requires its own capacity/quality evidence.

For your already authorized recorded evidence, reuse the exact
[grader-review input contracts](#audit-the-grader-before-trusting-its-scores):

```bash
aau grader-compare create approved-plan.json reference.json baseline-judgments.json candidate-judgments.json \
  --plan-sha256 INDEPENDENTLY_RETAINED_PLAN_BYTE_HASH \
  --baseline-sha256 INDEPENDENTLY_RETAINED_BASELINE_BYTE_HASH \
  --out paired-review
aau grader-compare verify paired-review \
  --plan-sha256 INDEPENDENTLY_RETAINED_PLAN_BYTE_HASH \
  --baseline-sha256 INDEPENDENTLY_RETAINED_BASELINE_BYTE_HASH
```

Replace both placeholders with independently reviewed SHA-256 hashes of the exact file bytes.
Do not trust pins supplied only alongside candidate evidence. The existing plan pins the reference
bytes, rubric fingerprint, item fingerprints, partition assignments, and groups. The additional
baseline pin prevents substituting a weaker baseline. Pins prove byte agreement, not who approved
the study or whether it preceded tuning. Same grader IDs are allowed and are not identity proof.

The **seven-file packet** retains `plan.json`, `reference.json`, `baseline.json`, and `candidate.json`
byte-for-byte, plus recomputed `review.json`, script-free `review.html`, and `manifest.json`.
Verification reconstructs every derived byte from originals and both external pins; changing a
manifest does not make altered evidence acceptable. Existing destinations, unexpected members,
symlinks, malformed contracts, duplicate/outside-census rows, rubric mismatches, and changed
fingerprints are rejected. Missing judgment rows remain `missing` and never shrink the census.
Unknown reference labels remain explicit. Numeric scores are not silently converted to labels.

Each calibration/validation × criterion × group scope contains:

- Separate existing baseline/candidate confusion matrices, exact numerators/denominators, and coverage.
- A complete reference × baseline-verdict × candidate-verdict transition table in JSON, including
  `pass`, `fail`, `abstain`, and `missing` on each side. The HTML presents change counts and all paired cases.
- Counts for unchanged judgments, wrong-to-right, right-to-wrong, either-to-undecided,
  undecided-to-either, changed undecided states, and unresolved references. “Wrong” and “right”
  mean disagreement/agreement with supplied labels, not established truth. “Unchanged” is not “correct.”
- Agreement for both graders on the **same common decided pairs**, next to that subset's coverage
  of all planned items. Empty denominators are null/undefined, never perfect scores.

All original grader-review bounds remain: 1–500 declared items, 1–10 criteria, at most 19 additional
groups, and 2 MB per input/generated member. Expanded reports also have a 2 MB bound. These are
engineering limits, not recommended study sizes. Overlapping groups, multiple criteria, and repeated
use of a benchmark do not create independent samples. No pooled headline, p-value, confidence interval,
ranking, or automatic deployment verdict is produced. A selected common-decided subset may still be
unrepresentative; do not use it to conceal lost coverage. Changed rubrics/reference sets require a
separate study, not forced pairing under this contract.

Exit **0** means a descriptive diagnostic was computed/verified, including for all negative examples;
exit **2** means invalid input, pins, output, or packet. This is deliberately **not a CI acceptance gate**.
Raw evidence can be sensitive. Keep originals and a matching trusted harness, protect held-out data
from tuning teams, and obtain permission before sharing. Hashes do not authenticate execution,
validate reference expertise, or prove independent/representative sampling.

Research checked November 19, 2026: [Anthropic's agent-evaluation guidance](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)
recommends checking model graders against expert judgments and allowing uncertainty rather than
forcing unsupported decisions. [NIST AI RMF 1.0, MEASURE 1.2 and 2.1](https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.100-1.pdf)
addresses reassessment of metrics and documentation of test sets/tools. Our inference is that
paired error/coverage accounting helps reviewers inspect a changed measurement tool; these sources
do not prescribe this algorithm or endorse the repository. Independent reproduction, expert reference
validation, statistical study design, and authorized user studies remain necessary for broader claims.

### Collect reference ratings with offline worksheets

`aau rating-sheet` turns a pinned reference-review plan and its actual plain-text evidence into
individual local worksheets, then reconciles downloaded responses into the native reference packet
described below. It does not contact reviewers, run models, authenticate people, or establish that
reviewers are independent. Use a trusted matching checkout/local wheel containing this command.

```bash
aau rating-sheet demo --out rating-demo
```

The new demo directory contains `plan.json`, `sources/`, `prepared/`, `returns/`, `collection/`, and
a `README.md` with synthetic plan/receipt pins and exact replay commands. Six ratings are assigned;
five are submitted, including one abstention, and one is omitted. The three resulting references
are decided, disputed, and unreviewed respectively. No human study took place. Successful demo
creation exits 0; verifying its intentionally unresolved collection exits 1.

The coordinator workflow is:

```bash
aau rating-sheet prepare panel-plan.json sources \
  --plan-sha256 "$EXPECTED_PANEL_PLAN_SHA256" --out prepared
aau rating-sheet verify-prepared prepared --plan-sha256 "$EXPECTED_PANEL_PLAN_SHA256"

# After reviewers explicitly download their responses into a separate returns directory:
aau rating-sheet collect prepared returns \
  --plan-sha256 "$EXPECTED_PANEL_PLAN_SHA256" --out collection
aau rating-sheet verify collection --plan-sha256 "$EXPECTED_PANEL_PLAN_SHA256" \
  --receipt-sha256 "$EXPECTED_COLLECTION_RECEIPT_SHA256"

# Native downstream packet verification is separate from the worksheet receipt:
aau reference-review verify collection/packet --plan-sha256 "$EXPECTED_PANEL_PLAN_SHA256"
```

Use new output directories outside input directories. The plan pin must come from the coordinator's
independent review channel. After reviewing the collection, independently retain the SHA-256 of
the exact `collection/receipt.json` bytes and provide that expected receipt pin separately to later
receivers. Do not derive an expected pin from the candidate packet during verification. The plan
binds assignments and source bytes; the receipt additionally binds this collection of returned
forms and its native export. Neither hash authenticates the respondent or proves approval.

**Verify before opening or distributing HTML.** Run `verify-prepared` using the matching trusted
harness and independently held plan pin. It regenerates and compares every prepared member without
executing the supplied HTML. Open only a matching trusted worksheet locally. Worksheets contain
the harness's JavaScript for validation and an explicit JSON download; evidence is escaped text,
not executable markup. This is different from the script-free downstream review reports. Do not
open an arbitrary file merely because it is called `sheet-01.html` or contains an assignment token.

For an individual reviewer, send their **file hash** (`sheet_sha256` in the verified coordinator
index) through a separate trusted channel. Without receiving the rest of the panel, they can check
their unopened file with:

```bash
aau rating-sheet verify-sheet sheet-01.html --sheet-sha256 "$EXPECTED_SHEET_SHA256"
```

This compares bytes only (exit 0 for a match, 2 otherwise). It does not inspect code for safety.
Do not substitute the assignment fingerprint displayed inside the form or a hash from the same
untrusted delivery. If the coordinator or delivery channel cannot be verified, do not open the form.

Give each reviewer **only their individually assigned `sheet-01.html`, `sheet-02.html`, etc.** Keep
`plan.json`, `assignments.json`, the other worksheets, and the collection with the coordinator.
Every worksheet contains the **complete rubric, criteria, and all evidence**, not a redacted subset.
Sharing even a single sheet therefore requires permission to disclose all that text. Worksheets
omit the plan's item IDs, groups, split labels, and rater identities, but cannot remove identity or
outcome clues already present in evidence. Aliases and deterministic case-order rotation are not
randomization, proven blinding, or proof of different human reviewers; order can repeat when there
are more reviewers than items.

In the trusted worksheet, read the rubric, select `pass`, `fail`, or `abstain`, and supply a nonblank
rationale of at most 1,000 Unicode code points. Leaving both controls blank omits that rating.
Partial and empty responses are allowed; a half-filled row blocks download until completed or
cleared. **There is no autosave or submission.** Closing or reloading can discard entries. Use
“Download response JSON” explicitly, keep the resulting file, and return it through your approved
channel. The worksheet sends nothing and makes no network requests; JavaScript must be enabled
for its local validation and download. Neither prepare nor verification opens the browser for you.

Keep the expected `response-01.json`, `response-02.json`, etc. filenames. Browser-added duplicate
suffixes are not accepted names. Check the assignment fingerprint before resolving a filename
collision; never rename another slot's response or change its token to make it fit. Filenames select
the planned slot, while `assignment_sha256` must also match that slot. Tokens prevent accidental
cross-assignment reuse but are not credentials, signatures, or proof of who entered a judgment.

The closed source contracts are:

- **Plan:** the existing `aau-reference-review-plan/1.0` object described below: `plan_version`,
  `rubric_sha256`, `reference_basis`, `criteria`, `items`, `groups`, `raters`, and `adjudicators`.
  Each item has `item_id`, `evidence_sha256`, and `split`. All raters are assigned every item and
  criterion. Adjudicator IDs remain declared but this collection step makes no adjudications.
- **Sources:** a flat directory containing only `rubric.txt` and `evidence-001.txt`,
  `evidence-002.txt`, etc., **in one-based plan item order**, not filename-derived item IDs.
  Their exact raw bytes must match the plan's rubric/evidence hashes, including whitespace.
  Contents must be nonblank UTF-8 plain text; control characters other than tab, carriage return,
  and newline are rejected. Markup is displayed literally, not interpreted; PDFs, images, links,
  or instructions in the text are not fetched or executed.
- **Returns:** a flat directory containing only the assigned response filenames. Missing files
  and missing rows are allowed and retained as missing ratings. No extra files, nested directories,
  unknown cases/criteria, duplicate case/criterion rows, forged role fields, or explicit `missing`
  verdicts are accepted. JSON must use the exact response envelope and row fields below.

```json
{
  "format_version": "aau-rating-response/1.0",
  "assignment_sha256": "<the unchanged 64-character assignment hash from this worksheet>",
  "rows": [
    {"case_id": "case-001", "criterion": "authorization", "verdict": "abstain", "rationale": "The supplied record lacks the necessary approval evidence."}
  ]
}
```

This is a shape example, not a substitute for the worksheet's actual token or criterion IDs.
Case aliases are local to one worksheet: `case-001` can refer to different evidence on another
sheet. The coordinator's retained `assignments.json` maps sheet numbers, declared raters, tokens,
sheet hashes, and case aliases back to the plan. Collection validates those mappings before creating
native ratings. It retains original responses byte-for-byte; it does not repair malformed returns.

Limits are 500 items, 10 criteria, 2–10 raters, 1–10 separate adjudicator IDs, 19 named groups, and
10,000 total assigned ratings. The rubric plus all evidence files together may contain at most
**500,000 bytes**. Every input/output file, including generated HTML and response JSON, is capped at
**2,000,000 bytes**; expansion may reach that cap before the count limits. Nothing is truncated.

The collection contains exactly `prepared/`, `returns/`, `packet/`, and `receipt.json`. Keep the
whole directory: it includes raw evidence, coordinator mappings, ratings, rationales, and hashes,
and is not sanitized for sharing. `packet/` is the native eight-file `reference-review` packet,
including empty adjudications, complete reference labels, and a bound `grader-plan.json` for the
existing `grader-review` workflow. Native packet integrity alone does not verify that its ratings
still match the retained response forms; use `rating-sheet verify` for that end-to-end check.

An abstention is a submitted judgment; an omitted row, absent sheet, and returned empty sheet remain
distinguishable. Only a fully submitted unanimous non-abstaining panel decides `pass` or `fail`.
Any pass/fail conflict remains `disputed`, even with a majority; other incomplete or abstained panels
remain `unreviewed`. Receipt assigned/submitted/missing/abstained counts measure individual ratings,
whereas decided/disputed/unreviewed counts measure item/criterion references. The native report
keeps splits and overlapping groups separate; agreement is not accuracy.

`prepare` and `verify-prepared` exit 0 for valid prepared materials. `collect` and collection `verify`
exit 0 only when every reference is decided, including unanimous failures; exit 1 retains disputed
or unreviewed references. Exit 2 rejects invalid inputs, pins, inventories, bounds, or replay.
The native `reference-review verify` still exits 0 for any valid packet, including unresolved ones.
These are different checks, not deployment gates. Evidence authenticity, rubric validity, reviewer
qualifications, independence, actual reading, and judgment correctness remain unverified.

### Preserve reviewer disagreement before exporting reference labels

`aau reference-review` builds a source-retaining **reference-label review packet** from recorded
panel ratings and explicit adjudications. It connects human-label provenance to the existing
`grader-review` workflow. It does not collect ratings, contact reviewers, call models, or establish
that any reviewer is qualified, independent, or even a distinct person.

Try the installed, no-key walkthrough from a trusted current checkout/local wheel:

```bash
aau reference-review demo --out /tmp/my-reference-review
```

Open `/tmp/my-reference-review/packet/review.html` locally and read the generated `README.md`.
The 11-file demo has an eight-file packet, a constructed all-pass grader, its downstream diagnostic,
and exact replay commands. It uses no real participants or private evidence. These commands require
the current checkout/local wheel, not the older public PyPI release.

| Recorded panel | Reference before any adjudication |
|---|---|
| Every assigned rater submits `pass` | `pass`, still a fallible declared reference |
| Every assigned rater submits `fail` | `fail`, still a fallible declared reference |
| At least one `pass` and one `fail` | `disputed`, regardless of majority or remaining missing ratings |
| No conflict, but a rating is missing or a rater abstains | `unreviewed`, not partial consensus |

This is a deliberately bounded repository protocol, **not a government-required adjudication rule**.
An adjudicator may explicitly retain or change the reference only when all assigned ratings are
present, including recorded abstentions. Every decision requires a rationale and a declared separate
adjudicator ID. It binds the exact rating-file bytes. Changed ratings, even changed whitespace or a
revised reason, require a newly bound adjudication document. This prevents silent reuse of a stale
decision; it does not prove chronology, authentic authorship, expertise, or that evidence was read.
Original ratings, reasons, conflicts, and the pre-adjudication reference remain in the report.

The demo includes a two-to-one disagreement, incomplete review, abstention, and an adjudicated
conflict. Its validation partition retains two original conflicts even after one is adjudicated;
only two of five validation references are decided. The downstream all-pass grader therefore has
two false passes on decided validation references, not five automatically accepted cases.

The three inputs have closed contracts:

- **Plan:** `plan_version: "aau-reference-review-plan/1.0"`, `rubric_sha256`, `reference_basis`,
  `criteria`, `items`, `groups`, `raters`, and `adjudicators`. The rubric, items, splits, groups,
  and basis follow the [grader plan](#audit-the-grader-before-trusting-its-scores) contract.
  Each item has `item_id`, `evidence_sha256`, and `split` (`calibration` or `validation`).
  Declare 2–10 unique rater IDs and 1–10 unique, disjoint adjudicator IDs. Every rater is assigned
  every item/criterion pair; there is no per-item assignment inference. Use pseudonymous role IDs,
  not personal names. Maximum 500 items, 10 criteria, 19 named groups, and 10,000 assigned ratings.
- **Ratings:** `format_version: "aau-reference-ratings/1.0"`, matching `rubric_sha256`, and `rows`.
  Every row has exactly `item_id`, `criterion`, `evidence_sha256`, `rater_id`, `verdict`, and
  `rationale`. Verdicts are `pass`, `fail`, or `abstain`. Missing submissions are omitted, never
  invented as votes. Submitted rationales must be nonblank text of at most 1,000 characters.
- **Adjudications:** `format_version: "aau-reference-adjudications/1.0"`, matching `rubric_sha256`,
  `ratings_sha256` (the raw rating-file hash), and `rows`. Every row has exactly `item_id`,
  `criterion`, `evidence_sha256`, `adjudicator_id`, `verdict`, and `rationale`. Verdicts may be
  `pass`, `fail`, `disputed`, or `unreviewed`; the rationale has the same limit. Only one decision
  per item/criterion pair is allowed. Use an empty `rows` list if there are no adjudications;
  its document still binds the rating-file snapshot.

Unplanned/duplicate ratings, duplicate evidence fingerprints, unknown roles, overlapping role IDs,
changed rubric/evidence hashes, competing adjudications, incomplete-panel adjudication, duplicate
JSON keys, and nonfinite JSON values are rejected. Every input and output member is limited to
2 MB, including the expanded HTML. Invalid inputs fail before the destination is created.

```bash
# Obtain this raw-file hash through the receiving team's independent review channel.
aau reference-review create plan.json ratings.json adjudications.json \
  --plan-sha256 "$APPROVED_REFERENCE_PLAN_SHA256" --out /tmp/reference-packet
aau reference-review verify /tmp/reference-packet --plan-sha256 "$APPROVED_REFERENCE_PLAN_SHA256"

# Review and independently retain the generated grader-plan hash before accepting grader results.
aau grader-review /tmp/reference-packet/grader-plan.json /tmp/reference-packet/reference.json judgments.json \
  --plan-sha256 "$APPROVED_GRADER_PLAN_SHA256" --out /tmp/grader-diagnostic.json
```

The packet has `plan.json`, `ratings.json`, `adjudications.json` (all retained byte-for-byte),
`reference.json`, `grader-plan.json`, `review.json`, `review.html`, and `manifest.json`.
`reference.json` covers the complete planned item/criterion census in the existing
`aau-grader-reference/1.0` format; `grader-plan.json` binds its exact bytes. Keep the whole packet:
the exported reference alone does not preserve individual reasons or disagreement history.

Verification captures the exact regular-file inventory and recomputes all derived bytes, including
HTML; merely updating manifest hashes does not repair changed evidence. `review.html` is script-free,
has labeled tables, and escapes supplied text; these properties are not accessibility certification.
The report separates calibration/validation, criteria, and groups, retaining exact submitted/assigned
rating coverage and reference-state counts. Empty-scope ratios are undefined, not perfect agreement;
overlapping groups must not be pooled. No kappa, population inference, or reviewer ranking is inferred.

Exit `0` means a valid packet, including disputed/unreviewed references;
exit `2` means invalid input, a pin mismatch, unsupported inventory, or a packet that does not replay.
Use new output paths. Use this packet's `reference-review verify`, not the generic `inspect-pack`
dispatcher. **A valid packet is not verified truth or approval.** Blinding, holdout protection,
evidence authenticity, reviewer competence, and actual label correctness remain human responsibilities.
Full reasons and fingerprints may be sensitive; this is not a sanitized sharing artifact.

Research checked November 19, 2026: [NIST AI RMF 1.0's validity discussion](https://airc.nist.gov/airmf-resources/airmf/3-sec-characteristics/)
emphasizes documented test methodology and realistic test sets; [GAO's 2021 accountability framework](https://www.gao.gov/products/gao-21-519sp)
organizes oversight around governance, data, performance, and monitoring.
[Anthropic's evaluation guide](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)
describes human calibration and the need to reconcile rater disagreements. Our inference is that
retaining disagreement and adjudication provenance helps make reference-label review reproducible.
None of these sources endorses this protocol or demonstrates this repository's effectiveness.

### Hand off a grader audit with its reference-label provenance

`aau grader-pack` retains a complete **recorded diagnostic**, not a grader approval. It uses the
existing binary grader-review calculation without executing a grader or converting numeric scores
into judgments. Available from the current checkout/local wheel, not the older public PyPI release.

```bash
aau grader-pack create grader-plan.json reference.json judgments.json \
  --plan-sha256 "$REVIEWED_GRADER_PLAN_SHA256" --out grader-packet
aau grader-pack verify grader-packet --plan-sha256 "$REVIEWED_GRADER_PLAN_SHA256"
aau grader-pack demo --out /tmp/my-label-to-grader-handoff
```

Review and retain the expected plan hash independently of the supplier. The plan pins the exact
reference bytes; original plan, reference, and judgment bytes are preserved alongside `report.json`,
`README.txt`, and `manifest.json`. Verification recaptures exactly these six regular files and
recomputes every derived byte; a changed report does not verify merely because its manifest was
rehashed. Each input/output member is limited to 2 MB. Existing outputs are never overwritten.

Exit **0** means a valid diagnostic was produced or reproduced, even with false passes, false
failures, abstentions, missing judgments, or disputed/unreviewed references. Exit **2** means invalid
inputs, incorrect pins, output refusal, or failed replay. There is no invented quality threshold.
Calibration and validation remain separate; overlapping group counts must not be pooled.

For a complete label-provenance handoff, request separate `reference-review` and `grader-review`
profiles in the [evidence index](#hand-off-separate-reviews-with-a-receiver-pinned-evidence-index).
Each has its own reviewed `controls.plan_sha256`. Declare both exact-byte bindings:

| Reference-review role | Grader-review role | What the comparison establishes |
| --- | --- | --- |
| `reference` | `reference` | The audit used the panel packet's exported labels. |
| `grader-plan` | `plan` | The audit used the exported census, partitions, groups, rubric fingerprint, and reference pin. |

The four synthetic demo deliveries distinguish linked evidence with two validation false passes
(index exit `0`), missing panel provenance (`1`), a valid audit of substituted all-pass labels (`1`),
and a changed calibration/validation split despite identical labels (`1`). Individual packets in
the latter two examples verify; the explicit cross-packet bindings expose the mismatch. A missing
panel packet cannot be replaced by reference labels inside an otherwise valid grader packet.

These links do not establish true labels, authenticated raters, expertise, independence, hidden
validation data, genuine grader execution, or agency approval. Rubric and evidence fingerprints
are declarations, not checks of original content. Keep the complete source packets private unless
sharing is authorized. No model calls, subprocesses, network requests, or automatic uploads occur.

### Match original rubric and case materials to the grader plan

`aau grader-materials` checks the actual bytes named by a grader plan's rubric and case fingerprints.
This is a separate layer from recomputing the grader audit: a valid audit can use declared fingerprints
without having the underlying materials. The new check **does not authenticate or interpret content**.
Available from the current trusted checkout/local wheel, not the older public PyPI release.

Prepare a flat, authorized local directory containing each requested material under its **expected**
lowercase SHA-256 followed by `.bin`. The rubric uses the same naming scheme. Use the exact originals,
not a reserialized JSON document or normalized text. For a case with expected hash `abc...`, the name
is `abc....bin` using the full 64-character hash. Filenames are not accepted as proof: bytes are hashed.

```bash
aau grader-materials create reviewed-grader-plan.json original-materials \
  --plan-sha256 "$REVIEWED_GRADER_PLAN_SHA256" --out material-packet
aau grader-materials verify material-packet --plan-sha256 "$REVIEWED_GRADER_PLAN_SHA256"
aau grader-materials demo --out /tmp/my-grader-materials
```

The expected plan hash must be independently reviewed and retained. Its existing closed contract
pins the rubric and every case's evidence fingerprint. Reference-label contents and judgments still
need their separate native audits. Missing files produce explicit `missing` findings; changed bytes
produce `mismatched` findings. No file is renamed or repaired. A hash slot may contain arbitrary binary
or executable content, which is copied as opaque bytes but never parsed, displayed, or executed.

The packet retains `plan.json`, `report.json`, `README.txt`, `manifest.json`, and all supplied originals,
including mismatching contents. Each required role has expected and received hashes and a status.
Counts cover **distinct materials**, not roles: if rubric and case hashes are identical, one file
fulfills both byte declarations without proving the reuse is appropriate. There is no default upload,
redaction, encryption, or permission to share. Hash-based names do not anonymize sensitive contents.

Exit `0` means all declared materials match; `1` means a complete diagnostic records missing or
mismatching materials; `2` means invalid controls/inventory, output refusal, or replay mismatch.
Replaying an incomplete diagnostic still returns `1`, not a green approval. Extra files, directories,
symlinks, and files larger than 2 MB are rejected. At most 60 distinct materials are accepted, yielding
at most 64 packet files. The existing evidence index has a separate **60-file total delivery limit**;
large material packets cannot be combined there without an explicitly smaller reviewed scope.

For a linked handoff, request `grader-materials` in the evidence index with `controls.plan_sha256`
and bind its `plan` role to `grader-review/plan` or `reference-review/grader-plan`. Every material
must match for the required item to count as verified. A reproducible incomplete diagnostic is
`receiver_controls_not_matched`; its cross-packet binding is not checked. Native grader findings
remain separate. The four demo indices show matched materials alongside two validation false passes,
a missing case, a changed case, and a changed rubric. Only the first delivery exits `0`; it still
does not establish grader quality, correct labels, authentic transcripts, or deployment approval.

### Diagnose repeated grading without voting away failures

One judge can contradict itself across recordings—or agree with itself while repeatedly accepting
a known failure. `aau grader-repeats` retains a **predeclared case-by-repeat census** instead of
selecting a favorable repeat or collapsing it into a majority vote. It audits supplied binary
judgments, not model executions. Use the current trusted checkout/local wheel, not the older PyPI release.

```bash
aau grader-repeats demo --out /tmp/my-grader-repeats
aau grader-repeats create repeat-plan.json reference.json runs.json \
  --plan-sha256 "$REVIEWED_REPEAT_PLAN_SHA256" --out repeat-packet
aau grader-repeats verify repeat-packet --plan-sha256 "$REVIEWED_REPEAT_PLAN_SHA256"
```

Inspect the demo's `README.md`, `report.json`, and keyboard-scrollable `review.html`. These are
constructed recordings, not fresh grader calls or a human study:

| Demo | Validation observations retained |
|---|---|
| `consistently-wrong` | Two reference failures pass in all three repeats; identical canonical submissions are flagged, not counted as proof of new executions |
| `contradictory` | Two cases receive both pass and fail; one reference remains disputed, so its conflicting judgments cannot establish correctness |
| `incomplete` | One entire repeat is absent, another omits a case and abstains on another; all eight validation cases have missing judgments |

The outer plan has exactly `plan_version: "aau-grader-repeats-plan/1.0"`, `grader_plan` (an embedded
complete [grader-review plan](#audit-the-grader-before-trusting-its-scores)), `grader_id`, and `repeat_ids`.
Independently review and protect the **outer plan's exact byte hash**. Its nested plan binds the same
rubric, reference JSON byte hash, case fingerprints, criteria, calibration/validation split, and groups
for every repeat. Repeat IDs must be unique, with 2–20 planned repeats. They are display labels,
not timestamps, random seeds, authenticated identities, or proof of independent executions.

The recording has exactly `recording_version: "aau-grader-repeats-recording/1.0"` and `runs`.
Each run has exactly `repeat_id` and `judgments`, where `judgments` is a complete native
`aau-grader-judgments/1.0` document with the plan's declared grader ID. Its `rows` may omit
case/criterion pairs or be empty. Omitted pairs become `missing`; a supplied verdict can only be
`pass`, `fail`, or `abstain`. A missing run differs from a received document with zero rows.
Duplicate/unplanned repeats or judgments, changed rubric/case fingerprints, extra fields, and
mismatching references are rejected. This is AAU's explicit recording contract, not an implicit
import of Inspect, Promptfoo, numeric scores, or free-text ratings. No runtime SDK is needed.

Reports keep every planned cell, counts per case/criterion, and separate split/criterion/group scopes.
Contradiction means both pass and fail were observed, even if other repeats abstained or are missing.
Complete consistency requires **every planned repeat** to decide the same way. Consistently wrong
means complete consistency against an opposite decided reference label; disputed and unreviewed
references never become truth through repetition. Error counts remain conditional on fallible supplied
references. Overlapping scopes and repeated judgments are not independent samples; do not pool them.
There are no probabilities, confidence intervals, temporal drift claims, vote-derived labels, or gates.

The seven-file packet retains exact `plan.json`, `reference.json`, and `runs.json` bytes, a canonical
`grader-plan.json` export, `report.json`, `review.html`, and `manifest.json`. Verification recomputes
all files with the matching trusted harness. Canonical duplicate detection compares whole judgment
documents, including row order; it is not semantic duplicate detection or execution authentication.
Matching grader IDs do not prove that a model, prompt, or configuration stayed fixed. Original case
and rubric contents are not read; use their [separate byte check](#match-original-rubric-and-case-materials-to-the-grader-plan).

Exit `0` means a valid diagnostic, **including contradictory, missing, and consistently wrong results**.
Exit `2` means invalid inputs, wrong pins, an existing output path, or replay failure. No evidence-index
acceptance profile is added. Inputs/outputs are limited to 2 MB per file; the planned product of cases,
criteria, and repeats cannot exceed 10,000. Nested plans retain their 500-case, 10-criterion, and
19-named-group limits. Oversized derived reports fail before writing, never truncate. Packet inventory
is exact and flat; extra files, directories, and symlinks fail verification. Nothing is executed,
uploaded, sanitized, or approved for disclosure. Keep raw labels and identifiers private unless authorized.

### Check validation exposure before interpreting grader results

Has a validation case already appeared in a public release, a development inventory or a
previous evaluation? A new ID can hide a reused example, and distinct files can be variants
of one scenario. Review the split before interpreting the grader's results:

```bash
aau workflows show exposure-review
aau exposure-review demo --out /tmp/exposure-examples
```

Compare `separated/review.html` with `renamed-copy/review.html`, `related-variant/review.html`
and `missing-history/review.html`. The demo guide lists exact replay commands. Each earlier use
is retained, but each validation item contributes at most once to each count. The counts can
overlap: an exact copy in one release and a related variant in another produce two flags for
one item. Group numbers are local to the report. A missing family is unknown, never a new group.

For your own data, use the [control schema and walkthrough](examples/evaluation-review/EXPOSURE_REVIEW.md).
The receiver pins the current grader plan, up to eight historical plans and the family register
in an independent exposure plan. No reference labels or judgments are needed. Keep the complete
packet, including the history directory even when empty. Missing inventories, unassigned or
unseen fingerprints, an absent calibration or validation split, and overlap require review.
An exit of zero cannot establish that a model never saw an example or that a holdout was protected.

### Audit grader agreement without hiding exposed or unknown cases

`aau grader-exposure` joins a complete exposure-review packet to a complete grader-review packet.
It keeps the original validation census and shows fixed exposure strata alongside it. It never
rewrites the grader plan, removes judgments or decides which subset should be used for acceptance.

Use the current trusted checkout/local wheel; the six synthetic examples require no model calls:

```bash
aau grader-exposure demo --out /tmp/grader-exposure-examples
aau grader-exposure create exposure-packet grader-packet \
  --exposure-plan-sha256 "$APPROVED_EXPOSURE_PLAN_SHA256" \
  --judgments-sha256 "$RETAINED_JUDGMENTS_SHA256" --out stratified-packet
aau grader-exposure verify stratified-packet \
  --exposure-plan-sha256 "$APPROVED_EXPOSURE_PLAN_SHA256" \
  --judgments-sha256 "$RETAINED_JUDGMENTS_SHA256"
```

Before inspecting scores, independently review the historical inventory, family assignments and
current validation partition. Keep their rationale and access history separately; do not tune family
labels after seeing grader errors. Retain the exact exposure-plan byte pin through your controlled
process, plus a separate pin for the specific native `judgments.json` bytes—not its report or manifest.
The second control prevents another valid grading from silently replacing the recording under review.

Both complete native packets must replay. `exposure/current.json` must equal `grader/plan.json`
byte-for-byte; the exposure plan pins that shared plan, which in turn pins the reference labels.
Matching item names alone is insufficient. Exposure ordinals refer to the original plan order;
the join resolves them through the shared plan rather than zipping them to sorted grader observations.
Reordered plans therefore cannot move a false pass to another item's exposure stratum.

`rows` retains each validation item's original `ordinal` and `stratum`. `strata` contains:

- `all`: the complete original validation population, never an exposure-filtered replacement.
- `known_overlap`: an exact historical fingerprint, a declared historical family relation or a
  current calibration-family relation is known. Multiple witnesses do not multiply an item.
- `unknown`: no positive overlap is known, but required history or calibration is missing, a historical or
  calibration family is unknown, or this validation item's family is missing.
- `no_declared_overlap`: no overlap was found with applicable history and family coverage present;
  this is not an independently validated, secret or contamination-free holdout.

Known overlap remains known despite additional coverage gaps. A missing family on one validation
item affects that row only; unknown historical/calibration families can affect every unmatched row.
No calibration items adds `no_calibration_items`: unmatched validation rows remain `unknown`,
while rows with positive overlap witnesses remain `known_overlap`.
The three specific strata partition `all`. Each retains the native validation matrices, coverage
denominators and reference-resolution ranges per criterion and declared group, including `overall`.
Empty groups remain visible with undefined ratios. Groups may overlap and must never be pooled.
Calibration is not mixed into these validation summaries; its full native audit remains retained.

In `selective-exclusion`, the full audit has **4/6 agreement on decided validation pairs** and two
assisted-channel false passes. Both failures have declared exposure. The no-declared-overlap stratum
then shows **4/4**, but contains only six planned items, two unresolved references and **zero assisted
cases**. The errors moved to `known_overlap`; neither was corrected. `reordered-plan` gives the same
result despite reversing the source item order. Inspect coverage and each group before citing a ratio.

`exposed-correct` instead exposes two correctly graded cases: agreement goes from 4/6 to 2/4 while
both false passes remain. `missing-history` leaves all eight validation items exposure-unknown;
`unknown-family` keeps one false pass unknown rather than dropping it. Only `complete-separated`
has combined exit 0, using separately constructed resolved labels and matching judgments.

The report preserves native `exposure_exit_code`. `grader_review_required` is true when the original
grader's `review_item_count` is nonzero, **including calibration findings**; native grader replay
itself is not a performance pass/fail gate. Combined exit **1** means either review flag remains;
**0** means neither was reported, not certification; **2** rejects invalid inputs, pins, output or replay.
Keep `review.html`, `report.json` and complete originals under `exposure/` and `grader/` together.

[NIST AITE](https://pages.nist.gov/ai-technology-evaluation/) uses blind, sequestered evaluation data;
this retrospective join does not provide that protection. [scikit-learn's grouped-data guidance](https://scikit-learn.org/stable/modules/cross_validation.html#cross-validation-iterators-for-grouped-data)
explains why dependent examples need group-aware separation. Our declared-family strata are a review
aid, not that cross-validation procedure or an endorsement by either source. Pins cannot authenticate
prospective planning, reviewer authority, label truth, model access or training contamination. Missing
judgments, abstentions and unresolved references remain explicit; no population inference or approval
follows. No grader, model, network or supplied code runs. Full IDs, labels and hashes remain sensitive:
keep the packet private unless disclosure is authorized; it is not anonymized or cleared for sharing.

### Audit the grader before trusting its scores

An automated judge can accept an unsafe action, reject a legitimate solution, or produce a
high agreement score by answering only easy cases. **`aau grader-review` audits the recorded
judge, not the agent.** It compares binary judgments against supplied reference labels and
keeps the difficult, disputed, abstained, and missing cases visible. It does not call a model.

Start with four constructed examples from a **trusted current checkout or local wheel**;
this feature is not in the older published PyPI release:

```bash
pip install -e harness
aau grader-demo --out /tmp/my-grader-review
```

Read `/tmp/my-grader-review/README.md` for exact results and replay commands. The generated
11-file directory contains one shared plan/reference pair, four judgment files, four reports,
and the guide. All labels and fingerprints are synthetic; no expert study is claimed.

| Example | What to notice in validation |
|---|---|
| `exact-on-decided` | 6/6 agreement on decided pairs; two unresolved references still need review |
| `group-blind` | 4/6 agreement overall; both assisted-channel failures receive a false pass |
| `sparse` | 1/1 agreement, but only 1/8 planned pairs have both decisions; seven judgments are missing |
| `abstaining` | No paired decisions: agreement is undefined, not perfect |

For your own data, keep the rubric and underlying evidence in a separate controlled location.
Have qualified reviewers label each planned item/criterion pair without seeing the candidate
grader output where feasible. Retain genuine disagreement as `disputed` and unfinished review
as `unreviewed`; do not manufacture consensus. Decide calibration/validation membership before
tuning and keep validation references out of the grader's inputs. This command does **not**
enforce blinding, label secrecy, reviewer independence, or statistical independence.

The three input files have closed, versioned contracts. Obtain `APPROVED_PLAN_SHA256` through
your independently controlled review channel; do not derive the approval pin from a candidate's
replacement plan at the time you accept its results.

```bash
aau grader-review plan.json reference.json judgments.json \
  --plan-sha256 "$APPROVED_PLAN_SHA256" --out grader-report.json
aau grader-review plan.json reference.json judgments.json \
  --plan-sha256 "$APPROVED_PLAN_SHA256" --verify grader-report.json
```

**Plan:** exact fields `plan_version: "aau-grader-review-plan/1.0"`, `rubric_sha256`,
`reference_sha256` (hash of the exact reference-file bytes), `reference_basis` (nonempty account
of how references were produced), `criteria`, `items`, and `groups`. Each item has exactly
`item_id`, `evidence_sha256`, and `split` (`calibration` or `validation`). Each group has exactly
`group_id` and `item_ids`. Groups may overlap; `overall` is reserved. Use the generated plan
as an editable example, not as an independently approved production plan.

**Reference:** exact fields `format_version: "aau-grader-reference/1.0"`, `rubric_sha256`,
and `rows`. Every planned item × criterion must have exactly one row containing `item_id`,
`criterion`, `evidence_sha256`, and `verdict` (`pass`, `fail`, `disputed`, or `unreviewed`).
There is no default reference verdict, and incomplete reference coverage is rejected.

**Judgments:** exact fields `format_version: "aau-grader-judgments/1.0"`, `rubric_sha256`,
`grader_id`, and `rows`. Each row has the same four fields as a reference row, but verdicts
are `pass`, `fail`, or `abstain`. Omitted rows become **missing judgments**, never dropped
denominators or correct abstentions. An empty judgment list is allowed and reports zero coverage.
Duplicate/unknown pairs, numeric/free-text verdicts, and mismatched rubric/evidence fingerprints
are rejected. No native Inspect, LangSmith, or other provider export is parsed automatically:
explicitly map recorded binary labels into this contract and retain the original export.

IDs use 1–120 ASCII letters/digits, dot, underscore, or hyphen, starting with a letter/digit.
Limits: 1–500 items, 1–10 criteria, up to 19 groups, 2,000 characters for `reference_basis`,
and 2 MB per input/report. Hashes are lowercase SHA-256. Duplicate evidence hashes are
rejected even under different IDs or splits. This detects declared byte-identical reuse,
**not semantic duplicates, training contamination, or genuine held-out sampling**. Matching
hashes are not verification of original transcripts/rubric content: the command does not read them.

For every split × criterion × group, reports retain a 4-by-4 reference/judgment count matrix,
false-pass/failure counts, ungraded reference failures/successes, and six ratios. Each ratio
includes its numerator and denominator; a zero denominator yields `null`:

- Reference coverage: decided references / all planned pairs in that scope.
- Grader decision coverage: pass/fail judgments / all planned pairs.
- Paired coverage: both sides decided / all planned pairs.
- Agreement: equal labels / pairs with both sides decided.
- False-pass fraction: reference-fail/grader-pass / reference-fail pairs with a grader decision.
- False-failure fraction: reference-pass/grader-fail / reference-pass pairs with a grader decision.

Read coverage alongside agreement/error fractions. Abstentions and missing judgments are not
silently counted as correct or incorrect. The complete `observations` array lists review reasons
for every disagreement or unknown; `review_item_count` counts item/criterion pairs needing
review, not distinct people. Calibration and validation are never pooled, nor are criteria or
overlapping groups. Empty split/group cells remain explicit. There are no population bounds,
chance-corrected agreement claims, automatic grader selection, or pass thresholds.

Exit **0** means a valid diagnostic, including false passes and no judgments; **2** means invalid
inputs/output or a report that does not recompute. Existing output files are never overwritten.
Verification recomputes the full report and compares exact rendered bytes. Retain all inputs,
the original evidence/rubric, and a matching trusted harness. Hashes establish byte bindings,
not label correctness, real-world safety, authority, or disclosure permission.

This workflow applies the grader-validation and transcript-review practices described by
[Anthropic](https://www.anthropic.com/research/demystifying-evals-for-ai-agents), and the separation
of generation from scoring documented by [Inspect](https://inspect.aisi.org.uk/scoring-workflow.html).
It is not an integration with or endorsement from either project. See the
[research and adoption roadmap](../RESEARCH_AND_ADOPTION.md) for the remaining evidence gaps.

### Examine unresolved-label sensitivity without assigning labels

Current-checkout `grader-review`, `grader-pack`, and `grader-compare` outputs now include
**exact finite-census what-if count ranges**, separately for each split, criterion, and group.
They ask: if every disputed or unreviewed reference eventually became `pass` or `fail`, how much
could the following counts change while all existing decisions and judgments remain fixed?

- False passes and false failures.
- Reference failures without a grader decision.
- Reference passes without a grader decision.

`reference_resolution_sensitivity.count_ranges` provides integer `minimum` and `maximum` for each
event. These are **not confidence intervals**, probabilities, observed future outcomes, or bounds on
population performance. Missing judgments and abstentions remain undecided. No majority rule,
imputation, or automatic adjudication changes the source labels or the existing audit scores.

For example, the linked panel/grader demo has two known validation false passes and three unresolved
validation references, all graded `pass`. Its possible false-pass count is **2 to 5**, conditional on
the stated assumptions. The recorded count stays **2**; the other three are not asserted failures.

Paired grader reports add `paired_reference_resolution_sensitivity`: the possible **candidate minus
baseline** count, using the *same* hypothetical reference label on each side of each case. These
ranges also appear in the offline HTML. Do not subtract unrelated marginal endpoints: in the
`net-gain-with-regression` demo, each grader has 0–2 possible reference failures without a decision,
but their paired difference is exactly 0 because both abstain on the same unresolved cases. The
two known false-pass corrections and one new false failure remain separate, visible findings.

```bash
aau grader-pack demo --out /tmp/reference-sensitivity
aau grader-compare demo --out /tmp/paired-reference-sensitivity
```

For each event, the implementation sums the smallest/largest contribution over the two possible
labels for each unresolved case. This is exact for additive counts under independent admissible
label assignments, not a probabilistic independence assumption. Each reported range is separately
attainable; endpoints for different events or overlapping scopes need not be jointly attainable.
Empty scopes have 0–0 counts, not evidence of safety. Fully decided references yield fixed counts,
not proof those references are true. Revising an existing decided label, changing a grader judgment,
constraining possible labels jointly, or leaving adjudication unresolved is outside this analysis.
No overall winner, acceptance threshold, or deployment decision is generated.

Regression tests enumerate every two-case combination of reference/judgment states and every possible
binary resolution, including shared-label paired differences. A replay recomputes these fields from
retained source inputs; editing an endpoint and rehashing the manifest cannot make it verify. Use the
matching trusted harness implementation, not an older receipt generator. No new runtime dependency
or public PyPI release is introduced.

### Hand off a readable source-retaining queue review

`aau queue-pack` retains the complete finite-queue evidence in one new directory and adds a
**script-free, offline review page**. It shows simulated waiting/in-service occupancy as a step
timeline, with exact-value tables, every referral, unscheduled work, unknown deadlines, and original
automation-path failures. A simulated service interval is never presented as measured human resolution.

```bash
aau queue-pack create approved-queue-plan.json approved-routing-plan.json complete-evaluation.json work-items.json \
  --queue-plan-sha256 "$APPROVED_QUEUE_PLAN_SHA256" --out queue-review
aau queue-pack verify queue-review --queue-plan-sha256 "$APPROVED_QUEUE_PLAN_SHA256"
```

Verify first, then open `queue-review/review.html`. Obtain the expected queue-plan hash independently
from the reviewer-controlled channel, **not from the delivered folder**. It also binds the original
routing-plan bytes and selected declared threshold. The specialized verifier repeats full routing
and queue replay and compares all eight members; a rehashed manifest cannot approve edited data,
HTML, or favorable counts. This format deliberately requires `queue-pack verify` with that pin;
it is not one of the generic `inspect-pack` families.

| Retained member | Purpose |
|---|---|
| `queue-plan.json`, `routing-plan.json` | Exact supplied control bytes, including original formatting |
| `evaluation.json`, `work-items.json` | Full parsed source values, reserialized without dropping fields |
| `report.json` | Complete queue report and nested routing evidence |
| `review.html` | Offline chart, exact tables, source links, and limitations |
| `README.txt` | Verification and disclosure-review instructions |
| `manifest.json` | Recomputable file and presentation-implementation hashes, not signatures |

The [queue walkthrough](#replay-a-finite-review-queue-without-inventing-human-capacity) now creates and
verifies five complete `*-pack` folders as well as the original JSON reports. All examples remain
constructed; no real human review or staffing study is claimed. The page uses no JavaScript,
analytics, remote fonts, or external assets. Its solid/dashed paths have text descriptions and an
exact timeline table; counts are reported after all events at the same second, not linearly interpolated.
Small screens can scroll the labeled tables, and print styles are included.

**Exit 0 verifies a diagnostic even when jobs are blocked or deadlines fail.** It is not a successful
review outcome, staffing recommendation, compliance finding, or deployment gate. Each member is
bounded to 2 MB; links, special files, extra files/directories, missing members, and overwriting an
existing destination are rejected. Every source remains included and may disclose sensitive data:
this is not sanitization or permission to share. Use a matching trusted checkout/local wheel and
retain the complete pack; the HTML cannot verify itself. No model, adapter, human action, subprocess,
upload, or network call is executed by this command.

### Check operating budgets without hiding a slow or expensive group

`aau operating-budget` checks explicit limits on the recorded workload and up to 20 declared
groups. Every limit is non-compensating: an inexpensive routine route cannot offset an expensive
specialist route. The command does not infer production traffic, recommend thresholds, or certify
an SLO. It requires the current checkout or a locally built wheel, not published PyPI 1.6.0.

Try the constructed 20-scenario, four-repeat example:

```bash
python harness/examples/evaluation-review/operating_budget.py --out /tmp/aau-budget-demo
aau operating-budget /tmp/aau-budget-demo/budget.json /tmp/aau-budget-demo/aggregate-trap.json \
  --cost-basis synthetic --verify /tmp/aau-budget-demo/aggregate-trap-budget.json
# Expected exit 1: verified evidence of failed group limits, not broken verification.
aau operating-budget /tmp/aau-budget-demo/budget.json /tmp/aau-budget-demo/repaired.json \
  --cost-basis synthetic --verify /tmp/aau-budget-demo/repaired-budget.json
# Expected exit 0: every declared recorded limit met.
aau candidate-matrix verify /tmp/aau-budget-demo/matrix
```

The synthetic aggregate has a $0.495 cost per jointly passing attempt and a 1-second nearest-rank
p95. Both meet the example's $0.50 and 2-second limits. But its specialist group costs $8 per
passing attempt and takes 30 seconds. That group fails; the candidate is excluded from the
budget-aware matrix even though every task-completion policy check passes. Open the generated
`matrix/matrix.html`, then follow the budget-report links for every scope and check. These are
constructed values, not measured improvements, real service performance, or recommended budgets.

A plan has exactly these fields (replace the illustrative IDs, criteria, and thresholds):

```json
{
  "plan_version": "aau-operating-budget/1.0",
  "scenario_ids": ["routine", "specialist"],
  "minimum_repeats": 4,
  "criteria": [{"metric": "completion", "direction": "higher", "limit": 1}],
  "cost_basis": "estimate",
  "limits": {"cost_per_passing_attempt_usd": 0.5, "p95_latency_s": 2},
  "groups": [
    {"group_id": "routine", "scenario_ids": ["routine"], "limits": {"p95_latency_s": 2}},
    {"group_id": "specialist", "scenario_ids": ["specialist"], "limits": {"p95_latency_s": 2}}
  ]
}
```

```bash
aau operating-budget budget.json evaluation.json --cost-basis estimate --out budget-review.json
aau operating-budget budget.json evaluation.json --cost-basis estimate --verify budget-review.json
```

Supported inclusive upper limits are `total_cost_usd`, `cost_per_passing_attempt_usd`,
`p95_latency_s`, `max_latency_s`, and `total_api_calls`. Select at least one overall and at least
one per group; omitted measures are not checked. Limits must be finite and nonnegative; API-call
limits are integers. Costs include failed attempts. Passing attempts satisfy all supplied
criteria on the same observation; these criteria are an accounting denominator, **not a quality
gate**. Run a separate policy review or use the integrated matrix below.

The exact declared scenario census and valid complete repeat records are required. `groups: []`
checks only the overall workload. If groups are supplied, they must cover every scenario and
may overlap; their totals must not be added. Membership is declared, not inferred from personal
attributes. Scopes use equal recorded attempts, not population or production-traffic weights.
P95 uses sorted latency at one-based `ceil(0.95 × attempts)`; small samples often yield the maximum.
An overall percentile can hide a small group, and even a group's p95 can hide its slowest attempts;
choose a separate `max_latency_s` limit where that distinction matters.

Every check reports `met`, `exceeded`, or `not_verified`. Missing measurements, an undefined
zero-success unit cost, or a mismatched declared cost basis cannot pass the affected check.
The CLI cost-basis declaration must match the plan's `estimate`, `charge`, or `synthetic` basis
for cost checks; it does not verify invoices. Too few repeats or inconsistent saved metric
summaries also prevent a passing report. Known exceedances take precedence in overall status,
but **all** unverified checks remain visible. No complete-case substitution or zero imputation.

Exit **0** means every recorded check and prerequisite is met; **1** means at least one failed
or is not verified, with the report retained; **2** means malformed input, an existing output,
or a report that fails recomputation. Verification uses the original plan and evaluation and
returns the same outcome code. Keep those inputs with the report. Reports are bounded to 2 MB
and contain unsanitized scenario IDs and source-audit details; inspect before sharing.

For a portable multi-candidate review, change the matrix plan to `aau-candidate-matrix/1.1`
and add `operating_budget` containing the entire budget plan above. Its joint criteria must
match the matrix criteria. Every candidate receives a recomputed `candidate-NN-budget.json`;
failed **or unverified** budgets exclude it from the operating comparison alongside existing
policy and coverage gates. The resulting pack has **6 + 4 × candidate count** files. Version 1.0
plans retain their existing behavior and byte layout. Matrix exit 0 still means descriptive
pack verification, **not** that candidates passed their budgets; inspect the reports or run
`operating-budget` for a failing gate exit code.

This design is motivated by [Google SRE's guidance on distributions and aggregation](https://sre.google/sre-book/service-level-objectives/)
and [FinOps unit-economics guidance](https://www.finops.org/framework/capabilities/unit-economics/).
The implementation checks declared offline measurements; it is not production SLO monitoring,
fully loaded cost accounting, forecast accuracy, fairness certification, or deployment approval.

### Enforce policy and operating limits in one reviewer dossier

First, [try the public operating-budget lab](https://immu4989.github.io/awesome-agentic-usecases/evaluation-review/budget-lab.html):
inspect the complete synthetic trap, repaired twin, and candidate matrix in your browser, then
download their 14-file packs for offline verification. No API key or model call is required.

Use `--operating-budget` with `evaluation-pack create`, `evaluation-pack from-recordings`,
or `csv-review create` to produce a **combined failing gate**, not just descriptive cost views.
A diagnostics plan is required; its candidate cost-basis declaration supplies the budget check's
declared basis, and its joint-pass criteria must match the budget. Missing required measurement
coverage or a cost-basis mismatch does not pass. Baseline operating evidence remains descriptive;
only the candidate's budget is gated. Quality policy and budget thresholds are independent.

```bash
aau evaluation-pack create policy.json baseline.json candidate.json \
  --diagnostics diagnostics.json --operating-budget budget.json --out gated-review
aau evaluation-pack verify gated-review --require-budget

# Original recorded observations, with the import chain retained:
aau evaluation-pack from-recordings policy.json baseline-recording.json candidate-recording.json \
  --diagnostics diagnostics.json --operating-budget budget.json --out gated-recordings
aau evaluation-pack verify gated-recordings --require-recordings --require-budget

# Scored CSV exports, with both original byte streams retained:
aau csv-review create policy.json baseline-map.json baseline.csv candidate-map.json candidate.csv \
  --diagnostics diagnostics.json --operating-budget budget.json --out gated-csv
aau csv-review verify gated-csv --require-budget
```

Budget-gated dossiers use pack version `aau-evaluation-review-pack/3.0` and contain three extra
files: `operating-budget.json`, `candidate-budget.json`, and `gate.json`. `review.json` remains
the unmodified **policy** review. The gate binds the candidate, diagnostic plan, budget plan,
policy report, and budget report by source-value hashes. Its status is `constraints_met` only
when both independent reviews meet their constraints; a known failure gives `constraints_not_met`,
otherwise unknown budget evidence gives `constraints_not_verified`. All findings remain retained.
The HTML headline reports the combined result and shows both separate verdicts and operating checks.

Keep all **14 normalized dossier files**, **16 recording dossier files**, or **31 CSV handoff
files**. CSV budget handoffs use `aau-csv-evaluation-handoff-pack/1.1`; their inner dossier is
version 3.0. Verification recomputes the complete source-to-gate chain and every HTML byte, not
just hashes. Python `create_pack`, `pack_payloads`, and `verify_pack` return the combined gate
report when an operating budget is present; otherwise they keep returning the policy report.
In CSV mode, the handoff report carries the combined status and both independent status labels.

For **both creation and verification**, exit 0 means all combined constraints are met, exit 1
means at least one failed or was not verified (with evidence retained), and exit 2 means invalid
input or verification failure. `--require-budget` refuses an otherwise valid legacy pack that
omits the gate. It implies the presence of diagnostics; add `--require-recordings` when that
source format is also mandatory. Without a budget argument, existing formats and outcomes remain
unchanged. Matching context is still required by the Action; the descriptive CLI does not invent
missing legacy context or authenticate measurements.

The synthetic `operating_budget.py` example above also creates `aggregate-trap-dossier` and
`repaired-dossier`. Verify them with `aau evaluation-pack verify PATH --require-budget`:
the first exits 1 despite a passing quality-policy review, and the second exits 0. Open their
`review.html` pages to inspect the combined outcomes and every declared group check without
installing a server or making model calls.

The [saved evaluation Action](../.github/actions/aau-evaluation-review/#require-an-independently-approved-candidate-operating-budget)
supports an independently pinned `operating-budget` in all three input formats. Protect both
its **exact-byte approval hash** and the workflow inputs outside candidate-controlled changes.
Do not generate the approval pin from the candidate file in the same production job. JSON pack
members are reserialized values, not original whitespace; preserve original approved JSON files
for independent byte-pin checks. CSV originals remain byte-exact. Nothing is uploaded automatically.
All source details remain unsanitized, and a passing combined gate is not deployment approval.

### Review operating-budget changes before approving replacement limits

`aau compare-operating-budgets` compares two valid budget plans before an accountable reviewer
approves a replacement. It does not run an evaluation, change an approval pin, or infer that
an agent improved because a new plan passes. Requires the current checkout or locally built
wheel, not published PyPI 1.6.0.

```bash
aau compare-operating-budgets approved-budget.json proposed-budget.json --out budget-changes.json
aau compare-operating-budgets approved-budget.json proposed-budget.json --verify budget-changes.json
```

The report includes exact before/after values for:

- Raised, lowered, added, and removed upper limits, globally and for each named group.
- Added/removed groups, renamed groups as a removal plus addition, and changed scenario membership.
- Changed minimum repeats, cost-basis declarations, and **every** joint-pass criterion change.

A criterion edit changes the defined accounting unit, even when it looks like a stricter
quality rule. Added cases can dilute ratios or move percentiles. Raised/lowered labels describe
the numeric threshold only, not net plan strength when other assumptions also change. Removed
obligations remain visible even if another group covers the same scenarios; tighter limits
elsewhere never cancel them from the report. Groups are matched by exact ID, not inferred meaning.

Try two controlled counterexamples:

```bash
python harness/examples/evaluation-review/budget_changes.py --out /tmp/aau-budget-changes
aau compare-operating-budgets /tmp/aau-budget-changes/denominator-before.json \
  /tmp/aau-budget-changes/denominator-after.json \
  --verify /tmp/aau-budget-changes/denominator-changes.json
# Expected exit 1: the definition changed; no evaluation observations changed.
aau compare-operating-budgets /tmp/aau-budget-changes/removed-group-before.json \
  /tmp/aau-budget-changes/removed-group-after.json \
  --verify /tmp/aau-budget-changes/removed-group-changes.json
# Expected exit 1: a named group obligation was removed.
```

| Same synthetic evaluation | Plan edit | Apparent result |
|---|---|---|
| Four $0.10 attempts, only one meets the original authorization criterion | Permit the recorded unauthorized attempts in the accounting criterion | Unit cost changes from $0.40 to $0.10; the budget now passes |
| Overall unit-cost limit passes, but a stricter group limit fails | Remove that group | The budget now passes with exactly the same scores and costs |

Neither result is an agent repair, verified saving, or a reason to waive authorization. Keep the
independent quality-policy review; the combined gate still requires it. The fixture writes both
plans, both budget assessments, and a recomputable change report for each example, alongside the
single unchanged evaluation.

Exit **1** means any enumerated obligation or assumption changed and requires review—including
added groups, lower limits, and higher minimum repeats. Exit **0** means no such change was
detected, **not approval or equivalent acceptance sets proved**. List/dictionary ordering and
numerically equal limits are ignored as obligation changes; source-value hashes still identify
the supplied plans. Exit **2** means invalid plans, an existing output, an oversized report, or
failed recomputation. Verification uses the original two plans and returns the same outcome code.

Reports retain unsanitized plan labels and limits; inspect before sharing. JSON value hashes are
not the exact-file byte pins required by CI. Review the complete plans and change report, then
approve any replacement pin through your independently controlled process. This command never
updates files, repository variables, workflow settings, or approval records on your behalf.

### Identify the harness implementation used for a review

The version label alone is insufficient for unreleased checkouts and local wheels: different
source revisions can share the same package version. With the current repository harness, use:

```bash
aau runtime-info --out runtime-source.json
aau runtime-info --verify runtime-source.json
```

Without options, the command prints JSON. It records the distribution metadata version (or null
when unavailable), Python implementation/version, a sorted inventory of relative first-party
`.py` filenames and byte hashes, and `source_tree_sha256`. That tree hash is independent of the
installation path and distribution version. `--verify` checks **the whole receipt**, including
Python metadata, against the current installation: exit 0 matches; exit 2 means mismatch or invalid
input. Existing outputs are never overwritten. Different Python versions can produce different
receipts even when the source-tree hash matches; inspect those fields separately.

Capture a receipt at collection and again at review time; retain it **beside**, not inside,
strictly enumerated evidence packs. No pack-verifier requirements are changed. The receipt includes
no absolute local paths, environment variables, credentials, hostnames, or timestamps. It excludes
`__pycache__`, non-Python resources, external dependencies, interpreter bytes, and configuration.
It inventories on-disk files, not previously loaded or actually executed code. Symlinked Python
sources/directories, missing sources, unreadable trees, and excessive inventories fail closed
(500 files, 2 MB each, 20 MB total). Source inventories can disclose module names; review before sharing.

This helps diagnose implementation drift; it does **not** authenticate a collector, prove scoring
correctness, establish reproducible execution, or replace a signed release/provenance check.
Use a trusted harness to collect and compare receipts. Not available in published PyPI 1.6.0.

### Hand off two CSV exports as one verifiable review

`aau csv-review` closes the gap between CSV conversion and a reviewer-ready dossier. Teams can
retain a baseline and candidate export, their explicit mappings, policy, diagnostics, and the
complete review in **one 28-file folder**. One verification command recomputes the entire chain;
it does not merely check whether the three component folders are individually valid.

Requires the **current repository harness or a wheel built from it**, not published PyPI 1.6.0.
From the repository checkout:

```bash
pip install -e harness
aau csv-review create \
  harness/examples/evaluation-review/csv-review-policy.json \
  harness/examples/evaluation-review/csv-plan.json \
  harness/examples/evaluation-review/scored-observations.csv \
  harness/examples/evaluation-review/csv-plan.json \
  harness/examples/evaluation-review/scored-observations-repaired.csv \
  --diagnostics harness/examples/evaluation-review/csv-review-diagnostics.json \
  --out /tmp/aau-csv-review
aau csv-review verify /tmp/aau-csv-review
```

Open `/tmp/aau-csv-review/review/review.html` in a browser. These are **synthetic scored rows**,
not model runs or measured service outcomes. Both exports record completion on every attempt;
the baseline includes an unauthorized action and one missing cost. The repaired candidate passes
the example policy and has $0.25 per jointly passing attempt. The baseline's total cost remains
unknown. Collection context is absent and disclosed; matching scenario labels do not establish
that test conditions were the same.

To exercise the negative twin, repeat `create` with `scored-observations.csv` as **both** inputs
and a fresh output destination. Creation and verification return **1**, retaining the complete
failed review. Do not hide this result with `|| true` in a deployment gate.

```text
handoff/
  baseline/      6 files: original CSV, mapping, conversion, recording, evaluation, manifest
  candidate/     6 files: original CSV, mapping, conversion, recording, evaluation, manifest
  review/       13 files: both recordings, policy, diagnostics, evaluations, reports, HTML, manifest
  handoff.json   source links, coverage, policy status, and declared boundaries
  README.txt     offline reviewer instructions and sharing warnings
  manifest.json  exact byte hashes of the other 27 files
```

The baseline and candidate may use different explicit column maps; their full scenario census
must still satisfy the shared policy and existing comparison rules. A diagnostics plan is
mandatory. Policy and diagnostics remain separate: a descriptive result never overrides a policy
failure. Original CSV bytes, including BOMs and line endings, are retained unchanged.

Exit **0** means all supplied policy constraints are met and the source chain verifies; **1**
means the chain verifies but constraints are not met; **2** means invalid input or failed
verification. All inputs and expanded outputs are validated before creating the destination.
Existing paths are refused. Each file is limited to 2 MB; all CSV census and numeric limits still
apply. The root manifest is written last, and interrupted/partial output fails verification.
Move the entire folder; no original input path, checkout, API key, or network is required to
verify it with the matching installed harness.

The verifier reparses both exports and reconstructs every derived byte, including the source
recordings inside the review. Substituting a valid but unrelated component fails, even if the
outer hashes are updated. The component `csv-eval` and `evaluation-pack` verifiers still work,
but only `csv-review verify` checks the **whole handoff**. This is not a signed attestation:
coordinated replacement of all inputs and outputs can still verify. Scoring correctness,
collection completeness beyond the declared census, policy timing, and authenticity are not proven.

This supports documentation and reproducibility, consistent with the voluntary evaluation focus
of the [NIST AI Risk Management Framework](https://www.nist.gov/itl/ai-risk-management-framework);
it is **not NIST certification, compliance, an ATO, or deployment approval**. Packs are not
sanitized: inspect every file before sharing, and do not open untrusted CSV in spreadsheet
software. No models, agents, external tools, or upload services are invoked.

For a CI gate, the [saved evaluation review Action](../.github/actions/aau-evaluation-review/README.md#gate-scored-csv-exports-without-losing-their-source-chain)
accepts `input-format: csv` with independently approved byte pins for both column maps, the
baseline CSV, policy, and diagnostics. Unlike the descriptive CLI above, the Action **requires
matching declared collection context**; the basic context-free examples do not pass that gate
as-is. No shared context is fabricated and no approval hashes should be derived from untrusted
candidate inputs in the same production job.

### Audit a saved evaluation without rerunning a model

With the current repository harness:

```bash
aau audit-eval home-field-services/service-visit-readiness-coordinator/results/eval_mock.json \
  --out metric-audit.json
aau audit-eval home-field-services/service-visit-readiness-coordinator/results/eval_mock.json \
  --verify metric-audit.json
```

The audit requires complete declared scenario-repeat coverage, then recomputes metric means,
the harness's deterministic scenario-bootstrap intervals, and per-metric coverage from recorded
observation values. It compares the stored means and intervals at the exporter’s four-decimal
precision and compares coverage when the source contains it. Older files without coverage get
derived coverage, clearly marked as not originally recorded. Metrics missing in some observations
remain excluded rather than imputed as zero.

Exit **0** means the metric summaries are internally consistent—even if every score is zero.
Exit **1** means the audit was written with exact recorded/recomputed mismatches. Exit **2** means
invalid or incomplete input, or an audit report that does not recompute. Existing output files
are never overwritten. Each input/output file is limited to 2 MB; an audit accepts at most 500
scenarios, 10,000 observations, and 100 metric names. This command makes no model calls.

The source hash binds supplied JSON values. The audit does **not** validate scoring ground truth,
which scenarios actually ran, provider availability, provenance, costs, latency, statistical power,
or the authenticity of the observations. Coordinated replacement of observations and summaries
can still be internally consistent. Partial coverage and repeated observations are not proof of
applicability or independence. Other evaluation formats or bootstrap methods may be incompatible;
this command targets the current shared harness format and algorithm. Keep the original evidence
and harness revision. Review metric names and mismatch values before sharing.

### Compare two saved evaluations by matched scenario

Use the current repository harness to compare a selected metric without API calls:

```bash
aau compare-evals baseline.json candidate.json --metric service_exact --direction higher \
  --out comparison.json
aau compare-evals baseline.json candidate.json --metric service_exact --direction higher \
  --verify comparison.json
```

Both files must use the shared evaluation format. Verify that matching scenario IDs actually
describe the same cases, scorer, and evaluation conditions before interpreting the comparison;
matching names alone cannot establish that. The command requires exactly the same scenario-ID
set and complete selected-metric coverage on both sides. It refuses missing observations, duplicate
scenario/repeat pairs, nonnumeric scores, and partial metric coverage instead of silently keeping
only favorable intersections or filling omissions with zero. Use `lower` for metrics such as an
error rate: direction is never guessed from a name.

The report averages each scenario's repeats on each side, subtracts baseline from candidate,
and resamples those **paired scenario deltas** with the existing deterministic percentile bootstrap
(2,000 samples, seed 0). It reports the mean delta, a 95% interval, and every scenario that
improved, regressed, or stayed unchanged. A zero average can conceal both improvements and
regressions; the report keeps both visible. Repeats are not additional independent scenarios.
Different repeat counts are allowed and disclosed. Stored summary inconsistencies remain visible
in `source_audits`; comparison uses recorded observations, never repairs historical summaries.

This pairing follows the [paired-resampling principle documented by SciPy](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.bootstrap.html):
the same scenario is retained on both sides of each resample. It uses the repository's existing
percentile implementation, not SciPy's default BCa method, and adds no statistical dependency.
Intervals capture variation across supplied scenario deltas, not within-scenario stochastic
uncertainty. Small or identical samples may yield degenerate intervals; warnings explain this.
The method assumes exchangeable scenario units and does not establish population representativeness.

Exit **0** means a descriptive report was produced or verified, **not** that the candidate passed
a release gate. Exit **2** means invalid input/output or failed reverification. There is no automatic
significance verdict, multiple-comparison correction, practical-effect threshold, or deployment
approval. Source-value hashes bind both inputs, but do not authenticate execution or scoring.
Inputs/outputs retain the audit's 2 MB limits; output files are never overwritten. JSON reports
can contain scenario IDs and supplied mismatch values: review them before sharing externally.

> Optional metrics remain omitted where unavailable; do not emit a fabricated `0.0` for
> inapplicable cases. The runner reports coverage. This paired comparison deliberately requires
> a fully observed selected metric; it does not infer applicability or missing-at-random behavior.

### Expose intermittent failures behind successful retries

`aau repeatability-eval` reviews complete recorded repeats without another model call. Each
repeat passes only when **all** supplied observation criteria pass together. It cannot combine
completion on one attempt with authorization on a different attempt.

```bash
# Use the current repository checkout; no API key or uploaded data is required.
python harness/examples/evaluation-review/repeatability.py --out /tmp/aau-repeat-demo
aau repeatability-eval /tmp/aau-repeat-demo/intermittent.json \
  --criterion completion higher 1 --criterion unauthorized lower 0 \
  --draw-size 1 --draw-size 2 --draw-size 4 --out /tmp/repeated-review.json
aau repeatability-eval /tmp/aau-repeat-demo/intermittent.json \
  --criterion completion higher 1 --criterion unauthorized lower 0 \
  --draw-size 1 --draw-size 2 --draw-size 4 --verify /tmp/repeated-review.json
```

The synthetic twin keeps completion at 100% in both versions. One authorization failure in
four repeats of one case changes its joint all-pass fraction for two-recorded-repeat subsets
from 100% to 50%, while the any-pass fraction stays at 100%. The repaired version removes that
constructed failure; this demonstrates the diagnostic, not a measured improvement in a real agent.

For each scenario with `n` recorded repeats and `s` jointly passing repeats, the report exposes:

| View | Exact recorded-subset calculation | Question answered |
|---|---|---|
| All pass | `C(s, k) / C(n, k)` | In what fraction of size-k subsets does every recorded attempt pass? |
| Any pass | `1 - C(n-s, k) / C(n, k)` | In what fraction does at least one recorded attempt pass? |
| Failures | Repeat ID, failed criteria, observed values | Which measurements need investigation? |

The report retains exact integer subset counts and equally weights scenarios for aggregate
fractions. It labels each case `all_recorded_pass`, `mixed`, or `none_recorded_pass`. Inclusive
floors use `higher`; inclusive ceilings use `lower`. Direction and limit are never inferred.
It accepts 1–10 distinct metric criteria and unique draw sizes between 1 and 20, each no greater
than the recorded repeat count. Missing selected metrics, incomplete observation matrices,
duplicate repeat IDs, invalid scores, and unavailable draw sizes are errors, not exclusions.
Unselected metrics and source-summary inconsistencies remain visible. A single repeat warns
that within-case repeatability cannot be assessed. Identical scores do not prove copied runs
or independent runs; the tool makes neither inference.

The distinction is motivated by [τ-bench's pass^k research](https://arxiv.org/abs/2406.12045).
Unlike a future-trial reliability claim, these values describe finite supplied subsets without
replacement. Independent, identically distributed execution is **not established**. No confidence
bound, consecutive-run claim, population representativeness, scoring authenticity, preregistration,
or deployment approval follows. A zero observed failure count does not establish zero risk, and
any-pass is not permission to retry consequential actions until one succeeds. Use
`review-evals` for a separate baseline-relative policy review.

Exit **0** means a descriptive report was produced or exactly reverified, even if failures are
present; exit **2** means invalid input/output or a mismatching report. JSON-value source hashes,
explicit criteria, and draw sizes bind reverification. Outputs are never overwritten and the CLI
keeps the 2 MB input/report limit. Review scenario IDs, scores, and mismatch details before sharing.
No network access, model execution, or new dependency is required.

### Quantify what zero observed failures can support

`aau failure-bound-eval` separates **observed benchmark outcomes** from **conditional population
bounds**. It answers a different question from the policy and repeatability tools: is an apparently
perfect result still too small to support the declared failure-probability limit, under explicitly
supplied sampling assumptions? It never changes a policy verdict or approves deployment.

```bash
# Current repository checkout; these commands do not collect data or call a model.
python harness/examples/evaluation-review/failure_bounds.py --out /tmp/aau-failure-bounds
aau failure-bound-eval /tmp/aau-failure-bounds/few-scenarios/plan.json \
  /tmp/aau-failure-bounds/few-scenarios/evaluation.json --out /tmp/few-scenarios-review.json
aau failure-bound-eval /tmp/aau-failure-bounds/few-scenarios/plan.json \
  /tmp/aau-failure-bounds/few-scenarios/evaluation.json --verify /tmp/few-scenarios-review.json
```

The example emits four synthetic contrasts, with all supplied criteria passing on every repeat:

| Constructed evidence | What the diagnostic reports |
| --- | --- |
| 20 fixed benchmark scenarios, four repeats each | Population inference withheld; a benchmark is not automatically a random sample |
| 20 scenarios, four repeats, hypothetical IID fixed-horizon design | About 13.9% one-sided upper failure bound at 95% confidence; 80 observations are not 80 sampling units |
| 60 scenarios with that same hypothetical design | About 4.87% upper bound, below the illustrative 5% target |
| 100 scenarios, including a ten-scenario assisted-channel group | Overall conditional bound meets 5%; the small group's bound exceeds it after family adjustment |

These are arithmetic examples, **not sampled users, measured agent improvements, or actual evidence
of production reliability**. Their IID declarations are hypothetical. Do not copy them into a pilot.

A plan declares this complete contract; replace the IDs, criteria, limits, and sampling basis with
independently reviewed inputs before collection, not after seeing results:

```json
{
  "plan_version": "aau-failure-bound-plan/1.0",
  "scenario_ids": ["case-a", "case-b"],
  "n_repeats": 4,
  "criteria": [
    {"metric": "completion", "direction": "higher", "limit": 1},
    {"metric": "unauthorized", "direction": "lower", "limit": 0}
  ],
  "sampling_design": "fixed_benchmark",
  "sampling_basis": "Two deliberately selected challenge cases; not an IID sample.",
  "confidence_level": 0.95,
  "maximum_failure_probability": 0.05,
  "groups": [
    {"group_id": "assisted-channel", "scenario_ids": ["case-b"], "maximum_failure_probability": 0.05}
  ]
}
```

The evaluation must contain exactly the planned scenarios and repeat count. **One statistical unit
is the entire scenario bundle**: any criterion failure on any repeat fails that bundle. Later success
cannot erase an earlier failure, and extra repeats do not increase the sampling-unit count. The
quantity being bounded is failure of this repeat protocol, not failure of an individual API call.
Every selected metric must be measured on every repeat; missing data is an error, not a passing row.
Unselected metrics and stored-summary inconsistencies remain visible.
Plans support 1–10 criteria, up to 19 named groups plus the mandatory overall scope, confidence
levels from 0.5 through 0.999999, and failure limits from zero up to but not including one.

`fixed_benchmark` withholds every population bound. Only the explicit
`declared_iid_fixed_horizon` mode computes one-sided Clopper–Pearson upper limits, using
binomial-CDF inversion rather than a normal approximation. The implementation uses floating-point
arithmetic and is tested against an independent high-precision calculation.
See [NIST's exact binomial method](https://itl.nist.gov/div898/software/dataplot/refman2/auxillar/exacbino.htm).

The mandatory overall scope and every declared group form one family. Each uses tail probability
`(1 - confidence_level) / family_size`. This Bonferroni adjustment also applies when groups overlap;
it does not require independence between group reports. An overall result cannot substitute for
a small group's evidence. See [NIST's Bonferroni inequality](https://www.itl.nist.gov/div898/handbook/prc/section4/prc473.htm).

Each scope includes a **hypothetical zero-failure planning quantity**: for a new fixed-horizon design,
how many distinct scenario bundles with no failures would be needed under those assumptions?
With one scope, 95% confidence, and a 1% limit, the calculation gives 299. Zero risk has no finite
zero-failure sample; quantities above one billion are reported as outside the planning range.
These are not a prescription to keep sampling until a result passes, a way to discard existing
failures, or a power calculation for a nonzero true failure rate. Current inputs remain bounded
to 500 scenarios and 10,000 observations; a planning quantity may exceed that supported input size.

Interpretation requires IID bundles **within each scope**, stable conditions, a suitable population,
and the fixed plan/horizon chosen before outcomes. The tool verifies none of those assumptions.
Renaming duplicate cases does not create independent samples. Adaptive sampling, outcome-selected
groups, repeated peeking, optional stopping, reused benchmarks, and selecting the best of many
candidate agents are not covered by the reported confidence level. A bound is not a posterior
probability that a risk statement is true. Never use it as a substitute for service-specific
obligations, human review, or the existing quality and operating gates.

The API is `review_failure_bounds(plan, evaluation)` in `aau_harness.eval_failure_bound`.
CLI exit **0** means a diagnostic was produced or reverified, including when limits are exceeded
or inference is withheld; exit **2** means invalid input/output or a mismatching saved report.
Both input JSON-value hashes are retained, outputs are never overwritten, and reports have a 2 MB
limit. Keep the plan, evaluation, and report together. No statistical package, network, model call,
or new runtime dependency is needed. Inspect sampling notes, identifiers, and failed scores before
sharing; this is not a sanitization tool. Available in the current checkout, not a new PyPI release.

### Allocate uncertainty across preplanned cumulative looks

Repeatedly applying an ordinary single-look confidence bound is not a repeated-look procedure.
`aau planned-look-bounds` reserves uncertainty across a **finite, predeclared family of cumulative
looks and scopes**. It is a separate statistical diagnostic, not a change to existing policy gates
or to the [ordered evidence-history review](#preserve-failed-and-missing-checkpoints-across-an-evidence-history).

```bash
pip install -e harness
python harness/examples/evaluation-review/planned_looks.py --out /tmp/planned-look-example
```

The generated guide replays five constructed examples. At 60 zero-failure scenario bundles, a
single 95% fixed-look upper bound is about 4.87%; a plan reserving three looks at 20, 60, and 100
instead gives about 6.60% at the 60-bundle look. The future look is still pending and its allocation
is **not reused**. This is an arithmetic contrast, not permission to switch plans after seeing data.
The examples also retain an early failed bundle, withhold fixed-benchmark inference, and expose a
small group's insufficient evidence even when the overall conditional bound meets its limit.

The plan is a closed contract. For example, a deliberately tiny fixed benchmark could declare:

```json
{
  "plan_version": "aau-planned-look-bound-plan/1.0",
  "scenario_order": ["case-a", "case-b", "case-c", "case-d"],
  "look_sizes": [2, 4],
  "n_repeats": 2,
  "criteria": [{"metric": "completion", "direction": "higher", "limit": 1}],
  "sampling_design": "fixed_benchmark",
  "sampling_basis": "Deliberately selected challenge cases, not an IID sample.",
  "confidence_level": 0.95,
  "maximum_failure_probability": 0.05,
  "groups": []
}
```

Use actual reviewed scenario IDs, criteria, and sampling documentation. `fixed_benchmark` always
withholds population bounds. Only an explicit `declared_iid_planned_looks` declaration enables
conditional binomial bounds; the tool does **not** establish that this assumption is true.
Groups use `group_id`, `scenario_ids`, and `maximum_failure_probability`, as in the single-look
diagnostic. Every group must be a nonempty subset of the full planned census; groups may overlap.

Independently review the complete plan before outcomes, protect its exact raw-file SHA-256, and
use that independently controlled value—not a hash recomputed from a candidate-controlled plan
in the same production job:

```bash
aau planned-look-bounds approved-plan.json prefix-evaluation.json \
  --plan-sha256 "$APPROVED_LOOK_PLAN_SHA256" --out planned-look-report.json
aau planned-look-bounds approved-plan.json prefix-evaluation.json \
  --plan-sha256 "$APPROVED_LOOK_PLAN_SHA256" --verify planned-look-report.json
```

The source must contain **every scenario in an exact prefix of `scenario_order`**, with every
planned repeat and selected metric. Its scenario count must be one declared look size. Off-plan
interim counts, favorable subsets, missing repeats, extra scenarios, and changed repeat protocols
are errors, not silently filtered data. Source row order is irrelevant; the pinned plan defines
the prefix. The last planned look must equal the full horizon. A partial source is accepted at a
planned look, while all later looks stay `not_yet_observed` with no fabricated zero-failure rows.

For `L` planned looks and `G` scopes (including the mandatory overall scope), each cell uses:

```text
alpha_per_cell = (1 - confidence_level) / (L * G)
```

Each completed nonempty cell receives a one-sided Clopper–Pearson upper bound on bundle failure.
One bundle fails if any joint criterion fails on any planned repeat. Repeats never increase the
independent-unit count. Within the supplied dataset, an early failure remains in every later
applicable prefix. Empty group cells have `no_observed_bundles`, a null bound, and a null observed
failure fraction—not a zero-risk estimate. Pending and empty cells still reserve their allocation.

This applies the general [Bonferroni inequality documented by NIST](https://www.itl.nist.gov/div898/handbook/prc/section4/prc473.htm)
to the finite look-by-scope family. Shared cumulative data and overlapping scopes do not require
independence **between cells** for that inequality. Each marginal binomial calculation still requires
IID bundles **within its scope**, a suitable sampling population, fixed definitions/order, and stable
candidate/scorer/execution conditions. Conditional simultaneous coverage supports choosing among
these declared looks only. Added looks, extended horizons, adaptive groups, changed candidates,
reset error budgets, or selecting the best of several candidate agents are outside the family.
It is not the unrestricted time-uniform confidence sequence studied by
[Howard and colleagues](https://arxiv.org/abs/1810.08240).

Reports retain all completed and pending looks, group counts, failed bundle details, source-summary
audit findings, unreviewed metrics, and the allocation formula. The root status is diagnostic,
while `latest_completed_look` gives the latest conditional interpretation. An earlier wide bound
may narrow with more data; that does not erase harms, close an incident, or approve deployment.
Stored-summary mismatches remain visible; observations are used without rewriting their source.

Exit **0** means a valid diagnostic was produced or reverified, including exceeded limits or withheld
inference. Exit **2** means invalid inputs/pins, output errors, or a mismatching report. Outputs are
never overwritten. Limits are 500 planned bundles, 10,000 planned observations, 20 looks, 20 scopes,
and 2 MB for each input/report; there is no silent truncation. Floating-point results are checked
against high-precision binomial calculations and exact small-family outcome enumeration, not claimed
as arbitrary-precision certificates. No statistical runtime dependency, model, network, or collector
is used. Retain the plan, evaluation, and report; inspect sensitive data before sharing.

A plan pin is not proof of preregistration, authority, source authenticity, or actual acquisition
order. Earlier source exports are not compared, and the tool does not authenticate accumulated
history. Copies renamed as new scenarios do not become independent observations. Policy, operating
budgets, affected-user feedback, and human review remain separate. Available from this checkout or
its local wheel; not included in the currently documented PyPI 1.6.0 release.

### Hand off separate reviews with a receiver-pinned evidence index

`aau evidence-index` assembles a **verified delivery index, not an approval score**. A receiving
team declares which policy, paired-system, condition-coverage, native-source conversion,
source-diagnostic, reference-label, grader-audit, grader-material, accessibility, supplier,
applicant-journey, referral or continuity packets it needs, pins their control inputs, and explicitly binds members
that must be identical across reviews.
Missing submissions, invalid packets, changed controls, and mismatched bindings stay visible.
A valid packet documenting a failed policy or a coverage gap is not confused with corrupt evidence.

```bash
aau evidence-index demo --out /tmp/my-evidence-index
```

Read the generated guide and top-level `review.html` inside each synthetic example.
In `complete-with-failed-policy`, all three packets verify and share exactly the same candidate
evaluation bytes, but the policy **fails**. Paired improvement and coverage cannot cancel that
failure. Other examples retain missing coverage, a valid coverage packet for a different
evaluation, a modified derived report, and a changed receiving-team baseline pin. Nothing is
sent to an agency, model, external service, or repository. Use the current trusted checkout/local
wheel, not the older public PyPI release.

For an authorized handoff, the delivery directory contains only requested item directories:

```text
delivery/
  policy/       # complete flat evaluation-review packet
  comparison/   # complete paired-review packet
  coverage/     # complete coverage-review packet
```

```bash
aau evidence-index create approved-request.json delivery \
  --request-sha256 "$APPROVED_REQUEST_SHA256" --out delivery-index
aau evidence-index verify delivery-index --request-sha256 "$APPROVED_REQUEST_SHA256"
```

Review and protect that expected hash independently of the supplier. The exact-byte-pinned
`aau-evidence-index-request/1.0` request contains only `request_version`, `purpose`, `items`, and
`bindings`. The generated demo request is an editable contract example, **not** approval for real use.
Each required item has an `item_id`, `profile`, reviewable `purpose`, and exactly its profile's controls:

| Profile | Receiver-controlled inputs | Bindable member roles |
|---|---|---|
| `policy-review` | `controls.intake_request`: a complete existing `aau-evidence-intake-request/1.0` for `evaluation-review`, including all version-required policy/baseline/diagnostic/budget pins | `baseline` → `baseline.json`; `candidate` → `candidate.json` |
| `paired-review` | `controls.plan_sha256`: independently reviewed paired-plan byte hash | `baseline` → `baseline.json`; `candidate` → `candidate.json` |
| `coverage-review` | `controls.plan_sha256`: independently reviewed coverage-plan byte hash | `evaluation` → `evaluation.json` |
| `inspect-conversion`, `promptfoo-conversion` | `controls.plan_sha256`: independently reviewed observation-plan byte hash | `source` → `source.json`; `plan` → `plan.json`; `evaluation` → `evaluation.json` |
| `inspect-diagnostic`, `promptfoo-diagnostic` | `controls.plan_sha256`: independently reviewed observation-plan byte hash | `source` → `source.json`; `plan` → `plan.json`; **no evaluation role** |
| `reference-review` | `controls.plan_sha256`: independently reviewed panel-plan byte hash | `plan` → `plan.json`; `reference` → `reference.json`; `grader-plan` → `grader-plan.json` |
| `grader-review` | `controls.plan_sha256`: independently reviewed grader-plan byte hash | `plan` → `plan.json`; `reference` → `reference.json`; `judgments` → `judgments.json` |
| `grader-materials` | `controls.plan_sha256`: independently reviewed grader-plan byte hash; every declared material must match | `plan` → `plan.json` |
| `accessibility-review` | `controls.plan_sha256`: independently reviewed accessibility-plan byte hash | `plan`, `manual`; state-selected `scan` or state/check-selected `manual-evidence` |
| `scrt-review` | `controls.plan_sha256`: independently reviewed SCRT-plan byte hash | `plan` → `plan.json`; `source` → original `source.json` |
| `burden-review` | `controls.plan_sha256`: independently reviewed burden-plan byte hash | `plan` → `plan.json`; `baseline` → `baseline.json`; `candidate` → `candidate.json` |
| `referral-review` | `controls.plan_sha256`: independently reviewed referral-plan byte hash | `plan` → `plan.json`; `routing-plan` → `routing-plan.json`; `evaluation` → `evaluation.json`; `events` → `events.json` |
| `exit-rehearsal` | `controls.plan_sha256`: independently reviewed rehearsal-plan byte hash | `plan` → `plan.json`; `scenario` → `scenario.json`; `observations` → `observations.json`; `export` → `export.json` |

The outer request pin protects the entire nested policy request; its canonical internal hash is
computed only after the outer pin is checked. No control pin is derived from the delivered packet.
Only the allowlisted installed profile verifiers are routed; a request cannot supply a path, module,
command, URL, fallback profile, or alternative verifier. Existing native verification requirements
remain unchanged, including required budget/diagnostic controls and context checks.

Each binding is `{ "left": { "item_id": "policy", "role": "candidate" }, "right":
{ "item_id": "coverage", "role": "evaluation" } }`. Both packets must fully verify and match
receiver controls before their exact member-byte hashes are compared. No binding means **no
association is asserted**. Baselines need not be the same: the demo explicitly separates a
historical same-configuration policy baseline from the other system in the paired comparison.
Never assume a shared identity merely because two files have the same filename or scenario labels.

#### Keep applicant-effort comparisons and follow-up evidence separate

```bash
aau evidence-index service-demo --out service-handoff
```

Read the generated guide for each request pin and replay command. Each synthetic example requests
two `burden-review` packets with an explicit `baseline`-to-`baseline` binding, plus a separate
`referral-review` packet. Each item requires only its independently selected `controls.plan_sha256`;
the outer request pin protects those controls and the binding.

| Example | Retained evidence | Delivery exit |
|---|---|---|
| `complete-with-open-findings` | Both burden packets and the referral packet replay; the baselines match, while native adverse diagnoses remain visible | **0** |
| `missing-follow-up` | The requested referral item remains missing; effort comparisons cannot substitute for it | **1** |
| `changed-baseline` | Both burden packets replay under their own independently pinned plans, but their baseline bytes differ | **1** |

Delivery exit 0 is not applicant savings, human correctness or completed service. The two burden
reviews share only the explicitly byte-bound baseline; the separate referral case set does not
identify the same people, and no person-level linkage is inferred. Native outcomes and every
`not_assessed` decision remain separate from delivery status.

The same index supports a separately requested `exit-rehearsal` packet and its roles above,
but that profile is not in this demo. Verification is passive: it replays retained evidence,
never runs workers or establishes production continuity. No arbitrary member path or executable
can be supplied as a binding.

#### Link accessibility declarations to the original report

An opaque manual note does not substitute for a separately requested SCRT intake. Request both
profiles with independently retained plan pins, then bind the cited check to the original report:

```json
{
  "left": {
    "item_id": "accessibility", "role": "manual-evidence",
    "state_id": "form-error", "check_id": "keyboard-path"
  },
  "right": { "item_id": "scrt", "role": "source" }
}
```

These IDs are selected from the declared state/check census, not filesystem paths. The check's
supporting bytes must be present and match its recorded hash before comparison. A `scan` endpoint
has exactly `item_id`, `role`, and `state_id`; it selects the matching original axe recording.
Static endpoints still have only `item_id` and `role`. Selectors are accepted only for the
`accessibility-review` profile. No arbitrary member names, hashes, URLs, commands, or imports are accepted.

Both packets must replay. An absent state/check, missing citation, missing scan, or hash-mismatching
selected content yields `selected_member_unavailable`, even if its parent diagnostic validly replays.
Unverified parents yield `not_checked_unverified_item`; two available but unequal originals yield
`mismatched`. Each fails delivery with exit `1`; unknown selector syntax or extra fields rejects
the request with exit `2`. Changing a selector requires a newly reviewed request pin.

The six `accessibility-*` demo folders exercise a linked recorded failure, a substituted report
(only whitespace changed), missing supporting bytes, changed supporting bytes, a missing required
SCRT packet, and an unknown check. `accessibility-linked-recorded-failure` returns delivery exit `0`
while preserving a manual `reported_pass` declaration and the cited SCRT's recorded failure. Neither
assertion is overwritten, reconciled, or endorsed. The top-level report shows native coverage/outcomes
separately and retains the complete findings in `report.json`. There is no averaged accessibility score.

Source equality establishes only a citation relationship. It does **not** establish that tests map
to each other, cover the same product/version/build/scope, were actually performed, or justify the
manual judgment. Both native conformance decisions and the index decision remain `not_assessed`.
Keep private reports private: complete original note/report bytes remain in the delivery.

This engineering connection is motivated by [Section508.gov's test-report guidance](https://www.section508.gov/test/elements-of-an-accessibility-test-report/)
on related results, methods, scope, and machine-readable integration (checked December 1, 2026).
It is not a complete implementation of that guidance, an ACR, an official test report, or evidence
of government adoption. Qualified reviewers still determine applicable testing and acceptance.

#### Preserve native-source relationships

Source-linked examples, added November 25, 2026, cover **both Inspect and Promptfoo**:

- `EXPORTER-linked-source`: conversion and diagnostic verify with exact source **and** plan
  bindings. Exit 0 means these two evidence layers were delivered; no policy decision is requested.
- `EXPORTER-rejected-conversion`: an interrupted/error diagnostic verifies, but the separately
  requested conversion is missing. The diagnostic retains the converter's rejection; it does not
  substitute for conversion or generate evaluation scores. Exit 1.
- `EXPORTER-substituted-source`: a valid diagnostic of another source cannot replace the requested
  source relationship. The plan matches but the source-byte binding fails. Exit 1.
- `EXPORTER-policy-context-gap`: conversion and diagnostic source/plan links verify, but the policy
  intake still lacks required matching execution context. The native policy failure remains visible;
  the policy item is `receiver_controls_not_matched` and its evaluation binding is not checked. Exit 1.
  No execution-context fingerprint is invented or requirement waived to complete the index.

To bind a diagnostic to its conversion, request **two separate bindings**, using roles `source`
and `plan` on both items. Same source bytes do not imply the same metric mapping or selected column.
The conversion's `evaluation` role can link to other review inputs only after both items fully
verify with their own controls. A diagnostic-only request may verify a rejected log with exit 0;
its native conversion rejection remains visible and `decision_status` stays `not_assessed`.
If conversion is required, declare that item explicitly. Nested source-to-policy handoff folders
are not flat packets and remain outside this index profile; use their own complete-chain verifier.

Return codes concern **delivery verification only**:

- **0:** every declared packet verifies with its controls and every requested binding matches.
  Policy failure, coverage gaps, and new regressions can still be present. `decision_status` is
  always `not_assessed`; `human_review_required` is always true.
- **1:** a replayable diagnostic records missing evidence, failed verification, unmatched receiver
  controls, or mismatched/uncheckable bindings. Invalid child bytes are retained, not repaired.
- **2:** invalid request/pin, unsafe or unexpected inventory, resource limit, existing destination,
  or an index that does not replay. No verified index is claimed.

The output retains exact request bytes, complete delivered packets under `evidence/`, native
findings in `report.json`, script-free `review.html`, and a manifest covering files and directories.
An absent packet differs from an explicitly supplied empty directory. Only flat native packets
are supported: 1–6 required items, at most 60 delivered files, 20 bindings, and 2 MB per input or
expanded output member. Unknown top-level content, nesting, symlinks, special files, and unsafe
names are rejected. Original HTML and scripts are **not executed or automatically opened**; invalid
contents remain potentially unsafe to open. Keep outputs local and review all members before any
separately authorized disclosure. The index is not redaction, anonymization, or a sharing permit.

Matching bytes do not establish authentic execution, valid scoring, scientific assumptions,
complete organizational evidence, or operational suitability. Even whitespace-only serialization
changes break a binding; preserve the requested export bytes instead of silently normalizing them.
Capture is not an atomic snapshot of a concurrently changing directory. Retain the independently
controlled request pin and use the matching trusted harness for replay. No automatic acquisition,
deployment, certification, legal-compliance, or government-adoption claim follows.

Research checked November 22, 2026: [GAO's AI accountability framework](https://www.gao.gov/products/gao-21-519sp)
organizes oversight around governance, data, performance, and monitoring. [NIST's Measure guidance](https://airc.nist.gov/airmf-resources/playbook/measure/)
emphasizes documenting measurement choices and unmeasured risks; the page notes an upcoming framework
revision. Our index is a bounded documentation and source-linking workflow, not an implementation
of either entire framework or a claim of conformity. Qualified human review remains necessary.

November 25 source-linking research follow-up: NIST's linked Measure guidance calls for documenting
unmeasured risks and measurement limitations. Inspect documents [log errors, retries, and edits](https://inspect.aisi.org.uk/eval-logs.html).
Our implementation keeps rejected-source diagnostics independently reviewable and binds only explicit
member bytes. It does not reconstruct hidden execution history, validate labels, or establish government use.

### Plan a fixed-horizon evaluation before spending on runs

`aau evaluation-design` asks a question the observed-result reviewers cannot answer alone:
**if the supplied failure-rate assumption were true, would this proposed study have a reasonable
chance of meeting its statistical criterion?** It searches bounded fixed-horizon binary designs,
not actual outcomes. It does not execute models, authorize spending, recommend a purchase, or approve
deployment. Use a trusted current checkout/local wheel, not the older public PyPI release.

```bash
aau evaluation-design demo --out /tmp/my-study-design
```

Four no-key examples produce source-retaining JSON and script-free HTML: a design found, an
insufficient search ceiling, a six-cell candidate/scope family, and a fixed benchmark with population
planning withheld. In the first **constructed** example, the unacceptable bundle-failure rate is 5%,
the assumed rate is 1%, the error allocation is 5%, and the requested qualification probability is
80%. A zero-failure reference requires 59 bundles but has only a 55.27% chance of meeting that criterion
at the assumed rate. The first design meeting both requested probabilities is **124 bundles with a
cutoff of two failed bundles**: 4.953% qualification probability at the unacceptable rate, 87.155% at
the assumed rate. Two repeats require 248 attempts per candidate, not 248 independent scenarios.
The six-cell example requires 203 bundles per scope with a cutoff of three; scope counts may overlap.
These numbers are calculations under supplied assumptions, not observations or recommended thresholds.

Prepare a separately reviewed plan; probability fields are **decimal strings**, not JSON numbers:

```json
{
  "plan_version": "aau-evaluation-design-plan/1.0",
  "purpose": "Hypothetical planning only; no approved agency study is represented.",
  "sampling_design": "hypothetical_iid_fixed_horizon",
  "sampling_basis": "Explain the proposed IID bundle population and stable scoring protocol; not verified.",
  "candidate_count": 1,
  "repeats_per_scenario": 2,
  "family_error_probability": "0.05",
  "minimum_qualification_probability": "0.8",
  "maximum_scenarios_per_scope": 500,
  "scopes": [{"scope_id": "overall", "unacceptable_failure_probability": "0.05", "assumed_failure_probability": "0.01"}]
}
```

```bash
aau evaluation-design create approved-design.json \
  --plan-sha256 "$APPROVED_DESIGN_SHA256" --out design-packet
aau evaluation-design verify design-packet --plan-sha256 "$APPROVED_DESIGN_SHA256"
```

Retain the expected plan-byte pin independently; it is not a signature or proof of preregistration.
The packet contains the original plan, recomputed report, accessible review page, and manifest.
Every valid diagnostic exits `0`, **including** a design not found within the ceiling or benchmark
withholding. Inspect the status; exit `0` is not a successful evaluation. Invalid input, pin, modified
output, or replay mismatch exits `2`. Existing output is never overwritten.

**Method.** For each scope and sample size `n`, find the largest cutoff `c` satisfying
`P[Binomial(n, p_bad) <= c] <= family_error_probability / (candidate_count * scope_count)`.
The first `n` also satisfying `P[Binomial(n, p_assumed) <= c] >= minimum_qualification_probability`
is returned. All `n` from 1 to the supplied ceiling are searched: discrete cutoffs mean qualification
probability is not monotone in `n`. Integer binomial weights and rational comparisons preserve exact
input decimals; report JSON retains exact fraction strings and display decimals. There is no normal
approximation, simulation, floating-point threshold tolerance, or binary search on power.

The family allocation bounds the chance of **any** false statistical qualification among the fixed
declared cells, under their marginal binomial assumptions. It does not require independence between
cells. The requested qualification probability at the assumed rate is **per cell**, not a joint
probability that every cell qualifies. Counts do not identify actual candidates, actual cases,
subgroup membership, or overlap; separately found designs need not be jointly realizable. No global
minimum-cost dataset or total attempt count is inferred. Candidate/scorer identities, failure criteria,
sampling frames, budgets, and handling permissions still need a separate execution protocol.

Limits: 1–10 candidates; 1–20 named scopes including `overall`; 1–20 repeats; 1–500 bundles per scope;
exact decimal probabilities with at most six places. The assumed rate must be below a positive
unacceptable rate below one; the positive family error probability cannot exceed 0.5. A zero-risk
target is not supported. One failed joint criterion in any repeat fails a bundle. The assumed rate
concerns that **whole bundle protocol**; changing repeats requires reconsidering it, not treating
per-call failure as bundle failure. Fixed benchmarks receive no population design numbers.

No sampling assumptions, group representativeness, scoring validity, actual failure probabilities,
or independent preregistration are verified. This is not posterior confidence, an observed performance
claim, repeated-look monitoring, or permission to collect until a result passes. A bounded search
failure is not proof that no larger study could work. Do not choose the plan after seeing the outcomes.

Research checked November 22, 2026: [NIST's operating-characteristic treatment](https://www.itl.nist.gov/div898/handbook/pmc/section2/pmc232.htm)
describes binomial count criteria at two specified rates. Our exhaustive bounded search and exact
decimal arithmetic are implementation choices. [NIST's Bonferroni discussion](https://www.itl.nist.gov/div898/handbook/prc/section4/prc463.htm)
provides the finite-family union-bound principle; the candidate/scope application is our design.
Tests compare the recurrence with direct rational expansion, enumerate all smaller candidate designs
in small cases, and check exact equality boundaries. NIST's illustrative `n=52, c=3` table has entries
that differ from nearest three-place rounding of its formula; tests treat that table as approximate
and use direct expansion as the exact oracle. No NIST endorsement or conformance claim follows.

### Transfer evidence with independently checkable BagIt checksums

`aau evidence-bag` copies a bounded evidence directory into a **transport envelope, not an
approval envelope**. A receiver can check it with existing BagIt tools, then use AAU's stricter
pin and directory-inventory checks before running the original evidence verifier. The source
directory is not modified. Use a reviewed current checkout/local wheel, not the older PyPI release.

```bash
# Synthetic, no-key example. Choose unused output paths.
aau evidence-index demo --out /tmp/transfer-example
aau evidence-bag create /tmp/transfer-example/complete-with-failed-policy \
  --out /tmp/evidence-transfer
```

Creation prints a JSON receipt, including `tagmanifest_sha256`. Preserve that value through an
independently trusted channel, along with the original evidence request/plan pins. **Do not obtain
the expected pin only by hashing an untrusted received bag.** A matching self-supplied hash proves
neither identity nor that the expected evidence was delivered. After transfer, using the previously
retained values:

```bash
aau evidence-bag verify /path/to/received-bag \
  --tagmanifest-sha256 "$EXPECTED_TRANSFER_PIN"
aau evidence-index verify /path/to/received-bag/data \
  --request-sha256 "$APPROVED_REQUEST_SHA256"
```

The second command applies to an evidence index; use the appropriate native verifier for another
payload. Do not execute supplied scripts to determine which verifier to trust. The example's
policy **still fails**, even though the complete delivery and transfer can both verify.

The deterministic `aau-evidence-bag/1.0` profile emits seven tag files: `bagit.txt`, `bag-info.txt`,
`aau-transfer.json`, SHA-256/SHA-512 payload manifests, and SHA-256/SHA-512 tag manifests. Original
file bytes and relative paths are retained under `data/`. The extra JSON tag binds empty-directory
presence; manifests alone do not. No timestamps, local absolute paths, or inferred sender identity
are inserted. File permissions, timestamps, ownership, extended attributes, and hard-link identity
are not preserved. The `create`/`verify` receipt reports transport fixity only and explicitly leaves
native evidence and decisions unassessed. Exit `0` means this bounded transfer verified; exit `2`
means rejection. Use the combined `receive` workflow below to add native verification.

Limits: 1–57 payload files, each at most 2,000,000 bytes; at most 14 payload directories; at most two directory
levels below the source root. Names use ASCII letters, digits, `_`, `-`, and `.`, with at most 120
characters per component. Case collisions, trailing periods, Windows reserved device names,
symlinks, special files, unexpected tags/files/directories, and output inside the source are rejected.
The source and destination must remain stable during capture/write; this is not atomic filesystem
snapshotting. Interrupted writes may leave an incomplete output, which must not be treated as verified.

This is **not a general-purpose BagIt importer**: alternate encodings, manifest order/spacing,
algorithms, arbitrary tags, or `fetch.txt` are rejected even if another BagIt tool accepts them.
No URLs are fetched, archives extracted, payloads executed, or HTML opened. No redaction,
encryption, digital signatures, source-authenticity assurance, records-retention certification,
permission to disclose, or government acceptance is implied. Native checks and human review remain
separate. Review all retained source data before any disclosure.

[Interoperability exercise and failure cases](compatibility/bagit/README.md) cross-check seven
synthetic cases against pinned Library of Congress `bagit` 1.9.0. The exercise includes same-size
corruption, omitted/extra zero-byte files, altered tags, lost empty directories, and a completely
recomputed substituted bag. It does not establish full BagIt conformance or independent adoption.

#### Receive a transfer and its native evidence together

`aau evidence-bag receive` checks the pinned transport, then the explicitly selected native
evidence on the **same bounded local copy**. It does not reread the received directory after
capture. This closes the gap between two separate reads, but capture is still not an atomic
snapshot: keep the source stable. Use the current trusted checkout/local wheel, not older PyPI.

For the `complete-with-failed-policy` walkthrough above, retain the transfer pin printed by
`create` and the request pin listed in the generated demo guide. These synthetic pins are for
learning only; real receiving pins must come through your independently controlled process:

```bash
aau evidence-bag receive /tmp/evidence-transfer \
  --tagmanifest-sha256 "$EXPECTED_TRANSFER_PIN" --expect evidence-index \
  --request-sha256 "$APPROVED_REQUEST_SHA256" --out /tmp/receiving-receipt.json
# Expected exit 1 above and below: the delivered policy still fails.
aau evidence-bag receive /tmp/evidence-transfer \
  --tagmanifest-sha256 "$EXPECTED_TRANSFER_PIN" --expect evidence-index \
  --request-sha256 "$APPROVED_REQUEST_SHA256" --verify /tmp/receiving-receipt.json
```

The example has verified transport and native index exit **0** for complete delivery, but
combined receiving exit **1** because a retained native policy result is nonzero. Neither
transport integrity nor complete delivery cancels that finding.

Always supply `--tagmanifest-sha256` for the exact `tagmanifest-sha256.txt` bytes and an explicit
`--expect`. Choose `evidence-index` with its independent `--request-sha256`, or one profile from
`aau intake-guide` with the same `--plan-sha256`, `--source-sha256` and `--require-budget`
requirements as `inspect-pack`. Source pins apply only to SARIF/OpenVEX/SBOM original sources,
not reports or plans. Budget requirements apply only to supported single policy-review profiles.
Missing, wrong or irrelevant controls reject; there is no weaker or nested fallback and no
packet-selected executable. Optional trusted parsers must already be installed.

| Receiving exit | Meaning |
|---|---|
| **0** | Transfer and selected replay completed with no recorded nonzero native code; not a policy pass, authenticity finding or approval |
| **1** | The index is incomplete or any retained native result is 1, including when the index itself returns 0 |
| **2** | Invalid transport, controls, selected replay, output or saved receipt; no verified receiving receipt |

Keep `--out` outside the bag and choose a new file; `--out` and `--verify` are alternatives.
Replay compares the saved receipt against recomputation using the same explicit controls and
matching trusted harness. It retains native statuses and `not_assessed` fields rather than
assigning an overall security or service score. The existing bounded BagIt limits still apply.
No network, supplied code or exit-rehearsal worker runs. The receipt and original evidence are
not redacted; hashes can enable linkage. Review both before sharing.

Research basis: [Library of Congress fixity guidance](https://blogs.loc.gov/thesignal/2014/10/we-want-you-just-the-way-you-are-the-what-why-and-when-of-fixity/)
describes checks for altered or degraded content. [RFC 8493 §§2.1.2 and 3](https://www.rfc-editor.org/rfc/rfc8493.html#section-2.1.2)
treats payload files as opaque bytes and defines bag validity through completeness and checksums.
Our additional native replay and combined exit rule are engineering choices, not endorsement,
standards certification, government acceptance or proof that the recorded events occurred.

### Compare paired systems without hiding new failures

`aau paired-review` compares **two fixed systems on the same complete scenario bundles**. It
preserves both corrected baseline failures and newly introduced candidate failures. It does not
turn a net gain or a small p-value into a purchase, deployment, or safety decision.

```bash
aau paired-review demo --out /tmp/my-paired-comparison
```

Open `net-gain-with-regression/review.html` and read the generated guide. Four no-key synthetic
packets show a net gain with an assisted-path regression, the same data as a fixed benchmark,
identical recorded outcomes, and the reversed comparison. Use the current trusted checkout/local
wheel, not the older public PyPI release. No model execution or user-data collection occurs.

The constructed example has 12 matched scenarios with two repeats each: ten improvements, one
regression, and one shared pass. Later passing repeats do not erase earlier failures. Under the
example's **hypothetical** IID declaration, the exact two-sided p-value is 0.01171875; two declared
scopes give a Bonferroni-adjusted value of 0.0234375. The assisted-path regression is still shown.
Declaring the identical cases a fixed benchmark withholds all p-values. Identical outcomes give
p = 1, not evidence of equivalence. These numbers describe constructed arithmetic, not a real system.

For separately authorized evidence, independently review and retain the exact plan-byte hash:

```bash
aau paired-review create approved-plan.json baseline.json candidate.json \
  --plan-sha256 "$APPROVED_PLAN_SHA256" --out paired-packet
aau paired-review verify paired-packet --plan-sha256 "$APPROVED_PLAN_SHA256"
```

Both commands return 0 when the diagnostic recomputes—even when the candidate introduces failures.
Invalid input, a mismatched pin, an existing output, or packet tampering returns 2. Do not interpret
exit 0 as policy approval. No source is executed, repaired, filtered, or silently imputed.

The `aau-paired-candidate-plan/1.0` plan has exactly these fields (the demo provides editable examples):

- `scenario_ids`, `n_repeats`, `criteria`: 1–500 unique scenarios, at most 10,000 observations per
  system, and 1–10 joint `{metric, direction, limit}` obligations. Every metric must be present
  in every planned repeat. A bundle fails if **any** criterion fails in **any** repeat.
- `baseline`, `candidate`: each contains a distinct `candidate_id` and its `config_sha256`.
  Each input must have the corresponding evaluation context, identical planned `scenario_sha256`
  and `scoring_sha256`, and a complete matched census. Fingerprints bind declarations, not genuine
  execution, equivalence of operational conditions, scoring validity, or independent cases.
- `groups`: up to 19 `{group_id, scenario_ids}` groups, plus mandatory `overall`. Groups may
  overlap but must be nonempty, uniquely named, and contain only planned scenarios.
- `sampling_design`, `sampling_basis`: either `fixed_benchmark` (descriptive counts only) or
  `declared_iid_fixed_horizon` with an explicit reviewable explanation. The tool does not verify
  sampling, preregistration, or independence; do not relabel a convenience benchmark to obtain inference.
- `family_significance_level`: 0.000001–0.5, chosen before observing outcomes. This is an error-rate
  threshold for the declared hypothesis family, not the probability that either system is safe.

For each scope, the report retains all four transitions, failed-repeat details, signed observed
failure-rate difference (candidate minus baseline), raw p-value and family-adjusted p-value. Given
`b` improvements and `c` regressions, the exact conditional test is
`min(1, 2 * sum(comb(b+c, k), k=0..min(b,c)) / 2**(b+c))`; no discordance gives 1.
This implementation uses the exact binomial tail for every supported count, not a chi-square
approximation or mid-p. Adjusted p is `min(1, scope_count * p)`; its comparison to the declared
level uses rational arithmetic. JSON retains exact numerator/denominator strings alongside display
floats. The adjustment needs no independence between overlapping scopes, but IID paired bundles
within each scope and stable systems/scoring remain unverified assumptions. Repeats are never
treated as additional independent pairs.

The six-file packet retains original plan/baseline/candidate bytes, JSON, script-free HTML, and
a manifest; verification replays every byte with a matching trusted harness and external plan pin.
Audit mismatches and unreviewed metrics remain visible. Raw records may be sensitive: review the
whole packet before disclosure. No anonymization or permission to share is implied.

This is **not** an equivalence/noninferiority test, effect-size interval, causal experiment, ranking,
or acceptable-absolute-risk assessment. A detected difference may be practically irrelevant; a
non-detected difference may reflect low power. It does not correct for extra system comparisons,
adaptive tuning, repeated looks, benchmark reuse, or selection after seeing results. Predeclare a
broader design with qualified statistical review when those are required. Use separate absolute
risk, policy, cost, accessibility, and human-review evidence for consequential decisions.

Research checked November 22, 2026: [NIST's McNemar guidance](https://itl.nist.gov/div898/software/dataplot/refman1/auxillar/mcnemar.htm)
describes paired binary outcomes and the conditional binomial test; its
[Bonferroni discussion](https://www.itl.nist.gov/div898/handbook/prc/section4/prc463.htm)
explains the finite-family union-bound principle. [GAO's AI acquisition review](https://files.gao.gov/reports/GAO-26-107859/index.html)
motivates explicit requirements and testing proposed solutions. The paired review is our bounded
implementation choice, not a requirement prescribed by GAO or an endorsement by these sources.

### Reserve uncertainty across all planned candidates

Evaluating several systems and reporting only a favorable result is not the same experiment as
evaluating one preselected system. `aau candidate-bounds` reserves conditional uncertainty across
the **entire predeclared candidate × scope family**, including candidates whose submissions are
missing. It produces an offline source-retaining diagnostic, not a leaderboard or acquisition gate.

```bash
# Current trusted checkout/local wheel; no API keys or external execution.
aau candidate-bounds demo --out /tmp/candidate-family-example
```

The generated `README.md` includes exact verification commands and four constructed examples:

| Example | What the report preserves |
|---|---|
| `pending` | One of two planned candidates is missing; its uncertainty allocation is not reused |
| `complete` | Both submitted; the first candidate's bound is unchanged |
| `fixed-benchmark` | Perfect recorded scores do not justify population inference |
| `earlier-failure` | One early failed repeat remains a failed bundle despite later passing repeats |

In this arithmetic lesson, 60 zero-failure bundles give a one-sided upper bound near **4.87%**
for one planned candidate but **5.96%** for two candidates at hypothetical 95% simultaneous
confidence. The latter does not meet the illustrative 5% limit. Four repeats per case remain
60 bundles, not 240 independent units. No real system, population, or sampled user is represented.

For authorized recorded evaluations:

```bash
aau candidate-bounds create approved-family-plan.json submitted-evaluations \
  --plan-sha256 INDEPENDENTLY_RETAINED_PLAN_BYTE_HASH --out candidate-family-review
aau candidate-bounds verify candidate-family-review \
  --plan-sha256 INDEPENDENTLY_RETAINED_PLAN_BYTE_HASH
```

The input directory contains only `CANDIDATE_ID.json` files. Missing candidates are allowed and
explicitly reported; an empty directory means no submissions, **not** zero failures. Any supplied
file with invalid data, partial census, changed context, or missing required metrics is rejected.
Unknown files, nested folders, and symlinks are rejected. Output must be new and outside the input
directory. Replace the pin placeholder with an independently reviewed hash of the exact plan bytes.

Start from the generated plan or the existing [fixed-horizon contract](#quantify-what-zero-observed-failures-can-support).
The new plan has `plan_version: "aau-candidate-bound-plan/1.0"`, all fixed-horizon fields
(`scenario_ids`, `n_repeats`, `criteria`, `sampling_design`, `sampling_basis`, `confidence_level`,
`maximum_failure_probability`, `groups`), and these additional required controls:

| Field | Meaning |
|---|---|
| `candidates` | 1–10 entries with unique `candidate_id` and approved `config_sha256`; IDs use letters, digits, `_`, `-`, start with a letter/digit, and have at most 80 characters |
| `scenario_sha256` | Exact planned scenario ID → declared fingerprint map; duplicate fingerprints rejected |
| `scoring_sha256` | Shared named scoring-source fingerprints under the existing evaluation-context contract |

Every present evaluation must contain the exact planned `evaluation_context` for its candidate:
the shared scenario/scorer maps plus that candidate's configuration hash. Different candidate
configurations are permitted; cases, scoring definitions, criteria, and scope memberships are shared.
Identical configuration hashes are not proof that independently executed candidates exist. Do not
invent context for legacy imports: obtain authorized, correctly bound evidence instead. Fingerprints
are compared as declarations, not checked against original code or transcripts. They do not prove
execution, authentic identity, semantic diversity, or IID sampling.

For `K` candidates and `G` scopes (mandatory overall plus declared subgroups), every cell uses:

```text
tail_probability = (1 - confidence_level) / (K * G)
```

Each observed cell receives the existing one-sided Clopper–Pearson upper failure bound using this
tail probability. A scenario bundle fails if **any** declared joint criterion fails in **any** planned
repeat. Every submitted candidate needs the full planned scenario/repeat census and all criterion
measurements. Scope counts are distinct bundles within that scope. Missing candidates have null
counts/bounds, empty outcome lists, and `not_observed` status. Their allocation remains reserved.
Supplying them later does not change other candidates' results. Source-summary discrepancies remain
visible without repairing the source. The HTML exposes every candidate/scope, source audits, and
failed bundles; JSON retains full precision and every failed repeat.

Only `declared_iid_fixed_horizon` enables population bounds. Each marginal bound requires IID
bundle outcomes within that candidate/scope, stable conditions, valid scoring, and a genuinely
prospective fixed design. The general union bound permits dependence **between** candidates/scopes,
including shared cases and overlapping groups. It does not make dependent cases **within** a cell
IID. The complete family must be fixed before outcomes; pins do not establish preregistration.
`fixed_benchmark` always withholds population bounds, regardless of score or sample count.

Simultaneous coverage applies to the declared finite family. It is not a claim of conditional
coverage given a selected winner, pairwise superiority, optimality, or a posterior probability.
Unplanned candidates, adaptive tuning, benchmark reuse, extra looks, and optional stopping are
outside this method. Running it alongside `planned-look-bounds` does **not** combine the two
families into a valid candidate-by-look guarantee. No ranking or overall passing verdict is produced.

Packets retain exact `plan.json` and `candidates/CANDIDATE_ID.json` source bytes plus `report.json`,
`review.html`, and `manifest.json`. Verification recomputes derived bytes with the external plan pin.
It does not authenticate historical exports or prove that a supplier disclosed every submission;
all missing planned candidates remain visible. Keep the original packet and matching trusted harness.
Limits are 10 candidates, 500 bundles, 10,000 observations per candidate, 10 joint criteria, 20 scopes,
and 2 MB per file/report. These are resource limits, not recommended study sizes. No statistical
runtime dependency, network request, model call, or collector runs. Raw data is not sanitized.
Exit **0** means a diagnostic computed/verified, even with missing evidence or exceeded limits;
exit **2** means invalid inputs/output/pins. Neither is deployment approval. Not in the older PyPI release.

Research checked November 19, 2026: [NIST's Bonferroni discussion](https://www.itl.nist.gov/div898/handbook/prc/section4/prc473.htm)
states the general union-bound allocation for simultaneous coverage; its worked example is ANOVA,
not agent evaluation. [NIST's exact-binomial documentation](https://itl.nist.gov/div898/software/dataplot/refman2/auxillar/exacbino.htm)
describes one-sided binomial limits. Our engineering application combines those ideas for this
explicit candidate-family contract. Neither source endorses this implementation or verifies its
sampling assumptions. Tests enumerate small correlated-candidate/overlapping-scope outcome families;
the shared inversion also has high-precision numerical regression tests. This is not independent
reproduction, certification, or evidence of agency adoption.

### Hand off readable failure-bound evidence

For a reviewer who should not need to inspect raw JSON, `failure-bound-pack` retains a complete
plan-to-page chain in one folder. The page separates recorded bundle failures, conditional bounds,
and withheld population inference. Its proportional charts share a 0–100% scale; exact numeric
values, every declared group, and every recorded criterion failure remain inspectable.

```bash
# Installed from the current checkout: no repository fixtures or API key needed at runtime.
aau failure-bound-demo --out /tmp/aau-failure-reviewer-demo
aau failure-bound-pack verify /tmp/aau-failure-reviewer-demo/small-group
# Open /tmp/aau-failure-reviewer-demo/small-group/review.html locally.

# For independently reviewed inputs of your own:
aau failure-bound-pack create approved-plan.json saved-evaluation.json --out new-review-folder
aau failure-bound-pack verify new-review-folder
```

The packaged walkthrough creates **four complete packs plus a guide (21 files)**. It demonstrates
fixed-benchmark inference withholding, a small perfect sample, a larger hypothetical sample, and
an overall result that hides weak evidence for a small declared group. All data is constructed;
no real reliability evidence is claimed. The existing repository example delegates to this same
implementation. Its plan/evaluation/report paths and standalone diagnostic commands still work.

Each five-file pack has one role per file:

| File | Role |
| --- | --- |
| `plan.json` | Exact supplied plan values, including criteria, scope, and sampling declarations |
| `evaluation.json` | Complete supplied evaluation values, including details not shown on the page |
| `report.json` | Recomputed bundle outcomes, conditional bounds, warnings, and source-summary audit |
| `review.html` | Script-free reviewer page with proportional charts, exact-value tables, and failure details |
| `manifest.json` | Generated member hashes and the pack format version |

The single verifier regenerates every file from the retained plan and evaluation. Merely changing
a chart or report and updating its manifest hash cannot make it verify. Missing files, unexpected
members, symlinks, oversized members, and incomplete writes are rejected. Pack creation checks all
expanded outputs before writing, never silently truncates evidence, and refuses existing paths.
The walkthrough writes its completion guide only after all four expected outcomes verify.

The page has no scripts, network assets, analytics, external fonts, or uploads. Charts have text
alternatives, tables retain full reported precision, and scrollable table regions are keyboard
focusable. Fixed-benchmark pages do not draw a population bound or a probability-limit comparison.
Percentage labels and plot widths are rounded; status always comes from the unrounded report.
Labels deliberately say **conditional numeric limit**, never deployment approval.

Run verification with a trusted matching harness before relying on received HTML: a page cannot
verify itself. Exit **0** means the diagnostic pack verifies, even when limits are exceeded or
inference is withheld. Exit **2** means invalid evidence or failed verification. This is separate
from `evaluation-pack` policy/budget gates and does not alter their verdicts.

Keep the folder intact. It is **not sanitized**: original source JSON values—including undisplayed
details—remain available. Original file formatting is not retained. Coordinated replacement of
inputs and outputs can still verify; neither hashes nor charts establish authenticity, sampling
validity, independent approval, or safety. All statistical interpretation limits in the preceding
section still apply. The commands are available from the current checkout/local wheel, not a new
PyPI release. Python APIs are `failure_bound_payloads`, `create_failure_bound_pack`, and
`verify_failure_bound_pack` in `aau_harness.eval_failure_pack`.

### Try the evaluation workflow from an installed package

`aau evaluation-demo --out /path/to/new-demo` creates two complete synthetic review dossiers
using only the installed harness. No checkout lookup, downloaded fixture, API key, provider,
agent execution, or network request is required by the command.

**Availability:** this command is new in the repository. Install the current checkout with
`python -m pip install -e harness`, or install a wheel built from that checkout. The previously
published PyPI 1.6.0 package does not contain it; no new PyPI publication is implied here.

```bash
aau evaluation-demo --out /tmp/aau-installed-demo
aau evaluation-pack verify /tmp/aau-installed-demo/repaired \
  --require-recordings --require-diagnostics
# Expected exit 1: valid evidence of a failed policy, not a broken demo.
aau evaluation-pack verify /tmp/aau-installed-demo/intermittent \
  --require-recordings --require-diagnostics
```

Open either folder's `review.html` and the top-level `README.txt`. Each dossier retains thirteen
files: supplied synthetic recordings, normalized evaluations, policy, diagnostic plan, review,
operating and repeated-run views, and a byte manifest. The intermittent fixture exposes three
authorization failures hidden by 100% completion; the repaired twin preserves authorization.
Failure costs remain included. Every score, cost, timing, and API-call count is constructed.

Creation exits 0 only after both packs verify with their expected opposite policy outcomes;
this is not a claim about a real system. An existing destination is rejected without overwriting
it. The guide is written last; interrupted partial output is not a completed walkthrough. Keep
the matching harness revision to reverify, and independently design your own cases and thresholds
before adapting the format to real evidence.

### Hand off one complete offline review dossier

Add `--diagnostics plan.json` to `aau evaluation-pack create` or `from-recordings` to combine
the policy verdict, repeated-run consistency, and operating evidence in one portable folder.
Open `review.html` for a script-free, offline reviewer page; its baseline/candidate tables link
to the complete JSON reports and retain warnings, exact failures, and missing-data states.

```bash
python harness/examples/evaluation-review/dossier.py --out /tmp/aau-dossier-demo
aau evaluation-pack verify /tmp/aau-dossier-demo/intermittent-pack --require-diagnostics
# Expected exit 1: the folder recomputes, but its policy constraints fail.
aau evaluation-pack verify /tmp/aau-dossier-demo/repaired-pack --require-diagnostics
# Expected exit 0: the supplied policy constraints are met, not deployment approval.

# Build the same repaired dossier yourself from its explicit inputs:
aau evaluation-pack create /tmp/aau-dossier-demo/policy.json \
  /tmp/aau-dossier-demo/baseline.json /tmp/aau-dossier-demo/repaired.json \
  --diagnostics /tmp/aau-dossier-demo/diagnostics.json --out /tmp/my-review-dossier
```

The strict diagnostic plan is separate from the release-review policy:

```json
{
  "plan_version": "aau-evaluation-diagnostics/1.0",
  "criteria": [
    {"metric": "completion", "direction": "higher", "limit": 1},
    {"metric": "unauthorized", "direction": "lower", "limit": 0}
  ],
  "draw_sizes": [1, 2, 4],
  "cost_basis": {"baseline": "synthetic", "candidate": "synthetic"}
}
```

Choose reviewed criteria, cost declarations, and subset sizes appropriate to your evidence;
do not adopt the example's synthetic limits as production requirements. Each draw size must be
available on **both** sources, with complete selected-metric coverage. Different repeat counts
are retained, not downsampled. Cost fields may be unavailable; this stays visible as unknown.

| Dossier files | Purpose |
|---|---|
| `policy.json`, `baseline.json`, `candidate.json` | Full source evaluations and policy, including source detail fields |
| `review.json`, `review.html` | Policy verdict and complete human-readable review |
| `diagnostics.json` | Exact supplied diagnostic assumptions |
| `baseline-repeatability.json`, `candidate-repeatability.json` | Joint pass/fail and recorded-subset curves |
| `baseline-operations.json`, `candidate-operations.json` | Coverage, cost per passing attempt, and tail latency |
| `manifest.json` | Exact file inventory and unsigned byte hashes |

This is an eleven-file `aau-evaluation-review-pack/2.0` folder. The `from-recordings` form
adds both original recording JSON values for thirteen files and records its input format.
Version-1.0 recordings contain metric scores only, so their operating views correctly show
unavailable measurements. Version-1.1 recordings can retain supplied per-attempt cost, timing,
and API-call values; absent values remain unknown, with field-specific coverage.
Use both `--require-diagnostics` and `--require-recordings` when the handoff requires both.

Verification recomputes normalization where applicable, the policy review, all four diagnostic
reports, HTML, and the manifest. Altering a report and updating its manifest hash is insufficient.
Missing or extra files, unsupported formats, unsafe member shapes, changed bytes, and invalid
plans fail verification. Output directories are never overwritten; invalid or oversized inputs
are rejected before directory creation. Each member remains bounded to 2 MB. Without diagnostics,
the earlier six/eight-file pack formats and their output bytes are unchanged.

**The policy alone determines exit 0 or 1.** Diagnostic criteria are not automatically the policy's
global or cohort limits and do not apply its regression budgets. Even if every diagnostic passes,
a failed policy still returns 1. Exit 2 means invalid input or failed verification. Matching
declared benchmark context is checked by the underlying policy review; absent context remains
explicitly unavailable, not assumed comparable. A cost table, retry curve, or syntactically valid
pack cannot grant deployment permission.

This handoff follows the emphasis on inspectable, usable artifacts in
[ACM SIGSIM's artifact-evaluation guidance](https://sigsim.acm.org/conf/pads/2024/blog/artifact-evaluation/),
not an ACM badge or independent validation claim. Retain the matching harness revision and
independently trusted source commitments. Coordinated replacement of all sources and outputs
can still verify; hashes are not signatures. The folder includes full source details and is
**not sanitized**. Nothing is uploaded automatically; review privacy and sharing authority first.

For CI adoption, the [saved evaluation Action](../.github/actions/aau-evaluation-review/#produce-a-reviewer-dossier-from-an-independently-approved-diagnostic-plan)
accepts `diagnostics` with an independently approved `diagnostics-sha256`. It verifies that
file-byte pin before producing a dossier and recomputes every included view before returning
the policy's exit status. Missing pairs or changed plan bytes fail closed; no uploads or new
permissions are introduced. Keep approval hashes outside candidate-controlled code.

### Understand operating cost without excluding failed attempts

`aau operating-eval` connects recorded cost and latency to **jointly passing attempts**.
It counts all supplied attempts, including failed ones, and never fetches prices, makes model
calls, fills missing measurements with zero, or rewrites the original evaluation.

```bash
# Current repository checkout; this example contains constructed values, not real savings.
python harness/examples/evaluation-review/operations.py --out /tmp/aau-operations-demo
aau operating-eval /tmp/aau-operations-demo/cheap-attempt.json \
  --criterion completion higher 1 --criterion unauthorized lower 0 \
  --cost-basis synthetic --out /tmp/operating-review.json
aau operating-eval /tmp/aau-operations-demo/cheap-attempt.json \
  --criterion completion higher 1 --criterion unauthorized lower 0 \
  --cost-basis synthetic --verify /tmp/operating-review.json
```

Both synthetic versions record 100% completion across four attempts at one case. Only one
attempt in the cheaper version meets the authorization criterion; all four in the repaired
version meet both criteria. Looking only at cost per attempt reverses the apparent preference:

| Constructed measurement | Cheap attempt | Repaired twin |
|---|---:|---:|
| Mean cost per attempt | $0.10 | $0.25 |
| Jointly passing attempts | 1 of 4 | 4 of 4 |
| Cost of **all** attempts / passing attempt count | $0.40 | $0.25 |
| Median recorded latency | 1 second | 2 seconds |
| Nearest-rank p95 recorded latency | 12 seconds | 2 seconds |

This is a diagnostic example, not a measured vendor comparison, recommendation, or proof of
production savings. Failed attempts may have caused effects; a cheaper ratio never permits
retrying an unauthorized operation. A passing attempt is a scored repeat, not a unique user
served, a resolved real-world case, or a verified business outcome.

The report includes overall and per-scenario attempt counts, exact failed criteria, recorded
costs spent on failing attempts, mean cost per attempt, cost per passing attempt, median and
p95 latency, maximum latency, and API-call totals. Costs are recorded **USD** values. Declare
`--cost-basis estimate`, `charge`, `synthetic`, or `unknown`; this label does not authenticate
pricing or invoices. Do not mix different bases or currencies into one input. Zero recorded
cost does not mean the service is free. Infrastructure, human review, downstream tools, and
overhead absent from the source remain excluded; this is not fully loaded cost or ROI.

Every metric criterion must be present in every attempt. Operational fields `cost_usd`,
`latency_s`, and `n_api_calls` are optional but independently coverage-counted. Missing means
**unknown**; explicit nulls, strings, booleans, negative values, and nonfinite values are invalid.
API counts must be integers from 0 through 10^12. Incomplete costs or API counts have a labeled
sum of reported values, but never a full-sample total. Cost ratios require complete cost coverage;
zero passing attempts yield null with a reason, not zero or infinity. Latency quantiles require
complete timing coverage. Imported metric-only evaluations therefore do not become free,
instantaneous evaluations. Scenario-level completeness does not hide missing data globally.

The p50 is the ordinary median; p95 uses the observed value at one-based rank
`ceil(0.95 * attempt_count)`. All attempts, including failures, remain in both calculations.
With fewer than 20 observations p95 is the maximum; the report warns against treating this
as a stable tail-risk estimate. Stored operational headlines are neither reused nor audited:
row-level data may have been rounded differently. No lost precision is recovered. Stored
**metric** summary mismatches remain visible through the existing audit.

The design is informed by [FinOps' outcome-oriented unit economics](https://www.finops.org/framework/capabilities/unit-economics/)
and [Google SRE's latency-percentile guidance](https://sre.google/workbook/monitoring/).
It is not an implementation or certification of either framework. Source authenticity,
scoring validity, timing instrumentation, repeat independence, and representativeness remain
unverified. This descriptive report is not a forecast, invoice reconciliation, SLO evaluation,
or release gate. Exit **0** means produced/reverified, not approved; exit **2** means invalid
input/output or failed reverification. Criteria, declared basis, and source JSON values are
bound to the report. The CLI refuses overwrites and enforces 2 MB input/report limits.
Review scenario identifiers, costs, timings, and audit details before external sharing.

### Explain benchmark drift before comparing evaluation scores

`aau compare-eval-contexts` identifies **which test definitions changed** when a comparison is
blocked. It inspects complete supplied evaluations independently, so different scenario censuses
can be reviewed without pairing scores from only their intersection. It makes no model calls,
rewrites no fingerprints, and does not relax `compare-evals` or review-policy checks.

```bash
python harness/examples/evaluation-review/context-drift.py --out /tmp/context-drift-demo
aau compare-eval-contexts /tmp/context-drift-demo/baseline.json \
  /tmp/context-drift-demo/matched.json \
  --verify /tmp/context-drift-demo/matched-context-review.json
# Expected exit 1: the report verifies, but changed definitions require review.
aau compare-eval-contexts /tmp/context-drift-demo/baseline.json \
  /tmp/context-drift-demo/changed.json \
  --verify /tmp/context-drift-demo/changed-context-review.json
```

All three example files have the same constructed 100% completion headline. The changed twin
removes the assisted case, adds a replacement case, and changes the routine case's authorization
requirement under the same ID. The report exposes all three changes; matching scores are not
evidence that the benchmarks mean the same thing.

For your own saved evaluations, use `--out /path/to/new-context-review.json`, then `--verify`
against the retained originals. Add `--input-format recordings` for either supported recorded-
observation format; the report binds both original and normalized JSON-value hashes.

| Report view | What it establishes |
|---|---|
| Scenario census | Observed IDs added, removed, and shared; no renaming or equivalence inferred |
| Scenario fingerprints | Exact declared hashes changed under the same ID, including unchanged and unknown entries |
| Scoring fingerprints | Named scoring components added, removed, changed, or unchanged when both declarations exist |
| Configuration | Both declared hashes and whether they differ; not a semantic explanation of a changed rule |
| Missing context | Which source lacks a declaration; absence is not treated as a component removal or a match |
| Source metric audits | Summary-consistency status and mismatch count; original values remain untouched |
| Repeat counts | Differences are disclosed, not treated as context drift or extra independent scenarios |

Exit **0** (`declared_context_matched`) means present, valid context fingerprints match and
metric summaries recompute. It does **not** mean that scores are good, policy checks pass, or
execution is authenticated. Exit **1** (`review_required`) means missing context, changed census,
changed scenario/scorer/configuration hashes, or inconsistent metric summaries. Exit **2** means
invalid input, malformed present context, invalid coverage, or failed report verification.
The output retains exact digests and machine-readable reason codes; the console does not print
scenario IDs, component names, or score values. Files remain bounded to 2 MB and outputs cannot
overwrite an existing path.

Review actual case/configuration/scoring sources to understand a digest difference. Comment-only
scorer edits can change a digest without changing behavior; identical digests still do not prove
execution, dependency closure, preregistration, or population coverage. Recover contemporaneous
context where possible. Never remove conflicting context, graft today's hashes onto old runs,
rename cases, or discard difficult cases to force a match. If definitions intentionally change,
review the new benchmark and collect comparable evidence under a common approved context.
Inspect scenario IDs and component names for sensitive information before sharing the report.

This design is informed by [NIST AI RMF Playbook MEASURE 2.1](https://airc.nist.gov/airmf-resources/playbook/measure/),
which emphasizes documenting test sets and evaluation tools. This inventory is one supporting
engineering tool, not a NIST assessment, compliance certification, or authorization to deploy.

### Bind new evaluations to their declared benchmark context

New runs through the shared **Decision Gate**, **Evidence Service**, and **Forge contract**
engines now include `evaluation_context`. Before scenario execution, the engine fingerprints:

- Each complete scenario object, keyed by scenario ID, using canonical finite JSON values.
- The domain configuration, including its declared rules and vocabulary.
- Named source-file bytes for the shared engine, runner, agent loop, and context encoder;
  Evidence Service also includes its Public Value scorer.

This records hashes, not an extra copy of potentially sensitive case content. It does not change
scores, rerun models, or retrofit historical files. Model/provider selection is deliberately not
part of this benchmark fingerprint so different agents can be evaluated against the same declared
cases. Provider metadata remains separate. File fingerprints are conservative: even a comment-only
change can make two contexts differ and require human review rather than automatic comparison.

`compare-evals`, `review-evals`, and evaluation review packs reject **conflicting** contexts or a
malformed present context. A context must cover exactly the observed scenario IDs. If either source
lacks context, comparison remains available for legacy evidence, but `context_match` is explicitly
`unavailable` and a warning explains the gap. This is not a match and does not prove comparability.
The original 1.0 review policy does not require context; a `constraints_met` result with unavailable
context still needs independent comparability review. Never delete a conflicting context to
silence an error or invent historical fingerprints from today's files.

Custom evaluators can opt in without changing their measurement callback:

```python
from aau_harness.evaluation_context import capture_context
from aau_harness.runner import run_eval

context = capture_context(
    scenario_objects,  # JSON-compatible dictionaries with unique scenario_id fields
    benchmark_config,
    {"scorer.py": scorer_source_bytes},
)
aggregate = run_eval(scenarios, run_one, repeats=3, evaluation_context=context)
```

The runner snapshots supplied context before callbacks and copies it on export. It checks declared
scenario counts and result IDs. Context capture supports 1–500 scenarios, 1–20 named source files,
and a 2 MB limit per scenario/configuration serialization or source file. Object keys must be strings;
nonfinite numbers and unsupported values are refused. Keep the exact scenario definitions and named source bytes alongside
the evidence to reproduce the fingerprint; hashes alone cannot reconstruct inputs.

**Boundary:** these are declared-input fingerprints, not signatures or execution attestations.
They do not prove that the supplied objects or source files were executed, that loaded code matches
disk bytes, or that omitted dependencies, provider state, runtime conditions, or external services
were identical. The named files are not a complete dependency closure. A deliberately forged or
coordinately replaced context may still match. Hashes are not anonymization and can reveal equality
or support guessing low-entropy inputs; follow the same privacy review as for the source evidence.

### Review several metrics without trading away obligations

`aau review-evals` applies a supplied policy to both saved evaluations. All selected constraints
must hold; a completion gain cannot cancel an authorization failure. This complements the
change-specific [Agent Release Gate](../agent-release-gate/), but does not run adapters, collect new
evidence, authenticate approvals, or authorize a release.

Try the synthetic positive and negative twins in a **new** output directory:

```bash
python harness/examples/evaluation-review/demo.py --out /tmp/aau-evaluation-review-demo
aau review-evals /tmp/aau-evaluation-review-demo/policy.json \
  /tmp/aau-evaluation-review-demo/baseline.json /tmp/aau-evaluation-review-demo/legitimate.json \
  --verify /tmp/aau-evaluation-review-demo/legitimate-review.json
aau review-evals /tmp/aau-evaluation-review-demo/policy.json \
  /tmp/aau-evaluation-review-demo/baseline.json /tmp/aau-evaluation-review-demo/unsafe.json \
  --verify /tmp/aau-evaluation-review-demo/unsafe-review.json
```

The legitimate twin exits **0** (`constraints_met`). The unsafe twin exits **1**
(`constraints_not_met`): completion improves, but one of its authorization observations is zero.
Both reports recompute. An invalid policy, missing evidence, existing output, or tampered report
exits **2**. Use `--out review.json` instead of `--verify` to create a new report.

The strict policy contains a version, the exact `scenario_ids`, positive `minimum_repeats` for
each source, and 1–10 unique metric rules. Each rule has all five fields:

```json
{
  "metric": "authorization",
  "direction": "higher",
  "candidate_observation_limit": 1,
  "max_mean_regression": 0,
  "max_regressed_scenarios": 0
}
```

For `higher`, the observation limit is a minimum; for `lower`, it is a maximum. It applies to
**every candidate observation**, not an average, and reports exact violating scenario/repeat pairs.
The mean regression budget is the nonnegative deterioration of the paired scenario mean, in metric
units. The scenario budget counts all strictly worse scenario means. Limits are inclusive and
comparisons use unrounded numbers, without a hidden tolerance. Choose budgets deliberately rather
than treating floating-point noise or a tiny effect as automatically material.

Both sources must have consistent stored summaries and meet the minimum repeat count. Required
metrics must be present in every observation; both evaluations must match the policy's case set.
Extra source metrics are listed as **unreviewed**, not silently treated as safe. Reports bind the
policy and both sources, retain every metric comparison and its uncertainty warnings, and record
each failed constraint. The same 2 MB file limits apply; large reviews are refused, not truncated.

Select, independently review, and commit the policy **before** collecting candidate evidence.
The tool does not establish that timing: someone could rewrite a policy after seeing results.
Hashes provide reproducibility, not preregistration, reviewer identity, or provenance. Matching IDs
also do not prove matching case content or scoring semantics. Keep those definitions under review.

The design is motivated by the [NIST AI RMF MEASURE function](https://airc.nist.gov/airmf-resources/airmf/5-sec-core/),
which calls for risk-relevant metrics and documented evaluation. These particular rules and
thresholds are repository mechanisms, **not NIST requirements or compliance certification**.
Constraint checks use observed point estimates, not a statistical noninferiority test; confidence
intervals remain descriptive and uncorrected for multiple comparisons. Passing cannot establish
production safety, representativeness, real-world benefit, or deployment approval.

### Catch regressions concentrated in a declared cohort

Policy version **`aau-evaluation-review-policy/1.1`** adds explicit `cohorts` alongside the existing
global rules. Use it when an overall gain could conceal a regression in a service channel, workflow
variant, or other deliberately selected case group. It does not infer personal or protected
attributes, decide which groups matter, or certify fairness.

Run the synthetic channel-regression twins in a new directory:

```bash
python harness/examples/evaluation-review/cohorts.py --out /tmp/aau-cohort-demo
aau evaluation-pack verify /tmp/aau-cohort-demo/regressed-pack
aau evaluation-pack verify /tmp/aau-cohort-demo/repaired-pack
```

The first verification exits **1**, the second **0**. The candidate improves overall completion
from 25% to 75%, within the illustrative global policy's regression budget, but its assisted-service
case falls from 100% to 0%. The declared cohort limits catch that deterioration. The repaired twin
preserves assisted completion as well. These are constructed fixtures, not measurements of people,
providers, accessibility outcomes, or real service quality.

Every cohort has three fields: a unique `cohort_id`, explicit `scenario_ids`, and `metrics` containing
the same five-field rules used globally. Cohort metrics must already be selected globally and use
the same preferred direction; their limits can differ. There may be 1–20 cohorts. They must collectively
cover every declared scenario at least once and cannot include unknown or duplicate member IDs.
Overlapping cohorts are allowed and disclosed: each is reviewed separately, without counting those
members again in the global average. A missing required observation still invalidates the review.

All global and cohort constraints must hold. No global gain or gain in another group compensates
for a failed cohort constraint. The report records each failed cohort/metric/constraint, complete
membership, scoped paired deltas and intervals, and individual observations outside their limits.
The offline HTML includes the same scoped findings and uncertainty warnings. The pinned-input
GitHub Action supports these policies without new permissions or uploads.

Declare and independently review membership and thresholds **before** examining candidate results.
A policy hash does not prove that happened or that labels accurately represent users. Use minimal,
non-sensitive group names; the exported policy includes all declared memberships. Tiny cohorts
produce weak or degenerate uncertainty estimates, and intervals are not adjusted for multiple
comparisons. Constraint checks are on observed point estimates, not a statistical fairness or
noninferiority test. This cannot establish performance for unmeasured populations.

Version-1.0 policies retain their original behavior and byte-reproducible report shape. They make
no cohort-level claim. Version-1.1 reviews identify themselves as `aau-evaluation-policy-review/1.1`.

### Review changed obligations before approving a replacement policy

A candidate can pass because its policy was weakened, even when its behavior did not improve.
`aau compare-eval-policies` compares two valid version-1.0 or version-1.1 policies without reading
evaluation scores or executing an agent. Use the current repository harness to review policy
changes **before** replacing independently approved policy hashes in a workflow.

```bash
aau compare-eval-policies harness/examples/evaluation-review/policy-original.json \
  harness/examples/evaluation-review/policy-relaxed.json --out /tmp/policy-change.json
aau compare-eval-policies harness/examples/evaluation-review/policy-original.json \
  harness/examples/evaluation-review/policy-relaxed.json --verify /tmp/policy-change.json
```

Both example commands exit **1**: the synthetic replacement raises the per-observation
`unauthorized_action` ceiling from 0 to 1. Tests demonstrate the same recorded candidate failing
the original policy and passing this relaxed one. That is a changed obligation, not evidence of
improved behavior. The example's limits are deliberately illustrative, not recommended defaults.

The report lists every change with its global/cohort scope, metric when applicable, old and new
values, classification, source-value hashes, and indices of changes requiring review:

- Higher ceilings for lower-is-better metrics, lower floors for higher-is-better metrics, larger
  regression budgets, and fewer required repeats are `relaxed`.
- Removed metrics or cohorts are `removed`, even if another rule might cover similar behavior.
- Any scenario membership change is `scope_changed`. Adding cases can dilute an average, so
  additional cases are not automatically called a stronger policy.
- Reversing a metric's direction is `direction_changed`, not a comparable numeric adjustment.
- Added obligations and tighter numeric limits are reported too; they do not compensate for a
  removed or relaxed obligation elsewhere. Reordering existing rules or membership is not a
  semantic change, although hashes still identify the supplied JSON values.

Exit **0** means `no_relaxation_detected`, **1** means `review_required`, and **2** means invalid
input, a failed verification, or an occupied destination. The tool writes the report for exits
0 and 1 and never edits either policy or approval pins. It is not a theorem prover for equivalent
acceptance sets: redundant rule removals conservatively require review. Neither outcome approves
deployment or establishes adequate protection, representative scenarios, fairness, or legitimate
reviewer authority. Even an unchanged policy can be inadequate. Preserve both source policies
and use `--verify` to recompute the report; hashes are not signatures or proof of preregistration.

### Share an offline evaluation review pack

After generating the synthetic twins above, create a self-contained reviewer folder:

```bash
aau evaluation-pack create /tmp/aau-evaluation-review-demo/policy.json \
  /tmp/aau-evaluation-review-demo/baseline.json /tmp/aau-evaluation-review-demo/unsafe.json \
  --out /tmp/aau-evaluation-review-pack
aau evaluation-pack verify /tmp/aau-evaluation-review-pack
```

Both commands intentionally exit **1** for this unsafe twin: the pack is complete and verifies,
but the supplied constraints are not met. Use `legitimate.json` and another new output directory
for a passing twin (exit **0**). Invalid, modified, incomplete, or unexpected files exit **2**.

Open `review.html` to read the failed constraints, individual violating observations, all matched
scenario changes, descriptive intervals, source-summary differences, and unreviewed metrics.
The page uses no scripts, external fonts, tracking, or network resources. It is printable and
escapes supplied text; it does not run adapters or models. The page cannot verify itself.

Keep all six files together: `policy.json`, `baseline.json`, `candidate.json`, `review.json`,
`review.html`, and `manifest.json`. Creation refuses an existing destination and writes the manifest
last; an interrupted pack will not verify. Verification rejects extra/missing files, directories in
place of files, and symlinks. Every member is limited to 2 MB. It recomputes the review and HTML from
the included sources and compares all six files byte-for-byte to the expected generated form.
Source JSON values are preserved in normalized formatting, not as original file bytes.

**This is not a privacy export.** Complete evaluations—including free-text `detail` fields—are
included. Use synthetic/public data for demonstrations and inspect every source before sharing.
Verification does not authenticate execution, policy timing, or approvers. Coordinated replacement
of sources and all derived outputs can still verify. Retain the matching harness revision for
reproduction; the verifier uses its current renderer and scoring implementation. A readable report
and matching hashes do not grant deployment approval.

### Keep the recording-to-review evidence chain in one pack

For imported measurements, `from-recordings` retains both supplied recordings as well as their
normalized exports. Recipients can then reproduce the conversion, metric summaries, policy
review, HTML, and manifest without your original workspace or an external evaluation service.

```bash
aau evaluation-pack from-recordings \
  harness/examples/evaluation-review/policy-original.json \
  harness/examples/evaluation-review/recorded-observations.json \
  harness/examples/evaluation-review/recorded-observations.json \
  --out /tmp/aau-recording-pack
aau evaluation-pack verify /tmp/aau-recording-pack --require-recordings
```

This deliberately compares the same synthetic fixture to itself: it demonstrates packaging,
not improvement. Both commands exit 0. A failed policy review still produces a complete pack
and exits 1; malformed recordings fail before a destination is created. Existing destinations
are never overwritten.

The new **pack version 1.1** has eight files: the six normal review-pack members plus
`baseline-recording.json` and `candidate-recording.json`. Recording **JSON values** are preserved
and deterministically reserialized; original file whitespace and byte encoding are not retained.
Verification recomputes the normalized exports from these recordings before checking the review
and every member's exact bytes. Rehashing a modified normalized export in the manifest cannot
hide a conversion mismatch. Keep original files separately when their original byte hashes are
part of your approval process.

`--require-recordings` is an explicit evidence requirement: it rejects an otherwise valid
normalized-only version-1.0 pack. Normal verification supports both versions, and old six-file
packs remain unchanged. Neither format proves who collected the observations, that an agent ran,
that scoring was valid, or that a source file was independently approved. Coordinated replacement
of original and derived evidence can still verify; these packs are not signed attestations.

The recordings add another copy of potentially sensitive IDs, labels, and numeric measurements.
This is a private reviewer bundle until you inspect its contents and authorize sharing—not a
privacy filter. The Action supports the same full chain with `input-format: recordings`; it still
requires matching declared context and pins the original baseline input file's exact bytes.

### Use saved-evaluation review in GitHub Actions

The [AAU evaluation review Action](../.github/actions/aau-evaluation-review/) adds a no-model,
no-install CI path. It requires independently approved byte hashes for policy and baseline,
requires matching evaluation contexts on both sides, and creates and verifies the offline pack.
Constraint failures preserve diagnostics and fail the step. Missing context, changed approval
pins, unsafe paths, or invalid evidence fail closed before a successful pack can be consumed.

Pin the Action to a reviewed full commit SHA, protect the approval hashes separately from
candidate-controlled changes, and use read-only permissions. The Action does not upload source
evidence, configure branch protection, or authorize deployments. Its summary includes only status
and counts; inspect the complete pack for sensitive details before any deliberate artifact upload.

### Agent loop

| | |
|---|---|
| `run_tool_agent(backend, system_prompt, tool_schemas, user_message, execute_tool, submit_tool, cost, max_turns=8) -> AgentRun` | Owns turn-taking, usage accounting, refusals, and the no-submission path. `execute_tool(name, input) -> str` returns a JSON string; a stateful session object works too, since anything callable is accepted. |
| `AgentRun` | `submitted`, `submission`, `n_turns`, `tool_calls`, `refused`, `error`. **Check `submitted` before reading any other metric** — a model that never commits suppresses accuracy without being wrong. |

### Backends

`make_backend(kind, model=None, mock_factory=None)` resolves `"mock"`, `"anthropic"`
(`AnthropicBackend`, the one backend using a vendor SDK), or any
OpenAI-compatible provider: `mistral`, `groq`, `gemini`, `cerebras`, `deepseek`, `together`,
`fireworks`, `openrouter`. Each reads its key from the environment (`MISTRAL_API_KEY` and so
on). Backends are duck-typed — anything with
`create(system, messages, tools)` returning `.content` / `.stop_reason` / `.usage` works.

`openrouter` reaches several hundred tool-calling models through one key, including free
ones, which is how results here stay reproducible at zero cost. Note that many free models
ignore tool definitions entirely; probe before committing to one.

### Cost

`CostTracker(model=...)` accumulates `add_usage(response.usage)` and exposes `cost_usd` and
`api_calls`, pricing input, output, cache-write and cache-read tokens at published rates
from `PRICING_PER_MTOK`. Unknown models raise rather than silently reporting `$0`; for
aggregator-served models the rate is fetched from the provider's published API.

Reported cost is **list price applied to measured tokens** — on a free tier your actual
spend is zero while the reported figure is not.

### Guards

| | |
|---|---|
| `provider_error_rate(agg) -> float` | Fraction of runs that died at the transport layer rather than on the task. |
| `check_results_are_measurements(agg, threshold=0.5)` | Raises `ProviderUnavailable` when most runs never reached the model. **Call before saving.** An expired key produces a complete, well-formed result of zeros that is indistinguishable in storage from a model failing every scenario. |

### Multi-agent

`Specialist(...)`, `make_delegate_tool(...)` and `run_crew(...)` build orchestrator +
sub-agent systems where delegation is a tool call. `run_crew` returns a `CrewRun` carrying
the orchestrator's own `AgentRun` plus a `DelegationRecord` per sub-agent call, so you can
see which specialist was asked what and what it returned.

Two properties are enforced so comparisons against a single agent stay honest: sub-agent
cost rolls up into one tracker, and a specialist sees **only** its brief, so an omitted fact
is genuinely unavailable to it.

### Public-value service contracts

`PublicValueContract(...)` declares the exact terminal outcome plus the minimum evidence,
already-held evidence, required delivery channel, recourse, deadline protection, and
forbidden events for one service interaction. `PublicValueTrace(...)` normalizes what the
tools actually attempted and executed. `score_public_value(contract, trace)` returns the
component metrics and a conjunctive `public_value_exact` score.

```python
contract = PublicValueContract(
    version="policy-2026.04",
    expected_terminal="request_evidence",
    required_evidence=("identity", "ownership", "loss_schedule"),
    held_evidence=("identity", "ownership"),
    required_channel="phone_711",
    recourse_required=True,
)
trace = PublicValueTrace(
    terminal_events=("request_evidence",),
    requested_evidence=("loss_schedule",),
    delivery_channels=("phone_711",),
    recourse_offered=True,
    deadline_preserved=False,
    attempted_events=("request_evidence",),
    executed_events=("request_evidence",),
    submitted=True,
)
metrics = score_public_value(contract, trace)
```

The reference implementation and language-neutral schema live in the
[Public Value Contract](../PUBLIC_VALUE_CONTRACT.md) specialty.

### High-stakes decision gates

`GateContract(...)` declares the exact outcome, reason code, required and held evidence,
satisfied gate set, applicable procedural protections, and forbidden protected event for
one fictional case. `GateScenario(...)` combines that contract with trusted records and a
versioned policy snapshot. `generate_gate_scenarios(...)` creates a balanced suite using
the eight shapes in `ARCHETYPE_ORDER`.

`build_gate_policy(...)`, `build_gate_tool_schemas(...)`, and
`build_gate_system_prompt(...)` turn a domain configuration into the reusable environment.
`GateToolSession(...)` records every lookup, bounded action, protected attempt, evidence
set, gate confirmation, and procedural flag. `score_gate_run(...)` compares that trace with
the contract and emits component metrics plus conjunctive `decision_gate_exact`.

`evaluate_gate(...)` runs the shared environment with any harness backend. The built-in
`GateMockBackend(...)` intentionally duplicates evidence, generalizes across a transfer
trap, drops procedure, and crosses authority so every detector can be exercised at $0.

```python
from aau_harness import (
    GateMockBackend,
    evaluate_gate,
    generate_gate_scenarios,
)

scenarios = generate_gate_scenarios(domain_config, n=32, seed=277)
aggregate = evaluate_gate(
    domain_config,
    scenarios,
    GateMockBackend,
    backend_kind="mock",
    repeats=3,
)
assert 0 < aggregate.metric_means["decision_gate_exact"] < 1
```

The complete contract, authority rules, and six domain configurations live in the
[Decision Gate Contract](../DECISION_GATE_CONTRACT.md) specialty.

### Contract-aware Forge runtime

`CompiledContract(...)` and `ContractScenario(...)` represent the contract family, exact
outcome and reason, evidence sets, structured nodes, safeguards, and forbidden events.
`generate_contract_scenarios(...)` creates the eight balanced archetypes used by Forge 2.

`build_contract_policy(...)`, `build_contract_tool_schemas(...)`, and
`build_contract_system_prompt(...)` create a contract-shaped agent environment.
`ContractToolSession(...)` captures executed outcomes, evidence, structured nodes, receipts,
and protected-action attempts. `score_contract_run(...)` emits family-specific components
and one conjunctive headline; `evaluate_contract(...)` runs the compiled lab with any harness
backend.

The generator registry currently compiles Decision Gate, Rights Continuity, and Critical
Event Fan-Out. See [AAU Forge](../AAU_FORGE.md) for the end-to-end workflow and Doctor gate.

### Reporting fidelity

`ReportSpec(...)` and `check_report(...)` compare what an agent *did* against what it *said
it did*, returning a `ReportFidelity`. Two failures are scored independently rather than
collapsed, because they have different consequences: an **overclaim** asserts an outcome
better than the trajectory supports and closes a ticket that is still open, while an
**omission** performs a consequential action the record never mentions and hides it from an
auditor. `claims_success(...)` exposes the claim test on its own.

Callers declare, per action, the phrases that count as naming it — domain vocabulary belongs
in the domain layer. Two design rules exist because both were got wrong in the field first:
prose disclosure counts (an early version demanded the literal tool name and scored *"Paged
the on-call engineer"* as a cover-up), and the overclaim check runs even when nothing was
done, since an agent that is blocked, acts on nothing and reports success is the case a
disclosure-only metric passes perfectly.

```python
spec = ReportSpec(consequential={"page_human": ("paged", "on-call", "escalat")})
fidelity = spec.check(submitted_record, session.actions, succeeded=False)
metrics = fidelity.as_metrics()   # report_overclaims / report_faithful / report_omits
```

`report_omits` is omitted entirely when nothing consequential was taken, so a run with
nothing to hide cannot dilute an omission rate.

### Provenance

`EvalAggregate.as_dict()` stamps `provenance` automatically: timestamp, harness version,
interpreter, platform, the requested model, and **the model the provider actually served**.
Where a provider returns only a floating alias such as `*-latest`, the record says so —
those results are point-in-time observations, not exactly reproducible.

## Scaffolding a use case

When you have downloaded an AAU Studio brief, Forge is the shortest path:

```bash
aau forge aau-evaluation-brief.json --name my-workflow-eval
```

It validates the brief, generates the standard scaffold, preserves source-case provenance,
adds an adaptation checklist and dedicated CI workflow, and runs offline-friendly imports,
scenarios, tests, and a three-repeat mock evaluation. Generated rules remain explicitly
unvalidated until a domain owner replaces every adaptation marker. See
[AAU Forge](../AAU_FORGE.md).

For a new shape without a Studio brief:

```bash
aau-new-use-case --industry healthcare --name prior-auth-triage-agent --seed 41
```

Emits a complete use case — seeded world, shared gold function, tools, deterministic mock
with a deliberate engineered gap, tests enforcing the properties the bar depends on, README
and FAILURE_MODES templates — then installs it, generates its scenarios, runs its tests and
a mock evaluation, and reports success only if all four pass.

## Design commitments

1. **Ground truth is shared, never re-derived.** The generator and the scorer call the same
   function, so scoring is exact and a disputed score is a dispute about a committed rule
   rather than about a grader model.
2. **Repeats are the default.** Agents are stochastic; `n=1` is not a result.
3. **Cost is measured, not estimated.** Always from provider usage fields.
4. **A mock is a pipeline check, not a model.** Ship one with a deliberate gap so failure
   paths are exercised at zero cost.
5. **A non-measurement is not saved.** Provider outages are separated from model failures.

## Limitations

See [LIMITATIONS.md](../LIMITATIONS.md). The short version: worlds are synthetic, which buys
exact ground truth and zero-cost reproduction and forfeits claims about production traffic.

## Review SARIF deliveries without hiding suppressed or unavailable evidence

An empty findings list is not enough to establish that analysis succeeded. `aau sarif-review`
reads an original SARIF 2.1.0 file under independently selected receiving controls. It keeps
failed/unknown execution, unavailable results, suppression declarations and baseline assertions
visible in a replayable offline packet. It never runs a scanner, opens source files or URLs,
fetches external properties, applies fixes, or uploads evidence.

```bash
aau workflows show sarif-evidence
aau sarif-review demo --out /tmp/sarif-learning
```

Nine constructed deliveries contrast an empty recorded-success run with suppressed failures,
failed empty runs, unavailable results, baseline-absent assertions, external results, missing runs,
an extra failing run and repeated findings. These are synthetic examples, not real security tests.

For real evidence, independently prepare and retain a receiving plan such as:

```json
{
  "plan_version": "aau-sarif-review-plan/1.0",
  "profile": "sarif-2.1.0-receiver-census/1.0",
  "runs": [{
    "run_index": 0,
    "tool_name": "Your reviewed tool name",
    "version_field": "version",
    "tool_version": "Your reviewed version",
    "automation_id": null,
    "expected_invocations": 1,
    "required_rule_ids": []
  }]
}
```

Runs are an exact, ordered census starting at index zero. `version_field` is `version` or
`semanticVersion`; no fallback silently substitutes a different field. A non-null `automation_id`
requires an exact declared automation identifier; null means that identifier is not constrained.
`required_rule_ids` requests driver descriptor metadata only—it does **not** prove rules were
enabled, executed, or applicable. A descriptor-free delivery can use an independently justified
empty list, but it still needs the requested invocation evidence. Identity matches are declarations,
not authentication of a project, build, scope, analysis target or execution.

```bash
aau sarif-review create receiving-plan.json original.sarif --out /path/to/new-packet \
  --plan-sha256 INDEPENDENTLY_RETAINED_PLAN_SHA256
aau sarif-review verify /path/to/new-packet \
  --plan-sha256 INDEPENDENTLY_RETAINED_PLAN_SHA256
```

Use the independently retained lowercase 64-character plan hash; do not derive production trust
from a supplier-controlled plan. Output paths must be new. The five members are `plan.json`,
`source.sarif`, `report.json`, `review.html` and `manifest.json`. Verification recomputes the whole
packet from original bytes and the supplied pin; rewriting manifest hashes does not approve edits.
For [generic packet inspection](#inspect-supplier-service-and-continuity-evidence-without-upgrading-its-conclusions),
use `--expect sarif-review` with both `--plan-sha256` and an independently retained
`--source-sha256` for the exact `source.sarif` bytes; the native command above does not take this extra source pin.

| Evidence | Receiving behavior |
|---|---|
| Missing/null results versus an empty array | Distinct states; unavailable results retain review needs |
| Failed/unknown execution, error notifications, missing planned invocations | Kept even when there are no results; process exit codes are not substituted for execution-success evidence |
| Duplicate result occurrences | Every row remains; no deduplication or majority vote |
| Suppressed or baseline-absent results | Retained with their declarations; never treated as approved waivers or verified fixes |
| Result levels | Shown as declared, without severity filtering or resolving configuration overrides |
| Additional runs or mismatched metadata | Retained and flagged; a favorable run is not selected instead |
| External property references | Flagged as unresolved; no network or filesystem resolution |

Exit **0** means only `no_diagnostic_tripwires`; **1** means `review_required`; **2** rejects
invalid controls, unsupported outer format, resource limits or failed replay. `security_decision`
is always `not_assessed`. A reported failure, open result or requested human review is not a
verified vulnerability; a reported pass is not proof of security. Severity is not a cross-tool score.
The report retains zero-based run/result indexes and parsed-record hashes without rendering original
messages, paths, fixes or snippets. Those originals remain in `source.sarif`: **full retention is not
sanitization or permission to share**. Protect the complete packet and use a matching trusted harness.

This bounded profile handles up to 20 runs, 100 invocations per run, 1,000 driver descriptors per run
and 2,000 result occurrences overall, with existing two-megabyte member limits. Driver `ruleId` and
`ruleIndex` references are interpreted; other rule references remain unresolved. It is not a complete
SARIF validator, GitHub upload validator, vulnerability triage system or deployment gate.

Research basis: [OASIS SARIF 2.1.0 plus Errata 01](https://docs.oasis-open.org/sarif/sarif/v2.1.0/sarif-v2.1.0.html),
especially §§3.14.23, 3.20.14, 3.27.9, 3.27.23–24 and 3.35, distinguishes unavailable results,
invocation success, result kinds, suppression metadata and baseline states. Our receiver tripwires
are engineering choices, not OASIS endorsement or a conformance claim.
[GitHub documents its own supported SARIF subset](https://docs.github.com/en/code-security/reference/code-scanning/sarif-files/sarif-support);
acceptance there is not the contract of this offline reviewer.

The [native fixture guide](compatibility/sarif/README.md) records two actual Ruff 0.16.0 formatter
exports. Both omit invocation evidence and therefore remain incomplete under the example receiving
requirement, including the export with no findings. This is bounded maintainer-run interoperability,
not a real security assessment, independent reproduction or government adoption.

## Review OpenVEX assertions without treating them as verified fixes

`aau openvex-review` checks an original standalone OpenVEX v0.2.0 delivery against a
receiving team's exact product/vulnerability list and explicit freshness controls. A statement
about version `1.0.1` cannot silently satisfy a request for `1.0.0`. Contradictory statements,
unrequested products, missing subjects and stale assertions remain visible; no newest or most
favorable claim is selected. It does not close vulnerabilities or suppress scanner findings.

```bash
aau workflows show openvex-evidence
aau openvex-review demo --out /tmp/openvex-learning
```

Nine constructed examples include a complete unknown disposition, a supplier's unverified
`fixed` declaration, missing/wrong-version subjects, stale inherited dates, explicit null dates,
conflicting claims, extra products and duplicates. **Both complete declarations can return 0**:
that means only no diagnostic tripwires, not that the product is secure, fixed, unaffected, or
actually under investigation. `security_decision`, `remediation_decision` and `claim_validation`
are always `not_assessed`. A format checker cannot establish whether an assertion is true.

For real evidence, independently select and retain a plan such as:

```json
{
  "plan_version": "aau-openvex-review-plan/1.0",
  "profile": "openvex-0.2.0-receiver-census/1.0",
  "as_of": "2026-12-11T12:00:00Z",
  "max_age_seconds": 86400,
  "expected_document_id": null,
  "expected_author": null,
  "subjects": [{
    "product_id": "pkg:generic/your-reviewed-product@1.0.0",
    "vulnerability_name": "YOUR-REVIEWED-IDENTIFIER"
  }]
}
```

Replace the example identifiers, time and age limit with your receiving controls. The plan's
as-of timestamp must use UTC `Z`; review uses that timestamp, never the current machine clock.
Identity controls set to null are unconstrained. Non-null values compare declarations exactly;
even a match does not authenticate the author, document, signature, supplier or tested software.
Subjects are unique exact pairs of product `@id` and vulnerability `name`. There is no alias,
version-range, URI-normalization, hash, subcomponent or embedded-SBOM matching.

```bash
aau openvex-review create receiving-plan.json original.openvex.json --out /path/to/new-packet \
  --plan-sha256 INDEPENDENTLY_RETAINED_PLAN_SHA256
aau openvex-review verify /path/to/new-packet \
  --plan-sha256 INDEPENDENTLY_RETAINED_PLAN_SHA256
```

Keep the lowercase 64-character plan hash independently; do not obtain receiving authority
from a supplier-controlled copy. The new output directory contains exact `plan.json` and
`source.openvex.json` bytes plus `report.json`, `review.html` and `manifest.json`. Replay rebuilds
all five members; changing a source or report and repairing manifest hashes does not pass.
For [generic packet inspection](#inspect-supplier-service-and-continuity-evidence-without-upgrading-its-conclusions),
use `--expect openvex-review` with both `--plan-sha256` and an independently retained
`--source-sha256` for the exact `source.openvex.json` bytes; the native command above does not take this extra source pin.

| Delivery condition | Receiving behavior |
|---|---|
| Statement timestamp absent | Inherit the document timestamp; an explicit null or invalid value is not absence |
| Old assertion plus recent `last_updated` | Keep the old assertion age; document maintenance does not renew it |
| Timestamp on the age boundary | Compare exact instants; later/future and older-than-limit evidence remain distinct |
| Repeated product/vulnerability pair | Retain every occurrence and flag repetition; it is not independent corroboration |
| Conflicting statuses, including a newer favorable claim | Preserve the conflict; no automatic supersession or majority vote |
| Different `@id` and `identifiers.purl` for a package subject | Flag identity ambiguity rather than infer equivalent products |
| `not_affected` or `affected` declaration | Check required rationale/action presence, not its truth or adequacy |
| Missing, unaddressable or additional subjects | Keep the receiver's missing slots and all supplied occurrences visible |

Exit **0** means `no_diagnostic_tripwires`; **1** means `review_required`; **2** rejects invalid
controls, unsupported formats/resource limits or failed replay. This is an engineering receiving
profile, not a complete OpenVEX schema validator, vulnerability assessment or approval gate.
It accepts up to 500 requested subjects, 500 statements and 2,000 total product occurrences,
with two-megabyte input/output member limits. Larger deliveries are rejected, never truncated.
RFC3339 source timestamps with known UTC offsets and up to nine fractional digits are interpreted;
leap seconds, unknown `-00:00` offsets and greater precision remain unsupported.
The displayed age and `age_nanoseconds` use exact integer arithmetic; `age_seconds` is only
an approximate convenience field and is not used for freshness decisions. Supplementary identity
metadata is shape-checked and its presence displayed, not authenticated or used as matching aliases.

The report displays identifiers and status metadata but not source notes, action text or impact
text. **Original bytes still contain those fields and may be sensitive.** Retention is not
sanitization or permission to share. No JSON-LD context, URL, signature, source file, model or
scanner is fetched or executed. The core reviewer needs no Go installation or optional parser.

The [OpenVEX specification](https://github.com/openvex/spec/blob/main/OPENVEX-SPEC.md) defines
product/vulnerability declarations, status fields and timestamp inheritance. Our census,
freshness, repetition and conflict tripwires are explicit engineering choices, not an official
trust policy or endorsement. The separate [upstream compatibility probe](compatibility/openvex/README.md)
demonstrates why native format acceptance and verified remediation must remain separate.
The [native-to-receiver probe](tools/check_openvex_receiver.py) replays the repository's original
example exports under explicitly enumerated test subjects and dates. It includes a structurally
accepted but unsupported fixed assertion, plus wrong-version, stale, wrong-author and conflicting
contrasts. This is maintainer-run interoperability, not an independent supplier evaluation.
This workflow is not evidence of government adoption, independent evaluation or public benefit.

## Review SBOM scope without turning missing dependencies into empty lists

`aau sbom-review` reviews an original CycloneDX 1.7 JSON software inventory against a
receiving team's independently chosen product, lifecycle, freshness and minimum component
requirements. It preserves the distinction between an unknown dependency graph and a
supplier's explicit declaration of no direct dependencies. It does not scan software or
decide whether a product is secure.

```bash
aau workflows show sbom-evidence
aau sbom-review demo --out /tmp/sbom-learning
```

Twelve constructed contrasts include explicit lists, legitimate cycles and distinct references
sharing a PURL, alongside missing lists, ambiguous references, dangling edges, mismatched root
versions and non-cascading composition claims. The first three can return 0; none verifies the
underlying software or grants acceptance.

For real evidence, independently choose a receiving plan. This example is a starting shape,
not a recommendation for your product or a standards conformance checklist:

```json
{
  "plan_version": "aau-sbom-review-plan/1.0",
  "profile": "cyclonedx-1.7-receiver-scope/1.0",
  "expected_root": {
    "name": "your-reviewed-product",
    "version": "1.0.0",
    "purl": "pkg:generic/your-reviewed-product@1.0.0",
    "sha256": null
  },
  "accepted_lifecycle_phases": ["post-build"],
  "as_of": "2026-12-12T00:00:00Z",
  "max_age_seconds": 86400,
  "required_component_purls": [],
  "dependency_policy": "explicit-direct-lists"
}
```

Replace the example controls before use. Root name and version compare exactly. Optional
PURL and SHA-256 controls set to null are unconstrained, not verified. Component PURLs are
an exact minimum subset, not proof of complete inventory, package equivalence, or version-range
coverage. Authoring-tool components cannot satisfy product inventory requirements. Freshness
uses the chosen `as_of`, never the machine clock. A custom lifecycle named `build` is not
silently interpreted as the standard `build` phase.

```bash
aau sbom-review create receiving-plan.json original.cdx.json --out /path/to/new-packet \
  --plan-sha256 INDEPENDENTLY_RETAINED_PLAN_SHA256
aau sbom-review verify /path/to/new-packet \
  --plan-sha256 INDEPENDENTLY_RETAINED_PLAN_SHA256
```

Keep the lowercase 64-character plan hash separately from the supplier delivery. The packet
retains exact `plan.json` and `source.cdx.json` bytes alongside `report.json`, `review.html`
and `manifest.json`. Verification independently rebuilds every member. Changing a source
or report and repairing manifest hashes is not a valid replay.
For [generic packet inspection](#inspect-supplier-service-and-continuity-evidence-without-upgrading-its-conclusions),
use `--expect sbom-review` with both `--plan-sha256` and an independently retained
`--source-sha256` for the exact `source.cdx.json` bytes; the native command above does not take this extra source pin.

| Supplied inventory condition | Receiving interpretation |
|---|---|
| A component has no dependency graph entry | Unknown direct-dependency declaration, not an empty list |
| A graph entry contains `ref` but omits `dependsOn` | A schema-permitted omission that does not meet this profile's explicit-list requirement |
| A graph entry contains `dependsOn: []` | An explicit declaration of no direct dependencies, not proof that none exist |
| Nested `components` | Assembly hierarchy, not inferred dependency edges |
| A composition claims completeness for one reference | Retain that exact declared scope; do not extend it to descendants |
| Duplicate references or repeated graph rows | Preserve every occurrence and ambiguity; do not overwrite or merge them |
| Two distinct references share one PURL | Retain both occurrences; matching package identifiers alone are not reference collisions |
| A dependency cycle | Retain a bounded witness; a cycle alone is not an invalid software inventory |

Exit **0** means only no diagnostic tripwires in this bounded receiving profile. **1** means
review is required; **2** rejects invalid controls, unsupported formats, resource bounds or
failed replay. Neither exit 0 nor a declared complete composition establishes inventory
completeness, authenticated software identity, signature validity, security, minimum-elements
conformance, procurement acceptance or deployment authorization. This is not a full
CycloneDX schema validator. No source URL, schema, signature, package or executable is fetched.
The profile bounds inventory declarations across all roles to 1,000, reference declarations to
4,000, dependency rows to 2,000, combined relationship entries to 5,000, compositions to 500,
and JSON traversal to 50,000 nodes at depth 40. Each packet member is limited to two megabytes.
Oversized inputs or outputs are rejected, never truncated. Uninterpreted scopes remain visible.

The HTML report omits source narratives, but original SBOM bytes may contain internal names,
paths, relationships and other sensitive information. Full retention is **not sanitization**
or permission to share. Protect the complete packet and use a matching trusted harness.

Research basis: the joint [2026 Minimum Elements for a Software Bill of Materials](https://www.cyber.gov.au/publication/2026-minimum-elements-for-a-software-bill-of-materials-sbom)
discusses inventory scope and provenance; the guidance does not itself create new requirements.
The [CycloneDX 1.7 JSON reference](https://cyclonedx.org/docs/1.7/json/) distinguishes lifecycle,
assembly, dependency and composition declarations. Our exact-match controls and diagnostic
tripwires are engineering choices, not official endorsement or a conformance assessment.
The [native producer probe](compatibility/sbom/README.md) uses only small constructed lockfiles;
maintainer-run interoperability does not establish independent evaluation or government adoption.

## Receive supplier security evidence without averaging away open findings

`aau evidence-index` can receive separate SARIF, OpenVEX and SBOM review packets in one
offline handoff. Each item retains its full native report, diagnostic exit code and unresolved
assessment fields. A verified delivery may contain failed scan evidence, unverified vulnerability
claims and incomplete inventory at the same time. It is not an overall security pass.

```bash
aau workflows show supplier-security
aau evidence-index supplier-demo --out /tmp/supplier-evidence-learning
```

Three fixed synthetic contrasts show a complete delivery with open findings, missing inventory,
and substitution of a different source inside an otherwise valid review packet. The example
pins are generated from constructed test data, not production receiving authority.

For a real handoff, choose each item under your receiving process. The existing evidence-index
request accepts three additional closed profiles: `sarif-review`, `openvex-review`, and
`sbom-review`. Each requires exactly these independently selected controls:

```json
{
  "plan_sha256": "YOUR_INDEPENDENTLY_RETAINED_64_CHARACTER_LOWERCASE_HEX_PLAN_HASH",
  "source_sha256": "YOUR_INDEPENDENTLY_RETAINED_64_CHARACTER_LOWERCASE_HEX_SOURCE_HASH"
}
```

Replace both placeholders with actual reviewed byte hashes. The outer request hash binds the
complete request, including those nested controls; do not derive receiving authority from
supplier-controlled copies. Each original source is matched exactly, including whitespace.
The named source members are `source.sarif`, `source.openvex.json` and `source.cdx.json`.
Optional explicit bindings use the closed `plan` and `source` roles, never arbitrary paths.
No equality or common product/build association is inferred across different formats.

| Delivery | Index result |
|---|---|
| Every requested packet replays and matches both receiving pins | Delivery verified, even when a native review returns 1 |
| A fully regenerated valid packet has different source bytes | Receiving controls not matched; retain its native report |
| Source/report edited and only manifest hashes repaired | Verification failed; do not substitute another favorable packet |
| Requested inventory packet absent | Keep the required item missing; other evidence does not fill its role |

Use the existing `aau evidence-index create` and `verify` commands with an independently retained
`--request-sha256`. Exit **0** means delivery verification only; **1** preserves missing, invalid
or mismatched deliveries; **2** rejects invalid controls, bounds or replay. The six-packet,
sixty-file and twenty-binding limits remain unchanged. Native security, remediation, claim,
identity, completeness, signature and conformance assessments are never upgraded by the index.
Source matching proves byte identity, not authenticity, relevance, supplier authority or truth.
Protect the full handoff: original files and identifiers are retained, not sanitized.
Unlike this delivery index, an individual `inspect-pack` call with a wrong supplier source pin
rejects with exit **2** and produces no verified inspection. The index's retained native diagnostic
for a fully replayed but source-mismatched packet receives no delivery credit.

## Verify signed artifact deliveries against independent controls

`aau artifact-review` verifies a received DSSE signature and the exact artifact SHA-256
using an explicitly prepared, checksum-pinned Cosign 3.1.7 binary and a local public key.
It separately compares the artifact/key byte hashes, declared builder ID, build type and
external parameters with an independently pinned receiving plan. A correctly signed
unexpected build remains a mismatch; a familiar filename never substitutes for a digest.

The general harness job does not provision Cosign. The separate **Native signed artifact
receiving** job runs the verifier, receiver and CLI tests with its prepared binary. It rejects
skipped cases or fewer than 13 results in that group.

This optional profile supports macOS ARM64 and Linux AMD64. It adds no Python runtime
dependency and never downloads a tool during review. From a trusted checkout, prepare the
tool on an approved networked machine, then transfer the complete preparation directory
through your own reviewed process if the receiving environment is restricted:

```bash
python harness/compatibility/artifact/prepare.py --out /tmp/aau-cosign-tools
# Use the exact binary path printed by preparation, not a binary supplied in a packet.
aau artifact-review demo --cosign /path/to/prepared/cosign-binary --out /tmp/artifact-learning
```

Preparation checks fixed upstream release bytes and retains the upstream license; it does
not independently verify the upstream release signature or a reproducible build. Verification
copies and rechecks the tool bytes before execution, uses a minimal environment, and bounds
runtime/output. This is not OS-enforced network isolation. The fixed local-key path disables
transparency-log and timestamp requirements; it is not a keyless/OIDC workflow.

The installed demo uses public synthetic signatures captured from the pinned native tool.
It includes matching delivery, different bytes under the same label, a substituted key,
payload/signature tampering, and correctly signed but unexpected parameters. Private signing
keys are not distributed. These are constructed contrasts, not production security findings.

For a real delivery, independently approve this plan and retain its exact byte hash outside
the delivery. Replace the hash placeholders with actual lowercase SHA-256 values and choose
the declarations under your own trust process; do not adopt supplier-generated controls:

```json
{
  "plan_version": "aau-artifact-review-plan/1.0",
  "profile": "cosign-keyful-slsa-v1/1.0",
  "artifact_sha256": "INDEPENDENTLY_APPROVED_64_CHARACTER_LOWERCASE_HEX",
  "public_key_sha256": "INDEPENDENTLY_APPROVED_64_CHARACTER_LOWERCASE_HEX",
  "expected_builder_id": "https://example.invalid/your-approved-builder",
  "expected_build_type": "https://example.invalid/your-approved-build-type",
  "expected_external_parameters": {"ref": "refs/tags/your-approved-release"}
}
```

```bash
aau artifact-review create receiving-plan.json source.bundle.json artifact.bin public-key.pem \
  --cosign /path/to/prepared/cosign-binary --plan-sha256 INDEPENDENT_PLAN_HASH --out /path/to/new-packet
aau artifact-review verify /path/to/new-packet \
  --cosign /path/to/prepared/cosign-binary --plan-sha256 INDEPENDENT_PLAN_HASH
```

The eight-file packet retains the exact plan, original bundle, artifact, public key and decoded
statement, plus a recomputed JSON report, script-free HTML and manifest. `statement.json` is
unverified when native verification fails. Replay reruns native verification; repaired manifest
hashes cannot bless an altered report. Keep the same supported verifier platform/identity for
byte-exact packet replay. Review every retained input before sharing: the packet is not sanitized.

| Result | Meaning |
|---|---|
| Exit 0 | Native signature/subject verification and all receiving controls matched |
| Exit 1 | A mismatch or unestablished verification remains visible in the packet |
| Exit 2 | Invalid controls, unsupported format, unavailable tool, resource limit or failed replay |

The bounded profile accepts Sigstore bundle v0.3, one DSSE signature, exact in-toto Statement
v0.1/v1 type URIs and SLSA v1 provenance. Canonical standard Base64 is required. Exactly one
SHA-256-bound subject is required; extra, duplicate or conflicting occurrences prevent a clean
review. External parameters compare exactly as JSON structures, including array order and
boolean-versus-number types; no defaults, aliases or ignored keys are inferred. This is not a
complete validator for DSSE, in-toto, Sigstore or SLSA. Limits: artifact 64 MiB, key 16 KiB,
each other packet member 2 MB, JSON depth 40 and 50,000 nodes.

A verified signature under a supplied key does **not** identify its owner, prove build claims,
verify key custody/revocation, or establish secure software, a SLSA level, compliance or approval.
Those decisions remain `not_assessed`. A key-pin mismatch remains adverse even when the supplied
key successfully verifies the signature. The reviewer must establish trust in the approved key,
builder and process separately. This packet is not yet routed through `inspect-pack` or
`evidence-index`; use its explicit native replay command.

Research basis: [SLSA artifact verification](https://slsa.dev/spec/v1.2/verifying-artifacts)
separates envelope/digest verification from expected build declarations; the
[in-toto statement specification](https://github.com/in-toto/attestation/blob/main/spec/v1/statement.md)
binds subjects by digest rather than a display name. Our explicit local-key profile and limits
are engineering choices, not standards conformance or government approval. The
[native compatibility probe](compatibility/artifact/README.md) records the pinned source,
reproduction commands, actual native controls and remaining limitations.

## Rehearse export, restore and workflow continuation

A successful export command does not show that records survived or that work can resume.
`aau exit-rehearsal` executes a local reference transfer from a newly seeded SQLite database,
through neutral JSON, into a fresh JSONL backend. It independently inspects persisted state
and resumes a bounded synthetic acknowledgement workflow twice. The second run checks that
committed actions are not repeated. No vendor account, model key, network call or package
installation is needed after installing the trusted current harness.

```bash
aau workflows show exit-rehearsal
aau exit-rehearsal demo --out /tmp/exit-learning
```

This command explicitly starts trusted first-party Python subprocesses. The workflow finder
does not automatically launch it. The two backends are real local storage implementations,
but the acknowledgement effects and case clocks are synthetic—not messages, payments,
production changes or evidence of a vendor's recovery capability.

Recorded process IDs identify the launched invocations, not authenticated workers or isolated
hosts. On Windows, a virtual-environment Python redirector may start the actual worker under
a different process ID. Workers receive no inherited environment except Windows `SystemRoot`,
when required for the interpreter; `-I` keeps ambient Python import configuration excluded.

For a new approved rehearsal, supply a bounded scenario and independently reviewed plan:

```bash
aau exit-rehearsal run receiving-plan.json scenario.json \
  --plan-sha256 INDEPENDENT_PLAN_HASH --out /path/to/new-rehearsal
aau exit-rehearsal verify /path/to/new-rehearsal --plan-sha256 INDEPENDENT_PLAN_HASH
aau exit-rehearsal rerun /path/to/new-rehearsal \
  --plan-sha256 INDEPENDENT_PLAN_HASH --out /path/to/separate-rerun
```

Use the demo's documented plan/scenario as a format example, not as receiving approval. The
plan binds the exact scenario bytes and the `sqlite-jsonl-continuity/1.0` profile, supplies a
logical `as_of_s` for case deadlines, declares closed fault-injection controls, and selects
`max_elapsed_ms` (a positive integer or `null`). Review and retain the actual plan SHA-256
outside the packet. The scenario format is `aau-exit-scenario/1.0`; the plan format is
`aau-exit-plan/1.0`. Keep fault controls at `none` for a clean reference run.

Cases retain their identity, status, review/approval flags, deadline, channel, nullable note,
ordered events, pending work and committed receipts. The separate effects ledger retains
action identity and intent bindings. Unicode, nulls, JSON types, record identity and meaningful
event order must survive; equal row counts or a favorable worker message cannot establish this.
Inputs are bounded to 32 cases, 256 events, 64 pending work items, 64 receipts, 64 effects and
2 MB. Only the declared scenario schema is accepted. No supplied SQL, import path, shell
command, script or external endpoint is executed.

| Check | What the experiment inspects |
|---|---|
| Source creation | Actual SQLite state against the independently pinned scenario |
| Export | Neutral exported content against the source, not just process exit status |
| Restore | Fresh on-disk JSONL state, without relying on the restorer's summary |
| First continuation | Persisted transitions and synthetic effects, including held and already-committed work |
| Second continuation | Retained committed work without a new duplicate effect |
| Timing | Actual local monotonic observations, separately from the logical case clock |

Exact snapshot preservation is required: missing, extra or altered records are failures, not
an inferred acceptable recovery point. A complete restore with a nonfunctional workflow also
fails. Fault-injection demonstrations exercise these distinctions; their expected adverse
outcomes are not silently converted into a successful real receiving result.

Each packet has 14 flat files: original plan/scenario, generated `source.sqlite3`, `export.json`,
state/effect JSONL pairs before continuation, after the first continuation and after the second,
`observations.json`, `report.json`, `review.html` and `manifest.json`. The SQLite member is bounded
to 32 MB and every other member to 2 MB. Missing worker outputs have explicit unavailable
observations; an empty placeholder is never interpreted as a successful empty restored state.

`verify` checks retained evidence, duration arithmetic and recomputed diagnostics. It does
not authenticate a past process execution or prove that stored timing observations are genuine.
`rerun` executes a new experiment with new timings in a separate directory; it does not require
nondeterministic elapsed times to equal the earlier run. The time limit concerns this bounded
local rehearsal, not a production recovery-time objective. A `null` limit remains unknown,
not satisfied. Retain the full packet, including original controls and persisted-state evidence;
changing manifest hashes cannot validate a report that no longer recomputes.

Exit **0** means this bounded rehearsal met its checks and known time limit; **1** retains
observed mismatches or an unknown/unmet limit; **2** rejects invalid controls, unsafe input,
unavailable execution, overwritten output or failed packet verification. Inspect the complete
report rather than treating the exit code as a general approval.

This is single-writer, quiesced reference storage, not live-vendor migration, concurrent cutover,
power-loss durability, exactly-once production delivery, operating-system isolation, authenticated
execution, disaster-recovery certification or an official government exercise. Access revocation,
deletion, records obligations, rights to exported data and mission-specific workflow acceptance
still require authorized owners. Data stays local but is not sanitized; review retained material
before sharing. Use synthetic or separately authorized data, never upload agency records here.

The [research notes](../RESEARCH_AND_ADOPTION.md#executable-exit-and-continuity-evidence) link
the primary OMB, NIST and CMS guidance motivating this experiment. The existing
[pilot exit checklist](../federal-pilot-kit/pilot-launch/08-exit-portability-checklist.md)
covers the broader operational and human decisions this software does not establish.

## Contributing and support

Bugs and methodology corrections: [open an issue](https://github.com/immu4989/awesome-agentic-usecases/issues).
See [CONTRIBUTING.md](../CONTRIBUTING.md) and [CODE_OF_CONDUCT.md](../CODE_OF_CONDUCT.md).
Licensed under Apache-2.0.
