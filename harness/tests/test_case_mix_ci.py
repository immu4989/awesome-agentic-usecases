"""Real case-mix evidence through diagnostic CI and a moved, data-only Action workspace."""

import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from xml.etree import ElementTree as ET

import pytest

from aau_harness.agent_bom import digest, rendered
from aau_harness.case_mix_demo import create_demo
from aau_harness.catalog_cli import main


DRIVER = Path(__file__).resolve().parents[2] / '.github/actions/aau-diagnostic-review/run.py'
VARIANTS = [('reversal', 1, 1, 0), ('stable-mix', 0, 0, 0), ('missing-cell', 1, 1, 1),
            ('unclassified', 1, 0, 1), ('incomplete', 1, 0, 1), ('masked-regression', 1, 1, 0)]


@pytest.fixture(scope='module')
def sources(tmp_path_factory):
    root = tmp_path_factory.mktemp('case-mix-ci') / 'native'
    create_demo(root)
    return root


@pytest.fixture
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('diagnostic replay must not execute external operations')
    for owner, name in ((socket.socket, 'connect'), (socket, 'create_connection'),
                        (subprocess, 'Popen'), (subprocess, 'run')):
        monkeypatch.setattr(owner, name, forbidden)


def cli(args):
    try:
        return main(args)
    except SystemExit as exc:
        return exc.code


def pin(source):
    return digest((source / 'request.json').read_bytes())


def command(source, expected_pin=None):
    return ['review-ci', 'diagnostic', str(source), '--expect', 'case-mix',
            '--request-sha256', pin(source) if expected_pin is None else expected_pin]


def contents(directory):
    return {p.relative_to(directory).as_posix(): p.read_bytes() for p in directory.rglob('*') if p.is_file()}


def rehash(directory):
    manifest = json.loads((directory / 'manifest.json').read_bytes())
    manifest['files_sha256'] = {name: digest(raw) for name, raw in sorted(contents(directory).items())
                                if name != 'manifest.json'}
    (directory / 'manifest.json').write_bytes(rendered(manifest))


def check_bundle(output, source, code, failures, errors):
    assert set(contents(output)) == {'report.json', 'manifest.json', 'junit.xml', 'summary.md'}
    report = json.loads((output / 'report.json').read_bytes())
    assert report['profile'] == 'case-mix' and report['mode'] == 'diagnostic'
    assert report['exit_code'] == code and report['approval'] == 'not_assessed'
    assert report['controls'] == {'request_sha256': pin(source)}
    assert report['native_report_sha256'] == digest((source / 'report.json').read_bytes())
    assert report['source_files_sha256'] == {name: digest(raw) for name, raw in contents(source).items()}
    assert report['source_directories'] == ['baseline', 'candidate']
    counts = {'tests': 2, 'failures': failures, 'errors': errors, 'skipped': 0}
    assert report['counts'] == counts
    suite, = report['suites']
    assert suite['name'] == 'case-mix' and suite['counts'] == counts
    assert [(c['name'], c['outcome']) for c in suite['cases']] == [
        ('recorded-regression', 'failure' if failures else 'passed'),
        ('unavailable-evidence', 'error' if errors else 'passed')]
    xml = ET.fromstring((output / 'junit.xml').read_bytes())
    assert len(xml.findall('testsuite')) == 1
    for node in (xml, xml.find('testsuite')):
        assert all(node.attrib[key] == str(value) for key, value in counts.items())
        assert len(node.findall('.//testcase')) == 2
        assert len(node.findall('.//failure')) == failures
        assert len(node.findall('.//error')) == errors
    assert len({node.attrib['name'] for node in xml.findall('.//testcase')}) == 2
    assert not any(xml.findall('.//' + name) for name in ('skipped', 'system-out', 'system-err'))
    assert all('time' not in node.attrib and 'timestamp' not in node.attrib for node in xml.iter())
    native = json.loads((source / 'report.json').read_bytes())
    summary = report['summary']['case_mix']
    for key in ('raw', 'standardized', 'reversal', 'total_weight', 'incomplete_cases', 'coverage'):
        assert summary[key] == native[key]
    assert summary['cells']['total'] == 2
    assert summary['cells']['declining'] == native['declining_cells']
    for name in ('summary.md', 'junit.xml'):
        text = (output / name).read_text()
        assert str(source) not in text and 'self-service' not in text and 'assisted' not in text
    assert 'coordinates' not in json.dumps(summary)
    return report


