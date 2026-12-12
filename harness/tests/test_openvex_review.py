"""Independent receiving-plan, census, freshness and replay tests for OpenVEX."""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import json
import socket
import subprocess
import urllib.request

import pytest

from aau_harness.openvex_review import create_pack, main, review, verify_pack


LIMIT = 2_000_000
PRODUCT = "pkg:generic/receiver-fixture@1.0?arch=x86_64"
VULNERABILITY = "AAU-SYNTHETIC-VULNERABILITY-1"
MEMBERS = {"plan.json", "source.openvex.json", "report.json", "review.html", "manifest.json"}


def raw(value):
    return (json.dumps(value, indent=2) + "\n").encode()


def sha(value):
    return hashlib.sha256(value).hexdigest()


def plan():
    return {
        "plan_version": "aau-openvex-review-plan/1.0",
        "profile": "openvex-0.2.0-receiver-census/1.0",
        "as_of": "2026-12-11T12:00:00Z",
        "max_age_seconds": 86400,
        "expected_document_id": "https://example.invalid/synthetic-vex/1",
        "expected_author": "Synthetic issuer declaration",
        "subjects": [{"product_id": PRODUCT, "vulnerability_name": VULNERABILITY}],
    }


def source(status="under_investigation"):
    statement = {"vulnerability": {"name": VULNERABILITY}, "products": [{"@id": PRODUCT}], "status": status}
    if status == "affected":
        statement["action_statement"] = "Synthetic handling declaration; not deployment permission."
    if status == "not_affected":
        statement["justification"] = "component_not_present"
    return {
        "@context": "https://openvex.dev/ns/v0.2.0",
        "@id": "https://example.invalid/synthetic-vex/1",
        "author": "Synthetic issuer declaration",
        "timestamp": "2026-12-11T11:00:00Z",
        "version": 2,
        "statements": [statement],
    }


def check(receiving_plan=None, document=None):
    control = raw(plan() if receiving_plan is None else receiving_plan)
    return review(control, raw(source() if document is None else document), plan_sha256=sha(control))


def codes(report):
    return {item["code"] for item in report["findings"]}


def assert_no_security_decision(report):
    for field in ("security_decision", "remediation_decision", "claim_validation"):
        assert report[field] == "not_assessed"


@pytest.mark.parametrize("status", ["affected", "not_affected", "fixed", "under_investigation"])
def test_complete_coherent_declarations_can_be_reviewed_without_becoming_verified_claims(status):
    report = check(document=source(status))
    assert report["exit_code"] == 0
    assert report["status"] == "no_diagnostic_tripwires"
    assert report["statements"][0]["declared_status"] == status
    assert report["declared_status_occurrences"][status] == 1
    assert_no_security_decision(report)


def test_absent_statement_time_inherits_document_but_not_the_receiving_clock():
    report = check()
    row = report["statements"][0]
    assert row["timestamp_source"] == "document"
    assert row["effective_timestamp"] == "2026-12-11T11:00:00Z"
    assert row["age_seconds"] == 3600
    assert row["timestamp_status"] == "fresh"


@pytest.mark.parametrize("value", [None, "", False, 0, {}, [], "not-a-date", "2026-12-11T11:00:00"])
def test_explicit_invalid_statement_time_is_never_replaced_by_valid_document_time(value):
    document = source()
    document["statements"][0]["timestamp"] = value
    report = check(document=document)
    assert report["exit_code"] == 1
    assert report["statements"][0]["timestamp_status"] == "invalid"
    assert "statement_timestamp_invalid" in codes(report)


def test_new_document_update_does_not_refresh_old_explicit_statement():
    document = source()
    document["last_updated"] = "2026-12-11T11:30:00Z"
    document["statements"][0]["timestamp"] = "2026-12-01T11:00:00Z"
    report = check(document=document)
    assert report["exit_code"] == 1
    assert report["statements"][0]["timestamp_source"] == "statement"
    assert report["statements"][0]["effective_timestamp"] == "2026-12-01T11:00:00Z"
    assert "statement_timestamp_stale" in codes(report)


@pytest.mark.parametrize("absent", [True, False])
def test_document_update_time_is_not_a_fallback_for_unavailable_assertion_time(absent):
    document = source()
    document["last_updated"] = "2026-12-11T11:30:00Z"
    if absent:
        del document["timestamp"]
    else:
        document["timestamp"] = None
    report = check(document=document)
    assert report["statements"][0]["timestamp_status"] == "invalid"
    assert "statement_timestamp_invalid" in codes(report)


