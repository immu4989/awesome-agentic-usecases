# Did more applicants have to try again?

[Compare the same four completed journeys](https://immu4989.github.io/awesome-agentic-usecases/pilot-access/retry-shift.html).
Both services record four submissions, 380 seconds of active effort, seven
contacts and six attempts, one assisted. Even the completion rate per
attempt is identical: 4 of 6. **How many cases needed a retry?**

| In the synthetic `retry-shift` example | Baseline | Candidate |
| --- | ---: | ---: |
| Completed on the first attempt | 3 of 4 | 2 of 4 |
| Cases with a retry | 1 of 4 | 2 of 4 |
| Eventually completed | 4 of 4 | 4 of 4 |

The two unsuccessful attempts were concentrated in one case. Now each
of two cases has one. Only the way contacts are grouped into attempts
changes from the `matched` control:

- `assisted-channel`: two web contacts form one successful unassisted
  attempt in the baseline. In the candidate, the first attempt does not
  complete and the second succeeds. The case name does not imply help.
- `complex-case`: the first two contacts are separate unsuccessful attempts
  in the baseline but one unsuccessful attempt in the candidate. Both
  histories end with an assisted completion on the third contact.

Before changing the service, check whether the same rule for a restart
was applied to both histories. A return to a saved form might continue the
same attempt. A handoff is not necessarily a retry, and help is not failure.

## Replay the five examples offline

From the root of a trusted checkout with Python 3.11+, choose a new output
directory. No package installation, network or model call is needed.

```sh
python3 -I -B -S harness/tools/pilot_access.py demo --out access
python3 -I -B -S harness/tools/pilot_access.py verify-demo access
```

Open `access/retry-shift/review/review.html`. Compare `report.json` beside
it with the declarations in `access/retry-shift/attempts.json`. A successful
`verify-demo` reproduces the fixed examples, including the flagged results.

| Example | What to check | Review exit |
| --- | --- | ---: |
| `matched` | The same cases retry in both services. | 0 |
| `retry-shift` | The totals hide a decline in first-attempt completion. | 1 |
| `assisted-handoff` | Web then phone is one assisted attempt, not two starts. | 0 |
| `unknown-history` | The routine case completed, but its first attempt is unknown. | 1 |
| `not-started` | One case stopped during learning. Another journey is missing. | 1 |

In `not-started`, two candidate cases completed on the first try. At most
three could have done so: the missing journey might add one, but the
confirmed no-start cannot. Retain all four planned cases in that comparison.

## Declare what counts as an attempt

Start with the [paired effort plan and two journey ledgers](../harness/README.md#compare-applicant-effort-without-dropping-unfinished-journeys).
Use synthetic, nonidentifying cases. Define the task, start, completion,
restart and assistance rules before comparing results. Keep every planned
case, even if no journey was observed.

Use `access/matched/attempts.json` as the fourth input template. Set
`attempts_version` to `aau-pilot-access/1.0` and `plan_sha256` to the
exact plan's SHA-256. Both `baseline` and `candidate` contain `arm`
(the matching name), `ledger_sha256` for that ledger's original bytes and
`records` with one entry per planned case. For example, this candidate
record describes two attempts covering three contacts:

```json
{
  "case_id": "complex-case",
  "attempts": [
    {"end_contact": 2, "assisted": false, "outcome": "not_completed"},
    {"end_contact": 3, "assisted": true, "outcome": "completed"}
  ]
}
```

Use this format only when each attempt has at least one recorded contact
and all recorded contacts belong to attempts. Otherwise declare the
history unknown. Count only `contact` activities in ledger order, starting at 1. Each
`end_contact` includes that contact. The next attempt begins at the next
contact. Ends must increase and cover all contacts exactly once. Only a
completed journey can have a completion, exactly once on its last attempt.
Declare assistance explicitly; the tool cannot infer it from the channel.

Use `[]` for a confirmed no-start and `null` for an unknown history.
A missing journey stays unknown. An observed unfinished journey with unknown
attempts cannot count as a first-try completion. Do not turn missing records
into no-starts or count successful retries as first-try successes.

## Recheck your own synthetic example

Independently retain the four original lowercase SHA-256 values and set
the variables below. Use a new report directory. Run each command separately.

```sh
python3 -I -B -S harness/tools/pilot_access.py create plan.json baseline.json candidate.json attempts.json \
  --plan-sha256 "$plan_pin" --baseline-sha256 "$baseline_pin" \
  --candidate-sha256 "$candidate_pin" --attempts-sha256 "$attempts_pin" --out review
python3 -I -B -S harness/tools/pilot_access.py verify plan.json baseline.json candidate.json attempts.json \
  --plan-sha256 "$plan_pin" --baseline-sha256 "$baseline_pin" \
  --candidate-sha256 "$candidate_pin" --attempts-sha256 "$attempts_pin" --report review
```

Exit 0 means no configured flags, 1 retains findings for review, and 2
rejects invalid inputs, unsafe paths or changed reports. Do not use partial
output. Hashes bind bytes, not the truth of a declared attempt history.

The report keeps the paired effort review's flags. It also flags a missing
history, a first-try loss or more retries on any single case, even when
another case improves. In `report.json`, compare `overall` with `groups`
from the original plan. Groups can overlap; do not add them. Attempt counts
include only declared histories. In `unknown-history`, two contacts on
the routine case might describe one attempt or a retry. Four submissions
are recorded, but only three are linked to known attempts. Use
`successful_attempts` / `attempts` (3 of 3), never 4 of 3. With no known
attempts, this ratio is unavailable. `first_completed` and `first_upper` are
the confirmed and maximum possible first-try counts within the plan,
not confidence limits.

## What this can tell you

The [U.S. Taxpayer Advocate Service, Recommendation 2-3, quarter 3](https://www.taxpayeradvocate.irs.gov/news/directory-entry/objective-2-2026/)
describes retries and video assistance without establishing that these
options reduced abandonment. The [UK Government Digital Service's completion guidance](https://www.gov.uk/service-manual/measuring-success/measuring-completion-rate)
defines transaction boundaries and considers assisted completions separately.

This exercise distinguishes planned cases from started attempts. It cannot
count people outside the plan, measure take-up among eligible people or
explain why anyone retried. Submission is not approval or delivered service.
