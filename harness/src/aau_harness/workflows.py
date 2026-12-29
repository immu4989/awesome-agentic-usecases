"""Find selected evidence-review workflows and build explicit, fixed synthetic walkthroughs offline."""

import argparse
from copy import deepcopy
import json
from pathlib import Path
import re
import sys


BOUNDARY = ('Selected learning paths, not an exhaustive tool catalog, an AI recommendation, agency endorsement, '
            'compliance assessment, procurement decision, or deployment approval. Search is deterministic word '
            'matching, not mission understanding. Demos create fixed synthetic examples only; native failures '
            'and unknowns remain in their own reports. No user evidence is read, no model or network is called, '
            'and no software is installed or uploaded. Native verification commands and independently reviewed '
            'control pins are still required for real evidence. Demo pins are not approvals. Human reviewers '
            'retain scope, disclosure, legal, accessibility, security and operational decisions.')


def _entry(identity, question, tags, inputs, controls, command, outputs, limits, anchor, *, runnable=True):
    return {'id': identity, 'question': question, 'tags': tags.split(), 'real_evidence_inputs': inputs,
            'receiving_controls': controls, 'native_demo_command': command,
            'what_to_inspect': outputs, 'human_review_still_required': limits,
            'documentation': anchor, 'installed_demo_available': runnable}


