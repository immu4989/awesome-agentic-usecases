# Keep every assigned unit in a pilot comparison

`aau pilot-flow` reviews a fixed list of assignments and a later outcome ledger.
It answers: **does the apparent improvement survive keeping everyone assigned in
the denominator, including those without a recorded outcome?** It does not run an
agent, collect follow-up, adjudicate success, or establish a causal effect.

Use the synthetic examples first. The command is available in the current trusted
checkout/build; do not assume an older published wheel contains it. See the
[full harness setup](https://github.com/immu4989/awesome-agentic-usecases/tree/main/harness) for the local CLI. Where that environment is
configured, `python -m aau_harness.catalog_cli` can replace `aau` in these commands.

## 1. Try the misleading headline

No install: open the [missing outcomes](https://immu4989.github.io/awesome-agentic-usecases/pilot-flow/attrition.html)
and [full follow-up](https://immu4989.github.io/awesome-agentic-usecases/pilot-flow/complete.html)
examples. These are fixed synthetic reports. No input files are required or accepted.

Choose a new output directory:

```sh
aau pilot-flow demo --out pilot-examples
```

Open `pilot-examples/attrition/review.html`, then
`pilot-examples/complete/review.html`. Both reports work offline.

| Synthetic comparison | Candidate | Comparator | Candidate minus comparator |
| --- | --- | --- | --- |
| Observed outcomes only, `attrition` | 8 successes / 10 observed = 80% | 12 / 20 = 60% | +20 percentage points |
| All original assignments, `attrition` | 8 known successes and 10 missing outcomes / 20 assigned: 40%–90% | 12 / 20 assigned: 60% | **−20 to +30 percentage points** |
| Complete follow-up, `complete` | 16 / 20 assigned = 80% | 12 / 20 assigned = 60% | +20 percentage points |

The first headline drops ten candidate assignments. The assigned range includes
both the possibility that every missing outcome is a failure and the possibility
that every missing outcome is a success. It does not assert either happened.
The complete example removes that missing-outcome ambiguity, but its difference
still describes only the supplied cohort; it is not evidence of causation or a
representative population estimate.

For each arm, with `N` assigned, `S` recorded successes and `M` missing outcomes,
the success bounds are `S/N` through `(S+M)/N`. Difference bounds subtract the
comparator's upper bound from the candidate's lower bound, and the comparator's
lower bound from the candidate's upper bound. These are worst-case missing-outcome
bounds, **not confidence intervals**. With no observed outcomes, the observed-only
rate is unavailable, not 0%; the assigned success range is 0%–100%.

**What would change the comparison?** Four more candidate successes would tie
12/20. Five would put the candidate ahead. The review shows the minimum number
needed for a strict lead at each extreme of missing comparator outcomes.
In `report.json`, `strict_lead_scenarios` uses `null` when even all missing
candidate outcomes succeeding would not be enough; zero means no additional
success is needed. These are hypothetical completions, not forecasts.

## 2. Replay and interpret all six contrasts

The generated `pilot-examples/README.txt` contains literal verification commands
for all examples, run from inside that directory. `controls.json` contains their
two synthetic pins. For a copyable POSIX-shell replay from the original directory:

```sh
plan_pin=$(python -c "import json; print(json.load(open('pilot-examples/controls.json'))['attrition']['plan_sha256'])")
ledger_pin=$(python -c "import json; print(json.load(open('pilot-examples/controls.json'))['attrition']['ledger_sha256'])")
aau pilot-flow verify pilot-examples/attrition --plan-sha256 "$plan_pin" --ledger-sha256 "$ledger_pin"
```

This returns `1` deliberately. Demo creation itself returns `0` when all six
examples were generated correctly. Pins read from generated demo controls are
convenient for learning, **not independent controls for a real delivery**.

| Example | What to inspect | Verification exit |
| --- | --- | --- |
| `attrition` | Ten candidate outcomes missing; the favorable observed-only comparison is inconclusive across assignments. | `1` |
| `complete` | Complete 16/20 versus 12/20, with recorded receipt matching assignment. | `0` |
| `crossover` | Two units received the opposite route; one received neither. Their outcomes remain in their original arms. | `1` |
| `no-follow-up` | All assignments remain visible despite an empty observation ledger. | `1` |
| `reversal` | Complete follow-up: candidate 9/20 versus comparator 12/20. | `1` |
| `unequal` | Different assigned arm sizes, an absent row, unknown receipt and an explicit missing outcome. | `1` |

An exit of `0` means no configured review flags: outcomes complete, receipt known
and matching assignment, and the lower difference strictly positive. It is not
approval or proof of effectiveness. Exit `1` retains a valid report requiring
review, including ties or any missing outcome, crossover, nonuse or unknown
receipt. Exit `2` refuses malformed, mismatched, unpinned or changed evidence;
do not treat existing output as verified after a rejection.

## 3. Prepare two separate controls

If you have timestamped service records rather than adjudicated outcomes, first
use [the fixed-window service review](PILOT_WINDOW.md). It tests whether a task
was fulfilled and still fulfilled at the deadline, then creates this comparison.

Keep the original assignment plan before outcomes are known. Separately retain
its exact-byte SHA-256 through your approved process. At transfer, independently
retain the ledger's exact-byte SHA-256 as well. Both CLI pins are required, each
64 lowercase hexadecimal characters. Hashes computed only from an incoming
packet do not establish that it is the previously agreed evidence.

The plan is a JSON object with exactly these fields:

```json
{
  "plan_version": "aau-pilot-plan/1.0",
  "outcome_definition_sha256": "REPLACE_WITH_64_LOWERCASE_HEX",
  "follow_up_days": 30,
  "assignments": [
    {"unit_id": "u01", "assigned": "candidate"},
    {"unit_id": "u02", "assigned": "comparator"}
  ]
}
```

The later ledger has exactly these fields; replace placeholders before use:

```json
{
  "ledger_version": "aau-pilot-ledger/1.0",
  "plan_sha256": "REPLACE_WITH_EXACT_PLAN_SHA256",
  "outcome_definition_sha256": "REPLACE_WITH_SAME_DEFINITION_SHA256",
  "follow_up_days": 30,
  "observations": [
    {"unit_id": "u01", "received": "comparator", "outcome": "success"},
    {"unit_id": "u02", "received": "unknown", "outcome": "missing"}
  ]
}
```

This small illustration is a crossover and incomplete follow-up, not a clean
comparison. It shows why `assigned` and `received` are separate. Do not reassign
`u01` to the comparator or remove its success because it crossed over.

- Use one agreed, previously adjudicated binary endpoint and a common follow-up
  of 1–3,650 whole days. Retain the outcome definition separately; the checker
  binds its supplied digest but does not read or validate the definition.
- `assigned` is `candidate` or `comparator`. There must be 2–10,000 unique assigned
  units in total, with both arms present. An ID starts with an ASCII letter or
  digit, followed by up to 63 letters, digits, underscores or hyphens.
- Each observation has one assigned ID, `received` of `candidate`, `comparator`,
  `none` or `unknown`, and `outcome` of `success`, `failure` or `missing`.
  `none` records known nonuse; `unknown` does not. Neither changes assignment.
- At most one observation per assigned unit is accepted. A missing row and an
  explicit `missing` outcome both preserve an unknown outcome in the denominator;
  they are not silently discarded or scored as failures. An unassigned ID or
  duplicate row is invalid, not an extra success.
- Each source is bounded to 2 MB. Extra fields, mismatched scope and malformed
  values are rejected. Do not add names, narrative case notes or raw responses.

After replacing the variables with independently retained pins, create and replay:

```sh
plan_pin='REPLACE_WITH_INDEPENDENT_PLAN_SHA256'
ledger_pin='REPLACE_WITH_INDEPENDENT_LEDGER_SHA256'
aau pilot-flow create PLAN.json LEDGER.json --plan-sha256 "$plan_pin" --ledger-sha256 "$ledger_pin" --out pilot-review
aau pilot-flow verify pilot-review --plan-sha256 "$plan_pin" --ledger-sha256 "$ledger_pin"
```

The new directory contains `plan.json`, `ledger.json`, `report.json`, `review.html`
and `manifest.json`. Verification recomputes the analysis and exact packet bytes
with the trusted implementation; it does not merely trust the saved exit code.
Keep the matching trusted harness version for replay. Do not overwrite an existing
packet or edit its manifest to make a changed report appear valid.

## Responsible interpretation

Start with synthetic, non-personal data. The packet retains the two full inputs;
opaque IDs and hashes do not make records anonymous. Even small aggregate counts
may identify people. Do not place personal, confidential or operational case data
in this workflow or a public repository. Sharing requires a separate disclosure
review; this tool neither redacts evidence nor authorizes collection or transfer.

The checker does not verify random allocation, assignment timing, source-census
completeness, receipt of a service, endpoint validity, adjudicator independence,
follow-up clocks or truthful reporting. It supplies no sampling uncertainty,
baseline adjustment, cluster analysis, multiple-outcome correction or causal
identification. A positive complete-cohort difference can coexist with serious
design bias. Use qualified evaluation expertise for decisions beyond this bounded
description; do not use the exit code to determine eligibility or deployment.

## Why preserve the assigned population?

The U.S. Department of Education's WWC handbook explains how changes after
assignment, including unavailable outcome measurements, can introduce bias in
randomized studies. Its standards also consider overall and differential
attrition. This tool makes missing outcomes visible; it does **not** implement
WWC study ratings or its attrition thresholds. See the [WWC Procedures and
Standards Handbook, version 5.0, chapter III](https://ies.ed.gov/ncee/WWC/Docs/referenceresources/Final_WWC-HandbookVer5_0-0-508.pdf#page=45).

OMB's 2020 guidance calls for evaluation methods to be specified beforehand,
transparent reporting with limitations, and protection of participants. Separate
plan and ledger controls support inspectable local recordkeeping, not proof that
those practices occurred. See [OMB M-20-12, Program Evaluation Standards and
Practices, pages 4–5 and 14](https://www.whitehouse.gov/wp-content/uploads/2020/03/M-20-12.pdf#page=4).
Neither source endorses this project or certifies a pilot.
