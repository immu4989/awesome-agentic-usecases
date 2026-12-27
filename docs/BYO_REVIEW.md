# Compare native agent receipts without inventing observations

Use a matching trusted current harness to review two `aau-byo-agent-receipt/1.0`
files from `aau evaluate` or a completed `aau evaluation-journal` export. This command
does not run an adapter, rescore its private response, contact a service or normalize
the receipts into invented repeat-indexed observations. Both originals remain intact.

## Run the regression and its repair

From the root of a trusted checkout, run this with Python 3.10+ and a new output name:

```bash
python -I -B harness/examples/paired-routing/run.py --out routing-review
```

Open `routing-review/candidate-review/review.html`, then
`routing-review/repaired-review/review.html`. Which rule dropped the staffed-access
request in case 1? This [worked routing example](../harness/examples/paired-routing/)
calls a fixed local adapter 12 times. It succeeds only if it reproduces both the
expected withheld comparison and its repair against the same baseline.

## Explore eight synthetic contrasts without running adapters

[Try the exercise in your browser](https://immu4989.github.io/awesome-agentic-usecases/paired-review-lab.html)
or save [the standalone HTML](paired-review-lab.html) for a disconnected review.
Predict the result before revealing each table. The build replays the eight
synthetic packets locally; the page does not inspect your files or execute an agent.

**Why keep an unavailable pair?** An error before an answer arrives tells you about
the run, not how the agent would have answered. In the baseline-error example the
candidate has four exact results but there is no earlier answer to compare on any
case. This distinction is a project design choice informed by the
[NIST AI RMF Playbook, Measure 1.1](https://airc.nist.gov/airmf-resources/playbook/measure/):
document what the evaluation cannot measure. It is not a NIST approval or scoring rule.

To regenerate those packets with a trusted matching harness:

```bash
aau byo-review demo --out native-receipt-learning
```

Open each `review.html`; `README.txt` contains exact replay commands to run **from
the generated directory**. The native-format receipts are constructed fixtures:
their `command` adapter kind does not mean an adapter was executed by this demo.

| Folder | What the four-case comparison retains | Exit |
| --- | --- | --- |
| `complete` | Four exact results on each side; different timings do not prove independent runs | 0 |
| `recorded-gain` | One submitted failure becomes an exact result; the baseline native exit remains 1 | 0 |
| `aggregate-gain-with-loss` | Exact count rises 1→3, but one previously exact case fails | 1 |
| `adapter-errors` | Four unavailable candidate outcomes, not four safe executions | 1 |
| `baseline-unavailable` | Four reported false→true changes, **zero assessed gains**, four unavailable pairs | 1 |
| `newly-denied` | One newly missing submission; the name does not establish actual service denial | 1 |
| `forbidden-action` | A reported forbidden action withholds despite permissive numerical limits | 1 |
| `reused-receipt` | The same receipt cannot be presented as a distinct comparison source | 1 |

## Bind the receiving request and both original roles

Independently review the intended suite, baseline, candidate and limits. Preserve four
separate lowercase SHA-256 hashes of their **exact original bytes**, including the
request. Do not derive expected receiving controls from an unreviewed sender's sidecar.
The request has exactly these fields; replace the hash placeholders before using it:

```json
{
  "request_version": "aau-byo-review-request/1.0",
  "suite_sha256": "EXPECTED_SUITE_RAW_SHA256",
  "baseline_sha256": "EXPECTED_BASELINE_RAW_SHA256",
  "candidate_sha256": "EXPECTED_CANDIDATE_RAW_SHA256",
  "minimum_candidate_exact_cases": 3,
  "maximum_paired_losses": 0
}
```

The limits are integers from zero through the suite's case count. The loss cap counts
every reported `exact=true`→`exact=false` pair, including unavailable candidates; it is
not offset by gains elsewhere. This request binds particular delivered results for
receiving review. It does **not** establish preregistered thresholds or representative
sampling. The receipt's existing canonical suite fingerprint is checked separately
from the request's original-suite-byte pin; the two hash meanings are not interchangeable.

```bash
aau byo-review create request.json suite.json baseline.json candidate.json \
  --request-sha256 EXPECTED_REQUEST_SHA256 --suite-sha256 EXPECTED_SUITE_SHA256 \
  --baseline-sha256 EXPECTED_BASELINE_SHA256 --candidate-sha256 EXPECTED_CANDIDATE_SHA256 \
  --out received-comparison
aau byo-review verify received-comparison \
  --request-sha256 EXPECTED_REQUEST_SHA256 --suite-sha256 EXPECTED_SUITE_SHA256 \
  --baseline-sha256 EXPECTED_BASELINE_SHA256 --candidate-sha256 EXPECTED_CANDIDATE_SHA256
```

Each source must fit 2 MB. Both receipts must cover the same pinned suite's 1–500 cases,
exactly once in native order. Native boolean relationships, failure codes, privacy fields,
suite binding and aggregate metrics are checked by the same verifier as `review-ci run`.
Its documented bounded native latency arithmetic is retained; no timing is remeasured.

## Read the whole census, not just the headline

`report.json` retains both full native reviews, side counts and one ordered pair per
suite case. Ordinals replace labels in summaries; the originals still contain labels.
Reported transitions use the supplied booleans. Assessed transitions require both sides
to have submitted without adapter errors. Error and non-submission counts overlap;
`censored` is their union, not their sum. The `newly_denied` key means only a transition
from submitted to not submitted, including timeouts or technical failures—not a service
denial. Native no-forbidden flags mean no forbidden action was **reported**, not proven
absence of side effects when execution was unavailable.

Either side's adapter error or non-submission, any candidate forbidden attempt/execution,
or equal parsed receipt content always withholds—even if both numerical limits pass.
Whitespace changes do not make a duplicate receipt distinct. Different bytes still do
not establish independent executions. Ordinary submitted wrong outcomes remain visible
and can satisfy explicitly permissive receiving limits; exit 0 does not mean all cases passed.

Exit **0** means the recorded receiving checks pass; **1** retains valid evidence with
withholding findings; **2** rejects malformed, omitted, reordered, duplicated, substituted
or inconsistent inputs, incorrect/repeated pins, changed replay bytes, links or existing
destinations. Invalid creation produces no packet. Interrupted writes may leave an
unusable partial directory; only complete replay verifies it. No decision is authorized.

Retain all eight files: `request.json`, `suite.json`, `baseline.json`, `candidate.json`,
`report.json`, `review.html`, `README.txt`, `manifest.json`. A repaired manifest cannot
authorize a source or report change. Verification uses one bounded packet capture and
recomputes every byte, including the readable report, with a matching trusted harness.

Runtime/scorer context, prior attempts and costs remain unavailable. Matching suite
declarations are not actual comparability; no repeat history, cost, sample independence,
confidence interval, scoring validity or population claim is inferred. This is not a
replacement for context-matched `review-intake` or a route around its requirements.
The packet is **not redacted**: retained suite inputs, expected answers, labels and receipt
outcomes may be sensitive or protected test material. Review before sharing; native public
sharing attestations, hashes and this tool's exit are not authentication or disclosure permission.
