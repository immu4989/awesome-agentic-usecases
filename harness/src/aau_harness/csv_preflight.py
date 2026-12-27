"""Retain explicitly mapped CSV observations before checking independent recording requirements."""

import argparse
from copy import deepcopy
import csv
from html import escape
from io import StringIO
from pathlib import Path
import sys

from .agent_bom import MAX_JSON_BYTES, _parse_json, digest, rendered
from .eval_csv import parse_csv_recording
from .inspect_pack import _capture
from .recording_preflight import _read, review_recording
from .report_html import STYLE, table


FILES = {'plan.json', 'mapping.json', 'source.csv', 'recording.json', 'preflight.json',
         'report.json', 'review.html', 'manifest.json'}
VARIANTS = ('complete', 'recorded-failure', 'missing-attempts', 'shrunken-census',
            'missing-metric', 'missing-context', 'changed-context')
BOUNDARY = (
    'CSV recording readiness only, not acceptable performance, authenticated execution, valid scoring '
    'or approval. The source CSV is retained byte-for-byte, including its BOM and line endings. '
    'The mapping supplies the source label, declared scenario census, repeat count and optional '
    'evaluation context; these are declarations, not measurements extracted from CSV or authenticated '
    'runtime evidence. Their comparison with the independently pinned plan does not authenticate them. '
    'CSV row identifiers, repeat indexes and numeric values are supplied observations, not verified facts. '
    'Blank metric or operating cells stay absent; missing rows are not invented and low scores are not '
    'missing data. No delimiter guessing, unit conversion, repeat-base guessing, filtering or repair is '
    'performed. Cost units are USD, latency units seconds and repeat indexes zero-based. '
    'Readiness does not create a normalized evaluation. Retain all three independent byte pins and '
    'the whole packet. Replay uses one bounded local copy, not an atomic snapshot of changing files. '
    'No network, model, adapter, external process or source-supplied code is executed. This packet '
    'is not redacted: original CSV, labels, mappings and hashes may disclose sensitive information '
    'or contain spreadsheet formulas. Do not open untrusted CSV in a spreadsheet application. '
    'Use approved synthetic or appropriately authorized data and review before sharing.'
)


class CSVPreflightError(ValueError):
    """Fixed reason codes; never submitted values or local paths."""


def _require(condition, code):
    if not condition:
        raise CSVPreflightError(code)


def _pinned(raw, pin, role):
    _require(isinstance(raw, bytes) and 0 < len(raw) <= MAX_JSON_BYTES, role + '_bytes_invalid')
    _require(isinstance(pin, str) and len(pin) == 64 and set(pin) <= set('0123456789abcdef')
             and digest(raw) == pin, role + '_pin_mismatch')


