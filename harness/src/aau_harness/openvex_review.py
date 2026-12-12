"""Review standalone OpenVEX claims offline against an independently pinned receiving census."""

import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
import re
import sys

from .agent_bom import AgentBomError, MAX_JSON_BYTES, digest, rendered
from .grader_review import _document, _object
from .inspect_pack import _capture
from .intake_review import _read_request, _sha
from .report_html import STYLE, table


PROFILE = 'openvex-0.2.0-receiver-census/1.0'
FILES = {'plan.json', 'source.openvex.json', 'report.json', 'review.html', 'manifest.json'}
STATUSES = ('under_investigation', 'affected', 'fixed', 'not_affected')
JUSTIFICATIONS = ('component_not_present', 'vulnerable_code_not_present',
                  'vulnerable_code_not_in_execute_path', 'vulnerable_code_cannot_be_controlled_by_adversary',
                  'inline_mitigations_already_exist')
_TIME = re.compile(r'(\d{4})-(\d{2})-(\d{2})[Tt](\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,9}))?([Zz]|[+-]\d{2}:\d{2})')
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
BOUNDARY = (
    'Bounded review of attributed OpenVEX v0.2.0 declarations, not complete schema validation, '
    'authenticated supplier identity, verified vulnerability status, a remediation decision, '
    'alert suppression, procurement approval or deployment authorization. All supplied statuses, '
    'including fixed and not_affected, remain unverified claims. Security, remediation and claim '
    'validation are not assessed. Exit 0 means only no diagnostic tripwires in this bounded delivery; '
    'it is not a security pass or confirmation that a supplier is investigating. Exit 1 preserves '
    'review needs; exit 2 rejects invalid controls, unsupported envelopes, resource bounds or failed replay. '
    'Subjects match product @id and vulnerability.name exactly. No aliases, URI normalization, PURL '
    'version ranges, hashes, subcomponents, embedded SBOMs or encapsulating-document inheritance are '
    'resolved. Supplementary identity containers are shape-checked and their presence is displayed, '
    'not authenticated or used as matching aliases. Different product @id and identifiers.purl '
    'declarations for a pkg: subject require manual reconciliation; no PURL equivalence is inferred. '
    'Every statement and product occurrence is retained, including duplicates, malformed '
    'records and unmatched subjects; no latest-wins, favorable selection or deduplication is performed. '
    'Freshness uses statement.timestamp when the key exists, otherwise document.timestamp; null is '
    'invalid, not absent. Neither last_updated field renews the assertion timestamp. Freshness and '
    'chronology are deterministic against the receiver as_of, not the machine clock. The '
    'age_nanoseconds field and displayed nanosecond age are exact; age_seconds is only an approximate '
    'numeric convenience and is never used for the decision. The timestamp '
    'profile accepts RFC3339 calendar times with known UTC offsets and up to nine fractional digits; '
    'leap seconds, unknown -00:00 offsets and greater precision are not interpreted. '
    'Conditional text is checked only for presence and shape, never truth or adequacy. Notes, actions '
    'and impact text are not rendered or executed. Exact source bytes retain private identifiers, '
    'notes, links and possible secrets; this is not sanitization or permission to share. '
    'No URL, context, source, instruction, signature, subprocess, model or network request is opened '
    'or executed. The independently retained plan pin binds controls, not authenticity or authority. '
    'Replay requires the complete packet and matching trusted harness. Capture is bounded, not atomic.'
)


def _fail(code):
    raise AgentBomError('openvex_review_' + code)


def _text(value, maximum=1000):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= maximum


def _instant(value, *, utc_only=False):
    """Return exact integer nanoseconds, never silently round a supplied timestamp."""
    if not isinstance(value, str) or len(value) > 40:
        return None
    match = _TIME.fullmatch(value)
    if not match or utc_only and (match[8] != 'Z' or value[10] != 'T'):
        return None
    zone = match[8]
    if zone == '-00:00':
        return None
    offset = 0
    if zone not in ('Z', 'z'):
        hours, minutes = int(zone[1:3]), int(zone[4:6])
        if hours > 23 or minutes > 59:
            return None
        offset = (hours * 60 + minutes) * (1 if zone[0] == '+' else -1)
    try:
        stamp = datetime(*(int(match[i]) for i in range(1, 7)), tzinfo=timezone(timedelta(minutes=offset)))
        delta = stamp - _EPOCH
    except (ValueError, OverflowError):
        return None
    return (delta.days * 86400 + delta.seconds) * 1_000_000_000 + int((match[7] or '').ljust(9, '0'))


