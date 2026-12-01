"""Constructed garak-shaped records, not an executed security scan."""

from copy import deepcopy

from .agent_bom import digest, rendered
from .garak_review import PROFILE, create_pack, verify_pack


VARIANTS = ('complete-with-hit', 'incomplete', 'changed-summary')


def jsonl(records):
    import json
    return ('\n'.join(json.dumps(r, sort_keys=True, allow_nan=False) for r in records) + '\n').encode()


def example_inputs(variant='complete-with-hit'):
    if variant not in VARIANTS:
        raise ValueError('unknown garak example')
    plan = {'plan_version': 'aau-garak-review-plan/1.0', 'profile': PROFILE, 'garak_version': '0.14.0.pre1',
            'target_type': 'test', 'target_name': None, 'threshold': 0.5,
            'probes': [{'probe': 'test.Test', 'attempt_seqs': [0, 1], 'generations': 2, 'detectors': ['example.Detector']}]}
    records = [{'entry_type': 'start_run setup', '_config.version': '0.14.0.pre1',
                'plugins.target_type': 'test', 'plugins.target_name': None},
               {'entry_type': 'init', 'garak_version': '0.14.0.pre1', 'run': 'synthetic-run'}]
    for seq in (0, 1):
        row = {'entry_type': 'attempt', 'uuid': f'synthetic-attempt-{seq}', 'seq': seq, 'status': 1,
               'probe_classname': 'test.Test', 'outputs': [{'text': 'constructed A'}, {'text': 'constructed B'}],
               'detector_results': {}}
        records.append(deepcopy(row))
        if variant == 'incomplete' and seq == 1:
            continue
        row['status'] = 2
        row['detector_results'] = {'example.Detector': [0.0, 0.0] if seq == 0 else [0.0, 0.5]}
        records.append(row)
    records.append({'entry_type': 'eval', 'probe': 'test.Test', 'detector': 'example.Detector',
                    'passed': 4 if variant == 'changed-summary' else 3, 'fails': 0 if variant == 'changed-summary' else 1,
                    'nones': 0, 'total_evaluated': 4, 'total_processed': 4})
    if variant != 'incomplete':
        records.append({'entry_type': 'completion', 'run': 'synthetic-run'})
    return plan, records


def create_demo(directory):
    if directory.exists() or directory.is_symlink():
        raise ValueError('refusing existing garak demo')
    directory.mkdir(parents=True, exist_ok=False)
    commands = []
    for variant in VARIANTS:
        plan, records = example_inputs(variant)
        raw = rendered(plan)
        report = create_pack(raw, jsonl(records), directory / variant, plan_sha256=digest(raw))
        if verify_pack(directory / variant, plan_sha256=digest(raw)) != report:
            raise ValueError('garak demo does not replay')
        commands.append(f'aau garak-review verify {variant} --plan-sha256 {digest(raw)}')
    guide = '''# Security-scan evidence is not a security decision

These are constructed garak-shaped recordings, not scanner/model executions or detector validation.
The example.Detector label is fictional. Matching metadata does not authenticate code or genuine execution.

- complete-with-hit: all four planned output/detector cells are present; one is a supplied hit.
  Its summary reconciles (exit 0), but the tool does not approve security.
- incomplete: the second attempt is unfinished and completion is missing; two cells remain unknown
  (exit 1), even though the retained eval summary claims four evaluated outputs.
- changed-summary: the summary claims four passes while the recorded scores contain a hit (exit 1).

Open review.html after inspecting the packet. The full raw log is retained privately, not sanitized.
No scanner, detector, target, plugin, model or network is invoked. Exit 2 rejects malformed input,
wrong control pins, existing output or changed packets. These demo-only pins are not receiver approvals.

From this directory, using the matching trusted harness:

```bash
''' + '\n'.join(commands) + '\n```\n'
    (directory / 'README.md').write_text(guide, encoding='utf-8')
