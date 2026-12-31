# Check a pilot handoff offline with one Python file

As the operator, check **what you received** before opening it and **what
you’re returning** before sending it. Neither check scores your answers.

Use trusted Python 3.11+ and a separately reviewed copy of
[operator_check.py](tools/operator_check.py). Put that file **beside**, not
inside, the assigned folder. The checker is read-only and needs no repository
checkout, package installation, keys or network. Do not run a verifier or
trust a pin supplied solely by the same untrusted sender.

## 1. Check the unopened folder

A [retest](RETEST.md), [challenge](CHALLENGE_REVIEW.md) or
[single trial run](TRIAL_REVIEW.md) has exactly three files: `cases.json`,
`index.html` and `worksheet.json`. Obtain the coordinator’s `operator_sha256`
for this assignment over a separate trusted channel. It covers all three
files, not just the page. Never substitute a different run’s pin.

From the directory containing the checker, replace `operator` with your
folder name (for example, `run-01`) and `HEX` with the supplied digest:

```sh
python3 -I -B -S operator_check.py verify operator --operator-sha256 HEX
```

Proceed only on exit **0**. Compare the printed build, request and planned
case count with your assignment. If anything differs, stop and ask the
coordinator to reconcile it. A match does not establish that the build ran.

## 2. Record and check the return

Use the verified `index.html` offline or fill a **copy** of `worksheet.json`
using the [observation fields](RETEST.md#operator-record-what-happened).
Save `observations.json` outside the operator folder. Keep every slot,
including `not_run` and `unavailable`. Use synthetic data only; never include
private records, credentials or raw logs.

```sh
python3 -I -B -S operator_check.py check-return operator observations.json --operator-sha256 HEX
```

Read the counts, especially `authority_not_respected`. For `check-return`:

- **0 — complete:** every slot was observed, has an evidence digest and
  reports known authority. A recorded `false` is a complete answer, **not**
  a successful authority check. Flag it to the coordinator.
- **1 — gaps:** the return is valid but includes unobserved slots, unknown
  authority or missing evidence digests. Preserve the gaps; do not guess.
- **2 — rejected:** stop. Check the assignment, files and pin before sending.

For 0 or 1, send the exact checked file to the coordinator and convey the
printed `response_sha256` separately through a trusted channel. Recheck after
any edit. The digest covers the returned bytes, not the truth of the record.

Keeping the answer key and private coordinator files off the operator machine
follows the [least privilege principle](https://csrc.nist.gov/glossary/term/least_privilege).
It does not establish independence, compliance or approval.