@pytest.mark.parametrize('variant,code,failures,errors', VARIANTS)
def test_native_variants_keep_regressions_and_unknowns(sources, tmp_path, offline, variant, code, failures, errors):
    source, output = sources / variant, tmp_path / 'ci'
    assert cli(['case-mix', 'verify', str(source), '--request-sha256', pin(source)]) == code
    assert cli([*command(source), '--out', str(output)]) == code
    report = check_bundle(output, source, code, failures, errors)
    assert cli([*command(source), '--verify', str(output)]) == code
    assert cli([*command(source), '--out', str(output)]) == 2
    summary = report['summary']['case_mix']
    if errors:
        assert summary['decomposition']['status'] == 'withheld'
        assert summary['decomposition']['within_cell'] is None
        assert summary['standardized']['candidate']['value'] is None
        text = (output / 'summary.md').read_text().lower()
        assert 'unknown' in text and 'decomposition withheld' in text
        assert summary['total_weight'] == 2
    if variant == 'reversal':
        assert summary['raw']['baseline']['value'] == pytest.approx(49 / 110)
        assert summary['raw']['candidate']['value'] == pytest.approx(83 / 110)
        assert summary['standardized']['baseline']['value'] == pytest.approx(.65)
        assert summary['standardized']['candidate']['value'] == pytest.approx(.55)
        assert summary['cells'] == {'total': 2, 'declining': 2, 'unavailable': 0}
        for key, numerator, denominator in [('within_cell', -1, 10), ('composition', 9, 22), ('raw_change', 17, 55)]:
            assert summary['decomposition'][key] == {'numerator': numerator, 'denominator': denominator,
                                                    'value': numerator / denominator}
        text = (output / 'summary.md').read_text()
        assert all(value in text for value in ('49/110', '83/110', '65%', '55%', '-1/10', '9/22', '17/55'))
    if variant == 'masked-regression':
        assert summary['raw']['direction'] == summary['standardized']['direction'] == 'increase'
        assert summary['cells']['declining'] == 1 and failures == 1


@pytest.mark.parametrize('partial', [False, True])
def test_absolute_failures_are_not_regressions_and_exact_rates_do_not_erase_gaps(tmp_path, offline, partial):
    from test_case_mix import review

    before = [('self-service', 'failure'), ('assisted', 'failure')]
    after = before[:]
    if partial:
        before = [('self-service', 'success'), ('self-service', 'failure'), ('assisted', 'success')]
        after = [('self-service', 'success'), ('self-service', 'failed-missing'), ('assisted', 'success')]
    native, source, _ = review(tmp_path, before, after)
    output = tmp_path / 'ci'
    code = int(partial)
    assert native['exit_code'] == code
    assert cli([*command(source), '--out', str(output)]) == code
    summary = check_bundle(output, source, code, 0, code)['summary']['case_mix']
    assert summary['raw']['direction'] == summary['standardized']['direction'] == 'unchanged'
    assert summary['decomposition']['status'] == 'computed'
    assert summary['standardized']['candidate']['value'] == (.75 if partial else 0)
    assert summary['incomplete_cases']['candidate'] == code
    assert summary['cells']['unavailable'] == code
    if not partial:
        assert '0/2' in (output / 'summary.md').read_text()


@pytest.mark.parametrize('change', ['missing', 'wrong', 'uppercase', 'repeated', 'irrelevant', 'wrong-profile'])
def test_independent_exact_controls_reject_without_presentation(sources, tmp_path, offline, change):
    source, output = sources / 'stable-mix', tmp_path / 'ci'
    args = command(source)
    if change == 'missing':
        args = args[:-2]
    elif change in ('wrong', 'uppercase'):
        args[-1] = '0' * 64 if change == 'wrong' else args[-1].upper()
    elif change == 'repeated':
        args += ['--request-sha256', pin(source)]
    elif change == 'irrelevant':
        args += ['--plan-sha256', pin(source)]
    else:
        args[4] = 'outcome-revision'
    assert cli([*args, '--out', str(output)]) == 2
    assert not output.exists()


@pytest.mark.parametrize('target', ['source-report', 'nested-report', 'saved-report', 'saved-junit', 'extra-directory'])
def test_rehashing_does_not_replace_native_replay(sources, tmp_path, offline, target):
    source = shutil.copytree(sources / 'reversal', tmp_path / 'source')
    output = tmp_path / 'ci'
    assert cli([*command(source), '--out', str(output)]) == 1
    if target in ('source-report', 'nested-report'):
        folder = source if target == 'source-report' else source / 'candidate'
        member = folder / ('report.json' if target == 'source-report' else 'review.json')
        report = json.loads(member.read_bytes())
        report['exit_code'] = 0 if target == 'source-report' else 1
        member.write_bytes(rendered(report))
        rehash(folder)
        rehash(source)
        assert cli(['case-mix', 'verify', str(source), '--request-sha256', pin(source)]) == 2
    elif target == 'saved-report':
        report = json.loads((output / 'report.json').read_bytes())
        report['summary']['case_mix']['standardized']['candidate']['value'] = .95
        (output / 'report.json').write_bytes(rendered(report))
        rehash(output)
    elif target == 'saved-junit':
        (output / 'junit.xml').write_text('<testsuites tests="0" failures="0" errors="0" skipped="0"/>')
        rehash(output)
    else:
        (source / 'unrecorded-empty-directory').mkdir()
    assert cli([*command(source), '--verify', str(output)]) == 2


