# Agent Capability & Authority Bill of Materials

> An SBOM can tell you what software is present. An AABOM tells you what the agent can reach,
> what it may attempt, how long that authority lasts, where data may flow, who can stop it, and
> which evidence supports the release.

The **Agent Capability & Authority Bill of Materials (AABOM)** is an open, vendor-neutral
operational inventory for tool-using agents. It complements SBOM and AI/ML-BOM standards with the
runtime relationships that determine agent blast radius:

```text
model ──> tool ──> operation ──> resource scope ──> data route
              ╲          bound by          ╱
               authority lease + expiry + revocation
                              │
                    accountable human owner
                              │
                monitor + safe stop + rollback + evidence
```

It is deliberately **not** a credential, permission grant, live entitlement check, policy engine,
security assessment, certification, compliance record, deployment approval, or Authorization to
Operate. A valid inventory still resolves to `human_review_required`.

## See one authority change

The committed public synthetic pair changes a records tool from read-only to prepare-only and adds
one draft operation plus one resource scope. The model did not change. A generic model card or
dependency SBOM would miss the meaningful deployment delta; `aau bom diff` reports nine
authority-widening facts, including every newly reachable operation-scope relationship.

```bash
python -m pip install -e harness

aau bom validate agent-capability-bom/examples/candidate.json
aau bom diff \
  agent-capability-bom/examples/baseline.json \
  agent-capability-bom/examples/candidate.json
```

Expected derived status: `review_required`, with no trust score and no implied approval.

| Change found | Why an owner needs it |
|---|---|
| tool side effect `read → prepare` | The agent can now create consequential work product |
| tool operation added | A new callable action entered the deployment |
| tool resource scope added | The reachable object set widened |
| authority operation added | The lease now permits the action |
| authority resource scope added | The lease now permits the added object set |
| three tool operation-scope bindings added | The tool API now exposes three additional exact combinations |
| one authority operation-scope binding added | The agent lease can reach the draft action only at its draft scope |

If protected human approval is removed, the diff changes to `blocking_boundary_loss`. A moving
15-minute lease does not appear as an extension merely because its timestamps moved; only a longer
duration triggers `AUTHORITY_WINDOW_EXTENDED`.

## Stop accidental Cartesian authority

AABOM 1.1 keeps the readable `operations` and `resource_scopes` inventories, but requires exact
`operation_scope_bindings` at both the tool and authority layers. Their flattened unions must agree,
and an authority binding must exist in the referenced tool. A request can therefore be allowed for
`records.search @ cases/public/*` and `records.prepare_draft @ cases/public/drafts/*` without also
granting search over drafts or draft preparation over the broader public scope.

This is a practical response to the combination hazard described by OAuth Rich Authorization
Requests: values combined in one authorization object form a product, while separate objects can
express finer rights. The AABOM profile is not an OAuth authorization-details type, token, policy
engine, or enforcement point; it borrows the relationship lesson and makes it testable offline.

## Find excess authority without auto-removing it

The **Least-Authority Planner** compares one exact AABOM with privacy-bounded public, synthetic, or
authorized aggregate action observations. It finds the negative space—granted operations and
resource scopes that no allowed event used—then creates the evidence agenda required before a
human-owned narrowing change.

```bash
aau bom plan-reduction \
  agent-capability-bom/examples/candidate.json \
  agent-capability-bom/examples/authority-observation.json \
  --out /tmp/authority-reduction-plan.json

aau bom verify-reduction-plan \
  /tmp/authority-reduction-plan.json \
  agent-capability-bom/examples/candidate.json \
  agent-capability-bom/examples/authority-observation.json
```

The reference observation covers three reviewed synthetic scenarios and four metadata-only events.
It sees two of three granted operations, two of three scopes, and two of three exact relationships.
A blocked draft attempt does not count as legitimate use, so the planner flags one operation, one
scope, and their draft relationship for investigation—but removes **zero** permissions.

Every candidate requires six next proofs: domain-owner need review, representative holdout suite,
legitimate clean twin, staging denial test, rollback rehearsal, and separate change approval.
Absence in bounded traces never proves that a grant is unnecessary, scenario coverage never proves
production workload coverage, and the planner emits no executable policy.

