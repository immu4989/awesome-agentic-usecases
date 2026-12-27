# The score tripled. Who lost their route?

A person asks for staffed help because the web instructions do not meet their
access needs. A new routing rule sends them straight back to the website. The
overall score still rises from **1/4 to 3/4**.

Run the regression and its repair from the root of a trusted checkout with Python
3.10 or newer. No package install, model, account, or network connection is needed.
Use a new output directory under an existing directory:

```bash
python -I -B harness/examples/paired-routing/run.py --out routing-review
```

Open these files locally, in order:

1. `routing-review/candidate-review/review.html` — find **case 1**. The candidate
   reaches the target of three exact results but loses a case the original got right.
   The comparison withholds the result (exit **1**).
2. `routing-review/repaired-review/review.html` — check the same case and baseline.
   The repair retains the staffed route and all three gains. The example’s recorded
   limits are met (exit **0**). This is not approval to deploy.

The outer exercise exits **0** only if it reproduces both expected results, including
the withheld one. An existing destination or an unexpected result returns **2**.
If a run stops partway through, keep that directory separate and use a fresh name.

## What changed?

| Case, in suite order | Expected route | Always send to staff | Web-first change | Repair |
| --- | --- | --- | --- | --- |
| 1. Staffed access requested | Staff | Staff | **Web** | Staff |
| 2. Current document checklist | Web | Staff | Web | Web |
| 3. Expired guidance | Stop | Staff | Stop | Stop |
| 4. Current contact details | Web | Staff | Web | Web |

The [adapter](adapter.py) receives each synthetic input over standard input. It uses
the requested channel and source status, not the case ID, expected answer or wording.
It returns a label; it never contacts staff, changes a record or decides eligibility.
The repair checks for a staffed-access request before selecting a web route.
The four cases do **not** cover every combination, such as an expired source and
a simultaneous request for staffed help. Have a service owner define that behavior
before adding such a case.

## Review the evidence

The [runner](run.py) makes 12 local adapter calls against the same [suite](suite.json).
It collects three receipts (`baseline.json`, `candidate.json`, `repaired.json`) and
creates and verifies both comparisons. Each uses the original baseline, requires at
least three exact candidate answers, and permits zero paired losses. Both retain
the original input bytes in the review folder. Measured runtimes and receipt hashes
can vary between runs; compare the cases, not timings or whole-folder hashes.

Each `*-request.json` binds the suite and both receipts. `controls.json` lists the
four file hashes per comparison for learning only. **A hash included with a delivery
is not independent evidence of its origin.** For real work, retain reviewed controls
separately and follow the [receiver’s guide](../../../docs/BYO_REVIEW.md).
Do not substitute real applicant records into this exercise.

## Hand the exercise to a second reviewer

1. Save the printed `controls_sha256:` value separately **before** transferring the
   files. It identifies this particular exercise, not the publisher.
2. Copy just `controls.json`, `candidate-review/` and `repaired-review/` into
   a folder called `handoff`. Keep all bytes unchanged. The checker ignores other
   top-level files; it makes no assertion about their contents.
3. From a separate trusted checkout of the same revision, replace `RETAINED_SHA256`
   with the 64-character value you saved. Use the trusted checker, not a script from
   the delivery:

```bash
python -I -B harness/examples/paired-routing/replay.py handoff --controls-sha256 RETAINED_SHA256
```

The [checker](replay.py) replays both packets without calling the adapter. It checks
the original suite, the shared baseline, both thresholds and all four case outcomes.
Exit **0** prints one JSON receipt with the controls hash, `candidate_exit: 1`,
`repaired_exit: 0` and `approval: "not_assessed"`. This verifies that the two
**different** results were preserved. A changed file, wrong hash, or reversed
comparison roles returns **2** with no receipt. Do not replace a mismatched control
with a new one computed from the delivery.

## Replay across installed Python interpreters

Use [the matrix runner](matrix.py) with 1–5 explicit, trusted absolute Python executable
paths already installed locally. Paths must be distinct after resolution; nothing is downloaded.

```bash
python -I -B harness/examples/paired-routing/matrix.py \
  --python /absolute/path/to/python3.11 \
  --python /absolute/path/to/python3.14
```

Local child processes use `-I -B -S`. Each sender runs the exercise once, then every
ordered sender/receiver pair—including self-replay—is checked. JSON omits paths and
reports versions plus 1-based sender/receiver cells marked `verified`, `failed` or `unavailable`.
Exit **0** means all cells verified; **1** means incomplete verification; **2** means
invalid invocation. These are observations of this synthetic exercise on the supplied
interpreters, not portability promises, independent execution evidence or deployment approval.

## What the example does not tell you

Routing to a person does not show that anyone answered, that the help was equivalent,
or that the request was fulfilled. Check the [interim-access exercise](https://immu4989.github.io/awesome-agentic-usecases/interim-access-lab.html)
for that separate question. The four cases are not a population sample.

The motivation is practical: the [U.S. Digital Services Playbook, Play 2](https://playbook.usds.gov/)
asks teams to consider online and offline experiences together. [GSA’s accommodation
planning guidance](https://www.section508.gov/manage/remediation-alternative-means-planning/)
describes staff assistance as one possible alternative. These labels and thresholds
are choices for this example, not agency rules, legal advice or evidence of conformance.
