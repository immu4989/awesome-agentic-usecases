"""Offline CLI replay for expiring allowances versus a separately pinned lifecycle plan."""
import json
import shutil
import subprocess
import sys
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import pytest

from aau_harness.agent_bom import rendered
from aau_harness.lifecycle_cost import review_costs

TOOL = Path(__file__).resolve().parents[1] / 'tools/pilot_pricing.py'
pytestmark = pytest.mark.skipif(sys.version_info < (3, 11) or not TOOL.is_file(),
                                reason='pilot pricing requires a Python 3.11+ checkout')
SOURCES = ('plan', 'rates', 'terms')
EXITS = {'surge': 1, 'even': 1, 'unknown-timing': 1, 'unknown-exit': 1, 'fixed': 0}


def cli(cwd, *args, expect=0, guard=False):
    prefix = []
    if guard:
        # Even a URL supplied as evidence is a declaration, not an instruction to fetch it.
        prefix = ['-c', (
            "import runpy, sys; "
            "sys.addaudithook(lambda event,args: (_ for _ in ()).throw(RuntimeError('offline guard')) "
            "if event.startswith('socket.') or event in ('subprocess.Popen','os.system') else None); "
            "sys.argv=sys.argv[1:]; runpy.run_path(sys.argv[0],run_name='__main__')"
        )]
    done = subprocess.run([sys.executable, '-I', '-B', '-S', *prefix, str(TOOL), *map(str, args)],
                          cwd=cwd, timeout=30, text=True, capture_output=True)
    assert done.returncode in ((0, 1) if expect is None else (expect,)), (done.stdout, done.stderr)
    assert 'private-marker' not in done.stdout + done.stderr and 'Traceback' not in done.stderr
    if done.returncode == 2:
        assert not done.stdout and done.stderr
    return done.returncode


