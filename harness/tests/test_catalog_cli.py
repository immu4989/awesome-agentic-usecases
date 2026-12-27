import json
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys

import pytest

from aau_harness.catalog_cli import (
    doctor,
    filter_cases,
    find_root,
    install_command,
    load_catalog,
    local_install_paths,
    main,
    render_show,
    render_start,
    resolve_case,
)

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def cases():
    return load_catalog(ROOT)


def test_finds_repository_root():
    assert find_root(ROOT / "customer-support" / "refund-guarded") == ROOT


def test_catalog_can_be_searched_by_user_intent(cases):
    security = filter_cases(cases, query="security")
    assert len(security) >= 4
    assert all("security" in json.dumps(item).lower() for item in security)

    acting_guards = filter_cases(cases, query="act guardrails")
    assert {item["cli"] for item in acting_guards} == {
        "refund-guarded",
        "incident-remediation-agent",
    }


def test_resolves_friendly_names(cases):
    assert resolve_case(cases, "exception triage")["cli"] == "exception-triage-agent"
    assert resolve_case(cases, "refund-memory")["title"] == "Refund Memory"
    with pytest.raises(SystemExit, match="No use case"):
        resolve_case(cases, "space gardening")


def test_install_command_includes_local_dependencies(cases):
    item = resolve_case(cases, "refund-injected")
    command = install_command(ROOT, item)
    assert command.startswith("python -m pip install -e harness")
    assert command.index("refund-resolution-agent") < command.index("refund-guarded")
    assert command.index("refund-guarded") < command.index("refund-injected")


def test_doctor_accepts_the_committed_catalog(cases):
    assert doctor(ROOT, cases) == []


def test_cli_start_prints_a_copyable_no_key_path(capsys):
    assert main(["--root", str(ROOT), "start", "exception-triage", "--shell", "posix"]) == 0
    output = capsys.readouterr().out
    assert "python -m pip install -e harness" in output
    assert "exception-triage-agent eval --backend mock" in output


def recipe_lines(text):
    lines = [line.strip() for line in text.splitlines() if line.startswith('  ')]
    assert len(lines) == 3
    return lines


def assert_posix_recipe(text, root, item):
    location, install, evaluate = [shlex.split(line) for line in recipe_lines(text)]
    assert location == ['cd', '--', str(root.resolve())]
    working = Path(location[2])
    assert install[:4] == ['python', '-m', 'pip', 'install']
    assert len(install[4:]) % 2 == 0 and install[4::2] == ['-e'] * len(install[5::2])
    resolved = [(working / name).resolve() for name in install[5::2]]
    assert resolved == [(root / 'harness').resolve(), *[p.resolve() for p in local_install_paths(root, item)]]
    assert all((directory / 'pyproject.toml').is_file() for directory in resolved)
    assert evaluate == [item['cli'], 'eval', '--backend', 'mock']
    for prefix, filename in [('README:', 'README.md'), ('Failures:', 'FAILURE_MODES.md')]:
        printed = next(line[len(prefix):].strip() for line in text.splitlines() if line.startswith(prefix))
        assert Path(printed) == root.resolve() / item['path'] / filename
        assert Path(printed).is_file()


