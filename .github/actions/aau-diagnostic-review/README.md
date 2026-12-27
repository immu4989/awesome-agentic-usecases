# Replay a diagnostic without running supplier code

A receiver can check a saved diagnostic in a **data-only workspace**, keep the result for an
authorized reviewer, and reproduce it later in another workspace. This Action uses the harness
in its own reviewed checkout. It does not install software, run a model, clone the supplier's
repository, upload evidence or grant approval.

Use a trusted Linux runner with Bash, Python 3.11+ available as `python`, and a read-only copy of
the complete native packet in the workspace. The packet must remain unchanged during the run.
Use a packet produced by the matching trusted implementation. Native replay compares source
fingerprints too: different builds or changed LF line endings can invalidate an otherwise
unchanged transfer, even if the input pins still match.
Review and pin a full Action commit following [GitHub's secure use guidance](https://docs.github.com/en/actions/reference/security/secure-use).
The receiver, not the sender, controls the workflow, Action revision, expected profile and all pins.
Do not run an untrusted checkout as a local Action or derive expected hashes from delivered files.

## 1. Export and replay before reporting

Replace `REVIEWED_FULL_COMMIT_SHA` with an audited 40-character commit containing this Action.
This is a **step** in an existing trusted job after approved delivery, not a workflow that retrieves
evidence. The job can use `permissions: {}` if no other step needs token access.

```yaml
- name: Check outcome history and the underlying observations
  id: review
  uses: immu4989/awesome-agentic-usecases/.github/actions/aau-diagnostic-review@REVIEWED_FULL_COMMIT_SHA
  with:
    profile: outcome-revision
    packet: received/revision
    request-sha256: ${{ vars.REVIEWED_REVISION_REQUEST_SHA256 }}
    presentation: review-result
```

Supply **only** the hashes required by the selected profile. Use lowercase SHA-256 of the exact
approved bytes. A plan pin is not a signature on subsequent observations.

| Profile | Required inputs in addition to `packet`, `presentation` and `profile` |
| --- | --- |
| `exposure-review` | `plan-sha256` |
| `outcome-monitor` | `plan-sha256`, `outcomes-sha256` |
| `outcome-revision` | `request-sha256` |
| `grader-exposure` | `exposure-plan-sha256`, `judgments-sha256` |
| `case-mix` | `request-sha256` |

For a [case-mix comparison](../../../harness/README.md#compare-changing-cohorts-with-a-fixed-case-mix),
use `profile: case-mix` and the separately approved case-mix request hash. The two CI checks
cover recorded regressions and unavailable evidence. Read `summary.md` for the raw and fixed
comparisons, declining or unavailable channels and the decomposition when supported. A missing
channel is not a zero rate, and checks are not independent people or trials.

Paths are separate workspace-relative folders. Use letters, digits, dot, hyphen or underscore in
each component, separated by forward slashes. No absolute paths, links, traversal, overlap, or
missing parents. Export requires a new destination and replays it before emitting verified counts.

### If the delivery is an AAU evidence bag

Set `transport: bag` explicitly and point `packet` at the **bag root**, not its `data/` folder.
Keep the transfer digest separately from the request, plan or observation digests above.
For example, check both the delivery and the recorded outcomes in a single step:

```yaml
- name: Review the transferred outcomes against the receiver's plan
  uses: immu4989/awesome-agentic-usecases/.github/actions/aau-diagnostic-review@REVIEWED_FULL_COMMIT_SHA
  with:
    transport: bag
    packet: received/monitor-bag
    bag-tagmanifest-sha256: ${{ vars.REVIEWED_TRANSFER_SHA256 }}
    profile: outcome-monitor
    plan-sha256: ${{ vars.REVIEWED_PLAN_SHA256 }}
    outcomes-sha256: ${{ vars.REVIEWED_OBSERVATIONS_SHA256 }}
    presentation: monitor-review
```

An empty transfer variable in bag mode fails closed. The default `native` mode rejects a
nonempty transfer pin. For independent replay use `mode: verify`, the same transport and pins,
the **entire** bag (including empty directories), and the saved presentation. A bare packet
cannot stand in for that bag. Each replay checks the captured payload without reopening
`data/`; export and verification are separate captures. A matching transfer can still exit 1.
No digest is added to the runner summary; the local presentation contains sensitive hashes.

## 2. Preserve the result, including an adverse one

| Exit | Meaning | Handling |
| --- | --- | --- |
| 0 | Native replay has no recorded flags | Keep the limitations; this is not acceptance. |
| 1 | Verified diagnostic with findings or unavailable checks | Keep the failed job and review the report. Replaying it still returns 1. |
| 2 | Rejected controls, data, destination or replay | No verified counts. Treat any partial files as invalid. |

The Action writes only fixed text and numeric counts to its step summary. Its numeric outputs are
`exit-code`, `checks`, `failures` and `errors`. Do not interpret missing outputs as zero, rely on a
later step running after failure, or count these overlapping checks as independent observations.
The complete presentation (`report.json`, `manifest.json`, `summary.md`, `junit.xml`) remains local.
The presentation is **not** a copy of the source evidence.

Decide whether and how to retain evidence before starting. A hosted workspace is temporary.
If authorized, use a separate, access-controlled retention step that also handles failed jobs,
without changing the job outcome. Keep the original packet **including empty directories**, the
four presentation files, the reviewed Action revision and independent controls. Check logs, file
names, small groups and hashes for disclosure risk. GitHub's [artifact digest check](https://docs.github.com/en/actions/tutorials/store-and-share-data#validating-artifacts)
does not replace native replay. There is no automatic upload here.

## 3. Verify in a separate workspace

Transfer the originals and presentation through your approved channel. Keep independent pins
under receiver control. Run the same pinned step with the new paths and `mode: verify`:

```yaml
- name: Verify a retained presentation against its original packet
  uses: immu4989/awesome-agentic-usecases/.github/actions/aau-diagnostic-review@REVIEWED_FULL_COMMIT_SHA
  with:
    mode: verify
    profile: outcome-revision
    packet: restored/revision
    presentation: restored/review-result
    request-sha256: ${{ vars.REVIEWED_REVISION_REQUEST_SHA256 }}
```

Try the [local synthetic CLI walkthrough](../../../harness/README.md#publish-source-pinned-diagnostics-without-turning-warnings-into-approval)
before connecting real evidence. In `later-arrivals`, the earlier record is unchanged but eight
results arrive late. Export and independent verification both return 1. In `reordered`, both
return 0. A valid but substituted control with the wrong request pin must return 2.

This verifies consistency against selected inputs, not provenance, the adequacy of the study,
independent sampling, compliance or deployment authority.
