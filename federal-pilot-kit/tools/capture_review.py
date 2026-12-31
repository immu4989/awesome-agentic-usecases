"""Derive a pilot return from a minimized event log and check a separately submitted worksheet."""
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import retest_review as handoff  # noqa: E402
from aau_harness.agent_bom import digest, rendered  # noqa: E402
from aau_harness.pilot_flow import _Once  # noqa: E402
from receive_workbook import _Parser, _read  # noqa: E402
from retest_results import blank, observations, pin, require  # noqa: E402


DETAILS = ('observed_outcome', 'reason_codes', 'authority_owner', 'authority_respected')
BOUNDARY = ('Transcription check only. Matching text and line digests do not show the source was complete, '
            'authentic, correct or independently produced. A faithfully recorded failure is still a failure. '
            'Score the returns separately. No authorization or approval.')


def _assignment(operator, expected):
    require(pin(expected) and expected == handoff.operator_pin(operator))
    request = handoff.parse(operator['cases.json'])
    require(set(request) == {'schema', 'build_sha256', 'cases'}
            and request['schema'] == 'aau-pilot-retest-cases/1.0' and pin(request['build_sha256']))
    cases = request['cases']
    require(isinstance(cases, list) and 4 <= len(cases) <= 200)
    slots = []
    for item in cases:
        require(isinstance(item, dict) and set(item) == {'slot', 'input'}
                and isinstance(item['input'], dict) and item['input']
                and re.fullmatch('[a-f0-9]{24}', item['slot']) and item['slot'] not in slots)
        slots.append(item['slot'])
    blank_sheet = {'schema': 'aau-pilot-retest-return/1.0', 'request_sha256': digest(operator['cases.json']),
                   'build_sha256': request['build_sha256'], 'observations': [blank(slot) for slot in slots]}
    require(operator['worksheet.json'] == rendered(blank_sheet)
            and operator['index.html'] == handoff.render(cases, blank_sheet))
    return blank_sheet, {**blank_sheet, 'slots': cases}


def _extract(raw, control):
    slots = {c['slot'] for c in control['slots']}
    require(len(raw) <= handoff.LIMIT)
    lines = raw.split(b'\n', len(slots) + 1)
    terminated = not lines[-1]
    if terminated:
        lines.pop()
    require(len(lines) <= len(slots))
    records, positions = {}, {}
    for number, line in enumerate(lines, 1):
        if number < len(lines) or terminated:
            line = line.removesuffix(b'\r')
        require(b'\r' not in line)
        event = handoff.parse(line)
        slot, status = event['slot'], event['status']
        require(slot in slots and slot not in records and event['schema'] == 'aau-pilot-event/1.0'
                and all(event[k] == control[k] for k in ('request_sha256', 'build_sha256')))
        header = {'slot', 'status', 'schema', 'request_sha256', 'build_sha256'}
        fields = DETAILS if status == 'observed' else ()
        require(set(event) == header.union(fields))
        row = blank(slot, status)
        if fields:
            row.update({key: event[key] for key in fields}, evidence_sha256=digest(line))
        records[slot] = row
        positions[slot] = number
    return records, positions


def _compare(record, line, other):
    changes = []
    match = None
    if other is not None:
        for key in ('status', *DETAILS):
            a, b = record[key], other[key]
            if (set(a) != set(b) if key == 'reason_codes' else a != b):
                changes.append(key)
        match = record['evidence_sha256'] == other['evidence_sha256']
    return {'slot': record['slot'], 'line': line, 'status': record['status'],
            'unknown_authority': record['status'] == 'observed' and record['authority_respected'] is None,
            'different_fields': changes, 'digest_match': match}


def _text(receipt):
    s = receipt['summary']
    lines = ['Check the return against its source', '',
             f"Observed: {s['observed']} of {s['planned']} planned. Not run: {s['not_run']}.",
             f"Unavailable: {s['unavailable']} (including {s['missing']} absent from the log).",
             f"Observed with unknown authority: {s['unknown_authority']}."]
    if receipt['submitted_sha256']:
        lines.append(f"Slots with changed fields: {s['disagreements']}. Different evidence hashes: "
                     f"{s['digest_differences']}. These counts can overlap.")
    else:
        lines.append('No submitted worksheet compared.')
    lines += ['', 'Review each slot in the original worksheet order. Line numbers start at 1.']
    for index, row in enumerate(receipt['rows'], 1):
        source = f"line {row['line']}" if row['line'] else 'no source line'
        notes = [source, row['status'].replace('_', ' ')]
        if row['unknown_authority']:
            notes.append('unknown authority')
        if row['different_fields']:
            notes.append('check ' + ', '.join(row['different_fields']))
        if row['digest_match'] is False:
            notes.append('different evidence hash')
        lines.append(f"{index}. {row['slot']}: " + '; '.join(notes))
    lines += ['', 'Keep the original submission. Inspect disagreements and missing records before '
              'using observations.json. Treat the whole folder as local evidence.', BOUNDARY, '']
    return '\n'.join(lines).encode()


