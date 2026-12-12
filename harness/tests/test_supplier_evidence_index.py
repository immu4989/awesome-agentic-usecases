"""Independent supplier-packet handoff regressions, not tests of supplier truth."""

from copy import deepcopy
import hashlib
import json
import socket
import subprocess
import urllib.request

import pytest

from aau_harness import openvex_review, sarif_review, sbom_review
from aau_harness.evidence_index import index_payloads, validate_request


MODULES = {"sarif-review": sarif_review, "openvex-review": openvex_review, "sbom-review": sbom_review}
SOURCES = {"sarif-review": "source.sarif", "openvex-review": "source.openvex.json", "sbom-review": "source.cdx.json"}
DECISIONS = {"sarif-review": ("security_decision",),
             "openvex-review": ("security_decision", "remediation_decision", "claim_validation"),
             "sbom-review": ("security_decision", "software_identity", "inventory_completeness",
                             "signature_validation", "minimum_elements_conformance")}


def raw(value):
    return (json.dumps(value, indent=2) + "\n").encode()


def sha(value):
    return hashlib.sha256(value).hexdigest()


def declarations(profile, failing=False):
    if profile == "sarif-review":
        plan = {"plan_version": "aau-sarif-review-plan/1.0", "profile": sarif_review.PROFILE,
                "runs": [{"run_index": 0, "tool_name": "Independent synthetic checker", "version_field": "version",
                          "tool_version": "1", "automation_id": "independent/", "expected_invocations": 1,
                          "required_rule_ids": ["SYNTHETIC-RULE"]}]}
        source = {"version": "2.1.0", "runs": [{"tool": {"driver": {
            "name": "Independent synthetic checker", "version": "1", "rules": [{"id": "SYNTHETIC-RULE"}]}},
            "automationDetails": {"id": "independent/"},
            "invocations": [{"executionSuccessful": not failing}], "results": []}]}
    elif profile == "openvex-review":
        plan = {"plan_version": "aau-openvex-review-plan/1.0", "profile": openvex_review.PROFILE,
                "as_of": "2026-12-11T12:00:00Z", "max_age_seconds": 3600,
                "expected_document_id": "urn:synthetic:independent-index", "expected_author": "Synthetic issuer",
                "subjects": [{"product_id": "pkg:generic/independent@1", "vulnerability_name": "SYNTHETIC-1"}]}
        source = {"@context": "https://openvex.dev/ns/v0.2.0", "@id": "urn:synthetic:independent-index",
                  "author": "Synthetic issuer", "version": 1, "timestamp": "2026-12-11T11:30:00Z",
                  "statements": [{"vulnerability": {"name": "SYNTHETIC-1"},
                                  "products": [{"@id": "pkg:generic/independent@1"}], "status": "fixed"}]}
        if failing:
            source["timestamp"] = "2026-12-01T11:30:00Z"
    else:
        plan = {"plan_version": "aau-sbom-review-plan/1.0", "profile": sbom_review.PROFILE,
                "expected_root": {"name": "independent", "version": "1", "purl": None, "sha256": None},
                "accepted_lifecycle_phases": ["post-build"], "as_of": "2026-12-11T12:00:00Z",
                "max_age_seconds": 3600, "required_component_purls": [], "dependency_policy": "explicit-direct-lists"}
        source = {"bomFormat": "CycloneDX", "specVersion": "1.7", "metadata": {
            "timestamp": "2026-12-11T11:30:00Z", "lifecycles": [{"phase": "post-build"}],
            "component": {"type": "application", "name": "independent", "bom-ref": "root",
                          "version": "wrong" if failing else "1"}},
            "dependencies": [{"ref": "root", "dependsOn": []}]}
    return raw(plan), raw(source)


def child(profile, failing=False, source_bytes=None):
    control, document = declarations(profile, failing)
    document = document if source_bytes is None else source_bytes
    report, files = MODULES[profile].payloads(control, document, plan_sha256=sha(control))
    return {"plan_sha256": sha(control), "source_sha256": sha(document)}, report, files


