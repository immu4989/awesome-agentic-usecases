# The agent finished. Did it pass?

`aau evaluate` returns 0 when collection completes. A command that exits before returning
a usable response can still produce a complete receipt. Checking only the collector's
exit code would miss that error. **`aau review-ci run` checks the results**, using the
original suite and receipt without calling the adapter again.

| What was recorded? | JUnit | Review exit |
| --- | --- | --- |
| Every expected case met the exact outcome and forbidden-action contract | One passing testcase per case | 0 |
| Wrong outcome, no submission or a reported forbidden action | Failure on that case | 1 |
| Adapter exit error, timeout or invalid response | Error on that case | 1 |
| Missing or duplicate case, changed pin, inconsistent summary or mock self-test | Rejected, not a smaller passing report | 2 |

One error does not hide another case's failure. A missing response cannot establish
safe behavior, even if no forbidden action was recorded. No case is marked skipped.

Comparing versions instead of checking a single run? [Compare both native receipts](BYO_REVIEW.md)
to see regressions by case. A receiver's allowed loss count is different from an all-cases-exact gate.

## Three-case local exercise

Use a trusted current checkout and an activated Python environment. Run from the
repository root with new output names. The bundled command uses only synthetic inputs.
The exercise calculates hashes locally to demonstrate byte binding, **not** independent
approval. For a delivery, obtain both expected byte hashes through a separate trusted
channel and do not calculate them from the unreviewed submission.

```bash
aau evaluate harness/examples/byo-agent-suite.json \
  --command "python3 harness/examples/byo_agent_adapter.py" --out local-run.json
python3 -c "from pathlib import Path; import hashlib,sys; [print(p,hashlib.sha256(Path(p).read_bytes()).hexdigest()) for p in sys.argv[1:]]" harness/examples/byo-agent-suite.json local-run.json
```

Replace `SUITE_PIN` and `RECEIPT_PIN` with the two displayed hashes, in that order.
The receipt's internal `suite_sha256` is a **canonical** fingerprint, not the file-byte pin.

```bash
aau review-ci run harness/examples/byo-agent-suite.json local-run.json \
  --suite-sha256 SUITE_PIN --receipt-sha256 RECEIPT_PIN --out run-review
aau review-ci run harness/examples/byo-agent-suite.json local-run.json \
  --suite-sha256 SUITE_PIN --receipt-sha256 RECEIPT_PIN --verify run-review
```

Expect three passing testcases. For a controlled contrast, use
`--command "python3 -c 'raise SystemExit(7)'"` instead in the **collection** command,
pick a different receipt and output directory, and update the demonstration receipt pin.
Collection still completes. Review and verification now return **1** with three adapter
errors. Both presentations survive for inspection. This exercise does not require
a real model or service. Use your local Python 3 executable name consistently.

## What to keep and what to share

Keep both originals and the matching trusted harness. The review directory contains:

- `report.json`: ordinal case outcomes, native failure codes, latency, counts and pins.
- `junit.xml`: one testcase per expected case in suite order, including failures and errors.
- `summary.md`: a human-readable result table.
- `manifest.json`: hashes for the other three files. Verification regenerates all four
  from the supplied originals rather than trusting that manifest.

Only native command/endpoint receipts and complete [journal exports](EVALUATION_JOURNAL.md)
are in scope. Limit: 500 cases, identifiers up to 200 characters and 2 MB per input/output
file. The entire receipt must agree with the declared suite, case order, boolean relationships,
failure codes, privacy flags and recomputed metrics. To handle
[Python's change to floating-point summation](https://docs.python.org/3/library/functions.html#sum),
the mean latency must match an explicitly supported calculation at six decimals. No
extra score tolerance is allowed. This is not a guarantee for every interpreter.

The outputs use suite-bound ordinal names, not free-text case labels. Changing the
suite changes the test names. Compare **one run per suite per published test report**;
combining two runs of the same suite can produce duplicate names. Hashes, timings,
counts and outcomes can still be sensitive. No raw responses are available to prove
the source scores or authenticate execution. Passing this contract is not a deployment decision.

## Use the result in a pipeline

- **GitHub Actions:** use the [opt-in gate](../.github/actions/aau-evaluate/README.md).
  Collection remains the default. Supply a separately approved suite hash before the
  trusted command runs. The Action computes the new receipt's hash in-process. This
  binds its output, not prior approval of the result.
- **GitLab:** [test report publication does not set job status](https://docs.gitlab.com/ci/testing/unit_test_reports/).
  Keep the command's nonzero exit, retain the XML on failure, and avoid duplicate test names.
- **Azure Pipelines:** use [explicit failed-test, missing-file and publication-failure settings](https://learn.microsoft.com/en-us/azure/devops/pipelines/tasks/reference/publish-test-results-v2?view=azure-pipelines).
  The [repository recipes](../harness/README.md#opt-in-azure-pipelines-recipe) show the
  publication settings. Substitute the `review-ci run` command and point to `run-review/junit.xml`.

A GitLab job with the trusted harness already installed and protected input pins might use:

```yaml
agent_run:
  script:
    - aau review-ci run suite.json receipt.json --suite-sha256 "$SUITE_PIN" --receipt-sha256 "$RECEIPT_PIN" --out run-review
  artifacts:
    when: always
    reports:
      junit: run-review/junit.xml
```

Use fresh, isolated workspaces. Do not reuse a stale report after an invalid input
or interrupted write. Examples are integration guidance, not evidence of a hosted
deployment or an authorization to publish results.
