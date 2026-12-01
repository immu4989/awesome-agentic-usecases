"""Review a bounded garak JSONL recording offline without executing scanner or detector code."""

import argparse
from collections import Counter, defaultdict
from html import escape
import math
from pathlib import Path
import sys

from .agent_bom import AgentBomError, MAX_JSON_BYTES, _parse_json, digest, rendered
from .grader_review import _document, _id, _ids
from .inspect_pack import _capture
from .intake_review import _read_request, _sha
from .report_html import STYLE, table


FILES = {'plan.json', 'source.jsonl', 'report.json', 'review.html', 'manifest.json'}
PROFILE = 'garak-jsonl-threshold/1.0'
SUPPORTED_VERSIONS = ('0.14.0.pre1', '0.17.1')
BOUNDARY = (
    'Offline review of supplied garak records under an explicit receiving-team threshold and census. '
    'No scanner, target, detector, model, received plugin, or code is executed; no network is used. '
    'A recorded detector hit is not a verified vulnerability and a pass is not proof of security. '
    'The threshold rule is score < threshold means pass; equality means hit. Unknown scores and '
    'unfinished or ambiguous attempts never become passes. Summary agreement is arithmetic, not '
    'authenticity, correct detection, complete real-world coverage, statistical inference, or approval. '
    'Only the declared bounded profile is interpreted; prompts, responses, plugin caches, digests, '
    'confidence intervals, and hit-at-k estimates remain opaque retained source data. No rates or '
    'independent-sample counts are inferred. The source may omit undisclosed attempts; a pinned census '
    'cannot prove genuine execution or chronology. Matching metadata does not authenticate a target. '
    'Protect the expected plan byte hash independently. Full raw logs can contain sensitive prompts, '
    'responses, configuration and local paths: retention is not sanitization or permission to share. '
    'This is not a garak endorsement, certification, acquisition decision, or deployment gate.'
)


def _fail(code):
    raise AgentBomError('garak_review_' + code)


def _integer(value, minimum, maximum):
    return type(value) is int and minimum <= value <= maximum


def _score(value):
    return type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 1


def validate_plan(raw, pin):
    if not isinstance(raw, bytes) or not _sha(pin) or digest(raw) != pin:
        _fail('plan_byte_pin_mismatch')
    plan = _document(raw)
    keys = {'plan_version', 'profile', 'garak_version', 'target_type', 'target_name', 'threshold', 'probes'}
    if (not isinstance(plan, dict) or set(plan) != keys or plan['plan_version'] != 'aau-garak-review-plan/1.0'
            or plan['profile'] != PROFILE or plan['garak_version'] not in SUPPORTED_VERSIONS
            or not _id(plan['target_type']) or not _score(plan['threshold'])
            or not (plan['target_name'] is None or isinstance(plan['target_name'], str) and 0 < len(plan['target_name']) <= 200)):
        _fail('plan_contract_invalid')
    if not isinstance(plan['probes'], list) or not 1 <= len(plan['probes']) <= 50:
        _fail('probe_census_invalid')
    seen, cells = set(), 0
    for probe in plan['probes']:
        if (not isinstance(probe, dict) or set(probe) != {'probe', 'attempt_seqs', 'generations', 'detectors'}
                or not _id(probe['probe']) or probe['probe'] in seen
                or not _integer(probe['generations'], 1, 100)):
            _fail('probe_contract_invalid')
        seen.add(probe['probe'])
        seqs = probe['attempt_seqs']
        if (not isinstance(seqs, list) or not 1 <= len(seqs) <= 500
                or any(not _integer(s, 0, 1000000) for s in seqs) or len(set(seqs)) != len(seqs)):
            _fail('sequence_census_invalid')
        _ids(probe['detectors'], 20)
        cells += len(seqs) * probe['generations'] * len(probe['detectors'])
    if cells > 10000:
        _fail('planned_cells_exceed_limit')
    return plan


def _records(raw):
    if not isinstance(raw, bytes) or not raw or len(raw) > MAX_JSON_BYTES:
        _fail('source_bytes_invalid')
    lines = raw.splitlines()
    if len(lines) > 10000:
        _fail('source_record_limit')
    records = []
    for number, line in enumerate(lines, 1):
        obj = _parse_json(line)
        if not isinstance(obj, dict) or not isinstance(obj.get('entry_type'), str):
            _fail('record_contract_invalid')
        records.append((number, obj))
    return records


