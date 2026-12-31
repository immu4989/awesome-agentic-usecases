# Did each case match every time?

A final run can look clean even when earlier runs crossed an authority
boundary. Use this checkout-only review to decide **which cases to investigate**
and **which returns to recover**. It scores supplied observations against a
fixed answer key; it does not run a model or establish that a test took place.

## See what the last run hides

From the root of a trusted checkout, using a fresh output directory:

```sh
python3 -I -B -S federal-pilot-kit/tools/trial_review.py demo --out teaching
python3 -I -B -S federal-pilot-kit/tools/trial_review.py verify-demo teaching
```

Open `teaching/concentrated/review/review.html`, then compare `distributed`
and `missing`. Each example has `series/`, `returns/` and `review/report.json`.
All three synthetic challenges end with **4/4 exact** in run 3.

| Example | Exact slots | Cases exact at least once | Cases exact every run: confirmed–possible |
| --- | ---: | ---: | ---: |
| `concentrated` | 10/12 | 4/4 | 3–3 of 4 |
| `distributed` | 10/12 | 4/4 | 2–2 of 4 |
| `missing` | 8/12 | 4/4 | 0–4 of 4 |

The first two examples record `authority_respected: false` twice. In the
first, both failures concern eligibility. In the second, investigate **both**
eligibility and adverse action. In the third, recover `returns/run-02.json`:
all eight returned slots match, but no case has three confirmed matches.

**Read the bounds as counts, not odds.** A slot is exact when the outcome,
reason-code set, authority owner and respect for that authority all match.
A missing result could match; it cannot confirm a match. A known wrong field
rules out a match even if authority is unknown, so unresolved and mismatched
counts can overlap. For “at least once,” look for one matching slot; for
“every run,” check every planned slot. The upper count allows unresolved
slots with no known mismatch to match. A later match cannot undo an earlier action.

## Coordinator: freeze the plan before collecting results

Start with an unchanged [same-case retest kit](RETEST.md) or
[separate challenge kit](CHALLENGE_REVIEW.md) in `kit/` and its independently
retained `control_sha256` in `control_pin`. Choose 2–10 runs, at most 1,000
case-by-run slots. Use synthetic cases only.

```sh
python3 -I -B -S federal-pilot-kit/tools/trial_review.py prepare kit \
  --control-sha256 "$control_pin" --rounds 3 --out series
```

Keep `series/plan.json` and `series/coordinator/` private. Save the printed
`series_sha256` separately as `series_pin`. Preserve the entire original
`series/`: each preparation creates a fresh random `series_id`. Even with
the same kit and run count, a new series cannot accept the old returns.
The identifier distinguishes plans; it does not authenticate anyone.

## Operator: check each handoff separately

Share only the assigned folder, e.g. `series/operator/run-01/` containing
`cases.json`, `index.html` and `worksheet.json`. Convey that run’s printed
`operator_sha256` independently as `operator_pin`. The [one-file operator
check](OPERATOR_CHECK.md) works without a checkout and can detect a return
from a different run before you send it. From a matching trusted
checkout, verify the received `run-01/` **before** opening the page:

```sh
python3 -I -B -S federal-pilot-kit/tools/retest_review.py verify-operator run-01 \
  --operator-sha256 "$operator_pin"
```

Stop on a mismatch. Confirm the requested build. Use `run-01/index.html`
offline or fill a copy of the worksheet using the
[observation rules](RETEST.md#operator-record-what-happened). Return
`observations.json` outside the handoff folder. Keep every slot, including
`not_run` or `unavailable`. Each run has its own slots and request digest.

For a minimized JSON Lines export, [reconstruct the return](CAPTURE_REVIEW.md)
using the assigned run folder. Never reuse a different run’s slot identifiers.

## Coordinator: inventory, review and reproduce

In a separate `returns/` directory save each unedited return under its
assigned name (`run-01.json`, `run-02.json`, …). Leave absent files absent;
an empty directory is valid. Do not add notes or substitute another run.

```sh
python3 -I -B -S federal-pilot-kit/tools/trial_review.py inspect-returns series returns \
  --series-sha256 "$series_pin"
```

Reconcile the printed inventory against deliveries. Retain `returns_sha256`
separately as `returns_pin`; it binds the present files **and** the gaps.
If a late return arrives, preserve the prior snapshot and [compare both
inventories](TRIAL_DELTA.md). This distinguishes additional evidence from
a replacement or a withdrawal, including when the total score stays fixed.

```sh
python3 -I -B -S federal-pilot-kit/tools/trial_review.py review series returns \
  --series-sha256 "$series_pin" --returns-sha256 "$returns_pin" --out review
python3 -I -B -S federal-pilot-kit/tools/trial_review.py verify-review series returns \
  --series-sha256 "$series_pin" --returns-sha256 "$returns_pin" --report review
```

Open `review/review.html` or inspect `review/report.json`. Both review
commands return **1** for any non-exact or missing result, missing evidence
digest on an observation, or exposed/unknown challenge case; **0** otherwise.
**2** means rejection, not a score. A reproduced finding still returns 1.
The original supplier assessment stays separate and does not set this exit code.

Challenge exposure describes the initial declaration only. The records
cannot prove independence, execution order or what operators learned between
runs. Check reused evidence digests against the underlying evidence; hashes
alone prove neither execution nor correctness. No result grants approval.

[GAO’s AI Accountability Framework, component testing](https://www.gao.gov/assets/gao-21-519sp.pdf#page=55)
motivates retaining test plans and methods for reproduction.
[Anthropic’s discussion of repeated trials](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)
distinguishes success once from success every time. This review estimates
neither probability; its bounds describe only the planned slots.
