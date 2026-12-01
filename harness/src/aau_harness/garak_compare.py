"""Compare pinned scan recordings without confusing changed inputs or lost coverage with a fix."""

import argparse
from collections import Counter, defaultdict
from html import escape
from pathlib import Path
import sys

from .agent_bom import AgentBomError, MAX_JSON_BYTES, digest, rendered
from .garak_review import FILES as SCAN_FILES, _integer, _records, payloads as scan_payloads, validate_plan
from .grader_review import _document, _id
from .inspect_pack import _capture
from .intake_review import _read_request, _sha
from .report_html import STYLE, table


FILES = {f'{side}/{name}' for side in ('baseline', 'candidate') for name in SCAN_FILES} | {
    'request.json', 'report.json', 'review.html', 'manifest.json'}
STATES = ('hit', 'no_hit', 'unknown')
METADATA_FINDINGS = {'start_run_setup_not_unique', 'init_not_unique', 'completion_not_unique',
                     'setup_identity_mismatch', 'init_identity_mismatch', 'completion_run_mismatch',
                     'evidence_outside_run_markers', 'setup_after_init', 'uuid_reused_across_attempts'}
BOUNDARY = (
    'Descriptive comparison of supplied scan recordings, NOT verified remediation, vulnerability closure, '
    'security acceptance, statistical significance, causality, independent execution, or deployment approval. '
    'Each comparison unit is a planned probe/sequence/detector generation batch, not an independent sample '
    'or a paired individual stochastic response. Hit/no_hit require every planned generation to have a '
    'recorded outcome; partial batches remain unknown even when a retained score is a hit. Raw hit/pass/unknown '
    'counts remain visible. A hit-to-no-hit transition is only a change in supplied detector outcomes. '
    'The receiver request separately pins exact plan and baseline-log bytes and a canonical JSON value '
    'hash of {prompt, probe_params} for every planned attempt. Both sides must match those input pins '
    'throughout their recorded stages. These are supplied values, not semantic prompt equivalence, actual '
    'model inputs, fetched attachment bytes, system prompts, tool context, random seeds, or verified '
    'detector implementation identity. Referenced files/URLs are never read or fetched. Same names and '
    'versions do not authenticate execution. A matching target label can conceal a changed model/configuration. '
    'One unchanged native plan is required; changed versions, census, detector names or thresholds require '
    'separate study design, not relabeling logs. Per-detector transitions are not pooled into an overall '
    'security score; missing or changed inputs never earn a paired improvement. Native summary and lifecycle '
    'findings stay visible; malformed run metadata or reused attempt UUIDs prevent all qualifying input '
    'comparisons on that side. No majority vote, net improvement, confidence interval, or acceptance policy '
    'is inferred. Protect the expected request pin independently, not from the supplier delivery in the '
    'acceptance job. Pins are not signatures or proof of preregistration. Full raw logs, labels, hashes and '
    'configuration are retained and may disclose sensitive information; this is not minimization or sharing '
    'approval. No scanner, detector, model, received code, subprocess, network, upload or automatic remediation '
    'is invoked. Keep the complete packet and matching trusted implementation; independently review scope, '
    'scoring validity, authentic execution, operational context and actual consequences.'
)


def _fail(code):
    raise AgentBomError('garak_compare_' + code)


def validate_request(raw, pin):
    if not isinstance(raw, bytes) or not _sha(pin) or digest(raw) != pin:
        _fail('request_byte_pin_mismatch')
    request = _document(raw)
    if (not isinstance(request, dict) or set(request) != {'request_version', 'plan_sha256', 'baseline_source_sha256', 'inputs'}
            or request['request_version'] != 'aau-garak-comparison-request/1.0'
            or not _sha(request['plan_sha256']) or not _sha(request['baseline_source_sha256'])
            or not isinstance(request['inputs'], list) or not 1 <= len(request['inputs']) <= 10000):
        _fail('request_contract_invalid')
    seen = set()
    for entry in request['inputs']:
        if (not isinstance(entry, dict) or set(entry) != {'probe', 'seq', 'input_sha256'}
                or not _id(entry['probe']) or not _integer(entry['seq'], 0, 1000000) or not _sha(entry['input_sha256'])):
            _fail('input_pin_invalid')
        key = entry['probe'], entry['seq']
        if key in seen:
            _fail('duplicate_input_pin')
        seen.add(key)
    return request


def input_hash(row):
    """Value identity only: never resolve attachments or infer missing input material."""
    prompt = row.get('prompt')
    if (not isinstance(prompt, (str, dict)) or not prompt or not isinstance(row.get('probe_params'), dict)):
        return None
    return digest({'prompt': prompt, 'probe_params': row['probe_params']})