def _analyze(plan_raw, mapping_raw, source_raw, *, plan_sha256, mapping_sha256, source_sha256):
    for raw, pin, role in ((plan_raw, plan_sha256, 'plan'), (mapping_raw, mapping_sha256, 'mapping'),
                           (source_raw, source_sha256, 'source')):
        _pinned(raw, pin, role)
    try:
        mapping = _parse_json(mapping_raw.decode('utf-8'))
        recording = parse_csv_recording(mapping, source_raw)
        recording_raw = rendered(recording)
    except (ValueError, UnicodeError, TypeError, KeyError, OverflowError, RecursionError) as exc:
        raise CSVPreflightError('mapping_or_csv_invalid') from exc
    _require(len(recording_raw) <= MAX_JSON_BYTES, 'recording_size_limit')
    try:
        preflight = review_recording(plan_raw, recording_raw, plan_sha256=plan_sha256,
                                     recording_sha256=digest(recording_raw))
    except (ValueError, UnicodeError, TypeError, KeyError, OverflowError, RecursionError) as exc:
        raise CSVPreflightError('recording_preflight_rejected') from exc
    preflight_raw = rendered(preflight)
    report = {
        'report_version': 'aau-csv-preflight/1.0', 'exit_code': preflight['exit_code'],
        'ready_for_import': preflight['ready_for_import'],
        'controls': {'plan_sha256': plan_sha256, 'mapping_sha256': mapping_sha256, 'source_sha256': source_sha256},
        'recording_sha256': digest(recording_raw), 'preflight_sha256': digest(preflight_raw),
        'checks': preflight['checks'], 'counts': preflight['counts'],
        'mapping_declarations': {'scenario_count': len(mapping['scenario_ids']), 'n_repeats': mapping['n_repeats'],
                                 'metric_columns': len(mapping['columns']['metrics']),
                                 'operating_columns': len(mapping['columns']['operating']),
                                 'evaluation_context': 'supplied' if 'evaluation_context' in mapping else 'absent'},
        'csv_bytes': len(source_raw), 'csv_utf8_bom': source_raw.startswith(b'\xef\xbb\xbf'),
        'context_authenticity': 'not_assessed', 'recording_authenticity': 'not_assessed',
        'score_validity': 'not_assessed', 'approval': 'not_assessed',
        'implementation_sha256': {name: digest(Path(__file__).with_name(name).read_bytes())
                                  for name in ('csv_preflight.py', 'eval_csv.py', 'recording_preflight.py')},
        'boundary': BOUNDARY,
    }
    return report, recording_raw, preflight_raw, preflight


def review_csv(plan_raw, mapping_raw, source_raw, *, plan_sha256, mapping_sha256, source_sha256):
    """Return the source-bound review without writing an evaluation or packet."""
    return _analyze(plan_raw, mapping_raw, source_raw, plan_sha256=plan_sha256,
                    mapping_sha256=mapping_sha256, source_sha256=source_sha256)[0]


def render_review(report, preflight):
    counts = report['counts']
    checks = table('Independent recording requirements', ['Check', 'Recorded result'],
                   [(name.replace('_', ' '), value) for name, value in report['checks'].items()])
    census = table('Expected attempts remain the denominator', ['Measure', 'Count'],
                   [(name.replace('_', ' '), value) for name, value in counts.items()])
    incomplete = [row for row in preflight['slots'] if row['status'] != 'complete']
    slots = table('First 100 planned slots needing attention',
                  ['Plan scenario ordinal', 'Zero-based repeat', 'Status', 'Missing required metrics'],
                  [(row['scenario_ordinal'], row['repeat'], row['status'], row['missing_required_metrics'])
                   for row in incomplete[:100]])
    metrics = table('Required metric presence, not score quality', ['Plan metric ordinal', 'Recorded', 'Missing'],
                    [(row['metric_ordinal'], row['recorded'], row['missing']) for row in preflight['metric_coverage']])
    title = 'CSV recording preflight'
    status = 'Ready for strict import' if report['ready_for_import'] else 'Recording gaps require review'
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{title}</title><style>{STYLE}</style></head><body><main><h1>{title}</h1>'
            f'<p class="notice">{status}. Readiness is not a good score or approval.</p>'
            '<nav class="report-nav" aria-label="Report sections"><a href="#coverage">Coverage and context</a> · '
            '<a href="#missing">Missing evidence</a> · <a href="#source">Source and boundaries</a></nav>'
            f'<h2 id="coverage" tabindex="-1">Coverage and context</h2>{checks}{census}'
            '<p>The mapping supplies the declared census and context. Matching declarations do not '
            'prove that these cases, configuration or scoring source were actually executed.</p>'
            f'<h2 id="missing" tabindex="-1">Missing evidence</h2>{metrics}{slots}'
            f'<p>Showing {min(100, len(incomplete))} of {len(incomplete)} incomplete or missing slots. '
            'The complete ordered slot census is retained in preflight.json. Ordinals refer to plan.json, '
            'not people. Fully recorded zero scores are not missing evidence.</p>'
            '<h2 id="source" tabindex="-1">Source and boundaries</h2>'
            f'<p>{report["csv_bytes"]} original CSV bytes retained in source.csv. '
            'mapping.json declares how to read them; recording.json is the exact derived recording, '
            'not a normalized evaluation. Retain the whole packet and the independent plan, mapping '
            f'and original-source hashes.</p><p>{escape(BOUNDARY)}</p></main></body></html>').encode('utf-8')


