# Can the same annual volume reverse a pricing decision?

[Open the two-month surge](https://immu4989.github.io/awesome-agentic-usecases/pilot-pricing/surge.html).
Both plans cover **300,000 cases in 12 months**. A flat charge of one
cent per case costs $3,000. The alternative costs $200 every month, including
months with no work. It covers 25,000 cases per month; unused capacity expires
and each extra case costs two cents.

| Monthly pattern | Unused cases | Excess cases | Alternative charge | Difference from flat |
| --- | ---: | ---: | ---: | ---: |
| 12 months at 25,000 | 0 | 0 | $2,400 | $600 less |
| 10 at 20,000, then 2 at 50,000 | 50,000 | 50,000 | $3,400 | $400 more |

The ten quiet months cannot offset the two peaks. Each peak month costs
$700 instead of $200. Ask for monthly volumes and confirm whether retries
count separately. These invented USD charges cover **one model-usage line**.
With the other declared costs held fixed, the surge changes the full scenario
from $368,000 to $368,400. Neither figure is a quote or measured savings.

## Reproduce the comparison

From a trusted checkout with Python 3.11 or newer, choose a new directory.
No package installation, network access or model calls are needed.

```sh
python3 -I -B -S harness/tools/pilot_pricing.py demo --out pricing
python3 -I -B -S harness/tools/pilot_pricing.py verify-demo pricing
```

Open `pricing/surge/review/review.html`. Inspect `pricing/surge/review/report.json` for
the arithmetic. The second command regenerates all five demonstrations and
checks the complete saved files without trusting their `pins.json`. A successful
demo replay returns 0 even when individual reviews flag a concern.

- `surge` and `even` both flag a possible price reversal. Only the surge costs more.
- `unknown-timing` keeps the possible range but withholds the selected schedule.
- `unknown-exit` retains the line comparison. Missing transition costs mean
  known subtotals are **not** complete totals.
- `fixed` keeps the surge but charges zero for overage. Timing no longer
  changes the bill. This is the only example with review exit 0.

## Where the price changes

Count excess **each month**: add up `max(monthly cases − allowance, 0)`.
Here the charge is $2,400 plus $0.02 times that count. At fixed total volume,
29,999 excess cases still cost less, 30,000 tie and 30,001 cost more.
In `thresholds`, `last_lower` and `first_higher` are strict boundaries;
`tie` is an inclusive pair. A missing boundary is not zero. If the flat charge
is unknown, the whole threshold comparison is unavailable.

With `N` cases, `M` months and allowance `A`, an even split uses the most
included capacity, `min(N, M × A)`. Concentrating everything in one month
uses the least, `min(N, A)`: either some month reaches the allowance or all
cases are included. Subtract each from `N` to bound excess. Moving one excess
case to a month with spare capacity reaches the next lower count, so there
are no gaps. Here the range is 0–275,000 excess cases, or $2,400–$7,900.
Those extremes assume no monthly throughput constraint; they are not forecasts.

## Replay with independent controls

Use the [cost plan and rate contracts](../harness/README.md#cost-plan-contract).
See `pricing/surge/terms.json` for the third input. It binds `plan_sha256`
and `rates_sha256` to the exact files. Select a `scenario_id` (here `expected`)
and a `cost_id` (here `model`) with category `model_usage` and driver `per_case`.
Replace only that charge. Keep all other cost assumptions the same.

Use `terms_version` = `aau-pilot-pricing/1.0`, `currency` = `USD`,
`rollover` = `false`, nonnegative decimal strings for `monthly_fee_usd`
and `overage_usd` (up to 12 whole digits and six fractional digits, no exponent),
and an integer `included_cases` from 0 to 1,000,000,000.
Supply `monthly_cases` as one nonnegative integer per month summing to the
scenario volume, or `null` if timing is unknown. Document `basis` (`synthetic`,
`quote` or `estimate`), `source_ref` (1–500 characters) and `assumptions`
(1–2,000 characters). Both must contain non-whitespace text. Sources are not fetched.

Use synthetic, nonidentifying files. Retain all three original byte hashes
independently. Set the shell variables below to those lowercase SHA-256
values, not hashes supplied alongside the files. Run each command separately:

```sh
python3 -I -B -S harness/tools/pilot_pricing.py create plan.json rates.json terms.json \
  --plan-sha256 "$plan_pin" --rates-sha256 "$rates_pin" --terms-sha256 "$terms_pin" --out review
python3 -I -B -S harness/tools/pilot_pricing.py verify plan.json rates.json terms.json \
  --plan-sha256 "$plan_pin" --rates-sha256 "$rates_pin" --terms-sha256 "$terms_pin" --report review
```

Exit 1 means an active rate or calendar is missing, timing can make either
charge strictly lower, or the selected alternative costs more. Exit 0 means no
configured flags, not approval. Exit 2 rejects invalid inputs, changed reports
or unsafe paths. Do not use partial output. Pins bind bytes, not authenticity.

## Why test timing?

[GAO’s AI acquisition review, p. 30](https://www.gao.gov/assets/gao-26-107859.pdf#page=34)
describes how anticipated use informed GSA’s pricing approach.
[GAO’s cost guide, chapter 11](https://www.gao.gov/assets/gao-20-195g.pdf#page=146)
identifies workload patterns as a cost driver to test.
[GSA and the FinOps Foundation’s cloud acquisition working group, p. 13](https://itvmo.gsa.gov/assets/files/2349_GPSSIT_CloudAcquisitions_b.pdf#page=13)
explain how fluctuating usage can fall below a cloud commitment. The example’s terms are
design assumptions, not federal requirements. Real comparisons also need
equivalent service quality, capacity, support, implementation and exit obligations.
