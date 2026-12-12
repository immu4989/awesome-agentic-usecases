"""Review native CycloneDX 1.7 scope and declared relationships without resolving external evidence."""

import argparse
from collections import Counter, deque
from html import escape
from pathlib import Path
import re
import sys

from .agent_bom import AgentBomError, MAX_JSON_BYTES, digest, rendered
from .grader_review import _document, _object
from .inspect_pack import _capture
from .intake_review import _read_request, _sha
from .openvex_review import _instant
from .report_html import STYLE, table


PROFILE = 'cyclonedx-1.7-receiver-scope/1.0'
FILES = {'plan.json', 'source.cdx.json', 'report.json', 'review.html', 'manifest.json'}
PHASES = ('design', 'pre-build', 'build', 'post-build', 'operations', 'discovery', 'decommission')
AGGREGATES = ('complete', 'incomplete', 'incomplete_first_party_only', 'incomplete_first_party_proprietary_only',
              'incomplete_first_party_opensource_only', 'incomplete_third_party_only',
              'incomplete_third_party_proprietary_only', 'incomplete_third_party_opensource_only',
              'unknown', 'not_specified')
SUBJECT_ROLES = ('root', 'product_component', 'product_service')
BOUNDARY = (
    'Bounded receiving review of native CycloneDX 1.7 declarations, not full schema validation, '
    'verified software identity, authentic execution, complete inventory, license analysis, vulnerability '
    'assessment, signature verification, minimum-elements conformance or deployment authorization. '
    'All security, identity, completeness, signature and conformance assessments remain not_assessed. '
    'Root name/version and optional PURL/hash controls compare supplied claims, not installed software or '
    'artifact bytes. SHA-256 hexadecimal letter case is immaterial; PURLs are matched as exact strings '
    'without normalization, aliases or version-range inference. Required PURLs are a minimum subset of '
    'root/product-component inventory, not a complete census, count of distinct packages or reachability '
    'requirement. Authoring tools, pedigree, formulation and other scopes do not satisfy that subset. '
    'All recognized component/service occurrences and all supplied bom-ref declarations are recorded with '
    'paths. The generic bounded bom-ref census is conservative, not a full schema-aware uniqueness proof. '
    'Duplicate references or graph rows are ambiguous; they are never overwritten, merged or unioned. '
    'Absent graph rows mean unknown dependencies. A row with no dependsOn has list_not_explicit state; '
    'only an explicit empty array declares a leaf. This receiving policy is stricter than schema validity. '
    'Assembly nesting is not a dependency edge. provides is separate from dependsOn and does not prove '
    'an implementation is in use. Composition scopes are explicit and do not cascade to children or '
    'transitive dependencies; complete is an unverified assertion. Cycles are legitimate and informational; '
    'at most one witness is returned, never an exhaustive cycle or path enumeration. Reachability covers '
    'only supplied, uniquely resolved dependsOn edges and is not a complete runtime dependency claim. '
    'Missing metadata stays unavailable. Lifecycle controls inspect official phase enums, not free text, '
    'namespaced properties, file names or a favorable phase among conflicting scopes. Freshness uses exact '
    'nanoseconds against the independently supplied as_of, never the system clock. The timestamp profile '
    'supports known UTC offsets and at most nine fractional digits, not leap seconds or unknown -00:00. '
    'All input occurrences, malformed records and private text remain in the original source; this is '
    'not sanitization or permission to disclose. No schema, URL, endpoint, BOM-Link, signature, attachment, '
    'source artifact, script, model or network request is opened, decoded or executed. '
    'Exit 0 means no receiving diagnostic tripwires, not approval or completeness. Exit 1 preserves '
    'receiving gaps. Exit 2 rejects invalid controls, unsupported envelopes, resource limits or failed '
    'replay. Limits: 2 MB per member, 1000 inventory occurrences across roles, 4000 bom-ref declarations, '
    '2000 graph rows, 5000 graph/composition reference occurrences, 500 compositions, 50000 JSON nodes, '
    'depth 40 and JSON-pointer length 2048. No truncation. Independent plan pins bind exact controls, '
    'not authenticity. Retain the complete packet and matching trusted harness. Capture is not atomic.'
)


def _fail(code):
    raise AgentBomError('sbom_review_' + code)


