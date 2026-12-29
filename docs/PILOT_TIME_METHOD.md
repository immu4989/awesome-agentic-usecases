# Measure recorded unfulfilled time alongside the deadline outcome

This synthetic measure asks how many seconds an assigned task is recorded as
unfulfilled during its fixed follow-up window. It complements, rather than
replaces, the [pilot-window deadline endpoint](PILOT_WINDOW.md).

NYC311 warns that reported closure and average days to close do not establish
actual fulfilment time. Accordingly, `closed` and `transferred` never establish
service fulfilment here. This is a modelling distinction, not a NYC311 integration
or a policy requirement. See the [official reporting definitions](https://www.nyc.gov/site/311reporting/faq/faq.page).

## Count intervals, not just the final state

Declare the start, deadline and observation cutoff before interpreting results.
Measure integer seconds over `[start, due)`: include the start, exclude the
deadline, and begin in the unfulfilled state. Each valid `fulfilled` transition
ends an unfulfilled interval; each `reopened` transition starts another. Sum all
such intervals, including any unfinished interval ending at the deadline.
Repeated fulfilment/reopening cycles therefore matter.

With complete records over 30 days, task A fulfilled on day 2 and never reopened
has 172,800 unfulfilled seconds. Task B fulfilled on day 2, reopened on day 3 and
fulfilled again on day 29 has `(2 + 26) × 86,400 = 2,419,200` seconds. Both succeed
at the deadline, but their recorded unfulfilled time differs by 26 days.

The point endpoint remains inclusive: fulfilment exactly at the deadline can
establish success without reducing preceding unfulfilled time. Reopening exactly
then can establish failure while adding zero seconds within this window.

## Keep unavailable evidence and assigned units visible

Occurrence time is not availability time. The [Apache Beam programming guide](https://beam.apache.org/documentation/programming-guide/#watermarks-and-late-data)
explains why events can arrive after their event-time window. Here the declared
cutoff determines usable evidence; timestamps and completeness are supplied,
not authenticated.

If the native endpoint is missing because follow-up is immature, omitted,
partial, unknown, unavailable, too short or contradictory, assign the entire
conservative interval `[0, due − start]`. Do this even when a partial record shows
early fulfilment. This deliberately does not tighten bounds from a known prefix.
Never substitute zero or exclude that unit.

Sum unit bounds and divide by **all originally assigned units in each arm**,
including crossover and nonuse. Report seconds, missing counts and deadline
outcomes together. These are recording-uncertainty bounds, not confidence intervals.

## Interpret narrowly

GAO's [2025 administrative-burden review](https://www.gao.gov/products/gao-25-107239)
describes learning, compliance and psychological costs. This calculation measures
none of those costs or claimant effort. Nor is it actual waiting time, time to
first fulfilment, a causal effect, a compliance determination or an SLA estimate.
Synthetic agreement establishes reproducible arithmetic, not truthful service
logs, representative performance or public benefit. Use no personal data.
