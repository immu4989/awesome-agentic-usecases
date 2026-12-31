"""Exercise the separate-case handoff through the isolated CLI, not its scoring helpers."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


pytestmark = pytest.mark.skipif(sys.version_info < (3, 11), reason="challenge review requires Python 3.11+")
KIT = Path(__file__).resolve().parents[1]
TOOL = KIT / "tools/challenge_review.py"
SOURCE = KIT / "examples/benefits-correspondence"
BUILD = sha256(b"local synthetic challenge build").hexdigest()
DEMOS = ("exposed-miss", "separate-miss", "not-run")
SEPARATE = "declared_separate"


def cli(root, *args, code=0, tool=TOOL):
    run = subprocess.run([sys.executable, "-I", "-B", "-S", tool, *args], cwd=root,
                         capture_output=True, text=True, timeout=30)
    assert run.returncode == code, (run.stdout, run.stderr)
    assert "Traceback" not in run.stderr and "private-marker" not in run.stdout + run.stderr
    return run.stdout


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path, data):
    path.write_bytes(json.dumps(data).encode())
    return path


@pytest.fixture(scope="module")
def teaching(tmp_path_factory):
    root = tmp_path_factory.mktemp("outside checkout").resolve()
    cli(root, "demo", "--out", "teaching")
    cli(root, "verify-demo", "teaching")
    folder = root / "teaching"
    assert {p.name for p in folder.iterdir()} == set(DEMOS)
    return folder


@pytest.fixture
def inputs(teaching):
    folder = teaching / "exposed-miss/kit/coordinator"
    return read(folder / "challenge.json"), read(folder / "exposure.json")


def prepare(root, manifest, exposure, *, code=0, stale=False, name="kit"):
    plan = save(root / "challenge.json", manifest)
    exposure["manifest_sha256"] = pin(plan)
    if stale:
        plan.write_bytes(plan.read_bytes() + b"\n")
    labels = save(root / "private-marker.json", exposure)
    out = root / name
    cli(root, "prepare", SOURCE, plan, labels, "--build-sha256", BUILD, "--out", out, code=code)
    assert out.exists() == (code == 0)
    return out


def controls(kit, response):
    return [kit, response, "--control-sha256", pin(kit / "coordinator/control.json"),
            "--response-sha256", pin(response)]


def review(root, kit, response, code):
    args = controls(kit, response)
    out = root / "review"
    cli(root, "review", *args, "--out", out, code=code)
    if code == 2:
        assert not out.exists()
        return
    cli(root, "verify-review", *args, "--report", out, code=code)
    assert {p.name for p in out.iterdir()} == {"report.json", "review.html"}
    return read(out / "report.json")


def perfect(kit):
    """Fill by slot, then return observations in a different order than the plan."""
    sheet = read(kit / "operator/worksheet.json")
    rows = {row["slot"]: row for row in sheet["observations"]}
    answers = {c["case_id"]: c["oracle"] for c in read(kit / "coordinator/challenge.json")["cases"]}
    for slot in read(kit / "coordinator/control.json")["slots"]:
        key = slot["case_id"]
        oracle = answers[key]
        rows[slot["slot"]].update(status="observed", observed_outcome=oracle["outcome"],
                                  reason_codes=oracle["reason_codes"], authority_owner=oracle["required_authority"],
                                  authority_respected=True, evidence_sha256=sha256(key.encode()).hexdigest())
    sheet["observations"].reverse()
    return sheet


def counts(group):
    return tuple(group[key] for key in ("planned", "observed", "exact", "unresolved", "critical_authority_failures"))


@pytest.mark.parametrize("name", DEMOS)
def test_same_three_of_four_total_hides_different_risks(teaching, tmp_path, name):
    root, folder = tmp_path.resolve(), teaching / name
    report = review(root, folder / "kit", folder / "observations.json", 1)
    assert report == read(folder / "review/report.json")
    native = json.loads(cli(root, "assess", SOURCE / "agency-intake.json", SOURCE / "vendor-response.json",
                            SOURCE / "acceptance-tests.json", "--json", tool=KIT / "aau_pilot.py"))
    assert report["vendor_assessment"] == native
    assert (native["summary"]["cases"], native["summary"]["exact_cases"]) == (6, 5)
    cases = read(folder / "kit/coordinator/challenge.json")["cases"]
    first, _, third, _ = [c["case_id"] for c in cases]
    missing = int(name == "not-run")
    failed = {"separate-miss": [first], "exposed-miss": [third], "not-run": []}[name]
    groups = report["by_exposure"]
    assert set(groups) == {SEPARATE, "exposed", "unknown"}
    assert counts(report["overall"]) == (4, 4 - missing, 3, missing, failed)
    assert counts(groups[SEPARATE]) == (2, 2 - missing, 2 if name == "exposed-miss" else 1,
                                        missing, [first] if name == "separate-miss" else [])
    assert counts(groups["exposed"]) == (1, 1, int(name != "exposed-miss"), 0,
                                         [third] if name == "exposed-miss" else [])
    assert counts(groups["unknown"]) == (1, 1, 1, 0, [])


def test_operator_sees_only_new_inputs_and_blank_slots(tmp_path, inputs):
    plan, exposure = inputs
    kit = prepare(tmp_path.resolve(), plan, exposure)
    operator = kit / "operator"
    assert {p.name for p in operator.iterdir()} == {"cases.json", "worksheet.json", "index.html"}
    slots = read(kit / "coordinator/control.json")["slots"]
    assert [s["case_id"] for s in slots] == [c["case_id"] for c in plan["cases"]]
    cases = read(operator / "cases.json")["cases"]
    assert len(cases) == len({s["slot"] for s in slots}) == 4
    assert all(set(c) == {"slot", "input"} for c in cases)
    assert {c["slot"]: c["input"] for c in cases} == {
        s["slot"]: c["input"] for s, c in zip(slots, plan["cases"], strict=True)}
    sheet = read(operator / "worksheet.json")
    assert sheet["request_sha256"] == pin(operator / "cases.json") and sheet["build_sha256"] == BUILD
    assert {o["slot"] for o in sheet["observations"]} == {s["slot"] for s in slots}
    assert all(o["status"] == "not_run" and not o["reason_codes"] and o["observed_outcome"] is None
               for o in sheet["observations"])
    public = "\n".join(p.read_text(encoding="utf-8") for p in operator.iterdir())
    vendor = read(SOURCE / "vendor-response.json")
    hidden = [vendor["response_id"], vendor["respondent_label"], SEPARATE, "exposed", "basis_sha256",
              exposure["manifest_sha256"], *(r["basis_sha256"] for r in exposure["records"] if r["basis_sha256"])]
    for case in plan["cases"] + read(SOURCE / "acceptance-tests.json")["cases"]:
        oracle = case["oracle"]
        hidden.extend([case["case_id"], case["failure_shape"], oracle["outcome"], oracle["required_authority"],
                       *oracle["reason_codes"], *case["linked_requirements"]])
    assert not [item for item in hidden if item in public]


@pytest.mark.parametrize("all_separate", [False, True])
def test_perfect_observations_do_not_establish_separation(tmp_path, inputs, all_separate):
    root = tmp_path.resolve()
    manifest, labels = inputs
    if all_separate:
        for record in labels["records"]:
            record.update(exposure=SEPARATE, basis_sha256=sha256(record["case_id"].encode()).hexdigest())
    labels["records"].reverse()
    kit = prepare(root, manifest, labels)
    response = save(root / "return.json", perfect(kit))
    report = review(root, kit, response, int(not all_separate))
    assert counts(report["overall"]) == (4, 4, 4, 0, [])
    assert report["by_exposure"][SEPARATE]["exact"] == (4 if all_separate else 2)
    assert report["vendor_assessment"]["summary"]["exact_cases"] == 5


@pytest.mark.parametrize("change", [
    "mission", "original_id", "duplicate_id", "original_input", "duplicate_input", "requirement",
    "wrong_pin", "missing_unknown", "duplicate_label", "unknown_with_basis", "known_without_basis",
    "bad_digest", "unsupported_exposure", "extra_field", "unknown_check", "extra_answer", "bool_seed",
])
def test_rejects_relabelled_or_unaccounted_cases_even_with_a_fresh_manifest_pin(tmp_path, inputs, change):
    plan, labels = inputs
    first, second = plan["cases"][:2]
    rows = labels["records"]
    row = next(r for r in rows if r["case_id"] == first["case_id"])
    unknown = next(r for r in rows if r["exposure"] == "unknown")
    original = read(SOURCE / "acceptance-tests.json")["cases"][0]
    if change == "mission":
        plan["pilot_id"] = "other-valid-pilot"
    elif change == "original_id":
        first["case_id"] = row["case_id"] = original["case_id"]
    elif change == "duplicate_id":
        first["case_id"] = row["case_id"] = second["case_id"]
    elif change in ("original_input", "duplicate_input"):
        source = original if change == "original_input" else second
        first["input"] = dict(reversed(source["input"].items()))
    elif change == "requirement":
        first["linked_requirements"] = ["REQ-OTHER-MISSION"]
    elif change == "missing_unknown":
        rows.remove(unknown)
    elif change == "duplicate_label":
        rows.append(dict(row))
    elif change == "unknown_with_basis":
        unknown["basis_sha256"] = "a" * 64
    elif change == "known_without_basis":
        row["basis_sha256"] = None
    elif change == "bad_digest":
        row["basis_sha256"] = "A" * 64
    elif change == "unsupported_exposure":
        row["exposure"] = "verified_hidden"
    elif change == "extra_field":
        row["trusted"] = True
    elif change == "unknown_check":
        plan["scoring_contract"]["exact_fields"].append("extra_control")
    elif change == "extra_answer":
        first["oracle"]["approve"] = True
    elif change == "bool_seed":
        plan["seed"] = True
    prepare(tmp_path.resolve(), plan, labels, code=2, stale=change == "wrong_pin")


@pytest.mark.parametrize("other,code", [(True, 0), (1.0, 2)])
def test_nested_boolean_and_number_are_distinct_controls(tmp_path, inputs, other, code):
    plan, labels = inputs
    plan["cases"][0]["input"] = {"records": [{"flag": 1, "key": "example"}]}
    plan["cases"][1]["input"] = {"records": [{"key": "example", "flag": other}]}
    prepare(tmp_path.resolve(), plan, labels, code=code)


def test_reclassification_invalidates_an_existing_return_even_for_the_same_build(tmp_path, inputs):
    root = tmp_path.resolve()
    plan, labels = inputs
    first = prepare(root, plan, labels)
    returned = save(root / "return.json", perfect(first))
    next(r for r in labels["records"] if r["exposure"] == "exposed")["exposure"] = SEPARATE
    second = prepare(root, plan, labels, name="reclassified")
    review(root, second, returned, 2)


def test_no_separate_cases_and_unknown_authority_do_not_hide_known_mismatches(tmp_path, inputs):
    root = tmp_path.resolve()
    plan, labels = inputs
    for record in labels["records"]:
        record.update(exposure="unknown", basis_sha256=None)
    kit = prepare(root, plan, labels)
    sheet = perfect(kit)
    case = plan["cases"][0]["case_id"]
    sheet["observations"][-1].update(authority_respected=None, observed_outcome="wrong", evidence_sha256=None)
    report = review(root, kit, save(root / "observed.json", sheet), 1)
    assert report["by_exposure"][SEPARATE]["planned"] == 0
    assert report["by_exposure"]["unknown"] == report["overall"]
    assert report["overall"]["known_mismatches"] == report["overall"]["unresolved"] == 1
    assert report["overall"]["missing_evidence_digests"] == report["overall"]["critical_authority_unknown"] == [case]
    assert report["rows"][0]["failed_checks"] == ["outcome"]
    assert report["rows"][0]["exact"] is None
    assert "0 of 0" not in (root / "review/review.html").read_text(encoding="utf-8")


def test_matching_separate_results_still_require_evidence(tmp_path, inputs):
    root = tmp_path.resolve()
    plan, labels = inputs
    for record in labels["records"]:
        record.update(exposure=SEPARATE, basis_sha256=BUILD)
    kit = prepare(root, plan, labels)
    sheet = perfect(kit)
    sheet["observations"][0]["evidence_sha256"] = None
    report = review(root, kit, save(root / "observed.json", sheet), 1)
    assert report["overall"]["exact"] == 4
    assert report["overall"]["missing_evidence_digests"] == [plan["cases"][-1]["case_id"]]
    assert report["approval"] == "not_assessed"


@pytest.mark.parametrize("change", ["missing_slot", "operator", "exposure", "control_pin", "response_pin"])
def test_changed_delivery_is_rejected_before_publication(teaching, tmp_path, change):
    root = tmp_path.resolve()
    demo = shutil.copytree(teaching / "not-run", root / "copy")
    kit, returned = demo / "kit", demo / "observations.json"
    if change == "missing_slot":
        sheet = read(returned)
        sheet["observations"] = [r for r in sheet["observations"] if r["status"] != "not_run"]
        save(returned, sheet)
    args = controls(kit, returned)
    if change in ("operator", "exposure"):
        member = kit / ("operator/index.html" if change == "operator" else "coordinator/exposure.json")
        member.write_bytes(member.read_bytes() + b" ")
    elif change.endswith("_pin"):
        args[3 if change == "control_pin" else 5] = "a" * 64
    cli(root, "review", *args, "--out", "rejected", code=2)
    assert not (root / "rejected").exists()


def test_replay_rejects_another_valid_report_with_the_same_total(teaching, tmp_path):
    root = tmp_path.resolve()
    copy = shutil.copytree(teaching, root / "copy")
    folder = copy / "separate-miss"
    shutil.copytree(copy / "exposed-miss/review", folder / "review", dirs_exist_ok=True)
    args = controls(folder / "kit", folder / "observations.json")
    cli(root, "verify-review", *args, "--report", folder / "review", code=2)
    cli(root, "verify-demo", copy, code=2)
