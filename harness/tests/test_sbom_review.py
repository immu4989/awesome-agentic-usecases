"""Independent scope, graph and evidence-replay tests for the native SBOM receiver."""

from copy import deepcopy
import hashlib
import json
import socket
import subprocess
import urllib.request

import pytest

from aau_harness.sbom_review import create_pack, main, review, verify_pack


LIMIT = 2_000_000
ROOT_PURL = "pkg:generic/synthetic-product@1.0"
LEAF_PURL = "pkg:generic/synthetic-library@2.0?arch=x86_64"
DIGEST = "ab" * 32
MEMBERS = {"plan.json", "source.cdx.json", "report.json", "review.html", "manifest.json"}


def raw(value):
    return (json.dumps(value, indent=2) + "\n").encode()


def sha(value):
    return hashlib.sha256(value).hexdigest()


def plan():
    return {
        "plan_version": "aau-sbom-review-plan/1.0",
        "profile": "cyclonedx-1.7-receiver-scope/1.0",
        "expected_root": {"name": "synthetic-product", "version": "1.0", "purl": ROOT_PURL,
                          "sha256": DIGEST},
        "accepted_lifecycle_phases": ["post-build"],
        "as_of": "2026-12-11T12:00:00Z",
        "max_age_seconds": 86400,
        "required_component_purls": [LEAF_PURL],
        "dependency_policy": "explicit-direct-lists",
    }


def source():
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.7",
        "metadata": {
            "timestamp": "2026-12-11T11:00:00Z",
            "lifecycles": [{"phase": "post-build"}],
            "component": {"type": "application", "bom-ref": "root", "name": "synthetic-product",
                          "version": "1.0", "purl": ROOT_PURL,
                          "hashes": [{"alg": "SHA-256", "content": DIGEST}]},
        },
        "components": [{"type": "library", "bom-ref": "leaf", "name": "synthetic-library",
                        "version": "2.0", "purl": LEAF_PURL}],
        "dependencies": [{"ref": "root", "dependsOn": ["leaf"]}, {"ref": "leaf", "dependsOn": []}],
    }


def check(receiving_plan=None, document=None):
    control = raw(plan() if receiving_plan is None else receiving_plan)
    return review(control, raw(source() if document is None else document), plan_sha256=sha(control))


def codes(report):
    return {item["code"] for item in report["findings"]}


def test_minimal_native_bom_without_document_version_or_serial_is_a_clean_control():
    report = check()
    assert report["exit_code"] == 0
    assert report["status"] == "no_diagnostic_tripwires"
    for field in ("security_decision", "software_identity", "inventory_completeness",
                  "signature_validation", "minimum_elements_conformance"):
        assert report[field] == "not_assessed"


def test_bom_document_version_is_not_the_root_component_version():
    document = source()
    document["version"] = 7
    assert check(document=document)["exit_code"] == 0
    document["metadata"]["component"]["version"] = "7"
    assert check(document=document)["exit_code"] == 1


@pytest.mark.parametrize("field,value", [("name", "different"), ("version", "2.0"),
                                         ("purl", ROOT_PURL + "?arch=x86_64")])
def test_wrong_root_cannot_be_replaced_by_a_matching_child(field, value):
    document = source()
    matching_child = deepcopy(document["metadata"]["component"])
    matching_child["bom-ref"] = "decoy"
    document["components"].append(matching_child)
    document["dependencies"].append({"ref": "decoy", "dependsOn": []})
    document["metadata"]["component"][field] = value
    assert check(document=document)["exit_code"] == 1


def test_null_optional_root_constraints_do_not_require_source_values_to_be_absent():
    control = plan()
    control["expected_root"]["purl"] = control["expected_root"]["sha256"] = None
    assert check(control)["exit_code"] == 0
    document = source()
    del document["metadata"]["component"]["purl"]
    del document["metadata"]["component"]["hashes"]
    assert check(control, document)["exit_code"] == 0


@pytest.mark.parametrize("hashes,expected", [
    ([{"alg": "SHA-256", "content": DIGEST.upper()}], 0),
    ([{"alg": "SHA-256", "content": "cd" * 32}], 1),
    ([{"alg": "SHA-256", "content": "ab" * 16}], 1),
    ([{"alg": "sha256", "content": DIGEST}], 1),
    ([{"alg": "SHA-256", "content": DIGEST}, {"alg": "SHA-256", "content": "cd" * 32}], 1),
])
def test_root_sha256_uses_algorithm_and_digest_bytes_without_favorable_hash_selection(hashes, expected):
    document = source()
    document["metadata"]["component"]["hashes"] = hashes
    assert check(document=document)["exit_code"] == expected


