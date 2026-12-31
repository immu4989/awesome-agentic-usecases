# An evaluation path for government teams

Research checked November 19, 2026. Start with a bounded mission and reproducible evidence,
not a claim that an open-source repository is “government ready.” This project has **not
established adoption by government agencies, independent accreditation, FedRAMP authorization,
an Authority to Operate, compliance, or demonstrated public savings**. Agencies retain their
own acquisition, security, privacy, accessibility, records, and operational decisions.

## Start offline, with no agency data

Use an approved, maintained interpreter. The package's legacy Python 3.10 compatibility floor
does not mean that upstream still maintains that interpreter. The
[installed-runtime matrix](harness/README.md#runtime-compatibility-checks) exercises fresh installations
on selected maintained Python versions and Linux/Windows/macOS runners. Check the actual commit's
job results and reproduce on your approved environment; this is not an all-platform support guarantee.

If you are unsure which evidence tool fits the question, start with the
[offline workflow finder](harness/README.md#find-an-evidence-workflow-by-the-question-you-need-to-answer):
`aau workflows list`, `aau workflows find cost`, or `aau workflows show supplier-evidence`.
It explains inputs, receiving controls and unresolved human decisions without inspecting agency data.
An explicit `aau workflows demo supplier-evidence --out NEW_DIRECTORY` builds synthetic learning
material only; its native failures and unknowns remain visible, and its pins are not agency approvals.

### Questions before a pilot review

**[Choose a question in the pilot field guide](https://immu4989.github.io/awesome-agentic-usecases/pilot-guide/).**
Start with what could change your decision. Compare the paired examples and record what evidence
is still missing. [Take the worksheet, reports and original synthetic inputs offline](docs/PILOT_FIELD_GUIDE.md)
for a meeting without accounts, installation or agency data. For technical replay use a trusted matching
checkout or [take the separate source kit and two evidence ZIPs](docs/OFFLINE_REPLAY.md). The second route
needs approved Python 3.11+ but no Git or package installation. Check the receipt and the findings:
reproducing the teaching files is not an independent test of an agency system.

**For one worked example, start with the [linked pilot brief](https://immu4989.github.io/awesome-agentic-usecases/pilot-brief/tradeoff.html).**
The same records show a better deadline score, worse results on comparable workloads and
more time recorded unfulfilled. [Reproduce all three findings](docs/PILOT_BRIEF.md) without
copying a summary between tools. Then ask whether four favorable results out of
five missing ones would change that conclusion. [See why the same count can
give opposite answers](https://immu4989.github.io/awesome-agentic-usecases/pilot-brief/placement.html)
and [check the arithmetic](docs/PILOT_BRIEF.md#four-out-of-five-would-that-be-enough).

**Reviewing together without network access?** [Download the pilot briefing kit](https://immu4989.github.io/awesome-agentic-usecases/pilot-brief/).
After local review, open the included start page with a browser. No software installation or
real records are needed. An analyst can [rebuild the delivery without extracting the ZIP](docs/PILOT_BRIEF.md#take-the-brief-to-a-meeting).

Try these synthetic exercises in the linked previews or with the current repository harness.
Read each report even if demo creation succeeds. No service credentials or applicant data
are needed. None of these exercises creates an approval record.

| Reviewer’s question | Offline exercise | Evidence to challenge |
|---|---|---|
| Did the export omit part of the evaluation? | `aau workflows demo recording-preflight --out check-export` | Compare `shrunken-census` with `recorded-failure`. The former drops two of six attempts. The latter is complete despite a low score. |
| How much does the sample support? | `aau workflows demo case-mix-support --out check-sample` | Contrast `small`, `large` and `fixed-benchmark`. The same 30-point rise does not support the same inference. |
| Did missing outcomes change the story? | `aau workflows demo pilot-flow --out check-pilot` | In [the assignment review](docs/PILOT_FLOW.md), compare `attrition` with `complete`. Both show 80% versus 60% among known outcomes. Only one has follow-up for everyone assigned. |
| Did one service get the easier work? | [Compare the two workload mixes](https://immu4989.github.io/awesome-agentic-usecases/pilot-strata/reversal.html) | In the [offline review](docs/PILOT_STRATA.md), challenge a 33-point lead that becomes a 7.5-point deficit. Then withhold five outcomes and check what can still be concluded. |
| Did the service arrive by the deadline? | `aau workflows demo pilot-window --out check-service` | In [the service timeline review](docs/PILOT_WINDOW.md), compare `reopened-before`, `reopened-after` and `closed-only`. Verify actual fulfillment evidence and complete follow-up across channels. |
| Did a better deadline score hide longer periods without fulfillment? | [Compare two requests with the same final state](https://immu4989.github.io/awesome-agentic-usecases/pilot-time/reopened.html) | [Replay the service-time review](docs/PILOT_TIME.md). A reopening adds 26 days to one record but leaves its deadline result unchanged. |
| Can we tell a valid negative finding from the wrong evidence? | [Open the practice sheet or get the source starter](https://immu4989.github.io/awesome-agentic-usecases/pilot-starter/) | [Separate the exercise from its key](docs/PILOT_EXERCISE.md). Check the isolated participant copy, replay downloaded responses and retain first-round misses. Practice is not independent reproduction. |
| Could two reviews share the same mistake? | [Compare two sets of public practice rounds locally](https://immu4989.github.io/awesome-agentic-usecases/pilot-starter/compare.html) or [read the script-free example](https://immu4989.github.io/awesome-agentic-usecases/pilot-starter/agreement.html) after practice. | [Replay both histories](docs/PILOT_EXERCISE.md#5-compare-two-reviews-without-losing-shared-mistakes). Compare agreement with the key, shared missed defects and unresolved cases. Identical answers do not prove independent review. |
| Could people still use an alternative route while a defect was open? | `aau workflows demo interim-access --out check-access` | Compare `eight-of-forty` with `unobserved`. Thirty-two hours of recorded downtime and 32 hours of missing evidence need different follow-up. |

If the original delivery is a CSV file, use the [CSV preflight](docs/CSV_PREFLIGHT.md)
with an explicit mapping. Do not turn blank cells into zeros or remove incomplete attempts
to satisfy a strict importer. Retain the complete file under the applicable handling rules.

Ask the evidence owner for the independently retained plan **before** reviewing results.
Preserve the later export separately. Assign someone to resolve omissions, justify sample
selection and check the actual usability of the alternative route. [GAO’s data reliability
guide](https://www.gao.gov/products/gao-20-283g) addresses completeness alongside accuracy and
fitness for the intended purpose. These exercises inspect specific recorded properties; they
cannot establish the other conditions or replace that assessment.

### Read or transfer the evaluator workbook

**Five-minute exercise for a supplier review:** [Would you accept a higher score?](https://immu4989.github.io/awesome-agentic-usecases/paired-review-lab.html)
Ask one reviewer to defend the headline score and another to challenge it. Compare
the first three synthetic examples, then record the losses, unknowns and follow-up
owner. [Download the single HTML file](docs/paired-review-lab.html) with **Download raw file**
for an offline meeting; no installation, JavaScript or uploads are needed.
The [native review guide](docs/BYO_REVIEW.md) explains how to reproduce the results.
For a code review, [trace the staffed-access regression and its repair](harness/examples/paired-routing/).
Ask separately whether anyone could actually reach staffed help; a routing label cannot answer that.

**Five-minute exercise for a service team:** [Was the service really available?](https://immu4989.github.io/awesome-agentic-usecases/interim-access-lab.html)
Leave the request on time, but change the desk from “Closed” to “No log.” Predict what you can
say about the remaining 32 hours. Then choose “Open” and delay the response. Which finding
changes? All 24 combinations use synthetic records. For a disconnected session, download
[the single HTML file](docs/interim-access-lab.html) with GitHub’s **Download raw file**
button and open it in a browser with JavaScript enabled. No upload or installation is needed.

For a guided workbook session, [read all 18 synthetic examples without installing software](https://immu4989.github.io/awesome-agentic-usecases/evaluator-workbook/).
For restricted networks, review the download and its matching source revision before transfer.
With Python 3.11+ and a separately trusted matching checkout, use the
[no-install receiver](docs/OFFLINE_WORKBOOK_RECEIVER.md) to check the entire ZIP and rebuild
a fresh copy locally. Keep the original ZIP and receipt separate. The receiver never extracts
the download. A match is exact reproduction of synthetic material, not publisher authentication.
You can also create the [offline evaluator workbook](harness/README.md#work-through-a-verified-offline-evaluator-workbook)
from the trusted current installation:

```bash
aau workflows workbook --profile evaluator-start --out evaluator-start
aau workflows verify-workbook evaluator-start
```

After verification, open `evaluator-start/index.html` directly as a local file; no server or external
links are required. Follow outcome-history revisions, exposure-stratified grader agreement, then
fixed case-mix comparisons. The workbook retains all six examples in each lesson, including three
native exit-0 and fifteen native exit-1 results. Its native replay commands are relative to the
workbook directory. Verification regenerates trusted synthetic examples and checks exact bytes;
it does not execute supplied input or establish a real evaluation, independent reproduction,
evidence acceptance or agency readiness. Use a new destination; existing folders are not overwritten.

If the review environment cannot use a package index, use the
[audited offline installation kit](harness/README.md#prepare-an-offline-installation-kit).
It separates preparation, independently checked transfer pins, explicit hash-locked installation,
and installed-source receipt comparison. It requires approved Python 3.11+ and pip/venv; it does
not bundle the interpreter, grant installation permission, or attest an air gap.

If local installation is authorized, a [disposable first-run trial](harness/README.md#keep-a-first-run-record-even-when-installation-fails)
can record setup failures before the AAU command becomes usable. Keep each unsuccessful attempt,
including its original pins, separately from later retries. The trial installs and executes an
approved local wheel; the standalone kit verifier does not. A trial report is not proof of an
independent evaluation or a time estimate for another organization.

Before comparing installation results across environments, define the expected slots and the
approved kit. After collection, record each first attempt and retry separately, leaving missing
entries explicit. The [offline first-attempt review](harness/README.md#keep-failed-first-attempts-visible-across-a-planned-installation-review)
checks both controls without running an installation. Try the synthetic example from a trusted checkout:

```bash
python -I -S harness/tools/offline_cohort.py demo --out setup-review
```

In `recovered-with-missing`, both retries passed, but none of the three slots has a verified first
pass. One first attempt failed, one stopped at a checkpoint, and the third was never supplied.
These are teaching records, not a count of evaluators, independent reproductions or deployments.

From a reviewed, trusted current checkout using an approved, maintained Python 3.11 or newer:

```bash
pip install -e harness
aau self-check run --out /tmp/agency-installation-check
aau self-check verify /tmp/agency-installation-check
aau grader-demo --out /tmp/agency-grader-example
aau grader-pack demo --out /tmp/agency-label-to-grader-handoff
aau grader-materials demo --out /tmp/agency-grader-materials
aau grader-repeats demo --out /tmp/agency-grader-repeats
aau accessibility-review demo --out /tmp/agency-accessibility-evidence
aau scrt-review demo --out /tmp/agency-existing-accessibility-report
aau garak-review demo --out /tmp/agency-scan-evidence
aau garak-compare demo --out /tmp/agency-scan-change-example
aau garak-reproducer demo --out /tmp/agency-minimized-scan-example
aau grader-compare demo --out /tmp/agency-grader-change-example
aau candidate-bounds demo --out /tmp/agency-candidate-family-example
aau paired-review demo --out /tmp/agency-paired-comparison
aau evidence-index demo --out /tmp/agency-evidence-handoff
aau evaluation-design demo --out /tmp/agency-study-design
aau reference-review demo --out /tmp/agency-reference-example
aau coverage-review demo --out /tmp/agency-coverage-example
aau lifecycle-cost-demo --out /tmp/agency-cost-example
aau inspect-eval demo --out /tmp/agency-inspect-example
aau promptfoo-eval demo --out /tmp/agency-promptfoo-example
aau promptfoo-review demo --out /tmp/agency-promptfoo-policy-example
aau inspect-review demo --out /tmp/agency-inspect-review-example
aau evaluation-demo --out /tmp/agency-evidence-example
aau inspect-pack /tmp/agency-evidence-example/repaired --expect evaluation-review
```

Use new output paths if those directories already exist. Installation may need network access
for build/runtime dependencies; the demo and review commands themselves work offline. These
features require the current checkout/local wheel, not the older public PyPI release. Do not
install software or copy evidence onto agency systems without the necessary authorization.

Before relying on an exit promise, try the [executable continuity rehearsal](harness/README.md#rehearse-export-restore-and-workflow-continuation):
`aau exit-rehearsal demo --out /tmp/agency-exit-learning`. This explicit command runs trusted
local subprocesses against synthetic SQLite and JSONL state, checks retained records and actual
resumed effects, and records measured stage timings. It needs no vendor account or agency data.
Treat it as a reference experiment for your own reviewed procedures, not evidence that your
production vendor migration, recovery objectives, access revocation or records obligations are met.

Receiving a complete accessibility packet? The [unified inspector](harness/README.md#receive-accessibility-evidence-through-the-same-inspector)
routes automated/manual evidence, SCRT reports, OpenACR claims and explicit claim/test associations
through their full native verifiers. Supply your independently retained plan fingerprint with
`--plan-sha256`; never derive trust from the supplier's own copy. Diagnostic success is not conformance
or agency approval, and failed/unknown evidence remains visible. OpenACR routes need the explicit
optional parser installation; the inspector makes no network requests or installation changes.

For one incoming packet, start with the [inspection guide](harness/README.md#inspect-supplier-service-and-continuity-evidence-without-upgrading-its-conclusions).
Specify the expected profile. For SARIF, OpenVEX and SBOM, retain **both** the receiving-plan
hash and the exact original source hash separately from the delivery. A replayable alternative
file can still be the wrong delivery. A match is not evidence that a supplier's claim is true.

For supplier static-analysis evidence, [SARIF receiving review](harness/README.md#review-sarif-deliveries-without-hiding-suppressed-or-unavailable-evidence)
retains suppressed findings, failed execution and unavailable result arrays under a separately pinned
receiving plan. It is an offline evidence diagnostic, not a security approval or verified vulnerability
assessment. Try `aau workflows show sarif-evidence` before choosing required controls for your context.

The repository's [OpenVEX example exports](agent-incident-exchange/README.md) are fixture evidence,
not supplier production vulnerability determinations. Their conservative status preserves unknown
production impact even when a synthetic regression passes. The [native interoperability probe](harness/compatibility/openvex/README.md)
tests a pinned upstream implementation separately from the checks that prevent unsupported status
claims. Format acceptance alone must not close a vulnerability or suppress a finding.

For software inventories, [SBOM scope review](harness/README.md#review-sbom-scope-without-turning-missing-dependencies-into-empty-lists)
checks receiver-selected product identity, lifecycle, freshness and explicit dependency declarations.
Missing graph entries remain unknown; nested assemblies and completeness claims do not silently
fill those gaps. Try `aau workflows show sbom-evidence`. Matching declarations do not establish
complete inventory, authenticated software, minimum-elements conformance or acquisition approval.

For signed software deliveries, [artifact receiving review](harness/README.md#verify-signed-artifact-deliveries-against-independent-controls)
verifies a signature and exact artifact bytes under an explicitly supplied local key, then checks
independent artifact/key pins and expected build declarations. Prepare the pinned native verifier
explicitly; review never installs tools. This does not authenticate a supplier, establish truthful
provenance or a SLSA level, or authorize use. Native verification is distinct from receiving trust.

For a combined delivery, [supplier security evidence handoffs](harness/README.md#receive-supplier-security-evidence-without-averaging-away-open-findings)
retain the three native reviews separately under independent plan and source pins. Use
`aau workflows show supplier-security`. Verified delivery is not a security pass or evidence
that different formats describe the same product, build or operational scope.

For an incoming supplier declaration, [OpenVEX receiving review](harness/README.md#review-openvex-assertions-without-treating-them-as-verified-fixes)
checks exact requested subjects and receiver-selected assertion age while retaining duplicates,
conflicts and missing evidence. Use `aau workflows show openvex-evidence`. A complete declaration
can have no diagnostic tripwires while its truth, supplier identity and remediation remain unassessed.

The [installation self-check](harness/README.md#check-an-installation-without-a-checkout) runs nine
fixed synthetic behaviors, including expected failures, without a checkout or development dependencies
after installation. Its small receipt records source hashes and closed result codes, not agency data;
verification reruns the checks, not a claim that a prior run is authentic. It complements the offline
kit audit and does not replace agency-specific evaluation or the full developer test suite.

The grader, reference-label, coverage, cost, and Inspect-format demo directories include readable `README.md` files and replay commands.
All demonstrations are constructed examples, not government field trials. A successful
synthetic run verifies the mechanism, not mission suitability or deployment authorization.

## Follow one mission through the evidence

To inspect vendor declarations beside separately recorded tests, use the optional
[claim/test association review](harness/README.md#put-vendor-claims-beside-separately-recorded-tests).
It requires an explicit receiver-controlled crosswalk and independently pinned original reports;
missing tests, mixed outcomes and unmapped failures stay visible. A reviewer must establish
scope compatibility and mapping validity. The tool does not conduct independent testing,
validate a vendor claim or make an accessibility/conformance decision.

For machine-readable vendor accessibility declarations, the optional
[native OpenACR review](harness/README.md#review-native-openacr-vendor-claims-without-assuming-conformance)
checks a receiving census against original YAML and a separately pinned catalog. It exposes
omissions and adverse declarations but does not verify the underlying tests. PyYAML 6.0.4 needs
separate approved installation; it is not included in the base offline kit. An ACR claim is not
a substitute for independent evaluation, qualified review, or agency acceptance authority.

| Question | Existing capability | What still requires accountable human review |
|---|---|---|
| What decision and affected users are in scope? | [Federal Mission Assurance](federal-mission-assurance/) and [Pilot Launch Pack](federal-pilot-kit/pilot-launch/) | Intended use, prohibited decisions, responsible roles, data permissions, appropriate impact determination |
| Does the grader reject real failures and accept legitimate solutions? | [Grader review](harness/README.md#audit-the-grader-before-trusting-its-scores) | Expert reference labels, ambiguity resolution, held-out design, and real-world relevance |
| Did exposure exclusions make grader agreement look better by removing difficult cases? | [Exposure-stratified grader audit](harness/README.md#audit-grader-agreement-without-hiding-exposed-or-unknown-cases): run `aau grader-exposure demo --out strata` and compare `selective-exclusion` with `exposed-correct`. | Independent exposure and judgment pins, complete history, justified family assignments, protected validation references and meaningful subgroup coverage; a smaller error count after exclusion is not a correction |
| Does a recorded security scan contain every requested attempt and agree with its own counts? | [Offline garak review](harness/README.md#review-garak-security-scan-evidence-without-running-a-scanner) | Authorized testing, appropriate threat coverage, genuine target execution, detector correctness, severity and remediation; a reconciled log is not a security pass |
| Did scan outcomes change, or were the test inputs changed or omitted? | [Input-pinned scan comparison](harness/README.md#compare-security-scans-without-mistaking-lost-evidence-for-a-fix) | Authentic target/scanner configuration, complete effective inputs, valid detection, independent remediation validation and acceptance authority; fewer recorded hits are not a verified fix |
| Can a maintainer reproduce a scan-review diagnostic without copying raw prompts and configuration? | [Payload-minimized scan reproducer](harness/README.md#reproduce-a-scan-review-failure-without-copying-original-payloads) | Disclosure review, residual linkage risk, approved sharing channels and original-input custody; replaced payloads do not establish anonymization or reproduce exploit behavior |
| Does repeated grading contradict itself, consistently make the same mistake, or omit planned judgments? | [Repeated-grader diagnostic](harness/README.md#diagnose-repeated-grading-without-voting-away-failures) | Genuine repeated executions, fixed grader configuration, authentic evidence, correct references, and meaningful consequences; neither consistency nor a valid diagnostic is approval |
| Did the grader audit use the delivered panel labels and the intended validation partition? | [Source-retaining grader packet and provenance links](harness/README.md#hand-off-a-grader-audit-with-its-reference-label-provenance) | Genuine judgments, correct labels, qualified independent reviewers, protected validation data, and justified rubric; verified linkage is not truth or grader approval |
| Do the delivered rubric and case files match the grader plan's declared fingerprints? | [Original-material byte checks](harness/README.md#match-original-rubric-and-case-materials-to-the-grader-plan) | Authentic sources, meaningful rubric, complete event history, correct judgments, and authorized disclosure; matching bytes prove none of these |
| How much could unresolved references change the grader's error counts? | [Reference-resolution sensitivity](harness/README.md#examine-unresolved-label-sensitivity-without-assigning-labels) | Qualified adjudication, plausibility of binary resolution, correctness of already decided labels, and meaningful error consequences; these ranges are conditional arithmetic, not confidence or acceptance bounds |
| Did a grader update fix errors, introduce others, or stop judging hard cases? | [Paired grader comparison](harness/README.md#compare-grader-changes-without-mistaking-abstention-for-correction) | Reference correctness, protected validation sets, independent pins, error severity, uncertainty, and whether abstention or human review is appropriate |
| Does uncertainty account for all systems planned for evaluation? | [Candidate-family bounds](harness/README.md#reserve-uncertainty-across-all-planned-candidates) | Prospective family definition, IID sampling assumptions, meaningful criteria/scopes, stable execution, missing submissions, and separate acquisition decisions |
| Did a changed system improve the same cases while introducing new failures? | [Paired system review](harness/README.md#compare-paired-systems-without-hiding-new-failures) | Authentic pairing, prespecified systems/scopes, valid scoring, IID assumptions when used, practical importance, absolute risk, and separate acquisition decisions; non-detection is not equivalence |
| Can a reviewer record a judgment without an account or a JSON editor? | [Offline rating worksheets](harness/README.md#collect-reference-ratings-with-offline-worksheets) bind actual text to a plan and check returned files. Try `aau rating-sheet demo --out panel-demo`. | Approve the entire evidence set for every recipient. Verify the individual worksheet before opening it. Set local rules for assignment, safe transfer, retention, accommodations, conflicts of interest and independent review. |
| How were the reference labels decided? | [Reference-label review](harness/README.md#preserve-reviewer-disagreement-before-exporting-reference-labels) | Reviewer qualifications/independence, appropriate rubric, authentic evidence, blinding, and whether any adjudication is justified |
| Which declared conditions still lack evidence? | [Condition coverage review](harness/README.md#find-untested-conditions-before-trusting-averages) | Mission-relevant dimensions, justified floors/exclusions, correct annotations, semantic diversity, population representativeness, and permission to use the evidence |
| Did a better overall score come from a different mix of cases? | [Fixed case-mix comparison](harness/README.md#compare-changing-cohorts-with-a-fixed-case-mix): run `aau case-mix demo --out case-mix` and inspect `reversal`, where raw success rises while both cells worsen. | Prospective weight/grid choices, comparable scoring, authentic and representative cohorts, selection and missingness, and privacy; fixed weighting is descriptive, not a paired comparison, causal estimate or proof of public benefit |
| Did the supplier use the requested requirements and baseline? | [Pinned evidence intake](harness/README.md#check-delivered-evidence-against-a-receiving-team-request) | Independent control of expected hashes; requirements that actually reflect the mission |
| Did local observations reproduce what the supplier reported? | [Compare three same-case returns](https://immu4989.github.io/awesome-agentic-usecases/pilot-retest/shift.html) or [prepare the offline retest](federal-pilot-kit/RETEST.md) | Verify the build, operator independence and underlying records. A public same-case comparison is not a held-out test. Keep missing tests and untested requirements visible. |
| What happened on new cases defined by the agency team? | [Inspect two 3/4 results](https://immu4989.github.io/awesome-agentic-usecases/pilot-challenge/separate-miss.html) or [prepare a separate challenge](federal-pilot-kit/CHALLENGE_REVIEW.md). Among cases declared separate from the supplier, exact results differ: 2/2 versus 1/2. | Check the basis for each exposure label. A declaration does not prove independence. Keep unrun cases visible and the supplier’s original results separate. |
| Was each case right every time, or only once? | [Compare repeated trials](https://immu4989.github.io/awesome-agentic-usecases/pilot-trials/distributed.html) or [issue distinct operator worksheets](federal-pilot-kit/TRIAL_REVIEW.md). If one whole return is absent, 8/8 observed matches leave 0 to 4 cases possibly exact every time. | Retain the original plan and receipt. Confirm delivery, build, access history, and prior failures. These bounds describe planned attempts, not future reliability. |
| Does a submitted return match its source events? | [Rebuild a worksheet from a local JSON Lines export](federal-pilot-kit/CAPTURE_REVIEW.md). In the example, all four evidence hashes match even though a changed authority flag turns 3/4 into 4/4. | Check the original records and resolve the difference before scoring. A faithful transcript can still describe a failure. Missing events stay unavailable. |
| Can an operator check their assignment without receiving coordinator materials? | [Use a single reviewed Python file](federal-pilot-kit/OPERATOR_CHECK.md) to verify the three assigned files, detect wrong-run returns and report gaps before transfer. | Obtain the checker and expected digest independently. A complete return can document an authority failure. Check the substance separately. |
| Did a new delivery fill a gap or replace a previous result? | [Compare two frozen trial inventories](federal-pilot-kit/TRIAL_DELTA.md) or [trace their source files in RDF](federal-pilot-kit/TRIAL_PROVENANCE.md). One late return fills four gaps but reveals an additional authority failure. | Keep the earlier finding visible. Confirm when each delivery occurred and how the change was resolved. A later file does not invalidate the earlier account. |
| Are all requested review packets present, verified, and linked to the intended evaluation bytes? | [Receiver-pinned evidence index](harness/README.md#hand-off-separate-reviews-with-a-receiver-pinned-evidence-index) | Complete mission scope, independently approved controls and bindings, native failures and gaps, source authenticity, disclosure permission, and human decisions; complete delivery is not approval |
| Can a proposed fixed-horizon study meet both specified error and qualification-probability targets? | [Exact binary design planning](harness/README.md#plan-a-fixed-horizon-evaluation-before-spending-on-runs) | Defensible assumed bundle-failure rates, IID sampling, rubric validity, candidate identities, joint subgroup feasibility, permissions, and separate budget/approval decisions; no actual study is run |
| Did an offline evidence transfer retain the expected files and directory inventory? | [Pinned BagIt transfer](harness/README.md#transfer-evidence-with-independently-checkable-bagit-checksums) | Independently controlled transfer pins, native evidence verification, approved disclosure and handling, records requirements, sender identity, and human decisions; intact transport is not approval |
| Can existing evaluation results be reviewed without rerunning supplier code? | [Offline Inspect import](harness/README.md#reuse-inspect-sample-scores-without-executing-the-log) | Approved mapping/rubric, independently retained plan hash, source authenticity, correct scoring, and permissions for full raw logs |
| Can a Promptfoo export retain failed tests without confusing them with execution errors? | [Offline Promptfoo import](harness/README.md#reuse-promptfoo-exports-without-confusing-failed-assertions-with-execution-errors) | Complete test/column inventory, selected provider/prompt, valid grading, independent mapping approval, source authenticity, and disclosure permission |
| Why was a Promptfoo delivery rejected, and what evidence is missing or ambiguous? | [Source-retaining Promptfoo diagnostic](harness/README.md#review-rejected-promptfoo-evidence-without-repairing-it) | Authentic inventory, interpretation of errors and repetitions, source history, scoring validity, disclosure permission, and separately authorized retesting; a verified diagnostic is not an accepted evaluation |
| Do both original Promptfoo exports reproduce the review required by the receiver? | [Pinned Promptfoo policy handoff](harness/README.md#hand-off-promptfoo-exports-through-a-receiver-pinned-policy-review) | Independent request control, approved baseline and selected columns, meaningful mappings/limits, comparable tasks, authentic scores, and missing context/operating evidence |
| Can an Inspect delivery be checked against fixed receiving-team requirements? | [Pinned Inspect policy handoff](harness/README.md#hand-off-inspect-logs-through-a-receiver-pinned-policy-review) | Independent request-pin control, justified baseline/mappings/limits, scoring validity, task comparability, and missing operational evidence |
| What evidence was interrupted, edited, or omitted from a delivered log? | [Inspect evidence diagnostic](harness/README.md#review-incomplete-inspect-evidence-without-repairing-it) | Meaning of recorded errors/limits, authoritative attempts, justified edits, complete external history, and whether a separately authorized rerun is needed |
| Can we continue a stopped local evaluation without replacing earlier failures? | [Local evaluation journal](docs/EVALUATION_JOURNAL.md) preserves scored cases and flags attempts with no recorded result. | Reconcile possible side effects with the owner before approving a retry. The journal cannot establish exactly-once execution. |
| A supplier reports a higher score. Which previously passing cases now fail? | [Paired native receipt review](docs/BYO_REVIEW.md) shows case-level losses beside the aggregate change and keeps missing responses visible. | Approve the limits separately. Check system versions, scoring validity, service impact and whether the original and proposed runs are comparable. |
| What costs lie outside the model call? | [Lifecycle cost scenarios](harness/README.md#review-lifecycle-costs-without-turning-unknowns-into-zero) | Complete cost scope, credible quantities/rates, contract minimums, nonlinear prices, uncertainty, and affordability |
| Could peak months reverse a pricing comparison? | [Compare monthly demand](https://immu4989.github.io/awesome-agentic-usecases/pilot-pricing/surge.html) and [replay the arithmetic](docs/PILOT_PRICING.md) | Check monthly throughput, equivalent case units, retries, expiration and overage terms. The example tests one expiring allowance; it does not rank vendors. |
| Can the human-review process keep up? | [Finite queue replay](harness/README.md#replay-a-finite-review-queue-without-inventing-human-capacity) | Actual review quality, availability, accessibility, working conditions, and protected decision authority |
| Could a different order prevent a missed deadline? | [Compare two queues with the same miss](https://immu4989.github.io/awesome-agentic-usecases/pilot-capacity/pressure.html) and [check the proposed alternative](docs/PILOT_CAPACITY.md) | Review full workloads, uninterrupted availability, fairness, priority rules and authority. A shortfall can rule out an on-time schedule; no detected shortfall is not proof that one exists. |
| Did the same completion total hide more restarts? | [Inspect first-try and recovered submissions](https://immu4989.github.io/awesome-agentic-usecases/pilot-access/retry-shift.html) and [replay the paired histories](docs/PILOT_ACCESS.md) | Confirm which contacts count as starts, handoffs or retries. Keep unknown histories and confirmed non-starts distinct. A submission is not a benefit decision. |
| Does the record show what happened after each handoff? | [Recorded referral follow-up](harness/README.md#follow-human-referrals-through-service-completion) compares each expected referral with events through a fixed cutoff. Try `aau referral-review demo --out follow-up` and compare `complete` with `decision-only`. | Independent evidence of service delivery, authorized reviewers, the correctness of decisions, and whether people could obtain remedies |
| Are delayed or selective reviews hiding unresolved decisions? | [Delayed-outcome monitoring](harness/README.md#monitor-delayed-decisions-without-counting-missing-reviews-as-correct): try `aau outcome-monitor demo --out outcomes` and compare `selective-review` with `late-arrival`. Keep independent cohort-plan and outcome-log byte pins. | Complete decision capture, authentic review availability, reviewer authority and correctness, representative follow-up, delivered remedies and actual service outcomes; no notifications or eligibility actions are performed |
| Did revised outcomes change the record at an earlier cutoff? | [Outcome revision review](harness/README.md#compare-two-outcome-histories-without-erasing-earlier-warnings): try `aau outcome-revision demo --out revisions`; compare `later-arrivals`, `offsetting-changes` and `changed-evidence`. | Independent request pins, authentic availability history, reasons and authority for corrections, and the adequacy of human review; a detected edit is not misconduct and unchanged history does not erase native findings |
| Did a faster process shift work to applicants? | Run `aau burden-review demo --out journeys`. In the [paired effort review](harness/README.md#compare-applicant-effort-without-dropping-unfinished-journeys), compare `faster-more-work` with `survivor-bias`. Inspect the groups and missing cases before using a completed-only average. | Independent confirmation of comparable starting points, representative journeys, unobserved effort, psychological burdens and actual outcomes |
| Did both comparisons use the same baseline? Was referral evidence delivered? | Try `aau workflows demo service-handoff --out handoff`. Compare the [three examples](harness/README.md#keep-applicant-effort-comparisons-and-follow-up-evidence-separate) in `handoff/example/`. In `changed-baseline`, three packets replay but two baseline files disagree. | Whether the study designs are comparable, the referral records are adequate, and any benefit was actually observed. Do not infer that records concern the same people. |
| Did a later pass hide an earlier failure or missing test? | [Ordered evidence history](harness/README.md#preserve-failed-and-missing-checkpoints-across-an-evidence-history) | Authentic chronology, incident handling, live monitoring, and whether retesting is adequate |
| Can a CI dashboard retain diagnostic warnings without calling them approval? | [Source-pinned diagnostic CI reporting](harness/README.md#publish-source-pinned-diagnostics-without-turning-warnings-into-approval) or the [receiver-owned GitHub Action](.github/actions/aau-diagnostic-review/) replay five native profiles including case mix. Try `later-arrivals`: unchanged earlier history still returns 1, including after transfer. | Independent source/control custody, meaningful denominators, original packet retention, approved CI disclosure and separate acceptance authority; JUnit counts are mechanical checks, not independent observations |
| What did the pilot teach us, including failures? | [Federal AI Lessons Exchange](federal-pilot-kit/lessons/) | Domain validity, disclosure/records review, and which lessons can transfer to another mission |

Do not merge these layers into one “approved” score. A valid evidence pack can document failure.
The evidence index can also request Inspect/Promptfoo conversions and source diagnostics separately,
with independent plan pins and distinct source/plan byte bindings. A valid diagnostic of an interrupted
run never fills a missing conversion slot. Passive imports do not establish execution context; a
policy intake requiring matching context remains unmet. The source-linked examples make that gap explicit.
A fully computed cost scenario can describe an unaffordable or ineffective system. A simulated
review interval does not establish a correct human decision. Human reference labels can be wrong.

The reports themselves must also be usable by reviewers. The
[offline report interaction checks](harness/browser-tests/README.md) exercise keyboard traversal,
table scrolling, disclosure controls, and narrow-layout behavior on fixed synthetic examples.
They include deliberately broken controls. This is targeted automated coverage, not a Section 508
assessment; qualified manual evaluation and authorized usability work remain necessary.
The separate [pinned axe-core check](harness/browser-tests/README.md#independent-automated-accessibility-rules)
now preserves native rule results for the same reports at two widths and expanded disclosure states.
Violations and incomplete results both fail its bounded gate; inapplicable rules never count as passes.
No result replaces an agency's manual assessment, assistive-technology tests, or acceptance authority.

The [accessibility evidence handoff](harness/README.md#link-accessibility-declarations-to-the-original-report)
can bind a declared manual check's original supporting bytes to a separately reviewed SCRT export.
It detects missing, altered, and substituted citations while preserving each packet's findings.
A verified delivery can still contain a failed test or a disputed manual assertion; the linkage
does not establish common product scope, test equivalence, correct judgments, or conformance.

## Why this sequence

[GAO's AI acquisition review](https://files.gao.gov/reports/GAO-26-107859/index.html)
identifies challenges in technical expertise, requirements, early and ongoing testing, and
understanding AI costs. It also calls for systematic acquisition lessons. These findings motivate
making the existing tools usable as one review path; they do not demonstrate that our tools solve
those challenges in practice.

[OMB M-25-22](https://www.whitehouse.gov/wp-content/uploads/2025/02/M-25-22-Driving-Efficient-Acquisition-of-Artificial-Intelligence-in-Government.pdf)
discusses competition, portability, testing, and evaluating ongoing value and costs. This guide
is not contract language or a determination of applicability; agency acquisition/counsel staff
must review current governing requirements.

[GSA's published AI strategy/compliance plan](https://www.gsa.gov/super-intelligence/resources/ai-strategies-and-compliance-plan)
describes independent evaluation, real-world-context testing, and continuing review for high-impact
uses. Our synthetic tests cannot substitute for those activities or for GSA's own approval process.

[GAO's Cost Estimating and Assessment Guide](https://www.gao.gov/products/gao-20-195g)
emphasizes scope, assumptions, data, sensitivity/risk analysis, documentation, and updates. The
new lifecycle-cost command implements only transparent linear scenario arithmetic and missing-cost
disclosure. It does not implement that entire methodology or establish conformity with it.

## What we need before claiming agency usefulness

The coverage walkthrough deliberately gives every recorded attempt a score of one, yet leaves an
assisted/Spanish condition untested. Adding an unclassified case leaves that condition uncertain;
only a matching, classified case meets the declared floor. This is a constructed mechanism check,
not evidence about language access, demographic fairness, service accessibility, or a real agency.
See the [coverage contract and primary sources](harness/README.md#find-untested-conditions-before-trusting-averages).

1. An outside evaluator reproduces a bounded workflow from a clean environment and reports
   setup failures as well as successes. Our own CI is not independent reproduction.
2. A qualified domain team reviews the mission rubric, closest valid counterexamples, reference
   labels, and data representativeness. Protect independent validation data from tuning teams.
3. Authorized reviewers define a small pilot, explicit stop conditions, an appropriate comparator,
   and outcomes that include user burden, errors, recourse, accessibility, and whole-workflow cost.
4. A permitted, privacy-reviewed study measures those outcomes with uncertainty and reports
   adverse findings. No private-data collection, external outreach, or agency representation is
   performed automatically by this repository.
5. Only approved, accurate public summaries become case studies. Synthetic counts, GitHub stars,
   test totals, and model scores must never be presented as adoption or public-benefit evidence.

For now, contribute a public/synthetic reproducer through [CONTRIBUTING.md](CONTRIBUTING.md).
Never publish protected case records, procurement material, credentials, controlled information,
or personal data. A scanner's clean result is not authorization to disclose.
