# Review validation exposure before interpreting grader results

`aau exposure-review` checks every current validation item against current calibration items
and declared historical inventories. It compares declared evidence fingerprints and family IDs,
not item names, semantic similarity or model behavior. No judgments, reference labels, transcripts
or model weights are supplied or inspected; original evidence bytes are not verified here.

[NIST AITE](https://pages.nist.gov/ai-technology-evaluation/) uses blind data in a sequestered
testbed to reduce train/test contamination risk. This local review provides neither that protected
environment nor assurance that a model never encountered an item. The engineering motivation is
to make known exposure and missing records visible, not to claim NIST endorsement or equivalence.
[scikit-learn's grouped-data guidance](https://scikit-learn.org/stable/modules/cross_validation.html#cross-validation-iterators-for-grouped-data)
explains that dependent samples can violate independence assumptions and keeps groups out of
both training and testing in the same split. A family register supports reviewing analogous
dependencies here; the tool does not run cross-validation, discover families or prove independence.

## Set independent receiving controls

- Have the receiving team identify relevant public releases, development/calibration inventories
  and prior evaluations before interpreting current results. Keep access/use records separately;
  the tool cannot establish their completeness, chronology or actual training use.
- Define families from reviewed provenance: variants of one source case, shared templates or other
  dependency units. Renaming an item or editing its bytes must not automatically create a new
  independent family. Do not assign convenient singleton families just to remove review flags.
- Pin the exact current and historical native `aau-grader-review-plan/1.0` JSON bytes, then retain
  the exposure plan's own SHA-256 independently. Supplier-provided hashes alone are not approval.

The exposure plan has exactly this shape; replace placeholders with lowercase 64-character hashes:

```json
{
  "plan_version": "aau-exposure-plan/1.0",
  "current_plan_sha256": "CURRENT_PLAN_SHA256",
  "history": [
    {"slot": "public-v1", "use": "public", "plan_sha256": "HISTORY_PLAN_SHA256"}
  ],
  "families": [
    {"evidence_sha256": "EVIDENCE_SHA256", "family": "service-template-a"}
  ]
}
```

Declare 1–8 history slots, each with `use` equal to `public`, `development` or `prior_evaluation`.
Supply each expected native plan as `history/<slot>.json`; do not supply a grader packet or labels.
Declare one family mapping per distinct evidence fingerprint across current and historical plans:
the same fingerprint appearing in several plans is mapped once, not once per occurrence.
Missing history and missing family assignments remain unknown; never delete required slots to
make the comparison appear separated. Native plans retain their own item and split constraints.

## Try the synthetic contrasts, then replay authorized plans

Use the current trusted checkout/local wheel; choose new output locations:

```bash
aau exposure-review demo --out /tmp/exposure-examples
aau exposure-review create approved-exposure-plan.json current-grader-plan.json history \
  --plan-sha256 "$APPROVED_EXPOSURE_PLAN_SHA256" --out exposure-packet
aau exposure-review verify exposure-packet --plan-sha256 "$APPROVED_EXPOSURE_PLAN_SHA256"
```

Only `separated` has individual exit **0**. The other six demonstrations return **1**:
`renamed-copy` retains exact reuse despite a new item name; `related-variant` retains a shared
declared family despite different fingerprints; `calibration-relative` links validation to current
calibration; `missing-history` and `unknown-family` preserve unavailable evidence; `prior-validation`
retains earlier evaluation exposure rather than treating the earlier split label as perpetual secrecy.
The demo command creates all seven constructed contrasts; it does not demonstrate real evaluation.

Exit **0** means no declared overlap or coverage gap under the supplied controls, not contamination-free
data. Exit **1** means overlap or unresolved evidence needs review. Exit **2** rejects bad pins,
duplicate/invalid inputs, invalid native plans or failed replay; do not weaken controls to obtain zero.
Read every validation item's findings, not just the exit code. A fresh hash is not proof of novelty;
an overlap is not proof a model trained on it. Keep held-out access controls and qualified review
separate, and record further use before reusing an evaluation. No model, supplied code or network runs.
Plans, family IDs and fingerprints can reveal or link sensitive material: use nonidentifying IDs,
retain outputs privately and review disclosure authority. No sanitization, scientific validity,
independent evaluation, security certification, population inference or deployment approval is granted.