def request(items):
    return {"request_version": "aau-evidence-index-request/1.0", "purpose": "Independent synthetic receiving test",
            "items": [{"item_id": identity, "profile": profile, "purpose": "Retain declarations, not approval",
                       "controls": controls} for identity, profile, controls in items], "bindings": []}


def assess(control, files, directories):
    control_bytes = raw(control)
    return index_payloads(control_bytes, files, directories, request_sha256=sha(control_bytes))


def delivered(profile, failing=False):
    controls, native, members = child(profile, failing)
    return request([("supplier", profile, controls)]), native, {"supplier/" + name: data for name, data in members.items()}


def test_mixed_native_outcomes_stay_separate_from_successful_delivery_verification():
    items, files, originals = [], {}, []
    for index, (profile, failing) in enumerate((("sarif-review", True), ("openvex-review", False), ("sbom-review", True))):
        controls, native, members = child(profile, failing)
        identity = f"supplier-{index}"
        items.append((identity, profile, controls))
        originals.append(native)
        files.update({identity + "/" + name: data for name, data in members.items()})
    report, generated, _ = assess(request(items), files, [item[0] for item in items])
    assert report["exit_code"] == 0 and report["verified_count"] == 3
    assert report["decision_status"] == "not_assessed" and report["human_review_required"] is True
    assert [row["native_exit_code"] for row in report["items"]] == [1, 0, 1]
    for row, original in zip(report["items"], originals):
        assert row["verification_status"] == "verified"
        assert row["native_report"] == original
        assert row["native_outcome_kind"] == "supplier_diagnostic_not_approval"
        for field in DECISIONS[row["profile"]]:
            assert row["native_report"][field] == "not_assessed"
    assert all(generated["evidence/" + name] == data for name, data in files.items())


@pytest.mark.parametrize("profile", MODULES)
@pytest.mark.parametrize("failing", [False, True])
def test_native_zero_and_one_are_both_reproducible_reports_not_approval_or_corruption(profile, failing):
    control, native, files = delivered(profile, failing)
    report, _, _ = assess(control, files, ["supplier"])
    row = report["items"][0]
    assert native["exit_code"] == int(failing)
    assert report["exit_code"] == 0 and row["verification_status"] == "verified"
    assert row["native_exit_code"] == int(failing)
    assert row["native_outcome_status"] == native["status"]
    assert row["native_report"]["findings"] == native["findings"]
    assert all(row["native_report"][field] == "not_assessed" for field in DECISIONS[profile])


@pytest.mark.parametrize("profile", MODULES)
def test_wrong_nested_plan_pin_is_not_replaced_by_a_pin_from_the_delivered_packet(profile):
    control, _, files = delivered(profile)
    control["items"][0]["controls"]["plan_sha256"] = "0" * 64
    report, _, _ = assess(control, files, ["supplier"])
    assert report["exit_code"] == 1
    row = report["items"][0]
    assert row["verification_status"] == "verification_failed"
    assert row["native_report"] is None and row["native_exit_code"] is None


@pytest.mark.parametrize("profile", MODULES)
def test_valid_rebuilt_child_with_substituted_source_fails_independent_source_pin_but_retains_findings(profile):
    control, _, files = delivered(profile, failing=True)
    substituted = files["supplier/" + SOURCES[profile]] + b"\n"
    _, changed_report, rebuilt = child(profile, failing=True, source_bytes=substituted)
    files = {"supplier/" + name: data for name, data in rebuilt.items()}
    report, _, _ = assess(control, files, ["supplier"])
    row = report["items"][0]
    assert report["exit_code"] == 1 and report["verified_count"] == 0
    assert row["verification_status"] == "receiver_controls_not_matched"
    assert row["native_report"] == changed_report and row["native_exit_code"] == 1


