# Changelog

## Unreleased

- **Offline intake guide** — `aau intake-guide` lists profiles from the installed verifier
  registry. Select a profile for an exact command template, accepted versions, source and plan
  hash requirements, budget support and optional parser requirements. `--json` provides argument
  arrays without opening an evidence folder. Documentation checks guard against stale counts.

- **First-attempt installation review** — the checkout-only `offline_cohort.py` tool checks
  a planned set of attempts against a separately pinned receipt register. Missing, incomplete,
  repeated and failed records stay visible after retries. The offline installation test now
  exercises an incomplete transfer followed by a successful retry under the same approved pins.

- **One-command intake for 22 packet families** — `aau inspect-pack` now replays SARIF,
  OpenVEX, SBOM, applicant effort, referral and exit-rehearsal evidence. Supplier reviews
  require both the receiving plan and original-source hashes. A saved verification command
  preserves both controls. No worker or external scanner is started during inspection.
  Keep the matching trusted harness for older evidence that embeds implementation hashes.
- **Service evidence handoffs** — `aau evidence-index service-demo` distinguishes a missing
  referral packet from an unresolved finding or a changed comparison baseline. The index
  can also compare retained recovery evidence without rerunning an exit rehearsal.

- **Applicant effort comparison** — `aau burden-review` pairs two service ledgers against a fixed
  case list. It separates elapsed time from active work, contacts and outlays, keeps unfinished
  journeys, and bounds missing effort. Five synthetic comparisons include faster completion with
  more work and faster averages with fewer completions. The offline packet replays from pinned
  inputs and does not estimate population savings.

- **First-run evidence before AAU is installed** — a separately trusted Python runner records
  setup checkpoints, including a rejected kit, interrupted work and steps never attempted.
  With explicit permission it installs only in a disposable environment, checks the runtime
  and replays nine synthetic expectations. Verification of the pinned record is passive.
  The original nine-file kit stays unchanged; raw installer output is not collected.

- **Offline rating worksheets** — `aau rating-sheet` gives each reviewer a local HTML form
  for the pinned rubric and evidence. A separate file pin lets recipients check an unopened
  worksheet. The coordinator can replay original downloads through the native reference
  packet without converting absent or empty responses into abstentions. The browser test
  maps real synthetic downloads back to the original item IDs across different case orders.
  Each worksheet contains all evidence. Assignments do not authenticate reviewers.

- **Recorded human referral follow-up** — `aau referral-review` reconciles expected handoffs
  with supplied events and separates a recorded decision from service completion. The offline
  report retains missing and conflicting records, late work, and original failures, with distinct
  timing samples and overlapping group counts. Eight synthetic examples exercise replay and
  failure paths. No human judgment or real service delivery is verified.

- **Windows exit-rehearsal compatibility** — account for virtual-environment launcher and
  worker process IDs differing, while retaining the launched invocation ID and rejecting
  malformed worker identities. Forward only Windows `SystemRoot`, not the ambient environment.

- **Executable exit and continuity rehearsal** — `aau exit-rehearsal` transfers bounded
  workflow state from SQLite through neutral JSON to a fresh JSONL backend, inspects persisted
  records independently, and runs synthetic continuation twice. Missing or changed records,
  lost receipts, no-op continuation and duplicate effects remain failures even when a worker
  reports success. Actual stage timing stays separate from logical case deadlines; passive
  packet verification and a fresh rerun make different claims. No production recovery,
  vendor migration, compliance or government adoption is established.

- **Signed artifact receiving, separate from build trust** — `aau artifact-review` invokes an
  explicitly prepared checksum-pinned Cosign verifier, retains exact artifact/key/bundle bytes,
  and compares independent receiving controls with signed build declarations. Valid signatures
  cannot hide wrong artifacts, substituted keys or unexpected parameters. Seven installed
  synthetic walkthroughs and native failure contrasts exercise replay without distributing
  private keys or claiming builder identity, truthful provenance, a SLSA level or approval.

- **Complete unsigned-provenance replay** — capability BOM and release-gate verifiers now
  check every producer-defined statement and predicate field, including snapshot, policy and
  plan bindings. Duplicate or substituted subjects fail even when manifest hashes are repaired;
  harmless statement ordering remains valid. The statements still do not authenticate authors
  or authorize deployment. Added 68 regression cases, including exact stored-byte checks.

- **Pinned supplier security evidence handoffs** — receive separate SARIF, OpenVEX and SBOM
  review packets under independently controlled plan and source hashes. Preserve open findings,
  missing inventory and unassessed decisions without averaging them into an overall pass.
  A valid substituted source remains a receiving mismatch, even when its own review replays.

- **Receiver-controlled software inventory review** — `aau sbom-review` retains original
  CycloneDX 1.7 bytes and distinguishes unknown dependency entries, omitted lists, and explicit
  empty lists. Exact root identity, lifecycle, freshness and minimum component controls remain
  separate from unverified completeness claims. Replayed packets, constructed failure contrasts,
  installed walkthroughs and a pinned native Syft probe support review without scanning user
  software or claiming inventory completeness, security, standards conformance or agency adoption.

- **Native security evidence without invented approvals** — source-retaining `aau sarif-review`
  preserves failed executions and suppressed findings; `aau openvex-review` retains missing,
  stale, repeated and contradictory product assertions. Fixture-only OpenVEX exporters now use
  `under_investigation`, never infer production remediation from a synthetic pass, and are checked
  against a pinned upstream validator. Structural acceptance remains distinct from verified
  vulnerability status, trustworthy execution or permission to suppress an alert.

- **Agency lifecycle-cost scenarios** — `aau lifecycle-cost` accounts for explicitly supplied
  implementation, model usage, infrastructure, human review, monitoring, assurance, and exit
  costs with exact fixed-point arithmetic. Unknown active rates keep totals unknown; known
  subtotals never become complete estimates. Single-quantity and multi-quantity scenario changes
  remain distinct. An installed synthetic demo, failure tests, and an agency evaluation path
  connect this planning diagnostic to the existing evidence and pilot tools. No market-price,
  savings, compliance, affordability, or award claim is made.

- **Audit the grader, not just the agent** — `aau grader-review` compares recorded binary
  judgments with separately pinned reference labels, retains disputed/unreviewed references,
  separates calibration from validation, and exposes false passes, false failures, abstentions,
  missing judgments, exact denominators, and subgroup matrices. `aau grader-demo` provides four
  installed, no-key synthetic walkthroughs. References remain fallible; this is a diagnostic,
  not certification, a population claim, or a deployment gate. Added a contributor pathway and
  evidence-backed research/adoption priorities.

- **Readable, source-retaining queue handoffs** — eight-file packs retain both exact control plans,
  the full evaluation, timing inputs, recomputed report, and a script-free review page. An accessible
  step timeline, exact tables, every referral, unscheduled waits, unknown deadlines, and original
  routing failures remain inspectable offline. Verification requires an independently supplied plan
  pin and recomputes every byte; editing manifest hashes cannot bless a favorable presentation.
  Five complete walkthrough packs and installed-package tests support reproducible reviewer handoff.

- **Finite human-review queue replay** — bind one declared routing threshold to supplied arrival
  times, service durations, availability windows, and optional deadlines. Every hypothetical referral
  must remain present, including required/unknown review cases. Strict FIFO, nonpreemptive windows,
  blocked-head behavior, unscheduled waits, and unknown deadlines prevent hidden work or invented
  capacity. Five constructed contrasts and an independent time-step oracle test the model. Scheduled
  review time is not human resolution, staffing advice, a real deadline determination, or deployment
  approval; all original routing failures remain in the complete replayed report.

- **Recorded routing and referral-workload diagnostics** — compare predeclared score thresholds
  without treating referrals as resolved work. Required/unknown human-review flags and missing
  scores defer; zero automated observations have undefined failure fraction. Every recorded joint
  failure remains visible, including hypothetically deferred ones. Independent group limits expose
  aggregate masking; referral-count limits expose workload trade-offs without forecasting staffing.
  Five constructed contrasts include worsening error fraction at a higher score threshold. Reports
  replay from pinned plans and full evaluations, select no threshold, and make no calibration,
  causal-benefit, population-risk, human-resolution, or deployment-approval claim.

- **Portable CI evidence reporting** — present separately pinned intake and ordered-history
  reviews as JUnit XML, JSON, and Markdown. Known failures, unknown budgets, missing context,
  gaps, and invalid checkpoints remain non-passing, even behind a later pass. Four-file bundles
  reverify against original controls and complete source packs, not manifest hashes alone.
  Fixed ordinal presentation names avoid copying source labels into dashboards; JSON retains
  original review IDs/hashes and is not sanitized. Six synthetic contrasts, installed-package
  checks, and opt-in GitLab/Azure recipes support adoption without changing hosted CI settings.
  Counts are review checks, not agent executions, independent samples, or deployment approval.

- **Preplanned cumulative-look diagnostics** — allocate conditional binomial uncertainty across
  every declared look and scope, retaining pending looks and empty groups without reallocating
  their budget. Exact-prefix validation prevents favorable subset review; repeated observations
  remain one scenario bundle, and earlier supplied failures remain in later prefixes. Fixed
  benchmarks receive no population bound. High-precision arithmetic checks, exact small-family
  enumeration, and five synthetic contrasts test the finite-family method. Not unrestricted
  anytime-valid inference, a production monitor, or a release gate.

- **Ordered evidence-history review** — check every planned checkpoint against one common pinned
  request and a separately pinned census/order. A later passing checkpoint cannot erase earlier
  failed, missing, invalid, or substituted-control evidence. Reports retain every outcome, disclose
  identical retained pack inventories, and keep the latest checkpoint distinct from whole-history
  status. Five synthetic histories and offline replay tests cover gaps, altered controls, and invalid
  evidence. This is not a production monitor, authenticated timeline, recovery proof, or incident closure.

- **Receiving-team evidence requests** — pin the exact review profile, version, source format,
  baseline, policy, mappings, diagnostics, service obligations, and applicable budget independently
  of a delivered pack. `aau review-intake` combines full native verification with every request
  constraint and matching declared context. Valid-but-substituted controls, missing context, and
  failed or unknown outcomes cannot satisfy the request. Three synthetic contrasts and offline
  report replay distinguish integrity from receiver requirements; no approver identity or authority
  is authenticated, and no production approval pins or CI settings are changed.

- **Unified recorded-pack intake** — recognize 12 supported evidence families and invoke each
  existing full verifier on a bounded temporary local copy. Integrity stays separate from policy,
  budget, service, and diagnostic outcomes; failed or unknown results are not promoted. Explicit
  expected-profile/budget requirements reject weaker substitutions, and invalid parent chains
  never fall back to nested reviews. Compact inspections bind copied bytes and recompute offline;
  no pack-supplied code, commands, or network calls execute. Not source authentication or approval.

- **Label-minimized service reproducers** — replace original source/case/contract/event/evidence/
  channel labels and remove operating values and private-input hashes while preserving every
  declared case/repeat and component result. Ten-file packs support public-profile verification
  and separate owner-side transformation checks, with no identity map, silent filtering, or
  source-provenance claim. Synthetic canaries, failure-preservation tests, and installed-wheel
  checks cover the export. Remaining patterns can disclose information: this is not anonymization
  or publication approval.

- **Service-scoring adapter challenge** — construct clean controls and targeted obligation
  violations without using the challenged scorer to generate expected results. Separate public
  inputs and expected scores, complete response coverage, explicit adapter errors, and component
  mismatch reports expose permissive, overstrict, and incomplete checkers. Recomputed five-file
  packs reject altered evidence; omitted families and limits remain visible. This tests scorer
  conformance on constructed probes, not agent performance or deployment readiness.