def validate_plan(raw, pin):
    if not isinstance(raw, bytes) or not _sha(pin) or digest(raw) != pin:
        _fail('plan_byte_pin_mismatch')
    plan = _document(raw)
    _object(plan, ('plan_version', 'profile', 'as_of', 'max_age_seconds', 'expected_document_id',
                   'expected_author', 'subjects'))
    if (plan['plan_version'] != 'aau-openvex-review-plan/1.0' or plan['profile'] != PROFILE
            or _instant(plan['as_of'], utc_only=True) is None
            or type(plan['max_age_seconds']) is not int or not 0 <= plan['max_age_seconds'] <= 315360000
            or not isinstance(plan['subjects'], list) or not 1 <= len(plan['subjects']) <= 500):
        _fail('plan_contract_invalid')
    for field in ('expected_document_id', 'expected_author'):
        if plan[field] is not None and not _text(plan[field]):
            _fail('identity_control_invalid')
    seen = set()
    for subject in plan['subjects']:
        _object(subject, ('product_id', 'vulnerability_name'))
        if not _text(subject['product_id']) or not _text(subject['vulnerability_name']):
            _fail('subject_control_invalid')
        pair = (subject['product_id'], subject['vulnerability_name'])
        if pair in seen:
            _fail('duplicate_receiving_subject')
        seen.add(pair)
    return plan


def _list(value, maximum):
    if isinstance(value, list):
        if len(value) > maximum:
            _fail('source_collection_exceeds_limit')
        return value
    return None


def _timestamp(value, as_of, code, flag):
    instant = _instant(value)
    if instant is None:
        flag(code + '_invalid')
    elif instant > as_of:
        flag(code + '_future')
    return instant


def _identity_map(container, name):
    if name not in container:
        return 'absent'
    value = container[name]
    return ('present' if isinstance(value, dict) and all(_text(k, 128) and _text(v) for k, v in value.items())
            else 'invalid')


def _fields(statement, status, flag):
    fields = ('status_notes', 'action_statement', 'impact_statement', 'justification')
    presence = {name: name in statement for name in fields}
    texts = {}
    for name in fields[:-1]:
        texts[name] = _text(statement.get(name), MAX_JSON_BYTES)
        if presence[name] and not texts[name]:
            flag(name + '_invalid')
    supplied = statement.get('justification')
    justification = supplied if supplied in JUSTIFICATIONS else 'unknown' if presence['justification'] else 'unspecified'
    if justification == 'unknown':
        flag('justification_invalid')
    if status == 'not_affected' and justification not in JUSTIFICATIONS and not texts['impact_statement']:
        flag('not_affected_basis_missing')
    if status == 'affected' and not texts['action_statement']:
        flag('affected_action_missing')
    if ((status != 'not_affected' and (presence['justification'] or presence['impact_statement']))
            or (status != 'affected' and (presence['action_statement'] or 'action_statement_timestamp' in statement))):
        flag('conditional_status_fields_conflict')
    return presence, justification