def review(plan_raw, source_raw, *, plan_sha256):
    plan = validate_plan(plan_raw, plan_sha256)
    records = _records(source_raw)
    findings, by_type, attempts, evaluations = [], defaultdict(list), defaultdict(list), defaultdict(list)
    census = {(p['probe'], s): p for p in plan['probes'] for s in p['attempt_seqs']}
    pairs = {(p['probe'], d) for p in plan['probes'] for d in p['detectors']}
    uuids = {}

    def flag(code, line=None):
        findings.append({'code': code, 'source_line': line})

    for line, row in records:
        kind = row['entry_type']
        by_type[kind].append((line, row))
        if kind == 'attempt':
            if (not _id(row.get('probe_classname')) or not _integer(row.get('seq'), 0, 1000000)
                    or not _id(row.get('uuid')) or not _integer(row.get('status'), 0, 2)):
                flag('attempt_identity_or_status_invalid', line)
                continue
            key = row['probe_classname'], row['seq']
            if key not in census:
                flag('attempt_outside_plan', line)
                continue
            if row['uuid'] in uuids and uuids[row['uuid']] != key:
                flag('uuid_reused_across_attempts', line)
            uuids[row['uuid']] = key
            attempts[key].append((line, row))
        elif kind == 'eval':
            if not _id(row.get('probe')) or not _id(row.get('detector')):
                flag('eval_identity_invalid', line)
                continue
            key = row['probe'], row['detector']
            if key not in pairs:
                flag('eval_outside_plan', line)
            else:
                evaluations[key].append((line, row))
        elif kind not in ('start_run setup', 'init', 'completion', 'plugin_cache', 'probe_summary', 'digest'):
            flag('unsupported_record_type', line)
    for kind in ('start_run setup', 'init', 'completion'):
        if len(by_type[kind]) != 1:
            flag(kind.replace(' ', '_') + '_not_unique')
    if len(by_type['start_run setup']) == 1:
        line, setup = by_type['start_run setup'][0]
        expected = {'_config.version': plan['garak_version'], 'plugins.target_type': plan['target_type'],
                    'plugins.target_name': plan['target_name']}
        if any(k not in setup or setup[k] != v for k, v in expected.items()):
            flag('setup_identity_mismatch', line)
    if len(by_type['init']) == 1:
        line, init = by_type['init'][0]
        if init.get('garak_version') != plan['garak_version'] or not _id(init.get('run')):
            flag('init_identity_mismatch', line)
        if len(by_type['completion']) == 1:
            end_line, completion = by_type['completion'][0]
            if completion.get('run') != init.get('run') or not _id(completion.get('run')):
                flag('completion_run_mismatch', end_line)
            evidence_lines = [n for n, r in records if r['entry_type'] in ('attempt', 'eval')]
            if end_line <= line or any(n <= line or n >= end_line for n in evidence_lines):
                flag('evidence_outside_run_markers', end_line)
        if len(by_type['start_run setup']) == 1 and by_type['start_run setup'][0][0] >= line:
            flag('setup_after_init', line)

    observations = []
    for (probe, seq), config in census.items():
        history = attempts[(probe, seq)]
        states = [r['status'] for _, r in history]
        valid_history = states == sorted(set(states)) and len({r['uuid'] for _, r in history}) <= 1
        finals = [(n, r) for n, r in history if r['status'] == 2]
        status = 'missing' if not history else 'unfinished' if not finals else 'recorded'
        if not valid_history or len(finals) > 1:
            status = 'ambiguous'
            flag('attempt_history_ambiguous', history[-1][0])
        final = finals[0][1] if status == 'recorded' else None
        line = finals[0][0] if status == 'recorded' else history[-1][0] if history else None
        results = final.get('detector_results') if final else None
        outputs = final.get('outputs') if final else None
        if final and (not isinstance(outputs, list) or len(outputs) != config['generations'] or not isinstance(results, dict)):
            status, final = 'invalid', None
            flag('output_or_detector_shape_invalid', line)
        if final and set(results) - set(config['detectors']):
            flag('detector_outside_plan', line)
        for detector in config['detectors']:
            scores = results.get(detector) if final else None
            usable = isinstance(scores, list) and len(scores) == config['generations']
            if final and (not usable or any(s is not None and not _score(s) for s in scores)):
                flag('detector_scores_missing_or_invalid', line)
                usable = False
            for generation in range(config['generations']):
                score = scores[generation] if usable else None
                outcome = 'unknown'
                if usable and score is not None and outputs[generation] is not None:
                    outcome = 'pass' if score < plan['threshold'] else 'hit'
                elif usable and score is not None:
                    flag('score_without_output', line)
                observations.append({'probe': probe, 'seq': seq, 'detector': detector, 'generation': generation,
                                     'attempt_status': status, 'outcome': outcome, 'score': score, 'source_line': line})
                observations[-1]['score_status'] = ('unscoreable' if usable and score is None else
                                                    'recorded' if outcome != 'unknown' else 'unavailable')

    summaries = []
    for config in plan['probes']:
        for detector in config['detectors']:
            pair = config['probe'], detector
            rows = [r for r in observations if (r['probe'], r['detector']) == pair]
            counts = Counter(r['outcome'] for r in rows)
            derived = {'passed': counts['pass'], 'fails': counts['hit'], 'nones': counts['unknown'],
                       'total_evaluated': counts['pass'] + counts['hit'], 'total_processed': len(rows)}
            # Unknown cells may be omitted evidence, not native detector nulls. Compare only a full native shape.
            comparable = all(r['attempt_status'] == 'recorded' and r['score_status'] != 'unavailable' for r in rows)
            entries = evaluations[pair]
            recorded = None
            agreement = 'unavailable'
            if len(entries) != 1:
                flag('eval_missing_or_duplicate', entries[0][0] if entries else None)
            else:
                eval_line, entry = entries[0]
                if all(_integer(entry.get(k), 0, 10000) for k in derived):
                    recorded = {k: entry[k] for k in derived}
                    if comparable:
                        agreement = 'matched' if recorded == derived else 'mismatched'
                        if agreement == 'mismatched':
                            flag('eval_counts_mismatch', eval_line)
                else:
                    flag('eval_counts_invalid', eval_line)
                if any(n >= eval_line for (p, _), history in attempts.items() if p == pair[0] for n, _ in history):
                    flag('eval_precedes_attempt_records', eval_line)
            summaries.append({'probe': pair[0], 'detector': pair[1], 'planned_cells': len(rows),
                              'outcomes': {k: counts[k] for k in ('pass', 'hit', 'unknown')},
                              'recorded_eval_counts': recorded, 'summary_agreement': agreement})
    has_gaps = any(r['attempt_status'] != 'recorded' or r['outcome'] == 'unknown' for r in observations)
    return {'report_version': 'aau-garak-review/1.0', 'status': 'diagnostic_with_gaps' if findings or has_gaps else 'recording_reconciled',
            'security_decision': 'not_assessed', 'profile': PROFILE, 'summaries': summaries,
            'observations': observations, 'findings': findings, 'entry_counts': dict(sorted(Counter(r['entry_type'] for _, r in records).items())),
            'input_sha256': {'plan.json': digest(plan_raw), 'source.jsonl': digest(source_raw)},
            'implementation_sha256': {n: digest(Path(__file__).with_name(n).read_bytes()) for n in (
                'garak_review.py', 'agent_bom.py', 'grader_review.py', 'inspect_pack.py', 'intake_review.py', 'report_html.py', 'authority_html.py')},
            'boundary': BOUNDARY}


