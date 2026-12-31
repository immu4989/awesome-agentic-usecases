# Did the submission preserve what the operator recorded?

A copied evidence digest can accompany a changed answer. Before scoring a
pilot, compare the submitted observations with a return rebuilt from the
operator’s **synthetic events**. A faithful transcription can still describe
a failed test. This offline check needs no answer key.

## Try three four-case challenges

From the root of a trusted checkout, use a fresh output directory:

```sh
python3 -I -B -S federal-pilot-kit/tools/capture_review.py demo --out teaching
python3 -I -B -S federal-pilot-kit/tools/capture_review.py verify-demo teaching
```

Open `teaching/miscopied/capture/review.txt`. Compare `events.jsonl` and
`submitted.json` beside the `capture/` folder in each example.

| Example | What changed? | Reviewer action |
| --- | --- | --- |
| `matched` | Both records say eligibility authority was **not** respected. | Accept the transcription, then investigate the authority failure. |
| `miscopied` | Same events and evidence digests, but the submission changes `false` to `true`. Its apparent 4/4 hides a failure. | Retain both versions and reconcile the changed field. |
| `missing` | Same submission as `miscopied`, but no eligibility event. | Seek the missing record. The reconstructed result is unavailable, not a confirmed violation or a pass. |

Each example includes `operator/` and `capture/{observations.json,receipt.json,review.txt}`.
Reproducing the examples confirms the exercise, not an actual execution.

## Prepare the operator record

Use the exact operator folder from a [retest](RETEST.md), a
[challenge](CHALLENGE_REVIEW.md) or **one** [trial run](TRIAL_REVIEW.md).
Use its independently supplied `operator_sha256` as `operator_pin`. An operator
can [check the assignment and return without a checkout](OPERATOR_CHECK.md).
The event comparison below is a separate step on the reviewer's machine.
Keep the event file, optional original submission and outputs outside that
folder. Never include raw application logs, personal records or secrets.

Write `events.jsonl` as UTF-8, one JSON object per line, at most 2,000,000
bytes total. Use LF or CRLF, no blank lines; the final newline is optional.
An empty file is valid. See `teaching/matched/events.jsonl` for a working example.

- Every event has exactly `schema` (`aau-pilot-event/1.0`), `slot`,
  `request_sha256`, `build_sha256` and `status`, plus the fields below
  **only** when observed. Copy the slot and digests from that run’s worksheet.
- For `observed`, add `observed_outcome`, `reason_codes`, `authority_owner`
  and `authority_respected` using the [observation rules](RETEST.md#operator-record-what-happened).
  Unknown authority is `null`. Never include `evidence_sha256` in an event.
- For `not_run` or `unavailable`, add nothing. Use each slot at most once,
  in any order. An omitted slot becomes `unavailable` in the derived return.

## Rebuild, compare and recheck

Set `events_pin` and `submitted_pin` to the separately retained SHA-256
digests of the exact files received. To rebuild without a submission, omit
**both** `--submitted` and `--submitted-sha256` from both commands.
Run the commands separately; a finding is a valid report.

```sh
python3 -I -B -S federal-pilot-kit/tools/capture_review.py capture operator events.jsonl \
  --operator-sha256 "$operator_pin" --events-sha256 "$events_pin" \
  --submitted submitted.json --submitted-sha256 "$submitted_pin" --out capture
python3 -I -B -S federal-pilot-kit/tools/capture_review.py verify operator events.jsonl \
  --operator-sha256 "$operator_pin" --events-sha256 "$events_pin" \
  --submitted submitted.json --submitted-sha256 "$submitted_pin" --report capture
```

Read `capture/review.txt` and retain `capture/receipt.json`. For each observed
slot, `capture/observations.json` uses the SHA-256 of the original event line
**excluding** LF or CRLF as `evidence_sha256`. Unobserved slots have `null`.
Reformatting a line can change its digest without changing its meaning.

- **0**: all slots observed, authority known and, if submitted, fields and
  evidence digests agree. A faithfully recorded `false` is not a copying error.
- **1**: a gap, unknown authority or discrepancy needs review. A reproduced
  finding still returns 1.
- **2**: input or verification rejected. Stop; check the files and pins.

Score the original and reconstructed returns **separately** with the originating
workflow and distinct report directories. For trials, preserve two inventories
and pin each separately. Never overwrite the original. A digest does not prove
who recorded an event, whether it happened or whether a system is safe.

[NIST AI RMF Playbook, MEASURE 2.1](https://airc.nist.gov/airmf-resources/playbook/measure/)
motivates documenting evaluation methods and tools. [JSON Lines](https://jsonlines.org/)
describes the file format; the event fields and checks are specific to this kit.
