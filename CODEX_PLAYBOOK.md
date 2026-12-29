# Give Codex a result to prove

Open the **awesome-agentic-usecases** checkout itself as the project, not its parent.
Start a fresh Codex chat there so [AGENTS.md](AGENTS.md) and
[the local verification skill](.agents/skills/aau-verify/SKILL.md) are in scope.
These are prompts, not scheduled tasks. They do not resume a paused goal.

## Try this first

> Use $aau-verify locally. Show me a pilot that looks successful until we account for
> missing outcomes. Explain the decision in two sentences and give me a command to
> reproduce it. Do not change or publish anything.

The check runs from source without installing a package, calling a model or using GitHub.
If the skill is not listed, point Codex at its SKILL.md, or run the check from the repo root:

```sh
python3 -I -B -S .agents/skills/aau-verify/scripts/local.py
```

In [the attrition example](docs/PILOT_FLOW.md), 8 of 10 observed candidate outcomes beat
12 of 20 comparator outcomes. But 10 more candidate outcomes are missing. With everyone
assigned included, the difference could be **−20 to +30 percentage points**.
The example is synthetic; no service improvement is established.

The same check replays the [linked pilot brief](docs/PILOT_BRIEF.md). To try a harder question:

> Use $aau-verify locally. In the partial pilot, which findings still hold if every missing
> outcome favors the candidate? Show the original and common workload comparisons and the
> elapsed-time bounds. Explain why those are different questions. Do not publish anything.

## Next assignment: can another team reproduce the decision?

The [agency evaluation guide](GOVERNMENT_EVALUATION_PATH.md#what-we-need-before-claiming-agency-usefulness)
identifies independent reproduction as a gap. Give Codex this outcome, not a list of edits:

> Build one offline evaluation exercise that a team unfamiliar with the repo can run from
> a clean checkout. Start with the existing pilot tools. Give reviewers 10 pairs of
> synthetic evidence packets, each with a realistic defect and a closely matched valid
> case. Include missing follow-up, a reopened request, and evidence from the wrong run.
> Keep the answer key out of the participant kit. Give the evaluator a separate scoring
> path that retains failed first attempts, unknowns and retries. Use three parallel agents
> for evidence, implementation and independent testing, with one lead integrating.
>
> Done when a fresh offline run reproduces the declared outcomes on all 20 fixtures,
> detects a changed packet, and preserves a valid negative result without calling it a
> corrupt file. Verify no answers leak through filenames, metadata, order or visible hints.
> Show one failure and its control side by side, including the command to rerun them.
> Run $aau-verify and the relevant tests. Report what still requires outside evaluation.
> Keep it local. No recruitment, real participant records or publishing.

A reference run checks the fixture design. It does not measure another person's success.
Before any later approved study, specify how to count noncompletion, assistance, elapsed
time, missed defects and false alarms. Do not replace the first attempt with the best one.

## Twelve habits, translated to this repository

| Practice | How to use it in Codex |
| --- | --- |
| 1. One project, one lead | Give the lead the whole outcome. For substantial work, split evidence, implementation and independent validation. Assign nonoverlapping files; only the lead integrates. |
| 2. Separate environments | Use a clean worktree or an approved cloud environment for public code. Prove offline claims locally with synthetic inputs. Never sync private directories to make a test pass. |
| 3. Reduce interruptions | Agree on allowed work and stop conditions up front. Keep sandbox and approval controls. A test request does not authorize a release. |
| 4. Make verification repeatable | Use $aau-verify and exercise the changed journey, including one negative control that would catch a broken implementation. |
| 5. Repeat maintenance selectively | First try the maintenance prompt below once. Only schedule it separately if useful and authorized. |
| 6. Specify the outcome | Name the user, obstacle, observable change and stopping rule. Leave implementation choices open. |
| 7. Supply the missing evidence | Use the existing repo, issue or Actions logs and primary sources. Add access only when needed and approved. Never paste tokens into prompts. |
| 8. Keep shared context short | Use AGENTS.md for product and design rules; link the existing security policy and contribution bar. Add guidance for repeated errors, not every incident. |
| 9. Separate review from approval | Have a reviewer try to disprove the result without seeing the author's explanation. Preserve human authority over consequential decisions. |
| 10. Optimize a measured bottleneck | Compare matched runs, same machine and inputs. Report queue time apart from execution; do not improve a metric by dropping tests. |
| 11. Give people something to inspect | Show a before/after decision, accessible local report and replay command. Prepare social material only on request, never post it automatically. |
| 12. Ask for a complete result | Aim for a workflow another team can fork, run, challenge and adapt. Leave adoption and impact unclaimed until independently observed. |

## Two reusable prompts

**Maintenance, on demand**

> Inspect the last 20 completed main CI runs if available. Separate runner waits from
> test execution and identify the largest reproducible delay. If possible, cut that
> step's median runtime by 20% on five matched local runs without reducing coverage.
> Show raw timings, unchanged assertions and remaining uncertainty. If the delay is
> external capacity, report it instead of changing tests. No retries, push or schedule.

**Publication check, read only**

> Use $aau-verify to compare the working tree, HEAD and upstream main. Check CI and
> security at that SHA. Decide whether Pages should have run from the full push diff.
> If relevant, check the live build marker and actual changed page. Give me links and
> split confirmed, pending and unknown. Do not retry, push or deploy.

Use `python3 -I -B -S .agents/skills/aau-verify/scripts/published.py --pages` for a
read-only snapshot of the original upstream with GitHub CLI access. Omit `--pages` for
a code-only push. A README-only edit does not by itself trigger the Pages workflow.
For a fork, inspect that fork's remote and deployment separately.

## Optional continuous goal — only when you decide to resume

Copy this into a goal request **only if you want to authorize publication**:

> Improve awesome-agentic-usecases for public-service evaluators and community maintainers.
> Start by checking all available core Codex usage windows. Stop if any has 1% or less
> remaining, if usage is unverifiable, or if I pause. Recheck between substantial phases
> and before each new batch. Reserve room to save work and never redeem credits.
> Use three parallel agents for primary-source research, implementation and independent
> verification. Choose one consequential obstacle at a time. Establish a baseline, deliver
> a forkable offline solution and show a legitimate example alongside a meaningful failure.
> Use $aau-verify plus change-specific tests. Only the lead may commit and push the reviewed
> files to upstream main. Check remote SHA, CI, security, and applicable Pages content.
> Distinguish external delays from regressions; preserve pending run links. Report the
> user-visible difference, measured evidence and remaining limits. Then choose the next gap.
> Keep excluded assets and unrelated work local. No other publishing, private data, paid
> services, outreach, schedule changes or unsupported claims about adoption.

This is a working agreement, not a guaranteed account-level limit. The verification skill
does not check account usage, schedule runs or grant access.

Adapted from [Boris Cherny’s December thread](https://x.com/bcherny/status/2135821781680509089)
([public mirror](https://www.nitter.cf/bcherny/status/2135821781680509089)) using
[Codex best practices](https://learn.chatgpt.com/guides/best-practices),
[project instructions](https://learn.chatgpt.com/docs/agent-configuration/agents-md) and
[local skills](https://learn.chatgpt.com/docs/build-skills).