@pytest.mark.parametrize("timestamp,expected", [
    ("2026-12-10T12:00:00Z", "fresh"),
    ("2026-12-10T11:59:59Z", "stale"),
    ("2026-12-11T12:00:00Z", "fresh"),
    ("2026-12-11T12:00:01Z", "future"),
    ("2026-12-11T06:00:00-05:00", "fresh"),
])
def test_freshness_has_explicit_receiving_time_and_closed_age_boundary(timestamp, expected):
    document = source()
    document["timestamp"] = timestamp
    report = check(document=document)
    assert report["statements"][0]["timestamp_status"] == expected
    assert report["exit_code"] == int(expected != "fresh")
    assert_no_security_decision(report)


def test_zero_age_limit_means_exact_receiving_instant_not_unlimited_age():
    control = plan()
    control["max_age_seconds"] = 0
    document = source()
    document["timestamp"] = control["as_of"]
    assert check(control, document)["exit_code"] == 0
    document["timestamp"] = "2026-12-11T11:59:59Z"
    assert "statement_timestamp_stale" in codes(check(control, document))


@pytest.mark.parametrize("timestamp,expected", [
    ("2026-12-10T12:00:00.000000000Z", "stale"),
    ("2026-12-10T12:00:00.000000001Z", "fresh"),
    ("2026-12-11T12:00:00.000000001Z", "fresh"),
    ("2026-12-11T12:00:00.000000002Z", "future"),
])
def test_fractional_time_is_not_rounded_across_a_freshness_boundary(timestamp, expected):
    control, document = plan(), source()
    control["as_of"] = "2026-12-11T12:00:00.000000001Z"
    document["timestamp"] = timestamp
    assert check(control, document)["statements"][0]["timestamp_status"] == expected


def test_exact_nanoseconds_preserve_staleness_when_display_seconds_lose_precision():
    control, document = plan(), source()
    control["as_of"] = "2026-12-11T12:00:00.000000001Z"
    control["max_age_seconds"] = 315360000
    boundary = datetime(2026, 12, 11, 12, tzinfo=timezone.utc) - timedelta(seconds=315360000)
    document["timestamp"] = boundary.isoformat().replace("+00:00", "Z")
    row = check(control, document)["statements"][0]
    assert row["age_nanoseconds"] == 315360000000000001
    assert row["age_seconds"] == 315360000.0  # Approximate display must not decide freshness.
    assert row["timestamp_status"] == "stale"


@pytest.mark.parametrize("timestamp", ["2026-12-11T11:00:00-00:00", "2026-12-11T11:00:60Z",
                                        "2026-12-11T11:00:00.0000000001Z"])
def test_unsupported_time_forms_do_not_become_approximately_fresh(timestamp):
    document = source()
    document["timestamp"] = timestamp
    report = check(document=document)
    assert report["exit_code"] == 1
    assert report["statements"][0]["timestamp_status"] == "invalid"


@pytest.mark.parametrize("scope,last_updated", [
    ("document", "2026-12-11T10:00:00Z"),
    ("document", "2026-12-12T12:00:00Z"),
    ("statement", "2026-12-11T10:00:00Z"),
    ("statement", "2026-12-12T12:00:00Z"),
])
def test_chronology_and_future_update_claims_cannot_silently_pass(scope, last_updated):
    document = source()
    target = document if scope == "document" else document["statements"][0]
    target["last_updated"] = last_updated
    assert check(document=document)["exit_code"] == 1


@pytest.mark.parametrize("newest_status", ["affected", "fixed"])
def test_contradictory_claims_are_not_resolved_by_favorable_latest_timestamp(newest_status):
    document = source("fixed" if newest_status == "affected" else "affected")
    newer = source(newest_status)["statements"][0]
    newer["timestamp"] = "2026-12-11T11:30:00Z"
    document["statements"].append(newer)
    report = check(document=document)
    assert report["exit_code"] == 1
    assert len(report["statements"]) == len(report["products"]) == 2
    assert report["subjects"][0]["conflicting"] is True
    assert set(report["subjects"][0]["declared_statuses"]) == {"fixed", "affected"}
    assert "conflicting_subject_statuses" in codes(report)
    assert_no_security_decision(report)