def _text(value, limit=1000):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= limit


def _hex(value):
    return isinstance(value, str) and re.fullmatch(r'[a-fA-F0-9]{64}', value) is not None


def validate_plan(raw, pin):
    if not isinstance(raw, bytes) or not _sha(pin) or digest(raw) != pin:
        _fail('plan_byte_pin_mismatch')
    plan = _document(raw)
    _object(plan, ('plan_version', 'profile', 'expected_root', 'accepted_lifecycle_phases', 'as_of',
                   'max_age_seconds', 'required_component_purls', 'dependency_policy'))
    _object(plan['expected_root'], ('name', 'version', 'purl', 'sha256'))
    root = plan['expected_root']
    phases, required = plan['accepted_lifecycle_phases'], plan['required_component_purls']
    if (plan['plan_version'] != 'aau-sbom-review-plan/1.0' or plan['profile'] != PROFILE
            or plan['dependency_policy'] != 'explicit-direct-lists'
            or _instant(plan['as_of'], utc_only=True) is None
            or type(plan['max_age_seconds']) is not int or not 0 <= plan['max_age_seconds'] <= 315360000
            or not _text(root['name']) or not _text(root['version'])
            or root['purl'] is not None and not _text(root['purl'])
            or root['sha256'] is not None and not _hex(root['sha256'])
            or not isinstance(phases, list) or not phases or any(p not in PHASES for p in phases)
            or len(set(phases)) != len(phases)
            or not isinstance(required, list) or len(required) > 500 or any(not _text(p) for p in required)
            or len(set(required)) != len(required)):
        _fail('plan_contract_invalid')
    return plan


def _list(value, maximum):
    if not isinstance(value, list):
        return None
    if len(value) > maximum:
        _fail('source_collection_exceeds_limit')
    return value


def _collection_state(container, key):
    return 'absent' if key not in container else 'null' if container[key] is None else 'array' if isinstance(container[key], list) else 'invalid'


def _role(path, key, kind, role):
    if path == '':
        return 'product_component' if key == 'components' else 'product_service'
    if kind == 'component' and role in ('root', 'product_component') and key == 'components':
        return 'product_component'
    if kind == 'service' and role == 'product_service' and key == 'services':
        return 'product_service'
    if path.startswith('/metadata/tools'):
        return 'authoring_tool'
    if '/pedigree' in path:
        return 'pedigree'
    if path.startswith('/formulation'):
        return 'formulation'
    if path.startswith('/declarations'):
        return 'declaration_target'
    return role if role and role not in SUBJECT_ROLES else 'other'


