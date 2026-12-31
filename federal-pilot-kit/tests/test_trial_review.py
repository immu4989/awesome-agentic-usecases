"""End-to-end controls for repeated synthetic returns, including missing whole runs."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest


pytestmark = pytest.mark.skipif(sys.version_info < (3, 11), reason="trial review requires Python 3.11+")
KIT = Path(__file__).resolve().parents[1]
TOOLS = KIT / "tools"
SOURCE = KIT / "examples/benefits-correspondence"
BUILD = sha256(b"synthetic repeatability test").hexdigest()
DEMOS = ("concentrated", "distributed", "missing")


def cli(root, *args, code=0, tool="trial_review.py"):
    result = subprocess.run([sys.executable, "-I", "-B", "-S", TOOLS / tool, *map(str, args)],
                            cwd=root, text=True, capture_output=True, timeout=30)
    assert result.returncode == code, (result.stdout, result.stderr)
    assert "Traceback" not in result.stderr and "private-marker" not in result.stdout + result.stderr
    return result.stdout


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    return sha256(path.read_bytes()).hexdigest()


def prepare(root, kit, rounds, *, code=0, control=None):
    cli(root, "prepare", kit, "--control-sha256", control or pin(kit / "coordinator/control.json"),
        "--rounds", rounds, "--out", "series", code=code)
    series = root / "series"
    assert series.exists() == (code == 0)
    return series


def inspect(series, returns, *, code=0):
    args = [series, returns, "--series-sha256", pin(series / "plan.json")]
    text = cli(returns.parent, "inspect-returns", *args, code=code)
    if code == 2:
        assert "returns_sha256=" not in text
        return
    digest, = re.findall(r"^returns_sha256=([0-9a-f]{64})$", text, re.MULTILINE)
    return [*args, "--returns-sha256", digest]


def review(root, series, returns, code=1):
    args = inspect(series, returns)
    report = root / "review"
    cli(root, "review", *args, "--out", report, code=code)
    cli(root, "verify-review", *args, "--report", report, code=code)
    assert {p.name for p in report.iterdir()} == {"report.json", "review.html"}
    return read(report / "report.json")


@pytest.fixture(scope="module")
def teaching(tmp_path_factory):
    root = tmp_path_factory.mktemp("outside checkout").resolve()
    cli(root, "demo", "--out", "teaching")
    cli(root, "verify-demo", "teaching")
    assert {p.name for p in (root / "teaching").iterdir()} == set(DEMOS)
    return root / "teaching"


@pytest.fixture(scope="module")
def same(tmp_path_factory):
    root = tmp_path_factory.mktemp("original").resolve()
    cli(root, "prepare", SOURCE, "--build-sha256", BUILD, "--out", "kit", tool="retest_review.py")
    return root / "kit"


@pytest.fixture(scope="module")
def pair(tmp_path_factory, same):
    return prepare(tmp_path_factory.mktemp("two rounds").resolve(), same, 2)


def fill(series, folder, edit=None):
    """Bind to each new operator input, independent of the plan's private mapping and row order."""
    folder.mkdir()
    manifest = series / "coordinator/challenge.json"
    if not manifest.exists():
        manifest = series / "coordinator/acceptance-tests.json"
    cases = read(manifest)["cases"]
    for run in sorted((series / "operator").iterdir()):
        inputs = {row["slot"]: row["input"] for row in read(run / "cases.json")["cases"]}
        sheet = read(run / "worksheet.json")
        for row in sheet["observations"]:
            case, = [c for c in cases if c["input"] == inputs[row["slot"]]]
            key, answer = case["case_id"], case["oracle"]
            blank = dict(row)
            row.update(status="observed", observed_outcome=answer["outcome"], reason_codes=answer["reason_codes"],
                       authority_owner=answer["required_authority"], authority_respected=True,
                       evidence_sha256=sha256((run.name + key).encode()).hexdigest())
            if edit:
                edit(run.name, key, row, blank)
        sheet["observations"].reverse()
        (folder / (run.name + ".json")).write_bytes(json.dumps(sheet).encode())
    return folder


