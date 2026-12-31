# What changed between two trial snapshots?

A replacement can move a critical finding to a different case without changing
the score. Compare two frozen sets of returns from **one original
[trial series](TRIAL_REVIEW.md)** before closing an investigation.

## Try three synthetic comparisons

From the root of a trusted checkout, use a new output directory:

```sh
python3 -I -B -S federal-pilot-kit/tools/trial_delta.py demo --out teaching
python3 -I -B -S federal-pilot-kit/tools/trial_delta.py verify-demo teaching
```

Open `teaching/replaced/review/review.txt` first. Each example contains
`series/`, `before/`, `after/` and `review/{review.txt,report.json,provenance.nt}`.
All three keep four cases across three runs: **12 planned slots**.

[Trace the inputs in an RDF graph](TRIAL_PROVENANCE.md) to see which files
the two inventories share and which expected runs are absent. Verification
also regenerates the graph and compares its exact bytes.

| Example | What differs in `run-02.json`? | What to investigate |
| --- | --- | --- |
| `late` | A previously absent return fills four slots and reveals another critical authority failure. | Review the adverse-action case, not just the improved coverage. |
| `replaced` | Both snapshots score **10/12**. Two authority flags flip: adverse action now matches; eligibility now fails. | Keep the original adverse-action finding and reconcile both changes. |
| `withdrawn` | The reverse of `late`: four observations disappear. | Recover the return. Losing a record does not resolve its finding. |

## Freeze and pin each inventory

Keep the original `series/` and its separately retained `series_sha256` as
`series_pin`. Never regenerate the series. Preserve both return folders
unchanged, including absent files. Inspect each when you freeze it:

```sh
python3 -I -B -S federal-pilot-kit/tools/trial_review.py inspect-returns series before \
  --series-sha256 "$series_pin"
python3 -I -B -S federal-pilot-kit/tools/trial_review.py inspect-returns series after \
  --series-sha256 "$series_pin"
```

Check each inventory against its delivery record. Retain the two printed
`returns_sha256` values independently as `before_pin` and `after_pin`.
Do not replace an earlier pin with one computed from a changed folder.

## Compare and reproduce

Run separately. Use a fresh `review/` outside the input folders.

```sh
python3 -I -B -S federal-pilot-kit/tools/trial_delta.py compare series before after \
  --series-sha256 "$series_pin" --before-sha256 "$before_pin" --after-sha256 "$after_pin" --out review
python3 -I -B -S federal-pilot-kit/tools/trial_delta.py verify series before after \
  --series-sha256 "$series_pin" --before-sha256 "$before_pin" --after-sha256 "$after_pin" --report review
```

For both commands, **0** means unchanged returns and no trial findings.
**1** means a finding in either snapshot or a file arriving, changing or
disappearing. A reproduced finding still returns 1. **2** means rejection:
stop and check inputs, pins and paths.

“Before” and “after” are labels you supply. The comparison establishes
neither chronology nor which account is true. Record the resolution and
any corrective action separately, consistent with the traceability principle
in [GAO’s AI Accountability Framework §4.3](https://www.gao.gov/assets/gao-21-519sp.pdf#page=66).