def test_identical_duplicates_remain_occurrences_not_independent_corroboration():
    document = source("fixed")
    document["statements"] *= 3
    report = check(document=document)
    assert len(report["statements"]) == len(report["products"]) == 3
    assert report["declared_status_occurrences"]["fixed"] == 3
    assert report["subjects"][0]["product_occurrences"] == 3
    assert report["subjects"][0]["conflicting"] is False
    assert_no_security_decision(report)


@pytest.mark.parametrize("replacement", [
    "pkg:generic/receiver-fixture@1.1?arch=x86_64",
    "pkg:generic/receiver-fixture@1.0?arch=arm64",
    "pkg:generic/receiver-fixture@1.0",
    PRODUCT + " ",
    PRODUCT.upper(),
])
def test_product_matching_is_exact_without_version_qualifier_or_whitespace_normalization(replacement):
    document = source("not_affected")
    document["statements"][0]["products"][0]["@id"] = replacement
    report = check(document=document)
    assert report["exit_code"] == 1
    assert report["products"][0]["product_id"] == replacement
    assert report["products"][0]["subject_index"] is None
    assert {"requested_subject_missing", "subject_outside_receiving_plan"} <= codes(report)


@pytest.mark.parametrize("supplemental_purl,expected_exit", [
    (PRODUCT, 0), ("pkg:generic/receiver-fixture@1.1?arch=x86_64", 1),
])
def test_conflicting_supplemental_purl_does_not_hide_behind_matching_primary_id(supplemental_purl, expected_exit):
    document = source()
    document["statements"][0]["products"][0]["identifiers"] = {"purl": supplemental_purl}
    report = check(document=document)
    assert report["exit_code"] == expected_exit
    assert report["products"][0]["product_id"] == PRODUCT
    assert report["products"][0]["subject_index"] == 0
    assert ("product_purl_identity_ambiguity" in codes(report)) is bool(expected_exit)


def test_well_formed_supplemental_metadata_is_visible_without_blanket_rejection_or_identity_inference():
    document = source()
    statement = document["statements"][0]
    statement["vulnerability"].update({"@id": "https://example.invalid/private-vulnerability-reference",
                                       "aliases": [VULNERABILITY, "PRIVATE-SUPPLEMENTARY-ALIAS-3851"]})
    statement["products"][0].update({
        "identifiers": {"purl": PRODUCT, "cpe23": "cpe:2.3:a:example:receiver:1.0:*:*:*:*:*:*:*"},
        "hashes": {"sha-256": "a" * 64}, "subcomponents": [],
    })
    report = check(document=document)
    assert report["exit_code"] == 0
    assert report["statements"][0]["identity_metadata"] == {"vulnerability_id": "present", "aliases": "present"}
    assert report["products"][0]["identity_metadata"] == {
        "identifiers": "present", "hashes": "present", "subcomponents": "present",
    }
    assert "PRIVATE-SUPPLEMENTARY-ALIAS-3851" not in json.dumps(report)
    assert_no_security_decision(report)


@pytest.mark.parametrize("aliases", [None, {}, "not-an-array", [None]])
def test_malformed_vulnerability_alias_container_is_not_silently_dropped(aliases):
    document = source()
    document["statements"][0]["vulnerability"]["aliases"] = aliases
    report = check(document=document)
    assert report["exit_code"] == 1
    assert report["statements"][0]["identity_metadata"]["aliases"] == "invalid"


@pytest.mark.parametrize("field", ["identifiers", "hashes"])
@pytest.mark.parametrize("value", [None, [], {"key": None}, {"key": ""}])
def test_malformed_supplemental_identity_maps_are_preserved_as_invalid_metadata(field, value):
    document = source()
    document["statements"][0]["products"][0][field] = value
    report = check(document=document)
    assert report["exit_code"] == 1
    assert report["products"][0]["identity_metadata"][field] == "invalid"


def test_vulnerability_alias_does_not_replace_the_requested_primary_name():
    document = source("fixed")
    document["statements"][0]["vulnerability"] = {"name": "DIFFERENT-PRIMARY", "aliases": [VULNERABILITY]}
    report = check(document=document)
    assert "requested_subject_missing" in codes(report)
    assert report["products"][0]["vulnerability_name"] == "DIFFERENT-PRIMARY"