def _inventory(source, flag):
    inventory, references, collections = [], [], []
    stack = [(source, '', 0, None, None, None)]
    nodes = 0
    while stack:
        value, path, depth, kind, role, parent = stack.pop()
        nodes += 1
        if nodes > 50000 or depth > 40 or len(path) > 2048:
            _fail('json_traversal_limit')
        if kind in ('component_collection', 'service_collection'):
            collections.append({'path': path, 'role': role, 'kind': kind,
                                'state': 'array' if isinstance(value, list) else 'invalid'})
            if not isinstance(value, list):
                flag('inventory_collection_invalid', path)
        if kind in ('component', 'service'):
            if len(inventory) >= 1000:
                _fail('inventory_occurrence_limit')
            record = value if isinstance(value, dict) else {}
            row = {'inventory_index': len(inventory), 'path': path, 'parent_path': parent, 'kind': kind, 'role': role,
                   'parsed_record_sha256': digest(value), 'bom_ref': record.get('bom-ref') if _text(record.get('bom-ref')) else None,
                   'name': record.get('name') if _text(record.get('name')) else None,
                   'version': record.get('version') if _text(record.get('version')) else None,
                   'purl': record.get('purl') if _text(record.get('purl')) else None,
                   'dependency_state': 'out_of_scope' if role not in SUBJECT_ROLES else 'unaddressable'}
            inventory.append(row)
            if not isinstance(value, dict):
                flag('inventory_record_not_an_object', path)
            if row['name'] is None:
                flag('inventory_name_unavailable', path)
            if role in SUBJECT_ROLES and row['bom_ref'] is None:
                flag('subject_bom_ref_unavailable', path)
            if 'purl' in record and row['purl'] is None:
                flag('component_purl_invalid', path)
            if role not in (*SUBJECT_ROLES, 'authoring_tool'):
                flag('inventory_scope_not_interpreted', path)
        if isinstance(value, dict):
            if 'bom-ref' in value:
                if len(references) >= 4000:
                    _fail('reference_declaration_limit')
                ref = value['bom-ref']
                references.append({'reference_index': len(references), 'path': path + '/bom-ref', 'owner_path': path,
                                   'owner_role': role or 'other', 'bom_ref': ref if _text(ref) else None,
                                   'parsed_value_sha256': digest(ref)})
                if not _text(ref):
                    flag('reference_declaration_invalid', path + '/bom-ref')
            for key, child in reversed(list(value.items())):
                pointer = path + '/' + key.replace('~', '~0').replace('/', '~1')
                child_kind, child_role, child_parent = None, role, parent
                if path == '/metadata' and key == 'component':
                    child_kind, child_role, child_parent = 'component', 'root', None
                elif key in ('components', 'services'):
                    child_kind = 'component_collection' if key == 'components' else 'service_collection'
                    child_role, child_parent = _role(path, key, kind, role), path
                elif path.endswith('/pedigree') and key in ('ancestors', 'descendants', 'variants'):
                    child_kind, child_role, child_parent = 'component_collection', 'pedigree', path
                stack.append((child, pointer, depth + 1, child_kind, child_role, child_parent))
        elif isinstance(value, list):
            child_kind = kind.removesuffix('_collection') if kind in ('component_collection', 'service_collection') else None
            for i in range(len(value) - 1, -1, -1):
                stack.append((value[i], f'{path}/{i}', depth + 1, child_kind, role, parent))
    return inventory, references, collections


def _cycle_witness(adjacency):
    colors = {}
    for start in adjacency:
        if colors.get(start):
            continue
        trail, positions = [start], {start: 0}
        colors[start] = 1
        stack = [(start, iter(adjacency[start]))]
        while stack:
            node, neighbors = stack[-1]
            target = next(neighbors, None)
            if target is None:
                stack.pop()
                colors[node] = 2
                positions.pop(node, None)
                trail.pop()
            elif colors.get(target) == 1:
                return trail[positions[target]:] + [target]
            elif not colors.get(target):
                colors[target] = 1
                positions[target] = len(trail)
                trail.append(target)
                stack.append((target, iter(adjacency.get(target, []))))
    return []