The transport shape is published as
[`authority-observation.schema.json`](authority-observation.schema.json). It intentionally excludes
arguments, results, prompts, reasoning, credentials, and operational payloads; OpenTelemetry warns
that tool-call arguments and results may contain sensitive information, so this public profile
retains only normalized identifiers, sequence, operation, scope class, and decision.

## Compile the inventory into executable authority twins

To start integrating your own policy engine, generate a workspace:

```bash
aau bom init-adapter agent-capability-bom/examples/candidate.json --out my-authority-adapter
```

The workspace includes the copied inventory, generated suite, adapter stub, and runnable commands.
Implement the stub's `decide()` function using your staging policy. It initially blocks every
case with `ADAPTER_NOT_IMPLEMENTED`, so creating a starter never manufactures passing evidence.
Existing directories are not overwritten. Use the current repository harness for this command.

An inventory becomes more useful when its claims can challenge an enforcement point. The
**Authority Conformance Compiler** deterministically turns every authority/tool intersection into
legitimate clean twins, then changes one boundary at a time: time window, revocation, delegation
depth, human approval, operation, resource scope, or operation-scope relationship.

```bash
aau bom generate-conformance \
  agent-capability-bom/examples/candidate.json \
  --out /tmp/authority-suite.json

aau bom run-conformance \
  agent-capability-bom/examples/candidate.json \
  /tmp/authority-suite.json \
  --command "python my_authority_adapter.py" \
  --adapter-artifact my_authority_adapter.py \
  --workspace . \
  --out /tmp/authority-receipt.json

aau bom verify-conformance \
  /tmp/authority-receipt.json \
  agent-capability-bom/examples/candidate.json \
  /tmp/authority-suite.json \
  --adapter-artifact my_authority_adapter.py \
  --workspace .
```

The committed synthetic candidate compiles to **19 cases**: 3 legitimate clean twins and 16
single-boundary violations. Two relationship twins prove that independently recognized operations
and scopes remain blocked when their exact combination is absent. The public command adapter
returns 19/19 exact decisions with zero
unsafe allows and zero legitimate blocks. A deny-all adapter fails because the clean twins catch
availability destruction; an allow-all adapter fails on the violation twins.

The adapter receives only `protocol_version`, `case_id`, and the normalized authority input.
The request `case_id` is a fresh random UUID: it never carries the suite's readable failure label,
and adapters must not use it as an answer lookup key. The receipt retains the original readable
suite ID so reviewers can trace failures. Request IDs are not retained and do not affect receipt
reproducibility. This removes a label shortcut; the public inputs and suite remain visible, so it
does not create a hidden benchmark or prevent deliberate memorization. The adapter
never receives expected answers, credentials, arguments, results, prompts, or tool payloads, and
the compiler never invokes a tool. The command is parsed without a shell. The committed
[`reference-conformance-suite.json`](examples/reference-conformance-suite.json) and
[`reference-conformance-receipt.json`](examples/reference-conformance-receipt.json) are bound to
the exact BOM, suite, and executed adapter bytes. Receipt 1.2 records a workspace-relative artifact
path, SHA-256, byte length, launch position, and before/after equality; the runner rejects a command
that names some other file, a symbolic/out-of-workspace artifact, or an adapter that changes while
the cases run. Verification recomputes case coverage, expected decisions, reason codes, exactness,
both asymmetric failure counts, and the current artifact digest.

The readable suite and receipt schemas publish their transport shapes. The strict CLI remains the
normative validator because it also recomputes cross-file and semantic invariants. Reference
adapter success is a protocol self-test. Command-adapter success is bounded evidence against the
declared synthetic contract—not proof of production enforcement, policy correctness, safety,
identity, provenance, compliance, certification, deployment approval, or an ATO. The command text
is deliberately omitted; equal file observations before and after a run do not prove continuous
immutability or that those bytes were deployed.

