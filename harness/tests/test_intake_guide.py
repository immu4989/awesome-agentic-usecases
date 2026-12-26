"""Guide contracts are checked without receiving or verifying any evidence pack."""

import json
from pathlib import Path
import re
import socket
import subprocess

import pytest

from aau_harness import inspect_pack
from aau_harness.catalog_cli import main


ROOT = Path(__file__).resolve().parents[2]
BUDGET = {'evaluation-review', 'csv-review', 'retry-review', 'otlp-review', 'service-review'}
PARSER = {'openacr-review', 'accessibility-claims'}
SOURCE = {'sarif-review': 'source.sarif', 'openvex-review': 'source.openvex.json',
          'sbom-review': 'source.cdx.json'}
PLAN = set(SOURCE) | PARSER | {'accessibility-review', 'scrt-review', 'scrt-retest', 'referral-review',
                            'burden-review', 'exit-rehearsal'}


@pytest.fixture(autouse=True)
def no_verification_or_execution(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('guide must not verify evidence or execute anything')
    for owner, name in ((inspect_pack, 'inspect_pack'), (subprocess, 'run'),
                        (subprocess, 'Popen'), (socket, 'create_connection')):
        monkeypatch.setattr(owner, name, forbidden)


def invoke(args, capsys):
    try:
        code = main(['intake-guide', *args])
    except SystemExit as exc:
        code = exc.code
    return code, capsys.readouterr()


def test_all_profiles_are_listed_without_verification(capsys):
    code, output = invoke(['--json'], capsys)
    report = json.loads(output.out)
    assert code == 0 and not output.err
    assert report['guide_version'] == 'aau-intake-guide/1.0'
    assert report['verification_status'] == 'not_performed'
    assert report['profile_count'] == len(report['profiles']) == len(inspect_pack.PROFILES)
    assert {row['profile'] for row in report['profiles']} == set(inspect_pack.PROFILES)


@pytest.mark.parametrize('profile', sorted(inspect_pack.PROFILES))
def test_selected_profile_has_exact_receiving_controls_and_complete_versions(profile, capsys):
    code, output = invoke([profile, '--json'], capsys)
    report = json.loads(output.out)
    assert code == 0 and report['profile_count'] == len(report['profiles']) == 1
    assert report['verification_status'] == 'not_performed'
    row = report['profiles'][0]
    base, versions, _, _, _, document = inspect_pack.PROFILES[profile]
    expected = ['aau', 'inspect-pack', 'PATH_TO_PACK', '--expect', profile]
    if profile in PLAN:
        expected += ['--plan-sha256', 'EXPECTED_PLAN_SHA256']
    if profile in SOURCE:
        expected += ['--source-sha256', 'EXPECTED_SOURCE_SHA256']
    assert row['profile'] == profile and row['verification_argv'] == expected
    assert row['pack_versions'] == [f'{base}/{version}' for version in versions]
    assert row['plan_required'] is (profile in PLAN)
    assert row['budget_supported'] is (profile in BUDGET)
    assert row['optional_parser_required'] is (profile in PARSER)
    assert row['parser_requirement'] == ('PyYAML==6.0.4' if profile in PARSER else None)
    assert row['source_member'] == SOURCE.get(profile) and row['read_after_verification'] == document
    code, output = invoke([profile], capsys)
    assert code == 0 and ' '.join(expected) in output.out


@pytest.mark.parametrize('profile', [None, *sorted(inspect_pack.PROFILES)])
def test_budget_is_only_available_for_an_explicit_policy_review(profile, capsys):
    code, output = invoke(([profile] if profile else []) + ['--require-budget', '--json'], capsys)
    assert code == (0 if profile in BUDGET else 2)
    if code == 0:
        row = json.loads(output.out)['profiles'][0]
        assert row['verification_argv'] == ['aau', 'inspect-pack', 'PATH_TO_PACK', '--expect',
                                            profile, '--require-budget']


@pytest.mark.parametrize('args', [['unknown-profile'], ['PATH_TO_PACK'], ['--out', 'report.json'],
                                 ['sarif-review', '--source-sha256', '0' * 64]])
def test_no_pack_paths_or_supplied_receiving_pins_are_accepted(args, capsys):
    assert invoke(args, capsys)[0] == 2


def test_text_listing_and_documented_profile_census_match_registry(capsys):
    code, output = invoke([], capsys)
    assert code == 0 and str(len(inspect_pack.PROFILES)) in output.out
    assert all(profile in output.out for profile in inspect_pack.PROFILES)
    harness = (ROOT / 'harness/README.md').read_text(encoding='utf-8')
    table = harness.split('| `--expect` profile |', 1)[1].split('\n\n', 1)[0]
    rows = re.findall(r'^\| `([^`]+)` \|', table, re.MULTILINE)
    assert len(rows) == len(set(rows)) and set(rows) == set(inspect_pack.PROFILES)
    for path in (ROOT / 'README.md', ROOT / 'harness/README.md'):
        claims = re.findall(r'(\d+) (?:supported )?recorded-evidence (?:pack )?families',
                            path.read_text(encoding='utf-8'))
        assert all(int(count) == len(inspect_pack.PROFILES) for count in claims)
    assert not re.search(r'\d+ (?:supported )?recorded-evidence (?:pack )?families',
                         (ROOT / 'START_HERE.md').read_text(encoding='utf-8'))
