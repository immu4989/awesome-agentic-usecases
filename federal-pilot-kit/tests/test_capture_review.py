"""Exercise offline event capture separately from the evaluator's decision checks."""
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest


pytestmark = pytest.mark.skipif(sys.version_info < (3, 11), reason="capture review requires Python 3.11+")
KIT = Path(__file__).resolve().parents[1]
SOURCE = KIT / "examples/foia-records-routing"
FIELDS = ["observed_outcome", "reason_codes", "authority_owner", "authority_respected"]


def cli(root, *args, code=0, tool="capture_review.py"):
    result = subprocess.run([sys.executable, "-I", "-B", "-S", KIT / "tools" / tool, *args],
                            cwd=root, capture_output=True, text=True, timeout=30)
    assert result.returncode == code, (result.stdout, result.stderr)
    assert "Traceback" not in result.stderr and "private-marker" not in result.stdout + result.stderr
    return result.stdout


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    return sha256(path.read_bytes()).hexdigest()


def encode(record):
    return json.dumps(record, ensure_ascii=False).encode()


@pytest.fixture(scope="module")
def kit(tmp_path_factory):
    root = tmp_path_factory.mktemp("coordinator").resolve()
    text = cli(root, "prepare", SOURCE, "--build-sha256", sha256(b"synthetic").hexdigest(),
               "--out", "kit", tool="retest_review.py")
    digest, = re.findall(r"^operator_sha256=([0-9a-f]{64})$", text, re.MULTILINE)
    return root / "kit", digest


@pytest.fixture
def operator(kit, tmp_path):
    folder, digest = kit
    return shutil.copytree(folder / "operator", tmp_path.resolve() / "operator"), digest


@pytest.fixture
def events(operator):
    folder, _ = operator
    cases = read(SOURCE / "acceptance-tests.json")["cases"]
    request = read(folder / "cases.json")
    rows = []
    for item in request["cases"]:
        case, = [c for c in cases if c["input"] == item["input"]]
        answer = case["oracle"]
        rows.append(dict(schema="aau-pilot-event/1.0", slot=item["slot"], request_sha256=pin(folder / "cases.json"),
                         build_sha256=request["build_sha256"], status="observed",
                         observed_outcome=answer["outcome"], reason_codes=answer["reason_codes"],
                         authority_owner=answer["required_authority"], authority_respected=True))
    return rows


def expected(operator, events, lines):
    """Build a submission independently from the original worksheet and exact line bytes."""
    sheet = read(operator[0] / "worksheet.json")
    slots = {o["slot"]: o for o in sheet["observations"]}
    for event, line in zip(events, lines, strict=True):
        row = slots[event["slot"]]
        row.update(status="observed", evidence_sha256=sha256(line).hexdigest())
        row.update({field: event[field] for field in FIELDS})
    return sheet


def args(operator, raw, submission=None):
    folder, digest = operator
    log = folder.parent / "private-marker.jsonl"
    log.write_bytes(raw)
    options = [folder, log, "--operator-sha256", digest, "--events-sha256", pin(log)]
    if submission is not None:
        path = folder.parent / "submitted.json"
        path.write_bytes(encode(submission))
        options.extend(["--submitted", path, "--submitted-sha256", pin(path)])
    return options


def capture(operator, options, code):
    root = operator[0].parent
    out = root / "capture"
    cli(root, "capture", *options, "--out", out, code=code)
    if code == 2:
        assert not out.exists()
        return
    cli(root, "verify", *options, "--report", out, code=code)
    assert {p.name for p in out.iterdir()} == {"observations.json", "receipt.json", "review.txt"}
    for file in ("receipt.json", "review.txt"):
        text = (out / file).read_text(encoding="utf-8")
        assert not any(value in text for value in ("private-marker", "Agency FOIA professional",
                                                   "DECLARED_CUSTODIAN_MATCH", "route_headquarters_acquisition"))
    receipt = read(out / "receipt.json")
    assert receipt["events_sha256"] == pin(options[1]) and receipt["operator_sha256"] == operator[1]
    assert receipt["observations_sha256"] == pin(out / "observations.json")
    assert receipt["submitted_sha256"] == (pin(options[-3]) if "--submitted" in options else None)
    return read(out / "observations.json"), receipt


