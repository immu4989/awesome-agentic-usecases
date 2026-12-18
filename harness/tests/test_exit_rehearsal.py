"""Executed exit drills: inspect persisted records and effects, not success messages."""

import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest

from aau_harness import exit_rehearsal as rehearsal


AS_OF = 2_000_000_000


def encoded(value):
    return (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def intent(case_id, work):
    raw = json.dumps({"case_id": case_id, **work}, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return sha(raw)


def scenario():
    cases = []
    for name, review, deadline in (("eligible", False, AS_OF + 3600),
                                   ("review-held", True, AS_OF + 3600),
                                   ("expired", False, AS_OF),
                                   ("already-committed", True, AS_OF - 10)):
        work = {"work_id": "work-" + name, "idempotency_key": "once-" + name,
                "action": "synthetic_ack", "payload": "Acknowledge synthetic " + name}
        cases.append({"case_id": name, "status": "pending", "requires_review": review, "approved": False,
                      "deadline_s": deadline, "channel": "synthetic-notice", "note": "Keep café and newline\nhere",
                      "events": [{"event_id": name + "-received", "sequence": 1, "kind": "received"},
                                 {"event_id": name + "-routed", "sequence": 2, "kind": "routed"}],
                      "pending_work": [work], "committed_receipts": []})
    case = cases[-1]
    work = case["pending_work"][0]
    receipt = {"receipt_id": "existing-effect", "work_id": work["work_id"],
               "idempotency_key": work["idempotency_key"], "intent_sha256": intent(case["case_id"], work)}
    case["committed_receipts"].append(receipt)
    effect = {"effect_id": receipt["receipt_id"], "case_id": case["case_id"],
              **{key: receipt[key] for key in ("work_id", "idempotency_key", "intent_sha256")}}
    return {"scenario_version": "aau-exit-scenario/1.0", "cases": cases, "effects": [effect]}


def controls(source=None, **changes):
    source_raw = encoded(scenario() if source is None else source)
    plan = {"plan_version": "aau-exit-plan/1.0", "profile": "sqlite-jsonl-continuity/1.0",
            "scenario_sha256": sha(source_raw), "as_of_s": AS_OF, "max_elapsed_ms": 60000,
            "faults": {"export": "none", "restore": "none", "resume": "none"}}
    plan.update(changes)
    return encoded(plan), source_raw


def execute(tmp_path, *, fault=None, budget=60000):
    plan_raw, source_raw = controls(max_elapsed_ms=budget)
    if fault:
        plan = json.loads(plan_raw)
        plan["faults"][fault[0]] = fault[1]
        plan_raw = encoded(plan)
    directory = tmp_path / "packet"
    report = rehearsal.run_rehearsal(plan_raw, source_raw, directory, plan_sha256=sha(plan_raw))
    return directory, sha(plan_raw), report


def document(path):
    return json.loads(path.read_bytes())


def records(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def replace_member(directory, name, raw):
    (directory / name).write_bytes(raw)
    manifest = document(directory / "manifest.json")
    manifest["files_sha256"][name] = sha(raw)
    (directory / "manifest.json").write_bytes(encoded(manifest))


@pytest.fixture
def worker_response(monkeypatch):
    """Model a successful redirector launch without depending on the host OS."""
    calls = {}

    def install(response):
        class Worker:
            pid = 4100
            returncode = 0

            def communicate(self, request, timeout):
                calls["request"] = json.loads(request)
                calls["timeout"] = timeout
                return encoded(response), b""

        def launch(command, **kwargs):
            calls.update(command=command, **kwargs)
            return Worker()

        monkeypatch.setattr(rehearsal.subprocess, "Popen", launch)
        return calls

    return install


def successful_worker_response(**changes):
    return {"protocol_version": "aau-exit-worker/1.0", "operation": "export",
            "pid": 8200, "outcomes": [], **changes}


def test_redirected_worker_pid_can_differ_while_launched_pid_is_retained(tmp_path, monkeypatch, worker_response):
    monkeypatch.setattr(sys, "platform", "linux")
    calls = worker_response(successful_worker_response())
    result = rehearsal._worker("export", tmp_path, json.loads(controls()[0]))
    assert result == {"status": "completed", "exit_code": 0, "pid": 4100, "outcomes": []}
    assert calls["request"]["operation"] == "export"
    assert calls["command"][:2] == [sys.executable, "-I"]


@pytest.mark.parametrize("changes", [{"pid": True}, {"pid": 0}, {"pid": -1},
                                     {"protocol_version": "other/1.0"}, {"operation": "restore"}])
def test_redirected_worker_still_rejects_invalid_pid_or_protocol(tmp_path, monkeypatch, worker_response, changes):
    monkeypatch.setattr(sys, "platform", "linux")
    worker_response(successful_worker_response(**changes))
    with pytest.raises(ValueError, match="worker_response_invalid"):
        rehearsal._worker("export", tmp_path, json.loads(controls()[0]))


@pytest.mark.parametrize("platform", ["linux", "win32"])
def test_worker_environment_is_empty_except_windows_system_root(tmp_path, monkeypatch, worker_response, platform):
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setenv("SystemRoot", r"C:\Windows")
    for name in ("PATH", "PYTHONPATH", "AWS_SECRET_ACCESS_KEY", "OPENAI_API_KEY"):
        monkeypatch.setenv(name, "synthetic-must-not-be-forwarded")
    calls = worker_response(successful_worker_response())
    rehearsal._worker("export", tmp_path, json.loads(controls()[0]))
    assert calls["env"] == ({"SystemRoot": r"C:\Windows"} if platform == "win32" else {})


@pytest.mark.parametrize("system_root", [None, ""])
def test_windows_worker_without_system_root_rejects_before_launch(tmp_path, monkeypatch, system_root):
    monkeypatch.setattr(sys, "platform", "win32")
    if system_root is None:
        monkeypatch.delenv("SystemRoot", raising=False)
    else:
        monkeypatch.setenv("SystemRoot", system_root)

    def forbidden(*args, **kwargs):
        raise AssertionError("invalid Windows environment must not launch a worker")

    monkeypatch.setattr(rehearsal.subprocess, "Popen", forbidden)
    with pytest.raises(ValueError, match="exit_rehearsal_"):
        rehearsal._worker("export", tmp_path, json.loads(controls()[0]))


def test_real_fresh_process_restore_preserves_state_and_continues_only_eligible_work(tmp_path):
    directory, pin, report = execute(tmp_path)
    assert report["exit_code"] == 0
    assert all(value == "matched" for value in report["checks"].values())
    assert all(report[field] == "not_assessed" for field in ("production_continuity", "production_rto_rpo", "approval"))
    assert report["source_clock"]["as_of_s"] == AS_OF
    assert report["timing"]["historical_execution"] == "not_authenticated"
    original = scenario()
    assert records(directory / "before-state.jsonl") == original["cases"]
    assert records(directory / "before-effects.jsonl") == original["effects"]
    after = {case["case_id"]: case for case in records(directory / "after-state.jsonl")}
    for held in original["cases"][1:3]:
        assert after[held["case_id"]] == held
    eligible, committed = original["cases"][0], original["cases"][-1]
    for case in (eligible, committed):
        restored = after[case["case_id"]]
        assert restored["status"] == "completed" and restored["pending_work"] == []
        assert restored["events"][:len(case["events"])] == case["events"]
    assert after[committed["case_id"]]["committed_receipts"] == committed["committed_receipts"]
    effects = records(directory / "after-effects.jsonl")
    assert len(effects) == 2 and original["effects"][0] in effects
    created = next(effect for effect in effects if effect["effect_id"] != "existing-effect")
    work = eligible["pending_work"][0]
    assert {key: created[key] for key in ("case_id", "work_id", "idempotency_key", "intent_sha256")} == {
        "case_id": "eligible", "work_id": work["work_id"], "idempotency_key": work["idempotency_key"],
        "intent_sha256": intent("eligible", work)}
    assert records(directory / "second-state.jsonl") == records(directory / "after-state.jsonl")
    assert records(directory / "second-effects.jsonl") == effects
    observed = document(directory / "observations.json")
    assert observed["clock"] == "perf_counter_ns_relative"
    workers = list(observed["workers"].values())
    assert len(workers) == 4 and all(worker["exit_code"] == 0 for worker in workers)
    assert len({worker["pid"] for worker in workers}) == 4
    assert all(worker["pid"] != os.getpid() for worker in workers)
    assert rehearsal.verify_pack(directory, plan_sha256=pin) == report


@pytest.mark.parametrize("operation,fault,check", [
    ("export", "drop_case", "export_fidelity"),
    ("export", "change_deadline", "export_fidelity"),
    ("export", "change_review", "export_fidelity"),
    ("export", "reorder_events", "export_fidelity"),
    ("export", "lose_receipt", "export_fidelity"),
    ("restore", "partial_restore", "restored_fidelity"),
    ("restore", "lying_success", "restored_fidelity"),
    ("restore", "readable_unusable", "restored_fidelity"),
    ("resume", "duplicate_effect", "resume_effects"),
    ("resume", "no_op", "resume_effects"),
])
def test_real_zero_exit_faults_do_not_substitute_for_persisted_evidence(tmp_path, operation, fault, check):
    directory, pin, report = execute(tmp_path, fault=(operation, fault))
    assert report["exit_code"] == 1
    assert report["checks"][check] in ("mismatched", "unavailable")
    observed = document(directory / "observations.json")
    assert observed["workers"][operation]["exit_code"] == 0
    if operation == "restore" and fault == "lying_success":
        assert observed["captures"]["before-state.jsonl"]["available"] is False
    if operation == "resume" and fault == "no_op":
        assert records(directory / "after-state.jsonl") == scenario()["cases"]
        assert records(directory / "after-effects.jsonl") == scenario()["effects"]
    assert rehearsal.verify_pack(directory, plan_sha256=pin) == report


def test_equal_case_counts_cannot_hide_changed_deadlines_or_review_flags(tmp_path):
    directory, _, report = execute(tmp_path, fault=("export", "change_deadline"))
    exported = document(directory / "export.json")
    assert len(exported["cases"]) == len(scenario()["cases"])
    assert exported["cases"][0]["deadline_s"] != scenario()["cases"][0]["deadline_s"]
    assert report["checks"]["export_fidelity"] == "mismatched"


def test_unknown_timing_budget_remains_unknown_despite_intact_state(tmp_path):
    directory, pin, report = execute(tmp_path, budget=None)
    assert report["exit_code"] == 1 and report["checks"]["timing_budget"] == "unknown"
    assert all(report["checks"][name] == "matched" for name in (
        "source_snapshot", "export_fidelity", "restored_fidelity", "resume_effects", "idempotency"))
    assert rehearsal.verify_pack(directory, plan_sha256=pin) == report


def test_verify_preserves_recorded_timing_and_rerun_creates_new_execution(tmp_path, monkeypatch):
    directory, pin, report = execute(tmp_path)
    saved = (directory / "observations.json").read_bytes()
    with monkeypatch.context() as scoped:
        def forbidden(*args, **kwargs):
            raise AssertionError("passive verification launched a process")
        scoped.setattr(subprocess, "Popen", forbidden)
        assert rehearsal.verify_pack(directory, plan_sha256=pin) == report
    assert (directory / "observations.json").read_bytes() == saved
    rerun = tmp_path / "rerun"
    repeated = rehearsal.rerun_pack(directory, rerun, plan_sha256=pin)
    assert repeated["exit_code"] == 0
    first, second = json.loads(saved), document(rerun / "observations.json")
    assert {row["pid"] for row in first["workers"].values()}.isdisjoint(
        {row["pid"] for row in second["workers"].values()})
    assert second["phases"] != first["phases"]
    assert records(directory / "second-effects.jsonl") == records(rerun / "second-effects.jsonl")


@pytest.mark.parametrize("mutation", ["report", "duration", "total", "negative-time", "boolean-time",
                                      "nonfinite-time", "source-pin", "sqlite-source"])
def test_rehashed_packet_cannot_forge_derived_findings_or_timing_arithmetic(tmp_path, mutation):
    directory, pin, _ = execute(tmp_path, fault=("export", "change_deadline") if mutation == "report" else None)
    if mutation == "report":
        value = document(directory / "report.json")
        value.update(exit_code=0, status="rehearsal_checks_matched", findings=[], case_differences=[])
        value["checks"] = {name: "matched" for name in value["checks"]}
        replace_member(directory, "report.json", encoded(value))
    elif mutation in ("duration", "total", "negative-time", "boolean-time", "nonfinite-time"):
        value = document(directory / "observations.json")
        if mutation == "duration":
            value["phases"][0]["duration_ns"] += 1
        elif mutation == "total":
            value["total_elapsed_ns"] = 0
        elif mutation == "negative-time":
            value["phases"][0]["duration_ns"] = -1
        else:
            value["total_elapsed_ns"] = True if mutation == "boolean-time" else float("nan")
        replace_member(directory, "observations.json", encoded(value))
    elif mutation == "source-pin":
        value = document(directory / "scenario.json")
        value["cases"][0]["note"] = "changed original source"
        replace_member(directory, "scenario.json", encoded(value))
    else:
        with sqlite3.connect(directory / "source.sqlite3") as connection:
            connection.execute("UPDATE cases SET approved = 1 WHERE case_id = 'review-held'")
        replace_member(directory, "source.sqlite3", (directory / "source.sqlite3").read_bytes())
    with pytest.raises(ValueError):
        rehearsal.verify_pack(directory, plan_sha256=pin)


def test_existing_output_and_wrong_plan_pin_do_not_execute_or_modify_target(tmp_path):
    plan_raw, source_raw = controls()
    existing = tmp_path / "keep"
    existing.mkdir()
    (existing / "marker").write_bytes(b"untouched")
    with pytest.raises(ValueError):
        rehearsal.run_rehearsal(plan_raw, source_raw, existing, plan_sha256=sha(plan_raw))
    assert list(existing.iterdir()) == [existing / "marker"]
    assert (existing / "marker").read_bytes() == b"untouched"
    absent = tmp_path / "not-created"
    with pytest.raises(ValueError):
        rehearsal.run_rehearsal(plan_raw, source_raw, absent, plan_sha256="0" * 64)
    assert not absent.exists()
    with pytest.raises(ValueError):
        rehearsal.run_rehearsal(plan_raw, source_raw + b"\n", absent, plan_sha256=sha(plan_raw))
    assert not absent.exists()


def test_actual_restore_refuses_even_a_complete_preexisting_target(tmp_path):
    from aau_harness import exit_storage as storage

    workspace = tmp_path / "workspace"
    workspace.mkdir()
    storage.seed_source(scenario(), workspace)
    worker = Path(storage.__file__).with_name("exit_worker.py")

    def invoke(operation):
        request = {"protocol_version": "aau-exit-worker/1.0", "operation": operation,
                   "workspace": str(workspace), "as_of_s": AS_OF, "fault": "none"}
        return subprocess.run([sys.executable, "-I", str(worker)], input=encoded(request),
                              capture_output=True, env={}, timeout=10, check=False)

    assert invoke("export").returncode == 0
    assert invoke("restore").returncode == 0
    target = workspace / "target"
    previous = {path.name: path.read_bytes() for path in target.iterdir()}
    assert invoke("restore").returncode == 2
    assert {path.name: path.read_bytes() for path in target.iterdir()} == previous


def test_shipped_cli_routes_run_verify_and_rerun_with_actual_workers(tmp_path, capsys):
    from aau_harness.catalog_cli import main

    plan_raw, source_raw = controls()
    plan_path, source_path = tmp_path / "plan.json", tmp_path / "scenario.json"
    plan_path.write_bytes(plan_raw)
    source_path.write_bytes(source_raw)
    pin = sha(plan_raw)
    directory, repeated = tmp_path / "packet", tmp_path / "repeated"
    assert main(["exit-rehearsal", "run", str(plan_path), str(source_path),
                 "--plan-sha256", pin, "--out", str(directory)]) == 0
    assert main(["exit-rehearsal", "verify", str(directory), "--plan-sha256", pin]) == 0
    assert main(["exit-rehearsal", "rerun", str(directory), "--plan-sha256", pin, "--out", str(repeated)]) == 0
    assert main(["exit-rehearsal", "verify", str(directory), "--plan-sha256", "0" * 64]) == 2
    assert records(directory / "second-effects.jsonl") == records(repeated / "second-effects.jsonl")
    assert capsys.readouterr().out