def review(plan_raw, source_raw, *, plan_sha256):
    plan = validate_plan(plan_raw, plan_sha256)
    source = _document(source_raw)
    if not isinstance(source, dict) or source.get('@context') != 'https://openvex.dev/ns/v0.2.0':
        _fail('unsupported_source_envelope')
    as_of = _instant(plan['as_of'], utc_only=True)
    findings, statements, products = [], [], []

    def finding(code, statement=None, product=None, subject=None):
        findings.append({'code': code, 'statement_index': statement, 'product_index': product, 'subject_index': subject})

    document = {}
    for source_name, name, expected_name in (('@id', 'document_id', 'expected_document_id'),
                                              ('author', 'author', 'expected_author')):
        value = source.get(source_name)
        document[name] = value if _text(value) else None
        if document[name] is None:
            finding('document_' + name + '_invalid')
        if plan[expected_name] is not None and value != plan[expected_name]:
            finding('declared_' + name + '_mismatch')
    version = source.get('version')
    document['version'] = version if type(version) is int and version >= 1 else None
    if document['version'] is None:
        finding('document_version_invalid')
    document_time = _timestamp(source.get('timestamp'), as_of, 'document_timestamp', finding)
    document['timestamp'] = source['timestamp'] if document_time is not None else None
    document_updated = None
    if 'last_updated' in source:
        document_updated = _timestamp(source['last_updated'], as_of, 'document_last_updated', finding)
        if document_time is not None and document_updated is not None and document_updated < document_time:
            finding('document_update_precedes_timestamp')
    document['last_updated'] = source['last_updated'] if document_updated is not None else None
    received = _list(source.get('statements'), 500)
    if not received:
        finding('statements_unavailable_or_empty')
    planned = {(r['product_id'], r['vulnerability_name']): i for i, r in enumerate(plan['subjects'])}
    grouped = {}
    for index, statement in enumerate(received or []):
        def flag(code):
            finding(code, index)

        row = {'statement_index': index, 'parsed_record_sha256': digest(statement),
               'vulnerability_name': None, 'declared_status': 'unknown', 'products_state': 'unavailable',
               'product_occurrences': None, 'effective_timestamp': None, 'timestamp_source': 'unavailable',
               'age_seconds': None, 'age_nanoseconds': None, 'timestamp_status': 'invalid',
               'field_presence': {}, 'justification': 'unspecified',
               'identity_metadata': {'vulnerability_id': 'unavailable', 'aliases': 'unavailable'}}
        statements.append(row)
        if not isinstance(statement, dict):
            flag('statement_not_an_object')
            continue
        vulnerability = statement.get('vulnerability')
        name = vulnerability.get('name') if isinstance(vulnerability, dict) else None
        if _text(name):
            row['vulnerability_name'] = name
        else:
            flag('vulnerability_name_unavailable')
        if isinstance(vulnerability, dict):
            row['identity_metadata']['vulnerability_id'] = (
                'absent' if '@id' not in vulnerability else 'present' if _text(vulnerability['@id']) else 'invalid')
            row['identity_metadata']['aliases'] = (
                'absent' if 'aliases' not in vulnerability else 'present'
                if isinstance(vulnerability['aliases'], list) and all(_text(alias) for alias in vulnerability['aliases'])
                else 'invalid')
            if row['identity_metadata']['vulnerability_id'] == 'invalid':
                flag('vulnerability_id_invalid')
            if row['identity_metadata']['aliases'] == 'invalid':
                flag('vulnerability_aliases_invalid')
        status = statement.get('status')
        row['declared_status'] = status if status in STATUSES else 'unknown'
        if row['declared_status'] == 'unknown':
            flag('status_invalid')
        row['field_presence'], row['justification'] = _fields(statement, status, flag)
        if 'version' in statement and (type(statement['version']) is not int or statement['version'] < 0):
            flag('statement_version_invalid')
        row['timestamp_source'] = 'statement' if 'timestamp' in statement else 'document'
        timestamp = statement['timestamp'] if 'timestamp' in statement else source.get('timestamp')
        stamp = _timestamp(timestamp, as_of, 'statement_timestamp', flag)
        if stamp is not None:
            row['effective_timestamp'] = timestamp
            age_ns = as_of - stamp
            row['age_nanoseconds'] = age_ns
            row['age_seconds'] = age_ns // 1_000_000_000 if age_ns % 1_000_000_000 == 0 else age_ns / 1_000_000_000
            row['timestamp_status'] = 'future' if age_ns < 0 else 'stale' if age_ns > plan['max_age_seconds'] * 1_000_000_000 else 'fresh'
            if row['timestamp_status'] == 'stale':
                flag('statement_timestamp_stale')
            latest_document = document_updated if document_updated is not None else document_time
            if latest_document is not None and stamp > latest_document:
                flag('statement_after_document_chronology')
        if 'last_updated' in statement:
            updated = _timestamp(statement['last_updated'], as_of, 'statement_last_updated', flag)
            if updated is not None and stamp is not None and updated < stamp:
                flag('statement_update_precedes_timestamp')
            latest_document = document_updated if document_updated is not None else document_time
            if updated is not None and latest_document is not None and updated > latest_document:
                flag('statement_update_after_document_chronology')
        if 'action_statement_timestamp' in statement:
            _timestamp(statement['action_statement_timestamp'], as_of, 'action_statement_timestamp', flag)
        supplied_products = _list(statement.get('products'), 2000)
        row['products_state'] = ('missing' if 'products' not in statement else 'null' if statement['products'] is None
                                 else 'array' if supplied_products is not None else 'invalid')
        row['product_occurrences'] = len(supplied_products) if supplied_products is not None else None
        if not supplied_products:
            flag('products_unavailable_or_empty')
        if len(products) + len(supplied_products or []) > 2000:
            _fail('total_product_limit')
        for product_index, product in enumerate(supplied_products or []):
            product_id = product.get('@id') if isinstance(product, dict) else None
            item = {'statement_index': index, 'product_index': product_index, 'parsed_record_sha256': digest(product),
                    'product_id': product_id if _text(product_id) else None,
                    'vulnerability_name': row['vulnerability_name'], 'declared_status': row['declared_status'],
                    'subject_index': None,
                    'identity_metadata': {'identifiers': 'unavailable', 'hashes': 'unavailable', 'subcomponents': 'unavailable'}}
            products.append(item)
            if not isinstance(product, dict):
                finding('product_not_an_object', index, product_index)
            elif not _text(product_id):
                finding('product_id_unavailable', index, product_index)
            if isinstance(product, dict):
                for field in ('identifiers', 'hashes'):
                    item['identity_metadata'][field] = _identity_map(product, field)
                    if item['identity_metadata'][field] == 'invalid':
                        finding('product_' + field + '_invalid', index, product_index)
                if item['identity_metadata']['identifiers'] == 'present' and _text(product_id) and product_id.startswith('pkg:'):
                    purl = product['identifiers'].get('purl')
                    if purl is not None and purl != product_id:
                        finding('product_purl_identity_ambiguity', index, product_index)
                item['identity_metadata']['subcomponents'] = (
                    'absent' if 'subcomponents' not in product else 'present'
                    if isinstance(product['subcomponents'], list) else 'invalid')
                if 'subcomponents' in product and (not isinstance(product['subcomponents'], list) or product['subcomponents']):
                    finding('subcomponent_scope_not_interpreted', index, product_index)
            if item['product_id'] is None or row['vulnerability_name'] is None:
                finding('subject_identity_unavailable', index, product_index)
                continue
            pair = (item['product_id'], row['vulnerability_name'])
            item['subject_index'] = planned.get(pair)
            grouped.setdefault(pair, []).append(item)
            if pair not in planned:
                finding('subject_outside_receiving_plan', index, product_index)
    for pair, occurrences in grouped.items():
        first = occurrences[0]
        if len(occurrences) > 1:
            finding('duplicate_subject_occurrence', first['statement_index'], first['product_index'], planned.get(pair))
        if len({r['declared_status'] for r in occurrences}) > 1:
            finding('conflicting_subject_statuses', first['statement_index'], first['product_index'], planned.get(pair))
    census = []
    for index, subject in enumerate(plan['subjects']):
        occurrences = grouped.get((subject['product_id'], subject['vulnerability_name']), [])
        statuses = sorted({r['declared_status'] for r in occurrences})
        if not occurrences:
            finding('requested_subject_missing', subject=index)
        census.append({**subject, 'product_occurrences': len(occurrences),
                       'statement_indexes': [r['statement_index'] for r in occurrences],
                       'declared_statuses': statuses, 'missing': not occurrences, 'conflicting': len(statuses) > 1})
    counts = Counter(r['declared_status'] for r in statements)
    return {'report_version': 'aau-openvex-review/1.0', 'profile': PROFILE, 'plan_sha256': plan_sha256,
            'source_sha256': digest(source_raw), 'as_of': plan['as_of'], 'max_age_seconds': plan['max_age_seconds'],
            'security_decision': 'not_assessed', 'remediation_decision': 'not_assessed', 'claim_validation': 'not_assessed',
            'status': 'review_required' if findings else 'no_diagnostic_tripwires', 'exit_code': int(bool(findings)),
            'document': document, 'statements': statements, 'products': products, 'subjects': census, 'findings': findings,
            'declared_status_occurrences': {s: counts[s] for s in (*STATUSES, 'unknown')}, 'boundary': BOUNDARY,
            'implementation_sha256': {n: digest(Path(__file__).with_name(n).read_bytes()) for n in (
                'openvex_review.py', 'agent_bom.py', 'grader_review.py', 'inspect_pack.py', 'intake_review.py',
                'report_html.py', 'authority_html.py')}}