ENTRIES = (
    _entry('installation', 'Does this installed harness preserve the expected offline behaviors?', 'install offline environment self-check',
           'No user evidence; the current trusted installed package and fixed synthetic fixtures.',
           'Independently reviewed runtime/source identity; installation permission stays with the owner.',
           ['aau', 'self-check', 'run'], 'Read checks.json and runtime.json; expected rejections must remain rejections.',
           'Nine smoke checks do not establish complete correctness, a trusted interpreter, or deployment suitability.',
           'harness/README.md#check-an-installation-without-a-checkout'),
    _entry('supplier-evidence', 'Are the requested review packets present and bound to the intended evidence?', 'supplier procurement intake provenance evidence missing',
           'A receiving-team request and complete delivered review packets.',
           'Approve and retain the request-byte pin, nested plan pins, and cross-packet bindings independently.',
           ['aau', 'evidence-index', 'demo'], 'Compare complete-but-failed-policy, missing coverage, substituted bytes and changed controls.',
           'Verified delivery is not acceptance; review scoring validity, source authenticity, mission scope and supplier claims.',
           'harness/README.md#hand-off-separate-reviews-with-a-receiver-pinned-evidence-index'),
    _entry('service-handoff', 'Did both effort comparisons use the same baseline, and was follow-up evidence delivered?',
           'service journey applicant burden baseline comparison retention missing referral follow-up handoff',
           'Two applicant-effort reviews, a separate referral review and a receiver-controlled request.',
           'Retain the request pin and the three plan pins. Require an explicit baseline binding.',
           ['aau', 'evidence-index', 'service-demo'], 'Contrast matched delivery, a missing follow-up and two valid but different baselines.',
           'Verified delivery is not public benefit. No identity link between applicants and referrals is inferred.',
           'harness/README.md#keep-applicant-effort-comparisons-and-follow-up-evidence-separate'),
    _entry('supplier-security', 'Did the supplier deliver the exact requested scan, vulnerability-claim and inventory reviews?', 'supplier security sarif openvex sbom handoff procurement source',
           'Separate SARIF, OpenVEX and SBOM review packets plus a receiving-team evidence-index request.',
           'Independently retain the request pin and every nested plan/source pin; no common product or build is inferred.',
           ['aau', 'evidence-index', 'supplier-demo'], 'Compare delivery with unresolved findings, missing inventory and a valid substituted source.',
           'Verified delivery is not acceptance: each native diagnostic and all unassessed decisions remain separate.',
           'harness/README.md#receive-supplier-security-evidence-without-averaging-away-open-findings'),
    _entry('grader-reliability', 'Did the grader use the intended reference labels and validation partition?', 'grader judge grading reference labels reliability provenance',
           'Reference-panel records, grader plan, reference labels and recorded judgments.',
           'Pin the receiver request and both reference/plan bindings; retain independent reference review.',
           ['aau', 'grader-pack', 'demo'], 'Read false passes, unresolved references, missing provenance and substituted-label examples.',
           'Matching labels does not make them true; qualifications, independence, protected holdouts and rubric validity need review.',
           'harness/README.md#hand-off-a-grader-audit-with-its-reference-label-provenance'),
    _entry('system-change', 'Did a changed system improve the same cases while introducing new failures?', 'compare paired systems regression changes performance',
           'Baseline/candidate evaluations and a paired comparison plan.',
           'Independently retain the plan and baseline pins; justify pairing, scopes and inference assumptions.',
           ['aau', 'paired-review', 'demo'], 'Inspect the net-gain-with-regression and fixed-benchmark examples; do not use only net scores.',
           'Recorded differences are not causality, genuine pairing, practical importance, or release approval.',
           'harness/README.md#compare-paired-systems-without-hiding-new-failures'),
    _entry('missing-coverage', 'Which declared conditions still lack evaluation evidence?', 'coverage conditions missing cohorts scope cases',
           'A declared condition grid, case inventory and evaluation rows.',
           'Review condition dimensions, floors, exclusions and the exact coverage-plan pin.',
           ['aau', 'coverage-review', 'demo'], 'Inspect coverage gaps and uncertainty even when all supplied scores pass.',
           'Declared coverage does not prove representative sampling, semantic diversity or mission completeness.',
           'harness/README.md#find-untested-conditions-before-trusting-averages'),
    _entry('lifecycle-costs', 'What costs lie outside the model call, and which totals remain unknown?', 'cost costs budget money procurement workload lifecycle',
           'A cost-scope plan, rate assumptions and workload scenarios.',
           'Review scope, quantities, rates and independently retained plan controls before interpretation.',
           ['aau', 'lifecycle-cost-demo'], 'Compare complete arithmetic with unknown rates and changed workload assumptions.',
           'Exact arithmetic is not a credible price, complete scope, affordability, effectiveness or demonstrated savings.',
           'harness/README.md#review-lifecycle-costs-without-turning-unknowns-into-zero'),
    _entry('rating-sheets', 'How can reviewers record judgments without writing JSON?', 'panel reference labels offline forms worksheet human ratings missing votes abstention dispute',
           'A reviewed reference plan, plain-text rubric and one plain-text evidence file per item.',
           'Protect the plan pin separately. Verify the prepared folder and distribute only one assigned sheet per reviewer.',
           ['aau', 'rating-sheet', 'demo'], 'Compare the downloaded response with a missing vote, an abstention and a disputed reference in the synthetic panel.',
           'Forms contain all supplied evidence. Verify identity, permissions, blinding and independence separately; retain the collection receipt pin.',
           'harness/README.md#collect-reference-ratings-with-offline-worksheets'),
    _entry('service-burden', 'Did faster service shift work to applicants?', 'applicant burden effort paperwork waiting abandonment channel changes outlays',
           'A fixed case list and horizon, two journey ledgers and a plan pin covering both.',
           'Retain the plan hash independently. Check the shared starting point, activity definitions and missing records.',
           ['aau', 'burden-review', 'demo'], 'Contrast faster completions with more work, dropout and unknown effort.',
           'Describes supplied journeys, not measured savings, service quality or population burden.',
           'harness/README.md#compare-applicant-effort-without-dropping-unfinished-journeys'),
    _entry('referral-closure', 'What happened after each expected referral to a person?', 'human review follow-up referral closure routing escalation handoff service completion waiting deadlines',
           'The routing plan, full evaluation, event ledger and a referral plan with the expected times and deadlines.',
           'Independently retain the plan hash. Check the three source pins, selected threshold, referral census and observation cutoff.',
           ['aau', 'referral-review', 'demo'], 'Compare a decision with no service completion, a missing referral and a correction after an original failure.',
           'Event records do not authenticate a human decision or establish service quality, harm reversal or public benefit.',
           'harness/README.md#follow-human-referrals-through-service-completion'),
    _entry('study-design', 'Can a proposed fixed-horizon study meet its specified targets?', 'study design sample sampling uncertainty evidence planning',
           'Prospective candidate family, scopes, assumed failure rates and error/power targets.',
           'Independently review and pin the proposed design before collecting evaluation results.',
           ['aau', 'evaluation-design', 'demo'], 'Inspect a found design, bounded-search failure and withheld benchmark inference.',
           'Assumptions, IID sampling, subgroup feasibility, actual executions and study permissions are not established.',
           'harness/README.md#plan-a-fixed-horizon-evaluation-before-spending-on-runs'),
    _entry('sarif-evidence', 'Does a SARIF delivery preserve failed executions and suppressed findings?', 'security sarif static analysis suppression findings execution',
           'Original SARIF 2.1.0 bytes and a receiving-team run, identity, invocation and descriptor plan.',
           'Independently retain the receiving-plan pin; review scope and required execution evidence.',
           ['aau', 'sarif-review', 'demo'], 'Compare empty recorded success with failed empty runs, suppressed failures and unavailable results.',
           'Declared metadata is not authenticated execution, verified vulnerabilities, complete coverage or security approval.',
           'harness/README.md#review-sarif-deliveries-without-hiding-suppressed-or-unavailable-evidence'),
    _entry('openvex-evidence', 'Do vulnerability assertions cover the exact products requested without hiding uncertainty?', 'security openvex vulnerability assertions product freshness',
           'Original standalone OpenVEX bytes and independently selected exact subjects, dates and declared-identity controls.',
           'Retain the receiving-plan pin independently; choose the as-of time and maximum assertion age.',
           ['aau', 'openvex-review', 'demo'], 'Contrast complete declarations with wrong versions, stale dates, contradictory claims and duplicates.',
           'A complete fixed declaration is not verified remediation, authenticated supplier evidence or permission to suppress an alert.',
           'harness/README.md#review-openvex-assertions-without-treating-them-as-verified-fixes'),
    _entry('sbom-evidence', 'Does a software inventory cover the requested product, lifecycle and dependency declarations?', 'sbom inventory software supply chain dependencies scope cyclonedx',
           'Original CycloneDX 1.7 JSON and independently selected root identity, lifecycle, age and minimum component controls.',
           'Retain the receiving-plan pin independently; decide which exact product and lifecycle evidence is needed.',
           ['aau', 'sbom-review', 'demo'], 'Contrast explicit direct-dependency lists with missing graph entries, incomplete lists and ambiguous identities.',
           'Complete declarations do not prove complete inventory, authentic software identity, secure dependencies or standards conformance.',
           'harness/README.md#review-sbom-scope-without-turning-missing-dependencies-into-empty-lists'),
    _entry('signed-artifact', 'Does a signed delivery bind the exact requested artifact and build declarations?', 'signature artifact provenance supply chain cosign slsa receiving',
           'Artifact bytes, a Sigstore v0.3 DSSE bundle, a local public key, an independent plan and an explicitly prepared pinned Cosign binary.',
           'Retain the plan pin independently, including expected artifact/key hashes, builder ID, build type and exact external parameters.',
           None, 'After explicit optional tool preparation, run aau artifact-review demo --cosign PREPARED_BINARY --out NEW_DIRECTORY; compare valid signatures with changed bytes, keys and signed build controls.',
           'Signature verification under a supplied key does not authenticate its owner or establish provenance truth, SLSA level, software security or approval.',
           'harness/README.md#verify-signed-artifact-deliveries-against-independent-controls', runnable=False),
    _entry('exit-rehearsal', 'Can exported workflow state be restored and resumed without losing work or duplicating effects?', 'exit portability continuity recovery restore export migration sqlite jsonl',
           'An approved bounded scenario and independently pinned rehearsal plan; the trusted installed first-party workers.',
           'Retain the plan and scenario-byte pins independently; select the logical case clock and measured recovery-time limit explicitly.',
           None, 'Explicitly run aau exit-rehearsal demo --out NEW_DIRECTORY; inspect persisted state, resumed effects, replay behavior and actual stage timings.',
           'A local reference-backend rehearsal is not a vendor migration, production recovery exercise, authenticated execution or approval.',
           'harness/README.md#rehearse-export-restore-and-workflow-continuation', runnable=False),
    _entry('scan-evidence', 'Does a recorded security scan cover the requested attempts and reconcile its counts?', 'security scan garak coverage unknown evidence',
           'A bounded native garak JSONL log and receiving-team census/threshold plan.',
           'Approve and independently retain the exact scan-plan pin; do not infer it from the delivery.',
           ['aau', 'garak-review', 'demo'], 'Inspect complete-with-hit, incomplete and changed-summary recordings.',
           'A reconciled log can contain hits; neither recorded passes nor matching metadata establish security.',
           'harness/README.md#review-garak-security-scan-evidence-without-running-a-scanner'),
    _entry('scan-change', 'Did scan outcomes change, or did test inputs and coverage change?', 'security scan compare garak regression remediation change inputs',
           'One scan plan, exact baseline log, candidate log and approved per-attempt input-value hashes.',
           'Independently pin the comparison request, baseline and expected inputs; preserve the unchanged native plan.',
           ['aau', 'garak-compare', 'demo'], 'Read new-hit, lost-evidence, changed-input and unknown-score examples beside observed no-hits.',
           'Fewer recorded hits are not a verified fix; authentic execution, effective inputs and valid detection remain unresolved.',
           'harness/README.md#compare-security-scans-without-mistaking-lost-evidence-for-a-fix'),
    _entry('share-diagnostic', 'Can a maintainer reproduce a scan-review failure without copying original payloads?', 'share privacy payloads minimized diagnostic scan garak',
           'Private original scan plan/log, kept under the owner’s control.',
           'Independently pin the original plan and keep originals private for owner-side transformation checks.',
           ['aau', 'garak-reproducer', 'demo'], 'Compare minimized diagnostics and their retained missingness/outcomes; inspect every exported file.',
           'Minimization is not anonymization or sharing approval; counts and equality patterns may remain sensitive.',
           'harness/README.md#reproduce-a-scan-review-failure-without-copying-original-payloads'),
    _entry('byo-review', 'Did a higher agent score hide a newly failing case?',
           'native receipts byo regression comparison paired losses score gain adapter error',
           'A receiving request, the original suite, and native baseline and candidate receipts in that order.',
           'Use independent file-byte hashes for all four sources and inspect both sides for unavailable responses.',
           ['aau', 'byo-review', 'demo'], 'Compare the complete example with an aggregate gain hiding a paired loss.',
           'Meeting the selected limits is not a perfect score, verified runtime comparability or deployment approval.',
           'docs/BYO_REVIEW.md'),
    _entry('checked-import', 'Will the audit use exactly the recording that passed preflight?',
           'import normalization preflight recording json csv original evidence replay',
           'An independent observation plan and recording, or the whole source-retaining CSV preflight directory.',
           'Require the original format and independent plan plus recording or mapping and source pins.',
           ['aau', 'checked-import', 'demo'], 'Compare retained zeros with omitted inputs that cannot produce a handoff.',
           'The original bytes and normalized scores recompute; this does not validate performance or authority.',
           'docs/CHECKED_IMPORT.md'),
    _entry('csv-preflight', 'Is the scored CSV missing attempts even if its declared rows look complete?',
           'csv spreadsheet export mapping import observations recording preflight gaps',
           'An independently prepared recording plan, an explicit CSV column mapping and original UTF-8 CSV bytes.',
           'Keep the three expected hashes separate. Check column meanings, scoring context and planned attempts.',
           ['aau', 'csv-preflight', 'demo'], 'Compare a recorded zero with missing attempts and blank metric cells.',
           'No guessed columns or repaired rows. A matching declaration cannot establish authentic scores or context.',
           'docs/CSV_PREFLIGHT.md'),
    _entry('recording-preflight', 'Did the first export include every planned case, repeat and required metric?',
           'recording observations import scores context missing attempts census',
           'An expected case and scoring plan, and a saved AAU observations JSON export.',
           'Retain the independently reviewed plan hash and a separate hash of the later recording.',
           ['aau', 'recording-preflight', 'demo'], 'Compare the reduced case census with a complete low-scoring run.',
           'Import readiness is not score validity. Do not shorten the plan or invent unobserved attempts.',
           'docs/RECORDING_PREFLIGHT.md'),
    _entry('pilot-window', 'Was the task actually recorded as fulfilled at the follow-up deadline?',
           'pilot window completion service delivery closure reopened follow-up cutoff',
           'Original assignments, each start time, a common follow-up and a normalized service event export.',
           'Keep independent pins for the assignment plan, window and records. Confirm full channel coverage.',
           ['aau', 'pilot-window', 'demo'], 'Compare early and late reopenings and inspect the resulting arms.',
           'An administrative status is not a service outcome. Timing and completeness remain supplied claims.',
           'docs/PILOT_WINDOW.md'),
    _entry('pilot-flow', 'Could missing outcomes reverse an apparent pilot improvement?',
           'assignment attrition uptake crossover missing follow-up pilot bounds',
           'An original two-arm assignment roster and later binary outcomes at one shared follow-up.',
           'Retain the pre-outcome plan digest separately from the later ledger digest. Check both at replay.',
           ['aau', 'pilot-flow', 'demo'], 'Compare observed rates with all-assigned bounds and service uptake.',
           'Neither the ledger nor its bounds establish randomization, causal benefit or approval.',
           'docs/PILOT_FLOW.md'),
    _entry('case-mix-support', 'Does the sample support an increase at fixed channel weights?',
           'uncertainty confidence interval sampling horizon cohort benchmark case mix',
           'A sampling design and the complete native case-mix packet.',
           'Freeze coverage, weights and sample sizes first; retain the later comparison request hash separately.',
           ['aau', 'case-mix-support', 'demo'], 'Compare equal point changes in small, large, fixed and unfinished studies.',
           'Conditional intervals cannot establish sampling validity, representativeness or causal benefit.',
           'harness/README.md#check-whether-the-sample-supports-a-fixed-mix-change'),
    _entry('case-mix', 'Did a change in case mix hide a decline in each service channel?', 'cohort reversal weighting standardization composition',
           'Two complete coverage packets with the same conditions, scoring sources and repeat design.',
           'Pin both inventories and evaluations plus the complete reference weights before comparing results.',
           ['aau', 'case-mix', 'demo'], 'Contrast raw and fixed rates and inspect every missing condition or regression.',
           'Descriptive, not a causal effect or representative service rate. Repeats do not increase the case count.',
           'harness/README.md#compare-changing-cohorts-with-a-fixed-case-mix'),
    _entry('outcome-monitor', 'How many decisions still have no usable outcome at each cutoff?', 'monitoring appeals delayed decisions omissions cohort outcomes recourse',
           'A closed census of decisions and a separate review ledger with occurrence and availability times.',
           'Pin the cohort plan and ledger separately. Fix cutoffs and follow-up horizons before interpreting results.',
           ['aau', 'outcome-monitor', 'demo'], 'See conditional whole-cohort ranges, delayed reviews, duplicate evidence and unlinked events.',
           'Recorded overturns are not authenticated errors. The reviewed fraction is not a population error estimate.',
           'harness/README.md#monitor-delayed-decisions-without-counting-missing-reviews-as-correct'),
    _entry('outcome-revision', 'Did a new review ledger change what was recorded earlier?', 'monitoring retrospective changes backfill provenance',
           'Two complete outcome-monitor packets for the same plan and a pinned comparison request.',
           'Pin the shared plan, both ledger roles and a scheduled comparison cutoff independently of the packets.',
           ['aau', 'outcome-revision', 'demo'], 'See changed evidence and offsetting decisions even when totals stay the same.',
           'Changes can be legitimate corrections. Supplied times do not establish historical availability.',
           'harness/README.md#compare-two-outcome-histories-without-erasing-earlier-warnings'),
    _entry('grader-exposure', 'Does grader agreement change when exposed or unknown cases disappear?', 'holdout exposure validation grader subgroup sensitivity',
           'A complete exposure review and grader audit for the exact same current plan.',
           'Independently pin the exposure plan and judgments. Freeze family rules before examining labels.',
           ['aau', 'grader-exposure', 'demo'], 'Compare all cases with known overlap, unknown exposure and no declared overlap, including empty groups.',
           'Removing false passes does not fix them. A retrospective subset is not an untouched holdout.',
           'harness/README.md#audit-grader-agreement-without-hiding-exposed-or-unknown-cases'),
    _entry('exposure-review', 'Do validation items repeat older examples or calibration families?', 'holdout split validation exposure leakage grader reuse',
           'Current and prior grader plans, an independently controlled history inventory and case-family declarations.',
           'Pin the exposure plan with the current and historical plan byte hashes. Preserve missing releases and unknown families.',
           ['aau', 'exposure-review', 'demo'], 'See exact copies, related variants, calibration relatives and incomplete history.',
           'No training data, labels or original traces are inspected. No holdout independence or absence of contamination is proven.',
           'harness/README.md#check-validation-exposure-before-interpreting-grader-results'),
    _entry('vendor-claims', 'Which required OpenACR vendor claims are missing, disabled or adverse?', 'openacr vendor claims accessibility procurement yaml',
           'Original OpenACR YAML, a separately pinned catalog and receiving census; approved optional PyYAML 6.0.4 installation.',
           'Independently retain the receiving-plan and catalog pins; justify required criterion/component slots.',
           None, 'After explicit optional setup, run aau openacr-review demo --out NEW_DIRECTORY; use reconciliation-demo for claim/test disagreements and gaps.',
           'Claims and remarks are not test evidence or conformance; source authenticity, applicability and human acceptance remain unresolved.',
           'harness/README.md#review-native-openacr-vendor-claims-without-assuming-conformance', runnable=False),
    _entry('scrt-evidence', 'What do existing SCRT test records leave unresolved?', 'scrt accessibility government manual records missing import',
           'An original SCRT JSON report and an independently reviewed test-condition/count intake plan.',
           'Retain the exact plan pin; review product, scope, conditions, expected issue counts and applicability permissions.',
           ['aau', 'scrt-review', 'demo'], 'Inspect positive-summary failures, not-tested results, missing tests and legitimate multiple issues.',
           'Reported outcomes and conformance labels are assertions, not authenticated testing, qualification or official conformance.',
           'harness/README.md#review-existing-scrt-reports-without-re-entering-test-results'),
    _entry('interim-access', 'While a defect is open, when is an alternative way to use the service missing?',
           'accessibility continuity availability accommodation requests alternative access interim workaround',
           'A required task and route plan, availability intervals, request census and recorded response times.',
           'Retain the reviewed plan and observations hashes separately. Document clock origin and required periods.',
           ['aau', 'interim-access', 'demo'], 'Compare 32 missing hours with a recorded outage and a covered handoff.',
           'Recorded coverage does not establish equivalent access, a legal deadline or a resolved defect.',
           'harness/README.md#check-interim-access-while-a-defect-is-open'),
    _entry('scrt-retest', 'Did every earlier accessibility defect get its own comparable retest?', 'scrt retest accessibility tracking defects regression',
           'Two complete SCRT review packets and a separate one-to-one mapping of original Criteria rows.',
           'Pin both native plans and both original exports in the independent retest plan. Retain its exact byte pin.',
           ['aau', 'scrt-retest', 'demo'], 'Find omitted defects, changed conditions, applicability changes, absent records and new failures.',
           'Reported passes do not authenticate a retest, prove a fix, establish conformance or authorize closure.',
           'harness/README.md#track-earlier-accessibility-defects-across-scrt-retests'),
    _entry('accessibility-evidence', 'What accessibility findings and manual-test evidence remain unresolved?', 'accessibility manual evidence keyboard missing disability',
           'Native axe-core 4.14.1 recordings, a manual result ledger and original supporting note files.',
           'Independently approve and pin the page-state/rule/manual-check plan and exact scan bytes.',
           ['aau', 'accessibility-review', 'demo'], 'Compare a clean scan with manual failure, missing tests, missing notes and unrequested violations.',
           'Matching bytes are not adequate test evidence, authenticated people, genuine page states or accessibility conformance.',
           'harness/README.md#review-automated-and-manual-accessibility-evidence-together'),
    _entry('accessibility', 'How are the offline reports checked for keyboard use and automated accessibility findings?', 'accessibility keyboard disability reports section508 browser',
           'Trusted generated synthetic fixtures, an approved checkout, Node, pinned test dependencies and Chromium.',
           'Review the test inventory, exact dependency lock and engine version; preserve incomplete results.',
           None, 'Follow the linked browser guide for keyboard/layout and axe-core checks, controls and native result files.',
           'These checks do not establish WCAG/Section 508 conformance; qualified manual and assistive-technology work remains.',
           'harness/browser-tests/README.md', runnable=False),
)