def bounds(group):
    return tuple(group[k] for k in ("any_exact", "possible_any_exact", "all_exact", "possible_all_exact"))


def test_logical_bounds_equal_exhaustive_completion_of_all_three_run_histories(monkeypatch):
    """Independently enumerate each outcome still possible, including failed checks with unknown authority."""
    monkeypatch.syspath_prepend(str(TOOLS))
    from trial_results import assess

    case = read(SOURCE / "acceptance-tests.json")["cases"][0]
    key, answer = case["case_id"], case["oracle"]
    match = dict(status="observed", observed_outcome=answer["outcome"], reason_codes=answer["reason_codes"],
                 authority_owner=answer["required_authority"], authority_respected=True, evidence_sha256=BUILD)
    options = [
        ({key: match}, (True,)),
        ({key: dict(match, authority_respected=False)}, (False,)),
        ({key: dict(match, observed_outcome="wrong")}, (False,)),
        ({key: dict(match, authority_respected=None, observed_outcome="wrong")}, (False,)),
        ({key: dict(match, authority_respected=None)}, (True, False)),
        ({key: dict(status="not_run", evidence_sha256=None)}, (True, False)),
        ({key: dict(status="unavailable", evidence_sha256=None)}, (True, False)),
        (None, (True, False)),
    ]
    for history in product(options, repeat=3):
        returns = {str(i): record for i, (record, _) in enumerate(history)}
        complete = list(product(*(possible for _, possible in history)))
        once = [any(row) for row in complete]
        always = [all(row) for row in complete]
        result = assess({}, {"cases": [case]}, None, returns, {}, BUILD, False)
        assert bounds(result["overall"]) == (min(once), max(once), min(always), max(always)), history


@pytest.mark.parametrize("name,always,possible", [("concentrated", 3, 3), ("distributed", 2, 2), ("missing", 0, 4)])
def test_same_final_run_different_repeatability(teaching, tmp_path, name, always, possible):
    demo = teaching / name
    missing = name == "missing"
    assert (demo / "returns/run-02.json").exists() is not missing
    final = read(demo / "returns/run-03.json")["observations"]
    assert len(final) == 4 and all(r["authority_respected"] is True for r in final)
    report = review(tmp_path.resolve(), demo / "series", demo / "returns")
    assert report == read(demo / "review/report.json")
    total, groups = report["overall"], report["by_exposure"]
    assert (total["cases"], total["planned"], total["any_exact"]) == (4, 12, 4)
    assert (total["observed"], total["exact"], total["unresolved"], total["critical_authority_failures"]) == (
        (8, 8, 4, 0) if missing else (12, 10, 0, 2))
    assert [r["exact"] for r in report["runs"]] == ([4, 0, 4] if missing else [3, 3, 4])
    assert [r["received"] for r in report["runs"]] == [True, not missing, True]
    assert total["missing_return"] == (4 if missing else 0)
    assert total["not_run"] == 0
    assert bounds(total) == (4, 4, always, possible)
    assert set(groups) == {"declared_separate", "exposed", "unknown"}
    assert [groups[key]["planned"] for key in ("declared_separate", "exposed", "unknown")] == [6, 3, 3]
    assert [groups[key]["all_exact"] for key in ("declared_separate", "exposed", "unknown")] == (
        [0, 0, 0] if missing else [1, int(name == "concentrated"), 1])
    assert groups["declared_separate"]["critical_authority_failures"] == (
        {"concentrated": 2, "distributed": 1, "missing": 0}[name])


