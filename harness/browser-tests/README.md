# Offline report interaction checks

## Workload reversals

After browser setup, from the repository root with a new output directory:

```sh
python3 -I -B -S harness/tools/pilot_strata.py preview --out workload-pages
node harness/browser-tests/check-pilot-strata.cjs workload-pages
python3 -I -B -S harness/tools/pilot_time.py preview --out duration-pages
node harness/browser-tests/check-pilot-strata.cjs duration-pages --time
python3 -I -B -S harness/tools/pilot_pricing.py preview --out pricing-pages
node harness/browser-tests/check-pilot-strata.cjs pricing-pages --pricing
python3 -I -B -S harness/tools/pilot_capacity.py preview --out capacity-pages
node harness/browser-tests/check-pilot-strata.cjs capacity-pages --capacity
python3 -I -B -S harness/tools/pilot_access.py preview --out access-pages
node harness/browser-tests/check-pilot-strata.cjs access-pages --access
python3 -I -B -S harness/tools/pilot_brief.py preview --out brief-pages
node harness/browser-tests/check-pilot-strata.cjs brief-pages --brief
python3 -I -B -S harness/tools/pilot_brief_pack.py build --out brief-site
python3 -I -B -S harness/tools/pilot_brief_pack.py receive brief-site/pilot-brief.zip --out meeting
node harness/browser-tests/check-pilot-brief-pack.cjs brief-site meeting
```

This checks five [submission histories](../../docs/PILOT_ACCESS.md) including a handoff
without a retry and a missing history beside a confirmed non-start,
six [queue examples](../../docs/PILOT_CAPACITY.md) including the same missed
deadline with and without a workable alternative, five [pricing calendars](../../docs/PILOT_PRICING.md) including every monthly
charge and missing total, five [pilot workload examples](../../docs/PILOT_STRATA.md),
five [duration examples](../../docs/PILOT_TIME.md), and four
[linked pilot briefs](../../docs/PILOT_BRIEF.md), including how placement of missing
outcomes changes the threshold for a lead. The fixtures include a missing arm
and a reopening exactly at the deadline, at 1280 and 320 CSS pixels. It does not test
the classification of real requests or establish accessibility conformance. The pack check
also exercises the ZIP download and the separate offline entry point.

## Pilot field guide

Use a fresh checkout. Build the previews above under `docs/pilot-strata`,
`docs/pilot-time`, `docs/pilot-pricing`, `docs/pilot-capacity`, `docs/pilot-access` and `docs/pilot-brief`
respectively, as in CI. Then run:

```sh
python3 -I -B -S harness/tools/pilot_field_guide.py build --shared-previews --out docs/pilot-guide
python3 -I -B -S harness/tools/pilot_field_guide.py receive docs/pilot-guide/pilot-field-guide.zip --out field-meeting
node harness/browser-tests/check-pilot-field-guide.cjs docs/pilot-guide field-meeting field-download
python3 -I -B -S harness/tools/pilot_field_guide.py verify field-download/pilot-field-guide.zip
python3 -I -B -S harness/tools/pilot_field_guide.py verify-folder field-meeting
```

This compares the online and offline reports, checks both entry points and the printable worksheet,
and replays the actual browser download. The test uses local files with network requests disabled.

## Three-file offline transfer

In a clean trusted checkout with `GITHUB_SHA` set to HEAD, first generate the workbook
and field guide as in the Pages workflow. Run from the repository root:

```sh
python3 -I -B -S docs/build_pilot_replay.py
node harness/browser-tests/check-pilot-replay.cjs docs/pilot-replay replay-downloads
python3 -I -B -S docs/build_pilot_replay.py --check-downloads replay-downloads
```

The browser checks all three downloads at two widths. The builder compares the downloaded
source archive without extracting it. It runs only a fresh copy of the selected committed
source files, checks both evidence ZIPs and rechecks the resulting folder outside the checkout.

## Same-case retest

With a fresh checkout and the browser prerequisites below:

```sh
python3 -I -B -S federal-pilot-kit/tools/retest_review.py demo --out teaching
python3 -I -B -S federal-pilot-kit/tools/retest_review.py preview --out retest-pages
node harness/browser-tests/check-pilot-retest.cjs teaching operator-return retest-pages
python3 -I -B -S federal-pilot-kit/tools/retest_review.py verify-demo teaching
cmp operator-return/observations.json teaching/shift/observations.json
```