def test_child_hash_does_not_satisfy_the_required_root_hash():
    document = source()
    document["components"][0]["hashes"] = document["metadata"]["component"].pop("hashes")
    assert check(document=document)["exit_code"] == 1


@pytest.mark.parametrize("lifecycles,expected", [
    ([{"phase": "post-build"}], 0),
    ([{"phase": "post-build"}, {"phase": "design"}], 1),
    ([{"name": "post-build"}], 1),
    ([{"name": "build"}], 1),
    ([], 1), (None, 1),
])
def test_lifecycle_receiving_policy_does_not_pick_only_a_favorable_or_custom_label(lifecycles, expected):
    document = source()
    document["metadata"]["lifecycles"] = lifecycles
    assert check(document=document)["exit_code"] == expected


def test_multiple_explicitly_accepted_phases_are_not_a_false_conflict():
    control, document = plan(), source()
    control["accepted_lifecycle_phases"].append("build")
    document["metadata"]["lifecycles"].append({"phase": "build"})
    assert check(control, document)["exit_code"] == 0


@pytest.mark.parametrize("timestamp,expected", [
    ("2026-12-10T12:00:00Z", 0), ("2026-12-10T11:59:59.999999999Z", 1),
    ("2026-12-11T12:00:00.000000001Z", 1), ("2026-12-11T06:00:00-05:00", 0),
    (None, 1), ("", 1), (False, 1),
])
def test_bom_freshness_uses_the_pinned_receiving_clock_without_rounding(timestamp, expected):
    document = source()
    document["metadata"]["timestamp"] = timestamp
    assert check(document=document)["exit_code"] == expected


def test_missing_creation_timestamp_is_a_receiving_gap_not_replaced_by_the_clock():
    document = source()
    del document["metadata"]["timestamp"]
    assert check(document=document)["exit_code"] == 1


@pytest.mark.parametrize("purl", [LEAF_PURL.replace("@2.0", "@3.0"), LEAF_PURL.split("?")[0],
                                  " " + LEAF_PURL, LEAF_PURL.upper()])
def test_required_component_identity_is_exact_not_a_package_range_or_alias(purl):
    document = source()
    document["components"][0]["purl"] = purl
    assert check(document=document)["exit_code"] == 1


def test_required_purls_are_a_minimum_subset_not_a_closed_world_allowlist():
    document = source()
    document["components"].append({"type": "library", "name": "extra", "bom-ref": "extra",
                                   "purl": "pkg:generic/extra@4"})
    document["dependencies"][0]["dependsOn"].append("extra")
    document["dependencies"].append({"ref": "extra", "dependsOn": []})
    assert check(document=document)["exit_code"] == 0


def test_root_purl_may_satisfy_a_required_component_but_tools_may_not():
    control = plan()
    control["required_component_purls"] = [ROOT_PURL]
    assert check(control)["exit_code"] == 0
    document = source()
    tool = document["components"].pop()
    document["metadata"]["tools"] = {"components": [tool]}
    document["dependencies"] = [{"ref": "root", "dependsOn": []}]
    assert check(document=document)["exit_code"] == 1


def test_same_purl_with_distinct_bom_refs_preserves_legitimate_instances():
    document = source()
    second = deepcopy(document["components"][0])
    second["bom-ref"] = "leaf-second-instance"
    document["components"].append(second)
    document["dependencies"][0]["dependsOn"].append(second["bom-ref"])
    document["dependencies"].append({"ref": second["bom-ref"], "dependsOn": []})
    assert check(document=document)["exit_code"] == 0


@pytest.mark.parametrize("replacement", [None, {"ref": "leaf"}, {"ref": "leaf", "dependsOn": None}])
def test_absent_or_nonexplicit_leaf_dependencies_are_not_inferred_as_empty(replacement):
    document = source()
    document["dependencies"].pop()
    if replacement is not None:
        document["dependencies"].append(replacement)
    assert check(document=document)["exit_code"] == 1


def test_nested_assemblies_do_not_silently_create_dependency_lists():
    document = source()
    leaf = document.pop("components")
    document["metadata"]["component"]["components"] = leaf
    assert check(document=document)["exit_code"] == 0
    document["dependencies"].pop()
    assert check(document=document)["exit_code"] == 1


def test_services_are_graph_subjects_and_nested_services_are_not_dependency_edges():
    document = source()
    document["services"] = [{"name": "service", "bom-ref": "service",
                              "services": [{"name": "nested", "bom-ref": "nested"}]}]
    document["dependencies"].extend([{"ref": "service", "dependsOn": ["nested"]},
                                      {"ref": "nested", "dependsOn": []}])
    document["dependencies"][0]["dependsOn"].append("service")
    assert check(document=document)["exit_code"] == 0
    document["dependencies"].pop()
    assert check(document=document)["exit_code"] == 1


