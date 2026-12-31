"""Check local trial-inventory.rq SELECT results against independently retained report bytes."""
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from operator_check import _path, _read, parse, pin, require  # noqa: E402
from trial_delta import demonstration  # noqa: E402
from trial_provenance import AAU  # noqa: E402
from aau_harness.agent_bom import digest, rendered  # noqa: E402
from receive_workbook import _Parser  # noqa: E402


COLUMNS = ['report', 'run', 'state', 'beforeFile', 'afterFile']
STRING = 'http://www.w3.org/2001/XMLSchema#string'


def entity(stamp):
    require(pin(stamp))
    return AAU + 'sha256/' + stamp


def expected(raw):
    report = parse(raw)
    require(report['schema'] == 'aau-trial-delta/1.0')
    before, after = (report[side]['input_receipt'] for side in ('before', 'after'))
    series = before['series_sha256']
    require(pin(series) and after['series_sha256'] == series)
    for side, receipt in [('before', before), ('after', after)]:
        require(digest(rendered(receipt)) == report[side]['returns_sha256'])
    runs = report['runs']
    require(isinstance(runs, list) and 2 <= len(runs) <= 10)
    planned = [f'run-{i:02d}' for i in range(1, len(runs) + 1)]
    require([row['run'] for row in runs] == planned)
    require(set(before['returns']) == set(after['returns']) == set(planned))
    result = entity(digest(raw))
    for row in runs:
        run = row['run']
        old, new = (receipt['returns'][run] for receipt in (before, after))
        state = ('absent' if old is None and new is None else 'arrived' if old is None else
                 'withdrawn' if new is None else 'unchanged' if old == new else 'revised')
        require(row['state'] == state)
        yield (result, AAU + 'series/' + series + '/' + run, state,
               None if old is None else entity(old), None if new is None else entity(new))


def binding(row):
    require(isinstance(row, dict) and set(row) <= set(COLUMNS))
    state = row['state']
    require(isinstance(state['value'], str) and state['type'] == 'literal')
    require(set(state) <= {'type', 'value', 'datatype'} and state.get('datatype', STRING) == STRING)
    for key in row.keys() - {'state'}:
        term = row[key]
        require(set(term) == {'type', 'value'} and term['type'] == 'uri' and isinstance(term['value'], str))
    return tuple(row[key]['value'] if key in row else None for key in COLUMNS)


def reports(args):
    if args.demo:
        files = demonstration()
        for name in ('late', 'replaced', 'withdrawn'):
            yield files[name + '/review/report.json']
        return
    require(len(args.report) <= 20)
    seen = set()
    for path, stamp in args.report:
        require(pin(stamp) and stamp not in seen)
        raw = _read(_path(Path(path)))
        require(digest(raw) == stamp)
        seen.add(stamp)
        yield raw


def main(argv=None):
    parser = _Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument('results', type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--demo', action='store_true')
    source.add_argument('--report', nargs=2, action='append', metavar=('REPORT', 'SHA256'))
    try:
        args = parser.parse_args(argv)
        data = parse(_read(_path(args.results), 512_000))
        require(set(data) == {'head', 'results'} and data['head'] == {'vars': COLUMNS})
        require(set(data['results']) == {'bindings'})
        rows = data['results']['bindings']
        require(isinstance(rows, list) and len(rows) <= 200)
        wanted = Counter(item for raw in reports(args) for item in expected(raw))
        actual = Counter(map(binding, rows))
        if actual != wanted:
            print(f'Expected rows missing: {sum((wanted - actual).values())}; '
                  f'unexpected or repeated rows: {sum((actual - wanted).values())}. '
                  'Check report scope, run IDs and both file bindings.', file=sys.stderr)
            return 2
        print(f'{len(rows)} inventory rows match. This checks query output, not trial correctness or execution.')
        return 0
    except (ValueError, TypeError, OSError, KeyError, RecursionError, OverflowError, AttributeError):
        print('Inventory check rejected. Check the SELECT JSON format, report files and pins.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
