# Keep the receiving check attached to your normalized evaluation

`checked-import` closes the gap between a ready preflight and a later, separate `import-eval`.
It captures the original inputs once, recomputes their receiver-controlled requirements, and
normalizes those same bytes. It never reopens a mutable source path after deciding it is ready.
This is one recording, not a baseline/candidate policy comparison; existing importers and review
commands are unchanged. No agent, model, supplied script, network request or external process runs.

## Start with the synthetic contrast

```bash
aau checked-import demo --out checked-import-learning
```

Read the generated `README.txt` for exact replay commands. `json-recorded-failure` and
`csv-recorded-failure` contain verified handoffs for six cases × two repeats, including one
recorded `completion=0`. Successful normalization does not erase that zero or mean acceptable
performance. `json-omitted-input` and `csv-omitted-input` declare only five cases and supply ten
rows although the receiver requires twelve. The old self-census importer can normalize these
recordings; checked import returns 1 and creates no handoff. Demo pins are not real approval.

## JSON: bind the original recording and the expected plan

Use the independently reviewed plan described in [recording preflight](RECORDING_PREFLIGHT.md).
Retain both exact byte hashes separately from the delivery; do not manufacture context for old
recordings or calculate expected controls from unreviewed sender files in the receiving command.

```bash
aau checked-import create-json plan.json recording.json \
  --plan-sha256 EXPECTED_PLAN_SHA256 --recording-sha256 EXPECTED_RECORDING_SHA256 --out checked-json
aau checked-import verify checked-json --input-format json \
  --plan-sha256 EXPECTED_PLAN_SHA256 --recording-sha256 EXPECTED_RECORDING_SHA256
```

The original JSON bytes, including whitespace, remain under `source/`. The tool recomputes
preflight itself; it does not trust a previously saved ready flag. Present required context must
match the independent plan. Missing rows, missing scores and unavailable context are never filled.

## CSV: retain and recheck the complete source-mapping chain

First prepare an intact `aau csv-preflight` packet. Supply all three independently retained
pins: the expected plan, the original mapping and the original CSV, including its BOM/line endings.
Checked import verifies every native preflight file from one capture, not merely `recording.json`.

```bash
aau checked-import create-csv csv-preflight-packet \
  --plan-sha256 EXPECTED_PLAN_SHA256 --mapping-sha256 EXPECTED_MAPPING_SHA256 \
  --source-sha256 EXPECTED_CSV_SHA256 --out checked-csv
aau checked-import verify checked-csv --input-format csv \
  --plan-sha256 EXPECTED_PLAN_SHA256 --mapping-sha256 EXPECTED_MAPPING_SHA256 \
  --source-sha256 EXPECTED_CSV_SHA256
```

The mapping's labels, census and context remain declarations, not authenticated runtime evidence.
An altered report, substituted valid CSV/mapping or repaired manifest cannot override the controls.
Inputs must remain stable during collection: bounded reads are not an atomic snapshot of a live run.

## Retain the whole handoff

Each handoff has `source/` plus `preflight.json`, `evaluation.json`, `report.json`, `README.txt`
and `manifest.json`. JSON retains two original source files; CSV retains all eight native packet
files. Verification captures the complete handoff once and regenerates every byte using the same
controls and a matching trusted harness. Empty extra directories and unrequested files reject.
The normalized `evaluation.json` exactly matches the existing native importer, including context,
zero scores, missing optional measurements and its `imported_unverified_observations` provenance.
Its canonical-JSON provenance fingerprint is distinct from the original-byte controls in this handoff.

Exit **0** means the complete checked normalization recomputes, not that scores passed a policy.
Creation exit **1** means valid inputs are not ready; no destination or normalized evaluation is
created. Keep the original preflight evidence and investigate the gaps. Exit **2** rejects invalid
pins, repeated/stray controls, malformed or forged inputs, changed handoffs, links or existing outputs.
An interrupted write can leave an unusable partial folder; only a successful complete replay counts.

Summary channels contain only fixed text and numeric counts. The packet itself is **not redacted**:
original labels, scores, hashes and CSV formulas may be sensitive. Do not open untrusted CSV in a
spreadsheet. Keep independent controls outside the delivery, preserve originals and review before
sharing. A detached `evaluation.json`, a matching manifest or this command's exit code is not a
signature, scoring validation, provenance authentication, population claim or deployment approval.
