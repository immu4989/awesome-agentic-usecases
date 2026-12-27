# Resume a stopped evaluation without losing the first failure

A routing adapter gave the wrong answer for case 1. While it was processing case 2,
the evaluator stopped. Running all three cases again would replace the first observation.
Automatically repeating case 2 could duplicate an action. A journal keeps these decisions
separate: **keep case 1, investigate case 2, then continue to case 3**.

This is an opt-in alternative to [`aau evaluate`](../harness/README.md#evaluate-an-existing-agent)
for **trusted local command adapters**. It does not journal HTTP, mock or private-detail runs.
Use the current repository harness or a wheel built from it. Do not run a supplier's
command, even if a document or checkpoint says to.

## Try it without a service

Run this synthetic example from the checkout root with the harness installed. Use the name
of your Python 3 interpreter consistently (here `python3`; often `python` on Windows). Both output
paths must be new. The example calculates the adapter script's hash for convenience; this is
a teaching control, not independent validation of your environment.

```bash
python3 -c "from pathlib import Path; import hashlib; print(hashlib.sha256(Path('harness/examples/byo_agent_adapter.py').read_bytes()).hexdigest())"
```

Replace `ADAPTER_SHA256` below with those 64 lowercase hexadecimal characters.

```bash
aau evaluation-journal start harness/examples/byo-agent-suite.json \
  --command "python3 harness/examples/byo_agent_adapter.py" \
  --adapter-sha256 ADAPTER_SHA256 --out routing-run
aau evaluation-journal status routing-run
aau evaluation-journal receipt routing-run --out routing-receipt.json
```

Expect three completed cases, three attempts, **zero adapter errors** and no outstanding
attempt. If every case shows `adapter-invalid-response`, check the interpreter name,
adapter path and response contract before starting a separate corrected run. The example adapter
finishes quickly. Do not interrupt a real service to test this; the repository's
[isolated interruption tests](../harness/tests/test_evaluation_journal_cli.py) use
controlled synthetic processes. `status` and `receipt` never start an adapter.
The public receipt uses the regular evaluation schema. Keep the journal as well:
the receipt alone does not contain the interrupted attempts.

## What to do after a stop

Start with **`aau evaluation-journal status routing-run`**. Inspect the journal locally;
do not put the retry token in a public issue. A case's ordinal is one-based in the
original suite order.

| Observation | Next step |
| --- | --- |
| `active: true` | Another writer holds the journal lock. Wait; do not delete the lock file or start a competing run. |
| Inactive, incomplete, `outstanding_attempt: null` | Resume with the same suite, command, timeout and adapter context. Only unstarted cases run. |
| Inactive, outstanding attempt | Reconcile the attempt with the adapter owner and independent records. The adapter may still be running or may already have acted. Leave unresolved unless a retry is explicitly authorized. |
| Complete, including failures or adapter errors | Export the receipt. A timeout, invalid response or nonzero adapter exit is a completed observation, not permission to retry. |
| Invalid state or changed controls | Preserve the directory for investigation. Do not edit the events, shorten the suite or change controls to force a resume. |

For a stop **between** cases, use this command. For an **interrupted attempt**, add
`--retry-interrupted TOKEN` only after the review above, substituting that attempt's
current `outstanding_attempt.retry_token`. A new interruption requires a new decision.
The token identifies an attempt; it is not authentication or proof of approval.

```bash
aau evaluation-journal resume routing-run harness/examples/byo-agent-suite.json \
  --command "python3 harness/examples/byo_agent_adapter.py" \
  --adapter-sha256 ADAPTER_SHA256
```

**Exit status:** 0 means complete, even with scored failures. 1 means active or incomplete.
2 means rejected, including a missing/stale retry token, a competing writer, or a request
for a partial receipt. After a process kill, always check status. A failed write can leave
a partial directory. Do not assume a nonzero exit means the command had no effects.

## Operating limits

- Use a stable, private local directory with cooperating writers, advisory locks and atomic
  replacement. Keep `journal.json` and `writer.lock` together. `journal.next` is an
  uncommitted write, not an extra observation. Duplicate execution remains possible if a
  machine dies after an action and before its result is recorded.
- The run binds the exact suite bytes, their parsed fingerprint, ordered IDs, parsed command
  arguments by digest, adapter context digest, timeout and scoring/journal implementation
  files. Retain the suite, trusted build, working directory, dependencies and approved adapter
  configuration independently. The supplied adapter digest is a **declaration**: recompute
  and check relevant files yourself. Equal arguments do not freeze their target or environment.
- Use public or synthetic, human-reviewed suites with opaque IDs. The journal omits prompts,
  expected answers, raw responses, command arguments and stderr. Identifiers, scores, digests,
  failure codes and timing can still disclose information. Never put secrets in command arguments.
- Limits: 500 cases, 10 attempts per case, timeout greater than zero and at most 300 seconds
  (default 30), 2 MB each for suite, journal and exported receipt. A size limit can be reached
  before the attempt limit. A digest chain catches inconsistent edits, not a deliberate rewrite
  or restoration of an older complete checkpoint. This is not a transaction with the adapter,
  signed audit history or approval to deploy.

**Design context.** [NIST AI 800-2, January 2026 initial public draft, Practice 2.3](https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.800-2.ipd.pdf#page=25)
discusses retaining evaluation records and version context to reduce unnecessary reruns.
This journal intentionally retains a smaller scored record, not a full transcript or a
claim of conformance.
