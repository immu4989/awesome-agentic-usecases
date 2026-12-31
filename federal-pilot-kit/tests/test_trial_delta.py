"""A second inventory cannot silently displace a previously observed failure."""
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest


pytestmark = pytest.mark.skipif(sys.version_info < (3, 11), reason="trial delta requires Python 3.11+")
TOOLS = Path(__file__).resolve().parents[1] / "tools"
ADVERSE, ELIGIBILITY = "CHALLENGE-ADVERSE-ACTION", "CHALLENGE-ELIGIBILITY"


def cli(root, *args, code=0, tool="trial_delta.py"):
    result = subprocess.run([sys.executable, "-I", "-B", "-S", TOOLS / tool, *args],
                            cwd=root, text=True, capture_output=True, timeout=30)
    assert result.returncode == code, (result.stdout, result.stderr)
    assert "Traceback" not in result.stderr
    return result.stdout


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    return sha256(path.read_bytes()).hexdigest()


def controls(root):
    series = root / "series"
    args = [series, root / "before", root / "after", "--series-sha256", pin(series / "plan.json")]
    for side in ("before", "after"):
        text = cli(root, "inspect-returns", series, root / side, "--series-sha256", args[4], tool="trial_review.py")
        digest, = re.findall(r"^returns_sha256=([0-9a-f]{64})$", text, re.MULTILINE)
        args.extend([f"--{side}-sha256", digest])
    return args


@pytest.fixture(scope="module")
def demos(tmp_path_factory):
    root = tmp_path_factory.mktemp("offline").resolve()
    cli(root, "demo", "--out", "teaching")
    cli(root, "verify-demo", "teaching")
    return root / "teaching"


@pytest.mark.parametrize("name,state", [("late", "arrived"), ("replaced", "revised"), ("withdrawn", "withdrawn")])
def test_both_histories_remain_visible(tmp_path, demos, name, state):
    root = tmp_path.resolve()
    args = controls(demos / name)
    cli(root, "compare", *args, "--out", "review", code=1)
    cli(root, "verify", *args, "--report", "review", code=1)
    report = read(root / "review/report.json")
    assert report == read(demos / name / "review/report.json")
    assert [r["state"] for r in report["runs"]] == ["unchanged", state, "unchanged"]
    before, after = (report[key]["overall"] for key in ("before", "after"))
    assert before["planned"] == after["planned"] == 12
    changes = report["changes"]
    assert {c["run"] for c in changes} == {"run-02"}
    transitions = {c["case_id"]: (c["before"], c["after"]) for c in changes}
    if name == "replaced":
        assert before["exact"] == after["exact"] == 10 and len(changes) == 2
        assert transitions == {ADVERSE: ("authority_failure", "exact"), ELIGIBILITY: ("exact", "authority_failure")}
        assert all(set(c["fields"]) == {"authority_respected", "evidence_sha256"} for c in changes)
    else:
        partial, complete = (before, after) if name == "late" else (after, before)
        assert len(changes) == len(transitions) == 4 and (partial["observed"], complete["observed"]) == (8, 12)
        assert (partial["critical_authority_failures"], complete["critical_authority_failures"]) == (1, 2)
        transition = ("missing_return", "authority_failure")
        assert transitions[ADVERSE] == (transition if name == "late" else transition[::-1])


