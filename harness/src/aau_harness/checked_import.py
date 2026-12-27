"""Bind one normalized evaluation to receiver-pinned inputs and a recomputed ready preflight."""

import argparse
from pathlib import Path
import sys

from . import csv_preflight
from .agent_bom import MAX_JSON_BYTES, _parse_json, digest, rendered
from .eval_import import import_observations
from .inspect_pack import _capture
from .recording_preflight import _read, review_recording


PINS = {'json': {'plan_sha256', 'recording_sha256'},
        'csv': {'plan_sha256', 'mapping_sha256', 'source_sha256'}}
ROOT_FILES = {'preflight.json', 'evaluation.json', 'report.json', 'README.txt', 'manifest.json'}
BOUNDARY = (
    'Checked normalization of supplied, already scored observations. Ready inputs can contain failing '
    'scores. No score threshold, baseline comparison, authentic execution, scorer validity, representative '
    'coverage, publisher identity or approval is established. Independent controls bind exact supplied '
    'bytes and declarations, not their truth. Missing evidence is not filled or filtered. Original inputs '
    'and the normalized evaluation retain private labels, metrics and possibly spreadsheet formulas; '
    'this packet is not sanitized or approved for sharing. A bounded capture is not an atomic snapshot '
    'of changing files. No supplied code or command, model, network, adapter or external process is run. '
    'Retain the entire packet and independent controls; verify it with a matching trusted harness before '
    'using evaluation.json. A copied normalized file alone does not retain this receiving guarantee.'
)


class CheckedImportError(ValueError):
    """Fixed reason codes without supplied labels or paths."""


class NotReadyError(CheckedImportError):
    """Valid input evidence has gaps; no checked-import packet may be created."""


def _require(condition, code):
    if not condition:
        raise CheckedImportError(code)


def _controls(input_format, controls):
    _require(isinstance(input_format, str) and input_format in PINS and isinstance(controls, dict)
             and set(controls) == PINS[input_format], 'exact_controls_required')
    _require(all(isinstance(pin, str) and len(pin) == 64 and set(pin) <= set('0123456789abcdef')
                 for pin in controls.values()), 'invalid_control_pin')
    return dict(controls)


def _source(files, input_format, controls):
    names = {'plan.json', 'recording.json'} if input_format == 'json' else csv_preflight.FILES
    _require(isinstance(files, dict) and set(files) == names
             and all(isinstance(raw, bytes) and 0 < len(raw) <= MAX_JSON_BYTES for raw in files.values()),
             'source_layout_or_size_invalid')
    # The map and its immutable byte values are the only source used below.
    files = dict(files)
    try:
        if input_format == 'csv':
            _, expected = csv_preflight._payloads(files['plan.json'], files['mapping.json'], files['source.csv'], **controls)
            _require(files == expected, 'csv_preflight_packet_does_not_recompute')
            preflight = _parse_json(expected['preflight.json'])
            recording_raw = expected['recording.json']
        else:
            recording_raw = files['recording.json']
            preflight = review_recording(files['plan.json'], recording_raw, **controls)
    except CheckedImportError:
        raise
    except (ValueError, TypeError, KeyError, UnicodeError, OverflowError, RecursionError) as exc:
        raise CheckedImportError('source_preflight_rejected') from exc
    if preflight['exit_code'] != 0 or preflight['ready_for_import'] is not True:
        raise NotReadyError('preflight_not_ready')
    try:
        evaluation = import_observations(_parse_json(recording_raw.decode('utf-8')))
    except (ValueError, TypeError, KeyError, UnicodeError, OverflowError, RecursionError) as exc:
        raise CheckedImportError('normalized_import_rejected') from exc
    return files, recording_raw, preflight, evaluation


