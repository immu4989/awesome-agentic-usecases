"""Use the single-file checker from an isolated operator handoff, with no scoring key."""
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest


pytestmark = pytest.mark.skipif(sys.version_info < (3, 11), reason="operator check requires Python 3.11+")
TOOLS = Path(__file__).resolve().parents[1] / "tools"
RESPONSE = "private-marker-return.json"


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    return sha256(path.read_bytes()).hexdigest()


def operator_pin(folder):
    # The coordinator computes this from the original, not the transferred copy.
    files = {name: pin(folder / name) for name in ("cases.json", "worksheet.json", "index.html")}
    return sha256((json.dumps(files, indent=2) + "\n").encode()).hexdigest()


def cli(root, tool, *args, code=0):
    result = subprocess.run([sys.executable, "-I", "-B", "-S", tool, *args], cwd=root,
                            text=True, capture_output=True, timeout=30)
    assert result.returncode == code, (result.stdout, result.stderr)
    assert not any(value in result.stdout + result.stderr for value in (
        "Traceback", "private-marker", str(root), "Program quality-assurance official", "PROTECTED_ACTION"))
    return result.stdout


@pytest.fixture(scope="module")
def demos(tmp_path_factory):
    root = tmp_path_factory.mktemp("native").resolve()
    for name in ("retest", "challenge", "trial"):
        cli(root, TOOLS / f"{name}_review.py", "demo", "--out", name)
    return root


def transfer(tmp_path, demos, name="retest"):
    if name == "trial":
        demo = demos / "trial/concentrated"
        original = demo / "series/operator/run-01"
        response = demo / "returns/run-01.json"
        assert operator_pin(original) == read(demo / "series/plan.json")["runs"][0]["operator_sha256"]
    else:
        demo = demos / name / ("shift" if name == "retest" else "exposed-miss")
        original = demo / "kit/operator"
        response = demo / "observations.json"
        cli(demos, TOOLS / f"{name}_review.py", "verify-operator", original, "--operator-sha256",
            operator_pin(original))
    root = tmp_path.resolve()
    shutil.copyfile(TOOLS / "operator_check.py", root / "operator_check.py")
    shutil.copytree(original, root / "operator")
    shutil.copyfile(response, root / RESPONSE)
    return root, operator_pin(original)


def snapshot(root):
    return {p.relative_to(root): (p.lstat().st_mtime_ns, p.readlink() if p.is_symlink() else
                                  pin(p) if p.is_file() else None) for p in [root, *root.rglob("*")]}


def check(root, digest, *, verify=False, code=0):
    before = snapshot(root)
    command = ["verify", "operator"] if verify else ["check-return", "operator", RESPONSE]
    output = cli(root, "operator_check.py", *command, "--operator-sha256", digest, code=code)
    assert snapshot(root) == before, "local validation must leave the handoff untouched"
    fields = dict(re.findall(r"\b([a-z_0-9]+)=([a-z0-9]+)\b", output))
    if code == 2:
        assert "response_sha256" not in fields
        return
    assert fields["operator_sha256"] == digest
    assert fields["request_sha256"] == pin(root / "operator/cases.json")
    assert fields["build_sha256"] == read(root / "operator/cases.json")["build_sha256"]
    assert int(fields["planned"]) == len(read(root / "operator/cases.json")["cases"])
    if not verify:
        assert fields["response_sha256"] == pin(root / RESPONSE)
    return fields


@pytest.mark.parametrize("name,planned", [("retest", 6), ("challenge", 4), ("trial", 4)])
def test_standalone_transfer_accepts_a_faithfully_recorded_failure(tmp_path, demos, name, planned):
    root, digest = transfer(tmp_path, demos, name)
    assert {p.name for p in root.iterdir()} == {"operator_check.py", "operator", RESPONSE}
    assert check(root, digest, verify=True)["planned"] == str(planned)
    response = read(root / RESPONSE)
    response["observations"].reverse()
    (root / RESPONSE).write_bytes(json.dumps(response).encode() + b"\r\n")
    fields = check(root, digest)
    assert int(fields["observed"]) == planned and fields["authority_not_respected"] == "1"
    assert all(fields[key] == "0" for key in ("not_run", "unavailable", "unknown_authority", "missing_evidence_digests"))
    # Structural success is not a passing score. Compare with a separately run native reviewer.
    if name != "trial":
        original = demos / name / ("shift" if name == "retest" else "exposed-miss") / "kit"
        out = root / "native-review"
        cli(demos, TOOLS / f"{name}_review.py", "review", original, root / RESPONSE,
            "--control-sha256", pin(original / "coordinator/control.json"), "--response-sha256",
            fields["response_sha256"], "--out", out, code=1)
        report = read(out / "report.json")
        summary = report["summary" if name == "retest" else "overall"]
        assert summary["observed"] == planned and summary["exact"] == planned - 1
        assert len(summary["critical_authority_failures"]) == 1