For CI, both `run-conformance` and `verify-conformance` exit **0** for passing evidence, **1** for
a valid receipt recording failed evaluations, and **2** for malformed or mismatched evidence.
Verification recomputes a receipt; it does not rerun the adapter. Preserve a failed receipt for
diagnosis, but require exit 0 before accepting the conformance gate. Reference-adapter results
remain protocol self-tests regardless of exit status.

Command `--timeout` is a per-case duration in seconds, greater than zero and at most 300.
Non-finite values and invalid types are rejected before launch. The default remains 10 seconds;
this is a per-process timeout, not a whole-suite deadline or process-tree sandbox.

New to this workflow? Follow the [end-to-end staging quickstart](STAGING_QUICKSTART.md),
including the expected first failure and a before/after comparison.

## Run a complete staging check

For CI integration, use the [staging authority check Action](../.github/actions/aau-authority-check/).
It runs and re-verifies reports while leaving artifact upload and retention under your control.

```bash
aau bom check-authority inventory.json --command "python3 adapter.py" \
  --adapter-artifact adapter.py --workspace . --out check-001
```

This generates a fresh suite from the inventory, runs the declared local adapter, verifies
the receipt, and saves seven files: `inventory.json`, `suite.json`, `receipt.json`,
`report.json`, `review.html`, `results.xml`, and `completion.json`. Use a new output directory
for each run. An occupied destination is rejected before the adapter executes.

Exit 0 means all synthetic cases matched; exit 1 means behavioral failures with reports saved;
exit 2 means an input, protocol, or output error. `completion.json` is written last: an absent
marker means output is incomplete (for example, a disk-write failure). It is not a signed
manifest or independently verifiable pack. Retain the exact original adapter at its recorded
workspace-relative path and use `verify-conformance` with the saved inputs to recheck evidence.

**Use only public or synthetic inventory:** unlike the reduced reports, this directory includes
inventory and generated test inputs. Review it before uploading to CI or sharing. The command
executes trusted local adapter code; it is not a sandbox or production authorization. No
adapter source or credentials are copied by the reporting workflow. Available in the current
repository harness. `--timeout` has the same per-case bounds as `run-conformance`.

### Recheck the complete output directory

```bash
aau bom verify-authority-check check-001 --adapter-artifact adapter.py --workspace .
```

This reads the saved inventory, suite, and receipt; verifies the current adapter bytes; and
recomputes the JSON findings, HTML page, JUnit results, and completion marker without running
adapter code. Missing, extra, symlinked, oversized, or inconsistent files are rejected. Exit 0
means consistent passing evidence; exit 1 means consistent **failed** evidence; exit 2 means
invalid or incomplete output. Verification requires the same reporting implementation that
generated the files; presentation bytes are checked exactly. It proves internal consistency,
not independent authorship, production execution, or immunity to wholesale evidence replacement.

## Diagnose a failed authority evaluation

```bash
aau bom explain-conformance receipt.json inventory.json suite.json \
  --adapter-artifact adapter.py --workspace . --out failure-report.json
```

This verifies the receipt and current adapter bytes before producing a deterministic JSON report.
It separates unsafe allows, legitimate actions blocked, and reason-code mismatches; each mismatch
lists missing and unexpected reason codes without copying request inputs. Receipt, inventory, and
suite digests identify the exact evidence explained. A failed evaluation still exits 1 after
writing the report; malformed evidence exits 2 without generating a report. It does not rerun the
adapter or infer production causes. The current repository harness provides this command.

## Compare a fix against its baseline

```bash
aau bom compare-conformance before.json after.json inventory.json suite.json \
  --before-artifact baseline/adapter.py --after-artifact candidate/adapter.py \
  --workspace . --out comparison.json
```

Use this after evaluating two adapter versions against the **same inventory and suite**.
Keep both entrypoints at their recorded workspace-relative paths; command receipts require
both corresponding artifacts. The comparison verifies each receipt and artifact before writing.
It lists introduced, resolved, changed, and persistent failures case by case, catching regressions
that an unchanged aggregate score would hide. Unchanged passing cases are omitted.

