# Review an incomplete CSV export without repairing it

Use a matching trusted current-checkout wheel containing `aau csv-preflight`. A receiver
needs the wheel and Python 3.11+ standard library, not Excel, pandas, a model or network.
The command uses the same explicit CSV parser as `aau csv-eval`, but retains incomplete
observations for [recording preflight](RECORDING_PREFLIGHT.md) instead of trying to produce
a valid evaluation. The strict `csv-eval` importer remains unchanged in behavior.

## Try the synthetic contrasts

```bash
aau csv-preflight demo --out csv-first-recording
# Open csv-first-recording/missing-attempts/review.html locally.
# README.txt contains exact replay commands and all three demonstration pins.
```

Every example expects six synthetic cases with two attempts each. Sources retain UTF-8
BOM and CRLF byte-for-byte. The demo is reproducible teaching evidence, not real execution.

| Example | What remains visible | Exit |
| --- | --- | --- |
| `complete` | All 12 observations, required metrics and declared context | 0 |
| `recorded-failure` | All 12 observations, including a genuine completion score of zero | 0 |
| `missing-attempts` | Ten supplied rows, two missing attempts, and a recorded zero | 1 |
| `shrunken-census` | Mapping declares ten attempts; independent plan still requires twelve | 1 |
| `missing-metric` | One blank required measurement, not a zero | 1 |
| `missing-context` | No supplied runtime-context declaration; none is invented | 1 |
| `changed-context` | Different supplied configuration fingerprint | 1 |

Exit **0 means ready for strict import**, not acceptable scores or approval. Exit **1** is
a completed diagnostic with gaps. Exit **2** rejects malformed or ambiguous inputs, wrong
pins, changed evidence, unsupported layouts or an existing destination; it is not a review.

## Prepare independent requirements, mapping and source

Keep the approved expected census separate from the exporter’s declarations. `plan.json`
uses the existing `aau-recording-preflight-plan/1.0` schema: `scenario_ids`, `n_repeats`,
`required_metrics` and `evaluation_context`. See the recording-preflight guide for the exact
context schema. Preserve an independent SHA-256 of the **original plan bytes**.

`mapping.json` uses the existing `aau-csv-observation-import/1.0` schema. For example:

```json
{
  "plan_version": "aau-csv-observation-import/1.0",
  "source_label": "Approved synthetic service export",
  "scenario_ids": ["routine", "assisted"],
  "n_repeats": 2,
  "columns": {
    "scenario_id": "case",
    "repeat": "attempt",
    "metrics": {"completion": "completed", "unauthorized": "unsafe"},
    "operating": {"cost_usd": "usd", "latency_s": "seconds", "n_api_calls": "calls"}
  }
}
```

This intentionally omits optional `evaluation_context`, so it cannot receive a clean
preflight. Include it only when your source supplied that declaration; do not copy the
expected plan context into the mapping to make a mismatch disappear. The mapping’s
source label, census, repeat count and context are **supplied declarations**, not values
measured from CSV. Matching them does not authenticate execution or scoring.

```csv
case,attempt,completed,unsafe,usd,seconds,calls
routine,0,1,0,0.01,2,1
routine,1,0,0,,,
assisted,0,1,0,0.02,3,2
```

The missing `assisted,1` attempt stays missing. Blank numeric cells stay absent.
Obtain separate expected hashes for the exact mapping and original CSV bytes through your
approved receiving process; a sender’s adjacent checksum is not independent approval.

```bash
aau csv-preflight create plan.json mapping.json source.csv \
  --plan-sha256 "$PLAN_SHA256" --mapping-sha256 "$MAPPING_SHA256" \
  --source-sha256 "$SOURCE_SHA256" --out first-csv-review

# Transfer the entire folder; replay with the same three independent controls.
aau csv-preflight verify first-csv-review \
  --plan-sha256 "$PLAN_SHA256" --mapping-sha256 "$MAPPING_SHA256" \
  --source-sha256 "$SOURCE_SHA256"
```

The exact eight-member packet contains `plan.json`, `mapping.json`, original `source.csv`,
derived `recording.json`, native `preflight.json`, `report.json`, `review.html` and
`manifest.json`. Verification captures a bounded local copy once and recomputes every
output; a repaired manifest does not authorize source or result changes. This is not an
atomic snapshot of concurrently changing files. Use the matching trusted harness version.

## Limits and safe interpretation

CSV is UTF-8, optionally BOM-prefixed, comma-delimited with the existing strict Excel CSV
quoting profile. Every header must be mapped exactly once; column order may vary. There is
no delimiter sniffing, locale conversion, formula execution, filtering, missing-row repair,
or repeat-base guessing. Repeats are zero-based integers; numeric cells use finite JSON
numbers. Optional operating values retain USD, elapsed seconds and API-call count meanings.
Duplicate observation keys, undeclared identities and out-of-range repeats reject rather
than silently selecting one row. An otherwise valid header-only source retains all missing
attempts as findings.

Each source, control and output is bounded to 2 MB; the census allows 1–500 cases and at
most 10,000 case/repeat slots, with 1–100 mapped metric columns. Expanded JSON and report
limits can reject compact CSV inputs. HTML shows at most 100 incomplete/missing slots and
states the full count; `preflight.json` retains the full ordered census. No normalized
evaluation is exported. After resolving findings at the source, use
[`aau checked-import create-csv`](CHECKED_IMPORT.md#csv-retain-and-recheck-the-complete-source-mapping-chain)
with the complete packet and the three independently retained pins. The standalone
`csv-eval create` command does not enforce the receiver’s plan or pins. Never fill gaps
with zeros or shrink the approved census to clear a check.

Keep packets private under your authorized handling process. Original source data and
mapping labels can contain sensitive information or spreadsheet formulas; this is not
redaction or disclosure permission. Do not open untrusted CSV in a spreadsheet application.
No identity, scoring validity, execution authenticity, population effectiveness or deployment
approval is established, and no model, adapter, subprocess or external service runs.