@pytest.mark.parametrize("product", [
    {"identifiers": {"purl": PRODUCT}},
    {"hashes": {"sha-256": "a" * 64}},
    {"@id": "pkg:generic/parent@1", "subcomponents": [{"@id": PRODUCT}]},
])
def test_unresolved_product_addressing_does_not_satisfy_the_exact_subject(product):
    document = source()
    document["statements"][0]["products"] = [product]
    report = check(document=document)
    assert report["exit_code"] == 1
    assert report["subjects"][0]["missing"] is True


def test_productless_statement_does_not_borrow_an_unplanned_encapsulating_subject():
    document = source()
    del document["statements"][0]["products"]
    document["products"] = [{"@id": PRODUCT}]
    report = check(document=document)
    assert report["exit_code"] == 1
    assert "requested_subject_missing" in codes(report)


def test_extra_product_on_matching_statement_stays_visible():
    document = source()
    document["statements"][0]["products"].append({"@id": "pkg:generic/unplanned@9"})
    report = check(document=document)
    assert report["exit_code"] == 1
    assert len(report["products"]) == 2
    assert report["subjects"][0]["missing"] is False
    assert [item["subject_index"] for item in report["products"]] == [0, None]
    assert "subject_outside_receiving_plan" in codes(report)


@pytest.mark.parametrize("statements", [[], None, False, {}, [None], [False], [{}]])
def test_missing_or_malformed_statements_cannot_look_like_complete_clearance(statements):
    document = source()
    document["statements"] = statements
    report = check(document=document)
    assert report["exit_code"] == 1
    assert "requested_subject_missing" in codes(report)
    if isinstance(statements, list):
        assert len(report["statements"]) == len(statements)
    assert_no_security_decision(report)


@pytest.mark.parametrize("status", [None, False, 0, {}, [], "", "resolved", "FIXED"])
def test_unknown_status_declarations_are_retained_as_unknown(status):
    document = source()
    document["statements"][0]["status"] = status
    report = check(document=document)
    assert report["exit_code"] == 1
    assert report["statements"][0]["declared_status"] == "unknown"
    assert "status_invalid" in codes(report)


@pytest.mark.parametrize("value", [None, "", "  ", False, {}, []])
def test_affected_status_requires_nonempty_action_declaration(value):
    document = source("affected")
    document["statements"][0]["action_statement"] = value
    assert "affected_action_missing" in codes(check(document=document))


def test_not_affected_rationale_is_required_but_never_verified_as_true():
    document = source("not_affected")
    del document["statements"][0]["justification"]
    assert "not_affected_basis_missing" in codes(check(document=document))
    document["statements"][0]["impact_statement"] = "A declared synthetic rationale, not verified by the receiver."
    report = check(document=document)
    assert report["exit_code"] == 0
    assert_no_security_decision(report)


@pytest.mark.parametrize("field", ["expected_document_id", "expected_author"])
def test_declared_identity_comparison_is_optional_not_authentication(field):
    control = plan()
    control[field] = "different declaration"
    assert check(control)["exit_code"] == 1
    control[field] = None
    report = check(control)
    assert report["exit_code"] == 0
    assert_no_security_decision(report)


@pytest.mark.parametrize("field,value", [
    ("plan_version", "different"), ("profile", "different"),
    ("as_of", None), ("as_of", "2026-12-11"), ("as_of", "2026-12-11T12:00:00"),
    ("as_of", "2026-12-11T12:00:00+00:00"), ("as_of", "2026-02-30T12:00:00Z"),
    ("max_age_seconds", True), ("max_age_seconds", -1), ("max_age_seconds", 1.5),
    ("max_age_seconds", 315360001), ("expected_author", ""),
    ("expected_document_id", False), ("subjects", []), ("subjects", None),
])
def test_invalid_receiving_controls_are_rejected_not_silently_defaulted(field, value):
    control = plan()
    control[field] = value
    with pytest.raises(ValueError):
        check(control)


def test_duplicate_subjects_and_extra_control_fields_are_rejected():
    control = plan()
    control["subjects"] *= 2
    with pytest.raises(ValueError):
        check(control)
    control = plan()
    control["trust_issuer"] = True
    with pytest.raises(ValueError):
        check(control)


def test_plan_pin_is_independent_and_binds_original_not_normalized_bytes():
    control = raw(plan())
    for pin in ("0" * 64, sha(control + b"\n"), None, ""):
        with pytest.raises(ValueError):
            review(control, raw(source()), plan_sha256=pin)
    with pytest.raises(ValueError):
        review(control + b"\n", raw(source()), plan_sha256=sha(control))