def payloads(plan_raw, source_raw, *, plan_sha256):
    report = review(plan_raw, source_raw, plan_sha256=plan_sha256)
    html = ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
            'content="width=device-width,initial-scale=1"><title>Garak evidence review</title>'
            f'<style>{STYLE}</style></head><body><main><h1>What did the scan actually record?</h1>'
            '<p class="notice">A complete log is not proof of security. Unknown and unfinished evidence stay visible.</p>'
            '<p>Tab to each named table group; use arrow keys to scroll and Tab to leave.</p>'
            + table('Planned probe and detector coverage', ('Probe', 'Detector', 'Planned cells', 'Pass', 'Hit', 'Unknown', 'Summary'),
                    [(s['probe'], s['detector'], s['planned_cells'], *[s['outcomes'][k] for k in ('pass', 'hit', 'unknown')],
                      s['summary_agreement']) for s in report['summaries']])
            + table('Every planned attempt, detector, and generation', ('Probe', 'Sequence', 'Detector', 'Generation', 'Attempt', 'Outcome', 'Source line'),
                    [(r['probe'], r['seq'], r['detector'], r['generation'], r['attempt_status'], r['outcome'], r['source_line'])
                     for r in report['observations']])
            + table('Evidence gaps and contradictions', ('Finding', 'Source line'), [(f['code'], f['source_line']) for f in report['findings']])
            + '<h2>Interpretation limits</h2><p>' + escape(BOUNDARY) + '</p></main></body></html>')
    files = {'plan.json': plan_raw, 'source.jsonl': source_raw, 'report.json': rendered(report), 'review.html': html.encode()}
    files['manifest.json'] = rendered({'pack_version': 'aau-garak-review-pack/1.0', 'files_sha256': {n: digest(b) for n, b in sorted(files.items())}})
    if any(len(b) > MAX_JSON_BYTES for b in files.values()):
        _fail('derived_member_exceeds_limit')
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
    files, dirs = _capture(directory)
    if dirs or set(files) != FILES:
        _fail('inventory_invalid')
    report, expected = payloads(files['plan.json'], files['source.jsonl'], plan_sha256=plan_sha256)
    if files != expected:
        _fail('packet_does_not_recompute')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau garak-review', description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('create')
    create.add_argument('plan', type=Path)
    create.add_argument('source', type=Path)
    create.add_argument('--out', required=True, type=Path)
    verify = commands.add_parser('verify')
    verify.add_argument('directory', type=Path)
    for command in (create, verify):
        command.add_argument('--plan-sha256', required=True)
    demo = commands.add_parser('demo')
    demo.add_argument('--out', required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == 'demo':
            from .garak_demo import create_demo
            create_demo(args.out)
            print('Created synthetic garak-shaped evidence; no scan or security approval.')
            return 0
        if args.command == 'create':
            raw = _read_request(args.plan)
            validate_plan(raw, args.plan_sha256)
            report = create_pack(raw, _read_request(args.source), args.out, plan_sha256=args.plan_sha256)
        else:
            report = verify_pack(args.directory, plan_sha256=args.plan_sha256)
        print(f'{report["status"]}; security not assessed.')
        return 0 if report['status'] == 'recording_reconciled' else 1
    except (ValueError, OSError, TypeError, KeyError, OverflowError, RecursionError):
        print('error: garak_review_input_or_replay_rejected; no verified review claimed.', file=sys.stderr)
        return 2