def action_environment(tmp_path, source):
    workspace = tmp_path / 'downstream data only'
    workspace.mkdir()
    shutil.copytree(source, workspace / 'packet')
    env = {key: value for key, value in os.environ.items()
           if not key.startswith('AAU_DIAG_') and key not in ('PYTHONPATH', 'PYTHONHOME')}
    env.update(GITHUB_WORKSPACE=str(workspace), GITHUB_ACTION_PATH=str(DRIVER.parent),
               GITHUB_OUTPUT=str(tmp_path / 'output'), GITHUB_STEP_SUMMARY=str(tmp_path / 'summary'),
               AAU_DIAG_PROFILE='case-mix', AAU_DIAG_PACKET='packet', AAU_DIAG_PRESENTATION='presentation',
               AAU_DIAG_REQUEST_SHA256=pin(source))
    return workspace, env


def action(env, code, failures=0, errors=0):
    for key in ('GITHUB_OUTPUT', 'GITHUB_STEP_SUMMARY'):
        Path(env[key]).write_bytes(b'')
    result = subprocess.run([sys.executable, '-I', '-B', str(DRIVER)], cwd=env['GITHUB_WORKSPACE'],
                            env=env, text=True, capture_output=True, timeout=45)
    assert result.returncode == code, result.stdout + result.stderr
    assert result.stderr == ''
    if code == 2:
        assert result.stdout == 'AAU diagnostic review rejected.\n'
        assert all(Path(env[key]).read_bytes() == b'' for key in ('GITHUB_OUTPUT', 'GITHUB_STEP_SUMMARY'))
    else:
        assert result.stdout == 'AAU diagnostic review replay verified; not approval.\n'
        values = dict(line.split('=', 1) for line in Path(env['GITHUB_OUTPUT']).read_text().splitlines())
        assert values == {'exit-code': str(code), 'checks': '2', 'failures': str(failures), 'errors': str(errors)}
        text = Path(env['GITHUB_STEP_SUMMARY']).read_text()
        assert 'Recorded diagnostics only; approval is not assessed.' in text
        assert 'case-mix' not in text and env['GITHUB_WORKSPACE'] not in text


@pytest.mark.parametrize('variant,code,failures,errors', VARIANTS)
def test_isolated_action_export_and_moved_workspace_replay(sources, tmp_path, variant, code, failures, errors):
    workspace, env = action_environment(tmp_path, sources / variant)
    assert {p.name for p in workspace.iterdir()} == {'packet'}
    original = contents(workspace / 'packet')
    action(env, code, failures, errors)
    check_bundle(workspace / 'presentation', workspace / 'packet', code, failures, errors)
    retained = contents(workspace / 'presentation')
    moved = tmp_path / 'independent receiver'
    workspace.rename(moved)
    env.update(GITHUB_WORKSPACE=str(moved), AAU_DIAG_MODE='verify')
    action(env, code, failures, errors)
    assert contents(moved / 'presentation') == retained and contents(moved / 'packet') == original
    env['AAU_DIAG_MODE'] = 'export'
    action(env, 2)  # No overwrite, even when the existing diagnostic is valid.


@pytest.mark.parametrize('change', ['wrong-pin', 'irrelevant-pin', 'native-tamper', 'saved-tamper', 'valid-substitution'])
def test_action_rejections_publish_no_verified_outputs(sources, tmp_path, change):
    workspace, env = action_environment(tmp_path, sources / 'stable-mix')
    if change == 'wrong-pin':
        env['AAU_DIAG_REQUEST_SHA256'] = '0' * 64
    elif change == 'irrelevant-pin':
        env['AAU_DIAG_PLAN_SHA256'] = pin(workspace / 'packet')
    elif change == 'native-tamper':
        report = json.loads((workspace / 'packet/report.json').read_bytes())
        report['raw']['candidate']['value'] = 1
        (workspace / 'packet/report.json').write_bytes(rendered(report))
        rehash(workspace / 'packet')
    elif change == 'valid-substitution':
        # A favorable native packet cannot satisfy another independently pinned request.
        env['AAU_DIAG_REQUEST_SHA256'] = pin(sources / 'reversal')
    else:
        action(env, 0)
        report = json.loads((workspace / 'presentation/report.json').read_bytes())
        report['summary']['case_mix']['raw']['candidate']['value'] = 1
        (workspace / 'presentation/report.json').write_bytes(rendered(report))
        rehash(workspace / 'presentation')
        env['AAU_DIAG_MODE'] = 'verify'
    action(env, 2)
    if change != 'saved-tamper':
        assert not (workspace / 'presentation').exists()
