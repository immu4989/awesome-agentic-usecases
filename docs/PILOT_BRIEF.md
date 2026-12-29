# One pilot, three questions

[Open a synthetic pilot brief](https://immu4989.github.io/awesome-agentic-usecases/pilot-brief/tradeoff.html).
One service finishes more requests fulfilled at day 30. Should a team expand it?
Before drawing that conclusion, use **the same records** to ask:

1. What happened to everyone originally assigned? The candidate has 76 of 100
   requests fulfilled at day 30, the comparator 43 of 100. **+33 percentage points.**
2. Who received the easier workload? The candidate trails within both routine and
   complex work. At a shared 50/50 workload mix the difference is **−7.5 points**.
3. How long were requests recorded as unfulfilled? At the original mix, the
   candidate averages 29.24 days versus 18.39 days. **10.85 more days**, not fewer.

These are different questions, not votes. Only the second comparison changes the
mix. More time in the recorded state is not proof of greater applicant effort.
The records cannot explain why an arm received easier work or establish impact.

## Reproduce from source

From a trusted checkout with Python 3.11+, no packages or network needed:

```sh
python3 -I -B -S harness/tools/pilot_brief.py demo --out briefs
python3 -I -B -S harness/tools/pilot_brief.py verify-demo briefs
```

The second command checks the whole saved demo without setting variables,
trusting its `pins.json` files or rewriting anything. It rebuilds the expected
synthetic inputs and both reports from the trusted checkout. It prints the
three individual review exits (1, 1, 0) only after all examples match. Exit 0
means the demonstration reproduced; exit 2 rejects a change or extra file.
This shortcut is only for fixed demos. Use separate pins for other inputs.

Open `briefs/tradeoff/review/review.html`. Read each demonstration's
`review/report.json` for exact fractions, component flags and source pins.
Use new, local directories. To navigate all three linked pages offline, run
`python3 -I -B -S harness/tools/pilot_brief.py preview --out brief-pages`
and open `brief-pages/tradeoff.html`.

| Synthetic case | Deadline difference | Common-mix difference | Mean unfulfilled time difference | Replay exit |
| --- | --- | --- | --- | --- |
| `tradeoff` | +33 points | −7.5 points | +10.85 days | 1 |
| `partial` | +33 to +38 points | −7.5 to +5 points | +9.35 to +10.85 days | 1 |
| `consistent` | +10 points | +10 points | −6.22 days | 0 |

In `partial`, five complex candidate histories lack complete coverage. The
common-mix comparison is now uncertain, but the longer recorded duration persists
even under the most favorable missing-time assumption. In `consistent`, both
arms have the same workload mix and the candidate leads on both measures.

## Four controls, no substituted summary

Use only synthetic, nonidentifying inputs. Keep the [plan, window and event
records](PILOT_WINDOW.md#3-pin-the-assignment-window-and-records-separately)
plus the [workload classification](PILOT_STRATA.md#replay-with-separate-controls).
Retain exact-byte SHA-256 controls for the plan, window and classification before
outcomes are known, and the records digest separately at transfer. The demo's
`pins.json` contains teaching values, not independent controls. For a new replay
with your own separately retained lowercase digests:

```sh
python3 -I -B -S harness/tools/pilot_brief.py create plan.json window.json records.json strata.json \
  --plan-sha256 "$plan_pin" --window-sha256 "$window_pin" \
  --records-sha256 "$records_pin" --strata-sha256 "$strata_pin" --out review

python3 -I -B -S harness/tools/pilot_brief.py verify plan.json window.json records.json strata.json \
  --plan-sha256 "$plan_pin" --window-sha256 "$window_pin" \
  --records-sha256 "$records_pin" --strata-sha256 "$strata_pin" --report review
```

The tool rebuilds the deadline ledger from event history, feeds those exact
bytes to the workload review and checks that both analyses agree on the assignment
counts, missing outcomes, endpoint contrast and native flags. It does not accept
a separately supplied ledger or a prior score. Its report retains the derived
ledger digest. Replay regenerates both report files from the four inputs and
requires an exact match, including the file inventory. Keep the matching trusted
checkout. Small counts, labels and hashes can disclose information; review any
proposed sharing separately.

Exit 1 retains findings from **either** [workload](PILOT_STRATA_METHOD.md)
or [duration](PILOT_TIME_METHOD.md) review. Exit 0 means no configured flags,
not a recommendation or authorization. Exit 2 rejects invalid inputs, an unsafe
destination or a changed report. Do not use partial output. Demo and preview
return 0 on successful construction, including flagged examples.

## Decide what matters before seeing results

Write down the primary outcome, secondary questions and what would trigger
further review. Keep unintended effects visible even when the primary outcome
looks favorable. The [WWC handbook, chapter III](https://ies.ed.gov/ncee/wwc/Docs/referenceresources/Final_WWC-HandbookVer5.0-0-508.pdf#page=42)
discusses assignment integrity and group composition. [ACF's reporting guide,
printed page 7](https://acf.gov/sites/default/files/documents/opre/A%20Guide%20to%20Writing%20High-Quality%20Evaluation%20Reports%20.pdf#page=13)
distinguishes primary, secondary and exploratory questions. Those principles
inform this design, not a requirement to use these measures or evidence that an
agency uses this tool.