def review(plan_raw, source_raw, *, plan_sha256):
    plan = validate_plan(plan_raw, plan_sha256)
    source = _document(source_raw)
    if not isinstance(source, dict) or source.get('bomFormat') != 'CycloneDX' or source.get('specVersion') != '1.7':
        _fail('unsupported_source_envelope')
    findings = []

    def flag(code, path=None):
        findings.append({'code': code, 'path': path})

    inventory, references, collections = _inventory(source, flag)
    by_path = {r['path']: r for r in inventory}
    ref_groups = {}
    for row in references:
        if row['bom_ref'] is not None:
            ref_groups.setdefault(row['bom_ref'], []).append(row)
    for rows in ref_groups.values():
        if len(rows) > 1:
            flag('duplicate_bom_ref_declaration', rows[0]['path'])

    def resolve(ref):
        if not _text(ref):
            return 'invalid'
        rows = ref_groups.get(ref, [])
        if len(rows) > 1:
            return 'ambiguous'
        if not rows:
            return 'external_unresolved' if ref.startswith('urn:cdx:') else 'dangling'
        item = by_path.get(rows[0]['owner_path'])
        return 'resolved' if item and item['role'] in SUBJECT_ROLES else 'out_of_scope'

    version = source.get('version', 1)
    document = {'version': version if type(version) is int and version >= 1 else None,
                'version_state': 'declared' if 'version' in source else 'defaulted',
                'serial_number': source.get('serialNumber') if _text(source.get('serialNumber')) else None,
                'serial_number_state': 'declared' if 'serialNumber' in source else 'absent'}
    if document['version'] is None:
        flag('document_version_invalid', '/version')
    if 'serialNumber' in source and document['serial_number'] is None:
        flag('serial_number_invalid', '/serialNumber')
    supplied_metadata = source.get('metadata')
    meta = supplied_metadata if isinstance(supplied_metadata, dict) else {}
    metadata = {'state': 'available' if isinstance(supplied_metadata, dict) else 'absent' if 'metadata' not in source else 'invalid',
                'timestamp': None, 'timestamp_status': 'invalid', 'age_nanoseconds': None,
                'lifecycles_state': _collection_state(meta, 'lifecycles'), 'lifecycles': []}
    if metadata['state'] != 'available':
        flag('metadata_unavailable', '/metadata')
    instant = _instant(meta.get('timestamp'))
    if instant is None:
        flag('metadata_timestamp_unavailable_or_invalid', '/metadata/timestamp')
    else:
        age = _instant(plan['as_of'], utc_only=True) - instant
        metadata.update(timestamp=meta['timestamp'], age_nanoseconds=age,
                        timestamp_status='future' if age < 0 else 'stale' if age > plan['max_age_seconds'] * 1_000_000_000 else 'fresh')
        if metadata['timestamp_status'] != 'fresh':
            flag('metadata_timestamp_' + metadata['timestamp_status'], '/metadata/timestamp')
    phases = _list(meta.get('lifecycles'), 1000)
    if not phases:
        flag('lifecycle_evidence_unavailable', '/metadata/lifecycles')
    for index, lifecycle in enumerate(phases or []):
        phase = lifecycle.get('phase') if isinstance(lifecycle, dict) else None
        state = ('recognized' if isinstance(lifecycle, dict) and set(lifecycle) == {'phase'} and phase in PHASES
                 else 'custom_uninterpreted' if isinstance(lifecycle, dict) and 'name' in lifecycle and 'phase' not in lifecycle
                 else 'invalid')
        metadata['lifecycles'].append({'lifecycle_index': index, 'state': state,
                                       'phase': phase if phase in PHASES else None, 'parsed_record_sha256': digest(lifecycle)})
        if state != 'recognized':
            flag('lifecycle_phase_not_interpreted', f'/metadata/lifecycles/{index}')
        elif phase not in plan['accepted_lifecycle_phases']:
            flag('lifecycle_phase_outside_receiving_plan', f'/metadata/lifecycles/{index}')
    actual_root = meta.get('component')
    actual_root = actual_root if isinstance(actual_root, dict) else {}
    root = {'inventory_index': by_path.get('/metadata/component', {}).get('inventory_index'),
            'declared_match': True, 'name': actual_root.get('name') if _text(actual_root.get('name')) else None,
            'version': actual_root.get('version') if _text(actual_root.get('version')) else None,
            'purl': actual_root.get('purl') if _text(actual_root.get('purl')) else None, 'sha256_declarations': []}
    for field in ('name', 'version', 'purl'):
        if plan['expected_root'][field] is not None and root[field] != plan['expected_root'][field]:
            root['declared_match'] = False
            flag('root_' + field + '_mismatch_or_missing', '/metadata/component/' + field)
    hashes = _list(actual_root.get('hashes', []), 1000)
    if hashes is None:
        flag('root_hashes_invalid', '/metadata/component/hashes')
    for i, row in enumerate(hashes or []):
        if isinstance(row, dict) and row.get('alg') == 'SHA-256':
            content = row.get('content')
            root['sha256_declarations'].append(content.lower() if _hex(content) else None)
            if not _hex(content):
                flag('root_sha256_invalid', f'/metadata/component/hashes/{i}')
        elif not isinstance(row, dict):
            flag('root_hash_record_invalid', f'/metadata/component/hashes/{i}')
    hash_set = set(root['sha256_declarations'])
    if len(hash_set) > 1:
        flag('root_sha256_declarations_conflict', '/metadata/component/hashes')
    expected_hash = plan['expected_root']['sha256']
    if expected_hash is not None and hash_set != {expected_hash.lower()}:
        root['declared_match'] = False
        flag('root_sha256_mismatch_or_missing', '/metadata/component/hashes')
    required = []
    for purl in plan['required_component_purls']:
        matches = [r['inventory_index'] for r in inventory if r['role'] in ('root', 'product_component') and r['purl'] == purl]
        required.append({'purl': purl, 'inventory_indexes': matches, 'present': bool(matches)})
        if not matches:
            flag('required_component_purl_missing')
    rows = _list(source.get('dependencies'), 2000)
    graph_rows, edges, graph_groups = [], [], {}
    if rows is None:
        flag('dependency_graph_unavailable', '/dependencies')
    for i, value in enumerate(rows or []):
        path = f'/dependencies/{i}'
        record = value if isinstance(value, dict) else {}
        ref = record.get('ref')
        direct = _list(record.get('dependsOn'), 5000)
        state = ('list_not_explicit' if 'dependsOn' not in record else 'invalid' if direct is None
                 else 'declared_leaf' if not direct else 'declared_dependencies')
        graph_row = {'graph_index': i, 'path': path, 'parsed_record_sha256': digest(value),
                     'ref': ref if _text(ref) else None, 'resolution': resolve(ref), 'direct_list_state': state}
        graph_rows.append(graph_row)
        if not isinstance(value, dict):
            flag('graph_row_not_an_object', path)
        if _text(ref):
            graph_groups.setdefault(ref, []).append(graph_row)
        if graph_row['resolution'] != 'resolved':
            flag('graph_source_' + graph_row['resolution'], path + '/ref')
        if state in ('list_not_explicit', 'invalid'):
            flag('dependency_list_' + state, path + '/dependsOn')
        for relation in ('dependsOn', 'provides'):
            values = _list(record.get(relation, []), 5000)
            if values is None:
                if relation == 'provides':
                    flag('provides_list_invalid', path + '/provides')
                continue
            seen = set()
            for edge_index, target in enumerate(values):
                if len(edges) >= 5000:
                    _fail('relationship_occurrence_limit')
                resolution = resolve(target)
                edge_path = f'{path}/{relation}/{edge_index}'
                edges.append({'edge_index': len(edges), 'graph_index': i, 'path': edge_path, 'kind': relation,
                              'source_ref': graph_row['ref'], 'target_ref': target if _text(target) else None,
                              'resolution': resolution, 'parsed_value_sha256': digest(target)})
                if resolution != 'resolved':
                    flag('edge_target_' + resolution, edge_path)
                if _text(target):
                    if target in seen:
                        flag('duplicate_declared_edge', edge_path)
                    seen.add(target)
    for ref, duplicates in graph_groups.items():
        if len(duplicates) > 1:
            flag('duplicate_graph_row', duplicates[0]['path'])
    for row in inventory:
        if row['role'] not in SUBJECT_ROLES or row['bom_ref'] is None:
            continue
        ref = row['bom_ref']
        candidates = graph_groups.get(ref, [])
        row['dependency_state'] = ('reference_ambiguous' if resolve(ref) != 'resolved' else 'graph_node_absent'
                                   if not candidates else 'graph_node_ambiguous' if len(candidates) > 1
                                   else candidates[0]['direct_list_state'])
        if row['dependency_state'] == 'graph_node_absent':
            flag('subject_dependency_graph_node_absent', row['path'])
    compositions = []
    supplied_compositions = _list(source.get('compositions', []), 500)
    if supplied_compositions is None:
        flag('compositions_invalid', '/compositions')
    relationship_count = len(edges)
    for i, value in enumerate(supplied_compositions or []):
        path = f'/compositions/{i}'
        record = value if isinstance(value, dict) else {}
        aggregate = record.get('aggregate')
        composition = {'composition_index': i, 'path': path, 'parsed_record_sha256': digest(value),
                       'declared_aggregate': aggregate if aggregate in AGGREGATES else 'invalid',
                       'scope_occurrences': [], 'scope_states': {}}
        compositions.append(composition)
        if aggregate not in AGGREGATES:
            flag('composition_aggregate_invalid', path)
        elif aggregate != 'complete':
            flag('composition_declares_limited_or_unknown_scope', path)
        for field in ('assemblies', 'dependencies', 'vulnerabilities'):
            composition['scope_states'][field] = _collection_state(record, field)
            targets = _list(record.get(field, []), 5000)
            if targets is None:
                flag('composition_scope_invalid', path + '/' + field)
                continue
            for j, target in enumerate(targets):
                relationship_count += 1
                if relationship_count > 5000:
                    _fail('relationship_occurrence_limit')
                resolution = resolve(target) if field != 'vulnerabilities' else 'vulnerability_scope_not_interpreted'
                composition['scope_occurrences'].append({'kind': field, 'ref': target if _text(target) else None,
                                                         'resolution': resolution, 'parsed_value_sha256': digest(target)})
                if resolution != 'resolved':
                    flag('composition_scope_' + resolution, f'{path}/{field}/{j}')
        if not composition['scope_occurrences']:
            flag('composition_scope_unspecified', path)
    eligible = {ref for ref, candidates in graph_groups.items() if len(candidates) == 1
                and resolve(ref) == 'resolved' and candidates[0]['direct_list_state'] in ('declared_leaf', 'declared_dependencies')}
    adjacency = {ref: [] for ref in graph_groups if ref in eligible}
    for edge in edges:
        if edge['kind'] == 'dependsOn' and edge['source_ref'] in eligible and edge['target_ref'] in eligible:
            adjacency[edge['source_ref']].append(edge['target_ref'])
    reachable, queue = set(), deque()
    root_ref = actual_root.get('bom-ref')
    if _text(root_ref) and root_ref in eligible:
        queue.append(root_ref)
        reachable.add(root_ref)
    while queue:
        node = queue.popleft()
        for target in adjacency[node]:
            if target not in reachable:
                reachable.add(target)
                queue.append(target)
    return {'report_version': 'aau-sbom-review/1.0', 'profile': PROFILE, 'plan_sha256': plan_sha256,
            'source_sha256': digest(source_raw), 'as_of': plan['as_of'], 'max_age_seconds': plan['max_age_seconds'],
            'security_decision': 'not_assessed', 'software_identity': 'not_assessed', 'inventory_completeness': 'not_assessed',
            'signature_validation': 'not_assessed', 'minimum_elements_conformance': 'not_assessed',
            'status': 'review_required' if findings else 'no_diagnostic_tripwires', 'exit_code': int(bool(findings)),
            'document': document, 'metadata': metadata, 'root': root, 'inventory': inventory,
            'inventory_collections': collections, 'reference_declarations': references, 'graph_rows': graph_rows,
            'edges': edges, 'compositions': compositions, 'required_components': required,
            'graph': {'cycle_witness': _cycle_witness(adjacency), 'reachable_subject_refs': sorted(reachable),
                      'eligible_vertex_count': len(eligible), 'reachability_basis': 'unique_explicit_local_dependsOn_only'},
            'role_occurrences': dict(Counter(r['role'] for r in inventory)), 'findings': findings, 'boundary': BOUNDARY,
            'implementation_sha256': {n: digest(Path(__file__).with_name(n).read_bytes()) for n in (
                'sbom_review.py', 'openvex_review.py', 'agent_bom.py', 'grader_review.py', 'inspect_pack.py',
                'intake_review.py', 'report_html.py', 'authority_html.py')}}


