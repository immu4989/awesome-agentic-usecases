"""Constructed OpenACR claims, not actual vendor findings or test executions."""

from .agent_bom import digest, rendered
from .openacr_review import create_pack, verify_pack


CATALOG = b'''title: Synthetic catalog; not an official methodology
components:
  - {id: web}
  - {id: software}
terms:
  - {id: supports}
  - {id: partially-supports}
  - {id: does-not-support}
  - {id: not-applicable}
  - {id: not-evaluated}
chapters:
  - id: success_criteria_level_a
    criteria:
      - {id: "1.1.1", components: [web, software]}
'''
SOURCE = b'''title: Synthetic vendor claim example
product: {name: Fictional portal, version: "1"}
author: {email: nobody@example.invalid}
evaluation_methods_used: Constructed declarations only; no person tested a product.
catalog: synthetic-catalog
chapters:
  success_criteria_level_a:
    criteria:
      - num: "1.1.1"
        components:
          - name: web
            adherence: {level: supports, notes: Constructed remarks are not evidence.}
'''
VARIANTS = ('declared-support', 'missing-component', 'disabled-chapter', 'partial-support',
            'not-evaluated', 'duplicate-claim', 'unknown-level', 'missing-remarks')


def demo_inputs():
    plan = {'plan_version': 'aau-openacr-plan/1.0', 'product_name': 'Fictional portal', 'product_version': '1',
            'catalog_id': 'synthetic-catalog', 'catalog_sha256': digest(CATALOG),
            'required': [{'chapter_id': 'success_criteria_level_a', 'criterion_id': '1.1.1',
                          'component_id': 'web', 'allow_not_applicable': False}]}
    return plan, SOURCE, CATALOG


def create_demo(directory):
    if directory.exists() or directory.is_symlink():
        raise ValueError('openacr_demo_already_exists')
    # Dependency and input checks happen before creating a learning folder.
    from .openacr_yaml import parse_yaml
    parse_yaml(SOURCE)
    directory.mkdir(parents=True, exist_ok=False)
    for variant in VARIANTS:
        plan, source, catalog = demo_inputs()
        if variant == 'missing-component':
            plan['required'][0]['component_id'] = 'software'
        elif variant == 'disabled-chapter':
            source = source.replace(b'    criteria:', b'    disabled: true\n    criteria:')
        elif variant == 'partial-support':
            source = source.replace(b'level: supports', b'level: partially-supports')
        elif variant == 'not-evaluated':
            source = source.replace(b'level: supports', b'level: not-evaluated')
        elif variant == 'duplicate-claim':
            source += b'          - name: web\n            adherence: {level: does-not-support, notes: Conflicting declaration.}\n'
        elif variant == 'unknown-level':
            source = source.replace(b'level: supports', b'level: unsupported-label')
        elif variant == 'missing-remarks':
            source = source.replace(b', notes: Constructed remarks are not evidence.', b'')
        raw = rendered(plan)
        report = create_pack(raw, source, catalog, directory / variant, plan_sha256=digest(raw))
        if report['exit_code'] != int(variant != 'declared-support'):
            raise ValueError('openacr_demo_expectation_failed')
        verify_pack(directory / variant, plan_sha256=digest(raw))
    (directory / 'README.txt').write_text(
        'Eight synthetic declaration examples; no human testing or vendor assessment occurred.\n'
        'declared-support returns 0 only for this bounded intake, never for conformance.\n'
        'The other seven retain missing, disabled, duplicate, unknown or adverse declarations.\n'
        'Replay each with: aau openacr-review verify FOLDER --plan-sha256 INDEPENDENT_PLAN_PIN\n'
        'Demo plan pins are examples, not production receiving controls. Retain all six packet files.\n', encoding='utf-8')