The test downloads the blank form without JavaScript, then records six known teaching
observations with the script on. It checks invalid entries, narrow-screen keyboard
access, and the three read-only reports. CI also rechecks the browser return against
the coordinator comparison and requires its expected finding (exit 1).
See the [operator and reviewer guide](../../federal-pilot-kit/RETEST.md).

## Evaluator-defined challenge

These read-only pages compare three runs with the same total. The check should
distinguish a failure on an exposed case from a failure on a case declared separate
and from a missing run. Use new directories outside any real evaluation kit:

```sh
python3 -I -B -S federal-pilot-kit/tools/challenge_review.py demo --out challenge-examples
python3 -I -B -S federal-pilot-kit/tools/challenge_review.py preview --out challenge-pages
node harness/browser-tests/check-pilot-challenge.cjs challenge-examples challenge-pages
node harness/browser-tests/check-pilot-retest.cjs challenge-examples challenge-return --challenge-operator
cmp challenge-return/observations.json challenge-examples/separate-miss/observations.json
python3 -I -B -S federal-pilot-kit/tools/challenge_review.py verify-demo challenge-examples
```

See [how to retain the exposure declarations](../../federal-pilot-kit/CHALLENGE_REVIEW.md).

## Repeated trials

Open each passive report with and without JavaScript, follow the comparison
links by keyboard and distinguish an absent return from a known failure:

```sh
python3 -I -B -S federal-pilot-kit/tools/trial_review.py demo --out trial-examples
python3 -I -B -S federal-pilot-kit/tools/trial_review.py preview --out trial-pages
node harness/browser-tests/check-pilot-trials.cjs trial-examples trial-pages
node harness/browser-tests/check-pilot-retest.cjs trial-examples trial-return --trial-operator
cmp trial-return/observations.json trial-examples/distributed/returns/run-01.json
python3 -I -B -S federal-pilot-kit/tools/trial_review.py verify-demo trial-examples
```

See [how to plan and reconcile repeated trials](../../federal-pilot-kit/TRIAL_REVIEW.md).

## Service evidence exercise

After the browser setup below, from the repository root:

```sh
python3 -I -B -S harness/browser-tests/check_pilot_replay.py
```

Creates a temporary [practice kit](../../docs/PILOT_EXERCISE.md), checks its
participant-only pin, exercises the worksheet and coordinator debrief at 1280 and
320 CSS pixels, and scores the exact bytes of two keyboard-driven downloads.
The check requires all 20 records, 18 untouched cases and a retained retry. It runs
offline with the installed browser, checks selected axe rules without disabling the
page policy, and does not assess people, validate blinding or certify accessibility.

To include the [public practice starter](../../docs/PILOT_STARTER.md), use a trusted
clean disposable checkout with no existing `docs/pilot-starter` directory:

```sh
GITHUB_SHA="$(git rev-parse HEAD)" python3 -I -B -S docs/build_pilot_starter.py
python3 -I -B -S harness/browser-tests/check_pilot_replay.py docs/pilot-starter
```

The browser opens the warm-up, follows the practice link and downloads the exact
source ZIP without extracting it. The local scorer must accept the saved public
answer, preserve 19 omissions and reject that same file on a fresh assignment.
The [self-check](../../docs/PILOT_SELF_CHECK.md) uses that same download. It must
match an independently calculated reference, accept a reversed selection of rounds
1 and 2, and clear a stale score on invalid input. The suite compares browser
scoring logic against 21 Python CLI reports, including full omissions and a
perfect start followed by regressions. The keyboard check opens the separate
coordinator comparison at desktop and narrow widths, checks both case tables
and contrasts joint errors with agreement. Keep the worksheet free of answers;
the separate public feedback and coordinator pages disclose the key.

The same command temporarily serves just the two trusted HTML files on an
ephemeral loopback port (127.0.0.1) to exercise the same-origin download link.
The download check uses a separate script-disabled browser context. The test
matches saved HTML to the trusted build before opening it offline, without
companion files. The interaction checks also use an actual browser response.
It tests identical sets, no joint decisions, unequal retries, stale results,
rejection and recovery. It compares both 20-row views and every reported
count with the Python coordinator replay across 22 pairs of synthetic histories.
The Python path verifies saved reports; the browser is for local feedback only.