def render_review(report):
    meta = report['metadata']
    body = table('Receiving context; supplied declarations only', ['Root name', 'Root version', 'Root claim match', 'Timestamp', 'Freshness', 'Exact age in nanoseconds'],
                 [(report['root']['name'], report['root']['version'], report['root']['declared_match'],
                   meta['timestamp'], meta['timestamp_status'], meta['age_nanoseconds'])])
    body += table('Lifecycle declarations; free text is not an accepted phase', ['Occurrence', 'State', 'Phase'],
                  [(r['lifecycle_index'], r['state'], r['phase']) for r in meta['lifecycles']])
    body += table('Required PURLs are a minimum subset, not complete inventory', ['Exact PURL', 'Present', 'Inventory occurrences'],
                  [(r['purl'], r['present'], str(r['inventory_indexes'])) for r in report['required_components']])
    body += table('All recognized inventory occurrences and their scopes', ['Occurrence', 'Path', 'Role', 'Kind', 'BOM reference', 'Name', 'Version', 'PURL', 'Dependency state'],
                  [(r['inventory_index'], r['path'], r['role'], r['kind'], r['bom_ref'], r['name'], r['version'],
                    r['purl'], r['dependency_state']) for r in report['inventory']])
    body += table('All declared graph rows; no union of duplicates', ['Row', 'Reference', 'Resolution', 'Direct-list state'],
                  [(r['graph_index'], r['ref'], r['resolution'], r['direct_list_state']) for r in report['graph_rows']])
    body += table('All edge occurrences; provides is not dependsOn', ['Edge', 'Relationship', 'Source', 'Target', 'Resolution'],
                  [(r['edge_index'], r['kind'], r['source_ref'], r['target_ref'], r['resolution']) for r in report['edges']])
    body += table('Composition declarations apply only to their explicit scopes', ['Occurrence', 'Declared aggregate', 'Explicit scope occurrences'],
                  [(r['composition_index'], r['declared_aggregate'], str(r['scope_occurrences'])) for r in report['compositions']])
    body += table('Diagnostic tripwires', ['Code', 'JSON pointer'], [(r['code'], r['path']) for r in report['findings']])
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f'<title>SBOM receiving review</title><style>{STYLE}</style></head><body><main>'
            '<h1>Missing dependency information is not an empty graph</h1><p class="notice">'
            'Security, software identity, inventory completeness, signatures and conformance: not assessed.</p>'
            f'<p>{escape(report["status"])}. Inventory occurrences: {len(report["inventory"])}. '
            f'Edge occurrences: {len(report["edges"])}. Diagnostic tripwires: {len(report["findings"])}.</p>'
            f'<details><summary>Scope and handling limits</summary><p>{escape(BOUNDARY)}</p></details>'
            f'<p>Informational cycle witness, not a defect or exhaustive enumeration: '
            f'{escape(str(report["graph"]["cycle_witness"]))}.</p>{body}'
            '<p>Indexes are zero-based. Keep the complete packet private pending disclosure review. '
            'Source descriptions, endpoints, attachments, licenses and signatures are retained in source.cdx.json, '
            'not interpreted as authorization. Replay: aau sbom-review verify DIRECTORY '
            '--plan-sha256 INDEPENDENTLY_RETAINED_PIN.</p></main></body></html>')


