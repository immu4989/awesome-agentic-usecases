# How long did a request stay unfulfilled?

[Open the reopened-request comparison](https://immu4989.github.io/awesome-agentic-usecases/pilot-time/reopened.html).
The candidate finishes **4 of 4** requests fulfilled, versus **3 of 4** for the
comparator. Yet the candidate averages 15.5 days recorded unfulfilled, versus
10.5 days. A deadline-only score hides that five-day difference.

Choose **No reopening**. The deadline score stays the same, but the candidate
mean falls to nine days. One case accounts for the entire change: it was first
fulfilled on day 2, reopened on day 3 and fulfilled again on day 29. It accumulated
2 + 26 = 28 unfulfilled days instead of two.

These examples are synthetic. Time in a recorded state is not actual waiting
time, effort spent by a person or evidence that a service improved.

## Reproduce without installing packages

Use an approved Python 3.11+ interpreter from a trusted checkout. Choose a new
directory and run from the repository root:

```sh
python3 -I -B -S harness/tools/pilot_time.py demo --out service-time
python3 -I -B -S harness/tools/pilot_time.py verify-demo service-time
```

The second command replays all five fixed examples without trusting saved pins
or changing the directory. Exit 0 confirms the demo, including its flagged
findings. Exit 2 rejects a changed or extra file. Use separate pins for other inputs.

Open `service-time/reopened/review/review.html`. The five reports retain every
original assignment. For offline navigation across the five examples, use
`preview --out timing-pages` instead and open `timing-pages/reopened.html`.

| Example | Fulfilled at deadline, candidate minus comparator | Mean unfulfilled days, candidate minus comparator | Replay |
| --- | --- | --- | --- |
| `reopened` | +25 points | +5, longer | 1 |
| `continuous` | +25 points | −1.5, shorter | 0 |
| `partial` | 0 to +25 points | −2 to +5.5 | 1 |
| `at-deadline` | 0 points | −1.5, shorter | 1 |
| `after-deadline` | +25 points | −1.5, shorter | 0 |

A positive difference favors the candidate for fulfillment, but **not** for
unfulfilled time. Moving a reopening from the exact deadline to one second
later changes the endpoint without changing the measured duration.
[Read the method and limits](PILOT_TIME_METHOD.md).

## Use the original pilot-window evidence

Use the [existing three source formats](PILOT_WINDOW.md#3-pin-the-assignment-window-and-records-separately).
Retain the exact plan and window before inspecting outcomes, and independently
retain the records digest at transfer. Keep the same trusted revision for replay.
The tool rebuilds the endpoint from those sources. It does not accept a summary
as a substitute. Use synthetic data only.

The example below assumes a native `pilot-window` packet at `packet/` and the
three previously retained, lowercase SHA-256 values in shell variables.
For a synthetic demo instead, all three files are together under
`service-time/reopened/`; its `pins.json` supplies demonstration values
(`plan`, `window`, `records`), not independent custody.

```sh
python3 -I -B -S harness/tools/pilot_time.py create \
  packet/comparison/plan.json packet/window.json packet/records.json \
  --plan-sha256 "$plan_pin" --window-sha256 "$window_pin" --records-sha256 "$records_pin" \
  --out time-review

python3 -I -B -S harness/tools/pilot_time.py verify \
  packet/comparison/plan.json packet/window.json packet/records.json \
  --plan-sha256 "$plan_pin" --window-sha256 "$window_pin" --records-sha256 "$records_pin" \
  --report time-review
```

Use ordinary files under nonlinked directories. The new directory contains
`report.json` with exact seconds and fractional means, plus script-free
`review.html`. Verify regenerates both files and compares their exact bytes and
inventory. It does not verify other files in the original packet. Preserve and
verify that packet separately. Plan row numbers can be linked back to cases:
keep all reports local pending disclosure review.

- **0**: no configured flags. The endpoint lead and shorter mean duration both
  hold over the supplied bounds. This is not approval.
- **1**: a valid review with findings. Every native endpoint flag remains, even
  when durations look better. A tie, longer time or uncertain time is flagged.
- **2**: malformed or changed sources, wrong pins, changed report or unsafe
  output location. Do not rely on partial output.

Demo and preview exit 0 when the expected examples build, including flagged cases.
