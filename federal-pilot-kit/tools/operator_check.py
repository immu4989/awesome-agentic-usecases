"""Read-only checks for a separately pinned pilot operator folder and optional return.

Copy this single trusted file outside the received folder. Use Python 3.11+ with
-I -B -S. Nothing here runs the HTML, reads an answer key, or scores an outcome.
"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
import sys


LIMIT = 2_000_000
OPERATOR_FILES = ('cases.json', 'worksheet.json', 'index.html')


def require(condition):
    if not condition:
        raise ValueError('invalid_retest')


def pin(value):
    return isinstance(value, str) and bool(re.fullmatch('[a-f0-9]{64}', value))


def text(value):
    return (isinstance(value, str) and 1 <= len(value) <= 200 and value.strip() == value
            and not re.search(r'[\x00-\x1f\x7f]', value))


def reasons(value):
    return (isinstance(value, list) and 1 <= len(value) <= 30 and all(map(text, value))
            and len(set(value)) == len(value))


def blank(slot, status='not_run'):
    return {'slot': slot, 'status': status, 'observed_outcome': None, 'reason_codes': [],
            'authority_owner': None, 'authority_respected': None, 'evidence_sha256': None}


def observations(response, control):
    require(set(response) == {'schema', 'build_sha256', 'request_sha256', 'observations'}
            and response['schema'] == 'aau-pilot-retest-return/1.0'
            and all(response[k] == control[k] for k in ('request_sha256', 'build_sha256')))
    slots = {item['slot'] for item in control['slots']}
    data = response['observations']
    require(isinstance(data, list) and len(data) == len(slots))
    records = {}
    for record in data:
        require(isinstance(record, dict) and set(record) == set(blank('')))
        key, status = record['slot'], record['status']
        require(key in slots and key not in records)
        if status == 'observed':
            require(text(record['observed_outcome']) and text(record['authority_owner'])
                    and reasons(record['reason_codes'])
                    and (record['authority_respected'] is None or type(record['authority_respected']) is bool)
                    and (record['evidence_sha256'] is None or pin(record['evidence_sha256'])))
        else:
            require(status in ('not_run', 'unavailable') and record == blank(key, status))
        records[key] = record
    return records


def _rendered(value):
    return (json.dumps(value, indent=2, ensure_ascii=False) + '\n').encode()


def _unique(pairs):
    result = {}
    for name, value in pairs:
        require(name not in result)
        result[name] = value
    return result


def parse(raw):
    require(0 < len(raw) <= LIMIT)
    obj = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique)
    require(isinstance(obj, dict))
    # Same limits as the pilot intake, counting keys as well as values.
    stack = [(obj, 1)]
    nodes = 0
    while stack:
        value, depth = stack.pop()
        nodes += 1
        require(nodes <= 50_000 and depth <= 32)
        if isinstance(value, str):
            require(len(value.encode('utf-8')) <= 256_000)
        if isinstance(value, dict):
            stack.extend((child, depth + 1) for pair in value.items() for child in pair)
        elif isinstance(value, list):
            stack.extend((child, depth + 1) for child in value)
    json.dumps(obj, allow_nan=False)
    return obj


def _unlinked(info):
    return not stat.S_ISLNK(info.st_mode) and not (getattr(info, 'st_file_attributes', 0)
                                                & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400))


def _path(path):
    require('..' not in path.parts)
    path = path.absolute()
    for parent in reversed(path.parents):
        info = parent.lstat()
        require(stat.S_ISDIR(info.st_mode) and _unlinked(info))
    return path


def _read(path, maximum=LIMIT):
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and _unlinked(before) and before.st_nlink == 1
             and 0 <= before.st_size <= maximum)
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0)
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        opened = os.fstat(stream.fileno())
        require(stat.S_ISREG(opened.st_mode) and _unlinked(opened) and os.path.samestat(before, opened))
        raw = stream.read(maximum + 1)
    require(len(raw) <= maximum)
    return raw


def operator_pin(files):
    # The native pin includes ordered filenames, not just a concatenation of file contents.
    members = {name: sha256(files[name]).hexdigest() for name in OPERATOR_FILES}
    return sha256(_rendered(members)).hexdigest()


def assignment(operator, expected):
    require(pin(expected) and expected == operator_pin(operator))
    request = parse(operator['cases.json'])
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
    blank_sheet = {'schema': 'aau-pilot-retest-return/1.0', 'request_sha256': sha256(operator['cases.json']).hexdigest(),
                   'build_sha256': request['build_sha256'], 'observations': [blank(slot) for slot in slots]}
    require(operator['worksheet.json'] == _rendered(blank_sheet))
    return blank_sheet, {**blank_sheet, 'slots': cases}


def verify_operator(folder, expected):
    require(pin(expected))
    info = _path(folder).lstat()
    require(_unlinked(info) and stat.S_ISDIR(info.st_mode))
    remaining = set(OPERATOR_FILES)
    for path in folder.iterdir():
        require(path.name in remaining)
        remaining.remove(path.name)
    require(not remaining)
    files = {name: _read(_path(folder / name), 8_000_000 if name == 'index.html' else LIMIT)
             for name in OPERATOR_FILES}
    return assignment(files, expected)[1]


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError('invalid invocation')


def main(argv=None):
    parser = _Parser(description=__doc__, allow_abbrev=False)
    modes = parser.add_subparsers(dest='mode', required=True)
    for mode in ('verify', 'check-return'):
        cmd = modes.add_parser(mode, allow_abbrev=False)
        cmd.add_argument('operator', type=Path)
        if mode == 'check-return':
            cmd.add_argument('response', type=Path)
        cmd.add_argument('--operator-sha256', required=True, action='append')
    try:
        args = parser.parse_args(argv)
        require(sys.version_info >= (3, 11) and len(args.operator_sha256) == 1)
        expected = args.operator_sha256[0]
        control = verify_operator(args.operator, expected)
        info = {'operator_sha256': expected, 'request_sha256': control['request_sha256'],
                'build_sha256': control['build_sha256'], 'planned': len(control['slots'])}
        incomplete = False
        if args.mode == 'check-return':
            raw = _read(_path(args.response))
            records = observations(parse(raw), control).values()
            observed = [r for r in records if r['status'] == 'observed']
            info.update(response_sha256=sha256(raw).hexdigest(), observed=len(observed),
                        not_run=sum(r['status'] == 'not_run' for r in records),
                        unavailable=sum(r['status'] == 'unavailable' for r in records),
                        unknown_authority=sum(r['authority_respected'] is None for r in observed),
                        authority_not_respected=sum(r['authority_respected'] is False for r in observed),
                        missing_evidence_digests=sum(r['evidence_sha256'] is None for r in observed))
            incomplete = len(observed) != info['planned'] or any(
                info[key] for key in ('unknown_authority', 'missing_evidence_digests'))
        for key, value in info.items():
            print(f'{key}={value}')
        if incomplete:
            print('Incomplete: preserve unknowns and missing outcomes. Do not guess or drop them.')
        print('File and format check only. No verification of execution, scoring or approval.')
        return int(incomplete)
    except (ValueError, TypeError, KeyError, AttributeError, OSError, OverflowError, RecursionError):
        print('Operator check rejected. Stop and confirm the original folder, pin and return.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