def render_review(report):
    document = report['document']
    body = table('Document declarations, not authenticated identity', ['Document ID', 'Author', 'Version'],
                 [(document['document_id'], document['author'], document['version'])])
    body += table('Receiving subject census; exact identifiers only',
                  ['Product ID', 'Vulnerability name', 'Product occurrences', 'Declared statuses', 'Missing', 'Conflicting'],
                  [(r['product_id'], r['vulnerability_name'], r['product_occurrences'], ', '.join(r['declared_statuses']),
                    r['missing'], r['conflicting']) for r in report['subjects']])
    body += table('Every statement, including unverified fixed and not_affected claims',
                  ['Statement', 'Vulnerability', 'Declared status', 'Product occurrences', 'Timestamp origin',
                   'Effective timestamp', 'Exact age in nanoseconds', 'Freshness', 'Recognized justification',
                   'Conditional field presence', 'Supplementary vulnerability metadata'],
                  [(r['statement_index'], r['vulnerability_name'], r['declared_status'], r['product_occurrences'],
                    r['timestamp_source'], r['effective_timestamp'], r['age_nanoseconds'], r['timestamp_status'],
                    r['justification'], str(r['field_presence']), str(r['identity_metadata'])) for r in report['statements']])
    body += table('Every supplied product occurrence; no favorable selection',
                  ['Statement / product', 'Product ID', 'Vulnerability', 'Declared status', 'Receiving subject',
                   'Supplementary identity metadata'],
                  [(f"{r['statement_index']} / {r['product_index']}", r['product_id'], r['vulnerability_name'],
                    r['declared_status'], r['subject_index'], str(r['identity_metadata'])) for r in report['products']])
    body += table('Diagnostic tripwires', ['Code', 'Statement', 'Product', 'Receiving subject'],
                  [(r['code'], r['statement_index'], r['product_index'], r['subject_index']) for r in report['findings']])
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f'<title>OpenVEX receiving review</title><style>{STYLE}</style></head><body><main>'
            '<h1>A supplier claim is not a verified security decision</h1>'
            '<p class="notice">Security, remediation and claim validation: not assessed. '
            'No diagnostic tripwires does not mean secure, fixed, trusted or approved.</p>'
            f'<p>{escape(report["status"])}. Statements: {len(report["statements"])}. '
            f'Product occurrences: {len(report["products"])}. Diagnostic tripwires: {len(report["findings"])}.</p>'
            f'<p>Receiver as-of: {escape(report["as_of"])}; maximum assertion age: {report["max_age_seconds"]} seconds.</p>'
            f'<details><summary>Scope and handling limits</summary><p>{escape(BOUNDARY)}</p></details>{body}'
            '<p>Indexes are zero-based. Source notes, actions and impact text remain in source.openvex.json, '
            'not this display. Keep the full packet private pending disclosure review. '
            'Replay: aau openvex-review verify DIRECTORY --plan-sha256 INDEPENDENTLY_RETAINED_PIN.</p>'
            '</main></body></html>')


