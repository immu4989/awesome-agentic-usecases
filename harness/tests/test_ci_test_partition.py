"""Guard the repository's explicit shared-unit / per-lab CI partition."""

from pathlib import Path

import yaml


WORKFLOW = Path(__file__).resolve().parents[2] / ".github/workflows/ci.yml"


def _commands(job):
    return [
        line.strip()
        for step in job["steps"]
        for line in step.get("run", "").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


def test_catalog_and_shared_tests_run_independently_without_losing_coverage():
    jobs = yaml.safe_load(WORKFLOW.read_bytes())["jobs"]
    install = "python -m pip install -e harness[dev]"
    for key in ("catalog", "shared-harness"):
        job = jobs[key]
        assert not {"needs", "if", "continue-on-error", "strategy"}.intersection(job)
        assert install in _commands(job)

    shared = jobs["shared-harness"]
    assert all("if" not in step and "continue-on-error" not in step for step in shared["steps"])
    commands = _commands(shared)
    suite = "pytest harness/tests -q"
    assert suite in commands and commands.index(install) < commands.index(suite)
    assert "git diff --exit-code" in commands
    all_commands = [line for job in jobs.values() for line in _commands(job)]
    assert [line for line in all_commands if "pytest harness/tests" in line] == [suite]
    for script in ("test_published.py", "local.py"):
        probe = f"python -I -B -S .agents/skills/aau-verify/scripts/{script}"
        assert probe in commands and all_commands.count(probe) == 1


def test_original_required_status_needs_both_successes():
    jobs = yaml.safe_load(WORKFLOW.read_bytes())["jobs"]
    gate = jobs["catalog-gate"]
    assert [key for key, job in jobs.items() if job.get("name") == "Public catalog integrity"] == [
        "catalog-gate"
    ]
    assert set(gate["needs"]) == {"catalog", "shared-harness"}
    assert gate["if"] == "always()"
    assert "continue-on-error" not in gate
    step, = gate["steps"]
    assert not {"if", "uses", "continue-on-error", "shell"}.intersection(step)
    assert step["env"] == {
        "CATALOG_RESULT": "${{ needs.catalog.result }}",
        "HARNESS_RESULT": "${{ needs.shared-harness.result }}",
    }
    # Default Ubuntu shell is fail-fast; never execute workflow text inside pytest.
    assert _commands(gate) == [
        'test "$CATALOG_RESULT" = success',
        'test "$HARNESS_RESULT" = success',
    ]


def test_shared_suite_is_not_multiplied_by_the_lab_matrix():
    job = yaml.safe_load(WORKFLOW.read_bytes())["jobs"]["use-case"]
    assert job["strategy"]["matrix"]["include"]
    matrix = "\n".join(_commands(job))
    assert "harness/tests" not in matrix
    assert "pytest ${{ matrix.dir }}/tests -q" in _commands(job)
    assert "pip install -e harness[dev]" in matrix
    assert "pip install -e ${{ matrix.dir }}[dev]" in matrix
    assert 'PYTHONHASHSEED=0 ${{ matrix.cli }} generate' in matrix
    assert 'PYTHONHASHSEED=12345 ${{ matrix.cli }} generate' in matrix
    assert 'diff /tmp/scenarios_a.jsonl "$committed"' in matrix
    assert "${{ matrix.cli }} eval --backend mock --repeats 3" in matrix
