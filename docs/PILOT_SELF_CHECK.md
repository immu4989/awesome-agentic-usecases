# Optional self-check for the public practice form

Use the [separate self-check](https://immu4989.github.io/awesome-agentic-usecases/pilot-starter/self-check.html)
for feedback on synthetic responses from the
[public practice sheet](https://immu4989.github.io/awesome-agentic-usecases/pilot-starter/). The answer key is public.
Opening this page is not part of submitting an answer, and nobody receives your
selected files: checking runs locally, without uploads. An approved local copy
works offline. Use only synthetic practice data, never personal or operational records.

## Check your saved rounds

1. Finish and download your public practice responses first. If you want an
   unassisted entry attempt, save it before opening the answer disclosures.
2. Open the separate self-check page. Explicitly select **one to five unmodified
   native browser downloads** from this exact public form. Do not select coordinator
   controls, reports, private-form responses or other JSON.
3. Include consecutive rounds starting at 1. Selection order does not matter:
   rounds 3, 1 and 2 are acceptable together; rounds 1 and 3 are not. Include each
   round once. Selecting only your best round would omit earlier history.
4. Activate **Check**. Read any rejection message; obtain the matching original
   downloads rather than editing their contents to bypass the check.
5. Inspect the entry, first-answer and latest-answer views, then open the ten
   matched-pair explanations. Ask which evidence changed the decision, not just
   which label earned a match. A correctly reported service failure can be supported.
6. Use **Clear** to remove the page's selected files and feedback. It does not
   delete your original downloads. Keep those originals for any later replay.

## Compare two synthetic histories

[Compare saved rounds locally](https://immu4989.github.io/awesome-agentic-usecases/pilot-starter/compare.html)
after practice. The page contains the public key. No files yet? Choose **Try the
worked example**. Both reviews agree on 20 of 20 cases at both checkpoints.
They initially accept every defective claim. Later they deliberately use the key.
That is why the shared misses fall from 10 to zero, not evidence of learning.

1. Select the **Left review** and **Right review** separately. For each side,
   choose all its original public JSON downloads together, one to five files
   of up to 8 KiB each, beginning with round 1. Selecting again replaces that side.
   The two sets can have different numbers of rounds. File names do not assign rounds.
2. Choose **Compare locally**. If a set is rejected, replace the indicated side
   with its original, consecutive downloads. The other selection stays in place.
   Changing either side clears the old report. **Clear** removes both selections
   and the results without modifying the originals.
3. Read **Both decided** alongside agreement. If both sides make one identical
   decision and leave 19 blanks, agreement is 1/1, **not** 20/20. When no case
   has two decisions, agreement is unavailable. Check shared misses and false
   alerts, then open the ten matched pairs to see the evidence and both answers.
   The warning for identical histories cannot tell a copied set from a coincidence.

**For offline use**, select **Save the comparison page for offline use** on the
[starter](https://immu4989.github.io/awesome-agentic-usecases/pilot-starter/).
Use the website for this step. A browser may open a local HTML link instead
of downloading it, even when the page requests a download.
After your normal transfer and code review, open that single HTML file in a
JavaScript-enabled browser. Its comparison and worked example do not need
companion files; links back to the starter and script-free example need their
original site layout. The published `build.json` records `compare_sha256` for
byte comparison. A digest from the same site does not authenticate the publisher.

This is local feedback for the public form, not verified evidence. Keep the
originals and use the [coordinator procedure](PILOT_EXERCISE.md#5-compare-two-reviews-without-losing-shared-mistakes)
for pinned, reproducible results. Do not mix private forms, real case records
or personal data with this teaching workflow.

## Read the history fairly

Entry preserves the first round's blanks. First answer means each case's earliest
supplied response, possibly from a later round. Latest means the most recent,
not the best. All 20 cases remain in the denominator. Unknown, abandoned and
unattempted cases remain visible; a later blank does not erase an earlier answer.
Improvement after feedback is not evidence of a causal learning effect.

This page is not coordinator verification, a saved reproducible report, a blinded
assessment or a real study. Python remains necessary for the source-based saved
[report and verification in the coordinator guide](PILOT_EXERCISE.md).
The browser checks the exact download format, not who produced the file or
whether the supplied rounds are the full history.

The selection hints and error messages draw on [USWDS file input guidance](https://designsystem.digital.gov/components/file-input/)
and [W3C form notifications](https://www.w3.org/WAI/tutorials/forms/notifications/).
Each side groups its consecutive rounds in a single multiple-file input. The
page reads selections only on request. A file picker by itself does not
guarantee privacy: use only a trusted copy of the page.
The [IES learning guide (2007)](https://ies.ed.gov/ncee/wwc/PracticeGuide/1)
recommends revisiting content through quizzes and explanatory questions. That
educational evidence motivates optional reflection; it does not establish this
exercise's effectiveness, accessibility conformance or agency endorsement.