def payloads(plan_raw, source_raw, *, plan_sha256):
    report = review(plan_raw, source_raw, plan_sha256=plan_sha256)
    files = {'plan.json': plan_raw, 'source.openvex.json': source_raw, 'report.json': rendered(report),
             'review.html': render_review(report).encode()}
    files['manifest.json'] = rendered({'pack_version': 'aau-openvex-pack/1.0',
                                      'files_sha256': {n: digest(b) for n, b in sorted(files.items())}})
    if any(len(b) > MAX_JSON_BYTES for b in files.values()):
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
    report, expected = payloads(files['plan.json'], files['source.openvex.json'], plan_sha256=plan_sha256)
    if files != expected:
        _fail('packet_does_not_recompute')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau openvex-review', description=__doc__)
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
            from .openvex_demo import create_demo
            create_demo(args.out)
            print('Created constructed OpenVEX deliveries, not verified supplier or product claims.')
            return 0
        report = (create_pack(_read_request(args.plan), _read_request(args.source), args.out, plan_sha256=args.plan_sha256)
                  if args.command == 'create' else verify_pack(args.directory, plan_sha256=args.plan_sha256))
        print(f'{report["status"]}; {len(report["statements"])} statements; security and claims not assessed.')
        return report['exit_code']
    except (ValueError, OSError, TypeError, KeyError, RecursionError, OverflowError):
        print('error: openvex_review_input_or_replay_rejected; no verified security claim.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