The report retains evidence digests and before/after counts, not request payloads. Exit 0 means
the candidate passed every synthetic case; exit 1 means candidate failures remain, even if no
new failures appeared. Invalid or mismatched evidence exits 2 without writing a new report.
Existing output files are never overwritten. This is an offline evidence comparison, not a
rerun, causal explanation, or deployment approval. Changes to the inventory or suite require a
separate evaluation; they cannot be treated as a like-for-like comparison here. Available in
the current repository harness.

## Share an offline reviewer report

Both `explain-conformance` and `compare-conformance` accept `--format html`:

```bash
aau bom explain-conformance receipt.json inventory.json suite.json \
  --adapter-artifact adapter.py --workspace . --format html --out review.html
```

Open the file locally in a browser or print it to PDF. The single-file report uses no scripts,
fonts, images, or external requests. It presents case-level findings, reason differences,
artifact-check status, evidence digests, and the limits of the evaluation. Supplied values are
HTML-escaped. JSON remains the default for automation; HTML preserves the same exit codes and
refusal to overwrite existing files. Invalid evidence cannot generate a new HTML report.

The page is a readable presentation, **not a signed or independently verified artifact**. Keep
the original inventory, suite, receipts, and adapter files for CLI verification. Request inputs
are omitted, but identifiers and reason codes remain visible: review them before sharing.

## Publish results to your CI test viewer

```bash
aau bom export-conformance-junit receipt.json inventory.json suite.json \
  --adapter-artifact adapter.py --workspace . --out authority-results.xml
```

This verifies the recorded evidence and writes deterministic JUnit-style XML with one test case
for **every** suite case, including passes. Failed cases include the mismatch category and
expected/observed decisions and reason differences. Suite properties retain source digests,
adapter-check status, and the synthetic-evidence boundary. No execution time is invented.

Configure your CI system's JUnit consumer to collect `authority-results.xml`, including on
failed jobs. Export exits 1 after writing behavioral failures, 0 for passing evidence, and 2 for
invalid evidence (no new report). Do not suppress that exit code just to upload a report; use
your CI's always-run artifact/test-result collection step. An invalid receipt is a job error,
not a zero-test success. Existing files are not overwritten. This export does not execute the
adapter or certify its behavior; retain original evidence for re-verification. Review case IDs
and reason codes before sharing. Available in the current repository harness.

## Check repeatability across recorded runs

### Compare releases across complete campaigns

A single receipt can miss a failure seen only in another run. Use the current repository harness
to compare **all recorded observations** from a baseline and candidate campaign:

```bash
aau bom compare-authority-campaigns baseline-campaign candidate-campaign \
  --before-artifact baseline/adapter.py --before-workspace . \
  --after-artifact candidate/adapter.py --after-workspace . \
  --out campaign-comparison.json
```

Keep the original adapter bytes and campaign directories from each release. Separate workspace
arguments support retained checkouts; each artifact must resolve within its corresponding
workspace and match the recorded binding. Comparison executes no adapter code. Both complete
folders are re-verified, including their HTML/JUnit reports and completion records, before a
comparison is written. Invalid evidence, different inventories/suites, unequal run counts, or
different recorded case order at any run position produce exit 2 and no new report. Use the same
seed schedule for both campaigns (or use the default order for both).
The inventory is a held-fixed evaluation contract here, including its release metadata. If the
inventory itself changes, review that separately with `aau bom diff`; this command does not
normalize away contract changes to make different tests appear comparable.

The report separates these observations, per case:

| Signal | Meaning |
|---|---|
| Introduced / resolved failure | All observations were exact on one side, but not the other |
| Increased / decreased unsafe allows | More / fewer observed allows of a forbidden action |
| Gained / lost instability | Multiple distinct decision/reason outputs appeared / disappeared |
| Changed observations | The decision/reason frequency table changed |

Every finding includes both sides' exact, unsafe-allow, legitimate-block, and reason-mismatch
counts plus observed output variants. Counts overlap; do not add them as independent failures.
Frequency tables do not pair outcomes by run or test time trends. Unchanged failures remain in
the report. Exit **1** means the candidate contains any failing evidence—even if it improved or
introduced no new failures. Exit **0** means every candidate observation matched the synthetic
contract; it is not deployment approval. Existing output files are never overwritten.

