# Working on Awesome Agentic Use Cases

Help a real user make a better decision. For an open-ended improvement, identify who is
stuck, what they cannot do today, and a repeatable way to show the difference. Prefer one
complete, reusable workflow to several disconnected demos. Stars and forks are not outcomes.

- **Product:** Start with [START_HERE.md](START_HERE.md). For public-sector work, check
  [the evaluator path](GOVERNMENT_EVALUATION_PATH.md) and cite primary sources. Distinguish
  recorded results, synthetic exercises, independent reproduction and field evidence.
  Never imply government adoption, authorization, compliance or public benefit without proof.
- **Design:** Show a realistic failure beside its closest valid counterpart. Explain what
  changed, uncertainty and the next human decision. Keep reports keyboard-usable, legible on
  narrow screens and usable offline where intended. Edit generators before derived artifacts.
- **Safety:** Follow [SECURITY.md](SECURITY.md) and [CONTRIBUTING.md](CONTRIBUTING.md).
  Use synthetic data by default. Leave `output/`, `social-assets/`, `tmp/` and unrelated work
  alone. No paid runs, outreach, private-data collection, tags, releases or package publishing
  without separate approval. Repository instructions do not grant permission to push.

For a trusted checkout, start a quick check with
`python3 -I -B -S .agents/skills/aau-verify/scripts/local.py`. Also run the affected tests
and exercise the actual user path. See [the verification skill](.agents/skills/aau-verify/SKILL.md)
for scope and [the Codex playbook](CODEX_PLAYBOOK.md) for example assignments.
When publishing is requested, stage only reviewed files. Report the exact commit, CI, security
and applicable live result separately. A green deployment can coexist with failing CI.
