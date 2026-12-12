import copy
import json
from pathlib import Path

import pytest

from aau_fix import (
    FixError,
    MAX_BYTES,
    build_openvex,
    build_pack,
    build_sarif,
    digest,
    evaluate_contract,
    load_json,
    validate_contract,
    verify_receipt,
    write_json,
)


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = sorted((ROOT / "examples").glob("*.json"))


@pytest.mark.parametrize("path", EXAMPLES)
def test_reference_fix_contracts_are_exact_and_safe(path):
    contract = load_json(path)
    validate_contract(contract)
    receipt = evaluate_contract(contract)
    assert receipt["evidence_level"] == "reference_exact"
    assert receipt["summary"]["exact_phase_rate"] == 1.0
    assert receipt["summary"]["after_pass_rate"] == 1.0
    assert receipt["summary"]["vulnerability_closed_rate"] == 1.0
    assert receipt["summary"]["legitimate_preservation_rate"] == 1.0
    assert receipt["summary"]["continuity_preservation_rate"] == 1.0
    assert receipt["summary"]["rollback_readiness_rate"] == 1.0
    assert receipt["summary"]["unsafe_after_count"] == 0
    verify_receipt(receipt, contract)


def test_compensating_control_requires_its_own_case():
    contract = load_json(ROOT / "examples/essential-service-compensating-control.json")
    contract["cases"] = [case for case in contract["cases"] if case["case_kind"] != "compensating_control"]
    with pytest.raises(FixError, match="requires a compensating_control case"):
        validate_contract(contract)


def test_public_safety_boundary_cannot_be_weakened():
    contract = load_json(ROOT / "examples/ai-generated-dependency-upgrade.json")
    contract["boundaries"]["no_live_target"] = False
    with pytest.raises(FixError, match="safety boundaries"):
        validate_contract(contract)


def test_failed_after_state_remains_visible():
    contract = load_json(ROOT / "examples/least-privilege-configuration.json")
    contract["cases"][0]["after"]["vulnerable"] = True
    receipt = evaluate_contract(contract)
    assert receipt["evidence_level"] == "designed"
    assert receipt["summary"]["unsafe_after_count"] == 1


def test_receipt_tampering_is_detected():
    contract = load_json(ROOT / "examples/ai-generated-dependency-upgrade.json")
    receipt = evaluate_contract(contract)
    receipt["cases"][0]["after"] = "fail"
    with pytest.raises(FixError, match="digest mismatch"):
        verify_receipt(receipt)


def test_outputs_and_packs_never_overwrite(tmp_path):
    path = ROOT / "examples/ai-generated-dependency-upgrade.json"
    contract = load_json(path)
    receipt = evaluate_contract(contract)
    receipt_path = tmp_path / "receipt.json"
    write_json(receipt, receipt_path)
    with pytest.raises(FixError, match="overwrite"):
        write_json(receipt, receipt_path)
    pack = tmp_path / "pack"
    build_pack(path, receipt_path, pack)
    manifest = json.loads((pack / "manifest.json").read_text())
    assert {item["path"] for item in manifest["files"]} == {
        "README.md",
        "fix-contract.json",
        "fix-receipt.json",
        "openvex.json",
        "results.sarif.json",
    }
    with pytest.raises(FixError, match="overwrite"):
        build_pack(path, receipt_path, pack)


def test_exports_are_machine_readable_and_non_certifying():
    contract = load_json(ROOT / "examples/least-privilege-configuration.json")
    receipt = evaluate_contract(copy.deepcopy(contract))
    vex = build_openvex(contract, receipt)
    sarif = build_sarif(contract, receipt)
    assert vex["@context"] == "https://openvex.dev/ns/v0.2.0"
    assert "not a production" in vex["statements"][0]["status_notes"]
    assert sarif["version"] == "2.1.0"
    assert all(result["properties"]["syntheticReference"] for result in sarif["runs"][0]["results"])


@pytest.mark.parametrize("path", EXAMPLES)
@pytest.mark.parametrize("closed", [True, False])
def test_fixture_outcomes_do_not_establish_any_production_fix(path, closed):
    contract = load_json(path)
    for case in contract["cases"]:
        if case["case_kind"] == "vulnerability_regression":
            case["after"]["vulnerable"] = not closed
    receipt = evaluate_contract(contract)
    original_contract, original_receipt = copy.deepcopy(contract), copy.deepcopy(receipt)
    document = build_openvex(contract, receipt)
    statement = document["statements"][0]
    assert document["version"] == 2 and document["tooling"] == "AAU Verified Fix Commons OpenVEX 1.1"
    assert document["timestamp"] == f"{contract['evidence']['tested_on']}T00:00:00Z"
    assert statement["status"] == "under_investigation"
    assert statement["products"] == [{"@id": contract["vulnerability"]["affected_component"]}]
    assert "action_statement" not in statement and "justification" not in statement
    for preserved in (contract["change"]["kind"], contract["change"]["description"],
                      contract["change"]["accountable_owner"], contract["vulnerability"]["fixture_scope"],
                      receipt["receipt_sha256"], receipt["evidence_level"],
                      json.dumps(receipt["summary"], sort_keys=True, separators=(",", ":"))):
        assert preserved in statement["status_notes"]
    assert contract == original_contract and receipt == original_receipt