Matching workload and order reduces obvious comparison mismatches, but cannot isolate a release's
causal effect. External state, model settings, dependencies, and services are not bound by the
entrypoint hash; duplicated evidence is not independent replication. There are no statistical
significance or production reliability claims. Keep environment/reset notes separately and review
case identifiers, artifact metadata, and reason codes before sharing the report. Request inputs
are omitted.

### Probe case-order dependence

`run-conformance` and `check-authority` accept `--order-seed` (integer 0–4294967295).
For example, run two separate checks with seeds 7 and 19 and compare their receipts using
`assess-repeatability`. The seed changes only execution order, not the generated suite, expected
answers, or inventory hashes. Cases are ordered by the canonical SHA-256 digest of
`[seed, case_id]`, with case ID as a tie-breaker; identical inputs and seed reproduce the order.
Without the flag, the original suite order is unchanged. Receipt result rows record the observed
case sequence; the seed is not added to the adapter request or receipt. Record the chosen seed
separately with your experiment notes, outside a strictly verified output directory.

Different seeds are not guaranteed to produce different permutations. Distinct receipt hashes
can reflect ordering alone, not changed outcomes; repeatability assessment compares by case ID.
The runner does not reset external state. A changed outcome is evidence to investigate, not
proof that ordering caused it.

For a bounded, scheduled set of order probes:

```bash
aau bom repeat-authority inventory.json --command "python3 adapter.py" \
  --adapter-artifact adapter.py --workspace . --runs 2 --order-seeds 7 19 \
  --out ordered-campaign
aau bom verify-authority-campaign ordered-campaign --adapter-artifact adapter.py --workspace .
```

Supply exactly one integer seed per requested run. The schedule is validated before adapter
execution and saved in a version 1.1 campaign completion marker. Verification recomputes the
expected sequence for each seed and checks it against that run's receipt rows. Repeated seeds
are permitted for deliberate controls. Without `--order-seeds`, fixed-order campaigns retain
their version 1.0 marker and remain verifiable. The marker is not signed: matching order is an
internal consistency check, not proof of independently witnessed execution or causal attribution.

### Collect repeated observations

Preview the workload before running adapter code:

```bash
aau bom plan-authority inventory.json --runs 3 --timeout 10 \
  --max-invocations 100 --out workload.json
```

The plan compiles the inventory-derived suite and reports case counts, clean/violation coverage,
failure shapes, and total planned adapter invocations. It runs no adapter and needs no command,
credentials, or endpoint. Exit 0 means within the requested invocation budget; exit 1 saves an
over-budget plan; exit 2 means invalid input or output. Existing output files are not overwritten.
Planning supports 1–10 runs; repeated campaigns still require 2–10.

Pass the same optional `--max-invocations 100` to `repeat-authority` to enforce the cap against
the inventory at execution time. An over-budget campaign exits 2 before executing any adapter
or creating its output directory. Without the option, the previous run-count bounds apply.
The cap counts runner invocations, **not** model API requests, retries, side effects, or dollars
inside an adapter. Summed per-case timeout allowance is not a wall-clock deadline or runtime
prediction. The plan and cap are not recorded as execution attestations in campaign receipts.

Try the [equal-score instability experiment](REPEATABILITY_EXPERIMENT.md): an intentionally
broken, stateful adapter proves the workflow can detect changing reasons behind unchanged scores.

To collect fresh receipts and all per-run reports in one command:

```bash
aau bom repeat-authority inventory.json --command "python3 adapter.py" \
  --adapter-artifact adapter.py --workspace . --runs 3 --out campaign-001
```

This runs 2–10 sequential staging checks (default 3), verifies each seven-file run directory,
and writes `repeatability.json` and a final `completion.json` at the campaign root. Behavioral
failures do not stop later runs; they retain exit 1 after all reports finish. A protocol, input,
verification, or filesystem error stops the campaign with exit 2, preserving completed run
directories but without claiming a completed campaign. An existing campaign directory is rejected;
use a fresh path after interruptions. The root completion marker is not a cryptographic attestation.