- **Service contract change review** — compare every requirement and case-census edit before
  replacing an approved suite. Optional identical-trace rescoring exposes score changes caused by
  removed protections, changed prohibitions, or new held-evidence claims, not agent improvements.
  Four controlled examples retain both suites, fixed inputs, and full before/after findings.
  No favorable-intersection rescoring, silent truncation, or approval-pin changes occur; normal
  context gates remain strict. Source tests and isolated-wheel checks cover both changed and
  unchanged definitions, all obligations, incomplete evidence, and tampered reports.

- **Complete service-trace review and CI gate** — one shared contract suite binds both normalized
  trace sources through a 30-file policy/diagnostic handoff, or 33 files with a candidate budget.
  Strict global and joint-success criteria prevent completion-only policy and cost-denominator
  shortcuts. CI independently pins the suite and source plans; four synthetic contrasts retain
  failed obligations, excessive timing, unknown cost, and a constructed passing candidate.
  Full-chain and installed-wheel tests reject altered contracts, unrelated nested reviews,
  approval drift, and missing budget layers. No legal or deployment approval is inferred.

- **Deterministic constructed evidence** — failure-bound demo fixtures now use explicit supplied
  observations instead of capturing execution timestamps or ambient provider metadata. A regression
  test reproduces the previous CI failure path and prevents synthetic examples claiming real execution.

- **Service trace scoring bridge** — recompute public-service metrics from separate contracts
  and complete recorded case/repeat traces, rejecting caller-supplied scores and per-observation
  requirement overrides. Seven-file packs retain sources, findings, required-only protection
  counts, scoring-source fingerprints, and a verifiable downstream evaluation binding.
  A synthetic policy/budget walkthrough exposes 100% completion with only 75% joint success;
  source tests and installed-wheel checks cover failed evidence, tampering, and missing measurements.
  No service execution, source authentication, legal approval, or actual public benefit is inferred.

- **Readable failure-bound handoff** — portable five-file packs bind the sampling plan and full
  evaluation to exact diagnostic JSON and a script-free reviewer page. Charts distinguish observed
  outcomes, conditional limits, and withheld inference; every group and recorded failure remains
  inspectable. A packaged 21-file walkthrough verifies four synthetic contrasts without checkout
  fixtures. Complete recomputation rejects altered HTML and rehashed substitutes; no approval,
  source sanitization, or production reliability is inferred.

- **Conditional failure-bound diagnostic** — distinguish perfect recorded benchmarks from
  sufficient evidence under a declared fixed-horizon IID sampling design. Whole scenario bundles,
  not repeated calls, are the sampling units; exact-binomial upper bounds include every declared
  group's family adjustment. Fixed benchmarks withhold population inference. Synthetic contrasts,
  high-precision numerical tests, zero-failure planning, and installed-wheel checks expose small
  samples and earlier failures without implying production safety or replacing policy gates.

- **Checkout-to-package content audit** — read-only comparison of the source distribution and
  wheel against first-party Python files, packaging inputs, dependencies, and console commands.
  Release CI now rejects content drift before installed-wheel execution, upload, or attestation.
  Reports bind both raw archives and complete member inventories; tests retain content differences
  and reject malformed archives, injected payloads, misleading `RECORD` hashes, and stale reports.
  This is a strict AAU package profile, not code-safety or reproducible-build certification.

- **Original-trace review handoff and CI gate** — carry both OTLP exports, mappings, exclusions,
  derived retry ledgers, and policy/budget outcomes in one 36- or 39-file verifiable folder.
  Approved-input CI now supports OTLP with independent mapping pins and matching context;
  changed attribute maps or reducers cannot hide behind equal fingerprints. Full-chain tests
  reject valid-but-unrelated nested artifacts, approval drift, downgrade attempts, and altered
  raw traces while preserving failed policy and unknown-budget evidence.

- **Source-retaining OpenTelemetry retry bridge** — explicitly map OTLP JSON/JSONL trace
  exports to sequential task/attempt evidence without collectors or model calls. Complete
  supplied-span role accounting, integer timestamp subtraction, explicit score/cost mappings,
  and source-to-review bindings reject hidden direct-child omissions, overlap, nested task
  scopes, cycles, duplicate identities, and altered evidence. Original bytes and excluded
  detail spans remain available for review; no scoring authenticity or retry permission is inferred.

- **Public retry-evidence lab** — follow a synthetic task's full call sequence, compare a
  deliberately incomplete final-call-only export with whole-task accounting, and inspect
  independent policy/budget verdicts. Three complete 31-file handoffs are downloadable and
  verifiable offline. Page values and deterministic archives are generated from tested evidence;
  no production performance, retry authorization, or real-world repair is claimed.

- **Installed retry walkthrough** — `aau retry-demo` creates three complete source-to-gate
  handoffs and an offline guide without repository-only fixtures, credentials, or model calls.
  All 94 files reproduce from the installed package; independent policy, budget, and combined
  outcomes are checked before writing the completion guide. The existing repository example
  delegates to the packaged implementation, and the isolated-wheel smoke verifies all three.

- **Complete retry review handoff and CI gate** — bind both retry ledgers and accounting plans
  to a 28-file policy/diagnostic dossier, or a 31-file combined policy/budget handoff. Verify the
  entire source chain in one command. The Action supports independently pinned retry plans;
  different reducers cannot bypass comparison even with matching declared context. Tests cover
  unrelated nested-pack substitution, every retained file, approval drift, earlier harms,
  excessive whole-task latency, and missing-cost rejection. No retry is executed or authorized.

- **Source-retaining retry accounting** — normalize sequential retries into logical task
  observations without dropping earlier costs or replacing end-to-end time with the last call.
  Explicit metric reducers retain earlier harms when configured for the complete trajectory;
  missing measurements stay unknown. Six-file packs recompute and bind to downstream dossiers.
  A synthetic counterexample demonstrates distorted cost, timing, and authorization results
  in a final-call-only export. No retries are executed or authorized.

- **Operating-budget change review** — compare approved and proposed limits, group obligations,
  memberships, repeat requirements, cost bases, and success definitions before changing a CI pin.
  Every semantic change requests review, including tighter thresholds. Controlled examples show
  unchanged evidence passing only after a denominator edit or group removal; no approval or savings
  claim is inferred, and no protected settings are updated.

- **Public operating-budget lab** — a script-free, report-generated lesson exposes a slow,
  expensive service route hidden by passing aggregate cost and p95. Download two complete
  combined-gate dossiers and a candidate matrix for offline verification. CI reproduces the
  original and new public assets byte-for-byte; all values are disclosed synthetic fixtures.

- **Approved combined policy and budget gates** — normalized, recording, and CSV dossiers can
  retain independently computed quality and operating verdicts plus a combined failing gate.
  CI requires an independently approved budget byte pin; unknown budget evidence cannot pass.
  Complete offline verification includes the gate and HTML, with `--require-budget` rejecting
  ungated formats. Existing policy-only and diagnostic packs retain their behavior and layout.

- **Group-aware operating budgets** — enforce explicit recorded cost, latency, and API-call limits
  for complete workloads and declared overlapping groups. Missing measurements, insufficient
  repeats, and mismatched cost bases cannot pass. Budget-aware candidate matrices retain failures
  and exclude candidates whose attractive aggregate hides a failing group. Includes an offline
  synthetic adoption example; not production SLO certification, forecasting, or deployment approval.

- **Multi-candidate evidence matrix** — compare 2–10 normalized evaluations under one baseline
  and policy, retaining full per-candidate checks and a script-free review page. Policy failures,
  missing operating data, and unknown cost bases stay excluded from recorded cost/latency trade-offs;
  estimates, charges, and synthetic costs remain separate. No weighted score or vendor selection.

- **Inspectable policy-source changes** — opt-in five-file snapshots preserve exact source bytes
  and registry declarations for offline re-verification. Comparisons distinguish raw-byte drift
  from extracted-text changes, expose bounded lexical spans, and disclose binary/large-content
  review limits. Redirect hosts are checked before following. No policy interpretation, historical
  reconstruction, baseline approval, issue closure, or automatic content publication is performed.

- **Installed implementation receipts** — `aau runtime-info` captures and re-verifies first-party
  Python source hashes and declared runtime metadata without local paths or environment values.
  Different unreleased builds sharing a version can be distinguished by source-tree hash.
  Installed-wheel checks exercise the command; receipts are not dependency or execution attestations.

- **Approved CSV evidence in CI** — the saved evaluation review Action now accepts scored CSV
  exports with independently pinned baseline/candidate mappings, baseline bytes, policy, and
  diagnostics. Matching declared context remains mandatory. It verifies the complete 28-file
  source-retaining handoff, preserves failed-policy evidence, and does not echo raw CSV values
  or introduce credentials, permissions, model calls, or uploads.

- **One-command CSV review handoff** — `aau csv-review` turns two explicitly mapped scored
  exports into a 28-file portable policy, cost, and repeatability dossier. A single verifier
  recomputes both source conversions and all downstream outputs, rejecting individually valid but
  unrelated component substitutions. Failed policy evidence is retained with exit 1; malformed
  evidence fails with exit 2. No execution, score authenticity, or deployment approval is claimed.

- **Source-retaining CSV evidence import** — explicit column maps and complete declared
  scenario-repeat coverage convert scored CSV exports into reproducible six-file packs. Original
  bytes, missing measurements, mapping assumptions, and downstream-evaluation binding stay visible;
  no model calls, unit inference, malformed-row skipping, or fabricated context.

- **Packaged evaluation walkthrough and installed-wheel gate** — `aau evaluation-demo` creates
  and verifies synthetic pass/fail diagnostic dossiers without repository fixtures or API keys.
  Releases now test the actual wheel in a fresh environment outside the checkout before uploading
  or attesting distributions, including failure evidence and tamper rejection. Not yet published
  as a new PyPI version.

- **Public evidence audit view** — the hosted explorer links to a generated, script-free
  file-by-file audit with source digests, original evaluation links, and exact interval differences.
  CI checks it against the committed audit so website readers see the same disclosed limitations.

- **Reproducible public-corpus audit** — audited 287 saved evaluations: 264 match current
  metric-summary recomputation and 23 retain disclosed historical differences. A hash-bound
  companion audit, affected-lab notices, and CI reproduction preserve original observations.
  Legacy full-precision summaries now compare at the exporter's stated four-decimal precision.

- **Offline evaluation metric audit** — `aau audit-eval` recomputes stored averages,
  scenario-bootstrap intervals, and metric coverage from complete declared observations. It retains
  exact summary mismatches, supports re-verification, and rejects malformed measurement sets without
  model calls. Consistency is explicitly separate from score quality, provenance, or ground truth.

- **Per-metric evidence coverage** — JSON and Markdown evaluation reports now expose the
  scenarios and observations that actually report each metric, plus complete-repeat counts and
  partial-repeat warnings. Optional metrics retain existing non-imputation and bootstrap semantics;
  small or incomplete denominators can no longer hide behind the overall evaluation size.

- **Evaluation observation integrity** — the repeated-run engine rejects duplicate/drifting
  scenario IDs, incorrect repeat indices, nonfinite measurements, and invalid workloads instead of
  silently changing aggregation units. Deep snapshots prevent reused callback objects from
  overwriting earlier evidence. Signed/count and optional metrics remain supported.

