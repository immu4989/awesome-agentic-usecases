# Check your first recording before importing it

Start with already scored, locally retained observations, not a live agent or an arbitrary trace.
This offline preflight compares your recording with a receiver-owned case/repeat census and
required metric/context declarations. It does not score answers, choose thresholds, run an agent,
fill missing rows or create a normalized evaluation. Complete recordings with failing scores can
return 0: readiness is not good performance, validated judgments or approval.

## Try the synthetic walkthrough

```bash
aau recording-preflight demo --out preflight-learning
```

Read `preflight-learning/README.txt`; it contains exact replay commands from that directory.
Each of seven folders retains `plan.json`, `recording.json` and `report.json`. `complete` and
`recorded-failure` return 0. `missing-repeat`, `shrunken-census`, `missing-metric`, `missing-context`
and `changed-context` return 1. The expected census stays three cases × two repeats throughout.
The shortened recording has four supplied rows, not six successes. Demo pins are teaching values,
not independent controls for real evidence. Existing output directories are never overwritten.

## Prepare the controls independently

Use the [recorded-observation contract](../harness/README.md#import-recorded-scores-from-your-existing-evaluation-system)
for your source. Before interpreting outcomes, review a plan with exactly these fields:

```json
{
  "plan_version": "aau-recording-preflight-plan/1.0",
  "scenario_ids": ["case-a"],
  "n_repeats": 2,
  "required_metrics": ["completion", "authorization"],
  "evaluation_context": {
    "context_version": "aau-evaluation-context/1.0",
    "scenario_sha256": {"case-a": "REVIEWED_SCENARIO_SHA256"},
    "config_sha256": "REVIEWED_CONFIGURATION_SHA256",
    "scoring_sha256": {"scorer": "REVIEWED_SCORING_SOURCE_SHA256"}
  }
}
```

Replace the hash placeholders with independently reviewed lowercase 64-character SHA-256 values.
Use context actually recorded for the work; never attach today's hashes to undocumented old runs.
Retain the exact plan-byte pin and original recording-byte pin through your approved process,
separately from the delivery. A pin binds supplied bytes, not truthful execution or reviewer identity.
The plan permits 1–500 distinct cases, up to 10,000 case/repeat slots and 1–100 required metrics.
Both JSON inputs and the report are bounded to 2 MB. Recording versions 1.0 and 1.1 are supported;
optional costs/timings remain supplied measurements, not values measured or verified by preflight.

## Review and retain the original inputs

```bash
aau recording-preflight review plan.json recording.json \
  --plan-sha256 EXPECTED_PLAN_SHA256 --recording-sha256 EXPECTED_RECORDING_SHA256 --out preflight.json
aau recording-preflight review plan.json recording.json \
  --plan-sha256 EXPECTED_PLAN_SHA256 --recording-sha256 EXPECTED_RECORDING_SHA256 --verify preflight.json
```

Exit 0 means the declared requirements match and the original is compatible with `import-eval`.
Exit 1 retains missing/unscored slots, unexpected cases/repeats or unavailable/mismatched context;
it never manufactures a completed evaluation. Exit 2 rejects malformed schemas, duplicate records,
invalid scores/context, wrong or repeated pins, links, changed reports or unsafe/existing outputs.
Rejected inputs create no report. Errors use fixed reason codes, not supplied labels or raw JSON.

Reports use one-based case/metric ordinals from the plan and zero-based repeat numbers. Missing
rows stay in the planned denominator. Summary output includes only fixed text and numeric counts;
reports omit submitted labels and scores, but hashes and small counts remain potentially sensitive.
Keep both original inputs and the report; a saved report alone is neither a signature nor authority.

For a ready recording, [`aau checked-import create-json`](CHECKED_IMPORT.md#json-bind-the-original-recording-and-the-expected-plan)
rechecks the plan and recording pins, then normalizes those same bytes in one operation.

Only a ready report offers the standalone command `aau import-eval RECORDING.json --out NEW_EVALUATION.json`.
Before that separate import, recheck the original recording's byte hash against the retained pin
and keep the reviewed copy immutable between steps. **`import-eval` does not enforce preflight pins.**
No automatic import, baseline, policy, sharing permission or deployment decision is produced.
