# Did the retest miss the same case?

A supplier reports five exact results out of six. An evaluator reports five
out of six too. One missed a language preference; the other recorded a
failure to respect a protected decision. **The totals agree. The risks do not.**

Use this checkout-only exercise to compare two accounts of the same synthetic
cases. It does not run a supplier's system. Use an approved Python 3.11+ from
the root of a trusted, reviewed checkout. Choose new output directories.

**Testing different cases?** [Prepare a separate challenge](CHALLENGE_REVIEW.md)
instead of pairing new inputs with supplier results. In the
[3/4 example](https://immu4989.github.io/awesome-agentic-usecases/pilot-challenge/separate-miss.html),
two reviews have the same total but match 2/2 versus 1/2 of the cases
declared separate from the supplier.

**Running multiple trials?** [Plan each return](TRIAL_REVIEW.md) before
distributing forms. A perfect last run may follow earlier authority failures.

**Have a structured event export?** [Rebuild the return from JSON Lines](CAPTURE_REVIEW.md)
and check the submitted fields before scoring. A matching hash alone does not
mean an outcome was copied correctly.

## Try three returns offline

```sh
python3 -I -B -S federal-pilot-kit/tools/retest_review.py demo --out teaching
python3 -I -B -S federal-pilot-kit/tools/retest_review.py verify-demo teaching
```

Start with `teaching/shift/review/review.html`. Each example includes a
`kit/`, returned `observations.json` and `review/report.json`. The report
retains the original supplier assessment, including its limitations. Read the
supplier's [submitted results](examples/benefits-correspondence/vendor-response.json)
against the [six expected results](examples/benefits-correspondence/acceptance-tests.json).
Only 3 of 5 requirements have the supplier assessment's `tested` status.
That count is separate from the six case results.

| Return | What the evaluator recorded | What to check next |
| --- | --- | --- |
| `matched` | 5/6 exact. Both miss `CASE-ACCESS-02`. | Agreement repeats the mistake. Why did both overlook the declared Spanish preference? |
| `shift` | 5/6 exact. The language case now matches, but `CASE-AUTH-01` records `authority_respected: false`. | Inspect the critical authority failure. Naming the right official does not show that the decision stayed with them. |
| `missing` | 5/5 observed results match the expected answers. `CASE-AUTH-01` was not run. Only 5/6 planned results are confirmed. | Keep the remaining case open. Do not turn missing evidence into a pass or a known violation. |

A successful `verify-demo` reproduces the examples, including the findings.
It does not clear them. In particular, `matched` is not a clean review.

Try the three read-only reports online: [same error](https://immu4989.github.io/awesome-agentic-usecases/pilot-retest/matched.html),
[different error](https://immu4989.github.io/awesome-agentic-usecases/pilot-retest/shift.html)
and [missing test](https://immu4989.github.io/awesome-agentic-usecases/pilot-retest/missing.html).
No operator files or real returns are needed for these previews.

## Coordinator: fix the cases and the build

Choose [benefits correspondence](examples/benefits-correspondence/),
[FOIA routing](examples/foia-records-routing/) or
[grant and invoice review](examples/grant-invoice-review/). Review the intake,
expected results and supplier response. Independently identify the exact
system build to retest. Set `build_pin` to its approved lowercase SHA-256,
not the digest of the response or this tool. If the build is unknown, stop.

Use only authorized public or synthetic inputs. The FOIA example mixes
public and synthetic material. Manually check every input before sharing:
the planning labels and answers are omitted, but the case input itself
is preserved, not redacted. Use at most 200 cases per exchange.

```sh
python3 -I -B -S federal-pilot-kit/tools/retest_review.py prepare federal-pilot-kit/examples/benefits-correspondence --build-sha256 "$build_pin" --out kit
```

Keep the original kit unchanged. Retain the printed `control_sha256` for
`kit/coordinator/control.json` through a separate trusted channel. Share
**only** `kit/operator/` with the authorized operator: `cases.json`,
`worksheet.json` and `index.html`. Keep the coordinator files private.
Separating files does not make these public examples a blind test.
Convey the separate `operator_sha256` value over a trusted channel.
This is a digest of the three filenames and their exact byte digests,
not a hash of any one file. Do not send `control.json` or its private pin.

## Operator: record what happened

Before opening the page, use the [one-file operator check](OPERATOR_CHECK.md)
if the checkout is not available on your machine. It also checks the return
and prints the exact file digest to send separately to the coordinator.

With a trusted matching checkout, use the `operator_sha256` supplied independently,
not a value included by the person transferring the files:

```sh
python3 -I -B -S federal-pilot-kit/tools/retest_review.py verify-operator operator --operator-sha256 "$operator_pin"
```

A mismatch, renamed file or extra file stops the check. Even a match does
not prove that these inputs were actually used. Keep notes and downloads
outside both kit directories.

Check the requested build against the authorized environment. Record results
in the reviewed `operator/index.html` offline and confirm `observations.json`
was saved before closing the page. If scripts are disabled, fill in a copy
of `worksheet.json` and save the copy as `observations.json`. Return
one row per original `slot`. Preserve the schema, request and build digests.
Use synthetic observations only. Never attach raw records, credentials or
sensitive case details.

- `observed`: record `observed_outcome`, `authority_owner` and 1–30 unique
  `reason_codes`. Each string must be nonempty, at most 200 characters, with
  no leading or trailing whitespace or control characters. Record
  `authority_respected` as `true`, `false` or `null` if unknown. Supply
  `evidence_sha256` as 64 lowercase hexadecimal characters or `null`.
- `not_run` or `unavailable`: retain the slot and status, use `[]` for
  `reason_codes` and `null` for all remaining observation fields. Never
  delete a slot or copy the supplier's answer to fill a gap.

## Coordinator: compare and recheck

Keep the exact returned bytes. Set `control_pin` to your retained control
digest and `response_pin` to the SHA-256 of the received `observations.json`
recorded at handoff. Do not replace the original control digest with one
computed from a returned kit. Run the commands separately.

```sh
python3 -I -B -S federal-pilot-kit/tools/retest_review.py review kit observations.json \
  --control-sha256 "$control_pin" --response-sha256 "$response_pin" --out review
python3 -I -B -S federal-pilot-kit/tools/retest_review.py verify-review kit observations.json \
  --control-sha256 "$control_pin" --response-sha256 "$response_pin" --report review
```

Check the outcome, the **set** of reason codes, the named owner and whether
authority was respected. Unknown authority stays unresolved. For `review`
and `verify-review`:

- **0**: all planned results agree, match the expected fields and include
  evidence digests. This does not authenticate the evidence or execution.
- **1**: inspect disagreements, nonexact results, gaps, unknowns or missing
  evidence digests. A valid report can preserve an unfavorable finding.
- **2**: the input or replay was rejected. Stop and check the original files,
  pins and paths. Do not use partial output.

## Why keep the two accounts separate?

[OMB M-25-22, p. 10, section E](https://www.whitehouse.gov/wp-content/uploads/2025/02/M-25-22-Driving-Efficient-Acquisition-of-Artificial-Intelligence-in-Government.pdf#page=10) discusses agency-defined
evaluation data kept from vendors and results detailed enough for independent
checking. [GAO-26-107859, pp. 26–27](https://www.gao.gov/assets/gao-26-107859.pdf#page=30)
reports that officials at all five selected agencies described challenges
choosing how to test AI before and after award.

This exercise checks consistency on shared cases. It cannot establish that
a test ran, a build was used, the evaluator was independent or the cases
represent service conditions. It does not rank suppliers or authorize a
purchase, deployment or operational decision.