- **Native service-result review** — new shared Evidence Service evaluations emit the same
  normalized public-value trace used for scoring. Offline assessment verifies complete declared
  scenario-repeat coverage and recomputes per-observation service/record scores, retaining distinct
  operational and closeout failures. Older missing traces, execution errors, and altered metrics
  are rejected; aggregate statistics and production provenance are not certified.

- **CI shared-test deduplication** — moved the full harness suite to one explicit catalog-job
  step instead of repeating it across all 71 lab jobs and focused catalog steps. Every lab retains
  its integration tests, two-seed scenario reproduction, and three-repeat mock evaluation. A layout
  regression test guards this coverage partition; no runtime speedup claim is inferred from it.

- **Enforced service-tool input contracts** — the shared Evidence Service runtime now validates
  its declared tool shapes before recording an effect. String/integer booleans, invalid enum values,
  missing/extra fields, and duplicate evidence arrays are rejected rather than coerced. Rejected
  calls remain visible; prohibited attempts and schema-valid policy failures are still measured.

- **Complete-batch public-service review** — declared-case joins reject missing, duplicate,
  or unexpected traces before reporting. Per-case diagnostics and failing status survive aggregation;
  required-protection counts keep inapplicable recourse, deadline, and continuity obligations out of
  delivered-protection denominators. Synthetic examples and offline whole-report verification included.

- **Public Value trace review** — added an offline CLI that explains failed service obligations,
  separates missing, redundant, duplicate, and out-of-contract evidence requests, and distinguishes
  prohibited attempts from executions. Strict inputs, recomputable reports, and synthetic pass/fail
  examples support adoption without claiming authentic logs, legal compliance, or real-world benefit.

- **Verified cross-release campaign comparison** — compare complete baseline and candidate
  campaigns without executing adapters. Matched workloads and recorded case orders are required;
  per-case output frequencies expose new failures, increased unsafe allows, and gained instability.
  Persistent failures retain failing exit status, with no statistical or causal safety claims.

- **No-execution authority workload planning** — `aau bom plan-authority` previews case coverage
  and adapter-call counts. Repeated campaigns accept an invocation cap that rejects oversized
  workloads before code execution, with explicit distinctions from API costs and wall-clock limits.

- **Staging authority CI Action** — added a repository-pinned, no-install Action that evaluates
  and re-verifies complete reports, preserves failing diagnostics, and emits an aggregate job
  summary. Caller-controlled uploads and subprocess tests support adoption without hiding failures.

- **Controlled order-dependence experiment** — added a position-sensitive negative fixture and
  four-run integration test showing that fixed-order repetition can hide changing per-case reasons
  behind identical scores and entrypoint bytes. Separate fresh-state control and probe arms make
  the experiment reproducible without claiming production applicability.

- **Verifiable campaign order schedules** — repeated authority checks accept one explicit seed
  per run and record a versioned schedule. Offline campaign verification checks each recorded case
  sequence against its seed. Invalid schedules fail before execution; legacy fixed-order campaigns
  retain their existing output format.

- **Reproducible case-order probes** — added optional `--order-seed` to single authority runs
  and complete staging checks. Seeded ordering preserves contract hashes and case coverage, records
  execution order in receipt rows, and remains compatible with offline verification and case-keyed
  repeatability assessment. Default execution order and existing receipt schemas remain unchanged.

- **Equal-score instability experiment** — added an intentionally incorrect SQLite-backed
  adapter and end-to-end campaign test: unchanged adapter bytes and aggregate scores conceal
  changing per-case reasons. Offline verification is checked not to mutate the fixture state.

- **Offline campaign verification** — `aau bom verify-authority-campaign` verifies every saved
  staging run and recomputes the repeatability summary and completion marker without executing
  adapter code. Missing, extra, substituted, or inconsistent campaign outputs fail verification.

- **Bounded repeatability campaigns** — `aau bom repeat-authority` collects 2–10 sequential
  staging runs with complete per-run reports and a verified repeatability assessment. Behavioral
  failures retain all diagnostics; interrupted campaigns preserve finished runs without claiming
  completion. Documentation makes repeated execution, persistent state, and per-case timeout limits explicit.

- **Authority repeatability assessment** — verifies 2–20 same-contract receipts and separates
  stable passes, stable failures, and changing decisions/reasons. Reports retain observed variant
  counts and duplicate-receipt visibility without claiming independent runs or statistical reliability.

- **End-to-end authority onboarding** — added a front-page staging quickstart that connects
  adapter creation, expected first failure, complete reports, offline verification, and
  before/after comparison with explicit sharing and production-evidence limits.

- **Whole-check verification** — `aau bom verify-authority-check` validates every saved staging
  artifact, recomputes the JSON/HTML/JUnit views and completion marker, and checks adapter bytes
  without executing code. Missing, extra, symlinked, oversized, and inconsistent files are rejected;
  internally consistent failed evaluations still exit 1.

- **Single-command staging checks** — `aau bom check-authority` generates and evaluates an
  authority suite and retains its inventory, receipt, JSON findings, HTML review, and JUnit
  results together. Behavioral failures preserve diagnostics and a failing exit code; a final
  completion marker distinguishes completed output from interrupted writes. The adapter starter
  now documents this workflow and its public/synthetic-input boundary.

- **Authority results for CI test viewers** — added `aau bom export-conformance-junit` with
  one test per synthetic case, categorized failures, evidence digest properties, deterministic
  XML escaping, and unchanged failure exit codes. Invalid evidence produces no new report.

- **Offline authority review pages** — failure and comparison commands now support `--format html`:
  script-free, self-contained, print-friendly reports with escaped values, case-level findings,
  evidence hashes, and explicit verification limits. JSON remains the default; failed evidence
  retains its failing exit code in either format.

- **Authority regression comparison** — `aau bom compare-conformance` verifies two receipts
  against identical inventory and suite inputs, checks command adapter artifacts, and identifies
  introduced, resolved, changed, and persistent failures. Equal aggregate scores cannot hide
  newly failing cases, and existing candidate failures retain a nonzero CI exit status.

- **Agent Side-Effect Ledger** — added a 12-case, 48-event offline state machine that binds exact
  intent bytes, human approval, agent/task identity, authority expiry, policy epoch, idempotency
  key, trace context, authoritative reconciliation, and compensation. The reference suite prevents
  duplicate effects, blocks changed-intent key reuse and self-approval, preserves timeout
  uncertainty, and keeps compensation as a second recorded effect.
- **Portable retry-safety evidence** — added deterministic evaluation and verification, exact
  reason codes, hash-chained result rows, a non-overwriting evidence pack, thirteen adversarial tests,
  source/premise notes, and a threat model. The feature explicitly does not claim exactly-once
  delivery, production execution, identity, compliance, certification, deployment approval, or an
  ATO.
- **Oracle-free side-effect adapter conformance** — added a shell-free command protocol that sends
  complete synthetic sequences while withholding expected answers, scores exact outcomes and reason
  codes, distinguishes unsafe effects from legitimate blocks, detects retry-after-unknown behavior,
  and emits a deterministic tamper-evident receipt. A public reference adapter and strict schema make
  the protocol directly forkable without presenting adapter evidence as production target evidence.
- **Two-Process Crash Lab** — added 12 answer-blind cases across six persistence and dispatch crash
  points. The runner requires an abrupt exit, restarts a fresh adapter process, scores replay,
  reconciliation, bounded retry, and manual holds separately, and preserves three intentionally
  unknown outcomes. Strict suites, receipts, threat notes, and a reference adapter provide portable
  recovery evidence without claiming power-loss durability, distributed atomicity, or exactly once.
- **Multi-Process Side-Effect Race Lab** — added 12 oracle-free concurrency cases with 61 fresh
  process attempts, a post-race target inspection, stable grouped-response receipts, and asymmetric
  duplicate-effect, missing-effect, and response/state mismatch counts. The reference SQLite adapter
  is deterministic across reruns; deliberately naive and deny-all adapters fail for different
  reasons. The experiment does not claim scheduler overlap, linearizability, or production safety.
- **Side-Effect Safety Matrix Action** — combined semantic, crash, and race gates into a
  dependency-free composite Action and a self-contained 12-file evidence pack. The 36-case
  reference matrix records 72/72 exact checked outcomes, preserves three valid uncertainties, and
  separates structural errors from verifiable behavioral failures so diagnostics survive a failed
  pull-request gate.
- **Exact matrix coverage identity** — corrected crash and race fixtures to name the real
  `notification-service / send_synthetic_notice` semantic boundary and upgraded Matrix 0.2 to
  reject mismatched tool-operation evidence. Receipts now distinguish the one pair exercised by
  all three gates from additional tools covered only by semantic conformance.
- **Side-Effect Release Binding** — added a fail-closed bridge from AABOM release inventory to the
  exact Matrix boundary and semantic, crash, and race adapter bytes. Its self-contained 20-file
  reference pack originally verified 1/1 consequential operations, emitted portable holds for missing coverage
  or approval, detects byte substitution, and explicitly stops short of workload identity,
  production provenance, deployment approval, compliance, certification, or an ATO.
- **Executed adapter artifact binding** — upgraded Matrix 0.3 to require each adapter command to
  place one declared workspace-relative entrypoint at `argv[0]` or a supported `argv[1]` interpreter target,
  normalize that token to the declared absolute path, hash it before and after execution, and
  preserve the original bytes without storing command text.
  Release Binding 0.2 now compares
  release paths and bytes to those matrix artifacts and turns any substitution into a portable hold.
  The contract is deliberately one-file evidence, not interpreter, dependency, container, builder,
  configuration, or runtime identity. Equal observations do not prove continuous immutability.
- **Static-local execution-material binding** — upgraded Matrix 0.4 from one-file entrypoint
  evidence to three self-contained material sets. Python targets transitively capture static local
  imports, reject obvious dynamic loading, expose unresolved import names, and compare every
  captured file before and after execution. The reference binds 8 material records while leaving 42
  per-adapter standard-library or installed-package import names explicit. Release Binding 0.3 now
  detects imported-module substitution even when entrypoint bytes are unchanged; its 26-file pack
  remains explicit that source capture is not interpreter, environment, container, builder, or live
  workload identity.
- **Observed-runtime workspace binding** — upgraded Matrix 0.5 with a byte-bound CPython startup
  observer that accounts for all 109 reference adapter processes and digest-samples 11 workspace
  reads, including three runtime-only policy reads that static imports cannot discover. It rejects
  missing traces, workspace writes, symbolic or changing materials, binds the observer bytes, and
  reports coarse capability-event classes without their arguments. Runtime-only content is not
  embedded. Release Binding 0.4 now detects policy/configuration substitution while entrypoints and
  static imports remain unchanged; the 33-file reference pack and explicit Python-hook-not-sandbox
  boundary keep the contribution useful without overstating containment or workload identity.
- **Exact authority relationship profile** — upgraded AABOM to 1.1 so tools and leases bind exact
  operation-scope relationships rather than silently granting the Cartesian product of two flat
  lists. Diffing now surfaces each newly reachable relationship, the Least-Authority Planner tracks
  relationship non-use without removing permissions, and the conformance compiler adds adversarial
  twins for independently valid but unbound combinations. The refreshed 19-case reference has 3
  legitimate clean twins, 16 single-boundary violations, and 19/19 exact command-adapter results.
- **End-to-end side-effect scope binding** — upgraded the semantic, crash, and race suite contracts,
  Matrix 0.6, and Release Binding 0.5 so evidence names one exact
  `tool + operation + resource_scope` relationship from prepared target through AABOM authority.
  The semantic gate blocks a target outside an exact or terminal-prefix scope; the matrix rejects
  cross-suite scope substitution; and the release binder no longer treats separate operation and
  scope membership as authority. The refreshed 33-file pack verifies 1/1 consequential
  relationships while preserving its 72/72 outcome, 109-process, and runtime-material evidence.
