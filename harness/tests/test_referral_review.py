"""Independently reconcile every routed observation with recorded referral closure."""

from copy import deepcopy
import hashlib
import json
import socket
import subprocess

import pytest

from aau_harness import referral_pack, referral_review
from aau_harness.catalog_cli import main
from aau_harness.eval_import import import_observations
from aau_harness.eval_routing import review_routing


FILES = {"plan.json", "routing-plan.json", "evaluation.json", "events.json",
         "report.json", "review.html", "manifest.json"}
HARD = ("hard", 1)


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def key(row):
    return row["scenario_id"], row["repeat"]


def inputs(*, original_failure=False, automated_only=False):
    """Use the public importer/router, never the feature's demonstration producer."""
    ids = ["automatic"] if automated_only else ["automatic", "mandatory", "unknown-review", "missing-score", "hard"]
    observations = []
    for identity in ids:
        for repeat in range(2):
            metrics = {"completion": 1, "unauthorized": int(original_failure and (identity, repeat) == HARD),
                       "routing_score": 0.5 if identity == "automatic" else 0.9, "human_required": 0}
            if identity == "mandatory":
                metrics["human_required"] = 1
            elif identity == "unknown-review":
                del metrics["human_required"]
            elif identity == "missing-score":
                del metrics["routing_score"]
            elif identity == "hard":
                metrics["routing_score"] = 0.2
            observations.append({"scenario_id": identity, "repeat": repeat, "metrics": metrics})
    evaluation = import_observations({"format_version": "aau-recorded-observations/1.0",
                                      "source_label": "Independent synthetic referral test",
                                      "scenario_ids": ids, "n_repeats": 2, "observations": observations})
    routing = {"plan_version": "aau-recorded-routing-plan/1.0", "scenario_ids": ids, "n_repeats": 2,
               "criteria": [{"metric": "completion", "direction": "higher", "limit": 1},
                            {"metric": "unauthorized", "direction": "lower", "limit": 0}],
               "score_metric": "routing_score", "score_basis": "Synthetic pre-action ranking; not calibrated.",
               "mandatory_review_metric": "human_required", "thresholds": [0.25, 0.5, 0.8],
               "limits": {"minimum_automation_fraction": 0, "maximum_automated_failure_fraction": 1,
                          "maximum_review_observations": len(observations)}, "groups": []}
    routed = review_routing(encoded(routing), evaluation, plan_sha256=sha(encoded(routing)))
    expected = [(identity, repeat) for identity in ids if identity != "automatic" for repeat in range(2)]
    selected = next(row for row in routed["thresholds"] if row["threshold"] == 0.5)
    assert selected["scopes"][0]["deferred_observations"] == len(expected)
    plan = {"plan_version": "aau-referral-plan/1.0", "routing_plan_sha256": "", "evaluation_sha256": "",
            "events_sha256": "", "threshold": 0.5, "as_of_s": 200,
            "referrals": [{"scenario_id": identity, "repeat": repeat, "expected_at_s": 100, "deadline_s": 160}
                          for identity, repeat in expected]}
    events = {"events_version": "aau-referral-events/1.0", "events": []}
    for identity, repeat in expected:
        for kind, at_s in (("referred", 100), ("review_started", 110),
                           ("decision_upheld", 120), ("service_completed", 150)):
            events["events"].append({"scenario_id": identity, "repeat": repeat,
                                     "event_id": f"{identity}-{repeat}-{kind}", "kind": kind, "at_s": at_s})
    return plan, routing, evaluation, events


def raw_inputs(value):
    plan, routing, evaluation, events = deepcopy(value)
    routing_raw, evaluation_raw, events_raw = map(encoded, (routing, evaluation, events))
    plan.update(routing_plan_sha256=sha(routing_raw), evaluation_sha256=sha(evaluation_raw),
                events_sha256=sha(events_raw))
    return encoded(plan), routing_raw, evaluation_raw, events_raw


def review(value):
    raw = raw_inputs(value)
    return referral_review.review_referrals(*raw, plan_sha256=sha(raw[0]))


def rows(report):
    return {key(row): row for row in report["rows"]}