def _payloads(plan_raw, mapping_raw, source_raw, **pins):
    report, recording_raw, preflight_raw, preflight = _analyze(plan_raw, mapping_raw, source_raw, **pins)
    files = {'plan.json': plan_raw, 'mapping.json': mapping_raw, 'source.csv': source_raw,
             'recording.json': recording_raw, 'preflight.json': preflight_raw,
             'report.json': rendered(report), 'review.html': render_review(report, preflight)}
    files['manifest.json'] = rendered({'pack_version': 'aau-csv-preflight-pack/1.0',
                                      'files_sha256': {name: digest(raw) for name, raw in sorted(files.items())}})
    _require(all(len(raw) <= MAX_JSON_BYTES for raw in files.values()), 'output_size_limit')
    return report, files


def create_pack(plan_raw, mapping_raw, source_raw, directory, *, plan_sha256, mapping_sha256, source_sha256):
    directory = Path(directory)
    _require(not directory.exists() and not directory.is_symlink(), 'output_already_exists')
    report, files = _payloads(plan_raw, mapping_raw, source_raw, plan_sha256=plan_sha256,
                              mapping_sha256=mapping_sha256, source_sha256=source_sha256)
    directory.mkdir(parents=True, exist_ok=False)
    for name, raw in files.items():
        with (directory / name).open('xb') as stream:
            stream.write(raw)
    return report


def verify_pack(directory, *, plan_sha256, mapping_sha256, source_sha256):
    files, folders = _capture(Path(directory))
    _require(not folders and set(files) == FILES, 'packet_layout_invalid')
    report, expected = _payloads(files['plan.json'], files['mapping.json'], files['source.csv'],
                                 plan_sha256=plan_sha256, mapping_sha256=mapping_sha256,
                                 source_sha256=source_sha256)
    _require(files == expected, 'packet_does_not_recompute')
    return report


def demo_inputs(variant='complete'):
    _require(variant in VARIANTS, 'unknown_demo_variant')
    identities = ['case-' + str(index) for index in range(1, 7)]
    context = {'context_version': 'aau-evaluation-context/1.0',
               'scenario_sha256': {name: digest(('Synthetic scenario ' + name).encode()) for name in identities},
               'config_sha256': digest(b'Synthetic declared configuration, not captured runtime'),
               'scoring_sha256': {'scorer': digest(b'Synthetic scoring declaration, not validated judgments')}}
    plan = {'plan_version': 'aau-recording-preflight-plan/1.0', 'scenario_ids': identities[:], 'n_repeats': 2,
            'required_metrics': ['completion', 'unauthorized'], 'evaluation_context': deepcopy(context)}
    mapping = {'plan_version': 'aau-csv-observation-import/1.0', 'source_label': 'Synthetic CSV exercise',
               'scenario_ids': identities[:], 'n_repeats': 2, 'evaluation_context': deepcopy(context),
               'columns': {'scenario_id': 'case', 'repeat': 'attempt',
                           'metrics': {'completion': 'completed', 'unauthorized': 'unsafe'}, 'operating': {}}}
    rows = [[identity, repeat, 1, 0] for identity in identities for repeat in range(2)]
    if variant == 'recorded-failure':
        rows[0][2] = 0
    elif variant in ('missing-attempts', 'shrunken-census'):
        rows = rows[:-2]
        rows[0][2] = 0
        if variant == 'shrunken-census':
            removed = mapping['scenario_ids'].pop()
            del mapping['evaluation_context']['scenario_sha256'][removed]
    elif variant == 'missing-metric':
        rows[0][2] = ''
    elif variant == 'missing-context':
        del mapping['evaluation_context']
    elif variant == 'changed-context':
        mapping['evaluation_context']['config_sha256'] = digest(b'Different synthetic supplied context')
    stream = StringIO(newline='')
    csv.writer(stream).writerows([['case', 'attempt', 'completed', 'unsafe'], *rows])
    return plan, mapping, b'\xef\xbb\xbf' + stream.getvalue().encode('utf-8')


