# One pilot, three questions

[Open a synthetic pilot brief](https://immu4989.github.io/awesome-agentic-usecases/pilot-brief/tradeoff.html).
One service has more requests fulfilled at day 30. Should a team expand it?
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

## Take the brief to a meeting

[Open the briefing kit and download the ZIP](https://immu4989.github.io/awesome-agentic-usecases/pilot-brief/).
It contains four linked reports, the synthetic inputs behind each one, and their
JSON and HTML reviews. There is no installer or executable code. Ask reviewers
to read the headline first, then compare cases 02 and 03: **what would you ask
the service team to check before expanding the pilot?**

**Read without Python.** Follow your organization's review process. Check the
ZIP against a digest obtained through a separately trusted channel before opening.
The accompanying `SHA256SUMS` is useful for transfer errors, not authentication.
After approval, unpack into a fresh folder and open `pilot-brief/START_HERE.html`.
Keep the folder together so relative links work. All four reports work offline.

**Record the revision.** Keep the source commit and ZIP digest shown together
on the download page. The publisher supplies the revision as a locator, not as
proof of identity. Verify the checkout separately through your approved process.

**Check without extracting the download.** From a trusted matching checkout with
Python 3.11+, put the original ZIP in the working directory or supply its path:

```sh
python3 -I -B -S harness/tools/pilot_brief_pack.py verify pilot-brief.zip
python3 -I -B -S harness/tools/pilot_brief_pack.py receive pilot-brief.zip --out meeting
python3 -I -B -S harness/tools/pilot_brief.py verify-demo meeting/evidence
```

`verify` writes nothing. Both ZIP commands regenerate the fixed teaching archive
from trusted fixtures and compare exact bytes. They do not parse the received ZIP,
trust a sidecar or execute received content. `receive` repeats the check and writes
only freshly generated files into a new folder. Open `meeting/START_HERE.html`
after success. The last command checks the saved evidence, not the landing page
or linked previews. Keep the original ZIP for a full replay.

Exit 0 means the requested operation succeeded, **not** that all four reviews
passed. Exit 2 rejects changed bytes, a different archive layout, unsafe paths or
an existing destination. Do not open partial output. Confirm the source revision
and transfer before trying again; a different revision can produce a different
archive. The comparison does not identify the sender or validate real events.

**Build your own copy.** Run
`python3 -I -B -S harness/tools/pilot_brief_pack.py build --out brief-site`.
Open `brief-site/index.html`. A publisher can supply `--source-commit` followed
by a full lowercase Git commit ID after checking the source tree. This labels
the download page only. It does not alter the ZIP or verify the revision.
Only the four fixed synthetic examples are packaged;
no folder of local pilot data is scanned or accepted.

## Reproduce from source

From a trusted checkout with Python 3.11+, no packages or network needed:

```sh
python3 -I -B -S harness/tools/pilot_brief.py demo --out briefs
python3 -I -B -S harness/tools/pilot_brief.py verify-demo briefs
```

The second command checks the whole saved demo without setting variables,
trusting its `pins.json` files or rewriting anything. It rebuilds the expected
synthetic inputs and both reports from the trusted checkout. It prints the
four individual review exits (1, 1, 1, 0) only after all examples match. Exit 0
means the demonstration reproduced; exit 2 rejects a change or extra file.
This shortcut is only for fixed demos. Use separate pins for other inputs.

Open `briefs/tradeoff/review/review.html`. Read each demonstration's
`review/report.json` for exact fractions, component flags and source pins.
Use new, local directories. To navigate all four linked pages offline, run
`python3 -I -B -S harness/tools/pilot_brief.py preview --out brief-pages`
and open `brief-pages/tradeoff.html`.

| Synthetic case | Deadline difference | Common-mix difference | Mean unfulfilled time difference | Replay exit |
| --- | --- | --- | --- | --- |
| `tradeoff` | +33 points | −7.5 points | +10.85 days | 1 |
| `partial` | +33 to +38 points | −7.5 to +5 points | +9.35 to +10.85 days | 1 |
| `placement` | +33 to +38 points | −7.5 to +1.25 points | +9.35 to +10.85 days | 1 |
| `consistent` | +10 points | +10 points | −6.22 days | 0 |

In `partial`, five complex candidate histories lack complete coverage. The
common-mix comparison is now uncertain, but the longer recorded duration persists
even under the most favorable missing-time assumption. In `consistent`, both
arms have the same workload mix and the candidate leads on both measures.

## Four out of five: would that be enough?

Compare [five missing complex outcomes](https://immu4989.github.io/awesome-agentic-usecases/pilot-brief/partial.html)
with [three complex and two routine](https://immu4989.github.io/awesome-agentic-usecases/pilot-brief/placement.html).
Both examples have five unknown **candidate** outcomes, but different requests
are missing. Imagine recovering all five and finding four fulfilled. The original-mix lead
would be **37 points** in either example. The common-mix result depends on which
workloads those four requests came from:

| Scenario | Complex fulfilled | Routine fulfilled | Common-mix difference |
| --- | ---: | ---: | ---: |
| All five unknowns were complex | 4 of 5 | None missing | +2.5 points |
| Mixed, with a routine request unfulfilled | 3 of 3 | 1 of 2 | +0.625 points |
| Mixed, with a complex request unfulfilled | 2 of 3 | 2 of 2 | −1.25 points |

Why? Each workload has half the weight. A complex outcome changes the candidate
rate by 1/20 of that half (2.5 points). A routine one changes it by 1/80 of
that half (0.625 points). From −7.5 points, three complex fulfillments only tie.
In the mixed case four successes **can** give a lead, but five are needed for a
lead **regardless of placement**. Check the gaps in both workloads, not just the
number of recovered records. Retain missing outcomes until evidence arrives.

### How to read the sensitivity results

The brief varies only the binary deadline outcome. It never fills in a service
history, changes the time estimate or clears a flag. A favorable hypothetical
outcome means a candidate success or a comparator failure, not a judgment that
an unfulfilled request is desirable. Every scenario resolves **all** unknown
outcomes, not just the favorable ones. A strict lead means a difference above zero.

In report version `aau-pilot-brief/1.1`, `sensitivity.original` and
`sensitivity.common_mix` give two counts: `possible_at` for the first placement
that can lead, and `guaranteed_at` for the first count where **every** placement
leads. Zero means the lead holds even in the worst case. A null threshold means
a lead is impossible; a null **comparison** means an assigned arm is absent in a
workload and the common mix is withheld. Replay older reports with their original checkout.

Start at the lowest difference. Each favorable change adds the workload weight
divided by that arm's assigned count in the workload (use one group of
weight 1 for the original mix). For a fixed count, the largest increments first
give the upper bound; the smallest first give the lower bound. Swapping a smaller
increment for a larger one cannot reduce the sum. Both extremes are attainable;
not every value between them is. The calculation uses exact fractions and
reports every count up to ten unknowns. For larger sets it retains the two
endpoints and the counts at and just before each threshold.

[Liublinska and Rubin, Figures 2–3](https://pmc.ncbi.nlm.nih.gov/articles/PMC4297215/)
distinguish a binary outcome difference from a significance test. This adaptation
asks only about the sign of a descriptive difference under two workload mixes.
It assigns no probabilities, estimates no causal effect and does not measure how
many records a reviewer should collect.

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