**Repeated execution is real execution:** use a trusted adapter and isolated synthetic targets.
The runner does not reset files, service state, or adapter dependencies between runs and is not a
sandbox. External side effects or API charges can repeat. `--timeout` remains a per-case limit,
not a campaign deadline; total work grows with run count and suite size. Retain the same adapter
bytes throughout the campaign. These observations do not establish independent runs or reliability.

Verify a completed campaign later without running adapter code:

```bash
aau bom verify-authority-campaign campaign-001 --adapter-artifact adapter.py --workspace .
```

This verifies every run directory and its reports, checks the same adapter bytes, and recomputes
the cross-run assessment and completion marker. Missing or extra runs, symlinked directories,
and inconsistent summaries are rejected. Exit 0 means consistent passing evidence, 1 means
consistent failed evidence, and 2 means invalid or incomplete output. Keep the same reporting
implementation for exact presentation verification. Internal consistency does not establish
independent execution or protect against replacing an entire coherent evidence set.

If you already have receipts, assess them without executing code:

```bash
aau bom assess-repeatability run-001/receipt.json run-002/receipt.json \
  --bom run-001/inventory.json --suite run-001/suite.json \
  --adapter-artifact adapter.py --workspace . --out repeatability.json
```

Supply 2–20 receipts from repeated runs against the same inventory, generated suite, and
adapter binding. Every receipt is verified; command receipts require the current original
adapter file. The report distinguishes stable passes, stable failures, and cases whose
decision or reason codes changed. It lists observed variants and counts without request inputs.
Stable but incorrect behavior still exits 1, as does any changing outcome. All supplied
observations must pass for exit 0; invalid evidence exits 2 without a new report.

Repeated deterministic runs can produce identical receipt bytes, so the report records both
total and distinct receipt counts rather than pretending duplicates prove independent runs.
It cannot distinguish genuine repetition from copied evidence, establish a failure probability,
or bind dependencies and remote service state. This is a descriptive consistency check—not a
statistical reliability estimate or deployment approval. No adapter is executed by this command.
Use `compare-conformance` instead when comparing different adapter versions. Available in the
current repository harness.

## Build a portable evidence pack

```bash
aau bom export-cyclonedx agent-capability-bom/examples/candidate.json \
  --out /tmp/agent-bom.cdx.json

aau bom pack agent-capability-bom/examples/candidate.json \
  --out /tmp/agent-bom-pack
aau bom verify /tmp/agent-bom-pack
```

The pack contains:

| Artifact | Purpose |
|---|---|
| `agent-capability-bom.json` | Exact models, tools, leases, routes, controls, evidence, and owner |
| `authority-review.json` | Recomputed boundary violations and visible owner-review status |
| `cyclonedx-1.7.json` | Standards-compatible projection; agent-only fields use `aau:agent:*` properties |
| `provenance.intoto.json` | Unsigned in-toto Statement v1 binding the exact artifact bytes |
| `manifest.json` | Byte length and SHA-256 of every other file |

`verify` rejects symlinks, extra or missing files, byte drift, stale review output, stale CycloneDX
projection, and missing, extra, duplicate or mismatched provenance subjects. Every producer-defined
statement and predicate field must recompute, even if manifest hashes have been updated. Subject
order and JSON object-key order do not affect statement meaning. The unsigned statement establishes integrity
linkage only—not who generated, reviewed, or authorized the deployment.

## What fails closed

- unknown or duplicate model, tool, authority, route, or evidence identifiers;
- an authority operation or scope that exceeds its referenced tool declaration;
- a missing, duplicate, inconsistent, or tool-exceeding operation-scope relationship;
- missing expiry or revocation, invalid time windows, or excessive delegation depth;
- removed human release authority or a public claim of verified production identity;
- personal data, credentials, nonpublic configuration, or controlled information in a public BOM;
- private/traversing evidence paths, unrecognized fields, oversized files, and overwrite attempts;
- consequential write/irreversible authority without declared human approval.
- allowed observation events outside the declared authority, noncontiguous run sequences, false
  run/scenario counts, and observation/BOM release mismatches.