def pin(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def arguments(folder):
    paths = [folder / f'{name}.json' for name in SOURCES]
    return [*paths, *(arg for name, path in zip(SOURCES, paths) for arg in (f'--{name}-sha256', pin(path)))]


@pytest.fixture(scope='module')
def demos(tmp_path_factory):
    root = tmp_path_factory.mktemp('pricing handoff').resolve()
    cli(root, 'demo', '--out', 'demo', guard=True)
    assert {p.name for p in (root / 'demo').iterdir()} == set(EXITS)
    cli(root, 'verify-demo', 'demo')
    return root / 'demo'


def checked(folder, out, code=None, guard=False):
    args = arguments(folder)
    status = cli(out.parent, 'create', *args, '--out', out, expect=code, guard=guard)
    assert {p.name for p in out.iterdir()} == {'report.json', 'review.html'}
    report = read(out / 'report.json')
    assert report['exit_code'] == status == int(bool(report['flags']))
    assert report['human_review_required'] is True and report['approval'] == 'not_assessed'
    assert report['source_sha256'] == {key: pin(folder / f'{key}.json') for key in SOURCES}
    cli(out.parent, 'verify', *args, '--report', out, expect=status)
    return report


def check_calendar(calendar, baseline, terms):
    months = calendar['monthly_cases']
    assert len(months) == baseline['months'] and sum(months) == baseline['cases']
    per_month = [Decimal(terms['monthly_fee_usd']) +
                 Decimal(terms['overage_usd']) * max(0, count - terms['included_cases']) for count in months]
    charge = sum(per_month)
    assert calendar['charge_usd'] == f'{charge:.6f}'
    assert calendar['monthly_charges_usd'] == [f'{price:.6f}' for price in per_month]
    assert calendar['peak_month_usd'] == f'{max(per_month):.6f}'
    # Replace exactly one line. Do not drop the other costs or count the flat charge twice.
    amounts = {row['cost_id']: row['extended_cost_usd'] for row in baseline['cost_items']}
    flat = amounts.pop(terms['cost_id'])
    subtotal = charge + sum(Decimal(v) for v in amounts.values() if v is not None)
    delta = None if flat is None else f'{charge - Decimal(flat):.6f}'
    assert calendar['difference_usd'] == delta
    assert calendar['known_subtotal_usd'] == f'{subtotal:.6f}'
    assert calendar['declared_total_usd'] == (None if None in amounts.values() else f'{subtotal:.6f}')
    assert calendar['declared_total_difference_usd'] == (None if baseline['declared_total_usd'] is None else delta)


@pytest.mark.parametrize('name,code', EXITS.items())
def test_demos_reproduce_native_plan_and_monthly_cash_flows(demos, tmp_path, name, code):
    source, out = demos / name, tmp_path.resolve() / 'review'
    report = checked(source, out, code)
    for path in out.iterdir():
        assert path.read_bytes() == (source / 'review' / path.name).read_bytes()
    terms = read(source / 'terms.json')
    native = review_costs((source / 'plan.json').read_bytes(), (source / 'rates.json').read_bytes(),
                          plan_sha256=terms['plan_sha256'])
    baseline = next(row for row in native['scenarios'] if row['scenario_id'] == terms['scenario_id'])
    assert report['baseline'] == baseline and report['terms'] == terms
    assert report['native_report_sha256'] == sha256(rendered(native)).hexdigest()
    assert terms['rates_sha256'] == pin(source / 'rates.json')
    for calendar in ('minimum', 'maximum', 'selected'):
        if calendar == 'selected' and terms['monthly_cases'] is None:
            assert report[calendar] is None
        else:
            check_calendar(report[calendar], baseline, terms)
    if name in ('surge', 'even'):
        assert report['selected']['monthly_cases'] == terms['monthly_cases']
        assert report['selected']['difference_usd'] == ('400.000000' if name == 'surge' else '-600.000000')
    elif name == 'unknown-timing':
        assert report['selected'] is None and report['minimum']['charge_usd'] != report['maximum']['charge_usd']
    elif name == 'unknown-exit':
        assert report['alternative_unknown_cost_ids'] == ['exit']
        assert report['minimum']['difference_usd'] is not None
        assert report['minimum']['declared_total_difference_usd'] is None
    else:
        assert Decimal(terms['overage_usd']) == 0
        assert report['minimum']['charge_usd'] == report['maximum']['charge_usd']


def modified(demos, root, *, no_flat=False, zero=False, **changes):
    folder = root.resolve() / 'inputs'
    folder.mkdir()
    plan, rates, terms = (read(demos / 'surge' / f'{name}.json') for name in SOURCES)
    if no_flat:
        rates['rates'] = [row for row in rates['rates'] if row['cost_id'] != terms['cost_id']]
    if zero:
        scenario = next(row for row in plan['scenarios'] if row['scenario_id'] == terms['scenario_id'])
        scenario.update(cases=0, reviews=0)
        terms['monthly_cases'] = [0] * scenario['months']
    for name, data in [('plan', plan), ('rates', rates)]:
        path = folder / f'{name}.json'
        path.write_bytes(json.dumps(data).encode())
        terms[name + '_sha256'] = pin(path)
    terms.update(changes)
    (folder / 'terms.json').write_bytes(json.dumps(terms).encode())
    return folder


@pytest.mark.parametrize('zero', [False, True])
def test_missing_flat_rate_only_zeroes_a_zero_quantity(demos, tmp_path, zero):
    folder = modified(demos, tmp_path, no_flat=True, zero=zero, monthly_fee_usd='0.000001', overage_usd='0.000003')
    report = checked(folder, folder.parent / 'result')
    terms = read(folder / 'terms.json')
    check_calendar(report['selected'], report['baseline'], terms)
    assert report['alternative_unknown_cost_ids'] == []
    assert (report['thresholds'] is None) is (not zero)
    assert (report['selected']['difference_usd'] is None) is (not zero)
    if zero:
        assert report['selected']['charge_usd'] == f"{Decimal('0.000001') * report['baseline']['months']:.6f}"


def test_untrusted_terms_are_inert_even_under_valid_pins(demos, tmp_path):
    folder = modified(demos, tmp_path, source_ref='https://example.invalid/private-marker/<script>',
                      assumptions='<img src=x> & <script>alert(1)</script>')
    out = folder.parent / 'result'
    checked(folder, out, guard=True)
    html = (out / 'review.html').read_text(encoding='utf-8')
    assert '<script' not in html and '<img' not in html and 'href="https://example.invalid' not in html


@pytest.mark.parametrize('field,value', [
    ('plan_sha256', '0' * 64), ('rates_sha256', '0' * 64), ('scenario_id', 'not-planned'),
    ('cost_id', 'not-planned'), ('cost_id', 'exit'), ('rollover', True), ('rollover', 0), ('included_cases', True),
    ('included_cases', -1), ('monthly_cases', []), ('monthly_fee_usd', 0.1), ('overage_usd', '0.0000001'),
    ('overage_usd', '-1'), ('source_ref', ''), ('assumptions', ' '), ('currency', 'EUR'),
    ('basis', 'unverified-private-marker'), ('extra', 'private-marker'),
])
def test_repinning_invalid_terms_cannot_make_them_valid(demos, tmp_path, field, value):
    folder = modified(demos, tmp_path, **{field: value})
    out = folder.parent / 'rejected'
    cli(folder, 'create', *arguments(folder), '--out', out, expect=2)
    assert not out.exists()


def test_duplicate_terms_and_linked_sources_rejected_before_publication(demos, tmp_path):
    folder = modified(demos, tmp_path)
    out = folder.parent / 'rejected'
    path = folder / 'terms.json'
    raw = path.read_bytes()
    path.write_bytes(b'{"rollover": true,' + raw[1:])
    cli(folder, 'create', *arguments(folder), '--out', out, expect=2)
    assert not out.exists()
    path.write_bytes(raw)
    args = arguments(folder)
    link = folder / 'private-marker-link'
    try:
        link.symlink_to(path)
    except (OSError, NotImplementedError):
        pytest.skip('symlinks unavailable')
    args[2] = link
    cli(folder, 'create', *args, '--out', out, expect=2)
    assert not out.exists() and path.read_bytes() == raw


@pytest.mark.parametrize('source', SOURCES)
def test_each_pin_binds_the_exact_source_bytes(demos, tmp_path, source):
    folder = modified(demos, tmp_path)
    args = arguments(folder)
    path = folder / f'{source}.json'
    path.write_bytes(path.read_bytes() + b' ')
    out = folder.parent / 'rejected'
    cli(folder, 'create', *args, '--out', out, expect=2)
    assert not out.exists()


@pytest.mark.parametrize('member', ['report.json', 'review.html', 'extra.txt'])
def test_stale_or_extra_output_rejected_without_repair(demos, tmp_path, member):
    source = demos / 'surge'
    out = shutil.copytree(source / 'review', tmp_path.resolve() / 'review')
    changed = (demos / 'even' / 'review' / member).read_bytes() if member != 'extra.txt' else b'private-marker'
    (out / member).write_bytes(changed)
    cli(out.parent, 'verify', *arguments(source), '--report', out, expect=2)
    cli(out.parent, 'create', *arguments(source), '--out', out, expect=2)
    assert (out / member).read_bytes() == changed