def find_workflows(query=''):
    if not isinstance(query, str) or len(query) > 200:
        raise ValueError('workflow_query_invalid')
    words = re.findall(r'[a-z0-9]+', query.lower())
    return [deepcopy(entry) for entry in ENTRIES
            if all(word in ' '.join([entry['id'], entry['question'], *entry['tags']]).lower() for word in words)]


def get_workflow(identity):
    for entry in ENTRIES:
        if entry['id'] == identity:
            return deepcopy(entry)
    raise ValueError('workflow_id_unknown')


def _run_demo(identity, directory):
    # A fixed first-party dispatcher; no import path, shell command, code, or URL comes from user data.
    if identity == 'installation':
        from .self_check import create_check
        return int(create_check(directory)['status'] != 'expected_behavior_observed')
    if identity == 'service-handoff':
        from .service_index_demo import create_demo
        create_demo(directory)
        return 0
    if identity == 'supplier-security':
        from .supplier_index_demo import create_demo
        create_demo(directory)
        return 0
    if identity == 'supplier-evidence':
        from .evidence_index_demo import create_demo
    elif identity == 'grader-reliability':
        from .grader_pack_demo import create_demo
    elif identity == 'system-change':
        from .paired_demo import create_demo
    elif identity == 'missing-coverage':
        from .coverage_demo import create_demo
    elif identity == 'lifecycle-costs':
        from .lifecycle_demo import create_demo
    elif identity == 'rating-sheets':
        from .rating_demo import create_demo
    elif identity == 'service-burden':
        from .burden_demo import create_demo
    elif identity == 'referral-closure':
        from .referral_demo import create_demo
    elif identity == 'study-design':
        from .eval_design_demo import create_demo
    elif identity == 'scan-evidence':
        from .garak_demo import create_demo
    elif identity == 'sarif-evidence':
        from .sarif_demo import create_demo
    elif identity == 'openvex-evidence':
        from .openvex_demo import create_demo
    elif identity == 'sbom-evidence':
        from .sbom_demo import create_demo
    elif identity == 'scan-change':
        from .garak_compare_demo import create_demo
    elif identity == 'share-diagnostic':
        from .garak_reproducer import create_demo
    elif identity == 'accessibility-evidence':
        from .accessibility_demo import create_demo
    elif identity == 'scrt-evidence':
        from .scrt_demo import create_demo
    elif identity == 'scrt-retest':
        from .scrt_retest_demo import create_demo
    elif identity == 'interim-access':
        from .interim_access_demo import create_demo
    elif identity == 'exposure-review':
        from .exposure_demo import create_demo
    elif identity == 'grader-exposure':
        from .grader_exposure_demo import create_demo
    elif identity == 'outcome-monitor':
        from .outcome_demo import create_demo
    elif identity == 'pilot-window':
        from .pilot_window_demo import create_demo
    elif identity == 'pilot-flow':
        from .pilot_flow_demo import create_demo
    elif identity == 'case-mix':
        from .case_mix_demo import create_demo
    elif identity == 'case-mix-support':
        from .case_mix_support_demo import create_demo
    elif identity == 'recording-preflight':
        from .recording_preflight import create_demo
    elif identity == 'csv-preflight':
        from .csv_preflight import create_demo
    elif identity == 'checked-import':
        from .checked_import import create_demo
    elif identity == 'byo-review':
        from .byo_review import create_demo
    elif identity == 'outcome-revision':
        from .outcome_revision_demo import create_demo
    else:
        raise ValueError('workflow_demo_not_available')
    create_demo(directory)
    return 0