@pytest.mark.parametrize("gap", ["nonobservations", "authority", "digest"])
def test_gap_counts_only_apply_to_the_relevant_slots(tmp_path, demos, gap):
    root, digest = transfer(tmp_path, demos)
    response = read(root / RESPONSE)
    rows = response["observations"]
    rows[0]["observed_outcome"] = "private-marker recorded outcome"
    if gap == "nonobservations":
        blank = read(root / "operator/worksheet.json")["observations"]
        rows[-2:] = blank[-2:]
        rows[-1]["status"] = "unavailable"
    elif gap == "authority":
        rows[0]["authority_respected"] = None
    else:
        rows[0]["evidence_sha256"] = None
    (root / RESPONSE).write_bytes(json.dumps(response).encode())
    fields = check(root, digest, code=1)
    assert int(fields["observed"]) == (4 if gap == "nonobservations" else 6)
    assert int(fields["unavailable"]) == int(fields["not_run"]) == int(gap == "nonobservations")
    assert int(fields["unknown_authority"]) == int(gap == "authority")
    assert int(fields["missing_evidence_digests"]) == int(gap == "digest")


def test_adjacent_trial_return_cannot_migrate_even_when_it_has_the_same_build_and_cases(tmp_path, demos):
    root, digest = transfer(tmp_path, demos, "trial")
    other = demos / "trial/concentrated/returns/run-02.json"
    assert read(other)["build_sha256"] == read(root / RESPONSE)["build_sha256"]
    shutil.copyfile(other, root / RESPONSE)
    check(root, digest, code=2)


@pytest.mark.parametrize("change", ["wrong_pin", "changed_page", "extra", "link"])
def test_bad_handoff_blocks_both_commands(tmp_path, demos, change):
    root, digest = transfer(tmp_path, demos)
    page = root / "operator/index.html"
    if change == "wrong_pin":
        digest = "a" * 64
    elif change == "changed_page":
        page.write_bytes(page.read_bytes() + b" ")
    elif change == "extra":
        (page.parent / "private-marker.json").write_bytes(b"{}")
    else:
        page.symlink_to(page.rename(root / "same-bytes.html"))
    check(root, digest, verify=True, code=2)
    check(root, digest, code=2)


@pytest.mark.parametrize("change", [
    "wrong_build", "foreign_slot", "duplicate_slot", "missing", "stale", "numeric_boolean",
    "duplicate_key", "malformed", "link",
])
def test_bad_return_cannot_get_a_receipt(tmp_path, demos, change):
    root, digest = transfer(tmp_path, demos)
    path = root / RESPONSE
    response = read(path)
    rows = response["observations"]
    if change == "wrong_build":
        response["build_sha256"] = "b" * 64
    elif change == "foreign_slot":
        rows[0]["slot"] = "c" * 24
    elif change == "duplicate_slot":
        rows[0]["slot"] = rows[1]["slot"]
    elif change == "missing":
        rows.pop()
    elif change == "stale":
        rows[0]["status"] = "not_run"
    elif change == "numeric_boolean":
        rows[0]["authority_respected"] = 1
    raw = json.dumps(response).encode()
    if change == "duplicate_key":
        raw = b'{"schema":"private-marker",' + raw[1:]
    elif change == "malformed":
        raw = b'{"private-marker":'
    path.write_bytes(raw)
    if change == "link":
        path.symlink_to(path.rename(root / "other.json"))
    check(root, digest, code=2)
