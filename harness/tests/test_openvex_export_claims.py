"""Cross-exporter claim checks, independent of upstream OpenVEX format validation.

These tests compare exports to repository fixture subjects and evidence. They do not
verify a real product, supplier identity, or an operational investigation.
"""

from copy import deepcopy
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
FIX_EXAMPLES = ROOT / "verified-fix-commons/examples"
EXCHANGE_PATH = ROOT / "agent-incident-exchange/examples/reference-exchange.json"


def load_exporter(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


FIX = load_exporter("independent_fix_claims", "verified-fix-commons/aau_fix.py")
EXCHANGE = load_exporter("independent_incident_claims", "agent-incident-exchange/aau_incident_exchange.py")


def read(path):
    return json.loads(path.read_text())


def rehash(value, field):
    unsigned = {key: item for key, item in value.items() if key != field}
    value[field] = hashlib.sha256(json.dumps(unsigned, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def assert_fixture_subjects(document, expected_subjects):
    """Repository claim oracle, deliberately not a general OpenVEX validator."""
    assert document["version"] == 2
    assert document["tooling"].endswith("OpenVEX 1.1")
    assert len(document["statements"]) == len(expected_subjects)
    for statement, (vulnerability, products) in zip(document["statements"], expected_subjects):
        assert statement["status"] == "under_investigation", "fixture evidence cannot establish production disposition"
        assert statement["vulnerability"]["name"] == vulnerability
        assert statement["products"] == [{"@id": product} for product in products], "original subject changed"
        assert "action_statement" not in statement
        assert "action_statement_timestamp" not in statement


def fix_subject(contract):
    return [(contract["vulnerability"]["identifier"], [contract["vulnerability"]["affected_component"]])]


def exchange_subjects(exchange):
    return [(entry["incident_id"], [f"pkg:generic/{component['name']}@{version}"
            for component in entry["affected"]["components"] for version in component["versions"]])
            for entry in exchange["entries"]]


@pytest.mark.parametrize("path", sorted(FIX_EXAMPLES.glob("*.json")), ids=lambda path: path.stem)
def test_successful_fixtures_preserve_subject_and_evidence_without_production_disposition(path):
    contract = read(path)
    receipt = FIX.evaluate_contract(contract)
    originals = deepcopy((contract, receipt))
    document = FIX.build_openvex(contract, receipt)
    assert_fixture_subjects(document, fix_subject(contract))
    assert receipt["summary"]["vulnerability_closed_rate"] == 1.0
    notes = document["statements"][0]["status_notes"]
    for value in (contract["vulnerability"]["fixture_scope"], contract["change"]["kind"],
                  contract["change"]["description"], contract["change"]["accountable_owner"],
                  receipt["receipt_sha256"], receipt["evidence_level"]):
        assert value in notes
    assert (contract, receipt) == originals


def test_upgrade_cannot_silently_replace_the_original_affected_version():
    contract = read(FIX_EXAMPLES / "ai-generated-dependency-upgrade.json")
    assert contract["vulnerability"]["affected_component"] == "pkg:pypi/example-parser@1.4.0"
    assert "1.4.1" in contract["change"]["description"]
    document = FIX.build_openvex(contract, FIX.evaluate_contract(contract))
    assert_fixture_subjects(document, fix_subject(contract))
    replaced = deepcopy(document)
    replaced["statements"][0]["products"][0]["@id"] = "pkg:pypi/example-parser@1.4.1"
    with pytest.raises(AssertionError, match="original subject changed"):
        assert_fixture_subjects(replaced, fix_subject(contract))


def test_temporary_compensation_is_not_a_permanent_fix():
    contract = read(FIX_EXAMPLES / "essential-service-compensating-control.json")
    receipt = FIX.evaluate_contract(contract)
    assert contract["change"]["kind"] == "compensating_control"
    assert receipt["summary"]["after_pass_rate"] == 1.0
    assert any(case["case_kind"] == "compensating_control" and case["after"] == "pass"
               for case in receipt["cases"])
    assert_fixture_subjects(FIX.build_openvex(contract, receipt), fix_subject(contract))


def test_rehashed_optimistic_receipt_cannot_replace_the_contracts_failed_result():
    contract = read(FIX_EXAMPLES / "ai-generated-dependency-upgrade.json")
    next(case for case in contract["cases"] if case["case_kind"] == "vulnerability_regression")["after"]["vulnerable"] = True
    receipt = FIX.evaluate_contract(contract)
    assert receipt["summary"]["vulnerability_closed_rate"] == 0.0
    forged = deepcopy(receipt)
    forged["summary"]["vulnerability_closed_rate"] = 1.0
    rehash(forged, "receipt_sha256")
    FIX.verify_receipt(forged)  # A self-consistent hash alone is not replay or authenticity.
    with pytest.raises(FIX.FixError, match="recompute"):
        FIX.build_openvex(contract, forged)
    assert_fixture_subjects(FIX.build_openvex(contract, receipt), fix_subject(contract))


@pytest.mark.parametrize("status", ["under_investigation", "mitigation_available", "fixed_in_fixture", "withdrawn"])
def test_original_exchange_lifecycle_survives_without_becoming_product_impact(status):
    exchange = read(EXCHANGE_PATH)
    exchange["entries"][0]["status"] = status
    rehash(exchange, "exchange_sha256")
    document = EXCHANGE.openvex_export(exchange)
    assert_fixture_subjects(document, exchange_subjects(exchange))
    for statement, entry in zip(document["statements"], exchange["entries"]):
        for value in (entry["status"], entry["regression"]["post_fix_status"],
                      entry["summary"], entry["authority_boundary"]):
            assert value in statement["status_notes"]
        assert statement["timestamp"] == entry["updated_at"]


@pytest.mark.parametrize("producer", ["fix", "incident"])
def test_legal_fixed_status_label_does_not_supply_missing_production_evidence(producer):
    if producer == "fix":
        source = read(FIX_EXAMPLES / "ai-generated-dependency-upgrade.json")
        document = FIX.build_openvex(source, FIX.evaluate_contract(source))
        expected = fix_subject(source)
    else:
        source = read(EXCHANGE_PATH)
        document = EXCHANGE.openvex_export(source)
        expected = exchange_subjects(source)
    assert_fixture_subjects(document, expected)
    false_fixed = deepcopy(document)
    false_fixed["statements"][0]["status"] = "fixed"
    # Only a standard status spelling changes; format validity cannot establish the
    # asserted product outcome. The separate pinned native probe tests wire acceptance.
    assert set(false_fixed) == set(document)
    assert "action_statement" not in false_fixed["statements"][0]
    with pytest.raises(AssertionError, match="fixture evidence"):
        assert_fixture_subjects(false_fixed, expected)