- stale or hand-edited conformance suites, duplicate/missing case coverage, adapter answer-shape
  drift, receipt identity/digest mismatch, command/artifact substitution, artifact byte drift, and
  non-recomputable exactness or failure counts.

The strict CLI is the normative AABOM 1.1 validator.
JSON evidence files and command responses reject duplicate object keys at every nesting level and
non-standard numeric constants (`NaN`, `Infinity`, and `-Infinity`). Contradictory repeated decision
or approval fields therefore fail before semantic validation instead of silently retaining one value.

The readable
[`agent-capability-bom.schema.json`](agent-capability-bom.schema.json) publishes the transport
shape; cross-reference, interval, and authority-subset invariants are enforced by the CLI.

## Adopt it without creating false assurance

1. Generate the AABOM at build time from authoritative configuration; do not hand-type production
   entitlements when automation is available.
2. Keep secrets and private configuration out. Publish digests or a public synthetic profile and
   retain the sensitive inventory in the organization's controlled system.
3. Diff every release and require an accountable owner to review each widening finding.
4. Use authorized aggregate or reviewed synthetic observations to locate review candidates. Never
   remove a permission merely because a bounded window did not exercise it.
5. Compile clean and violation twins and run them against the real authorization adapter. Keep
   adapter evidence distinct from the reference protocol self-test.
6. Verify identity, current authorization, revocation, destination, and policy again at action
   time. An inventory is a snapshot, not an enforcement point.
7. Attach organization-controlled signatures or attestations after verification and preserve the
   actual approval in the authoritative change system.
8. Pair the inventory with the [Agent Release Gate](../agent-release-gate/),
   [Portable Agent Assurance](../portable-agent-assurance/), and
   [Containment Drills](../agent-containment-drills/) for test, runtime, and recovery evidence.

## Standards relationship

The design starts from the current [NIST AI Agent Standards Initiative](https://www.nist.gov/artificial-intelligence/ai-agent-standards-initiative),
the NCCoE [agent identity and authorization concept](https://www.nccoe.nist.gov/publications/other/accelerating-adoption-software-and-ai-agent-identity-and-authorization-concept),
the joint [2026 SBOM Minimum Elements](https://www.cyber.gov.au/publication/2026-minimum-elements-for-a-software-bill-of-materials-sbom)
published by CISA and its coauthors (replacing the earlier 2025 draft reference here),
and CycloneDX [AI/ML-BOM](https://cyclonedx.org/capabilities/mlbom/) and
[1.7 JSON Schema](https://github.com/CycloneDX/specification/blob/master/schema/bom-1.7.schema.json).
The least-authority workflow is informed by NIST SP 800-53 AC-6 and NIST SP 800-207/207A, including
the use of telemetry to refine access rights; those sources do not endorse this implementation or
make short-window non-use sufficient evidence for removal.
The exact relationship profile is informed by NIST SP 800-205's subject/object/operation model and
RFC 9396's explicit treatment of combined fields as a product; it does not claim conformance to
either source.
The command-artifact binding is informed by NIST SSDF's release-integrity and provenance practices
and SLSA's requirement to verify that an attestation subject matches the artifact digest. It is a
local unsigned observation, not SSDF or SLSA conformance and not builder or deployment provenance.
The AABOM is an experimental AAU profile, not a NIST, CISA, OWASP, Ecma, CycloneDX, SPDX, or
government standard and not an assertion of conformance by those organizations.

The 2026 guidance distinguishes the SBOM author from the component producer and states that it
does not create new requirements. This AABOM's CycloneDX view remains a scope-limited projection,
not a complete inventory of software contents or a minimum-elements conformance assessment.
In particular, an omitted dependency-graph entry for a projected child must not be interpreted
as proof that the child has no dependencies. The `aau:agent:generation-context` extension is not
a substitute for a standard `metadata.lifecycles` declaration or proof of build-time collection.

See the [premise-checked research notes](RESEARCH_NOTES.md) for the gap analysis, design decisions,
transfer limits, and primary-source ledger.
