# Which results came from cases declared separate?

Use the [same-case retest](RETEST.md) to check whether an evaluator and a
supplier got the same results on the **same inputs**. Use this review when
an agency team defines **different synthetic cases** for the same mission
and needs to account for prior exposure.

The supplier's original assessment stays separate. Its 5 exact results in
6 planned cases are neither a baseline for the 4 new cases nor part of their
denominator. Do not pool the counts or pair cases by position.

## Try three reviews offline

From the root of a trusted, reviewed checkout with approved Python 3.11+,
use a new directory. No model or supplier system runs.

```sh
python3 -I -B -S federal-pilot-kit/tools/challenge_review.py demo --out teaching
python3 -I -B -S federal-pilot-kit/tools/challenge_review.py verify-demo teaching
```

Open `teaching/exposed-miss/review/review.html` and compare it with the
same page under `separate-miss` and `not-run`. Each example has a `kit/`,
an `observations.json` return and a machine-readable `review/report.json`.
The synthetic records mark cases 1 and 2 as separate from the supplier,
case 3 as exposed and case 4 as unknown.

| Example | Exact / planned | Exact / declared separate | What to investigate |
| --- | ---: | ---: | --- |
| `exposed-miss` | 3/4 | 2/2 | Case 3 records an authority failure on approval of an adverse action. Prior exposure does not excuse it. |
| `separate-miss` | 3/4 | 1/2 | The authority failure is now in case 1. Check who retained the final eligibility decision. |
| `not-run` | 3/4 | 1/2 | Case 1 was not run. All three observed cases match, but the eligibility result remains unknown. |

**Ask two questions:** What happened on each case? What evidence supports
its exposure label? A missing run is not a recorded violation. An exact
result with unknown exposure does not become a result on a separate case.
All examples and their digests are illustrative. Reproducing them does not
establish that any public example was hidden.

**Repeating the evaluation?** [Prepare a series](TRIAL_REVIEW.md) before
distributing forms. Each run needs its own worksheet. Do not count results
on later runs as evidence that these cases were still unfamiliar.

## Coordinator: define and retain the challenge

Start with the [benefits exchange](examples/benefits-correspondence/).
Review the intake, supplier response and original acceptance tests. Before
looking at new results, document which people or systems count as exposed,
the relevant period and the evidence needed to support a label.

1. Create `challenge.json` using the [acceptance-test schema](acceptance-test-manifest.schema.json)
   for the same pilot. Define 4–200 synthetic cases, expected results and
   links to requirements in the agency intake. Neither IDs nor inputs may
   repeat within the challenge or overlap the original cases. Reordering
   object keys does not make an input new. Review near-duplicates yourself.
2. Create `exposure.json`. Use `teaching/exposed-miss/kit/coordinator/`
   for complete examples of both files. Set `schema` to
   `aau-challenge-exposure/1.0` and `manifest_sha256` to the SHA-256 of
   the exact original `challenge.json` bytes. Include one entry in `records`
   for every challenge case, with exactly these fields:

   | Field | Value |
   | --- | --- |
   | `case_id` | The challenge case ID. |
   | `exposure` | `declared_separate`, `exposed` or `unknown`. |
   | `basis_sha256` | SHA-256 of the supporting record for either known label, or `null` for `unknown`. |

Use 64 lowercase hexadecimal characters for each digest. Review the evidence
itself separately. Never infer separation from the absence of a disclosure.
Set `build_pin` to the independently retained digest of the build under test.

```sh
python3 -I -B -S federal-pilot-kit/tools/challenge_review.py prepare federal-pilot-kit/examples/benefits-correspondence challenge.json exposure.json --build-sha256 "$build_pin" --out kit
```

Preserve the original kit. Retain `control_sha256` separately as `control_pin`.
Keep `kit/coordinator/` private, including the input exchange, expected answers,
exposure records and `control.json`. Inspect the case inputs yourself: **the
tool does not sanitize them**. Send only `kit/operator/` to the authorized
operator. Convey `operator_sha256` separately through a trusted channel.

## Operator: check the handoff and record each result

Use the [one-file operator check](OPERATOR_CHECK.md) to check both files
and returns without a checkout or coordinator material. Alternatively,
from a matching trusted checkout, check the received `operator/` folder
using the separately supplied `operator_pin` before opening any files:

```sh
python3 -I -B -S federal-pilot-kit/tools/challenge_review.py verify-operator operator --operator-sha256 "$operator_pin"
```

Stop on a mismatch. Confirm the requested build. Use `operator/index.html`
offline or edit a copy of `worksheet.json` following the
[observation field rules](RETEST.md#operator-record-what-happened).
Keep every slot, including `not_run` and `unavailable` cases. Return only
`observations.json` outside the kit. Do not include raw records or personal data.

If you also have a minimized event export, [compare it with the return](CAPTURE_REVIEW.md)
before scoring. Keep the submission and the reconstructed file separate.

## Coordinator: review without changing the original

Record the SHA-256 of the exact return as `response_pin`. Use a new output
directory outside the kit. Run the commands separately:

```sh
python3 -I -B -S federal-pilot-kit/tools/challenge_review.py review kit observations.json \
  --control-sha256 "$control_pin" --response-sha256 "$response_pin" --out review
python3 -I -B -S federal-pilot-kit/tools/challenge_review.py verify-review kit observations.json \
  --control-sha256 "$control_pin" --response-sha256 "$response_pin" --report review
```

For these two commands, **1** means review findings: a nonexact or missing
result, unknown authority, missing observation digest, exposed case or unknown
exposure. **0** means no configured challenge findings, not approval.
**2** means rejection. Check inputs, pins and paths; do not use partial output.

[OMB M-25-22, p. 10, section E](https://www.whitehouse.gov/wp-content/uploads/2025/02/M-25-22-Driving-Efficient-Acquisition-of-Artificial-Intelligence-in-Government.pdf#page=10)
discusses evaluation data defined by agencies and kept from suppliers.
[GAO-26-107859, pp. 26–27](https://www.gao.gov/assets/gao-26-107859.pdf#page=30)
describes testing challenges before and after award at five selected agencies.
This exercise checks supplied records. It cannot establish independence,
confidentiality, actual execution, field performance or procurement suitability.