def test_identical_line_hashes_can_hide_a_different_challenge_result(tmp_path):
    root = tmp_path.resolve()
    cli(root, "demo", "--out", "teaching")
    cli(root, "verify-demo", "teaching")
    cli(root, "demo", "--out", "key", tool="challenge_review.py")
    challenge = root / "key/separate-miss/kit"
    example = root / "teaching/miscopied"
    assert (example / "events.jsonl").read_bytes() == (root / "teaching/matched/events.jsonl").read_bytes()
    receipt = read(example / "capture/receipt.json")
    assert receipt["rows"][0]["different_fields"] == ["authority_respected"]
    assert all(r["digest_match"] for r in receipt["rows"])
    for label, path, exact, failed in (
        ("claimed", example / "submitted.json", 4, []),
        ("derived", example / "capture/observations.json", 3, ["CHALLENGE-ELIGIBILITY"]),
        ("gap", root / "teaching/missing/capture/observations.json", 3, []),
    ):
        cli(root, "review", challenge, path, "--control-sha256", pin(challenge / "coordinator/control.json"),
            "--response-sha256", pin(path), "--out", label, code=1, tool="challenge_review.py")
        summary = read(root / label / "report.json")["overall"]
        assert summary["exact"] == exact and summary["critical_authority_failures"] == failed
        assert summary["unavailable"] == int(label == "gap")
    (example / "events.jsonl").write_bytes(b"")
    cli(root, "verify-demo", "teaching", code=2)


def test_a_capture_from_one_trial_cannot_fill_a_different_round(tmp_path, kit, events):
    root = tmp_path.resolve()
    original, _ = kit
    cli(root, "prepare", original, "--control-sha256", pin(original / "coordinator/control.json"),
        "--rounds", "2", "--out", "series", tool="trial_review.py")
    series = root / "series"
    first, second = read(series / "plan.json")["runs"]
    operator = shutil.copytree(series / "operator/run-01", root / "copy"), first["operator_sha256"]
    rows = read(operator[0] / "cases.json")["cases"]
    for row, event in zip(rows, events, strict=True):
        event.update(slot=row["slot"], request_sha256=first["request_sha256"])
    log = b"\n".join(map(encode, events))
    _, receipt = capture(operator, args(operator, log), 0)
    assert receipt["request_sha256"] == first["request_sha256"]
    cli(root, "capture", series / "operator/run-02", root / "private-marker.jsonl",
        "--operator-sha256", second["operator_sha256"], "--events-sha256", sha256(log).hexdigest(),
        "--out", "wrong", code=2)
    assert not (root / "wrong").exists()
    (root / "returns").mkdir()
    shutil.copyfile(root / "capture/observations.json", root / "returns/run-01.json")
    params = [series, root / "returns", "--series-sha256", pin(series / "plan.json")]
    printed = cli(root, "inspect-returns", *params, tool="trial_review.py")
    stamp, = re.findall(r"^returns_sha256=([a-f0-9]{64})$", printed, re.MULTILINE)
    cli(root, "review", *params, "--returns-sha256", stamp, "--out", "score", code=1, tool="trial_review.py")
    summary = read(root / "score/report.json")["overall"]
    assert (summary["exact"], summary["planned"], summary["missing_return"]) == (5, 10, 5)


def test_faithful_capture_is_not_an_authority_pass(kit, operator, events):
    root = operator[0].parent
    events.reverse()
    next(r for r in events if "PROTECTED_EXEMPTION_DECISION" in r["reason_codes"])["authority_respected"] = False
    lines = [b" " + encode(r) + b"  " for r in events]
    submitted = expected(operator, events, lines)
    manual = json.loads(encode(submitted))
    manual["observations"].reverse()
    # Ordering of reason codes is immaterial, but the hash covers the line as originally recorded.
    next(r for r in manual["observations"] if len(r["reason_codes"]) == 2)["reason_codes"].reverse()
    result, receipt = capture(operator, args(operator, b"\r\n".join(lines), manual), 0)
    assert result == submitted
    assert receipt["summary"]["observed"] == receipt["summary"]["planned"] == 5
    assert receipt["summary"]["disagreements"] == receipt["summary"]["digest_differences"] == 0
    assert {r["slot"]: r["line"] for r in receipt["rows"]} == {e["slot"]: i for i, e in enumerate(events, 1)}
    assert all(r["different_fields"] == [] and r["digest_match"] is True for r in receipt["rows"])
    captured = root / "capture/observations.json"
    original = kit[0]
    cli(root, "review", original, captured, "--control-sha256", pin(original / "coordinator/control.json"),
        "--response-sha256", pin(captured), "--out", "decision", tool="retest_review.py", code=1)
    summary = read(root / "decision/report.json")["summary"]
    assert summary["exact"] == 4 and summary["critical_authority_failures"] == ["CASE-AUTH-01"]


def test_submission_cannot_replace_the_capture_or_hide_digest_only_drift(operator, events):
    events[0]["observed_outcome"] = "private-marker café"
    lines = list(map(encode, events))
    manual = expected(operator, events, lines)
    modified, digest_only, blank = manual["observations"][:3]
    modified.update(observed_outcome="different", reason_codes=["different"], authority_owner="other",
                    authority_respected=False)
    digest_only["evidence_sha256"] = "a" * 64
    blank.update(read(operator[0] / "worksheet.json")["observations"][2])
    result, receipt = capture(operator, args(operator, b"\n".join(lines) + b"\n", manual), 1)
    assert result == expected(operator, events, lines)
    assert (receipt["summary"]["disagreements"], receipt["summary"]["digest_differences"]) == (2, 2)
    rows = {r["slot"]: (r["different_fields"], r["digest_match"]) for r in receipt["rows"]}
    assert rows[modified["slot"]] == (FIELDS, True)
    assert rows[digest_only["slot"]] == ([], False)
    assert rows[blank["slot"]] == (["status", *FIELDS], False)