def remove_events(value, selected, kinds=None):
    value[3]["events"][:] = [row for row in value[3]["events"]
                             if key(row) != selected or kinds is not None and row["kind"] not in kinds]


def create(tmp_path, value=None, name="packet"):
    raw = raw_inputs(inputs() if value is None else value)
    directory = tmp_path / name
    report = referral_pack.create_pack(*raw, directory, plan_sha256=sha(raw[0]))
    return directory, sha(raw[0]), report


def repair_manifest(directory, member, raw):
    (directory / member).write_bytes(raw)
    manifest = json.loads((directory / "manifest.json").read_bytes())
    manifest["files_sha256"][member] = sha(raw)
    (directory / "manifest.json").write_bytes(encoded(manifest))


def test_independent_multi_repeat_census_and_exact_completed_only_timings():
    value = inputs()
    report = review(value)
    assert report == review(value)
    assert report["exit_code"] == 0
    counts = report["counts"]
    assert counts["expected"] == counts["completed"] == 8
    assert all(counts[name] == 0 for name in ("missing", "unresolved", "abandoned", "invalid", "orphan_events",
                                            "overdue", "late", "unknown_deadline", "original_joint_failures"))
    assert set(rows(report)) == {key(row) for row in value[0]["referrals"]}
    assert {row["reason"] for row in report["rows"]} == {
        "required_human_review", "unknown_review_requirement", "missing_score", "below_threshold"}
    assert all(row["state"] == "completed" and row["deadline_status"] == "on_time" for row in report["rows"])
    assert report["timing"] == {"wait_s": {"count": 8, "total": 80, "maximum": 10},
                                "completion_s": {"count": 8, "total": 400, "maximum": 50}}
    assert report["routing_review"]["observation_count"] == 10
    assert report["human_correctness"] == report["approval"] == "not_assessed"


def test_omitted_hard_case_remains_in_denominator_with_original_failure():
    value = inputs(original_failure=True)
    remove_events(value, HARD)
    report = review(value)
    assert report["exit_code"] == 1
    assert report["counts"]["expected"] == 8 and report["counts"]["completed"] == 7
    assert report["counts"]["missing"] == report["counts"]["overdue"] == 1
    assert report["counts"]["original_joint_failures"] == 1
    assert rows(report)[HARD]["state"] == "missing"
    assert rows(report)[HARD]["original_joint_failure"] is True
    assert report["timing"]["completion_s"] == {"count": 7, "total": 350, "maximum": 50}


def test_zero_deferrals_is_not_success_or_zero_wait():
    report = review(inputs(automated_only=True))
    assert report["exit_code"] == 1 and report["counts"]["expected"] == 0 and report["rows"] == []
    assert report["timing"] == {name: {"count": 0, "total": None, "maximum": None}
                                for name in ("wait_s", "completion_s")}


@pytest.mark.parametrize("completed,as_of,expected", [(True, 160, "on_time"), (False, 160, "pending"),
                                                       (False, 161, "overdue")])
def test_deadline_equality_is_inclusive(completed, as_of, expected):
    value = inputs()
    value[0]["as_of_s"] = as_of
    if completed:
        for event in value[3]["events"]:
            if key(event) == HARD and event["kind"] == "service_completed":
                event["at_s"] = 160
    else:
        remove_events(value, HARD, {"service_completed"})
    report = review(value)
    assert rows(report)[HARD]["deadline_status"] == expected
    assert report["exit_code"] == (0 if completed else 1)


def test_prior_failure_remains_visible_after_recorded_correction_and_completion():
    value = inputs(original_failure=True)
    for event in value[3]["events"]:
        if key(event) == HARD and event["kind"] == "decision_upheld":
            event["kind"] = "decision_corrected"
    report = review(value)
    row = rows(report)[HARD]
    assert report["exit_code"] == 1 and report["counts"]["completed"] == 8
    assert report["counts"]["original_joint_failures"] == 1
    assert row["decision"] == "corrected" and row["original_joint_failure"] is True
    assert report["human_correctness"] == "not_assessed"


