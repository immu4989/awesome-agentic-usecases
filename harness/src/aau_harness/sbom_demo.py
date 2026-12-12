"""Constructed native SBOM receiving contrasts, never observed production inventories."""

from copy import deepcopy

from .agent_bom import digest, rendered
from .sbom_review import PROFILE, create_pack, verify_pack


VARIANTS = ('explicit-direct-lists', 'legitimate-cycle', 'same-purl-distinct-refs', 'missing-leaf-row',
            'implicit-list', 'duplicate-reference', 'duplicate-graph-row', 'dangling-edge',
            'custom-lifecycle', 'wrong-root-version', 'noncascading-composition', 'assembly-not-dependency')
COMPLETE = ('explicit-direct-lists', 'legitimate-cycle', 'same-purl-distinct-refs')


def demo_inputs(variant='explicit-direct-lists'):
    if variant not in VARIANTS:
        raise ValueError('sbom_demo_variant_invalid')
    plan = {'plan_version': 'aau-sbom-review-plan/1.0', 'profile': PROFILE,
            'expected_root': {'name': 'constructed-app', 'version': '1.0.0', 'purl': 'pkg:generic/constructed-app@1.0.0', 'sha256': None},
            'accepted_lifecycle_phases': ['build'], 'as_of': '2026-01-03T00:00:00Z', 'max_age_seconds': 86400,
            'required_component_purls': ['pkg:generic/constructed-library@2.0.0'], 'dependency_policy': 'explicit-direct-lists'}
    source = {'bomFormat': 'CycloneDX', 'specVersion': '1.7', 'metadata': {
        'timestamp': '2026-01-02T12:00:00Z', 'lifecycles': [{'phase': 'build'}],
        'component': {'type': 'application', 'bom-ref': 'root', 'name': 'constructed-app', 'version': '1.0.0',
                      'purl': 'pkg:generic/constructed-app@1.0.0'}},
        'components': [{'type': 'library', 'bom-ref': 'library', 'name': 'constructed-library', 'version': '2.0.0',
                        'purl': 'pkg:generic/constructed-library@2.0.0'}],
        'dependencies': [{'ref': 'root', 'dependsOn': ['library']}, {'ref': 'library', 'dependsOn': []}]}
    if variant == 'legitimate-cycle':
        source['dependencies'][1]['dependsOn'] = ['root']
    elif variant == 'same-purl-distinct-refs':
        extra = deepcopy(source['components'][0])
        extra['bom-ref'] = 'another-instance'
        source['components'].append(extra)
        source['dependencies'][0]['dependsOn'].append('another-instance')
        source['dependencies'].append({'ref': 'another-instance', 'dependsOn': []})
    elif variant == 'missing-leaf-row':
        source['dependencies'].pop()
    elif variant == 'implicit-list':
        del source['dependencies'][1]['dependsOn']
    elif variant == 'duplicate-reference':
        source['components'].append(deepcopy(source['components'][0]))
    elif variant == 'duplicate-graph-row':
        source['dependencies'].append({'ref': 'library', 'dependsOn': ['root']})
    elif variant == 'dangling-edge':
        source['dependencies'][0]['dependsOn'].append('not-supplied')
    elif variant == 'custom-lifecycle':
        source['metadata']['lifecycles'] = [{'name': 'build'}]
    elif variant == 'wrong-root-version':
        source['metadata']['component']['version'] = '1.0.1'
    elif variant == 'noncascading-composition':
        source['dependencies'].pop()
        source['compositions'] = [{'aggregate': 'complete', 'dependencies': ['root']}]
    elif variant == 'assembly-not-dependency':
        source['metadata']['component']['components'] = source.pop('components')
        source['dependencies'] = []
    return plan, source


def create_demo(directory):
    if directory.exists() or directory.is_symlink():
        raise ValueError('sbom_demo_output_exists')
    directory.mkdir(parents=True, exist_ok=False)
    for variant in VARIANTS:
        plan, source = demo_inputs(variant)
        raw = rendered(plan)
        report = create_pack(raw, rendered(source), directory / variant, plan_sha256=digest(raw))
        if report['exit_code'] != int(variant not in COMPLETE):
            raise ValueError('sbom_demo_expectation_failed')
        verify_pack(directory / variant, plan_sha256=digest(raw))
    with (directory / 'README.txt').open('x', encoding='utf-8') as stream:
        stream.write('Twelve constructed CycloneDX 1.7 scope deliveries, not measured production inventories.\n'
                     'Explicit lists, legitimate cycles and distinct references sharing one PURL can have no diagnostic tripwires.\n'
                     'Missing graph rows, unspecified lists, ambiguous references and lifecycle gaps remain visible.\n'
                     'Assembly nesting is not dependency; composition scope never cascades.\n'
                     'Security, software identity, completeness, signatures and conformance remain not assessed.\n'
                     'Replay: aau sbom-review verify FOLDER --plan-sha256 INDEPENDENT_PIN\n')
