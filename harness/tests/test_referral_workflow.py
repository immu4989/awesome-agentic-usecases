"""Exercise the learning workflow and non-pooled referral group summaries."""

import json

from aau_harness.agent_bom import digest
from aau_harness.catalog_cli import main
from aau_harness.referral_pack import verify_pack
from test_referral_review import HARD, inputs, remove_events, review


def grouped_inputs(*, original_failure=False):
    value = inputs(original_failure=original_failure)
    value[1]["groups"] = [
        {"group_id": identity, "scenario_ids": members,
         "limits": {"minimum_automation_fraction": 0, "maximum_automated_failure_fraction": 1,
                    "maximum_review_observations": len(members) * 2}}
        for identity, members in (("first", ["hard", "mandatory"]),
                                  ("overlap", ["hard", "unknown-review", "missing-score"]),
                                  ("automatic-only", ["automatic"]))]
    return value


def test_overlapping_groups_keep_distinct_denominators_and_zero_referral_scope():
    value = grouped_inputs(original_failure=True)
    remove_events(value, HARD, {"service_completed"})
    report = review(value)
    scopes = {scope["scope_id"]: scope for scope in report["scopes"]}
    assert set(scopes) == {"overall", "first", "overlap", "automatic-only"}
    expected = {"overall": (10, 8, 7, 1, 8), "first": (4, 4, 3, 1, 4),
                "overlap": (6, 6, 5, 1, 6), "automatic-only": (2, 0, 0, 0, 0)}
    for identity, (observations, referrals, completed, failures, started) in expected.items():
        scope = scopes[identity]
        assert (scope["observation_count"], scope["expected"], scope["completed"],
                scope["original_joint_failures"]) == (observations, referrals, completed, failures)
        assert scope["timing"]["wait_s"] == {
            "count": started, "total": started * 10 if started else None, "maximum": 10 if started else None}
        assert scope["timing"]["completion_s"] == {
            "count": completed, "total": completed * 50 if completed else None, "maximum": 50 if completed else None}
    assert scopes["first"]["expected"] + scopes["overlap"]["expected"] == 10 > scopes["overall"]["expected"]
    assert scopes["overall"]["original_joint_failures"] == report["counts"]["original_joint_failures"] == 1
    assert scopes["overall"]["timing"] == report["timing"]


def test_complete_followup_does_not_turn_unverified_or_unmet_routing_limits_into_success():
    value = grouped_inputs()
    value[1]["limits"]["minimum_automation_fraction"] = 1
    report = review(value)
    assert report["exit_code"] == 0 and report["counts"]["completed"] == report["counts"]["expected"] == 8
    selected = next(row for row in report["routing_review"]["thresholds"] if row["threshold"] == 0.5)
    routing = {scope["scope_id"]: scope for scope in selected["scopes"]}
    assert routing["overall"]["status"] == "recorded_limits_not_met"
    assert routing["first"]["status"] == "recorded_limits_unverified"
    assert routing["first"]["automated_failure_fraction"] is None
    assert report["approval"] == report["human_correctness"] == "not_assessed"


def test_orphans_are_attributed_by_declared_scenario_without_inventing_group_membership():
    value = grouped_inputs()
    for identity, repeat in (("hard", 2), ("automatic", 0), ("outside-all-groups", 0)):
        value[3]["events"].append({"scenario_id": identity, "repeat": repeat,
                                   "event_id": f"orphan-{identity}", "kind": "referred", "at_s": 100})
    report = review(value)
    scopes = {scope["scope_id"]: scope for scope in report["scopes"]}
    assert {identity: scope["orphan_events"] for identity, scope in scopes.items()} == {
        "overall": 3, "first": 1, "overlap": 1, "automatic-only": 1}
    assert report["exit_code"] == 1 and report["counts"]["completed"] == 8
    assert scopes["automatic-only"]["expected"] == scopes["automatic-only"]["completed"] == 0
    assert {finding["event"]["scenario_id"] for finding in report["findings"]
            if finding["code"] == "orphan_event"} == {"hard", "automatic", "outside-all-groups"}


def test_cli_demo_delivers_all_contrasts_with_replayable_native_outcomes(tmp_path, capsys):
    directory = tmp_path / "learning"
    assert main(["referral-review", "demo", "--out", str(directory)]) == 0
    findings = {"complete": None, "missing-referral": "missing", "decision-only": "unresolved",
                "late-completion": "late", "duplicate-event": "invalid",
                "corrected-after-failure": "original_joint_failures", "abandoned": "abandoned",
                "orphan-event": "orphan_events"}
    assert {path.name for path in directory.iterdir()} == {*findings, "README.md"}
    for variant, count in findings.items():
        packet = directory / variant
        saved = json.loads((packet / "report.json").read_bytes())
        replayed = verify_pack(packet, plan_sha256=digest((packet / "plan.json").read_bytes()))
        assert replayed == saved and saved["exit_code"] == int(variant != "complete")
        assert saved["counts"]["expected"] == 8
        if count:
            assert saved["counts"][count] == 1
    original = (directory / "complete" / "report.json").read_bytes()
    assert main(["referral-review", "demo", "--out", str(directory)]) == 2
    assert (directory / "complete" / "report.json").read_bytes() == original
    assert "No service or human review was performed" in capsys.readouterr().out