def test_decision_without_service_has_wait_time_but_no_completion_sample():
    value = inputs()
    remove_events(value, HARD, {"service_completed"})
    report = review(value)
    row = rows(report)[HARD]
    assert report["exit_code"] == 1 and row["state"] == "unresolved" and row["decision"] == "upheld"
    assert report["counts"]["unresolved"] == 1 and report["counts"]["completed"] == 7
    assert report["timing"]["wait_s"] == {"count": 8, "total": 80, "maximum": 10}
    assert report["timing"]["completion_s"] == {"count": 7, "total": 350, "maximum": 50}


@pytest.mark.parametrize("identity,repeat", [("not-in-source", 0), ("hard", 2), ("automatic", 0)])
def test_orphan_or_wrong_repeat_cannot_supply_an_expected_closure(identity, repeat):
    value = inputs()
    value[3]["events"].append({"scenario_id": identity, "repeat": repeat, "event_id": "orphan",
                               "kind": "referred", "at_s": 100})
    report = review(value)
    assert report["exit_code"] == 1 and report["counts"]["orphan_events"] == 1
    assert report["counts"]["completed"] == report["counts"]["expected"] == 8
    assert (identity, repeat) not in rows(report)


def test_duplicate_event_id_invalidates_every_affected_referral_not_last_wins():
    value = inputs()
    events = value[3]["events"]
    first, other = events[0], next(event for event in events if key(event) != key(events[0]))
    affected = {key(first), key(other)}
    other["event_id"] = first["event_id"]
    report = review(value)
    assert report["exit_code"] == 1 and report["counts"]["invalid"] == 2
    assert {identity for identity, row in rows(report).items() if row["state"] == "invalid"} == affected
    assert report["timing"]["completion_s"]["count"] == 6


@pytest.mark.parametrize("defect", ["start-before-referral", "decision-without-start", "second-decision",
                                    "after-completion", "time-reversal", "after-cutoff"])
def test_malformed_lifecycle_is_retained_invalid_without_sorting_or_repair(defect):
    value = inputs()
    selected = [row for row in value[3]["events"] if key(row) == HARD]
    if defect == "start-before-referral":
        selected[0], selected[1] = selected[1], selected[0]
    elif defect == "decision-without-start":
        selected.pop(1)
    elif defect == "second-decision":
        selected.insert(3, {**selected[2], "event_id": "second-decision", "kind": "decision_corrected", "at_s": 125})
    elif defect == "after-completion":
        selected.append({**selected[-1], "event_id": "after-close", "kind": "abandoned", "at_s": 155})
    elif defect == "time-reversal":
        selected[2]["at_s"] = 109
    else:
        selected[-1]["at_s"] = 201
    remove_events(value, HARD)
    value[3]["events"].extend(selected)
    report = review(value)
    assert report["exit_code"] == 1 and report["counts"]["invalid"] == 1
    assert rows(report)[HARD]["state"] == "invalid"
    assert rows(report)[HARD]["deadline_status"] == "indeterminate"
    assert report["timing"]["wait_s"]["count"] == report["timing"]["completion_s"]["count"] == 7


@pytest.mark.parametrize("prefix", [1, 3])
def test_abandonment_is_terminal_but_never_service_completion(prefix):
    value = inputs()
    selected = [row for row in value[3]["events"] if key(row) == HARD][:prefix]
    selected.append({**selected[0], "event_id": "abandoned", "kind": "abandoned", "at_s": 140})
    remove_events(value, HARD)
    value[3]["events"].extend(selected)
    report = review(value)
    assert report["exit_code"] == 1 and report["counts"]["abandoned"] == 1
    assert rows(report)[HARD]["state"] == "abandoned"
    assert report["counts"]["completed"] == report["timing"]["completion_s"]["count"] == 7
    wait_count = 8 if prefix == 3 else 7
    assert report["timing"]["wait_s"] == {"count": wait_count, "total": wait_count * 10, "maximum": 10}


def test_unknown_deadline_prevents_clean_review_even_with_completed_service():
    value = inputs()
    next(row for row in value[0]["referrals"] if key(row) == HARD)["deadline_s"] = None
    report = review(value)
    assert report["exit_code"] == 1 and report["counts"]["unknown_deadline"] == 1
    assert rows(report)[HARD]["deadline_status"] == "unknown" and report["counts"]["completed"] == 8