def render_entry(entry):
    lines = [entry['id'] + ': ' + entry['question'], '', 'Inputs for real review: ' + entry['real_evidence_inputs'],
             'Receiving controls: ' + entry['receiving_controls'], '', 'Inspect: ' + entry['what_to_inspect'],
             'Human review: ' + entry['human_review_still_required'], '', 'Documentation: ' + entry['documentation']]
    if entry['installed_demo_available']:
        lines.extend(['', f'Try: aau workflows demo {entry["id"]} --out NEW_DIRECTORY',
                      'Native alternative: ' + ' '.join(entry['native_demo_command']) + ' --out NEW_DIRECTORY'])
    elif entry['id'] == 'vendor-claims':
        lines.extend(['', 'Optional-tooling guide: follow explicit setup in the documentation, then use the native command. '
                      'This finder does not install dependencies or create this optional walkthrough.'])
    else:
        lines.extend(['', 'Separate setup or explicit native execution required: follow the documentation; '
                      'nothing is installed or executed automatically.'])
    return '\n'.join(lines) + '\n\n' + BOUNDARY


def create_workspace(identity, directory):
    entry = get_workflow(identity)
    if not entry['installed_demo_available']:
        raise ValueError('workflow_requires_separately_prepared_checkout')
    if directory.exists() or directory.is_symlink():
        raise ValueError('workflow_output_already_exists')
    directory.mkdir(parents=True, exist_ok=False)
    code = _run_demo(identity, directory / 'example')
    from . import workflow_handbook
    local_guide = workflow_handbook.export(identity, directory) if workflow_handbook.available(identity) else None
    receipt = {'format': 'aau-learning-workspace/1.0', 'workflow': entry,
               'creation_exit_code': code, 'evidence_acceptance': 'not_assessed',
               'native_evidence_directory': 'example', 'boundary': BOUNDARY}
    (directory / 'workflow.json').write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    (directory / 'README.md').write_text('# Start here\n\n' + render_entry(entry)
        + '\n\nOpen the native guide inside `example/` and run its verification commands.\n'
        'This outer folder is learning material, not an evidence pack or verified deployment.\n'
        'Demo creation can succeed while its examples deliberately retain failures and unknowns.\n'
        'Installation checks propagate their observed failure exit; inspect the native receipt.\n'
        'Do not edit approved evidence or reuse demonstration pins as real receiving controls.\n'
        + ('\n[Build-matched offline handbook](' + local_guide + ')\n' if local_guide else
           '\n[Full workflow documentation](https://github.com/immu4989/awesome-agentic-usecases/blob/main/'
           + entry['documentation'] + ')\n'), encoding='utf-8')
    return code


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau workflows', description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    listing = commands.add_parser('list')
    finding = commands.add_parser('find')
    finding.add_argument('query', nargs='+')
    show = commands.add_parser('show')
    show.add_argument('identity')
    for command in (listing, finding, show):
        command.add_argument('--json', action='store_true')
    demo = commands.add_parser('demo')
    demo.add_argument('identity')
    demo.add_argument('--out', type=Path, required=True)
    workbook = commands.add_parser('workbook', help='build a local course with 18 synthetic replay exercises')
    workbook.add_argument('--profile', choices=('evaluator-start',), required=True)
    workbook.add_argument('--out', type=Path, required=True)
    verify = commands.add_parser('verify-workbook', help='regenerate and compare the full evaluator workbook')
    verify.add_argument('directory', type=Path)
    download = commands.add_parser('verify-workbook-archive', help='compare a fixed workbook ZIP before extraction')
    download.add_argument('archive', type=Path)
    download.add_argument('--json', action='store_true', help='emit an aggregate, path-free receipt on a match')
    args = parser.parse_args(argv)
    try:
        if args.command == 'verify-workbook-archive':
            from .workbook_archive import verify_archive
            receipt = verify_archive(args.archive)
            if args.json:
                print(json.dumps(receipt, indent=2, sort_keys=True))
            else:
                print(f"Archive matches: {receipt['examples']} synthetic examples, "
                      f"{receipt['native_exit_counts']['1']} with review flags. "
                      "No extraction. Not evidence approval or publisher authentication.")
            return 0
        if args.command in ('workbook', 'verify-workbook'):
            from .evaluator_workbook import create_workbook, verify_workbook
            if args.command == 'workbook':
                create_workbook(args.out, profile=args.profile)
                print('Created a synthetic evaluator workbook. Open index.html locally. No evidence approved.')
            else:
                verify_workbook(args.directory)
                print('Workbook matches: 18 synthetic examples, 15 with review flags. Not evidence approval.')
            return 0
        if args.command == 'demo':
            code = create_workspace(args.identity, args.out)
            print('Learning workspace created; inspect native outcomes. No evidence acceptance or deployment approval.')
            return code
        if args.command == 'show':
            entry = get_workflow(args.identity)
            print(json.dumps({'format': 'aau-workflow-guide/1.0', 'workflow': entry, 'boundary': BOUNDARY}, indent=2)
                  if args.json else render_entry(entry))
        else:
            entries = find_workflows(' '.join(args.query) if args.command == 'find' else '')
            if args.json:
                print(json.dumps({'format': 'aau-workflow-guide/1.0', 'count': len(entries), 'workflows': entries, 'boundary': BOUNDARY}, indent=2))
            else:
                print('\n'.join(e['id'] + ': ' + e['question'] for e in entries) if entries else 'No selected workflow matched. Try aau workflows list.')
                print('\nUse aau workflows show ID for inputs, controls, limits and walkthrough commands.\n' + BOUNDARY)
        return 0
    except (ValueError, OSError, TypeError, KeyError, OverflowError, RecursionError):
        if args.command == 'verify-workbook-archive':
            print('error: workbook_archive_not_verified; do not extract the ZIP. Check the download '
                  'and use the trusted source revision for this workbook. No receipt issued.', file=sys.stderr)
            return 2
        if args.command == 'verify-workbook':
            print('error: workbook_directory_not_verified; do not use the extracted workbook. '
                  'Check the trusted source revision and reverify the original ZIP before extracting '
                  'a new copy with empty folders preserved.', file=sys.stderr)
            return 2
        print('error: workflow_request_or_demo_rejected; use a known ID and a new output directory. No result approved.', file=sys.stderr)
        return 2