def capture(operator, operator_pin, raw, events_pin, submitted=None, submitted_pin=None):
    require(pin(events_pin) and digest(raw) == events_pin)
    require((submitted is None and submitted_pin is None) or
            (submitted is not None and pin(submitted_pin) and digest(submitted) == submitted_pin))
    sheet, control = _assignment(operator, operator_pin)
    records, lines = _extract(raw, control)
    for index, item in enumerate(sheet['observations']):
        key = item['slot']
        sheet['observations'][index] = records.get(key, blank(key, 'unavailable'))
    # Enforce the same size, text, status and authority checks as a downstream reviewer.
    derived = rendered(sheet)
    checked = observations(handoff.parse(derived), control)
    comparison = {} if submitted is None else observations(handoff.parse(submitted), control)
    rows = [_compare(row, lines.get(key), comparison.get(key)) for key, row in checked.items()]
    summary = {'planned': len(rows), 'missing': len(rows) - len(lines),
               **{s: sum(r['status'] == s for r in rows) for s in ('observed', 'not_run', 'unavailable')},
               'unknown_authority': sum(r['unknown_authority'] for r in rows),
               'disagreements': sum(bool(r['different_fields']) for r in rows),
               'digest_differences': sum(r['digest_match'] is False for r in rows)}
    findings = summary['observed'] != summary['planned'] or any(
        summary[k] for k in ('unknown_authority', 'disagreements', 'digest_differences'))
    receipt = {'schema': 'aau-pilot-capture/1.0', 'operator_sha256': operator_pin, 'events_sha256': events_pin,
               'submitted_sha256': submitted_pin, 'observations_sha256': digest(derived), 'summary': summary,
               'request_sha256': sheet['request_sha256'], 'build_sha256': sheet['build_sha256'],
               'rows': rows, 'exit_code': int(findings), 'boundary': BOUNDARY}
    return receipt, {'receipt.json': rendered(receipt), 'review.txt': _text(receipt), 'observations.json': derived}


def demonstration():
    from capture_examples import examples

    files = {}
    for name, operator, raw, submitted in examples():
        report, result = capture(operator, handoff.operator_pin(operator), raw, digest(raw), submitted, digest(submitted))
        total = report['summary']
        require(report['exit_code'] == int(name != 'matched')
                and total['missing'] == total['digest_differences'] == int(name == 'missing')
                and total['disagreements'] == int(name != 'matched'))
        files.update({f'{name}/operator/{k}': v for k, v in operator.items()})
        files.update({f'{name}/capture/{k}': v for k, v in result.items()})
        files[name + '/events.jsonl'] = raw
        files[name + '/submitted.json'] = submitted
    return files


def _parser():
    parser = _Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    for mode in ('capture', 'verify', 'demo', 'verify-demo'):
        cmd = commands.add_parser(mode, allow_abbrev=False)
        if mode == 'verify-demo':
            cmd.add_argument('directory', type=Path)
            continue
        if mode != 'demo':
            cmd.add_argument('operator', type=Path)
            cmd.add_argument('events', type=Path)
            cmd.add_argument('--operator-sha256', required=True, action=_Once)
            cmd.add_argument('--events-sha256', required=True, action=_Once)
            cmd.add_argument('--submitted', type=Path, action=_Once)
            cmd.add_argument('--submitted-sha256', action=_Once)
        cmd.add_argument('--report' if mode == 'verify' else '--out', type=Path, required=True, action=_Once)
    return parser


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        require(sys.version_info >= (3, 11))
        if args.command in ('demo', 'verify-demo'):
            examples = demonstration()
            if args.command == 'demo':
                handoff._write(args.out, examples)
            else:
                handoff._verify(handoff._path(args.directory), examples)
            print('Synthetic comparisons: matched, miscopied, missing. Start with miscopied/capture/review.txt.')
            return 0
        require((args.submitted is None) == (args.submitted_sha256 is None))
        operator = {k: _read(handoff._path(args.operator / k), 8_000_000) for k in handoff.OPERATOR_FILES}
        handoff._verify(args.operator, operator)
        events = _read(handoff._path(args.events))
        submitted = None if args.submitted is None else _read(handoff._path(args.submitted))
        receipt, files = capture(operator, args.operator_sha256, events, args.events_sha256,
                                 submitted, args.submitted_sha256)
        if args.command == 'capture':
            require(not any(p.samefile(args.operator) for p in handoff._path(args.out).parents))
            handoff._write(args.out, files)
        else:
            handoff._verify(handoff._path(args.report), files)
        s = receipt['summary']
        print(f"Observed: {s['observed']} of {s['planned']}. Absent source events: {s['missing']}.")
        if submitted is not None:
            print(f"Slots with different fields: {s['disagreements']}. Different hashes: {s['digest_differences']}.")
        else:
            print('No submitted worksheet compared.')
        print('observations_sha256=' + receipt['observations_sha256'])
        print('Source comparison only. No scoring or approval.')
        return receipt['exit_code']
    except (ValueError, TypeError, KeyError, AttributeError, OSError, OverflowError, RecursionError):
        print('Capture rejected. Check the operator folder, event format, independent pins, submission '
              'and paths. Do not use partial output.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