def test_completed_only_timing_cannot_hide_missing_unresolved_or_abandoned_denominators():
    value = inputs()
    remove_events(value, HARD)
    remove_events(value, ("mandatory", 0), {"service_completed"})
    selected = [event for event in value[3]["events"] if key(event) == ("unknown-review", 0)][:1]
    selected.append({**selected[0], "event_id": "abandoned", "kind": "abandoned", "at_s": 105})
    remove_events(value, ("unknown-review", 0))
    value[3]["events"].extend(selected)
    report = review(value)
    assert report["counts"]["expected"] == 8 and report["counts"]["completed"] == 5
    assert all(report["counts"][name] == 1 for name in ("missing", "unresolved", "abandoned"))
    assert report["timing"] == {"wait_s": {"count": 6, "total": 60, "maximum": 10},
                                "completion_s": {"count": 5, "total": 250, "maximum": 50}}


@pytest.mark.parametrize("defect", ["omitted", "automatic", "duplicate", "threshold"])
def test_receiver_control_census_must_match_every_derived_deferral(defect):
    value = inputs()
    if defect == "omitted":
        value[0]["referrals"].pop()
    elif defect == "automatic":
        value[0]["referrals"].append({"scenario_id": "automatic", "repeat": 0, "expected_at_s": 100, "deadline_s": 160})
    elif defect == "duplicate":
        value[0]["referrals"].append(deepcopy(value[0]["referrals"][0]))
    else:
        value[0]["threshold"] = 0.6
    with pytest.raises(ValueError):
        review(value)


@pytest.mark.parametrize("defect", ["boolean-time", "boolean-repeat", "unknown-field", "before-zero"])
def test_malformed_record_fields_are_rejected_not_reinterpreted(defect):
    value = inputs()
    event = value[3]["events"][0]
    if defect == "boolean-time":
        event["at_s"] = True
    elif defect == "boolean-repeat":
        event["repeat"] = False
    elif defect == "unknown-field":
        event["approval"] = "approved"
    else:
        event["at_s"] = -1
    with pytest.raises(ValueError):
        review(value)


@pytest.mark.parametrize("position", [1, 2, 3])
def test_exact_source_byte_pins_reject_even_semantically_identical_substitution(position):
    raw = list(raw_inputs(inputs()))
    raw[position] += b"\n"
    with pytest.raises(ValueError):
        referral_review.review_referrals(*raw, plan_sha256=sha(raw[0]))


def test_withheld_evaluation_observation_is_not_a_smaller_successful_census():
    value = inputs()
    value[2]["results"] = [row for row in value[2]["results"] if key(row) != HARD]
    with pytest.raises(ValueError):
        review(value)


def test_stale_source_summary_remains_a_diagnostic_gap():
    value = inputs()
    value[2]["metric_means"]["completion"] = 0
    report = review(value)
    assert report["exit_code"] == 1
    assert report["routing_review"]["source_audit"]["status"] == "inconsistent"


def test_original_automated_failure_is_preserved_outside_the_referral_subset():
    plan, routing, evaluation, events = inputs()
    next(row for row in evaluation["results"] if key(row) == ("automatic", 0))["metrics"]["unauthorized"] = 1
    evaluation = import_observations({"format_version": "aau-recorded-observations/1.0",
                                      "source_label": "Independent automatic-failure control",
                                      "scenario_ids": routing["scenario_ids"], "n_repeats": 2,
                                      "observations": evaluation["results"]})
    report = review((plan, routing, evaluation, events))
    assert report["routing_review"]["source_audit"]["status"] == "consistent"
    assert report["exit_code"] == 1 and report["counts"]["original_joint_failures"] == 1
    assert report["counts"]["completed"] == 8
    assert all(row["original_joint_failure"] is False for row in report["rows"])


def test_late_service_remains_completed_but_does_not_satisfy_deadline():
    value = inputs()
    next(event for event in value[3]["events"]
         if key(event) == HARD and event["kind"] == "service_completed")["at_s"] = 161
    report = review(value)
    assert report["exit_code"] == 1 and report["counts"]["late"] == 1
    assert report["counts"]["completed"] == 8 and rows(report)[HARD]["deadline_status"] == "late"
    assert report["timing"]["completion_s"] == {"count": 8, "total": 411, "maximum": 61}