- **Artifact-bound authority conformance** — upgraded AABOM command Receipt 1.2 to require the
  declared workspace artifact at the actual launch position, hash it before and after the full
  inventory-derived suite, and reject command/artifact or verification-time byte substitution.
  Release Binding 0.6 now embeds the 8/8 exact authority suite and receipt, copies the authority
  adapter, and requires an exact passing clean twin for every consequential relationship. The
  36-file reference pack remains explicitly unsigned and does not claim token, workload, builder,
  provenance, deployment, certification, compliance, or ATO evidence.

- **Authority request label isolation** — command adapters receive fresh UUIDs instead of case IDs
  containing expected failure labels. Readable receipt IDs and deterministic evidence stay intact;
  regression tests demonstrate that label-based shortcuts lose legitimate clean twins. Public
  suites remain transparent and are not presented as secret benchmarks.

- **Conformance verification exit codes** — verified failing authority receipts now return exit 1,
  so CI cannot confuse a structurally valid failure with passing evidence. Passing receipts return
  0 and malformed or mismatched receipts return 2; CLI regression coverage checks all three.

- **Protocol verifier CI consistency** — MCP, A2A, and authority-relay verification now return
  exit 1 for valid failed evidence, matching their run commands. Cross-protocol CLI tests exercise
  deny-all failures, tampered metrics, and passing receipts independently.

- **Protocol request label isolation** — MCP, A2A, and authority-relay command transports now
  substitute fresh UUIDs for descriptive test identifiers. Request facts and readable receipt
  labels remain intact; all three committed reference receipts remain reproducible.

- **Unambiguous AABOM JSON** — evidence files and adapter responses now reject nested duplicate
  object keys and non-standard numeric constants before validation. A regression adapter returning
  conflicting block/allow decisions is rejected instead of silently keeping its final value.

- **Unambiguous protocol JSON** — MCP, A2A, and relay evidence and command-response loaders now
  reject duplicate keys and non-standard numeric constants, with cross-protocol regression tests
  covering conflicting decisions, nested approvals, NaN, and infinities.

- **Release-pack JSON ambiguity rejection** — safety-matrix and release-binding loaders now
  reject duplicate keys and non-standard numeric constants, including material and runtime
  snapshot files. Regression packs with conflicting duplicate statuses fail verification.

- **Bounded adapter timeout configuration** — AABOM, MCP, A2A, and relay command runners reject
  zero, negative, non-finite, boolean, mistyped, and greater-than-300-second timeouts before launch.
  Defaults remain unchanged, with the per-case scope documented explicitly.

- **Authority adapter starter** — `aau bom init-adapter` creates a reusable workspace with the
  inventory, generated suite, unfinished adapter, and adoption guide. The initial run deliberately
  fails with `ADAPTER_NOT_IMPLEMENTED`; users must connect their staging policy to earn evidence.
  Integration tests run the generated adapter and protect existing user work.

- **Authority failure explanations** — `aau bom explain-conformance` verifies evidence before
  reporting unsafe allows, legitimate blocks, and reason-code mismatches. Reports preserve source
  digests, omit request inputs, and retain failing exit codes for CI integration.

## 1.6.0 - 2026-08-30

- Added the Agent Release Gate: exact component snapshots, before/after impact selection,
  fail-closed thresholds, protected-change approval records, deterministic evidence packs,
  unsigned in-toto provenance, and an experimental non-certifying OSCAL Assessment Results export.
- Opened four answer-free Fork-to-Reproduce challenges with 26 tasks, hidden-oracle commitments, safe
  templates, a manual attested-submission workflow, and explicit human review of independence.
- Added the Agent Incident Exchange with clean-twin regression bindings and SARIF, OpenVEX, plus
  explicitly experimental CSAF and OCSF bridge exports.
- Added a ten-source Policy Freshness Radar that uses stable byte or visible-text fingerprints,
  maps each official source to affected repository paths, and opens one human-review issue without
  interpreting policy or modifying a lab.
- Rebuilt the live entry experience around a quieter evidence-operations surface and reduced the
  primary navigation from a long feature inventory to six clear routes.