@pytest.mark.parametrize("collision_scope", ["component", "service", "tool", "composition"])
def test_global_bom_ref_collisions_cannot_be_resolved_by_selecting_a_favorable_role(collision_scope):
    document = source()
    if collision_scope == "component":
        document["components"].append(deepcopy(document["components"][0]))
    elif collision_scope == "service":
        document["services"] = [{"name": "collision", "bom-ref": "leaf"}]
    elif collision_scope == "tool":
        document["metadata"]["tools"] = {"components": [deepcopy(document["components"][0])]}
    else:
        document["compositions"] = [{"bom-ref": "leaf", "aggregate": "complete", "assemblies": ["root"]}]
    assert check(document=document)["exit_code"] == 1


def test_duplicate_graph_rows_are_not_overwritten_or_union_merged():
    document = source()
    document["dependencies"].append({"ref": "root", "dependsOn": []})
    report = check(document=document)
    assert report["exit_code"] == 1
    assert len(report["graph_rows"]) == 3
    assert len(report["edges"]) == 1
    assert "graph_node_ambiguous" in {item.get("dependency_state") for item in report["inventory"]}


def test_graph_census_distinguishes_absent_bare_and_explicit_leaf_without_defaulting():
    document = source()
    report = check(document=document)
    assert report["graph_rows"][1]["direct_list_state"] == "declared_leaf"
    del document["dependencies"][1]["dependsOn"]
    report = check(document=document)
    assert report["graph_rows"][1]["direct_list_state"] == "list_not_explicit"
    document["dependencies"].pop()
    report = check(document=document)
    assert "graph_node_absent" in {item.get("dependency_state") for item in report["inventory"]}


def test_valid_cycles_terminate_without_automatically_failing_the_receiving_policy():
    document = source()
    document["dependencies"][1]["dependsOn"] = ["root"]
    report = check(document=document)
    assert report["exit_code"] == 0
    witness = report["graph"]["cycle_witness"]
    assert witness[0] == witness[-1]
    assert set(witness) == {"root", "leaf"}


@pytest.mark.parametrize("target", ["missing-local-component", "urn:cdx:00000000-0000-0000-0000-000000000000/1#leaf"])
def test_unresolved_graph_targets_are_not_assumed_to_exist_or_fetched(target):
    document = source()
    document["dependencies"][0]["dependsOn"].append(target)
    assert check(document=document)["exit_code"] == 1


def test_provides_is_not_a_substitute_for_an_explicit_dependency_list():
    document = source()
    document["dependencies"][0] = {"ref": "root", "provides": ["leaf"]}
    assert check(document=document)["exit_code"] == 1
    document["dependencies"][0]["dependsOn"] = ["leaf"]
    report = check(document=document)
    assert report["exit_code"] == 0
    assert len(report["edges"]) == 2
    assert {edge["kind"] for edge in report["edges"]} == {"dependsOn", "provides"}


def test_provided_component_does_not_become_a_reachable_runtime_dependency():
    document = source()
    document["dependencies"][0] = {"ref": "root", "dependsOn": [], "provides": ["leaf"]}
    report = check(document=document)
    assert report["exit_code"] == 0
    assert report["graph"]["reachable_subject_refs"] == ["root"]
    assert len(report["edges"]) == 1
    assert report["edges"][0]["kind"] == "provides"


def test_global_relationship_budget_includes_composition_scope_references():
    document = source()
    document["dependencies"] = [{"ref": "root", "dependsOn": [f"missing-{index}" for index in range(5000)]}]
    document["compositions"] = [{"aggregate": "complete", "assemblies": ["root"]}]
    with pytest.raises(ValueError):
        check(document=document)


@pytest.mark.parametrize("scope", ["assemblies", "dependencies"])
def test_root_complete_composition_does_not_fill_missing_child_graph_evidence(scope):
    document = source()
    document["compositions"] = [{"aggregate": "complete", scope: ["root"]}]
    assert check(document=document)["exit_code"] == 0
    document["dependencies"].pop()
    assert check(document=document)["exit_code"] == 1


def test_every_composition_claim_remains_visible_instead_of_selecting_the_best_claim():
    document = source()
    document["compositions"] = [
        {"aggregate": "complete", "dependencies": ["root"]},
        {"aggregate": "incomplete", "dependencies": ["root"]},
        {"aggregate": "unknown", "assemblies": ["leaf"]},
    ]
    report = check(document=document)
    assert len(report["compositions"]) == 3
    assert report["exit_code"] == 1
    assert report["inventory_completeness"] == "not_assessed"