def test_every_catalog_recipe_resolves_all_real_local_targets_from_any_cwd(cases, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert len(cases) >= 71
    for item in cases:
        assert_posix_recipe(render_start(ROOT, item, shell='posix'), ROOT, item)


@pytest.mark.parametrize('subdirectory', ['harness', 'customer-support/refund-guarded'])
def test_cli_start_from_a_checkout_subdirectory_has_an_explicit_working_directory(cases, monkeypatch, capsys, subdirectory):
    monkeypatch.chdir(ROOT / subdirectory)
    assert main(['start', 'refund-injected', '--shell', 'posix']) == 0
    assert_posix_recipe(capsys.readouterr().out, ROOT, resolve_case(cases, 'refund-injected'))


def test_explicit_root_from_outside_checkout_resolves_paths(cases, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(['--root', str(ROOT), 'start', 'exception-triage', '--shell', 'posix']) == 0
    assert_posix_recipe(capsys.readouterr().out, ROOT, resolve_case(cases, 'exception-triage'))


def test_default_recipe_names_the_checkout_before_relative_install_paths(cases, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, 'platform', 'linux')
    assert main(['--root', str(ROOT), 'start', 'exception-triage']) == 0
    assert_posix_recipe(capsys.readouterr().out, ROOT, resolve_case(cases, 'exception-triage'))


def sample_checkout(tmp_path, name):
    root = tmp_path / name
    root.mkdir()
    paths = [('harness', 'aau-harness', []), ('category/base', 'local-base', []),
             ("category/case space ' $var ; & [literal] #", 'local-case', ['local-base'])]
    for relative, project, dependencies in paths:
        directory = root / relative
        directory.mkdir(parents=True)
        (directory / 'pyproject.toml').write_text(
            '[project]\nname = ' + json.dumps(project) + '\nversion = "1.0"\ndependencies = '
            + json.dumps(dependencies) + '\n', encoding='utf-8')
        for filename in ('README.md', 'FAILURE_MODES.md'):
            (directory / filename).write_text('# Synthetic path fixture\n', encoding='utf-8')
    item = {'title': 'Synthetic path fixture', 'path': paths[-1][0], 'industry': 'Test', 'kind': 'baseline',
            'question': 'Can this printed recipe resolve exact local paths?', 'capabilities': ['test'],
            'cli': 'fixture-case', 'icon': 'X'}
    (root / 'docs').mkdir()
    (root / 'docs/use-cases.json').write_text(json.dumps([item]), encoding='utf-8')
    return root, item


@pytest.mark.parametrize('name', ["checkout with spaces", "checkout ' $value ; & [literal] # `printf wrong`"])
def test_literal_shell_characters_round_trip_without_installing(tmp_path, monkeypatch, capsys, name):
    root, item = sample_checkout(tmp_path, name)
    monkeypatch.chdir(tmp_path)
    assert main(['--root', str(root), 'start', item['cli'], '--shell', 'posix']) == 0
    assert_posix_recipe(capsys.readouterr().out, root, item)


@pytest.mark.skipif(sys.platform == 'win32' or not shutil.which('sh'), reason='POSIX filesystem and shell required')
def test_actual_posix_directory_step_does_not_expand_quotes_or_substitutions(tmp_path):
    root, item = sample_checkout(tmp_path, 'both " and \' $(printf wrong) ; & | > `printf wrong` [literal] * ? #')
    text = render_start(root, item, shell='posix')
    assert_posix_recipe(text, root, item)
    location = recipe_lines(text)[0]
    observed = subprocess.run(['sh', '-c', location + '\npwd -P'], cwd=tmp_path, check=True,
                              capture_output=True, text=True, timeout=10)
    assert Path(observed.stdout.strip()).resolve() == root.resolve()
    assert observed.stderr == ''


def powershell_arguments(command):
    assert command.startswith('& ')
    words = re.findall(r"'((?:[^']|'')*)'", command[2:])
    assert command[2:] == ' '.join("'" + word + "'" for word in words)
    return [word.replace("''", "'") for word in words]


def test_powershell_uses_literal_location_and_native_argument_quoting(tmp_path):
    root, item = sample_checkout(tmp_path, "checkout ' $value ; & [literal] # `printf wrong`")
    text = render_start(root, item, shell='powershell')
    location, install, evaluate = recipe_lines(text)
    assert 'PowerShell (not cmd.exe)' in text
    assert 'Activate your intended Python environment first' in text
    assert location == "Set-Location -LiteralPath '" + str(root.resolve()).replace("'", "''") + "'"
    args = powershell_arguments(install)
    assert args[:4] == ['python', '-m', 'pip', 'install']
    assert [(root / value).resolve() for value in args[5::2]] == [
        root / 'harness', root / 'category/base', root / item['path']]
    assert powershell_arguments(evaluate) == ['fixture-case', 'eval', '--backend', 'mock']


@pytest.mark.skipif(not (shutil.which('pwsh') or shutil.which('powershell')), reason='PowerShell not installed')
def test_actual_powershell_directory_step_keeps_metacharacters_literal(tmp_path):
    root, item = sample_checkout(tmp_path, "checkout ' $value ; & [literal] # `echo wrong`")
    location = recipe_lines(render_start(root, item, shell='powershell'))[0]
    executable = shutil.which('pwsh') or shutil.which('powershell')
    result = subprocess.run([executable, '-NoLogo', '-NoProfile', '-NonInteractive', '-Command',
                             location + '; (Get-Location).ProviderPath'], cwd=tmp_path,
                            check=True, capture_output=True, text=True, timeout=15)
    assert Path(result.stdout.strip().lstrip('\ufeff')).resolve() == root.resolve()
    assert result.stderr == ''


@pytest.mark.parametrize('platform,shell_name', [('win32', 'PowerShell (not cmd.exe)'), ('linux', 'POSIX shell'), ('darwin', 'POSIX shell')])
def test_default_shell_is_explicit_and_can_be_overridden(cases, monkeypatch, platform, shell_name):
    monkeypatch.setattr(sys, 'platform', platform)
    item = resolve_case(cases, 'exception-triage')
    assert shell_name in render_start(ROOT, item)
    assert 'POSIX shell' in render_start(ROOT, item, shell='posix')
    assert 'PowerShell (not cmd.exe)' in render_start(ROOT, item, shell='powershell')


def test_show_paths_are_usable_without_changing_directory(cases, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    item = resolve_case(cases, 'exception-triage')
    text = render_show(ROOT, item)
    assert str(ROOT / item['path'] / 'README.md') in text
    assert str(ROOT / item['path'] / 'FAILURE_MODES.md') in text


def test_cli_forwards_release_verification(capsys):
    pack = ROOT / "agent-release-gate" / "examples" / "reference-pack"
    assert main(["release", "verify", str(pack)]) == 0
    assert "release pack verified with status release_ready" in capsys.readouterr().out
