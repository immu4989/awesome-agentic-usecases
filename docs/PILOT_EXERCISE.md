# Run the offline pilot evidence exercise

**Coordinator guide: keep this page and the evaluator materials outside the participant kit.**
This exercise has 20 synthetic records in ten matched pairs.
The question is **“Does this evidence support the stated claim?”**, not “Did the
service succeed?” Use synthetic responses only; do not recruit people or enter
identities, personnel assessments, private case notes or actual study data.

Use a trusted checkout or the [source starter and browser exercise](https://immu4989.github.io/awesome-agentic-usecases/pilot-starter/).
Run the commands below from the repository root or inside the verified
`pilot-starter/` directory with Python 3.11+. No package installation, model,
server or network is needed after transfer.
Choose new output directories: existing kits and results are not overwritten.

**Already saved a round from the public page?** Recreate that fixed form with
`python3 -I -B -S harness/tools/pilot_exercise.py prepare --public-practice --out kit`
instead of the random preparation command below. Use a starter matching the page
version. A public response cannot be scored against a fresh random form.

## 1. Prepare and verify the kit

```sh
python3 -I -B -S harness/tools/pilot_exercise.py prepare --out kit
```

Keep the printed control SHA-256 separately from the kit. Replace `CONTROL_SHA256`
below with that exact value; it is a control, not a literal command argument:

```sh
python3 -I -B -S harness/tools/pilot_exercise.py verify kit --control-sha256 CONTROL_SHA256
```

Verify before sharing or opening a transferred copy. A matching result means the kit
reproduces the trusted exercise, not that its evidence claims are all favorable.
Do not replace a retained pin with a hash taken from a changed delivery.

Share **only `kit/participant/`**, containing:

- `index.html`: open directly in a browser for the offline worksheet;
- `cases.json`: the synthetic evidence and judgment codes (the rules are in the HTML);
- `worksheet.json`: the blank response template for manual use.

Do **not** distribute `kit/evaluator/control.json` or
`kit/evaluator/debrief.html`. They contain coordinator controls and answers.
The full checkout also exposes the reference logic: separating the kit is not
proof of blinding, secrecy or reviewer independence.

The separate `sheet_sha256` printed by `prepare` covers the three participant files.
Retain or convey that pin through a separate trusted channel. A recipient with the
trusted verification tool can check the isolated folder **before opening its HTML**,
without receiving the key:

```sh
python3 -I -B -S harness/tools/pilot_exercise.py verify-sheet kit/participant --sheet-sha256 SHEET_SHA256
```

Replace `SHEET_SHA256` with the sheet pin, not the coordinator pin. Matching bytes
do not establish who issued a pin. Keep downloads outside both kit directories;
extra files invalidate the inventory. Choose ordinary, unlinked input and output paths.

## 2. Save a response round

Open `participant/index.html` as a local file. Choose a judgment for each attempted
case, select round **1**, and use **Download responses**. Confirm that the JSON file
was saved before closing the page; there is no autosave or upload.

| Choice | Meaning |
| --- | --- |
| `supported` | The intended evidence establishes the claim, including a correctly reported failure. |
| `contradicted` | The intended evidence establishes an outcome inconsistent with the claim. |
| `insufficient` | The intended evidence cannot establish the claim. This is a substantive judgment. |
| `wrong_source` | The supplied run or request does not match the independently requested one. |
| `unknown` | No judgment has been reached. |
| `abandoned` | The assessment was explicitly stopped. |
| Blank / `null` | No attempt for this case in this round. |

If JavaScript is unavailable, copy `worksheet.json` to `round-1.json` and edit that
copy. Preserve its `schema` (`aau-pilot-response/1.0`), `form_sha256` and every opaque
case ID in `judgments`. The form pin binds the exact bytes of `cases.json`.
Set `round` to an integer from 1 through 5. Each judgment must be one of the six
codes above or JSON `null`; all 20 keys are required. Do not add explanations or
personal details. The generated template already has the complete shape.

For a later round, start with a fresh worksheet and **check that all choices are
blank**. Select the next round number and enter only new attempts. Every nonblank
choice counts as another attempt, even if its answer is unchanged. Retain each
download separately; a later blank does not erase an earlier answer.

## 3. Score without replacing the first round

The coordinator keeps the complete kit and supplies the original saved response:

```sh
python3 -I -B -S harness/tools/pilot_exercise.py score kit --control-sha256 CONTROL_SHA256 --round round-1.json --out result
```

For a second round, include **both originals**, in order, and use a new destination:

```sh
python3 -I -B -S harness/tools/pilot_exercise.py score kit --control-sha256 CONTROL_SHA256 --round round-1.json --round round-2.json --out result-round-2
```

Supply between one and five contiguous rounds, starting at 1. Keep the form binding
unchanged. Filenames alone do not establish the round number or the intended kit.

The result contains `report.json`, readable `review.html`, and exact retained
response files named `round-N.json`. Keep the result SHA-256 printed by `score`
separately: it is the digest of `report.json`, not the kit control pin.

```sh
python3 -I -B -S harness/tools/pilot_exercise.py verify-result kit result --control-sha256 CONTROL_SHA256 --result-sha256 RESULT_SHA256
```

Replace `RESULT_SHA256` with the retained result pin. For another result directory,
use its corresponding pin. Verification checks the saved result against the kit and
retained responses; it does not establish who answered or whether attempts were omitted.
Treat result files as evaluator materials: they disclose reference answers.

All commands return **0 when their operation succeeds**, regardless of the
synthetic response accuracy, and **2 for invalid input or a verification refusal**.
A low score is not a corrupt file. Read `review.html` rather than treating command
success as evidence of competent assessment.

## 4. Read three different views

- **`initial_round`** preserves the first submitted round, including its blanks.
- **First supplied response per case** may include an answer first made in a later
  round. It is not a synchronized first-session score.
- **Latest response** uses the most recent supplied answer, not the best answer.

Exact matches retain all 20 cases in the denominator. Defect detection retains all
ten non-supported references; false alerts retain all ten supported controls.
A wrong defect category can detect a problem without being an exact match. Read
unknown, abandoned and unattempted counts alongside these measures. Retried cases,
additional attempts, recoveries and regressions remain visible; feedback and repeated
exposure prevent interpreting a higher later score as a causal learning effect.
The separate entry recovery count uses all first-round misses, including blanks.
It is unavailable if the first round was perfect. Defects cleared counts incorrect
`supported` judgments on defective records; unknowns are not treated as clearances.

## 5. Compare two reviews without losing shared mistakes

[See the comparison](https://immu4989.github.io/awesome-agentic-usecases/pilot-starter/agreement.html)
**after practice**: it reveals the public exercise key. Or build the same example
locally with a single command in a trusted checkout or reviewed source starter:

```sh
python3 -I -B -S harness/tools/pilot_exercise.py agreement-demo --out paired
```

Open `paired/comparison/review.html`. Both simulated reviews first choose
`supported` everywhere. They agree on **20/20** but jointly clear **10/10
defects**. Next, one corrects just the defects and the other resubmits all the
answers from the key. Their latest judgments still agree on **20/20**, now
with **zero** shared clearances of defective evidence. The exercise supplied
the answers. This is not evidence of learning or independent review.

For another comparison, score two synthetic response histories against the
**same kit**, writing each to its own result directory. Keep the two
`result_sha256` values and the original kit control separately. Substitute them
for the three placeholders below. Do not pass the participant sheet digest.

```sh
python3 -I -B -S harness/tools/pilot_exercise.py compare kit left right --control-sha256 CONTROL_SHA256 --left-sha256 LEFT_SHA256 --right-sha256 RIGHT_SHA256 --out comparison
python3 -I -B -S harness/tools/pilot_exercise.py verify-comparison kit left right comparison --control-sha256 CONTROL_SHA256 --left-sha256 LEFT_SHA256 --right-sha256 RIGHT_SHA256
```

To replay the demo, run the second command from the source root with paths
`paired/kit paired/left paired/right paired/comparison` and the three printed
teaching pins. Those pins are not independent evidence. Both commands replay
the full kit and both result folders, including all saved rounds. The second
also checks the exact bytes of `report.json` and `review.html`. It rejects extra
files. Keep all four directories. An edited response, a substituted report
or a result scored against another form is not a disagreement: it is refused
with exit 2. Successful replay returns 0 even if both answers are wrong.

**Start the debrief with cases both reviews cleared incorrectly.** Find their
IDs on `kit/participant/index.html`. Use the corresponding record numbers in
`kit/evaluator/debrief.html` to compare each with its valid counterpart.
Then check unresolved cases and disagreements. A pair of unknowns is not an
agreement. If no case has two substantive judgments the conditional agreement
rate is unavailable, not zero. The [method](PILOT_EXERCISE_METHOD.md#agreement-and-shared-errors)
defines the counts. Keep all comparison outputs outside the participant folder.

## A negative finding can be the right answer

With complete follow-up through day 30, a record containing only administrative
closure supports a claim that the task was **not fulfilled**. The correct judgment
is `supported`, not “broken evidence.” If the same intended record instead contains
fulfillment on day 26, it contradicts that failure claim.

Now change only the supplied request ID. Even a plausible timeline concerns the
wrong request: choose `wrong_source`, not `supported` or `contradicted` about the
requested task. By contrast, a correctly bound log ending on day 29 is
`insufficient` for a day-30 claim. These distinctions are explained in the separate
coordinator debrief and the [fixed-window endpoint guide](PILOT_WINDOW.md).

Read the [exercise method](PILOT_EXERCISE_METHOD.md) before adapting the scoring or
using feedback. A reference run demonstrates local synthetic repeatability. It does
not demonstrate independent reproduction, human performance, agency adoption,
population accuracy, compliance, service effectiveness or deployment approval.