def payloads(plan_raw, source_raw, *, plan_sha256):
    report = review(plan_raw, source_raw, plan_sha256=plan_sha256)
    files = {'plan.json': plan_raw, 'source.cdx.json': source_raw, 'report.json': rendered(report),
             'review.html': render_review(report).encode()}
    files['manifest.json'] = rendered({'pack_version': 'aau-sbom-pack/1.0',
                                      'files_sha256': {n: digest(b) for n, b in sorted(files.items())}})
    if any(len(value) > MAX_JSON_BYTES for value in files.values()):
        _fail('output_exceeds_limit')
    return report, files


def create_pack(plan_raw, source_raw, directory, *, plan_sha256):
    if directory.exists() or directory.is_symlink():
        _fail('output_already_exists')
    report, files = payloads(plan_raw, source_raw, plan_sha256=plan_sha256)
    directory.mkdir(parents=True, exist_ok=False)
    for name, raw in files.items():
        with (directory / name).open('xb') as stream:
            stream.write(raw)
    return report


def verify_pack(directory, *, plan_sha256):
    files, directories = _capture(directory)
    if directories or set(files) != FILES:
        _fail('packet_inventory_invalid')
    report, expected = payloads(files['plan.json'], files['source.cdx.json'], plan_sha256=plan_sha256)
    if files != expected:
        _fail('packet_does_not_recompute')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau sbom-review', description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('create')
    create.add_argument('plan', type=Path)
    create.add_argument('source', type=Path)
    create.add_argument('--out', type=Path, required=True)
    verify = commands.add_parser('verify')
    verify.add_argument('directory', type=Path)
    for command in (create, verify):
        command.add_argument('--plan-sha256', required=True)
    demo = commands.add_parser('demo')
    demo.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'demo':
            from .sbom_demo import create_demo
            create_demo(args.out)
            print('Created constructed SBOM scope contrasts, not verified inventories or security findings.')
            return 0
        report = (create_pack(_read_request(args.plan), _read_request(args.source), args.out, plan_sha256=args.plan_sha256)
                  if args.command == 'create' else verify_pack(args.directory, plan_sha256=args.plan_sha256))
        print(f'{report["status"]}; {len(report["inventory"])} inventory occurrences; completeness and security not assessed.')
        return report['exit_code']
    except (ValueError, OSError, TypeError, KeyError, RecursionError, OverflowError):
        print('error: sbom_review_input_or_replay_rejected; no verified inventory claimed.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