def test_collection_limits_reject_instead_of_truncating_deliveries():
    document = source()
    document["statements"] *= 500
    assert len(check(document=document)["statements"]) == 500
    document["statements"].append(deepcopy(document["statements"][0]))
    with pytest.raises(ValueError):
        check(document=document)
    document = source()
    document["statements"][0]["products"] *= 2000
    assert len(check(document=document)["products"]) == 2000
    document["statements"][0]["products"].append({"@id": PRODUCT})
    with pytest.raises(ValueError):
        check(document=document)
    control = plan()
    control["subjects"] = [{"product_id": f"pkg:generic/p@{index}", "vulnerability_name": VULNERABILITY}
                           for index in range(500)]
    assert len(check(control)["subjects"]) == 500
    control["subjects"].append({"product_id": "pkg:generic/p@500", "vulnerability_name": VULNERABILITY})
    with pytest.raises(ValueError):
        check(control)


def test_product_budget_is_global_not_reset_for_each_statement():
    document = source()
    document["statements"][0]["products"] *= 1000
    document["statements"].append(deepcopy(document["statements"][0]))
    assert len(check(document=document)["products"]) == 2000
    document["statements"][1]["products"].append({"@id": PRODUCT})
    with pytest.raises(ValueError):
        check(document=document)


@pytest.mark.parametrize("source_bytes", [
    b"", b"[]", b"null", b"true", b"{\"version\":2,\"version\":3}",
    b"{\"number\":NaN}", b"{\"number\":Infinity}", b"\xff",
    raw({"@context": "https://example.invalid/unsupported-context"}),
])
def test_invalid_json_and_unsupported_outer_formats_fail_before_creating_a_packet(tmp_path, source_bytes):
    control = raw(plan())
    with pytest.raises(ValueError):
        create_pack(control, source_bytes, tmp_path / "rejected", plan_sha256=sha(control))
    assert not (tmp_path / "rejected").exists()


def test_source_byte_limit_counts_original_whitespace_and_no_output_is_created(tmp_path):
    control, document = raw(plan()), raw(source())
    at_limit = document + b" " * (LIMIT - len(document))
    assert review(control, at_limit, plan_sha256=sha(control))["exit_code"] == 0
    with pytest.raises(ValueError):
        create_pack(control, at_limit + b" ", tmp_path / "rejected", plan_sha256=sha(control))
    assert not (tmp_path / "rejected").exists()


def test_escaped_output_expansion_is_bounded_before_writing_any_packet(tmp_path):
    control, document = plan(), source()
    product, vulnerability = "p" + "&" * 999, "v" + "<" * 999
    control["subjects"] = [{"product_id": product, "vulnerability_name": vulnerability}]
    document["statements"][0]["products"][0]["@id"] = product
    document["statements"][0]["vulnerability"]["name"] = vulnerability
    document["statements"] *= 500
    control_bytes, source_bytes = raw(control), raw(document)
    assert len(source_bytes) < LIMIT
    with pytest.raises(ValueError):
        create_pack(control_bytes, source_bytes, tmp_path / "expanded", plan_sha256=sha(control_bytes))
    assert not (tmp_path / "expanded").exists()


def test_exact_original_bytes_are_saved_and_all_five_members_replay(tmp_path):
    control, document = raw(plan()) + b"\n", raw(source()) + b"\n"
    packet = tmp_path / "packet"
    report = create_pack(control, document, packet, plan_sha256=sha(control))
    assert {item.name for item in packet.iterdir()} == MEMBERS
    assert (packet / "plan.json").read_bytes() == control
    assert (packet / "source.openvex.json").read_bytes() == document
    assert report["source_sha256"] == sha(document)
    assert report == verify_pack(packet, plan_sha256=sha(control))
    with pytest.raises(ValueError):
        verify_pack(packet, plan_sha256="0" * 64)


@pytest.mark.parametrize("member", sorted(MEMBERS))
def test_changing_any_member_breaks_replay_even_with_repaired_manifest_hashes(tmp_path, member):
    control = raw(plan())
    packet = tmp_path / "packet"
    create_pack(control, raw(source()), packet, plan_sha256=sha(control))
    target = packet / member
    target.write_bytes(target.read_bytes() + b"\n")
    if member != "manifest.json":
        manifest = json.loads((packet / "manifest.json").read_bytes())
        manifest["files_sha256"][member] = sha(target.read_bytes())
        (packet / "manifest.json").write_bytes(raw(manifest))
    with pytest.raises(ValueError):
        verify_pack(packet, plan_sha256=sha(control))