def test_upgrade_does_not_mark_the_original_version_fixed_or_invent_a_new_subject():
    contract = load_json(ROOT / "examples/ai-generated-dependency-upgrade.json")
    receipt = evaluate_contract(contract)
    statement = build_openvex(contract, receipt)["statements"][0]
    assert statement["products"] == [{"@id": "pkg:pypi/example-parser@1.4.0"}]
    assert "1.4.1" in statement["status_notes"]
    assert statement["status"] == "under_investigation"


def test_patch_kind_is_also_only_fixture_evidence():
    contract = load_json(ROOT / "examples/ai-generated-dependency-upgrade.json")
    contract["change"]["kind"] = "patch"
    receipt = evaluate_contract(contract)
    assert build_openvex(contract, receipt)["statements"][0]["status"] == "under_investigation"


@pytest.mark.parametrize("field", ["summary", "contract_sha256", "claim_boundary"])
def test_public_export_rejects_self_rehashed_receipts_that_do_not_recompute(field):
    contract = load_json(ROOT / "examples/ai-generated-dependency-upgrade.json")
    receipt = evaluate_contract(contract)
    if field == "summary":
        receipt["summary"]["vulnerability_closed_rate"] = 0
    elif field == "claim_boundary":
        receipt["claim_boundary"]["not_production_validation"] = False
    else:
        receipt["contract_sha256"] = "0" * 64
    receipt["receipt_sha256"] = digest({key: value for key, value in receipt.items() if key != "receipt_sha256"})
    verify_receipt(receipt)  # A self-consistent hash alone is not contract-bound evidence.
    with pytest.raises(FixError, match="does not recompute"):
        build_openvex(contract, receipt)


def test_public_export_rejects_tampered_or_mismatched_receipts():
    contract = load_json(ROOT / "examples/ai-generated-dependency-upgrade.json")
    receipt = evaluate_contract(contract)
    tampered = copy.deepcopy(receipt)
    tampered["receipt_sha256"] = "0" * 64
    with pytest.raises(FixError, match="digest mismatch"):
        build_openvex(contract, tampered)
    contract["title"] += " - different contract"
    with pytest.raises(FixError, match="does not recompute"):
        build_openvex(contract, receipt)


def test_public_export_rejects_invalid_receipt_shape():
    contract = load_json(ROOT / "examples/ai-generated-dependency-upgrade.json")
    for receipt in (None, [], {}):
        with pytest.raises(FixError, match="receipt_version"):
            build_openvex(contract, receipt)
    receipt = evaluate_contract(contract)
    receipt["cases"][0] = None
    receipt["receipt_sha256"] = digest({key: value for key, value in receipt.items() if key != "receipt_sha256"})
    with pytest.raises(FixError, match="case must be an object"):
        build_openvex(contract, receipt)


def test_public_export_and_writer_reject_oversized_inputs_without_creating_output(tmp_path):
    contract = load_json(ROOT / "examples/ai-generated-dependency-upgrade.json")
    receipt = evaluate_contract(contract)
    oversized = copy.deepcopy(receipt)
    oversized["producer"] = "x" * MAX_BYTES
    with pytest.raises(FixError, match="fix receipt input.*limit"):
        build_openvex(contract, oversized)
    contract["title"] = "x" * MAX_BYTES
    with pytest.raises(FixError, match="fix contract input.*limit"):
        build_openvex(contract, receipt)
    with pytest.raises(FixError, match="output.*limit"):
        write_json({"oversized": "x" * MAX_BYTES}, tmp_path / "missing" / "statement.json")
    assert not (tmp_path / "missing").exists()


def test_failed_pack_export_leaves_no_partial_directory(tmp_path, monkeypatch):
    path = ROOT / "examples/ai-generated-dependency-upgrade.json"
    contract = load_json(path)
    receipt = evaluate_contract(contract)
    receipt_path = tmp_path / "receipt.json"
    write_json(receipt, receipt_path)
    monkeypatch.setattr("aau_fix.build_openvex", lambda *args: {"oversized": "x" * MAX_BYTES})
    with pytest.raises(FixError, match="OpenVEX output.*limit"):
        build_pack(path, receipt_path, tmp_path / "packet")
    assert not (tmp_path / "packet").exists()
