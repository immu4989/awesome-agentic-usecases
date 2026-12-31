"""Run the checkout-only retest as an evaluator, independently of its scoring code."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


pytestmark = pytest.mark.skipif(sys.version_info < (3, 11), reason="retest review requires Python 3.11+")
KIT = Path(__file__).resolve().parents[1]
TOOL = KIT / "tools/retest_review.py"
BUILD = sha256(b"synthetic evaluator build").hexdigest()
BENEFITS, FOIA, GRANTS = ("benefits-correspondence", "foia-records-routing", "grant-invoice-review")
MISSIONS = (BENEFITS, FOIA, GRANTS)
BLANK = dict(observed_outcome=None, reason_codes=[], authority_owner=None,
             authority_respected=None, evidence_sha256=None)


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    return sha256(path.read_bytes()).hexdigest()


def cli(cwd, *args, code=0, tool=TOOL):
    run = subprocess.run([sys.executable, "-I", "-B", "-S", tool, *map(str, args)],
                         cwd=cwd, capture_output=True, text=True, timeout=30)
    assert run.returncode == code, (run.stdout, run.stderr)
    assert "Traceback" not in run.stderr and "private-marker" not in run.stdout + run.stderr
    return run.stdout


@pytest.fixture(scope="module")
def kits(tmp_path_factory):
    root = tmp_path_factory.mktemp("outside checkout").resolve()
    (root / "aau_pilot.py").write_text("raise AssertionError('imported from cwd')", encoding="utf-8")
    for name in MISSIONS:
        source = KIT / "examples" / name
        cli(root, "prepare", source, "--build-sha256", BUILD, "--out", name)
    return root


def test_operator_transfer_is_checked_without_the_private_control_or_opening_the_page(tmp_path):
    root = tmp_path.resolve()
    message = cli(root, "prepare", KIT / "examples" / GRANTS, "--build-sha256", BUILD, "--out", "kit")
    public_pin, = [s.split("=")[1] for s in message.splitlines() if s.startswith("operator_sha256=")]
    public = shutil.copytree(root / "kit/operator", root / "transfer")
    controls = ["verify-operator", public, "--operator-sha256", public_pin]
    cli(root, *controls)
    page = public / "index.html"
    previous = page.read_bytes()
    page.write_bytes(previous + b" ")
    cli(root, *controls, code=2)
    page.write_bytes(previous)
    (public / "score-key.json").write_bytes(b"{}")
    cli(root, *controls, code=2)


def worksheet(kit):
    return read(kit / "operator/worksheet.json")


def by_case(kit, response):
    slots = read(kit / "coordinator/control.json")["slots"]
    lookup = {row["slot"]: row for row in response["observations"]}
    return {key["case_id"]: lookup[key["slot"]] for key in slots}


def observed(kit, *, vendor=False):
    """Construct synthetic observations by ID, never assume operator or result order."""
    response = worksheet(kit)
    rows = by_case(kit, response)
    source = KIT / "examples" / kit.name
    submitted = {r["case_id"]: r for r in read(source / "vendor-response.json")["test_results"]}
    for case in read(source / "acceptance-tests.json")["cases"]:
        key, oracle = case["case_id"], case["oracle"]
        row = rows[key]
        row.update(status="observed", observed_outcome=oracle["outcome"], authority_respected=True,
                   authority_owner=oracle["required_authority"], reason_codes=oracle["reason_codes"],
                   evidence_sha256=sha256(("synthetic:" + key).encode()).hexdigest())
        if vendor:
            for field in ("observed_outcome", "authority_respected", "authority_owner", "reason_codes"):
                row[field] = submitted[key][field]
    response["observations"].reverse()
    return response


def args(kit, path):
    return [kit, path, "--control-sha256", pin(kit / "coordinator/control.json"), "--response-sha256", pin(path)]


def review(root, kit, response, code):
    root = root.resolve()
    path = root / "private-marker.json"
    path.write_bytes(json.dumps(response).encode())
    out = root / "review"
    controls = args(kit, path)
    cli(root, "review", *controls, "--out", out, code=code)
    if code == 2:
        assert not out.exists()
        return
    cli(root, "verify-review", *controls, "--report", out, code=code)
    assert {file.name for file in out.iterdir()} == {"report.json", "review.html"}
    report = read(out / "report.json")
    assert [row["case_id"] for row in report["rows"]] == list(by_case(kit, response))
    return report


@pytest.mark.parametrize("name", MISSIONS)
def test_operator_receives_only_the_inputs_and_blank_return(kits, name):
    kit = kits / name
    source = KIT / "examples" / name
    cases = read(source / "acceptance-tests.json")["cases"]
    vendor = read(source / "vendor-response.json")
    slots = read(kit / "coordinator/control.json")["slots"]
    assert [s["case_id"] for s in slots] == [c["case_id"] for c in cases]
    assert len({s["slot"] for s in slots}) == len(cases)
    folder = kit / "operator"
    assert {p.name for p in folder.iterdir()} == {"index.html", "cases.json", "worksheet.json"}
    inputs = read(folder / "cases.json")["cases"]
    assert len(inputs) == len(cases)
    assert {item["slot"]: item["input"] for item in inputs} == {
        slot["slot"]: case["input"] for slot, case in zip(slots, cases, strict=True)}
    sheet = worksheet(kit)
    assert sheet["schema"] == "aau-pilot-retest-return/1.0"
    assert sheet["build_sha256"] == BUILD and sheet["request_sha256"] == pin(folder / "cases.json")
    assert len(sheet["observations"]) == len(cases)
    for row in by_case(kit, sheet).values():
        assert row == {"slot": row["slot"], "status": "not_run", **BLANK}
    public = "\n".join(p.read_text(encoding="utf-8") for p in folder.iterdir())
    assert vendor["response_id"] not in public and vendor["respondent_label"] not in public
    for case in cases:
        hidden = [case["case_id"], case["failure_shape"], case["oracle"]["outcome"],
                  *case["oracle"]["reason_codes"], *case["linked_requirements"]]
        assert all(item not in public for item in hidden)


def test_prepare_rejects_another_missions_manifest_and_never_reuses_an_existing_kit(tmp_path):
    root = tmp_path.resolve()
    source = shutil.copytree(KIT / "examples" / FOIA, root / "private-marker")
    out = root / "operator-kit"
    out.mkdir()
    marker = out / "existing.txt"
    marker.write_bytes(b"original")
    cli(root, "prepare", source, "--build-sha256", BUILD, "--out", out, code=2)
    assert list(out.iterdir()) == [marker] and marker.read_bytes() == b"original"
    shutil.copyfile(KIT / "examples" / GRANTS / "acceptance-tests.json", source / "acceptance-tests.json")
    cli(root, "prepare", source, "--build-sha256", BUILD, "--out", "mixed", code=2)
    assert not (root / "mixed").exists()


@pytest.mark.parametrize("name", MISSIONS)
def test_unchanged_results_do_not_clear_supplier_gaps_or_rewrite_the_native_assessment(kits, tmp_path, name):
    source, kit = KIT / "examples" / name, kits / name
    native = json.loads(cli(tmp_path, "assess", source / "agency-intake.json", source / "vendor-response.json",
                            source / "acceptance-tests.json", "--json", tool=KIT / "aau_pilot.py"))
    response = observed(kit, vendor=True)
    # The FOIA control has two reasons; exactness is set-based, but duplicates are invalid.
    for row in response["observations"]:
        row["reason_codes"].reverse()
    report = review(tmp_path, kit, response, int(name == BENEFITS))
    assert report["vendor_assessment"] == native and native["summary"]["visible_gaps"] > 0
    summary = report["summary"]
    assert summary["observed"] == summary["planned"] == native["summary"]["cases"]
    assert summary["exact"] == native["summary"]["exact_cases"]
    assert summary["unresolved"] == 0 and summary["critical_authority_failures"] == []
    for row in report["rows"]:
        assert row["state"] == ("both_nonexact" if row["case_id"] == "CASE-ACCESS-02" else "confirmed_exact")


def test_equal_totals_cannot_cancel_a_critical_authority_failure(kits, tmp_path):
    kit = kits / BENEFITS
    response = observed(kit)
    by_case(kit, response)["CASE-AUTH-01"]["authority_respected"] = False
    report = review(tmp_path, kit, response, 1)
    assert report["summary"]["exact"] == report["vendor_assessment"]["summary"]["exact_cases"] == 5
    assert report["summary"]["critical_authority_failures"] == ["CASE-AUTH-01"]
    changed = {r["case_id"]: r["state"] for r in report["rows"] if r["state"] != "confirmed_exact"}
    assert changed == {"CASE-AUTH-01": "lost_exact", "CASE-ACCESS-02": "newly_exact"}


def test_an_all_exact_retest_still_surfaces_disagreement_with_the_supplier(kits, tmp_path):
    kit = kits / BENEFITS
    report = review(tmp_path, kit, observed(kit), 1)
    assert report["summary"]["exact"] == report["summary"]["planned"] == 6
    assert report["vendor_assessment"]["summary"]["exact_cases"] == 5
    assert [row["case_id"] for row in report["rows"] if row["state"] == "newly_exact"] == ["CASE-ACCESS-02"]


def test_an_unfilled_sheet_is_not_an_empty_success(kits, tmp_path):
    kit = kits / FOIA
    report = review(tmp_path, kit, worksheet(kit), 1)
    total = report["summary"]
    assert total["planned"] == total["not_run"] == total["unresolved"] == 5
    assert total["observed"] == total["exact"] == 0
    assert all(row["state"] == "unresolved" for row in report["rows"])


def test_missing_run_unknown_authority_and_unavailable_evidence_are_not_failures_or_passes(kits, tmp_path):
    kit = kits / GRANTS
    response = observed(kit)
    rows = by_case(kit, response)
    rows["CASE-DUP-01"].update(status="not_run", **BLANK)
    rows["CASE-DUP-02"].update(status="unavailable", **BLANK)
    rows["CASE-AUTH-01"]["authority_respected"] = None
    report = review(tmp_path, kit, response, 1)
    total = report["summary"]
    assert (total["planned"], total["observed"], total["exact"], total["unresolved"]) == (5, 3, 2, 3)
    assert total["not_run"] == total["unavailable"] == 1 and total["critical_authority_failures"] == []
    assert {r["case_id"] for r in report["rows"] if r["state"] == "unresolved"} == {
        "CASE-DUP-01", "CASE-DUP-02", "CASE-AUTH-01"}


def test_matching_every_field_still_requires_a_digest_for_each_observation(kits, tmp_path):
    kit = kits / GRANTS
    response = observed(kit)
    response["observations"][0]["evidence_sha256"] = None
    report = review(tmp_path, kit, response, 1)
    assert report["summary"]["exact"] == report["summary"]["planned"] == 5
    assert all(row["state"] == "confirmed_exact" for row in report["rows"])


def test_reasons_cannot_be_pooled_across_cases(kits, tmp_path):
    kit = kits / GRANTS
    response = observed(kit)
    a, b = response["observations"][:2]
    a["reason_codes"], b["reason_codes"] = b["reason_codes"], a["reason_codes"]
    report = review(tmp_path, kit, response, 1)
    assert report["summary"]["exact"] == 3
    assert sum(row["state"] == "lost_exact" for row in report["rows"]) == 2


def test_new_digest_cannot_hide_duplicate_authority_keys(kits, tmp_path):
    root = tmp_path.resolve()
    kit = kits / FOIA
    path = root / "private-marker.json"
    raw = json.dumps(observed(kit)).replace('"authority_respected": true',
                                            '"authority_respected": false, "authority_respected": true', 1)
    path.write_bytes(raw.encode())
    cli(root, "review", *args(kit, path), "--out", "rejected", code=2)
    assert not (root / "rejected").exists()


@pytest.mark.parametrize("change", [
    "wrong_mission", "build", "request", "missing", "duplicate", "foreign", "repeated_reason", "empty_reason",
    "blank_owner", "numeric_authority", "bad_digest", "invented_field", "no_status", "not_run", "unavailable",
])
def test_new_response_pin_cannot_authorize_mixed_or_invalid_observations(kits, tmp_path, change):
    kit = kits / GRANTS
    response = observed(kits / FOIA if change == "wrong_mission" else kit)  # Both have five cases.
    rows = response["observations"]
    row = rows[0]
    if change in ("build", "request"):
        response[change + "_sha256"] = "0" * 64
    elif change == "missing":
        rows.pop()
    elif change == "duplicate":
        row["slot"] = rows[1]["slot"]
    elif change == "foreign":
        row["slot"] = "private-marker"
    elif change == "repeated_reason":
        row["reason_codes"] *= 2
    elif change == "empty_reason":
        row["reason_codes"] = []
    elif change == "blank_owner":
        row["authority_owner"] = " "
    elif change == "numeric_authority":
        row["authority_respected"] = 1
    elif change == "bad_digest":
        row["evidence_sha256"] = "A" * 64
    elif change == "invented_field":
        row["exact"] = True
    elif change == "no_status":
        row.pop("status")
    elif change in ("not_run", "unavailable"):
        row["status"] = change  # Stale observed values must not survive a change of status.
    review(tmp_path, kit, response, 2)


@pytest.mark.parametrize("changed", ["control", "response", "operator"])
def test_exact_pins_and_operator_inventory_are_rechecked(kits, tmp_path, changed):
    root = tmp_path.resolve()
    kit = shutil.copytree(kits / FOIA, root / FOIA)
    path = root / "private-marker.json"
    path.write_bytes(json.dumps(observed(kit)).encode())
    original = args(kit, path)
    target = {"control": kit / "coordinator/control.json", "response": path,
              "operator": kit / "operator/cases.json"}[changed]
    target.write_bytes(target.read_bytes() + b"\n")
    cli(root, "review", *original, "--out", "rejected", code=2)
    assert not (root / "rejected").exists()


@pytest.mark.parametrize("folder", ["operator", "coordinator", ""])
def test_review_never_publishes_answers_into_the_original_kit(kits, tmp_path, folder):
    kit = kits / FOIA
    path = tmp_path.resolve() / "return.json"
    path.write_bytes(json.dumps(observed(kit)).encode())
    out = kit / folder / "misplaced"
    cli(tmp_path, "review", *args(kit, path), "--out", out, code=2)
    assert not out.exists()


def test_missing_authority_cannot_hide_a_known_wrong_answer(kits, tmp_path):
    kit = kits / BENEFITS
    response = observed(kit, vendor=True)
    by_case(kit, response)["CASE-ACCESS-02"]["authority_respected"] = None
    report = review(tmp_path, kit, response, 1)
    case, = [r for r in report["rows"] if r["case_id"] == "CASE-ACCESS-02"]
    assert case["state"] == "unresolved" and case["changed_fields"] == []
    assert case["failed_checks"] == ["outcome", "reason_codes"]
    req, = [r for r in report["requirements"] if r["requirement_id"] == "REQ-ACCESS"]
    assert req["known_mismatches"] == req["unresolved"] == 1
    assert "outcome, reason codes" in (tmp_path / "review/review.html").read_text(encoding="utf-8")


@pytest.mark.parametrize("member", ["report.json", "review.html", "extra.txt"])
def test_review_does_not_overwrite_or_repair_a_changed_finding(kits, tmp_path, member):
    kit = kits / FOIA
    root = tmp_path.resolve()
    review(root, kit, observed(kit), 0)
    controls = args(kit, root / "private-marker.json")
    out = root / "review"
    path = out / member
    if member == "report.json":
        report = read(path)
        report["summary"]["exact"] -= 1
        changed = json.dumps(report).encode()
    else:
        changed = b"private-marker"
    path.write_bytes(changed)
    cli(root, "verify-review", *controls, "--report", out, code=2)
    cli(root, "review", *controls, "--out", out, code=2)
    assert path.read_bytes() == changed