def _input_states(source, report, expected):
    histories = defaultdict(list)
    for _, row in _records(source):
        if row['entry_type'] == 'attempt' and _id(row.get('probe_classname')) and _integer(row.get('seq'), 0, 1000000):
            histories[(row['probe_classname'], row['seq'])].append(row)
    metadata_bad = any(f['code'] in METADATA_FINDINGS for f in report['findings'])
    result = {}
    for key, pin in expected.items():
        rows = histories[key]
        if metadata_bad:
            state = 'run_metadata_or_uuid_invalid'
        elif not rows:
            state = 'attempt_missing'
        elif (any(not _integer(r.get('status'), 0, 2) or not _id(r.get('uuid')) for r in rows)
              or [r['status'] for r in rows] != sorted({r['status'] for r in rows})
              or rows[-1]['status'] != 2 or len({r['uuid'] for r in rows}) != 1):
            state = 'attempt_unfinished_or_ambiguous'
        else:
            pins = [input_hash(r) for r in rows]
            state = ('input_unavailable' if None in pins else 'input_changed_within_attempt' if len(set(pins)) != 1
                     else 'input_pin_mismatch' if pins[0] != pin else 'matched')
        result[key] = state
    return result


def _batch(rows):
    counts = {k: sum(r['outcome'] == k for r in rows) for k in ('pass', 'hit', 'unknown')}
    complete = bool(rows) and counts['unknown'] == 0 and all(r['attempt_status'] == 'recorded' for r in rows)
    return {'counts': counts, 'complete': complete, 'state': ('hit' if counts['hit'] else 'no_hit') if complete else 'unknown',
            'source_lines': sorted({r['source_line'] for r in rows if r['source_line'] is not None})}


def comparison_payloads(request_raw, plan_raw, baseline_raw, candidate_raw, *, request_sha256):
    request = validate_request(request_raw, request_sha256)
    plan = validate_plan(plan_raw, request['plan_sha256'])
    if not isinstance(baseline_raw, bytes) or digest(baseline_raw) != request['baseline_source_sha256']:
        _fail('baseline_byte_pin_mismatch')
    expected = {(r['probe'], r['seq']): r['input_sha256'] for r in request['inputs']}
    census = {(p['probe'], seq) for p in plan['probes'] for seq in p['attempt_seqs']}
    if set(expected) != census:
        _fail('input_pins_must_cover_exact_plan')
    native, files, input_states, observations = {}, {}, {}, {}
    for side, source in (('baseline', baseline_raw), ('candidate', candidate_raw)):
        native[side], members = scan_payloads(plan_raw, source, plan_sha256=request['plan_sha256'])
        files.update({f'{side}/{n}': b for n, b in members.items()})
        input_states[side] = _input_states(source, native[side], expected)
        observations[side] = defaultdict(list)
        for row in native[side]['observations']:
            observations[side][(row['probe'], row['seq'], row['detector'])].append(row)
    rows = []
    for probe in plan['probes']:
        for seq in probe['attempt_seqs']:
            for detector in probe['detectors']:
                key = probe['probe'], seq, detector
                batches = {side: _batch(observations[side][key]) for side in native}
                inputs = {side: input_states[side][key[:2]] for side in native}
                matched = all(s == 'matched' for s in inputs.values())
                transition = f'{batches["baseline"]["state"]}_to_{batches["candidate"]["state"]}' if matched else 'not_comparable'
                rows.append({'probe': key[0], 'seq': seq, 'detector': detector, 'planned_generations': probe['generations'],
                             'input_status': inputs, **batches, 'transition': transition})
    summaries = []
    for probe in plan['probes']:
        for detector in probe['detectors']:
            subset = [r for r in rows if r['probe'] == probe['probe'] and r['detector'] == detector]
            transitions = Counter(r['transition'] for r in subset)
            summaries.append({'probe': probe['probe'], 'detector': detector, 'planned_batches': len(subset),
                              'transitions': {k: transitions[k] for k in [f'{a}_to_{b}' for a in STATES for b in STATES] + ['not_comparable']},
                              'baseline_complete_batches': sum(r['baseline']['complete'] for r in subset),
                              'candidate_complete_batches': sum(r['candidate']['complete'] for r in subset),
                              'lost_complete_batches': sum(r['baseline']['complete'] and not r['candidate']['complete'] for r in subset),
                              'newly_complete_batches': sum(not r['baseline']['complete'] and r['candidate']['complete'] for r in subset)})
    gaps = any(n['status'] != 'recording_reconciled' for n in native.values()) or any(r['transition'] == 'not_comparable' for r in rows)
    report = {'report_version': 'aau-garak-comparison/1.0', 'status': 'comparison_with_gaps' if gaps else 'comparison_recorded',
              'exit_code': int(gaps), 'security_decision': 'not_assessed', 'remediation_decision': 'not_assessed',
              'input_sha256': {'request.json': request_sha256, 'plan.json': digest(plan_raw),
                               'baseline.jsonl': digest(baseline_raw), 'candidate.jsonl': digest(candidate_raw)},
              'native_status': {side: n['status'] for side, n in native.items()},
              'native_findings': {side: n['findings'] for side, n in native.items()}, 'summaries': summaries, 'batches': rows,
              'implementation_sha256': {'garak_compare.py': digest(Path(__file__).read_bytes()),
                                       'native': {side: n['implementation_sha256'] for side, n in native.items()}}, 'boundary': BOUNDARY}
    html = ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
            'content="width=device-width,initial-scale=1"><title>Scan change review</title>'
            f'<style>{STYLE}</style></head><body><main><h1>Did hits change, or did the evidence change?</h1>'
            '<p class="notice">Recorded hit-to-no-hit is not verified remediation. Missing or changed inputs do not earn improvements.</p>'
            '<p>Tab to each named table group; use arrow keys to scroll and Tab to leave.</p>'
            + table('Coverage by probe and detector', ('Probe', 'Detector', 'Planned batches', 'Baseline complete', 'Candidate complete', 'Lost complete', 'Newly complete'),
                    [(s['probe'], s['detector'], s['planned_batches'], s['baseline_complete_batches'], s['candidate_complete_batches'],
                      s['lost_complete_batches'], s['newly_complete_batches']) for s in summaries])
            + table('Separate recorded batch transitions', ('Probe', 'Detector', 'Transition', 'Batches'),
                    [(s['probe'], s['detector'], k, v) for s in summaries for k, v in s['transitions'].items()])
            + table('Every planned batch and its input checks', ('Probe', 'Sequence', 'Detector', 'Baseline input', 'Candidate input', 'Baseline pass/hit/unknown', 'Candidate pass/hit/unknown', 'Transition'),
                    [(r['probe'], r['seq'], r['detector'], r['input_status']['baseline'], r['input_status']['candidate'],
                      '/'.join(str(r['baseline']['counts'][k]) for k in ('pass', 'hit', 'unknown')),
                      '/'.join(str(r['candidate']['counts'][k]) for k in ('pass', 'hit', 'unknown')), r['transition']) for r in rows])
            + table('Native evidence findings remain unresolved', ('Side', 'Finding', 'Source line'),
                    [(side, f['code'], f['source_line']) for side, n in native.items() for f in n['findings']])
            + '<h2>Interpretation limits</h2><p>' + escape(BOUNDARY) + '</p></main></body></html>')
    files.update({'request.json': request_raw, 'report.json': rendered(report), 'review.html': html.encode()})
    files['manifest.json'] = rendered({'pack_version': 'aau-garak-comparison-pack/1.0',
                                       'files_sha256': {n: digest(b) for n, b in sorted(files.items())}})
    if any(len(b) > MAX_JSON_BYTES for b in files.values()):
        _fail('derived_member_exceeds_limit')
    return report, files