@pytest.mark.parametrize("unexpected", ["extra.json", "extra-directory", "source-symlink"])
def test_unmanifested_entries_and_symbolic_source_are_not_followed(tmp_path, unexpected):
    control = raw(plan())
    packet = tmp_path / "packet"
    create_pack(control, raw(source()), packet, plan_sha256=sha(control))
    if unexpected == "extra-directory":
        (packet / unexpected).mkdir()
    elif unexpected == "source-symlink":
        original = packet / "source.openvex.json"
        original.rename(tmp_path / "held-source.json")
        original.symlink_to(tmp_path / "held-source.json")
    else:
        (packet / unexpected).write_text("{}")
    with pytest.raises(ValueError):
        verify_pack(packet, plan_sha256=sha(control))


@pytest.mark.parametrize("status", ["affected", "not_affected"])
def test_private_narrative_is_retained_only_in_source_and_identifiers_are_html_escaped(tmp_path, status):
    canary = "PRIVATE-NARRATIVE-CANARY-7926"
    label = "<script>alert('identifier')</script>"
    control, document = plan(), source(status)
    control["subjects"][0]["vulnerability_name"] = label
    statement = document["statements"][0]
    statement["vulnerability"] = {"name": label, "description": canary}
    statement["status_notes"] = canary
    statement["action_statement" if status == "affected" else "impact_statement"] = canary
    packet = tmp_path / "packet"
    control_bytes = raw(control)
    create_pack(control_bytes, raw(document), packet, plan_sha256=sha(control_bytes))
    html = (packet / "review.html").read_text()
    assert canary not in html
    assert label not in html
    assert "&lt;script&gt;" in html
    assert canary in (packet / "source.openvex.json").read_text()
    assert "<script" not in html and "<iframe" not in html


def test_declared_urls_actions_and_context_never_trigger_network_or_external_execution(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("receiver attempted network or subprocess execution")

    for owner, name in ((socket, "socket"), (socket, "create_connection"), (urllib.request, "urlopen"),
                        (subprocess, "Popen"), (subprocess, "run")):
        monkeypatch.setattr(owner, name, forbidden)
    control, document = raw(plan()), source("affected")
    document["statements"][0]["action_statement"] = "https://example.invalid/do-not-fetch; execute nothing"
    packet = tmp_path / "packet"
    create_pack(control, raw(document), packet, plan_sha256=sha(control))
    assert verify_pack(packet, plan_sha256=sha(control))["exit_code"] == 0


def test_module_cli_reports_bounded_exit_codes_and_never_overwrites(tmp_path, capsys):
    control_path, source_path = tmp_path / "plan.json", tmp_path / "source.json"
    control_path.write_bytes(raw(plan()))
    source_path.write_bytes(raw(source()))
    pin, packet = sha(control_path.read_bytes()), tmp_path / "packet"
    args = ["create", str(control_path), str(source_path), "--out", str(packet), "--plan-sha256", pin]
    assert main(args) == 0
    before = {item.name: item.read_bytes() for item in packet.iterdir()}
    assert main(args) == 2
    assert {item.name: item.read_bytes() for item in packet.iterdir()} == before
    assert main(["verify", str(packet), "--plan-sha256", pin]) == 0
    document = source()
    document["statements"] = []
    source_path.write_bytes(raw(document))
    args[args.index("--out") + 1] = str(tmp_path / "review-needed")
    assert main(args) == 1
    source_path.write_text("not JSON")
    args[args.index("--out") + 1] = str(tmp_path / "invalid")
    assert main(args) == 2
    assert not (tmp_path / "invalid").exists()
    assert "not assessed" in capsys.readouterr().out


@pytest.mark.parametrize("linked_input", ["plan", "source"])
def test_module_cli_does_not_follow_symbolic_input_files(tmp_path, linked_input):
    control_path, source_path = tmp_path / "plan.json", tmp_path / "source.json"
    control_bytes = raw(plan())
    control_path.write_bytes(control_bytes)
    source_path.write_bytes(raw(source()))
    target = control_path if linked_input == "plan" else source_path
    held = tmp_path / "held.json"
    target.rename(held)
    target.symlink_to(held)
    packet = tmp_path / "packet"
    assert main(["create", str(control_path), str(source_path), "--out", str(packet),
                 "--plan-sha256", sha(control_bytes)]) == 2
    assert not packet.exists()
