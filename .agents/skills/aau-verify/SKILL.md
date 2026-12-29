---
name: aau-verify
description: "Verify an awesome-agentic-usecases (AAU) change, replay synthetic pilot reports, or check whether this checkout was pushed and deployed. Use for AAU verification and release-status questions, not for publishing."
---

# Verify AAU

Run from the root of a trusted AAU checkout. Choose only the checks relevant to the request.
This skill does not grant permission to install, modify a checkout, retry CI, push or deploy.

## Local behavior

1. Name the affected user and a falsifiable outcome. Inspect `git status -sb` and the intended
   diff, including new files. For a review, report findings without fixing them.
2. For a quick baseline run `python3 -I -B -S .agents/skills/aau-verify/scripts/local.py`
   (Python 3.11+). This checks the catalog, pilot-flow, pilot-window and a linked pilot brief
   in disposable directories. The brief checks deadline, workload and time bounds against
   fixed expectations and rejects another case's event history under the original controls.
   Exit 1 from a pilot verifier can mean *correctly flagged evidence*. The smoke expects exact
   outcomes and requires exit 2 for changed reports. Generated demo pins are not independent evidence.
3. Exercise the actual change beyond that baseline. Follow the applicable jobs in
   `.github/workflows/ci.yml`. Run the closest valid control and a failure that the previous
   behavior would miss. Compare the user-visible artifact against an independently stated expectation.
   A demo's own assertions alone are insufficient.

| Change | Additional evidence |
| --- | --- |
| CLI or analysis | Relevant tests under `harness/tests`, a documented command from a fresh directory, malformed input and replay. For shared behavior run `python -m pytest -q harness/tests` in the prepared dev environment. |
| Lab or catalog | Affected lab's tests and mock evaluation in scratch space, catalog, generated outputs and receipt integrity per CONTRIBUTING.md. Never replace recorded results with mock runs. |
| HTML or Pages | Follow `harness/browser-tests/README.md`: exercise real navigation, keyboard, narrow layout and relevant accessibility checks. Build in a disposable clean checkout. Check the changed page itself. |
| Package or workflow | Check the package inventory and installed wheel outside the checkout; for Actions run `python docs/check_supply_chain.py` and `python workflow-dependency-trust/aau_action_trust.py verify`. |

If a required dependency, authority or source is missing, identify the untested boundary. Do not
downgrade a test to obtain a pass. Never read local asset contents for verification.

## Is it pushed or live?

For status only, skip running project code. Inspect the helper first on an unfamiliar branch.
With GitHub read access and `gh`, run:

```sh
python3 -I -B -S .agents/skills/aau-verify/scripts/published.py --pages
```

This checks the fixed upstream `immu4989/awesome-agentic-usecases`, not a fork. The SHA and
Actions results describe remote main, not uncommitted files. Omit `--pages` for a push-only
check; it still reports any Pages run. The helper uses only GETs, sends no local file contents,
and reads the workbook marker only with `--pages`. A matching marker does not verify every URL.

- `0`: requested checks matched. `1`: inspect dirty files, mismatch, missing run or non-success.
  `2`: snapshot unavailable; never infer success from an unavailable check.
- For a site change compare the actual live response with the tested build, including navigation
  or download behavior where applicable. For a multi-commit push use the full pre-push-to-head
  diff and the Pages workflow's path filters; absent run alone does not establish inapplicability.
- For queued or failed CI, inspect the job steps and annotations. Distinguish no runner, failed
  assertions and skipped coverage. A local pass does not replace a hosted check.

Report the tested scope, revision, skipped checks, remaining uncertainty and one actionable next
step. Link matching runs when available. Keep synthetic results separate from adoption claims.