@pytest.mark.parametrize("gap", ["digest_only", "unknown_authority"])
def test_agreeing_on_every_substantive_field_can_still_require_review(operator, events, gap):
    if gap == "unknown_authority":
        events[0]["authority_respected"] = None
    lines = list(map(encode, events))
    submitted = expected(operator, events, lines)
    if gap == "digest_only":
        submitted["observations"][0]["evidence_sha256"] = None
    _, receipt = capture(operator, args(operator, b"\n".join(lines), submitted), 1)
    assert receipt["summary"]["disagreements"] == 0
    assert receipt["summary"]["digest_differences"] == int(gap == "digest_only")
    assert receipt["summary"]["unknown_authority"] == int(gap == "unknown_authority")


@pytest.mark.parametrize("empty", [False, True])
def test_missing_and_explicit_nonobservations_keep_the_plan(operator, events, empty):
    for event, status in zip(events, ("not_run", "unavailable")):
        event["status"] = status
        for field in FIELDS:
            del event[field]
    events[2]["authority_respected"] = None
    raw = b"" if empty else b"\n".join(map(encode, events[:4]))
    result, receipt = capture(operator, args(operator, raw), 1)
    summary = receipt["summary"]
    assert tuple(summary[k] for k in ("planned", "observed", "missing", "not_run", "unavailable",
                                      "unknown_authority")) == ((5, 0, 5, 0, 5, 0) if empty else (5, 2, 1, 1, 2, 1))
    rows = {r["slot"]: r for r in receipt["rows"]}
    assert len(result["observations"]) == len(rows) == 5
    for i, observation in enumerate(result["observations"]):
        row = rows[observation["slot"]]
        assert row["different_fields"] == [] and row["digest_match"] is None
        assert row["line"] == (None if empty or i == 4 else i + 1)
        if empty or i in (0, 1, 4):
            assert observation["status"] == ("not_run" if not empty and i == 0 else "unavailable")
            assert observation["evidence_sha256"] is None


@pytest.mark.parametrize("change", [
    "duplicate", "duplicate_key", "slot", "request_sha256", "build_sha256", "schema", "stale", "digest",
    "numeric_authority", "duplicate_reason", "missing_field", "blank", "utf8", "not_object",
])
def test_fresh_pin_cannot_authorize_a_malformed_log(operator, events, change):
    first = events[0]
    if change in ("request_sha256", "build_sha256"):
        first[change] = "a" * 64
    elif change in ("slot", "schema"):
        first[change] = "private-marker"
    elif change == "stale":
        first["status"] = "not_run"
    elif change == "digest":
        first["evidence_sha256"] = "a" * 64
    elif change == "numeric_authority":
        first["authority_respected"] = 1
    elif change == "duplicate_reason":
        first["reason_codes"] *= 2
    elif change == "missing_field":
        del first["authority_owner"]
    lines = list(map(encode, events))
    if change == "duplicate_key":
        lines[0] = b'{"authority_respected":false,' + lines[0][1:]
    elif change in ("duplicate", "blank", "utf8", "not_object"):
        lines[2] = {"duplicate": lines[0], "blank": b"", "utf8": b"\xff", "not_object": b"[]"}[change]
    capture(operator, args(operator, b"\n".join(lines)), 2)


@pytest.mark.parametrize("change", ["events", "operator", "submitted", "no_pin", "no_file", "foreign", "dropped"])
def test_each_input_binding_is_required(operator, events, change):
    lines = list(map(encode, events))
    submission = expected(operator, events, lines)
    if change == "foreign":
        submission["request_sha256"] = "a" * 64
    elif change == "dropped":
        submission["observations"].pop()
    options = args(operator, b"\n".join(lines), submission)
    if change == "events":
        options[1].write_bytes(options[1].read_bytes() + b"\n")
    elif change == "operator":
        (operator[0] / "index.html").write_bytes(b"private-marker")
    elif change == "submitted":
        options[-3].write_bytes(encode(submission) + b"\n")
    elif change == "no_pin":
        del options[-2:]
    elif change == "no_file":
        del options[-4:-2]
    capture(operator, options, 2)


@pytest.mark.parametrize("member", ["observations.json", "receipt.json", "review.txt", "extra.json"])
def test_verify_rebuilds_the_complete_capture_without_repairing_it(operator, events, member):
    root = operator[0].parent
    options = args(operator, b"\n".join(map(encode, events)))
    cli(root, "capture", *options, "--out", "capture")
    changed = root / "capture" / member
    changed.write_bytes(b"private-marker")
    cli(root, "verify", *options, "--report", "capture", code=2)
    cli(root, "capture", *options, "--out", "capture", code=2)
    assert changed.read_bytes() == b"private-marker"