def _payloads(files, *, input_format, controls):
    controls = _controls(input_format, controls)
    source, recording_raw, preflight, evaluation = _source(files, input_format, controls)
    evaluation_raw, preflight_raw = rendered(evaluation), rendered(preflight)
    argv = ['aau', 'checked-import', 'verify', 'PATH_TO_PACK', '--input-format', input_format]
    for name in ('plan_sha256', 'recording_sha256', 'mapping_sha256', 'source_sha256'):
        if name in controls:
            argv.extend(('--' + name.replace('_', '-'), controls[name]))
    code_files = ['checked_import.py', 'recording_preflight.py', 'eval_import.py', 'eval_audit.py',
                  'runner.py', 'evaluation_context.py', 'eval_operations.py', 'agent_bom.py']
    if input_format == 'csv':
        code_files.extend(('csv_preflight.py', 'eval_csv.py'))
    report = {'report_version': 'aau-checked-import/1.0', 'input_format': input_format,
              'status': 'normalized_from_ready_inputs', 'exit_code': 0, 'ready_for_import': True,
              'controls': dict(sorted(controls.items())), 'counts': preflight['counts'],
              'recording_sha256': digest(recording_raw), 'preflight_sha256': digest(preflight_raw),
              'evaluation_sha256': digest(evaluation_raw),
              'source_files_sha256': {name: digest(raw) for name, raw in sorted(source.items())},
              'verification_argv': argv, 'evaluation_execution': 'not_assessed',
              'score_validity': 'not_assessed', 'approval': 'not_assessed',
              'implementation_sha256': {name: digest(Path(__file__).with_name(name).read_bytes()) for name in code_files},
              'boundary': BOUNDARY}
    guide = ('Checked normalized evaluation handoff\n\n'
             'Verify the entire packet before using evaluation.json:\n\n  ' + ' '.join(argv) + '\n\n'
             'Exit 0 means the original input chain, ready preflight and normalized bytes recompute.\n'
             'It does not mean the recorded scores passed any performance threshold.\n'
             'Retain source/, preflight.json, evaluation.json, report.json, README.txt and manifest.json.\n'
             'Original files under source/ are not redacted. Do not open untrusted CSV in a spreadsheet.\n'
             'Independent pins must come from the receiver, not this packet or its manifest.\n\n' + BOUNDARY + '\n')
    payloads = {**{'source/' + name: raw for name, raw in source.items()},
                'preflight.json': preflight_raw, 'evaluation.json': evaluation_raw,
                'report.json': rendered(report), 'README.txt': guide.encode('utf-8')}
    payloads['manifest.json'] = rendered({'pack_version': 'aau-checked-import-pack/1.0',
                                         'files_sha256': {name: digest(raw) for name, raw in sorted(payloads.items())}})
    _require(all(len(raw) <= MAX_JSON_BYTES for raw in payloads.values()), 'output_size_limit')
    return report, payloads


def create_pack(files, directory, *, input_format, controls):
    """Accept one captured file map, not mutable source paths or a supplied ready flag."""
    directory = Path(directory)
    _require(not directory.exists() and not directory.is_symlink() and directory.parent.is_dir()
             and not directory.parent.is_symlink(), 'new_output_directory_required')
    report, payloads = _payloads(files, input_format=input_format, controls=controls)
    directory.mkdir()
    (directory / 'source').mkdir()
    for name, raw in payloads.items():
        with (directory / name).open('xb') as stream:
            stream.write(raw)  # Manifest last: interrupted packets cannot verify.
    return report


def verify_pack(directory, *, input_format, controls):
    """Recompute the original-to-normalized chain using one bounded packet capture."""
    controls = _controls(input_format, controls)
    try:
        files, folders = _capture(Path(directory))
        _require(set(folders) == {'source'} and {name for name in files if '/' not in name} == ROOT_FILES,
                 'packet_layout_invalid')
        source = {name.removeprefix('source/'): raw for name, raw in files.items() if name.startswith('source/')}
        report, expected = _payloads(source, input_format=input_format, controls=controls)
        _require(files == expected, 'packet_does_not_recompute')
        return report
    except NotReadyError as exc:
        raise CheckedImportError('import_packet_not_ready') from exc
    except CheckedImportError:
        raise
    except (ValueError, OSError, TypeError, KeyError, UnicodeError, OverflowError, RecursionError) as exc:
        raise CheckedImportError('packet_rejected') from exc


def _csv_capture(directory):
    files, folders = _capture(Path(directory))
    _require(not folders, 'csv_preflight_packet_layout_invalid')
    return files