def test_signature_presence_never_becomes_verified_authorship_or_compliance():
    document = source()
    document["signature"] = {"algorithm": "HS256", "value": "synthetic-not-a-verified-signature"}
    report = check(document=document)
    assert report["signature_validation"] == "not_assessed"
    assert report["minimum_elements_conformance"] == "not_assessed"
    assert report["software_identity"] == "not_assessed"


@pytest.mark.parametrize("field", ["components", "dependencies", "compositions"])
@pytest.mark.parametrize("value", [None, {}, False])
def test_malformed_inventory_containers_are_visible_diagnostics_not_silently_empty(field, value):
    document = source()
    document[field] = value
    assert check(document=document)["exit_code"] == 1


def test_collection_budgets_are_global_and_never_silently_truncate_occurrences():
    document = source()
    document["components"] = [{"type": "library", "name": "item", "bom-ref": f"c-{index}"}
                               for index in range(999)]
    assert len(check(document=document)["inventory"]) == 1000
    document["components"].append({"type": "library", "name": "over-limit", "bom-ref": "overflow"})
    with pytest.raises(ValueError):
        check(document=document)

    document = source()
    document["dependencies"] = [{"ref": "root", "dependsOn": []} for _ in range(2000)]
    assert len(check(document=document)["graph_rows"]) == 2000
    document["dependencies"].append({"ref": "root", "dependsOn": []})
    with pytest.raises(ValueError):
        check(document=document)

    document = source()
    document["dependencies"] = [{"ref": "root", "dependsOn": [f"missing-{index}" for index in range(2500)],
                                  "provides": [f"provided-{index}" for index in range(2500)]}]
    assert len(check(document=document)["edges"]) == 5000
    document["dependencies"][0]["provides"].append("over-limit")
    with pytest.raises(ValueError):
        check(document=document)

    document = source()
    document["compositions"] = [{"aggregate": "complete", "assemblies": ["root"]} for _ in range(500)]
    assert len(check(document=document)["compositions"]) == 500
    document["compositions"].append({"aggregate": "complete"})
    with pytest.raises(ValueError):
        check(document=document)


def test_required_component_subset_budget_is_checked_before_source_assessment():
    control = plan()
    control["required_component_purls"] = [f"pkg:generic/expected-{index}@1" for index in range(500)]
    assert len(check(control)["required_components"]) == 500
    control["required_component_purls"].append("pkg:generic/expected-overflow@1")
    with pytest.raises(ValueError):
        check(control)


@pytest.mark.parametrize("member", sorted(MEMBERS))
def test_each_packet_member_is_bound_even_after_manifest_hashes_are_repaired(tmp_path, member):
    control, packet = raw(plan()), tmp_path / "packet"
    create_pack(control, raw(source()), packet, plan_sha256=sha(control))
    target = packet / member
    target.write_bytes(target.read_bytes() + b"\n")
    if member != "manifest.json":
        manifest = json.loads((packet / "manifest.json").read_bytes())
        manifest["files_sha256"][member] = sha(target.read_bytes())
        (packet / "manifest.json").write_bytes(raw(manifest))
    with pytest.raises(ValueError):
        verify_pack(packet, plan_sha256=sha(control))


def test_five_member_packet_preserves_original_bytes_and_requires_independent_plan_pin(tmp_path):
    control, document, packet = raw(plan()) + b"\n", raw(source()) + b"\n", tmp_path / "packet"
    report = create_pack(control, document, packet, plan_sha256=sha(control))
    assert {item.name for item in packet.iterdir()} == MEMBERS
    assert (packet / "plan.json").read_bytes() == control
    assert (packet / "source.cdx.json").read_bytes() == document
    assert report["source_sha256"] == sha(document)
    assert verify_pack(packet, plan_sha256=sha(control)) == report
    with pytest.raises(ValueError):
        verify_pack(packet, plan_sha256="0" * 64)


@pytest.mark.parametrize("extra", ["unlisted.json", "directory", "source-symlink"])
def test_unlisted_or_symbolic_packet_entries_are_not_accepted(tmp_path, extra):
    control, packet = raw(plan()), tmp_path / "packet"
    create_pack(control, raw(source()), packet, plan_sha256=sha(control))
    if extra == "directory":
        (packet / extra).mkdir()
    elif extra == "source-symlink":
        (packet / "source.cdx.json").rename(tmp_path / "held.json")
        (packet / "source.cdx.json").symlink_to(tmp_path / "held.json")
    else:
        (packet / extra).write_text("{}")
    with pytest.raises(ValueError):
        verify_pack(packet, plan_sha256=sha(control))