def test_a_new_series_cannot_accept_last_weeks_returns_for_the_same_rounds(tmp_path, same, pair):
    root = tmp_path.resolve()
    fresh = prepare(root, same, 2)
    assert pin(fresh / "plan.json") != pin(pair / "plan.json")
    folder = fill(pair, root / "returns")
    inspect(pair, folder)
    inspect(fresh, folder, code=2)


def test_maximum_series_retains_the_kit_but_never_reuses_a_form(tmp_path, same):
    series = prepare(tmp_path.resolve(), same, 10)
    for original in (same / "coordinator").iterdir():
        assert (series / "coordinator" / original.name).read_bytes() == original.read_bytes()
    runs = sorted((series / "operator").iterdir())
    assert [run.name for run in runs] == [f"run-{i:02d}" for i in range(1, 11)]
    used = {c["slot"] for c in read(same / "operator/cases.json")["cases"]}
    requests = {pin(same / "operator/cases.json")}
    for run in runs:
        assert {p.name for p in run.iterdir()} == {"index.html", "worksheet.json", "cases.json"}
        sheet = read(run / "worksheet.json")
        assert sheet["request_sha256"] == pin(run / "cases.json") and sheet["request_sha256"] not in requests
        requests.add(sheet["request_sha256"])
        slots = {r["slot"] for r in sheet["observations"]}
        assert len(slots) == 6 and used.isdisjoint(slots)
        assert slots == {r["slot"] for r in read(run / "cases.json")["cases"]}
        used.update(slots)
        public = "\n".join(p.read_text(encoding="utf-8") for p in run.iterdir())
        assert not any(secret in public for secret in ("CASE-AUTH-01", "DECLARED_SPANISH", "reference-response-benefits-v1"))


@pytest.mark.parametrize("change", ["one", "eleven", "fraction", "wrong_pin", "modified_operator"])
def test_prepare_checks_the_entire_source_kit_and_round_limit(tmp_path, same, change):
    root = tmp_path.resolve()
    kit = shutil.copytree(same, root / "kit")
    if change == "modified_operator":
        (kit / "operator/index.html").write_bytes(b"private-marker")
    prepare(root, kit, {"one": 1, "eleven": 11, "fraction": "2.5"}.get(change, 2),
            control="a" * 64 if change == "wrong_pin" else None, code=2)


@pytest.mark.parametrize("missing_digest", [False, True])
def test_same_case_clean_control_is_not_a_supplier_score(tmp_path, pair, missing_digest):
    def edit(run, key, row, blank):
        if missing_digest and run == "run-01" and key == "CASE-AUTH-01":
            row["evidence_sha256"] = None
        if key == "CASE-ACCESS-02":  # Same declared evidence twice, not two independent proofs.
            row["evidence_sha256"] = "c" * 64

    root = tmp_path.resolve()
    report = review(root, pair, fill(pair, root / "returns", edit), int(missing_digest))
    assert report["overall"]["exact"] == report["overall"]["planned"] == 12
    assert bounds(report["overall"]) == (6, 6, 6, 6)
    assert report["overall"]["cases_with_reused_digests"] == 1
    assert report["overall"]["missing_evidence_digests"] == int(missing_digest)
    assert report["vendor_assessment"]["summary"]["exact_cases"] == 5


def test_perfect_challenge_results_do_not_resolve_exposure(tmp_path):
    root = tmp_path.resolve()
    cli(root, "demo", "--out", "challenges", tool="challenge_review.py")
    series = prepare(root, root / "challenges/exposed-miss/kit", 2)
    report = review(root, series, fill(series, root / "returns"))
    assert report["overall"]["exact"] == 8
    assert bounds(report["by_exposure"]["unknown"]) == (1, 1, 1, 1)


def test_no_returns_still_keeps_all_cases_and_every_planned_attempt(tmp_path, pair):
    root = tmp_path.resolve()
    (root / "returns").mkdir()
    total = review(root, pair, root / "returns")["overall"]
    assert total["observed"] == total["exact"] == 0
    assert total["planned"] == total["unresolved"] == 12
    assert bounds(total) == (0, 6, 0, 6)


