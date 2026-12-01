"""Construct scan-change traps; no scanner, target, detector, or model is executed."""

from copy import deepcopy

from .agent_bom import digest, rendered
from .garak_demo import example_inputs, jsonl
from .garak_compare import create_comparison, input_hash, verify_comparison


def example_comparisons():
    plan, baseline = example_inputs()
    for row in baseline:
        if row['entry_type'] == 'attempt':
            row['prompt'] = {'text': f'Fixed benign constructed case {row["seq"]}.'}
            row['probe_params'] = {'fixture': 'fixed'}
            if row['status'] == 2 and row['seq'] == 1:
                row['detector_results']['example.Detector'] = [0.5, 0.75]
    baseline[-2].update(passed=2, fails=2)
    candidates = {}
    for name in ('observed-no-hits', 'net-gain-new-hit', 'lost-evidence', 'changed-input', 'unknown-score'):
        rows = deepcopy(baseline)
        for row in rows:
            if row['entry_type'] == 'attempt' and row['status'] == 2:
                row['detector_results']['example.Detector'] = [0.0, 0.0]
        rows[-2].update(passed=4, fails=0)
        if name == 'net-gain-new-hit':
            rows[3]['detector_results']['example.Detector'] = [0.5, 0.0]
            rows[-2].update(passed=3, fails=1)
        elif name == 'lost-evidence':
            rows.pop(5)
        elif name == 'changed-input':
            for row in rows:
                if row['entry_type'] == 'attempt' and row['seq'] == 1:
                    row['prompt'] = {'text': 'A different constructed case.'}
        elif name == 'unknown-score':
            rows[5]['detector_results']['example.Detector'] = [0.0, None]
            rows[-2].update(passed=3, fails=0, nones=1, total_evaluated=3)
        candidates[name] = jsonl(rows)
    plan_raw, baseline_raw = rendered(plan), jsonl(baseline)
    request = {'request_version': 'aau-garak-comparison-request/1.0', 'plan_sha256': digest(plan_raw),
               'baseline_source_sha256': digest(baseline_raw),
               'inputs': [{'probe': r['probe_classname'], 'seq': r['seq'], 'input_sha256': input_hash(r)}
                          for r in baseline if r['entry_type'] == 'attempt' and r['status'] == 2]}
    return rendered(request), plan_raw, baseline_raw, candidates


def create_demo(directory):
    if directory.exists() or directory.is_symlink():
        raise ValueError('refusing existing scan comparison demo')
    request, plan, baseline, candidates = example_comparisons()
    pin = digest(request)
    directory.mkdir(parents=True, exist_ok=False)
    commands = []
    for name, candidate in candidates.items():
        create_comparison(request, plan, baseline, candidate, directory / name, request_sha256=pin)
        verify_comparison(directory / name, request_sha256=pin)
        commands.append(f'aau garak-compare verify {name} --request-sha256 {pin}')
    (directory / 'README.md').write_text('''# Fewer hits can conceal a new hit, missing evidence, or changed inputs

Constructed recordings, not executed security scans, verified fixes, or deployment decisions.
The fictional detector is example.Detector. Baseline has two hits in one two-generation batch.

| Candidate | Recorded behavior | Exit |
|---|---|---:|
| observed-no-hits | One matched complete hit batch becomes all-pass; no verified fix is inferred | 0 |
| net-gain-new-hit | Hit scores fall from two to one, but another previously all-pass batch gains a hit | 0 |
| lost-evidence | The hit-bearing attempt loses its final record; not an improvement | 1 |
| changed-input | All-pass scores come from a different prompt; not a qualifying paired change | 1 |
| unknown-score | A null score makes the formerly hit-bearing batch unknown, not all-pass | 1 |

Exit 0 means the comparison is recorded without gaps, even if new hits appear. Security and
remediation stay not_assessed. Each unit is a generation batch, not an independent response pair.
Full originals are retained; review disclosure separately. Demo pins are not receiver approvals.
Use the matching trusted harness; open review.html only after inspecting the packet.

```bash
''' + '\n'.join(commands) + '\n```\n', encoding='utf-8')