@pytest.mark.parametrize("profile", MODULES)
@pytest.mark.parametrize("member_role", ["source", "report"])
def test_mutated_source_or_report_is_not_repaired_by_rehashing_the_child_manifest(profile, member_role):
    control, _, files = delivered(profile)
    member = SOURCES[profile] if member_role == "source" else "report.json"
    files["supplier/" + member] += b"\n"
    manifest = json.loads(files["supplier/manifest.json"])
    manifest["files_sha256"][member] = sha(files["supplier/" + member])
    files["supplier/manifest.json"] = raw(manifest)
    report, generated, _ = assess(control, files, ["supplier"])
    assert report["items"][0]["verification_status"] == "verification_failed"
    assert report["items"][0]["native_report"] is None
    assert generated["evidence/supplier/" + member] == files["supplier/" + member]


@pytest.mark.parametrize("profile", MODULES)
def test_missing_requested_profile_is_not_satisfied_by_another_valid_profile(profile):
    other = next(candidate for candidate in MODULES if candidate != profile)
    required_controls, _, _ = child(profile)
    other_controls, _, members = child(other)
    control = request([("required", profile, required_controls), ("different", other, other_controls)])
    report, _, _ = assess(control, {"different/" + name: value for name, value in members.items()}, ["different"])
    assert report["exit_code"] == 1 and report["missing_count"] == 1
    assert report["items"][0]["verification_status"] == "missing"
    assert report["items"][1]["verification_status"] == "verified"


@pytest.mark.parametrize("profile", MODULES)
def test_valid_packet_from_wrong_profile_cannot_choose_its_own_verifier(profile):
    other = next(candidate for candidate in MODULES if candidate != profile)
    control, _, _ = delivered(profile)
    _, _, members = child(other)
    report, _, _ = assess(control, {"supplier/" + name: value for name, value in members.items()}, ["supplier"])
    assert report["exit_code"] == 1
    assert report["items"][0]["verification_status"] == "verification_failed"


@pytest.mark.parametrize("profile", MODULES)
@pytest.mark.parametrize("defect", ["missing-source", "bad-source", "extra-control"])
def test_supplier_control_contract_requires_exact_source_pin_before_reading_delivery(profile, defect):
    control, _, _ = delivered(profile)
    controls = control["items"][0]["controls"]
    if defect == "missing-source":
        del controls["source_sha256"]
    elif defect == "bad-source":
        controls["source_sha256"] = "not-a-hash"
    else:
        controls["accept_any_source"] = True
    request_bytes = raw(control)
    with pytest.raises(ValueError):
        validate_request(request_bytes, sha(request_bytes))


@pytest.mark.parametrize("profile", MODULES)
def test_source_bindings_are_exact_bytes_and_are_not_plan_bindings(profile):
    controls, _, members = child(profile)
    source_bytes = members[SOURCES[profile]] + b"\n"
    second_controls, _, second_members = child(profile, source_bytes=source_bytes)
    control = request([("first", profile, controls), ("second", profile, second_controls)])
    control["bindings"] = [{"left": {"item_id": "first", "role": role},
                            "right": {"item_id": "second", "role": role}} for role in ("plan", "source")]
    files = {"first/" + name: data for name, data in members.items()}
    files.update({"second/" + name: data for name, data in second_members.items()})
    report, _, _ = assess(control, files, ["first", "second"])
    assert report["verified_count"] == 2 and report["exit_code"] == 1
    assert [binding["status"] for binding in report["bindings"]] == ["matched", "mismatched"]
    control["items"][1]["controls"]["source_sha256"] = controls["source_sha256"]
    report, _, _ = assess(control, files, ["first", "second"])
    assert all(binding["status"] == "not_checked_unverified_item" for binding in report["bindings"])


def test_supplier_index_does_not_execute_native_html_or_network_instructions(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("supplier handoff attempted external execution")

    controls, _, members = child("openvex-review")
    original_files = deepcopy(members)
    for owner, name in ((socket, "socket"), (socket, "create_connection"), (urllib.request, "urlopen"),
                        (subprocess, "Popen"), (subprocess, "run")):
        monkeypatch.setattr(owner, name, forbidden)
    report, _, _ = assess(request([("supplier", "openvex-review", controls)]),
                          {"supplier/" + name: data for name, data in members.items()}, ["supplier"])
    assert report["exit_code"] == 0 and members == original_files