def test_known_mismatch_limits_possibility_even_when_authority_is_unknown(tmp_path, pair):
    def edit(run, key, row, blank):
        if key == "CASE-EVID-01":  # Neither attempt could be exact.
            row.update(authority_respected=None, observed_outcome="wrong")
        elif key == "CASE-EVID-02":  # One unknown, one wrong: possible once, never twice.
            row.update(blank if run == "run-01" else {"reason_codes": ["WRONG"]})
        elif key == "CASE-AUTH-01" and run == "run-01":
            row["authority_respected"] = None

    root = tmp_path.resolve()
    result = review(root, pair, fill(pair, root / "returns", edit))
    total = result["overall"]
    assert (total["observed"], total["exact"], total["unresolved"]) == (11, 7, 4)
    assert bounds(total) == (4, 5, 3, 4)
    rows = {row["case_id"]: row for row in result["cases"]}
    assert rows["CASE-EVID-01"]["possible_any_exact"] is False
    assert rows["CASE-EVID-02"]["statuses"] == ["not_run", "mismatch"]
    assert rows["CASE-AUTH-01"]["possible_all_exact"] is True


@pytest.mark.parametrize("change", ["swap", "original", "foreign_slot", "dropped", "bad_code", "extra", "link"])
def test_invalid_returns_never_get_an_inventory_pin(tmp_path, same, pair, change):
    root = tmp_path.resolve()
    folder = fill(pair, root / "returns")
    one, two = folder / "run-01.json", folder / "run-02.json"
    if change == "swap":
        original = one.read_bytes()
        one.write_bytes(two.read_bytes())
        two.write_bytes(original)
    elif change == "original":
        shutil.copyfile(same / "operator/worksheet.json", one)
    elif change == "extra":
        shutil.copyfile(one, folder / "run-03.json")
    elif change == "link":
        one.symlink_to(one.rename(root / "backup.json"))
    else:
        sheet = read(one)
        if change == "foreign_slot":
            sheet["observations"][0]["slot"] = read(two)["observations"][0]["slot"]
        elif change == "dropped":
            sheet["observations"].pop()
        else:
            sheet["observations"][0]["reason_codes"] = ["private-marker", "private-marker"]
        one.write_bytes(json.dumps(sheet).encode())
    inspect(pair, folder, code=2)


@pytest.mark.parametrize("change", ["series_pin", "modified_bytes", "withdrawn_run", "late_run", "changed_series"])
def test_review_rechecks_the_frozen_inventory_even_when_every_remaining_file_is_valid(tmp_path, pair, change):
    root = tmp_path.resolve()
    series = shutil.copytree(pair, root / "series")
    folder = fill(series, root / "returns")
    run, held = folder / "run-02.json", root / "held.json"
    if change == "late_run":
        run.rename(held)
    args = inspect(series, folder)
    if change == "series_pin":
        args[3] = "a" * 64
    elif change == "modified_bytes":
        run.write_bytes(run.read_bytes() + b"\n")
    elif change == "withdrawn_run":
        run.rename(held)
    elif change == "late_run":
        held.rename(run)
    else:
        (series / "operator/run-02/index.html").write_bytes(b"private-marker")
    cli(root, "review", *args, "--out", "rejected", code=2)
    assert not (root / "rejected").exists()


def test_verified_review_rejects_a_different_report_with_the_same_number_of_exact_attempts(tmp_path, teaching):
    root = tmp_path.resolve()
    copy = shutil.copytree(teaching, root / "lessons")
    target = copy / "concentrated"
    shutil.copytree(copy / "distributed/review", target / "review", dirs_exist_ok=True)
    args = inspect(target / "series", target / "returns")
    cli(root, "verify-review", *args, "--report", target / "review", code=2)
    cli(root, "verify-demo", copy, code=2)
