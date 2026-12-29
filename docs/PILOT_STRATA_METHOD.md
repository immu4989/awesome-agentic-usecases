# Compare pilot arms without hiding their workload mix

A pooled result can favor the candidate even when it performs worse within every
workload stratum. This review keeps the original assigned population, shows each
stratum, and applies the same reference mixture to both arms. The synthetic
strata are **routine** and **complex** tasks, not personal or protected attributes.

## A reversal worth inspecting

All outcomes in this example are recorded:

| Workload | Candidate successes / assigned | Comparator successes / assigned |
| --- | --- | --- |
| Routine | 72/80 = 90% | 19/20 = 95% |
| Complex | 4/20 = 20% | 24/80 = 30% |
| Raw total | 76/100 = 76% | 43/100 = 43% |

The candidate has more routine tasks. Its raw advantage is 33 percentage points,
despite lower success within both strata. Across both arms, 100 assignments are
routine and 100 complex. Applying that common 50/50 mixture gives candidate
`0.5 × 90% + 0.5 × 20% = 55%` and comparator
`0.5 × 95% + 0.5 × 30% = 62.5%`: a difference of **−7.5 percentage points**.

Neither summary replaces the other. The raw rate describes the actual assignment
mix; the standardized value is a common-mix index. CDC/NCHS explains direct
standardization as applying stratum-specific rates to a standard distribution,
and cautions that adjusted rates are indexes rather than actual risks. We borrow
that weighting principle, not its health-population standard or study assumptions.
[CDC/NCHS direct standardization](https://www.cdc.gov/nchs/hus/sources-definitions/age-adjustment.htm)

## Use all assignments to fix the weights

For stratum `s`, let `N_candidate,s` and `N_comparator,s` count assignments,
including units without outcomes. Use the pooled all-assigned weight:

`w_s = (N_candidate,s + N_comparator,s) / total assignments across both arms`.

The weights sum to one and apply identically to both arms. They are not necessarily
equal across strata or equivalent to giving each arm equal weight. Do not recalculate
them from completed cases, service uptake, successes or the smaller arm. Retain
original assignment through crossover and nonuse.

Within each arm-stratum cell, let `S` be known successes, `U` missing outcomes and
`N` all assignments. Its success bounds are `S/N` to `(S+U)/N`. Standardized arm
bounds are the weighted sums of those lower and upper endpoints. Candidate-minus-
comparator bounds subtract comparator upper from candidate lower, and comparator
lower from candidate upper.

Now replace five candidate complex failures with missing outcomes: four successes,
eleven failures and five missing among twenty assigned. That cell spans 20%–45%.
The candidate standardized range becomes 55%–67.5%, so the difference spans
**−7.5 to +5 percentage points**. The 50/50 weights do not change. A complete-case
rate of 4/15 would instead exclude the unresolved assignments and hide this range.

These are missing-outcome bounds, not confidence intervals. Describe a definite
reversal only when raw and standardized comparisons have opposite definite signs.
An interval containing zero is uncertain, not an established reversal. Use exact
values for decisions; rounded displays can conceal a small difference or a tie.

## Withhold when an assigned stratum lacks an arm

If a stratum contains assignments but none from one arm, this review withholds the
standardized comparison. There is no assigned cohort rate for that arm-stratum.
Do not invent zero successes, borrow another stratum's rate, or drop the stratum
and renormalize: each changes the question. Preserve raw results, weights, cell
counts and the reason for withholding.

This differs from an existing arm-stratum whose outcomes are all missing: its
assigned denominator exists and its outcome bounds are 0%–100%. It is unknown,
not an empty arm. Require one predeclared stratum per assigned unit; overlapping
groups double-count, and omitting unclassified units shrinks the population.

## Freeze scope and retain limitations

Define routine/complex workload rules before examining outcomes, using information
not caused by the candidate's service. Preserve the assignment census, endpoint,
follow-up and classification controls. Outcome-dependent regrouping or selecting
favorable weights can manufacture improvement. OMB recommends pre-specification
and transparent explanation of changes and limitations.
[OMB M-20-12](https://www.whitehouse.gov/wp-content/uploads/2020/03/M-20-12.pdf#page=17)

Report counts and missingness beside every rate. Tiny cells can have exact cohort
arithmetic without supporting reliable population conclusions. Keep potentially
identifying small-group records local; synthetic workload labels are not privacy
protection. Do not silently merge or suppress cells inside the calculation to
improve its appearance. Any shareable summary needs separate disclosure review.

NIST notes that context and subgroup differences matter when measuring impacts.
Showing workload strata addresses only this narrow comparison, not all affected
groups or harms. [NIST AI RMF 1.0, risk measurement](https://airc.nist.gov/airmf-resources/airmf/1-sec-risk/)
Standardization does not establish random assignment, comparable cases within
strata, authentic outcomes, causal benefit, fairness, representativeness, adoption
or approval. None of these sources endorses this tool.
