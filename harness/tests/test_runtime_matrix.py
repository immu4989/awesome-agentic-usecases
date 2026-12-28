"""Prevent runtime-compatibility CI from silently becoming an import-only or optional check."""

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]


def job():
    return yaml.safe_load((ROOT / '.github/workflows/ci.yml').read_text())['jobs']['installed-runtime']


def test_maintained_runtime_and_platform_census_is_explicit():
    value = job()
    cells = value['strategy']['matrix']['include']
    assert {(r['os'], r['python']) for r in cells} == {
        ('ubuntu-24.04', '3.11'), ('ubuntu-24.04', '3.13'), ('ubuntu-24.04', '3.14'),
        ('ubuntu-24.04', '3.15'), ('windows-2025', '3.12'), ('macos-15', '3.12')}
    assert len(cells) == 6
    assert value['strategy']['fail-fast'] is False
    assert value['strategy']['max-parallel'] == 2
    assert value['timeout-minutes'] == 20
    assert 'continue-on-error' not in value
    assert all('continue-on-error' not in s and 'if' not in s for s in value['steps'])


def test_audit_precedes_actual_fresh_installed_workflows():
    steps = job()['steps']
    commands = [s.get('run', '') for s in steps]
    audit = next(i for i, cmd in enumerate(commands) if 'audit_package_contents.py' in cmd)
    core = next(i for i, cmd in enumerate(commands) if 'smoke_installed_wheel.py' in cmd)
    kit = next(i for i, cmd in enumerate(commands) if 'smoke_offline_kit.py' in cmd)
    prepare = next(i for i, cmd in enumerate(commands) if 'pip download' in cmd)
    optional = next(i for i, cmd in enumerate(commands) if 'smoke_openacr_wheel.py' in cmd)
    assert audit < core < kit < prepare < optional
    build_zip = commands.index('python -I -B docs/build_evaluator_workbook.py')
    receive = commands.index('python -I -B -S harness/tools/receive_workbook.py '
                             'docs/evaluator-workbook/evaluator-start.zip --out received-workbook --json')
    assert audit < build_zip < receive < core
    assert 'python harness/tools/smoke_journal_wheel.py harness/platform-dist/aau_harness-*.whl' in commands[core]
    assert '--workbook-archive docs/evaluator-workbook/evaluator-start.zip' in commands[core]
    reference = commands[core].split('--workbook-sha256 ', 1)[1].strip()
    assert len(reference) == 64 and set(reference) <= set('0123456789abcdef')
    # build 1.3.0's argparse color workaround fails on Python 3.15 before building.
    assert 'build==1.6.1' in commands[audit]
    assert '--require-hashes' in commands[prepare] and '--only-binary=:all:' in commands[prepare]
    assert 'harness/compatibility/openacr/requirements.txt' in commands[prepare]
    assert any('platform.machine()' in cmd and 'sys.version' in cmd for cmd in commands)
    assert all('|| true' not in cmd for cmd in commands)
    assert 'secrets' not in '\n'.join(commands)


def test_new_matrix_reuses_reviewed_actions_without_credentials_persistence():
    steps = job()['steps']
    actions = [s for s in steps if 'uses' in s]
    assert [s['uses'] for s in actions] == [
        'actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1',
        'actions/setup-python@ece7cb06caefa5fff74198d8649806c4678c61a1']
    assert actions[0]['with']['persist-credentials'] is False
    assert actions[1]['with']['python-version'] == '${{ matrix.python }}'