@pytest.mark.parametrize("key,value", [
    ("max_age_seconds", True), ("max_age_seconds", -1), ("max_age_seconds", 315360001),
    ("as_of", "2026-12-11T06:00:00-06:00"), ("accepted_lifecycle_phases", []),
    ("accepted_lifecycle_phases", ["post-build", "post-build"]),
    ("accepted_lifecycle_phases", ["production"]),
    ("dependency_policy", "assume-leaves"),
    ("required_component_purls", [LEAF_PURL, LEAF_PURL]),
])
def test_invalid_receiving_policies_fail_before_assessment(key, value):
    control = plan()
    control[key] = value
    with pytest.raises(ValueError):
        check(control)


@pytest.mark.parametrize("source_bytes", [b"", b"[]", b"null", b"{\"a\":1,\"a\":2}",
                                         b"{\"x\":NaN}", b"\xff", raw({"bomFormat": "SPDX"})])
def test_invalid_json_or_unsupported_format_does_not_leave_a_partial_packet(tmp_path, source_bytes):
    control, packet = raw(plan()), tmp_path / "rejected"
    with pytest.raises(ValueError):
        create_pack(control, source_bytes, packet, plan_sha256=sha(control))
    assert not packet.exists()


def test_original_source_byte_limit_is_inclusive_and_never_truncates_whitespace(tmp_path):
    control, document = raw(plan()), raw(source())
    exact = document + b" " * (LIMIT - len(document))
    assert review(control, exact, plan_sha256=sha(control))["exit_code"] == 0
    with pytest.raises(ValueError):
        create_pack(control, exact + b" ", tmp_path / "rejected", plan_sha256=sha(control))
    assert not (tmp_path / "rejected").exists()


def test_raw_private_metadata_stays_in_source_and_html_identifiers_are_escaped(tmp_path):
    control, document = plan(), source()
    canary, name = "PRIVATE-SBOM-NARRATIVE-3819", "<script>alert('label')</script>"
    control["expected_root"]["name"] = document["metadata"]["component"]["name"] = name
    document["metadata"]["component"]["description"] = canary
    document["metadata"]["component"]["properties"] = [{"name": "private", "value": canary}]
    document["metadata"]["component"]["externalReferences"] = [{"type": "other", "url": "https://example.invalid/" + canary}]
    control_bytes, packet = raw(control), tmp_path / "packet"
    create_pack(control_bytes, raw(document), packet, plan_sha256=sha(control_bytes))
    html = (packet / "review.html").read_text()
    assert canary not in html and name not in html
    assert "&lt;script&gt;" in html and "<script" not in html
    assert canary in (packet / "source.cdx.json").read_text()


def test_review_and_replay_do_not_fetch_external_links_or_execute_tools(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("SBOM receiver attempted network or external execution")

    for owner, name in ((socket, "socket"), (socket, "create_connection"), (urllib.request, "urlopen"),
                        (subprocess, "Popen"), (subprocess, "run")):
        monkeypatch.setattr(owner, name, forbidden)
    control, document, packet = raw(plan()), source(), tmp_path / "packet"
    document["externalReferences"] = [{"type": "bom", "url": "https://example.invalid/do-not-fetch"}]
    create_pack(control, raw(document), packet, plan_sha256=sha(control))
    verify_pack(packet, plan_sha256=sha(control))


def test_cli_has_zero_one_two_outcomes_without_overwriting_existing_evidence(tmp_path):
    control_path, source_path, packet = tmp_path / "plan.json", tmp_path / "source.json", tmp_path / "packet"
    control_path.write_bytes(raw(plan()))
    source_path.write_bytes(raw(source()))
    pin = sha(control_path.read_bytes())
    args = ["create", str(control_path), str(source_path), "--out", str(packet), "--plan-sha256", pin]
    assert main(args) == 0
    before = {item.name: item.read_bytes() for item in packet.iterdir()}
    assert main(args) == 2
    assert before == {item.name: item.read_bytes() for item in packet.iterdir()}
    assert main(["verify", str(packet), "--plan-sha256", pin]) == 0
    document = source()
    document["metadata"]["component"]["version"] = "wrong-version"
    source_path.write_bytes(raw(document))
    args[args.index("--out") + 1] = str(tmp_path / "review-required")
    assert main(args) == 1
    source_path.write_bytes(b"not-json")
    args[args.index("--out") + 1] = str(tmp_path / "invalid")
    assert main(args) == 2
    assert not (tmp_path / "invalid").exists()