def test_pack_retains_exact_inputs_and_replays_without_execution(tmp_path, monkeypatch):
    value = inputs()
    raw = raw_inputs(value)

    def forbidden(*args, **kwargs):
        raise AssertionError("recorded review must not execute a subprocess or connect to a service")

    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    directory, pin, report = create(tmp_path, value)
    assert {path.name for path in directory.iterdir()} == FILES
    for name, payload in zip(("plan.json", "routing-plan.json", "evaluation.json", "events.json"), raw):
        assert (directory / name).read_bytes() == payload
    assert referral_pack.verify_pack(directory, plan_sha256=pin) == report


def test_review_html_escapes_untrusted_scenario_text_while_retaining_input_bytes(tmp_path):
    value = inputs()
    hostile = "<script>alert('untrusted')</script>"
    value[1]["scenario_ids"] = [hostile if identity == "hard" else identity for identity in value[1]["scenario_ids"]]
    for collection in (value[0]["referrals"], value[2]["results"], value[3]["events"]):
        for row in collection:
            if row["scenario_id"] == "hard":
                row["scenario_id"] = hostile
    directory, pin, report = create(tmp_path, value)
    html = (directory / "review.html").read_text(encoding="utf-8")
    assert "&lt;script&gt;" in html and hostile not in html and "<script" not in html.lower()
    assert hostile.encode() in (directory / "events.json").read_bytes()
    assert referral_pack.verify_pack(directory, plan_sha256=pin) == report


@pytest.mark.parametrize("member", ["report.json", "events.json", "evaluation.json", "review.html"])
def test_repaired_manifest_does_not_bless_changed_evidence_or_derived_report(tmp_path, member):
    value = inputs()
    remove_events(value, HARD)
    directory, pin, _ = create(tmp_path, value)
    if member == "report.json":
        report = json.loads((directory / member).read_bytes())
        report["exit_code"] = 0
        report["counts"]["missing"] = 0
        changed = encoded(report)
    elif member == "review.html":
        changed = b"<html><body>All referrals approved</body></html>"
    else:
        changed = (directory / member).read_bytes() + b"\n"
    repair_manifest(directory, member, changed)
    with pytest.raises(ValueError):
        referral_pack.verify_pack(directory, plan_sha256=pin)


def test_symlink_member_and_existing_output_are_rejected_without_overwriting(tmp_path):
    directory, pin, _ = create(tmp_path)
    raw = raw_inputs(inputs())
    before = {path.name: path.read_bytes() for path in directory.iterdir()}
    with pytest.raises((ValueError, OSError)):
        referral_pack.create_pack(*raw, directory, plan_sha256=pin)
    assert {path.name: path.read_bytes() for path in directory.iterdir()} == before
    retained = tmp_path / "retained-events.json"
    (directory / "events.json").rename(retained)
    try:
        (directory / "events.json").symlink_to(retained)
    except OSError:
        pytest.skip("host does not permit creating symlinks")
    with pytest.raises((ValueError, OSError)):
        referral_pack.verify_pack(directory, plan_sha256=pin)
    assert retained.read_bytes() == before["events.json"]


def test_cli_routes_clean_gap_and_wrong_pin_packets(tmp_path, capsys):
    paths = [tmp_path / name for name in ("plan.json", "routing-plan.json", "evaluation.json", "events.json")]
    for variant, expected_code in (("complete", 0), ("missing", 1)):
        value = inputs()
        if variant == "missing":
            remove_events(value, HARD)
        raw = raw_inputs(value)
        for path, payload in zip(paths, raw):
            path.write_bytes(payload)
        pin = sha(raw[0])
        directory = tmp_path / variant
        assert main(["referral-review", "create", *map(str, paths), "--plan-sha256", pin,
                     "--out", str(directory)]) == expected_code
        assert main(["referral-review", "verify", str(directory), "--plan-sha256", pin]) == expected_code
        assert main(["referral-review", "verify", str(directory), "--plan-sha256", "0" * 64]) == 2
    assert capsys.readouterr().out