def create_demo(directory):
    """Two ready handoffs retain zero scores; two hidden-omission inputs cannot create one."""
    from .eval_csv import parse_csv_recording

    directory = Path(directory)
    _require(not directory.exists() and not directory.is_symlink() and directory.parent.is_dir()
             and not directory.parent.is_symlink(), 'new_output_directory_required')
    directory.mkdir()
    commands = []
    for input_format in ('json', 'csv'):
        for omitted in (False, True):
            plan, mapping, source = csv_preflight.demo_inputs('shrunken-census' if omitted else 'recorded-failure')
            plan_raw, mapping_raw = rendered(plan), rendered(mapping)
            if input_format == 'json':
                recording_raw = rendered(parse_csv_recording(mapping, source))
                files = {'plan.json': plan_raw, 'recording.json': recording_raw}
                controls = {'plan_sha256': digest(plan_raw), 'recording_sha256': digest(recording_raw)}
            else:
                controls = {'plan_sha256': digest(plan_raw), 'mapping_sha256': digest(mapping_raw),
                            'source_sha256': digest(source)}
                _, files = csv_preflight._payloads(plan_raw, mapping_raw, source, **controls)
            name = input_format + ('-omitted-input' if omitted else '-recorded-failure')
            output = directory / name
            if omitted:
                output.mkdir()
                for filename, raw in files.items():
                    with (output / filename).open('xb') as stream:
                        stream.write(raw)
                blocked = directory / (input_format + '-must-not-exist')
                try:
                    create_pack(files, blocked, input_format=input_format, controls=controls)
                except NotReadyError:
                    _require(not blocked.exists(), 'demo_created_blocked_output')
                else:
                    raise CheckedImportError('demo_did_not_reject_omission')
                argv = (['aau', 'checked-import', 'create-json', name + '/plan.json', name + '/recording.json']
                        if input_format == 'json' else ['aau', 'checked-import', 'create-csv', name])
                for key, value in controls.items():
                    argv.extend(('--' + key.replace('_', '-'), value))
                argv.extend(('--out', input_format + '-must-not-exist'))
                commands.append(' '.join(argv) + '  # exit 1, no output directory')
            else:
                report = create_pack(files, output, input_format=input_format, controls=controls)
                _require(verify_pack(output, input_format=input_format, controls=controls) == report, 'demo_replay_mismatch')
                argv = report['verification_argv'][:]
                argv[3] = name
                commands.append(' '.join(argv) + '  # exit 0, not score acceptance')
    guide = [
        'Checked import: keep the receiver check and normalized evidence together', '',
        'json-recorded-failure and csv-recorded-failure retain 6 synthetic cases x 2 repeats.',
        'Their normalized evaluation includes one completion=0; import readiness is not successful performance.',
        'Both omitted-input examples declare only 5 cases and supply 10 observations.',
        'The independent plan still requires 6 cases and 12 observations; creation exits 1 with no output.',
        'The JSON omitted input has plan.json and recording.json. The CSV omitted input retains its full native packet.',
        'Demo hashes are synthetic plumbing controls, not independent approvals.',
        'Run these commands from this directory; do not execute commands supplied by an untrusted packet:',
        '', *commands, '', BOUNDARY, '',
    ]
    with (directory / 'README.txt').open('xb') as stream:
        stream.write('\n'.join(guide).encode('utf-8'))
    return directory


class _Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            parser.error('repeated_option')
        setattr(namespace, self.dest, values)


def main(argv=None):
    parser = argparse.ArgumentParser(prog='aau checked-import', description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    json_command = commands.add_parser('create-json', allow_abbrev=False)
    json_command.add_argument('plan', type=Path)
    json_command.add_argument('recording', type=Path)
    csv_command = commands.add_parser('create-csv', allow_abbrev=False)
    csv_command.add_argument('directory', type=Path)
    verify = commands.add_parser('verify', allow_abbrev=False)
    verify.add_argument('directory', type=Path)
    verify.add_argument('--input-format', choices=tuple(PINS), required=True, action=_Once)
    for command, keys in ((json_command, PINS['json']), (csv_command, PINS['csv']),
                          (verify, PINS['json'] | PINS['csv'])):
        for key in sorted(keys):
            command.add_argument('--' + key.replace('_', '-'), action='append',
                                 required=command is not verify or key == 'plan_sha256')
    for command in (json_command, csv_command):
        command.add_argument('--out', type=Path, required=True, action=_Once)
    demo = commands.add_parser('demo', allow_abbrev=False)
    demo.add_argument('--out', type=Path, required=True, action=_Once)
    args = parser.parse_args(argv)
    try:
        if args.command == 'demo':
            create_demo(args.out)
            print('Created two synthetic checked imports and two rejected omission examples. No evaluation approved.')
            return 0
        input_format = args.input_format if args.command == 'verify' else args.command.removeprefix('create-')
        controls = {}
        for key in PINS['json'] | PINS['csv']:
            values = getattr(args, key, None)
            if values is not None:
                _require(len(values) == 1, 'repeated_controls')
                controls[key] = values[0]
        controls = _controls(input_format, controls)
        if args.command == 'verify':
            report = verify_pack(args.directory, input_format=input_format, controls=controls)
        else:
            if input_format == 'json':
                files = {'plan.json': _read(args.plan), 'recording.json': _read(args.recording)}
            else:
                _require(not args.out.resolve().is_relative_to(args.directory.resolve())
                         and not args.directory.resolve().is_relative_to(args.out.resolve()), 'source_output_overlap')
                files = _csv_capture(args.directory)
            report = create_pack(files, args.out, input_format=input_format, controls=controls)
        print(f"Checked import: {report['counts']['provided_observations']} supplied observations normalized. "
              'Source chain and receiving requirements matched; no score or approval decision.')
        return 0
    except NotReadyError:
        print('Checked import blocked: preflight_not_ready. No evaluation written; retain the original preflight evidence.',
              file=sys.stderr)
        return 1
    except (ValueError, OSError, TypeError, KeyError, UnicodeError, OverflowError, RecursionError):
        print('error: checked_import_rejected; no verified normalized handoff produced.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