This suite checks specific browser behavior in synthetic evidence reports. It is **not** a
WCAG or Section 508 conformance assessment, an Accessibility Conformance Report, certification,
screen-reader test, or evidence that users with disabilities have evaluated the workflow.

## Paired comparison exercise

From the repository root, use the pinned browser setup below and a new output folder:

```bash
python -I -B docs/build_paired_review_lab.py --check
node harness/browser-tests/check-paired-lab.cjs docs/paired-review-lab.html paired-lab-results
```

The builder generates and replays eight synthetic packets, then compares the lesson
to the checked-in bytes. Edit `docs/templates/paired-review.html.in` or the builder
and run it without `--check` to refresh the page. The browser exercises disclosure
controls with JavaScript disabled, checks reflow at 320 and 1280 CSS pixels
([W3C reflow rationale](https://www.w3.org/WAI/WCAG22/Understanding/reflow.html)), and
checks that closed answers appear in Chromium print mode. It runs axe separately
on closed and expanded states. Keep screenshots and test output local.

## First-recording handbooks

Install the current harness and the pinned browser tools as below. Use fresh directories:

```bash
python -I -B harness/tools/build_workflow_handbook.py --check
for guide in recording-preflight csv-preflight checked-import; do
  aau workflows demo "$guide" --out "learning/$guide"
done
node harness/browser-tests/check-workflow-handbooks.cjs learning learning-results
```

This covers local links, keyboard order, text selection, disclosure controls, narrow
tables and the pinned automated rules in both collapsed and expanded states. A missing
document language must be detected as a negative control. Keep screenshots and raw
results local. If the maintained references change, regenerate the bundled text with
`python -I -B harness/tools/build_workflow_handbook.py` and inspect its diff.

## Service-access exercise

With the pinned browser tools installed as below, run from the repository root:

```bash
python -I -B docs/build_interim_access_lab.py --check
node harness/browser-tests/check-interim-lab.cjs docs/interim-access-lab.html
```

This separate test enables the fixed local lesson's JavaScript. It checks 24 combinations at
two widths, keyboard interaction, stale answers, wrong predictions, reset, selected automated
accessibility rules and print generation. Only a separate download context accepts the four
expected synthetic downloads; their names and bytes must match the displayed replay controls.
The lesson makes no service calls. To change it, edit `docs/templates/interim-access.html.in`
or the builder, regenerate without `--check`, and commit the rendered page too.

## Reproduce

From a trusted current checkout, with approved Python tooling and Node.js 20+:

```bash
python -m pip install -e 'harness[openacr]'
npm ci --prefix harness/browser-tests --ignore-scripts --no-audit --no-fund
harness/browser-tests/node_modules/.bin/playwright install chromium --only-shell
python harness/tools/make_report_accessibility_fixtures.py --out /tmp/aau-report-fixtures
node harness/browser-tests/check-reports.cjs /tmp/aau-report-fixtures
```

Use a new fixture directory. On Linux the browser may need system dependencies; CI uses
Playwright's `install --with-deps chromium --only-shell` on an ephemeral runner. Do not install
software or system packages on restricted systems without approval. Tool/browser installation
may need network access; the keyboard/layout checks run with page scripts disabled, network offline,
and resource requests restricted to the selected local report. This is not an OS-enforced air gap.
Playwright, axe-core, and their transitive packages are pinned with registry integrity values in package-lock.json.
These are optional development/CI dependencies, not dependencies of the AAU Python runtime.

An optional third argument names a **new** screenshot directory:

```bash
node harness/browser-tests/check-reports.cjs /tmp/aau-report-fixtures /tmp/aau-report-screenshots
```

Screenshots remain local unless a user separately chooses to publish them. The suite prints the
actual browser and Playwright versions, tested widths, scroll count, and rejected negative controls.
The optional screenshots include all three SARIF, OpenVEX and SBOM cases at both tested widths,
with separate result/statement/inventory-table images. Suppressed findings, failed empty runs, repeated
findings, unresolved declarations, conflicting claims, and stale inherited timestamps can also
receive visual review, alongside explicit SBOM graphs, missing leaf rows and duplicate references.
The omitted-defect SCRT retest report is also captured at both widths.
The delayed-outcome report with late-arriving reviews has desktop and narrow screenshots too.
The outcome-history comparison with replaced evidence is captured at both widths as well.
The grader-exposure report captures selective exclusion without hiding full validation errors.
All eight service-window reports are checked at both widths, with their native
comparison links and the direction of the late-completion example.
All six original-assignment pilot reports are checked at both widths, including the
fully missing ledger. The keyboard check asserts the headline bounds for both attrition
and absent follow-up. An omitted pilot report prevents either browser runner from starting.

The case-mix reversal report is captured at both widths, keeping the rising raw rate beside
declining fixed-mix results; missing-cell and masked-regression reports are also checked.
All four case-mix sample-support and seven interim-access reports are included in the default
keyboard and axe inventories. With a screenshot directory, all eleven receive desktop and
narrow screenshots. Sample-support checks distinguish the small/large-study intervals from
withheld fixed-benchmark and stopped-early inference, without counting repeats as cases.
Interim-access checks distinguish eight recorded hours from forty required hours, missing
evidence from a recorded gap, and acknowledgement from late fulfilment or absent request census.
Three native agent-receipt comparisons also receive both widths and optional screenshots:
`complete`, `aggregate-gain-with-loss`, and `baseline-unavailable`. These retain an individual
loss beside improving totals, and distinguish an unavailable error-side comparison from an
assessed gain. A clean comparison does not establish independent samples or deployment approval.
Narrow table images show the initial horizontal position; keyboard
scrolling and reachability are exercised separately by the assertions.

## Public workbook preview

From a clean trusted checkout, build the same fixed synthetic preview as Pages. The builder
checks the commit and exact harness source bytes, and requires a new `docs/evaluator-workbook/`
directory. This is generated output; do not commit the generated files.

```bash
GITHUB_SHA="$(git rev-parse HEAD)" python3 -I -B docs/build_evaluator_workbook.py
node harness/browser-tests/check-workbook-preview.cjs docs/evaluator-workbook preview-transfer
python3 -I -B -S harness/tools/receive_workbook.py preview-transfer/evaluator-start.zip --out received-workbook --json
```

The browser activates the download with Enter in a separate, offline, script-disabled
context. It checks the local URL, filename, exact bytes, size and SHA-256 against the
generated ZIP and build records. Report and axe contexts reject all downloads. Omit the
optional new transfer directory to check without saving. CI passes the actual downloaded
bytes to the Python 3.11+ receiver; use new directories for both steps. Never commit either.

The Pages build independently checks the no-install handoff outside the published tree
before upload. A separate deployment job
depends on that build; full CI and browser checks are separate from deployment. The local
Chromium preview test does not assess screen-reader behavior or establish conformance.

## Offline-kit workflow profile

For trusted synthetic workflow output produced by the installed offline kit, use the closed
`kit-workflows` profile. `ROOT` contains `outcome-revision/example/` and `grader-exposure/example/`;
both output arguments below must name new directories:

```bash
node harness/browser-tests/check-reports.cjs ROOT SCREENSHOTS --profile kit-workflows
node harness/browser-tests/check-axe.cjs ROOT RESULT_DIR --profile kit-workflows
node --test harness/browser-tests/check-axe.test.cjs
```

Both runners use the same six fixed `review.html` paths: outcome-revision's `changed-evidence`,
`later-arrivals`, and `offsetting-changes`, plus grader-exposure's `selective-exclusion`,
`missing-history`, and `exposed-correct`, each below its `example/` directory. Missing files or an
unknown profile fail; there is no caller-supplied report list or glob. With no profile flag, the
existing source-checkout inventory and commands above remain unchanged.

The profile retains both viewports, offline/request-denial protections and all existing controls.
Keyboard negative controls use the first selected page; screenshots capture all six pages at both
widths. Axe retains disclosure expansion, its pinned engine, CSP and negative/defense controls,
and records the selected profile and its inventory-source hash. These are report-presentation
checks on generated synthetic output, not kit authenticity, replay correctness, conformance or
evaluation of real service users. Do not substitute received or confidential documents.

## Interactive rating worksheets

Use only fresh **synthetic** inputs from the matching trusted checkout. The separate
[rating-sheet workflow](../README.md#collect-reference-ratings-with-offline-worksheets)
needs JavaScript for local validation and downloads. Do not point the browser runner at received
files. With the dependencies above installed, use new directories:

```bash
aau rating-sheet demo --out /tmp/aau-rating-demo
node harness/browser-tests/check-rating-sheet.cjs /tmp/aau-rating-demo/prepared /tmp/aau-rating-returns
python harness/tools/check_rating_downloads.py /tmp/aau-rating-demo /tmp/aau-rating-returns /tmp/aau-rating-replay
```

Chromium keeps the worksheet's content security policy, uses offline mode and blocks unexpected
requests. The test exercises Tab navigation, visible focus, invalid input, explicit empty, partial
and completed downloads, escaped markup and narrow-screen reflow. The pinned axe engine runs
against both opened worksheets at 320 and 1280 pixels; violations and incomplete results fail the
check. These scans are separate from the script-free report inventory below.

The Python replay then checks the **downloaded bytes**. The two sheets show different case orders.
Both browser paths judge the authorized case `pass`, the unauthorized case `fail`, and the withheld
case `abstain`. Both abstentions must survive, leaving one reference unreviewed. These known
answers test alias reconciliation, not rater quality. They differ intentionally from the demo's
prebuilt returns, which contain a disagreement and an omission.

## Tested scope

The shared `REPORTS` inventory in `check-reports.cjs` supplies both browser suites; each runner
prints its actual report count. Reports cover service handoffs (open findings, missing follow-up evidence and
changed baselines), applicant burden (dropout, more work despite faster completion,
and unknown effort), recorded referrals (complete, decision without service completion,
and correction after an earlier failure), policy failures and passing results, cohort regressions, diagnostic dossiers,
operating-budget gates, candidate matrices, retry evidence, reference labels, condition coverage,
fixed case-mix comparisons with composition reversal, an absent cell and a masked within-cell decline,
conditional sample support with small/large samples, a fixed benchmark and early stopping,
interim access with overlapping availability, missing coverage, route handoff, late fulfilment,
an absent request census, contradictory availability and intake on an unavailable route,
paired native agent receipts with clean outcomes, aggregate gains hiding a loss and unavailable baseline performance,
incomplete Inspect and Promptfoo evidence, source-retaining Promptfoo policy handoffs, paired grader changes, candidate-family uncertainty, paired-system comparisons, evidence indexes,
including native-source missing-conversion and unavailable-context deliveries,
executed SQLite-to-JSONL reference rehearsals with clean transfer, lost receipts and unknown time limits,
accessibility handoffs with linked failures, altered citations and missing SCRT reviews,
linked grader false passes and substituted reference-label deliveries,
matched original grader materials and a changed-rubric delivery,
repeated grader contradictions, consistent errors, and incomplete deliveries,
declared exposure reviews with separated families, a related public variant and missing history,
grader agreement by exposure with selective exclusion, missing history and exposed correct judgments,
delayed-outcome monitoring with selective review, late availability and reused evidence,
outcome-history revisions with replaced evidence, ordinary later arrivals and offsetting decision changes,
garak scan hits, unfinished attempts, inconsistent summaries, and their three payload-minimized
synthetic scan-review counterparts,
SARIF deliveries with suppressed results, failed empty runs and repeated findings,
OpenVEX deliveries with unresolved declarations, conflicting claims and stale inherited timestamps,
SBOM deliveries with explicit direct lists, absent leaf graph rows and colliding component references,
combined supplier handoffs with open findings, missing inventory and a substituted original source,
input-pinned scan comparisons with new hits, lost evidence, and changed prompts,
combined accessibility evidence with recorded passes, manual failures and missing notes,
SCRT intake with positive-summary failures, untested results and legitimate multiple issues,
SCRT retest reconciliation with explicitly paired recorded retests, an omitted defect mapping
and a newly failing control,
OpenACR declarations with supports labels, disabled chapters and conflicting duplicate claims,
explicit claim/test associations with mixed issues and unmapped failures,
hypothetical evaluation designs (found, bounded-search failure, and benchmark withholding),
and a long-identifier/HTML-escaping stress case. At widths of 1280 and
320 CSS pixels, the checks exercise:

- Document language, title, main landmark, one primary heading, and no page-level horizontal overflow.
- Case-mix report identity and the named overall/fixed-rate and condition-result sections.
- Sample-support and interim-access headings, exact navigation targets, visible outcome distinctions,
  and the fixed synthetic sample/duration denominators. Every section link is exercised with Enter.
- Captions, column headers, row headers, and named focusable scroll groups.
- Real Tab traversal to every table group, arrow-key scrolling of overflowing tables, and leaving
  a group with Tab. Merely calling `focus()` is not the only keyboard reachability check.
- Native disclosure opening with Enter; policy section links must move both location and focus.
- Visible focus outlines, including a forced-colors rendering check.
- Four deliberately broken controls: removed keyboard focus, accessible name, row-header scope,
  and forced page-wide overflow. Each must be detected or the suite fails.

There is no screenshot pixel-baseline gate. The keyboard/layout suite is separate from the
automated accessibility rules described below.
The 320-pixel test is a narrow-layout check, not a claim to have manually tested 400% browser zoom.
Checking a CSS outline does not establish adequate contrast in every browser or operating system.
The four negative controls cover those four mechanisms, not every possible accessibility defect.

Local validation on November 22, 2026 observed one initial ArrowRight failure on an unchanged
policy report. A fresh run passed the unchanged assertions across the then-current seventeen reports; the
cause of the first failure is not established. Failure diagnostics now include focus, scroll
dimensions, and element bounds. There is no automatic whole-test retry or suppression: a future
recurrence must be investigated, not treated as a pass. This remains a browser-test limitation.

## Independent automated accessibility rules

From the same trusted checkout and generated **synthetic** fixtures:

```bash
node --test harness/browser-tests/check-axe.test.cjs
node harness/browser-tests/check-axe.cjs /tmp/aau-report-fixtures /tmp/aau-report-axe-results
```

The second argument must name a **new** output directory. This is a developer/CI test runner,
not an importer or sandbox for agency documents, arbitrary websites, or untrusted received evidence.
It shares the exact report inventory with the keyboard suite. Each report is tested at 1280 and
320 CSS pixels, as rendered and with all disclosures expanded when disclosures exist. This avoids
treating hidden content as checked. Expanding disclosures through the test driver is not itself
evidence of native keyboard operability; that is exercised by the separate keyboard suite.

The runner uses **axe-core 4.14.1**, pinned by exact version and npm package integrity, with its
default enabled rules, full-document context, and all four result arrays. No rules or severity
levels are excluded to obtain a green result. Asset preloading is disabled because these reports
are self-contained. Other resources and frames are not part of this profile. The engine executes
through the browser driver; report-authored scripts are blocked by Content Security Policy.
Only in-memory synthetic HTML is served at a fixed intercepted test address. Browser offline mode,
request denial, blocked service workers, and denied WebSockets add independent restrictions.
Two controls confirm document scripts and a fetch attempt are blocked. These measures are not
OS-enforced isolation, a general hostile-code sandbox, or an assertion about other processes.

The gate treats **both `violations` and `incomplete` results as requiring review**. An unknown
automated result cannot silently become a pass. `passes` and `inapplicable` remain separate;
counts are rule results/node occurrences, not unique people, WCAG coverage percentages, or
independent tests. A rule can have results in different categories. Missing result arrays,
unexpected engine/version, empty results, duplicate IDs within a category, and invalid node
coverage fail the result contract. No automatic waiver or incomplete-result baseline exists.

Five deliberately broken controls must be detected: absent document language, unnamed button,
unnamed link, low-contrast text, and an unnamed button revealed inside a disclosure. A clean
constructed control must also have no automated findings. Unit tests independently show that
incomplete results, missing categories, and malformed records cannot satisfy the gate.

Exit `0` means no violations or incomplete results were reported in this **bounded automated run**,
not accessibility conformance. Exit `1` retains the completed run with findings. Exit `2` means
invalid invocation, runner/engine error, unsupported fixture, or a failed control; a partial
output directory is not a completed run. Existing output is never overwritten. CI runs the same
commands after the keyboard checks; it does not suppress an error or retry the whole test to pass.

The output preserves one native axe JSON result per viewport/state and each control, plus
`summary.json` and `manifest.json`. The summary records the complete tested census, per-category
counts and finding rule IDs, report-byte hashes, runner/inventory/lock/engine hashes, engine and
browser versions, and control outcomes. The manifest hashes those saved files. These are local
execution records, not signatures or independent attestations; browser metadata/timestamps can
vary across runs. Full native results support investigation of affected selectors and checks.
Native result files are not automatically uploaded. They can contain HTML snippets and selectors;
the runner does not verify data classification or sanitize content, so use only trusted synthetic
fixtures. CI's runner-local files are temporary; its summary and failure logs name
the affected cases and rule IDs. Retain and review results under your own evidence-handling policy.

Local validation on November 30, 2026: axe-core 4.14.1, Playwright 1.62.1, and Chromium
151.0.7922.34 completed **106 viewport/state cases across 43 report fixtures**, with zero
violations and zero incomplete results. All five negative controls and both defense controls
were observed. This is maintainer-run synthetic evidence on one browser/platform combination,
not independent accessibility evaluation or evidence about a deployed government service.

December 11 SARIF follow-up: the same pinned tool versions completed **166 viewport/state cases
across 61 reports**, with zero violations and zero incomplete results, all five negative controls,
and both defense controls observed. The separate keyboard run recorded **274 scroll checks** and
detected all four deliberately broken controls. The new SARIF report cases cover suppressed
findings, a failed empty run, and repeated findings. These checks assess the report presentation,
not the security evidence supplied to the report or accessibility conformance.

December 11 OpenVEX follow-up: the expanded inventory completed **178 viewport/state cases
across 64 reports** with zero violations/incomplete results, all five negative controls and both
defense controls observed. The keyboard suite recorded **292 scroll checks** and detected all
four deliberate defects. The three new reports cover unresolved declarations, contradictory
statuses and stale inherited timestamps; desktop/mobile screenshots and statement-table views
were also inspected locally. Native-to-receiver interoperability separately met **14/14 case
expectations**, alongside the pinned validator's **21/21 exporter/control expectations**. These
are maintainer-run synthetic checks, not authenticated supplier evidence, verified fixes,
independent accessibility evaluation, or government adoption.

December 12 SBOM follow-up: **190 viewport/state cases across 67 reports** completed with no
violations or incomplete results, all five negative controls and both defense controls observed.
The keyboard suite recorded **316 scroll checks** and detected all four deliberate defects.
The three added reports cover explicit direct dependency lists, a missing leaf graph row and
colliding component references. Desktop/narrow screenshots and inventory-table views were inspected
locally; the narrow tables retain their own horizontal scroll area. All twelve synthetic SBOM demo
packets replayed against the tested implementation, and all eleven axe result-contract tests passed.
These are report-presentation observations, not verification of supplier inventories, signatures,
software identity, minimum-elements conformance or accessibility conformance.

December 12 supplier-handoff follow-up: **196 viewport/state cases across 70 reports** completed
with no violations or incomplete results; all five negative and two defense controls remained
effective. The keyboard suite recorded **322 scroll checks** and detected all four deliberate
defects. Added reports distinguish complete delivery with open findings, missing inventory and
a correctly replayed but source-substituted packet. These checks assess report presentation,
not supplier authenticity, security, inventory completeness or acquisition acceptance.

## Manual evaluation still required

December 1 SCRT follow-up: **124 viewport/state cases across 49 reports** completed with no
violations/incomplete results, all five negative controls and both defense controls detected.
The keyboard run recorded **238 scroll checks** with all four negative controls detected.
These observations include the new SCRT intake reports; they do not validate their supplied
human-test outcomes or establish accessibility conformance.

December 1 follow-up: the expanded inventory completed **112 viewport/state cases across 46
reports**, with zero violations/incomplete results, five detected negative controls and both
defense controls. The separate keyboard run recorded **229 scroll checks** and detected all
four negative controls. This includes three combined accessibility-evidence review variants;
the reports' own automated checks do not validate the manual claims inside those reports.

Before claiming accessibility, qualified reviewers should test the real supported browser/OS and
assistive-technology combinations: screen-reader table navigation and announcements; reading order;
keyboard-only task completion; zoom/text resizing and text spacing; contrast/forced colors; print
output; disclosure discoverability; understandable labels and error recovery. Include users with
disabilities in authorized usability studies. Record barriers and unresolved findings, not just passes.

This change centralizes table behavior for the policy/diagnostic/budget, matrix, reference, coverage,
and Inspect-diagnostic reports. Other repository pages and report families are **not** covered by this
suite. Table groups are named groups rather than dozens of additional navigation landmarks; native
table/caption/header semantics remain intact. Source JSON and policy outcomes are not changed by styling.

## Optional native SCRT serialization check

The [SCRT fixture guide](../tests/fixtures/scrt/README.md) explains a separate compatibility probe
using exact-hash upstream sources and fixed synthetic form state. It checks actual exported
JSON for mixed outcomes, all-reported-pass records, and a legitimate added issue; it performs
no accessibility testing. Its upstream browser runtime is not an AAU runtime dependency or a
deployment recommendation. CI runs the five source-capture rejection/identity unit checks and
Python tests against retained native exports; running the upstream application is optional.

## Optional native OpenVEX receiving check

After the separate [pinned native-validator preparation](../compatibility/openvex/README.md),
the receiving probe sends actual public/synthetic AAU exports through the native validator and
then through the source-retaining OpenVEX receiver:

```bash
PYTHONPATH=harness/src python harness/tools/check_openvex_receiver.py \
  --validator /tmp/aau-openvex-tools/openvex-check \
  --out /tmp/aau-openvex-receiver-check
```

Use a new output directory. The probe first retains the existing 21-case native exporter check,
then records 14 receiver cases with full source/plan/report/HTML packets and native findings.
The receiving subject list, author expectation and fixed as-of time are explicit constructed
test controls, not inferred from a delivered document and not real acquisition requirements.
Ten declarations have no receiving diagnostic tripwires; a wrong expected version, stale
assertion, wrong declared author and conflicting claims each remain native-valid but require
receiving review. The report retains every native error/warning and verifies each receiver packet.

One intentional control is a structurally accepted `fixed` claim derived from a failed-fixture
document. Both tools can accept that declaration's shape; **neither establishes remediation**.
Security, remediation and claim validation must remain `not_assessed` in every receiver result.
This is maintainer-run interoperability, not independent reproduction, authenticated publisher
identity, verified vulnerability status, government adoption, or deployment approval. It does
not suppress scanner findings, fetch links, run models, or publish the locally generated evidence.

Report HTML and manifest bytes do change. Verify older packets with the matching earlier trusted
harness. Do not modify approved or historical evidence in place to make a newer verifier accept it.
The repository's fixed public synthetic examples are regenerated together with their manifests and ZIPs.

## Primary-source rationale

Research checked November 19, 2026:

- [W3C reflow guidance](https://www.w3.org/WAI/WCAG22/Understanding/reflow.html) distinguishes page
  reflow from data that needs a two-dimensional layout. We keep wide tables in their own scroll area.
- [W3C table guidance](https://www.w3.org/WAI/tutorials/tables/two-headers/) describes explicit row
  and column headers and captions. Our shared renderer preserves those relationships.
- [W3C focus guidance](https://www.w3.org/WAI/WCAG22/Understanding/focus-visible.html) explains why
  keyboard users need a visible focus indicator.
- [MDN overflow guidance](https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/Properties/overflow)
  explains that explicit focusability and a named role help keyboard and screen-reader users navigate
  scrolling containers. Browser defaults alone are not our cross-browser contract.
- [GSA's Section 508 testing playbook](https://www.section508.gov/manage/playbooks/technology-accessibility-playbook/10/)
  says automated checks provide partial coverage and systematic manual testing remains necessary.
- [Playwright keyboard API](https://playwright.dev/docs/api/class-keyboard) and
  [browser installation guidance](https://playwright.dev/docs/browsers) document the test mechanism.

These sources motivate engineering and evaluation choices; they do not certify this repository.

November 30 automated-rule follow-up: [Section508.gov's testing overview](https://www.section508.gov/test/testing-overview/)
emphasizes automated-tool limitations, ruleset review, and manual testing for uncovered requirements.
[Deque's API documentation](https://www.deque.com/axe/core-documentation/api-documentation/) distinguishes
passes, violations, incomplete and inapplicable results, and explains that hidden regions must be
made visible before analysis. Our engineering inference is to preserve each category and test the
expanded report state, alongside—not instead of—keyboard, manual and assistive-technology evaluation.