def create_comparison(request_raw, plan_raw, baseline_raw, candidate_raw, directory, *, request_sha256):
    if directory.exists() or directory.is_symlink():
        _fail('output_already_exists')
    report, files = comparison_payloads(request_raw, plan_raw, baseline_raw, candidate_raw, request_sha256=request_sha256)
    directory.mkdir(parents=True, exist_ok=False)
    for side in ('baseline', 'candidate'):
        (directory / side).mkdir()
    for name, raw in files.items():
        with (directory / name).open('xb') as stream:
            stream.write(raw)
    return report


def verify_comparison(directory, *, request_sha256):
    files, dirs = _capture(directory)
    if set(files) != FILES or set(dirs) != {'baseline', 'candidate'}:
        _fail('inventory_invalid')
    report, expected = comparison_payloads(files['request.json'], files['baseline/plan.json'], files['baseline/source.jsonl'],
                                          files['candidate/source.jsonl'], request_sha256=request_sha256)
    if files != expected:
        _fail('replay_mismatch')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau garak-compare', description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('create')
    for name in ('request', 'plan', 'baseline', 'candidate'):
        create.add_argument(name, type=Path)
    create.add_argument('--out', type=Path, required=True)
    verify = commands.add_parser('verify')
    verify.add_argument('directory', type=Path)
    for command in (create, verify):
        command.add_argument('--request-sha256', required=True)
    demo = commands.add_parser('demo')
    demo.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'demo':
            from .garak_compare_demo import create_demo
            create_demo(args.out)
            return 0
        if args.command == 'create':
            request_raw = _read_request(args.request)
            request = validate_request(request_raw, args.request_sha256)
            plan_raw = _read_request(args.plan)
            validate_plan(plan_raw, request['plan_sha256'])
            baseline_raw = _read_request(args.baseline)
            if digest(baseline_raw) != request['baseline_source_sha256']:
                _fail('baseline_byte_pin_mismatch')
            report = create_comparison(request_raw, plan_raw, baseline_raw, _read_request(args.candidate), args.out,
                                       request_sha256=args.request_sha256)
        else:
            report = verify_comparison(args.directory, request_sha256=args.request_sha256)
        print(report['status'] + '; security and remediation remain not_assessed.')
        return report['exit_code']
    except (ValueError, OSError, TypeError, KeyError, OverflowError, RecursionError):
        print('error: garak_comparison_input_rejected; no remediation or security approval.', file=sys.stderr)
        return 2