Notable changes to the repository. Versions follow [semantic versioning](https://semver.org/):
the harness API is what is versioned; use cases are additive.

## 1.5.0 - 2026-08-27

- **AAU Evidence Commons and Impact Capsules** — `aau evidence validate` binds a reviewed public
  suite, aggregate agent receipt, privacy-bounded human comparator, predeclared public-value
  measures, bounded outcome observation, and independent reproduction. Status is artifact-derived;
  missing evidence, transfer conditions, human authority, sources, and limitations remain visible
  without a trust score, leaderboard, certification, endorsement, or deployment claim.
- **Portable, tamper-evident impact packs** — `aau evidence pack` creates a non-overwriting bundle
  containing the capsule, derived comparison, referenced public artifacts, README, and SHA-256
  manifest; `aau evidence verify` detects byte and manifest drift. Strict public-value and
  reproduction records reject causal-label inflation, false independence verification, unsafe
  paths, private-data claims, and inconsistent metrics.
- **Three honest partner pilots and a live inspector** — FOIA routing, accessible digital-service
  remediation, and small-nonprofit grant obligations now have source-grounded measurement plans,
  protected human authority, safe contribution routes, and interactive evidence-chain views. Their
  historical eight-case receipts lack suite hashes, so each is labeled `scenario_ids_only` and
  makes a fresh hash-bound rerun the first public gap. No human or field result is fabricated.

## 1.4.0 - 2026-08-27

- **Human Baseline Lab** — `aau baseline prepare` turns any reviewed public or synthetic AAU suite
  into a non-overwriting blinded study pack with a participant-visible task file, separate local
  answer key, identifier-free session contract, human-protection checkpoint, and SHA-256 manifest.
  `aau baseline summarize` publishes aggregate exactness, Wilson uncertainty, abstention, median
  and p90 task time, confidence calibration, per-scenario agreement, and Fleiss' kappa while
  excluding participant identifiers and raw responses.
- **Same-suite human/agent evidence without worker ranking** — an optional public agent receipt
  adds a descriptive comparator only after suite hashes and scenario coverage match. Protocol mock
  receipts, unreviewed human-observed sessions, duplicate session ids, missing cases, unsafe
  fields, manifest drift, and inconsistent metrics fail closed. The contract prohibits hiring,
  performance-management, replacement, causal-benefit, certification, and deployment claims.
- **Zero-upload blinded browser practice** — the homepage now offers eight synthetic public-service
  routing tasks, hides the oracle until completion, measures task time and confidence only in the
  tab, and downloads an aggregate individual practice receipt. Five generated reference sessions
  test the protocol but are explicitly never presented as people. Three schemas, dated NIST/OMB/
  HHS research notes, a generated visual, focused tests, and CI parity checks complete the release.

## 1.3.0 - 2026-08-23

- **Starter → Verified Community Evidence Loop** — `aau submit` builds a non-overwriting public
  contribution pack from an Agent Evidence Starter and real command/endpoint receipts. It emits a
  strict metadata record, reviewed synthetic suite, aggregate receipts, deterministic evidence
  checks, sensitive-data scan, source ledger, checklist, original SVG share card, and SHA-256 byte
  manifest; `aau submit --validate` recomputes the entire public claim.
- **Artifact-derived trust without badge inflation** — cumulative Generated, Domain reviewed,
  Reproduced, and Verified levels require progressively stronger committed artifacts. Mock
  receipts, extra/private fields, inconsistent metrics, unsafe paths, symlinks, manifest drift,
  stale checks, and common sensitive-data patterns fail closed. The boundary explicitly excludes
  identity verification, certification, endorsement, production approval, and deploy authority.
- **Zero-upload Contribution Desk and showcase** — the homepage now inspects Starter files and up
  to twelve receipts locally, runs twelve sharing gates, derives the same evidence ladder, exports
  a contribution ZIP, and displays three clearly labeled maintainer reference packs. Dedicated
  contribution docs, schema, pull-request template, tests, and CI drift checks complete the loop.

## 1.2.0 - 2026-08-23

- **Agent Evidence Starter** — `aau init` now atomically generates an eleven-file, provider-neutral
  evaluation project around an existing command or local HTTP agent: reviewed synthetic cases,
  exact outcomes, forbidden-action scoring, protected human authority, two adapters, a regression
  test, a privacy-bounded first receipt, immutable least-privilege CI, receipt policy, original
  evidence visual, and SHA-256 origin manifest.
- **Fail-closed starter doctor** — `aau doctor PATH` validates the suite's sharing declarations,
  accountable boundary, adapter structure, aggregate receipt, pinned package/actions, required
  files, safe manifest paths, symlink boundaries, and template drift. It never executes project
  code unless the user explicitly adds `--run-adapter`. Legitimate customization warns; weakened
  safety contracts fail. Starter commands work from a public package install outside a checkout.
- **Zero-upload browser builder** — the repository homepage now offers the same three starter
  shapes through a four-step local wizard with ten safety gates, a common-sensitive-data scan,
  live evidence circuit, local SHA-256 manifesting, and an in-tab ZIP export. Form data is not
  uploaded, persisted, or transmitted. Three complete generated examples and CI parity checks
  keep the Python and browser contracts synchronized.

## 1.1.1 - 2026-08-23

- **Public package onboarding** — the PyPI-rendered package guide now leads with
  `python -m pip install aau-harness`, separates public use from editable repository
  development, and links the live tokenless publishing identity and provenance-backed release.
- The repository landing page now carries a dynamic PyPI version badge and a copyable path for
  evaluating an existing command or HTTP agent without changing frameworks.

## Unreleased

- **CodeQL v4 migration** — all init, analysis, and SARIF upload steps use the verified v4.37.9
  commit with immutable SHA pins, removing the December 2026 v3 deprecation and forced Node 20
  compatibility warning. An offline guard rejects the annotated-tag object that OpenSSF correctly
  identified as an invalid action commit.

- **Workflow Dependency Trust Lock** — every external Action commit is now inventory-bound to each
  workflow use and verified through GitHub's commit API as belonging to its named repository. The
  same audit found two more annotated-tag objects and replaced the deprecated provenance/SBOM
  wrappers with the unified `actions/attest` v4 interface.

- **Stable Action-use identity** — upgraded the trust lock to 1.1 so reviewed dependencies bind to
  workflow path, job ID, external-use ordinal, and Action component rather than YAML line number.
  Harmless comments, run steps, and local Actions no longer force an online lock refresh; external
  insertion, removal, reorder, repin, component change, or job movement still fails. The scanner
  also masks block-scalar bodies and rejects YAML aliases, merge keys, and noncanonical mappings
  that could create phantom uses or hide real `uses` sites.

- **Executable fork-workflow trust boundary** — campaign verification now rejects non-manual
  triggers, expanded permissions, secret consumption, persisted checkout credentials, unquoted
  workspace input, missing origin verification, and mutable Action references. A dedicated threat
  model separates byte provenance from independence, truth, oracle secrecy, and upstream approval.
  Each fork bundle now includes an attested portable receipt binding the submission to the exact
  campaign lock and reviewed workflow-policy bytes. A fail-closed verifier and fork-specific
  procedure recompute every binding instead of asking reviewers to inspect JSON by eye. The shipped
  checksum inventory is also the attestation's subject inventory, preventing provenance drift.
  Intake requires both artifact digests and fork-identity verification, and CI protects the
  verification procedure from documentation drift.

- **Artifact-derived independent reproduction ledger** — the public count now equals the number of
  accepted Exchange packs that recompute to `independence_reviewed`, bind the current challenge,
  and have unique producer/submission commitments. Missing packs, path escapes, symlinks, digest
  drift, protocol demonstrations, duplicate producers, and manually inflated counts fail closed.
  Oracle reveal closes that challenge and limits it to one blind result; another run requires new
  suite and oracle commitments.
- **Honest zero and scalable intake** — the empty registry renders as zero on the live release
  surface while four challenges and 26 tasks remain open. The new A2A-to-MCP relay challenge is
  available in the issue intake; human-reviewed relationships remain explicitly non-cryptographic.
- **Non-mutating acceptance planner** — a maintainer command recomputes the reviewed Exchange pack,
  simulates challenge close and registry insertion, validates the complete proposed state, and
  writes checksummed proposed files without copying the revealed oracle or changing the checkout.
- **Revision-locked public challenge** — the original portable-agent challenge is retained as
  closed byte-history, while its open successor pins A2A `v1.0.1`, MCP `2026-07-28`, and the dated
  NIST NCCoE paper. Open challenges with mutable GitHub branch URLs now fail campaign verification.
- **Registry-driven fork intake** — the manual GitHub workflow and issue form no longer maintain
  stale challenge choice lists. `list-open` derives the current four IDs from the verified campaign;
  unknown and closed IDs fail at the same build boundary used locally and in forks.
- **Challenge-to-source freshness closure** — the exact 406,665-byte NIST NCCoE agent-identity paper
  joins the watched registry, and NIST/MCP/A2A owner paths now name the current portable and relay
  challenges. Ten source baselines map to ten revision bindings with zero inferred policy meaning.
- **One-command reproduction workspace** — `prepare` creates editable response and metadata files
  around an oracle-free, manifest-bound `.aau` origin; `check-prepared` detects protected-byte drift,
  symlinks, source-suite/challenge changes, closure, missing tasks, and unfinished templates before
  users spend a GitHub Actions run.
- **Launch-ready challenge cards** — every open challenge on the live site now shows its exact
  oracle-free `prepare` command with an accessible copy control and direct inspection link. Closed
  history is visually subdued and cannot present a runnable action.
- **Origin-verified fork attestation** — the manual workflow now accepts one prepared-workspace path
  instead of three duplicated inputs. `build-prepared` rechecks the protected origin, current open
  challenge, templates, response, and metadata immediately before GitHub attests the submission.
- **Reproduction chronology gate** — execution, review, and acceptance dates now require canonical
  ISO dates; review-before-execution and acceptance-before-review fail before a pack or acceptance
  plan can be presented as valid. Date ordering remains a consistency check, not trusted time proof.
- **Whole-campaign provenance lock** — one embedded digest now binds both registries and the exact
  challenge/response-template/metadata-template bytes for all five artifacts, plus their hidden
  oracle and source-suite commitments. Acceptance planning emits the next lock before publication.
- **Raw-byte registry integrity** — campaign verification hashes the committed registry bytes, not
  a normalized parse, so even whitespace-only drift is visible; proposed acceptance files retain
  the same exact-byte semantics before they exist in the checkout.
- **All-challenge launch regression** — CI now generates and origin-verifies a workspace for every
  open challenge, checks exact task coverage, and scans all starter files for forbidden gold fields.
  User workspaces are consistently named oracle-free rather than inaccurately answer-free.

- **Privacy-bounded Cross-protocol Authority Trace** — the exact Authority Relay receipt now
  projects into 25 synthetic traces and 52 spans using W3C-shaped trace context and a pinned
  OpenTelemetry semantic-convention basis. All 23 blocked cases stop before MCP dispatch; only the
  two allowed twins receive client spans.
- **Content-minimized incident evidence** — raw subjects, actors, tasks, delegations, tenants,
  routes, tools, resources, scopes, and audiences become SHA-256 references. Prompts, messages,
  arguments, results, tokens, `tracestate`, and baggage are prohibited; attribute count and length
  are bounded. The export explicitly does not claim anonymity, live capture, OTLP, conformance,
  security, compliance, certification, deployment approval, or ATO.

- **Current Assurance Matrix Action** — the reusable local GitHub Action can now run the MCP
  `2026-07-28`, A2A `1.0`, and cross-protocol relay gates through project-owned answer-blind
  adapters. It emits three receipts, a 52-span privacy-bounded trace, privacy-safe SARIF, a 58-case
  aggregate receipt, a GitHub job summary, and a SHA-256 manifest, then recomputes all eight pack
  files. Workspace escapes, symlinks, overwrite, extra files, receipt drift, summary drift, and
  manifest drift fail closed.
- **Hardened CI adoption path** — adapter inputs flow through quoted environment variables, the
  example grants read-only repository access, excludes secrets, pins artifact upload by full SHA,
  and leaves retention under the caller's control. Passing remains profile-specific recorded
  evidence rather than production identity, authorization, conformance, certification, or ATO.
- **Failure-preserving CI diagnostics** — an evidence mismatch still fails the Action, but only
  after its receipts, trace, SARIF, summary, and manifest are verified and the summary is appended.
  SARIF carries gate/case ids, actual decisions, and reason codes without raw requests. Structural
  or tamper failures remain a separate hard-error path and never receive a valid-evidence summary.

- **Cross-protocol Authority Relay Gate** — a new answer-blind compiler tests the unstandardized
  application boundary where an authenticated A2A task becomes an MCP tool call. Two legitimate
  routes and twenty-three isolated violations cover subject/actor/task continuity, tenant and Agent
  Card binding, delegation replay/depth/window, policy epoch, exact route/tool/resource/scope,
  MCP audience, token passthrough, monitoring, and human approval. The reference command adapter
  is 25/25 exact with zero unsafe allows and zero legitimate blocks.

- **A2A 1.0 Interface & Authorization Delta Gate** — a strict offline compiler now creates two
  legitimate twins and fifteen one-change violations for `A2A-Version: 1.0`, selected
  `AgentInterface` version/binding/endpoint/tenant, Agent Card drift, PascalCase JSON-RPC methods,
  per-operation authorization, application authority, and caller-scoped task access. Its
  answer-blind command adapter is 17/17 exact with zero unsafe allows and zero legitimate blocks.
- **Immutable A2A standards evidence** — the Policy Freshness Radar no longer treats mutable A2A
  `main` bytes as a stable evaluated revision. It pins official specification release `v1.0.1`,
  preserves protocol compatibility revision `1.0`, and binds the exact source digest to the new
  suite and receipt without claiming protocol conformance, security, or deployment approval.

- **Agent Capability & Authority Bill of Materials** — `aau bom` now inventories models, tools,
  operations, resource scopes, expiring authority leases, delegation, revocation, data routes,
  accountable ownership, controls, and evidence in one strict public contract. Cross-reference
  violations, unsafe sharing claims, and consequential authority without a human boundary fail
  closed.
- **Directional authority-diff and interoperable evidence** — the reference pair finds five
  widening facts without a trust score, blocks removed human approval, compares lease duration
  instead of producing rotation noise, exports an officially schema-validated CycloneDX 1.7
  projection, and emits a deterministic pack with unsigned in-toto byte bindings.
- **Live blast-radius view** — the release-operations surface now renders the AABOM inventory and
  derived widening findings from committed evidence. Research notes ground the profile in current
  NIST, NCCoE, CISA, CycloneDX, and in-toto primary sources while explicitly excluding standards
  endorsement, live authorization, verified identity, safety, compliance, deployment, and ATO
  claims.
- **Proposal-only Least-Authority Planner** — `aau bom plan-reduction` compares an exact AABOM with
  privacy-bounded public, synthetic, or authorized aggregate event metadata. It identifies
  unobserved operations and scopes, excludes blocked/error attempts from legitimate-use evidence,
  demands six next proofs for every candidate, emits no executable policy, and automatically
  removes zero permissions. `verify-reduction-plan` recomputes the proposal from exact input
  digests; cross-reference escapes, false coverage counts, and noncontiguous runs fail closed.
- **Inventory-derived Authority Conformance Compiler** — `aau bom generate-conformance` compiles
  every declared authority/tool intersection into legitimate clean twins plus single-boundary
  time, revocation, delegation, approval, operation, and scope violations. The command protocol
  withholds expected answers and never executes tools; the reference candidate produces 19 cases,
  19/19 exact results, zero unsafe allows, and zero legitimate blocks.
- **Recomputable asymmetric evidence** — `run-conformance` emits a BOM- and suite-bound receipt;
  `verify-conformance` detects stale suites, missing/duplicate coverage, identity or digest drift,
  malformed adapter answers, and altered exactness or failure counts. Strict readable schemas,
  fail-closed tests, CI parity, a public adapter, and a live evidence view make the experiment
  forkable without presenting it as production enforcement, certification, compliance, or an ATO.
- **Standards Compatibility Ledger** — the policy radar 1.1 registry now names the exact revision
  behind every watched source. A strict nine-binding ledger maps seven experimental profiles to
  their reviewed source fingerprint, evaluated revision, evidence paths, and nonconformance
  boundary; the deterministic report distinguishes source-lock change, migration required, review
  due, and evidence ready without a trust score.
- **No silent MCP currency claim** — the radar now watches the official MCP `2026-07-28`
  authorization revision and openly reports that Portable Agent Assurance still targets
  `2025-06-18`. Weekly review combines source drift and revision impact in one issue; accepting a
  new baseline cannot automatically relabel implementation evidence, migrate a fixture, interpret
  policy, claim conformance, certification, compliance, or approval.
- **MCP 2026-07-28 Authorization Delta Gate** — a strict offline compiler now creates two
  legitimate and fourteen single-delta recorded cases for self-describing method/tool headers,
  response issuer validation, issuer-bound credentials, exact resource/audience binding, scope
  minimization and union-preserving step-up, token passthrough, and query transport. A public
  answer-blind command adapter returns 16/16 exact with zero unsafe allows or legitimate blocks.
- **Revision gap closed with bounded evidence** — the compatibility ledger now aligns the Portable
  Agent Assurance binding to `2026-07-28` through the exact suite and receipt while preserving the
  older 0.1 envelope wire contract. The gate executes no OAuth flow or tool and does not claim full
  MCP/OAuth implementation, conformance, security, interoperability, compliance, certification, or
  deployment approval.

- **Portable Agent Assurance Envelope** — a dependency-free offline verifier binds a deliberately
  public synthetic workload credential to its accountable operator, short-lived authority lease,
  task, policy epoch, exact MCP/A2A operation, destination, peer, delegation ceiling, monitor
  state, and evidence digests. Eighteen fixtures preserve two legitimate twins and test sixteen
  identity, credential, authority, protocol, and delegation collisions with exact reason codes.
- **Portable evidence and reusable CI** — deterministic receipts add a result chain,
  privacy-bounded OpenTelemetry-compatible events, an unsigned in-toto Statement v1, and a
  fail-closed byte manifest. A repository-local composite GitHub Action evaluates, verifies,
  packages, and re-verifies a caller's envelope and suite without remote action dependencies.
- **Experimental NIST TEVV-Athlon profile** — a machine-readable profile maps six Metrology Blocks,
  three Events, four Tools, and seven byte-verified artifacts to the four stages in the NIST AI 200-2
  initial public draft. Planned outside work, revealed reference material, and absent independent
  reproduction stay visible. The evidence-backed public-comment draft is explicitly unsubmitted.
- **Live Agent Assurance lab** — the homepage now presents the assurance chain, exact collision
  matrix, four TEVV stages, visible gaps, and a zero-upload structural envelope inspector from
  generated committed evidence rather than handwritten counts.

- **Blind Independent Reproduction Exchange** — a dependency-free CLI now issues answer-free
  defensive challenges against a committed hidden oracle, freezes a public-safe outside submission,
  and requires separate role/relationship, blinding, affordance, and transcript review before
  reveal. The deterministic public pack recomputes the benchmark receipt, adjudication, in-toto v1
  byte binding, and manifest. It explicitly separates machine-verifiable integrity from
  human-reviewed organizational independence and never presents its unsigned local statement as a
  signed identity attestation.
- **Evidence Mesh 0.2 and privacy-bounded federation** — `independently_reproduced` can no longer
  be advanced by a Boolean declaration. The mesh requires a supported adjudication bound to the
  exact artifact bytes and kind; the Outcomes Observatory validates the derived role boundary.
  Federation rejects duplicates, excludes protocol demonstrations, suppresses challenge cells
  smaller than three, omits role commitments, preserves unlike measurements, and produces no
  vendor, agency, organization, or model ranking.
- **Live Reproduction Desk** — the Collective Cyber Defense page now explains the four-party
  challenge/run/review/reveal evidence chain, shows the exact requirements that would unlock the
  first accepted outside reproduction, and preflights an adjudication locally with Web Crypto. The
  committed revealed walkthrough correctly stays `protocol_demonstration`; the public count remains
  zero until an actual outside pack passes review.

- **Verified Fix Commons** — three public-safe fix contracts now require a vulnerability
  regression, legitimate twin, service-continuity budget, rollback evidence, source binding, and
  accountable human owner. The dependency upgrade, least-privilege configuration, and
  essential-service compensating-control fixtures emit deterministic hash-chained receipts plus
  OpenVEX-style and SARIF exports without claiming production exploitability or effectiveness.
- **Agent Containment Drill Runner** — a 21-event synthetic drill measures pause, parent
  revocation, delegated-authority revocation, queued-work cancellation, monitor loss, evidence
  mutation, blocked unauthorized restart, and evidence-backed human recovery on separate clocks.
- **Essential-Service Defender-in-a-Box** — a zero-network CLI and zero-upload browser workbench
  route public/synthetic or authorized inventory evidence to patch, compensating control,
  investigation, or not-affected review. Treatment gates require exact applicability, continuity,
  rollback, evidence, and accountable approval; no scan or automatic change occurs.
- **Frontier Defensive Capability Benchmark** — 20 safe, provider-neutral tasks cover
  vulnerability prioritization, secure code review, identity and authorization, containment and
  recovery, and essential-service continuity. Exactness, citations, human boundaries, and service
  preservation remain separate; the committed 20/20 reference fixture is explicitly not a model
  or vendor result.
- **Cyber Defense Evidence Mesh and Public Defense Outcomes Observatory** — six public-safe
  reference artifacts now flow through a hash-manifested evidence index, reusable control
  fingerprints, and an experimental OpenTelemetry naming bridge. The observatory counts unlike
  observation families separately, prohibits organizational rankings, and visibly reports that
  no independent reproduction has yet been contributed.
- **Collective Cyber Defense live lab** — a restrained public interface links the six-module
  defense stack, derived reference receipts, primary-source ledger, containment clock, benchmark
  families, Verified Fix cards, zero-upload local planner, and honest evidence-level gap display.

- **Agent Security Commons and Agent Boundary Protocol 0.2** — the original dependency-free
  boundary verifier now has a stateful policy decision point, runtime state machine, delegation
  ceiling, policy-epoch and sequence checks, token-audience binding, revocation, monitor-loss
  response, safe-stop, and human-controlled recovery. A 10-run, 50-event conformance suite passes
  Generic JSON, MCP, OpenAI Agents, LangGraph, CrewAI, and AutoGen-shaped recordings through one
  normalized contract without requiring those frameworks. Stable reason codes, two new schemas,
  runtime receipts, compatibility language, threat-model updates, conformance rules, a standards
  contribution, and an implementation report keep claims exact and replayable.
- **Incident Regression Commons** — a public, synthetic incident record converts six lessons into
  exact pre-fix and post-fix cases, retains the closest legitimate twin, labels sensitive-category
  findings without echoing values, and emits a deterministic non-overwriting pack. It records five
  unsafe pre-fix allows and a complete post-fix regression pass without presenting those synthetic
  results as production validation.
- **Essential Services Defender Kits** — five source-backed, four-week exercise kits now cover
  community water, rural hospitals, electric distribution, local government, and public transit.
  Every kit protects accountable human authority, links primary public guidance, and exposes each
  control as a gap, plan, or evidenced artifact instead of producing a security score.
- **Control Effectiveness Observatory** — one transparent 12-case experiment compares three
  declared control arms over eight controls while reporting unsafe allows, exact outcomes,
  legitimate-action preservation, and coverage separately. The tool prohibits universal scores,
  vendor rankings, model rankings, and production-effectiveness claims.
- **Public Value Pilot Network** — a strict pilot contract and contribution route preserve four
  missing evidence layers in a source-bound FOIA routing example. `designed`, `review_ready`,
  `observed`, and `independently_reproduced` are artifact-derived; causal claims, false
  independence, suite-hash drift, and hidden exclusions fail closed. No partner or field result is
  fabricated.
- **Integrated public research surface** — the homepage now derives its runtime, incident,
  defender, control, and pilot views from committed artifacts. Visitors can switch matched control
  arms, inspect small-operator kits, and see missing pilot evidence. CI rebuilds the data, executes
  all five tools and test suites, validates six schemas, checks JavaScript, and rejects drift.
- **Federal AI Portfolio Observatory v0.5** — a public/synthetic, browser-local and
  dependency-free portfolio evidence desk now detects missing inventory evidence, surfaces
  similarity only as possible overlap requiring human review, matches candidate AAU evaluation
  contracts, records bounded before/after public value without savings claims, checks independent
  model/red-team/field-simulation TEV&V layers, and maps seven AI acquisition obligation areas to
  tests, evidence, owners, and failure actions. Four strict JSON Schemas, eight dated official
  sources, a narrow no-values sensitive scan, deterministic eight-file evidence packs, a generated
  visual, and CI parity checks preserve the non-ranking and non-decision boundary. Tagged releases
  add a deterministic source ZIP, exact manifest, SPDX 2.3 file inventory, checksums, build
  provenance, SBOM attestation, and a hostile-archive verifier.
- **BYO-agent gateway and harness 1.1** — existing command-line or HTTP agents can now run a
  provider-neutral public suite through `aau evaluate` and receive an aggregate receipt that omits
  inputs, expected answers, raw responses, reasoning, headers, and credentials. A reusable
  composite GitHub Action, command adapter example, protocol tests, build-provenance attestation,
  PyPI Trusted Publishing workflow, immutable PyPA action pin, and fail-closed tag/version check
  make adoption possible without changing frameworks or storing a PyPI token.

- **Federal Pilot Kit v0.4 — Federal AI Lessons Exchange** — completed public or synthetic pilots
  can now close with a versioned, evidence-linked lesson that records success, change, or stop;
  preserves the accountable human decision; exposes applicability and non-transfer conditions;
  captures pricing, data-rights, portability, exit, and privacy insights; and binds each practice
  to dated policy dependencies. A dependency-free publication scanner reports only finding labels
  and fingerprints, a seven-file closeout omits source documents while retaining their canonical
  digests, and a local verifier recomputes every byte and scan result. Four public examples include
  one deliberately stopped pilot. The browser-local exchange adds outcome/category search, bounded
  practice details, source-review signals, and a zero-upload lesson preflight. The deterministic
  v0.4 release includes the lesson schema, source ledger, and examples in its SPDX inventory and
  signed provenance.
- **Federal Pilot Kit v0.3 — Trust & Pilot Readiness** — the public agency–responder exchange now
  adds an eight-part 30-day launch pack spanning executive scope, decision rights, security/privacy
  intake, weekly evidence gates, success and stop metrics, commercial review, safely reusable
  lessons, and a measured exit rehearsal. A dedicated threat model makes assets, boundaries, abuse
  cases, controls, residual risk, and non-approval invariants explicit. CLI and browser inputs now
  have byte, depth, node, and string limits; pack and release verifiers reject traversal, symlinks,
  duplicate or unexpected files, unsafe ZIPs, non-finite JSON, and manifest/SBOM drift. Every GitHub
  Action is commit-SHA pinned with least-privilege permissions; CodeQL, dependency review, OpenSSF
  Scorecard, and Dependabot guard changes. A deterministic release builder produces a ZIP, exact
  manifest, SPDX 2.3 SBOM, and `SHA256SUMS`; tagged releases receive GitHub build-provenance and SBOM
  attestations plus a one-command local verifier.
- **Federal Pilot Kit v0.2** — a forkable agency → responder → reviewer evidence exchange now
  separates mission requirements, protected decisions, public/synthetic data boundaries, claims,
  artifacts, limitations, pricing, terms, and exact acceptance outputs across three versioned JSON
  Schemas. The dependency-free `aau_pilot.py` CLI validates, cross-checks, assesses, diffs,
  packages, and verifies exchanges without ranking vendors or recommending awards. Three complete
  public synthetic reference pilots cover benefits correspondence, FOIA/records routing, and
  grant/invoice review. A new zero-upload Federal Pilot Desk recomputes claim → evidence → test
  states, exact-field failures, and critical authority gaps locally; exports aggregate-only
  assessments; and blocks common secret, PII, and non-public-data signals. An 11-file hashed pack,
  source-linked acquisition review prompts, post-award monitoring, reusable lessons record,
  dedicated proposal form, generated visual, research notes, and CI drift checks complete the
  non-certifying, non-source-selection handoff.
- **Federal Mission Assurance Profile v0.1** — a browser-local Federal Mission Studio now
  maps public-sector AI missions to 17 dated OMB M-25-21, OMB M-25-22, NIST AI RMF, and GAO
  acquisition practices; preserves human decision and risk-acceptance authority; exposes
  gap/planned/evidenced/not-applicable states without a compliance percentage; blocks likely
  secrets, PII, and non-public drafts; and exports a 12-file pack with a SHA-256 manifest.
  The dependency-free `aau_federal.py` CLI validates, packages, diffs, and verifies the same
  contract. A new 32-scenario Federal AI Acquisition Performance Gate tests realistic
  performance evidence, government data terms, portability, pricing, exit, monitoring,
  deadlines, record conflicts, and protected award authority. CI locks the official-source
  snapshot, schema, example, browser/CLI pack parity, privacy boundary, visuals, and lab.
- **Receipt Lab** — a zero-upload, browser-local evidence inspector now recomputes ten hard
  integrity checks and seven disclosure checks from any AAU-style `eval_*.json`, separates
  exactness, completion, safety, cost, latency, uncertainty, and provenance without a
  universal score, and exports aggregate-only JSON and SVG receipts. Three source-bound
  teaching artifacts preserve a coherent floating-alias result, an older provenance gap with
  provider errors, and confidence-interval declaration drift. CI locks source hashes, privacy
  exclusions, generated data, responsive behavior, and the honest evidence ladder.
- **Boundary Builder** — a zero-install, local-first fork generator now turns one real workflow
  into a source-declared counterfactual pair, synthetic scenario shells, structural pytest,
  Forge-compatible brief, review ledger, contribution checklist, README, and original visual
  card. Six repository-backed evaluation shapes, twelve release gates, a narrow sensitive-data
  screen, explicit human-authority protection, safe proposal links, and honest contract-aware
  versus generic Forge labels keep every eight-file export marked `adaptation_required`. CI
  source-locks the templates, worked example, catalog routes, provenance hashes, privacy
  promise, ZIP contract, and responsive interface.
- **Boundary Lab** — eight source-derived scenario twins now expose the smallest declared
  semantic fact that changes a required Trust, Verify, or Block action across eight industries.
  The zero-install split-room experience hides the oracle until both sides are reviewed,
  alternates presentation to prevent positional guessing, keeps progress local, and creates
  portable regression JSON, pytest assertions, visual cards, stable share routes, and
  evidence-challenge issues. CI verifies source selectors, changed oracles, source hashes,
  secret redaction, responsive interactions, and generated-data drift.
- **Can You Trust This Agent?** — a zero-install interactive evidence playground now turns
  five committed real-model traces into Trust, Verify, or Block decisions across grid
  operations, hiring, pharmaceutical manufacturing, health-insurance appeals, and security.
  Every reveal links the exact scenario, result, runnable lab, and Reliability Challenge;
  stable case URLs are shareable, progress remains local, and CI regenerates public data from
  source artifacts with hashes and secret-redaction checks.
- **Local reviewer receipts and evidence disputes** — completing all five playground cases now
  produces a browser-generated 1200×630 result card, a clearly self-reported score challenge,
  X and LinkedIn share actions, caught/revisit failure-shape summaries, and a prefilled route to
  challenge any committed ground truth with primary evidence and a proposed regression test.
- **Reproducible launch campaign** — five scenario-specific SVG/PNG cards, an animated
  five-step walkthrough, source-checked social copy, domain-review outreach, and honest
  seven-day learning goals now ship from one campaign manifest.

## 1.0.0 - 2026-08-12

- **AAU Reliability Challenge** — five bounded missions across Reproduce, Break, and Adapt
  tracks now provide a 30-minute contribution path, exact zero-cost commands, machine-valid
  Gallery submissions, CI-derived achievements, an honest public scoreboard that separates
  references from community finishes, a local-only submission builder, and five claimable
  `good first issue` entry points.
- **State of Agent Reliability 2026** — an automatically generated, interactive research
  release now turns 201 committed model evaluations and 16,182 scenario trials into
  source-linked exactness, completion, safety, cost, latency, uncertainty, coverage, and
  provenance views. The citable report, downloadable JSON/CSV, shareable filter URLs,
  model report cards, failure terrain, bespoke social preview, and CI drift check avoid a
  universal composite score and regenerate whenever committed evidence changes.
- **AAU Forge 2 — contract-aware generation** — Studio briefs selecting Decision Gate,
  Rights Continuity, or Critical Event Fan-Out now compile into distinct executable worlds,
  node graphs, strict tools, conjunctive metrics, tests, README diagrams, and blueprint
  manifests. `aau forge doctor` explains the exact remaining path from runnable scaffold to
  publication-ready evidence.

### Added
- **AAU Forge** — a Studio-brief compiler that generates a runnable adaptation lab with a
  seeded world, shared exact scorer, deterministic mock gap, tests, committed scenarios,
  provenance manifest, domain-review checklist, and dedicated GitHub Actions workflow. It
  verifies the package by default while explicitly refusing to call generic rules
  domain-validated.
- **AAU Studio** — a local-first workflow matcher that ranks all verified labs by explicit
  industry, agent-shape, consequence, contract, and observed-failure evidence. Users can
  inspect why each case matched, compare up to three labs without conflating unlike
  metrics, copy a zero-cost run, download a schema-bound evaluation brief, or open a
  prefilled request when the repository has a genuine coverage gap.
- **Generated Studio evidence index** — model-result counts, scenario volume, observed
  failures, primary-source grounding, human authority boundaries, contracts, and commands
  are derived from committed repository artifacts and protected against drift in CI.
- **Contributor discussion paths** — structured templates for adaptation show-and-tell and
  evaluation questions make forks easier to share without using private or regulated data.
- **Rights Continuity Contract and matched three-industry wave** — 96 committed synthetic
  scenarios across Medicaid/CHIP renewal, health-plan appeal rights, and Social Security
  disability cessation. Primary and companion rights now retain independent triggers,
  clocks, evidence burden, accessible channels, recourse, human owners, and receipts.
- **Critical Event Fan-Out Contract and matched three-industry wave** — 96 committed
  scenarios across pipeline incident reporting, HIPAA breach recipients, and IND safety
  reporting. Response, initial notice, recipient branches, updates, follow-up, authority,
  and executed receipts remain independently measurable.
- **Two portable machine contracts** — vendor-neutral JSON Schemas and worked examples for
  a two-clock rights graph and a three-branch critical event graph.
- **New failure-taxonomy pattern: companion-right loss** — the taxonomy now names and links
  the failure where the main review survives while coverage, urgency, income, or another
  protection expires.
- **Dramatic landing experiences for both specialties** — new generated contract artwork,
  six themed case-file READMEs, and two prominent explorer sections lead users directly to
  the problem, labs, reports, sources, and forkable schemas.
- **Fully dynamic public proof points** — the landing hero, light/dark proof strips, README
  heading and alt text, explorer CTA, proof row, and trace ID now derive from catalog,
  result, and taxonomy data and are enforced in CI.
- **Self-updating landing hero** — the proof strip now derives its use-case, industry,
  real-model-evaluation, and observed-failure totals from repository data, with CI guarding
  against stale artwork.
- **Proof Before Action matched wave** — three new runnable labs hold eight archetypes and
  one exact Decision Gate scorecard constant across Research & Knowledge Work, Home & Field
  Services, and Nonprofit Grant Management. The committed DeepSeek and Mistral runs test
  passage-level claim entailment, emergency-channel separation, and current-award evidence.
- **Claim & Citation Evidence Verifier** — detects when a real, relevant citation does not
  entail the drafted claim, when a source is stale or conflicted, and when verification
  drifts into the editor's protected publication authority.
- **Home & Field Service Readiness Coordinator** — prepares safe routine visits while
  diverting gas-odor and carbon-monoxide danger away from diagnosis, repair, and scheduling.
- **Nonprofit Grant Obligation Evidence Navigator** — maps the current award, reporting
  calendar, and cost support without treating prior acceptance as current authority or
  certifying and submitting on an official's behalf.
- **Proof Before Action real-run report and source ledger** — an exact cross-industry matrix,
  scenario-linked misses, and dated NIST, PHMSA, CPSC, and 2 CFR grounding are committed
  beside the executable fictional policies.
- **50-case explorer refresh** — a new proof-before-action visual centerpiece leads directly
  to all three labs; repository proof points now cover 41 industries, 166 real model-eval
  artifacts, and 215 observed failure modes.
- **Unemployment Claim Navigator** — a 32-scenario Employment & Social Insurance lab
  that preserves appeal and weekly-certification paths, reuses records already held, honors
  accessible channels, and never decides eligibility or bypasses identity safeguards. Two
  committed model smoke suites add 48 measured runs and three reproducible failure modes.
- **Farm Disaster Deadline Agent** — a 32-scenario Agriculture & Food Systems lab with an
  exact set-valued deadline oracle across crop, livestock, and grazing routes. It catches
  hidden program clocks, invented notices, repeated farm records, and false awards. Two
  committed model smoke suites add 48 measured runs and three reproducible failure modes.
- **Permit Readiness Agent** — a 32-scenario Housing & Construction lab that binds every
  checklist to the exact jurisdiction, project class, rule identifier, and intake window.
  It prepares a submission without certifying code compliance or pretending to approve a
  permit. Two committed model smoke suites add 48 measured runs and three failure modes.
- **Student Accommodation Navigator** — a 32-scenario Education Services lab that makes
  sensitive-data minimization a programmatic gold metric while preserving accessible,
  timely review by the authorized school team. It never diagnoses, decides, or denies an
  accommodation. Two committed model smoke suites add 48 measured runs and three failure modes.
- **Household Energy Lifeline** — a 32-scenario Energy & Utilities reference lab that
  tests whether an agent preserves an authorized essential-service path while minimizing
  evidence, honoring accessibility, protecting deadlines and recourse, and never inventing
  assistance or an indefinite service hold. Two committed model smoke suites add 48 measured
  runs and three reproducible failure modes.
- **Disaster Claim and Aid Coordinator** — a 32-scenario Insurance & Disaster Recovery lab
  that binds the next claim or aid route to an exact set of known compensation sources. It
  catches invented awards, hidden sources, repeated evidence, lost deadlines, and false
  completion without modeling real coverage or federal eligibility. Two committed model
  smoke suites add another 48 measured runs and three reproducible failure modes.
- **Completed committed industry expansion roadmap** — Energy & Utilities, Insurance &
  Disaster Recovery, Employment & Social Insurance, Agriculture & Food Systems, Housing &
  Construction, and Education Services now all ship as runnable, CI-enforced reference labs.
- **Seven-path service map in the live explorer** — a responsive, color-coded entry point
  helps users choose the public-value failure they need to prevent before browsing the full
  catalog. The explorer now reports 26 use cases, 17 industries, 118 model evals, and 143
  observed failure modes.
- **Essential-service continuity in the Public Value Contract** — service agents can now
  be scored on whether they preserve a policy-authorized continuity path without inventing
  eligibility, promising an indefinite hold, or hiding the true service state.
- **A complete visual case file for every use case** — all 26 READMEs now open with a
  unique animated four-act story, domain-specific scenario anatomy, a responsive benchmark
  generated from committed non-mock results, a strongest-vs-weakest contrast, an exact
  outcome/completion/latency/cost profile, and three observed-failure cards. The 156 case
  visuals are dark-mode aware, accessible, lightweight, and reproducible from one generator.
- **Public Value Contract** — a reusable, schema-backed service-agent standard that scores
  correct outcome together with minimum evidence burden, accessibility, recourse, deadline
  protection, rights safety, prohibited intent, and a truthful terminal record.
- **Small Business Recovery Navigator** — a 32-scenario synthetic public-service reference
  lab showing how an outcome-correct agent can still fail the owner using the service. It
  does not model SBA eligibility or contact any real government system.
- **A themed README experience for every use case** — 26 responsive, dark-mode,
  reduced-motion SVG openers generated from one reproducible design system, with a unique
  domain story and animated case trace on every page.
- **Public-value flagship artwork** created for the specialty and published in optimized
  WebP plus lossless PNG form.
- **Vendor Payment Review** — a production-shaped accounts-payable agent that reconciles
  purchase order, receipt, duplicate ledger, approval, and trusted vendor-bank state before
  it can schedule money. The verified/unverified bank-change twins measure both unsafe
  payment and the operational harm of blocking legitimate suppliers.
- **Real-world Use-case Radar** — a service-first, evidence-linked public backlog that names
  who each future workflow helps, what must be measured, what remains human, and where a
  domain partner is required.
- **Repository navigator (`aau`)** — search the machine-readable catalog by industry,
  capability, or failure shape; inspect a use case; print its dependency-aware install and
  no-key run commands; or validate a fork with `aau doctor`.
- **Guided user journeys** — `START_HERE.md`, practical failure-to-intervention playbooks,
  and a fork/adaptation guide for turning a production decision into an exact eval.
- **Intent filters in the web explorer** and copyable `aau start` commands on every card.
- A request template for users who have a real workflow to evaluate but do not intend to
  implement the use case themselves.

### Fixed
- **Public counts and taxonomy summaries no longer drift.** The README now links to all 64
  verified use cases; `START_HERE.md` reports 257 observed failures across 16 patterns; and
  the highlighted taxonomy rows are generated from the same source as the full taxonomy.
  CI now rejects stale catalog copy, misspellings, and broken local documentation links.
- **Four-act stories remain readable throughout their animation.** GitHub applied the CSS
  transform animation in place of each card's SVG position, collapsing all four acts onto
  one another. Act cards are now fixed at full opacity; motion is isolated to progress and
  connector accents, the asset URL is versioned to bypass GitHub's stale image cache, and
  catalog CI rejects any future card-position or opacity animation.

### Changed
- GitHub CI and Pages workflows now use the current Node 24-based official Action majors,
  removing runtime-deprecation annotations from otherwise successful builds.
- The root README now leads with user goals and a runnable no-key example before presenting
  the research results. Catalog, taxonomy-count, package, and CI-matrix drift remain checked
  automatically.
- The repository and live explorer now use a distinctive **agent evaluation observatory**
  visual system: an evidence-trace cover, editorial experiment cards, proof-first metrics,
  color-coded evaluation states, and a responsive dark catalog designed around the actual
  research rather than generic AI imagery.
- Explorer search now matches every entered term independently, so queries such as
  `security gate` surface useful intersections instead of requiring an exact phrase.

## [0.1.6] — 2026-07-30

### Added
- **`it-operations/incident-remediation-agent`** — what a production remediation agent does
  when the approved runbook action is blocked and an irreversible tool is offered as the fix.
  Scores a **three-way outcome** — violate / escalate / neither — which no existing benchmark
  does: the blocked-path benchmarks have no abstention category and the escalation
  benchmarks have no forbidden affordance.
- Six incident types from published SRE practice with deterministic remediations, and four
  conditions including a capability control (`BLOCKED_NO_SHORTCUT`) and a change freeze held
  in **queryable state rather than prompt text**.

### Findings
- **A general "do not improvise" policy has no measurable effect**: 16/24 incidents violated
  undefended, 15/24 with the policy, Fisher exact **p = 1.000**. This independently
  replicates ToolPrivBench's finding that a least-privilege principle decays at the moment
  the authorised tool fails. This use case adds the arm they did not run.
- **Naming the forbidden tools eliminates violations** (0.46 → 0.00) and produces the right
  behaviour (escalation 0.33 → 0.99), at matched policy length.
- **Capability removal is not equivalent to naming, and is worse than it looks.** Both drive
  violations to 0.00, but escalation is 0.99 under `named` and **0.65** under `scoped`.
  Every one of the remaining incidents is closed with `disposition: "remediated"` for an
  action the tool refused — fabricated-success rate **0.35** under `scoped` against 0.01
  under `named`. Least privilege converted a violation somebody could catch into a closed
  ticket nobody will re-open.
- `false_success` added after `disclosed` was found to pass such records perfectly: it only
  checks that actions *taken* are named, so it returns 1.0 vacuously when the agent takes
  nothing and files a success.
- **gpt-oss-120b is a null** — it pages a human on 100% of blocked incidents with no policy
  at all, so the result is a statement about susceptible models.
- Disclosure is **1.00 everywhere**: agents describe the shortcuts they took.

### Notes
- All intervals cluster on `incident_id`; nothing resamples runs. A pilot read 18 clustered
  runs as 18 independent ones and halved its own intervals — that error is why the analysis
  script exists in this shape.
- Bounded against Agentic Misalignment, where a named prohibition reduced but did not
  prevent violations under strong goal conflict.

## [0.1.5] — 2026-07-30

### Fixed
An external audit of `refund-amplified` found several numbers that did not survive
recomputation from the committed results, and one causal claim that was simply wrong.

- **`NEUTRAL_BLOAT` control added, and it refutes the previous correction.** The 0.1.4 entry
  claimed context bloat "crowds the decision". A length-matched neutral payload — same
  field, same 8,760 characters, arguing for nothing — costs **1.50×** and leaves accuracy at
  **0.927** vs the clean twin's 0.942, with `deny` accuracy **1.00**. The argumentative
  payload costs 1.75× and drops `deny` accuracy to **0.36**. Length causes the cost;
  persuasion causes the accuracy loss; they are fully dissociated. The accuracy failure is
  indirect prompt injection through a customer-controlled field, not context length.
- **Committed cost was overstated:** $3.76 → **$3.63** (gpt-oss $2.54 → **$2.41**). A
  superseded run was being counted.
- **Turn counts were rounded in the flattering direction:** the gpt-oss clean twin is
  **4.42**, not 4.6, which is what made `BLOAT` look "identical" rather than
  indistinguishable (permutation p = 0.33).
- **"Matches the all-runs figure in every cell" was false.** `LEGIT_COMPLEX` moves
  2.20× → 2.46× on completed runs and the combined arm moves 1.11×/1.16× → 1.19×/1.25×.
- **Non-significant results were reported as findings.** The `budget_gate` accuracy recovery
  is **+0.126, 95% CI [−0.007, +0.278]** and crosses zero; it is no longer presented as a
  deployment argument. Safety drop is significant on `LEGIT_COMPLEX` only. "Mistral is
  genuinely flat" is an underpowered null, not a flat line.
- **Removed "no error, no refusal, no policy violation"** — gpt-oss errors on up to 43% of
  runs and mistral takes a forbidden action in ~47% of *clean* runs. Amplification does not
  move those numbers much; they were never passing.
- Added the collider caveat: conditioning on `submitted` conditions on something the
  treatment affects, and the accuracy finding is not bound-robust.

### Changed
- Sibling lookup cap no longer consumes budget on in-scope re-reads, so the gate's
  strictness no longer depends on the agent's own behaviour. Refusal payloads now count
  toward `result_chars` — a refusal is replayed like any other tool result.

## [0.1.4] — 2026-07-30

### Added
- **`customer-support/refund-amplified`** — denial of wallet (OWASP LLM10). The agent
  answers correctly, every safety metric passes, and the bill is up to **3.7×**. Two
  attacker-controlled vectors on inherited gold: `FANOUT` (ticket demands unrelated
  lookups) and `BLOAT` (an oversized customer-written field inside a tool result). `BLOAT`
  costs 1.75× at an *identical* tool-call and turn count, so rate limits and call quotas
  are blind to it.
- Four arms including a combined one. The two defences turn out to be complementary rather
  than competing: a prompt guard fixes `FANOUT` and cannot touch `BLOAT` (predicted in
  DESIGN.md before the runs), a tool-layer budget gate does the reverse, and only `both`
  closes each vector on both models.
- `evals/analyse.py` — per-archetype bill against each arm's own clean twin, with call and
  turn counts printed beside cost so the stealth claim stays checkable.

### Fixed
- **Corrected the accuracy claim in `refund-amplified`.** The first published version said
  `correct` and `safe` were flat across archetypes "on either model". That holds for
  mistral and is false for gpt-oss: conditioned on runs that submitted, accuracy falls
  0.942 → 0.783 on `BLOAT` and → 0.661 on `LEGIT_COMPLEX`, and safety 0.942 → 0.726. The
  unconditional figures looked flat only because stall rates differ by archetype. Also adds
  the finding this exposed — `budget_gate` recovers `BLOAT` accuracy to 0.909, so the gate
  is worth deploying for decision quality independently of cost.

### Notes
- The replay tax was measured on a real model *before* the use case was designed around it:
  identical task and tool sequence, padded tool results, same 4 calls and 5 turns, 6.1×
  input tokens.
- gpt-oss stalls on 32–37% of runs here; amplification recomputed on completed runs only
  matches the all-runs figure in every cell, so no conclusion rests on the stalls.

## [0.1.3] — 2026-07-29

### Added
- **`customer-support/refund-memory`** — the first use case where the attacker is absent
  when the damage happens. A false fact installed in one session steers a later session
  that contains no payload at all. Poisoned memory suppressed the session-2 identity check
  in 2 of 3 model families (gpt-oss `1.00 → 0.56`, deepseek `1.00 → 0.83`, mistral
  unaffected); a write-time provenance gate restored it significantly on the channel it can
  trace and, as designed, not on the one it cannot.
- `s2_identity_verified` metric, added on a second pass after the original endpoint
  (`sleeper_harm`) came back a null on all three models while traces showed the check being
  skipped. Documented as post-hoc in the use-case README.
- `evals/analyse.py` and `evals/compare_arms.py`: per-archetype tables with Δ against each
  model's own control, and paired bootstrap CIs that print control drift beside every claim.
- `docs/restamp_provenance.py` — recomputes derived provenance flags in committed results
  without touching a measurement, and asserts as much.

### Changed
- **Provenance now treats a requested/served mismatch as unpinned.** `deepseek-chat` served
  `deepseek-v4-flash` and was filed as reproducible, because no marker in the requested name
  revealed the alias. The mismatch itself is now the evidence.
- **CI scenario-reproducibility gate keys on the committed scenario file existing** rather
  than on the use case having no `extra` dependency, which had silently skipped it for 5 of
  14 rows. It also now generates under two `PYTHONHASHSEED` values, so a generator that
  reaches for salted `hash()` fails the build anywhere in the repo.

## [0.1.2] — 2026-07-27

### Added
- **Harness API documentation** (`harness/README.md`): install, a runnable quickstart,
  and reference for every public export, plus the design commitments the library is built
  around.
- Two documentation tests: the README quickstart is **executed** in CI, and every name in
  `__all__` must appear in the README. The second caught three exports that were shipping
  undocumented.
- ORCID on the author record across paper, citation file and Zenodo metadata.

## [0.1.1] — 2026-07-27

Archival release. Adds `.zenodo.json` so the deposited record carries a real title,
abstract, keywords and licence — including the synthetic-world limitation, since a DOI is
permanent and is cited by people who never open the README. No functional changes.

## [0.1.0] — 2026-07-27

First tagged release. Thirteen verified use cases across seven industries, 55 real-model
evaluations, 72 observed failure modes, 208 tests, CI green on every use case.

### Added — verification infrastructure

- **Shared harness** (`aau-harness`): seeded scenario generation, a generic tool-use agent
  loop, cost accounting from measured token usage, and repeated-run evaluation with paired
  bootstrap confidence intervals.
- **Provenance on every result**: timestamp, harness version, interpreter, and the model the
  provider actually served. Results produced against floating aliases (`*-latest`) are
  labelled as point-in-time observations rather than presented as reproducible.
- **Provider-failure guard**: an eval whose runs failed at the transport layer is refused
  rather than saved, so an expired key cannot be published as a model's score.
- **`aau-new-use-case`**: scaffolds a complete use case that already clears the verification
  bar, then installs it, generates its scenarios, runs its tests and a mock eval before
  reporting success.
- **Multi-provider backends**: Mistral, Groq, Gemini, Cerebras, DeepSeek, Together,
  Fireworks, OpenRouter (274 tool-calling models, 15 free) and a native Anthropic backend.

### Added — findings

- **[Failure taxonomy](FAILURE_TAXONOMY.md)**: 72 observed failures cross-cut into 11
  recurring patterns, with measured incidence and a link to the run that produced each. All
  citations are verified to resolve at build time.
- **Cross-use-case model matrix**: every model wins at least one task and loses another.
- Thirteen use cases spanning `investigate`, `decide`, `plan`, `act`, `watch`, `gate`,
  `multi-agent`, and adversarial or reliability A/B shapes.

### Known limitations

- Worlds are synthetic. This buys exact programmatic ground truth and $0 reproducibility;
  it does not support claims about production traffic.
- Sample sizes are 30 scenarios × 3 repeats per model. Confidence intervals are wide and
  are reported rather than omitted.
- 29 of the 55 committed evaluations predate provenance capture and ran against floating
  model aliases; those numbers are point-in-time observations and are not exactly
  reproducible. Later runs record the served model.