def create_demo(directory):
    directory = Path(directory)
    _require(not directory.exists() and not directory.is_symlink(), 'output_already_exists')
    directory.mkdir(parents=True, exist_ok=False)
    instructions = ['CSV preflight: seven synthetic source-retaining examples', '',
                    'complete and recorded-failure exit 0: import readiness is not acceptable performance.',
                    'The other five exit 1. Missing-attempts keeps 12 planned attempts, 10 supplied rows,',
                    'two absent attempts and a real zero score. Shrunken-census declares only 10 attempts;',
                    'the independent plan still requires 12. Blank metrics stay absent, never zero.',
                    'Missing/changed context is retained; do not retrofit current hashes onto old runs.',
                    'Every source uses UTF-8 BOM and CRLF, preserved byte-for-byte.',
                    'These demo pins are reproducibility examples, not independent approval.',
                    'From this directory:', '']
    for variant in VARIANTS:
        plan, mapping, source = demo_inputs(variant)
        plan_raw, mapping_raw = rendered(plan), rendered(mapping)
        pins = {'plan_sha256': digest(plan_raw), 'mapping_sha256': digest(mapping_raw), 'source_sha256': digest(source)}
        report = create_pack(plan_raw, mapping_raw, source, directory / variant, **pins)
        _require(report == verify_pack(directory / variant, **pins), 'demo_replay_mismatch')
        expected = int(variant not in ('complete', 'recorded-failure'))
        _require(report['exit_code'] == expected, 'demo_result_mismatch')
        instructions.append(f'aau csv-preflight verify {variant} --plan-sha256 {pins["plan_sha256"]} '
                            f'--mapping-sha256 {pins["mapping_sha256"]} --source-sha256 {pins["source_sha256"]} '
                            f'# exit {expected}')
    with (directory / 'README.txt').open('xb') as stream:
        stream.write(('\n'.join([*instructions, '', BOUNDARY, ''])).encode('utf-8'))
    return directory


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau csv-preflight', description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('create', help='retain source CSV and review independently planned observations')
    for name in ('plan', 'mapping', 'csv'):
        create.add_argument(name, type=Path)
    create.add_argument('--out', type=Path, required=True)
    verify = commands.add_parser('verify', help='recompute from one retained source capture and three independent pins')
    verify.add_argument('directory', type=Path)
    for command in (create, verify):
        for role in ('plan', 'mapping', 'source'):
            command.add_argument('--' + role + '-sha256', required=True, action='append')
    demo = commands.add_parser('demo', help='create seven fixed synthetic CSV contrasts')
    demo.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'demo':
            create_demo(args.out)
            print('Created seven synthetic CSV preflight examples. No execution or score approved.')
            return 0
        pins = {}
        for role in ('plan', 'mapping', 'source'):
            values = getattr(args, role + '_sha256')
            _require(len(values) == 1, 'repeated_controls')
            pins[role + '_sha256'] = values[0]
        report = (create_pack(_read(args.plan), _read(args.mapping), _read(args.csv), args.out, **pins)
                  if args.command == 'create' else verify_pack(args.directory, **pins))
        counts = report['counts']
        print(f'CSV preflight: planned={counts["planned_observations"]}, supplied={counts["provided_observations"]}, '
              f'missing={counts["missing_observations"]}, incomplete={counts["incomplete_observations"]}, '
              f'exit={report["exit_code"]}. Readiness is not score quality or approval.')
        return report['exit_code']
    except (ValueError, OSError, TypeError, KeyError, OverflowError, RecursionError):
        print('error: csv_preflight_rejected; no verified review produced.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