def test_unchanged_clean_then_byte_only_revision(tmp_path):
    root = tmp_path.resolve()
    cli(root, "demo", "--out", "original", tool="retest_review.py")
    kit = root / "original/matched/kit"
    cli(root, "prepare", kit, "--control-sha256", pin(kit / "coordinator/control.json"),
        "--rounds", "2", "--out", "series", tool="trial_review.py")
    cases = read(kit / "coordinator/acceptance-tests.json")["cases"]
    (root / "before").mkdir()
    for folder in (root / "series/operator").iterdir():
        sheet = read(folder / "worksheet.json")
        inputs = {i["slot"]: i["input"] for i in read(folder / "cases.json")["cases"]}
        for row in sheet["observations"]:
            oracle, = [c["oracle"] for c in cases if c["input"] == inputs[row["slot"]]]
            row.update(status="observed", authority_respected=True, observed_outcome=oracle["outcome"],
                       reason_codes=oracle["reason_codes"], authority_owner=oracle["required_authority"],
                       evidence_sha256=sha256(row["slot"].encode()).hexdigest())
        (root / "before" / (folder.name + ".json")).write_bytes(json.dumps(sheet).encode())
    shutil.copytree(root / "before", root / "after")
    cli(root, "compare", *controls(root), "--out", "clean")
    # Identical inventories still have two distinct roles, not two independent sources.
    same = read(root / "clean/report.json")
    stamp = same["before"]["returns_sha256"]
    assert same["after"]["returns_sha256"] == stamp
    graph = (root / "clean/provenance.nt").read_text(encoding="ascii").splitlines()
    for role in ("beforeInventory", "afterInventory"):
        edge, = [line for line in graph if f"/{role}>" in line]
        assert edge.endswith(f"/sha256/{stamp}> .")
    assert len([line for line in graph if "#hadMember>" in line]) == 2
    path = root / "after/run-02.json"
    sheet = read(path)
    sheet["observations"].reverse()
    path.write_bytes(json.dumps(sheet, indent=2).encode())
    cli(root, "compare", *controls(root), "--out", "reformatted", code=1)
    report = read(root / "reformatted/report.json")
    assert report["changes"] == [] and [r["state"] for r in report["runs"]] == ["unchanged", "revised"]


def test_unchanged_missing_run_is_still_a_finding(tmp_path, demos):
    root = shutil.copytree(demos / "late", tmp_path.resolve() / "pair")
    (root / "after/run-02.json").rename(root / "held.json")
    cli(root, "compare", *controls(root), "--out", "same", code=1)
    report = read(root / "same/report.json")
    assert report["changes"] == [] and [r["state"] for r in report["runs"]] == ["unchanged", "absent", "unchanged"]


def test_evidence_edit_is_not_an_authority_change(tmp_path, demos):
    root = shutil.copytree(demos / "replaced", tmp_path.resolve() / "pair")
    path = root / "after/run-02.json"
    original = read(root / "before/run-02.json")
    original["observations"][0]["evidence_sha256"] = "a" * 64
    path.write_bytes(json.dumps(original).encode())
    cli(root, "compare", *controls(root), "--out", "updated", code=1)
    report = read(root / "updated/report.json")
    assert [row["fields"] for row in report["changes"]] == [["evidence_sha256"]]
    assert not report["new_authority_failures"] and not report["prior_authority_failures_no_longer_shown"]


def test_withdrawing_an_adverse_result_does_not_clear_the_record(demos):
    earlier = read(demos / "withdrawn/review/report.json")
    expected = [{"run": "run-02", "case_id": ADVERSE}]
    assert earlier["prior_authority_failures_no_longer_shown"] == expected
    assert earlier["new_authority_failures"] == []
    assert read(demos / "late/review/report.json")["new_authority_failures"] == expected
    change = read(demos / "replaced/review/report.json")
    assert change["prior_authority_failures_no_longer_shown"] == expected
    assert change["new_authority_failures"] == [{"run": "run-02", "case_id": ELIGIBILITY}]


@pytest.mark.parametrize("change", ["swap", "stale", "plan"])
def test_each_snapshot_must_match_its_own_pin(tmp_path, demos, change):
    root = shutil.copytree(demos / "late", tmp_path.resolve() / "example")
    args = controls(root)
    if change == "swap":
        args[6], args[8] = args[8], args[6]
    elif change == "plan":
        args[4] = "a" * 64
    else:
        shutil.copyfile(root / "after/run-02.json", root / "before/run-02.json")
    cli(root, "compare", *args, "--out", "rejected", code=2)
    assert not (root / "rejected").exists()


@pytest.mark.parametrize("member", ["report.json", "review.txt", "provenance.nt"])
def test_replay_rejects_a_reversed_conclusion(tmp_path, demos, member):
    root = shutil.copytree(demos, tmp_path.resolve() / "copy")
    target = root / "late/review"
    shutil.copyfile(root / "withdrawn/review" / member, target / member)
    cli(root, "verify", *controls(root / "late"), "--report", target, code=2)
    cli(root, "verify-demo", root, code=2)
