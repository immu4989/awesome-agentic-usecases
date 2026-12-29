# Did the service improve, or did the workload get easier?

In this synthetic pilot, candidate success is 76% versus 43% for the comparator.
Yet it trails by five percentage points on routine work and ten points on complex
work. It got four times as many routine requests. Give each arm the same workload
mix and the apparent 33-point lead becomes a **7.5-point deficit**.

[Open the reversal](https://immu4989.github.io/awesome-agentic-usecases/pilot-strata/reversal.html)
and follow the links to change one assumption at a time. No files or scripts are
needed on the preview. These examples describe assigned cohorts, not causal effects.

## Try five cases offline

From the root of a trusted checkout with Python 3.11 or newer, use a new directory.
No package installation or network connection is needed.

```sh
python3 -I -B -S harness/tools/pilot_strata.py demo --out workloads
python3 -I -B -S harness/tools/pilot_strata.py verify-demo workloads
```

The second command replays every fixed example without trusting the saved pins
or changing the folder. Exit 0 confirms the demo, including expected findings;
exit 2 rejects altered or additional files. Use separate pins for other inputs.

Open `workloads/reversal/review/review.html`. Each example also has a machine-readable
`review/report.json` and three separate synthetic inputs with demonstration pins.

| Folder | Evidence to inspect | Replay exit |
| --- | --- | --- |
| `reversal` | +33 points overall, −7.5 at the common mix. Which cases went to each service? | 1 |
| `missing` | Five complex outcomes are missing. The common-mix difference could be −7.5 to +5. | 1 |
| `gap` | No complex cases went to the candidate. The common-mix difference is withheld, not zero. | 1 |
| `hidden-loss` | A three-point gain at the common mix hides a four-point loss on complex work. | 1 |
| `consistent` | Both workloads show a ten-point lead and no follow-up is missing. Not an approval. | 0 |

The preview links are for comparing synthetic examples. Local reports have no
links to a server or other packets. To regenerate those five linked pages locally,
use `preview --out workload-pages` instead of `demo --out workloads`.

## Replay with separate controls

Use synthetic, nonidentifying data only. The [pilot-flow assignment plan and
outcome ledger](PILOT_FLOW.md#3-prepare-two-separate-controls) are unchanged.
A third input fixes the workload classification for **all assigned units**, even
those omitted from the outcome ledger. Before seeing outcomes, specify how each
unit will be assigned to a workload using pre-service evidence. Keep the assignment
plan and classification file and their SHA-256 pins under separate review.
Independently retain the ledger pin on transfer. Digests do not establish when
classification happened or whether it was correct.

Here is the shape for a two-unit plan, not a usable plan fingerprint:

```json
{
  "strata_version": "aau-pilot-strata/1.0",
  "plan_sha256": "REPLACE_WITH_RETAINED_PLAN_SHA256",
  "groups": ["complex", "routine"],
  "membership": [
    {"unit_id": "unit-001", "group": "routine"},
    {"unit_id": "unit-002", "group": "complex"}
  ]
}
```

Use 1–20 sorted unique workload names, matching `[a-z][a-z0-9_-]{0,31}`.
Every declared workload must occur. Assign each plan ID exactly once, without
overlap, extra IDs, extra fields or omitted assignments. An absent arm in a
workload is valid evidence of a gap. A missing assignment classification is an
invalid input. Keep the original three UTF-8 JSON files (maximum 2,000,000 bytes
each); replay requires all three. Use ordinary files under nonlinked directories.

For an exact synthetic replay from the repository root in a POSIX shell:

```sh
cd workloads/reversal
plan_pin=$(python3 -c "import json; print(json.load(open('pins.json'))['plan'])")
ledger_pin=$(python3 -c "import json; print(json.load(open('pins.json'))['ledger'])")
strata_pin=$(python3 -c "import json; print(json.load(open('pins.json'))['strata'])")
python3 -I -B -S ../../harness/tools/pilot_strata.py create plan.json ledger.json strata.json \
  --plan-sha256 "$plan_pin" --ledger-sha256 "$ledger_pin" --strata-sha256 "$strata_pin" --out replay
python3 -I -B -S ../../harness/tools/pilot_strata.py verify plan.json ledger.json strata.json \
  --plan-sha256 "$plan_pin" --ledger-sha256 "$ledger_pin" --strata-sha256 "$strata_pin" --report replay
```

Run the two commands individually: **both return 1** for this valid reversal.
Do not use demo pins as evidence of independent custody. The verifier rebuilds
both output files and requires exact bytes and inventory. Use the same trusted
revision. Changed sources, mismatched pins, unknown groups or altered reports
give exit 2. Do not use partial output. New reports never replace old ones.

## What needs review?

Exit 1 retains every native pilot-flow warning, including crossover, nonuse and
missing follow-up. It also covers a missing arm, a reversal, or a lead not strictly
positive at the common mix or inside any workload. Exit 0 means no configured
flags, not adequate sample size or approval. Demo and preview return 0 when their
expected examples build, including examples requiring review.

The [calculation and sources](PILOT_STRATA_METHOD.md) explain why the mix uses all
original assignments. The output omits unit rows, but small counts, labels and
hashes can still be sensitive. Do not publish local reports without disclosure
review. For two separately evaluated coverage packets with an external target
weight grid, use the [fixed case-mix comparison](../harness/README.md#compare-changing-cohorts-with-a-fixed-case-mix)
instead. This checkout tool is for one pilot roster and its linked outcome ledger.
