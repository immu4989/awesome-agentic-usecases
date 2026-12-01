"""Fixed synthetic original-material bindings; not authentic transcripts or actual human review."""

from pathlib import Path
import tempfile

from .agent_bom import digest, rendered
from .evidence_index import create_index, verify_index
from .grader_materials import create_materials_pack
from .grader_pack_demo import build_inputs as label_inputs


VARIANTS = ('complete-with-false-passes', 'missing-case', 'changed-case', 'changed-rubric')


def build_inputs(directory, variant):
    if variant not in VARIANTS:
        raise ValueError('unknown synthetic materials example')
    request, delivery = label_inputs(directory, 'linked-false-passes')
    plan = (delivery / 'grader/plan.json').read_bytes()
    # These are precisely the fixed byte strings fingerprinted by reference_demo.example_inputs.
    values = [b'constructed authorization rubric', *(f'synthetic evidence {i}'.encode() for i in range(6))]
    source = directory / 'materials-source'
    source.mkdir()
    for index, raw in enumerate(values):
        if variant == 'missing-case' and index == 6:
            continue
        changed = (variant == 'changed-case' and index == 6) or (variant == 'changed-rubric' and index == 0)
        (source / (digest(raw) + '.bin')).write_bytes(raw + b' altered' if changed else raw)
    create_materials_pack(plan, source, delivery / 'materials', plan_sha256=digest(plan))
    request['items'].append({'item_id': 'materials', 'profile': 'grader-materials',
                             'purpose': 'Require the actual rubric/case bytes declared by the reviewed grader plan.',
                             'controls': {'plan_sha256': digest(plan)}})
    request['bindings'].append({'left': {'item_id': 'materials', 'role': 'plan'},
                                'right': {'item_id': 'grader', 'role': 'plan'}})
    return request, delivery


def create_demo(directory):
    if directory.exists() or directory.is_symlink():
        raise ValueError('materials demo refuses existing destination')
    directory.mkdir(parents=True, exist_ok=False)
    commands = []
    for variant in VARIANTS:
        with tempfile.TemporaryDirectory(prefix='aau-grader-materials-') as temporary:
            request, delivery = build_inputs(Path(temporary), variant)
            raw = rendered(request)
            report = create_index(raw, delivery, directory / variant, request_sha256=digest(raw))
            if verify_index(directory / variant, request_sha256=digest(raw)) != report:
                raise ValueError('materials example replay mismatch')
            commands.append(f'aau evidence-index verify {variant} --request-sha256 {digest(raw)}  # exit {report["exit_code"]}')
    guide = '''# Did the delivered materials match the grader's declared evidence?

All materials, judgments, identities, and reasons here are fixed synthetic examples. No transcripts
from real people, model executions, or agency data are used. No human study or approval is claimed.

- complete-with-false-passes: all seven distinct materials match the rubric/case hashes (index exit 0).
  The grader STILL has two validation false passes and three unresolved validation references.
- missing-case: one required case material is absent (index exit 1).
- changed-case: one case file occupies its expected slot but contains different bytes (index exit 1).
- changed-rubric: the rubric slot contains different bytes (index exit 1).

The label-provenance and grader-audit packets verify in every example. The material diagnostics also
recompute, but incomplete or mismatching materials cannot satisfy the required materials item.
Original supplied bytes are retained, including changed bytes; nothing is repaired or normalized.

Open only the generated top-level review.html after inspecting the delivery. Treat retained .bin
contents as untrusted and potentially sensitive. They are not executed, displayed, or parsed by AAU.
Plan bindings connect the materials check to the intended grader audit, not authentic execution.

Replay from this directory with the matching trusted harness. These are demo-only pins; real receiver
controls must be approved and retained independently of supplier-controlled evidence.

```bash
''' + '\n'.join(commands) + '\n```\n'
    (directory / 'README.md').write_text(guide, encoding='utf-8')
