# Method for the offline pilot assessor practice exercise

Coordinator guidance discloses the case balance; keep it outside the answer-free
practice kit. The exercise uses 20 synthetic cases in ten matched pairs and tests
a repeatable assessment workflow. It does not recruit people, measure human
performance or establish agency usefulness.

## Freeze the question before examining responses

Ask whether each supplied claim is supported by the intended evidence, not whether
the service succeeded. Fix the case census, references, allowed resources, feedback
point and scoring rules before practice. Version subsequent changes.
OMB's evaluation guidance recommends specifying designs and methods in advance
to reduce selective reporting and permit informed critique. This exercise uses
that principle without claiming to satisfy federal evaluation requirements.
[OMB M-20-12, Appendix C, practice 4](https://www.whitehouse.gov/wp-content/uploads/2020/03/M-20-12.pdf#page=17)

Ten references are `supported`; the other ten span `contradicted`, `insufficient`
and `wrong_source`. A correctly reported negative service outcome can be
`supported`. A valid unfavorable result is not a corrupt packet. Distinguish:

- `contradicted`: the intended evidence conflicts with the claim;
- `insufficient`: the intended evidence cannot establish the claim;
- `wrong_source`: the supplied evidence is not the independently specified source;
- `unknown`: the assessor has not reached a disposition;
- `abandoned`: an explicitly stopped assessment;
- unattempted: no response supplied for that case.

The last three are not reference answers. Correctly recognizing
insufficient evidence is a substantive answer; it is different from uncertainty
about how to assess it. Diagnose structural input rejection separately from a
valid negative finding. Preserve the closest valid counterpart for every defect.

## Report denominators that cannot lose difficult cases

Keep all 20 planned cases in every headline view. Show each response category,
unattempted cases and exact-reference matches, not just a single percentage.

| Measure | Fixed denominator and interpretation |
| --- | --- |
| Exact disposition | Matches / 20. Unknown, abandoned and unattempted earn no match, but remain separate categories. |
| Unsupported clearance | `supported` responses among the ten non-supported references / 10. Show unresolved cases alongside this: answering nothing also produces zero clearances. |
| False alarm | `contradicted`, `insufficient` or `wrong_source` responses among the ten supported references / 10. Report unknown, abandoned and unattempted separately. |
| Category diagnosis | Exact matches within each reference category / that category's planned count. Do not pool away confusion between wrong-source and insufficient evidence. |

A “correct among answers” figure may supplement these, with its denominator
explicit. Eight matches among 12 supplied answers is not
8/12 completion of the exercise: it is 8/20 planned cases, with eight unattempted.
The pairs are deliberately constructed, not 20 independent population observations.
Do not attach population accuracy or learning-effect claims to these proportions.

## Keep entry, first response and latest response distinct

Retain up to five attempts per case without overwriting earlier answers:

1. **Entry:** the first submitted round across the full census, including omissions.
2. **First response:** each case's earliest supplied answer, which may arrive in a
   later round. This is not a synchronized first-session score.
3. **Latest response:** each case's most recent supplied answer. Omitting a case
   from a later round must not erase its history. Never substitute the best answer.

Show retried cases / 20 and total supplied attempts separately. Describe entry recovery
as entry-nonmatching cases now matching / all entry-nonmatching cases, retaining
those never revisited. If that denominator is zero, report unavailable rather
than 100%. The separate per-case recovery and regression counts compare the first
supplied response with the latest, not the first round. Feedback and repeated
exposure can explain improvement; latest-minus-entry is not a causal training effect.

Before any separately authorized usability study, define how assistance, setup
failure, abandonment and elapsed time would be recorded. Do not infer time from
file timestamps or summarize only completers. GOV.UK guidance distinguishes task
success, time, abandonment and mistaken beliefs of success; it also cautions
against excessive task loads. This 20-case bank is not a recommendation to give
one person 20 tasks in a session.
[GOV.UK usability benchmarking](https://www.gov.uk/service-manual/measuring-success/usability-benchmarking-a-website-or-whole-service)

## Agreement and shared errors

The two-result comparison replays the same kit and the two separately pinned
result histories. Pair by case ID, never by row position. For both the first
round and the last nonblank response per case, partition all 20 records:

- The same substantive answer, matching the exercise key or not.
- Different substantive answers. Either side, or neither, may match the key.
- One or both sides unresolved. Keep unknown, abandoned and unattempted
  distinct in the case rows. Two blanks are not an agreed judgment.

The first two groups are jointly decided. Divide same-answer cases by that
count for conditional agreement, unavailable at zero. Always show the count
out of 20 alongside the fraction. Separately count both sides accepting a
defective claim out of ten defects, and both flagging a supported claim out
of ten controls. These indicators overlap the partition: two different
defect labels can still be a shared false alert. A substantive judgment of
insufficient evidence is a decision, not a blank.

The [FDA statistical reporting guidance, sections 4 and 6](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/statistical-guidance-reporting-results-studies-evaluating-diagnostic-tests-guidance-industry-and-fda)
distinguishes agreement from correctness and warns against dropping equivocal
results. This is a design analogy, not an application of diagnostic-test
requirements or estimates to people. The exercise key is a constructed
reference. Do not infer reviewer independence, causal improvement, population
agreement or suitability for deployment from these paired synthetic cases.

## Mask answers without claiming verified blinding

Keep the answer key, expected labels and pair mapping outside the practice kit.
Inspect filenames, ordering, metadata, comments and visible hints for answer cues.
Use neutral instructions, consistent presentation and no correctness feedback
before the declared feedback point. Do not remove evidence needed to reason about
the claim. Government user-research guidance warns that leading tasks and prompts
can steer responses.
[GDS moderated-testing advice](https://userresearch.blog.gov.uk/2019/08/05/advice-for-better-moderated-usability-testing/)

Public source code, prior exposure, recognizable pairs or access to the coordinator
materials can defeat the intended masking. Shuffled order and byte pins do not
prove secrecy, reviewer independence or absence of assistance. Call this an
answer-key-separated practice exercise, not a validated blinded experiment.

## Distinguish replay from independent reproduction

A fresh maintainer run demonstrates local repeatability. Another agent, account
or machine controlled by the same team does not establish independent reproduction.
A defensible later reproduction requires another team to obtain the declared
results, retain exact materials and failures, document environment and assistance,
and disclose relevant relationships. Matching receipts alone do not prove this.
ACM SIGIR distinguishes results obtained by another team from merely available
or functional artifacts. No ACM badge is claimed here.
[ACM SIGIR reproduction criteria](https://sigir.org/general-information/acm-sigir-artifact-badging/)

Use synthetic responses only. Do not collect identities, personnel assessments,
private case records or human-study data through this exercise. Any later study
needs separate authority, privacy review and appropriate participant protections.
Neither a perfect reference replay nor a high practice score demonstrates
compliance, deployment suitability or measured public benefit.
