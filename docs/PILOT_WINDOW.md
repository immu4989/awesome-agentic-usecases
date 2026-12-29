# Derive a pilot outcome from the whole follow-up window

`aau pilot-window` derives a binary service endpoint from supplied lifecycle logs,
then compares outcomes by original assignment using [pilot-flow](PILOT_FLOW.md).
Its fixed question is: **was the defined task fulfilled and not reopened at the
end of the assigned unit's follow-up window?** A closed ticket is not enough.

NYC311 explicitly distinguishes reported closure from actual fulfilment and warns
that average days to close is not the time to fulfil a request. That is a reason
to define the endpoint carefully, not to rename a `closed` field as `fulfilled`.
See the [NYC311 reporting definitions](https://www.nyc.gov/site/311reporting/faq/faq.page).
This tool accepts its own normalized inputs; it is **not a NYC311 importer**.

To practice distinguishing a valid negative result from incomplete evidence or
the wrong source, [prepare a separate worksheet and coordinator key](PILOT_EXERCISE.md).

## 1. Try the synthetic service records

No installation needed: compare [eventual versus on-time completion](https://immu4989.github.io/awesome-agentic-usecases/pilot-window/late-completion/review.html)
with [full follow-up](https://immu4989.github.io/awesome-agentic-usecases/pilot-window/complete/review.html).
Then move a reopening from [day 29](https://immu4989.github.io/awesome-agentic-usecases/pilot-window/reopened-before/review.html)
to [day 31](https://immu4989.github.io/awesome-agentic-usecases/pilot-window/reopened-after/review.html).
Each example links to its original-assignment comparison. Only synthetic HTML is published.

Use the current trusted checkout/build and the [full harness setup](https://github.com/immu4989/awesome-agentic-usecases/tree/main/harness).
Do not assume an older published wheel contains this command. Choose a new directory:

```sh
aau pilot-window demo --out service-examples
```

Open `service-examples/complete/review.html`, then compare the other reports.
All examples use a 30-day window; they do not describe real people or services.

| Example | What it demonstrates | Verification exit |
| --- | --- | --- |
| `complete` | Fully recorded candidate 3/4 versus comparator 2/4. | `0` |
| `late-completion` | Candidate fulfilments on days 10, 45 and 60 do not all count at day 30: 1/4 versus 2/4, despite a day-60 cutoff. | `1` |
| `reopened-before` | A day-29 reopening, available by day 35, undoes an earlier fulfilment at the day-30 endpoint. | `1` |
| `reopened-after` | Moving that reopening to day 31 leaves the day-30 endpoint unchanged. | `0` |
| `partial` | Incomplete follow-up cannot establish the final state, even with an early fulfilment. | `1` |
| `not-due` | A window that has not ended remains missing, not failure or early success. | `1` |
| `closed-only` | Administrative closure with unknown coverage leaves the endpoint missing. | `1` |
| `late-record` | A day-29 reopening available only on day 45 cannot support a known outcome at the day-40 cutoff. | `1` |

Demo creation returns `0` if it builds all eight examples correctly. Each example
has its own expected verification status. Generated `README.txt` supplies literal
replay commands; `controls.json` contains `plan_sha256`, `window_sha256` and
`records_sha256` keyed by example name. For a POSIX-shell replay:

```sh
plan_pin=$(python -c "import json; print(json.load(open('service-examples/controls.json'))['late-record']['plan_sha256'])")
window_pin=$(python -c "import json; print(json.load(open('service-examples/controls.json'))['late-record']['window_sha256'])")
records_pin=$(python -c "import json; print(json.load(open('service-examples/controls.json'))['late-record']['records_sha256'])")
aau pilot-window verify service-examples/late-record --plan-sha256 "$plan_pin" --window-sha256 "$window_pin" --records-sha256 "$records_pin"
```

Expect exit `1`. These generated controls are teaching conveniences, not independent
controls for a real delivery. In a configured local environment,
`python -m aau_harness.catalog_cli` can replace `aau`.

## 2. Separate the endpoint clock from the recording clock

For each assigned unit, the deadline is `start_s + follow_up_days * 86400`.
The deadline is inclusive: a substantive transition exactly at that instant counts.
The endpoint can be known only when the cutoff has reached the deadline and the
log affirmatively covers the full window for the exact task and relevant channels.

- `occurred_s` says when the supplied event happened. `available_s` says when its
  record was available. Neither timestamp is authenticated by this tool.
- A fulfilment that occurred before the deadline but was recorded later can count
  once available at the cutoff, with complete window coverage. A fulfilment that
  occurred after the deadline cannot rescue that earlier endpoint.
- A relevant event unavailable at the cutoff leaves the outcome missing. The
  presence of its later record in the supplied file must not silently improve or
  worsen what could be established at the declared cutoff.
- Partial, unknown, short or unavailable coverage, an omitted unit, or a contradictory
  in-window timeline leaves the outcome missing. Early fulfilment alone cannot rule
  out a later in-window reopening.
- With complete, available follow-up, `fulfilled → reopened → fulfilled` ends in
  success; `fulfilled → reopened` ends in failure. Substantive transitions must
  alternate and have strictly increasing occurrence times inside the window.
- A complete window without fulfilment is failure, not missing. `closed` and
  `transferred` are administrative records, not fulfilment evidence. Events after
  the deadline do not change the earlier endpoint; success is not a claim of
  permanent resolution.

Event time and the time data become available are different concepts; late data
can change a window's interpretation. The [Apache Beam guide on watermarks and
late data](https://beam.apache.org/documentation/programming-guide/#watermarks-and-late-data)
explains that distinction. This reviewer is a bounded offline calculation, not a
streaming system, and its completeness declarations are supplied claims.

## 3. Pin the assignment, window and records separately

Use a [pilot-flow plan](PILOT_FLOW.md#3-prepare-two-separate-controls), restricted here
to at most **500 assigned units**, with both arms present. Keep the original arm
even for crossover or nonuse. The plan binds a common outcome-definition digest
and a follow-up of 1–3,650 whole days. Keep the definition separately; the reviewer
does not read it or decide whether the task is a meaningful service outcome.

`WINDOW.json` has exactly this shape; replace digest placeholders before use:

```json
{
  "window_version": "aau-pilot-window/1.0",
  "plan_sha256": "REPLACE_WITH_EXACT_PLAN_SHA256",
  "endpoint": "fulfilled_not_reopened",
  "cutoff_s": 3456000,
  "starts": [
    {"unit_id": "u01", "start_s": 0},
    {"unit_id": "u02", "start_s": 0}
  ]
}
```

List every plan assignment exactly once in `starts`, with `start_s <= cutoff_s`.
`RECORDS.json` contains at most one snapshot per unit; omitted units remain missing:

```json
{
  "records_version": "aau-pilot-records/1.0",
  "window_sha256": "REPLACE_WITH_EXACT_WINDOW_SHA256",
  "records": [{
    "unit_id": "u01",
    "received": "candidate",
    "coverage": "complete",
    "through_s": 2592000,
    "available_s": 3024000,
    "events": [{"kind": "fulfilled", "occurred_s": 1728000, "available_s": 1814400}]
  }]
}
```

This illustration records one fulfilment on day 20, with a complete day-30 window
available by day 35 and a day-40 cutoff. `u02` is deliberately omitted, not successful.

`received` is `candidate`, `comparator`, `none` or `unknown`; it does not change
assignment or determine the endpoint. `none` is explicit nonuse, not an inference
from silence. `coverage` is `complete`, `partial` or `unknown`; `through_s` is an
integer except that it must be `null` for `unknown`. Completeness must concern the
defined task across relevant channels, not merely the presence of one route's logs.

All clocks are integer seconds on one consistent supplied timeline, from 0 through
253402300799, including calculated deadlines. Known coverage must satisfy
`start_s <= through_s <=` snapshot `available_s`. Snapshot availability may not
precede the assigned start, even when coverage is unknown. Each event must satisfy
`start_s <= occurred_s <= available_s`. Supply substantive events in occurrence
order; the reviewer does not repair them by sorting. There are at most 3,000 events
total and 100 per snapshot. Event kinds
are exactly `fulfilled`, `reopened`, `closed`, `transferred`. Do not add personal
information, free-text case notes, extra fields or guessed event mappings.

Retain all three exact-byte SHA-256 values independently: the assignment and window
controls before examining outcomes, and the records control at transfer. Each pin
is 64 lowercase hexadecimal characters. A same-delivery checksum alone does not
establish an independently agreed input. Substitute your retained values:

```sh
plan_pin='REPLACE_WITH_INDEPENDENT_PLAN_SHA256'
window_pin='REPLACE_WITH_INDEPENDENT_WINDOW_SHA256'
records_pin='REPLACE_WITH_INDEPENDENT_RECORDS_SHA256'
aau pilot-window create PLAN.json WINDOW.json RECORDS.json --plan-sha256 "$plan_pin" --window-sha256 "$window_pin" --records-sha256 "$records_pin" --out service-review
aau pilot-window verify service-review --plan-sha256 "$plan_pin" --window-sha256 "$window_pin" --records-sha256 "$records_pin"
```

The packet retains root `window.json`, `records.json`, `report.json`, `review.html`
and `manifest.json`. The nested `comparison/` contains the original `plan.json`,
derived `ledger.json` and native pilot-flow review. Verification recomputes the
derivation and comparison with the matching trusted implementation. Retain the
whole packet under approved access controls; keep the independent pins separately. Existing
output directories are refused rather than overwritten.

## Interpret the result, not just the exit code

Exit `0` means no configured review flags, not approval. Exit `1` preserves a valid
review with unresolved derivation or comparison findings; do not hide missing
outcomes or drop units to clear it. Exit `2` rejects invalid controls, structure or
changed evidence. Do not use an unverified output after rejection.

Use synthetic, non-personal records first. Full inputs remain in the packet; IDs,
times, hashes and small counts may still identify people. This is not anonymization,
authorization to collect or share data, or permission to act on a service request.
No source is contacted and no case is changed.

The result is conditional on supplied scope, completeness and truthful timestamps.
It does not establish actual fulfilment quality, random assignment, causation,
population representativeness, legal timeliness or deployment suitability. A record
export containing only closed/open ticket status may simply be insufficient. Do
not invent fulfilment or full coverage to make it fit. Neither cited source endorses
this project or defines the endpoint for your organization.
