"""Exercise the standalone common-workload review with three separate source pins."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


TOOL = Path(__file__).resolve().parents[1] / 'tools/pilot_strata.py'
pytestmark = pytest.mark.skipif(sys.version_info < (3, 11) or not TOOL.is_file(),
                                reason='checkout tool requires Python 3.11+')
SOURCES = ('plan', 'ledger', 'strata')


def run(*args, expect=0):
    done = subprocess.run([sys.executable, '-I', '-B', '-S', TOOL, *args], capture_output=True,
                          timeout=30, cwd=TOOL.parent.parent)
    assert done.returncode == expect, (done.stdout, done.stderr)
    assert b'example-' not in done.stdout + done.stderr
    if expect == 2:
        assert b'Traceback' not in done.stderr


@pytest.fixture(scope='module')
def demos(tmp_path_factory):
    result = tmp_path_factory.mktemp('workloads').resolve() / 'cases'
    run('demo', '--out', result)
    return result


def arguments(folder, pins=None):
    if pins is None:
        pins = json.loads((folder / 'pins.json').read_bytes())
    return [*(folder / f'{source}.json' for source in SOURCES),
            *(item for source in SOURCES for item in (f'--{source}-sha256', pins[source]))]


def pair(value):
    return value['numerator'], value['denominator']


@pytest.mark.parametrize('name, interval, flag, code', [
    ('reversal', ((-3, 40), (-3, 40)), 'direction_reversal', 1),
    ('missing', ((-3, 40), (1, 20)), 'missing_outcomes', 1),
    ('gap', None, 'missing_arm', 1),
    ('hidden-loss', ((3, 100), (3, 100)), 'within_group_loss', 1),
    ('consistent', ((1, 10), (1, 10)), None, 0),
])
def test_demo_replays_from_separate_sources(demos, tmp_path, name, interval, flag, code):
    case = demos / name
    out = tmp_path.resolve() / 'recreated'
    run('create', *arguments(case), '--out', out, expect=code)
    run('verify', *arguments(case), '--report', out, expect=code)
    assert {p.name for p in out.iterdir()} == {'report.json', 'review.html'}
    for path in out.iterdir():
        assert path.read_bytes() == (case / 'review' / path.name).read_bytes()
        assert b'example-' not in path.read_bytes() and b'unit_id' not in path.read_bytes()
    report = json.loads((out / 'report.json').read_bytes())
    assert report['exit_code'] == code
    assert report['human_review_required'] is True and report['approval'] == 'not_assessed'
    assert flag in report['flags'] if flag else not report['flags']
    analysis = report['analysis']
    assert analysis['reversal'] == (name == 'reversal')
    if interval is not None:
        assert tuple(pair(analysis['standardized'][k]) for k in ('lower', 'upper')) == interval
    else:
        assert analysis['standardized'] is None and analysis['unsupported_groups'] == ['complex']
    if name == 'reversal':
        assert pair(analysis['overall']['contrast']['lower']) == (33, 100)
    if name == 'missing':
        assert [pair(group['weight']) for group in analysis['groups']] == [(1, 2)] * 2
    if name == 'hidden-loss':
        assert analysis['standardized']['direction'] == 'increase'


@pytest.mark.parametrize('target', ['report.json', 'review.html', 'extra'])
def test_altered_or_extra_report_bytes_are_not_accepted(demos, tmp_path, target):
    case = demos / 'reversal'
    out = shutil.copytree(case / 'review', tmp_path.resolve() / 'out')
    with (out / target).open('ab') as stream:
        stream.write(b' ')
    run('verify', *arguments(case), '--report', out, expect=2)
    run('create', *arguments(case), '--out', out, expect=2)
    assert (out / target).read_bytes().endswith(b' ')


@pytest.mark.parametrize('source', SOURCES)
def test_each_pin_required_and_not_repeatable(demos, tmp_path, source):
    case = demos / 'consistent'
    out = tmp_path.resolve() / 'never'
    args = arguments(case)
    offset = args.index(f'--{source}-sha256')
    run('create', *args, *args[offset:offset + 2], '--out', out, expect=2)
    run('create', *args[:offset], *args[offset + 2:], '--out', out, expect=2)
    args[offset + 1] = '0' * 64
    run('create', *args, '--out', out, expect=2)
    assert not out.exists()


@pytest.mark.parametrize('change', ['unknown_unit', 'omit', 'duplicate', 'phantom', 'wrong_plan', 'renamed',
                                    'extra_field', 'duplicate_json_key', 'ledger_scope', 'unexpected_outcome'])
def test_inconsistent_sources_refused_even_if_redigested(demos, tmp_path, change):
    case = shutil.copytree(demos / 'missing', tmp_path.resolve() / 'inputs')
    source = 'ledger' if change in ('ledger_scope', 'unexpected_outcome') else 'strata'
    path = case / f'{source}.json'
    data = json.loads(path.read_bytes())
    members = data.get('membership', [])
    if change == 'omit':
        members.pop()
    elif change == 'duplicate':
        members[-1] = members[0]
    elif change == 'unknown_unit':
        members[0]['unit_id'] = 'example-unassigned'
    elif change == 'phantom':
        data['groups'].append('unseen')
    elif change == 'wrong_plan':
        data['plan_sha256'] = 'f' * 64
    elif change == 'renamed':
        members[0]['group'] = 'other'
    elif change == 'extra_field':
        members[0]['outcome'] = 'success'
    elif change == 'ledger_scope':
        data['follow_up_days'] += 1
    elif change == 'unexpected_outcome':
        data['observations'][0]['outcome'] = 'unknown'
    raw = json.dumps(data).encode()
    if change == 'duplicate_json_key':
        raw = b'{"groups": [],' + raw[1:]
    path.write_bytes(raw)
    pins = json.loads((case / 'pins.json').read_bytes())
    pins[source] = sha256(raw).hexdigest()
    run('create', *arguments(case, pins), '--out', case / 'never', expect=2)
    assert not (case / 'never').exists()


def test_public_preview_contains_only_fixed_examples(demos, tmp_path):
    out = tmp_path.resolve() / 'site'
    run('preview', '--out', out)
    assert {p.name for p in out.iterdir()} == {p.name + '.html' for p in demos.iterdir()}
    for page in out.iterdir():
        html = page.read_text(encoding='utf-8')
        assert 'Synthetic example' in html and 'example-' not in html and '<script' not in html
        for name in out.iterdir():
            assert f'href="{name.name}"' in html
    run('preview', '--out', out, expect=2)
