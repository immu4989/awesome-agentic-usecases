import copy
import json
from pathlib import Path

import pytest

from aau_incident_exchange import (
    ExchangeError,
    MAX_BYTES,
    STATUSES,
    build_pack,
    csaf_bridge,
    digest,
    load_json,
    ocsf_bridge,
    openvex_export,
    rendered,
    sarif_export,
    validate_exchange,
    verify_artifact_bindings,
    verify_pack,
    write_json,
)


ROOT = Path(__file__).resolve().parents[2]
EXCHANGE = ROOT / "agent-incident-exchange" / "examples" / "reference-exchange.json"


def test_reference_exchange_binds_three_public_regressions():
    exchange = load_json(EXCHANGE)
    verify_artifact_bindings(exchange, ROOT)
    assert len(exchange["entries"]) == 3
    assert all(entry["regression"]["clean_twin_present"] for entry in exchange["entries"])


def test_all_interoperability_views_preserve_explicit_boundaries():
    exchange = load_json(EXCHANGE)
    sarif = sarif_export(exchange)
    openvex = openvex_export(exchange)
    csaf = csaf_bridge(exchange)
    ocsf = ocsf_bridge(exchange)
    assert sarif["version"] == "2.1.0"
    assert len(openvex["statements"]) == 3
    assert csaf["x_aau_bridge"]["validated_against_csaf_schema"] is False
    assert ocsf["validated_against_ocsf_schema"] is False
    serialized = json.dumps([sarif, openvex, csaf, ocsf])
    assert "not a production vulnerability determination" in serialized.lower()


def test_complete_exchange_pack_recomputes_and_rejects_tampering(tmp_path):
    exchange = load_json(EXCHANGE)
    pack = tmp_path / "pack"
    build_pack(exchange, ROOT, pack)
    assert verify_pack(pack, ROOT)["exchange_id"] == exchange["exchange_id"]
    (pack / "findings.sarif.json").write_text("{}")
    with pytest.raises(ExchangeError, match="integrity mismatch"):
        verify_pack(pack, ROOT)


def test_regression_digest_drift_fails_closed():
    exchange = copy.deepcopy(load_json(EXCHANGE))
    exchange["entries"][0]["regression"]["artifact_sha256"] = "0" * 64
    unsigned = {key: value for key, value in exchange.items() if key != "exchange_sha256"}
    from aau_incident_exchange import digest

    exchange["exchange_sha256"] = digest(unsigned)
    with pytest.raises(ExchangeError, match="digest drift"):
        verify_artifact_bindings(exchange, ROOT)


def test_nonpublic_disclosure_is_rejected():
    exchange = copy.deepcopy(load_json(EXCHANGE))
    exchange["entries"][0]["disclosure"]["credentials_excluded"] = False
    unsigned = {key: value for key, value in exchange.items() if key != "exchange_sha256"}
    from aau_incident_exchange import digest

    exchange["exchange_sha256"] = digest(unsigned)
    with pytest.raises(ExchangeError, match="public defensive boundary"):
        verify_artifact_bindings(exchange, ROOT)


def rehash_exchange(exchange):
    exchange["exchange_sha256"] = digest({key: value for key, value in exchange.items() if key != "exchange_sha256"})


@pytest.mark.parametrize("status", sorted(STATUSES))
@pytest.mark.parametrize("outcome", ["not_tested", "fixture_passed", "independently_reproduced"])
def test_fixture_status_never_becomes_a_product_disposition(status, outcome):
    exchange = copy.deepcopy(load_json(EXCHANGE))
    for entry in exchange["entries"]:
        entry["status"] = status
        entry["regression"]["post_fix_status"] = outcome
    rehash_exchange(exchange)
    original = copy.deepcopy(exchange)
    document = openvex_export(exchange)
    assert exchange == original
    assert document["version"] == 2 and document["tooling"] == "AAU Agent Incident Exchange OpenVEX 1.1"
    assert document["timestamp"] == exchange["published_at"]
    for entry, statement in zip(exchange["entries"], document["statements"]):
        assert statement["vulnerability"]["name"] == entry["incident_id"]
        assert statement["status"] == "under_investigation"
        assert "action_statement" not in statement and "justification" not in statement
        assert statement["products"] == [{"@id": f"pkg:generic/{component['name']}@{version}"}
                                         for component in entry["affected"]["components"]
                                         for version in component["versions"]]
        assert statement["timestamp"] == entry["updated_at"]
        for preserved in (status, outcome, entry["summary"], entry["authority_boundary"]):
            assert preserved in statement["status_notes"]
        assert "not an attested production investigation" in statement["status_notes"]


def test_export_expansion_fails_before_output_without_dropping_products(tmp_path):
    exchange = copy.deepcopy(load_json(EXCHANGE))
    exchange["entries"] = exchange["entries"][:1]
    component = exchange["entries"][0]["affected"]["components"][0]
    component["name"] = "x" * 160
    component["versions"] = ["1"] * 12000
    rehash_exchange(exchange)
    validate_exchange(exchange)
    assert len(rendered(exchange)) < MAX_BYTES
    with pytest.raises(ExchangeError, match="OpenVEX output.*limit"):
        write_json(openvex_export(exchange), tmp_path / "new-parent" / "statement.json")
    assert not (tmp_path / "new-parent").exists()
    with pytest.raises(ExchangeError, match="OpenVEX output.*limit"):
        build_pack(exchange, ROOT, tmp_path / "packet")
    assert not (tmp_path / "packet").exists()
    assert len(component["versions"]) == 12000


def test_export_input_and_json_writer_are_bounded_before_creating_paths(tmp_path):
    exchange = copy.deepcopy(load_json(EXCHANGE))
    exchange["entries"][0]["summary"] = "x" * MAX_BYTES
    with pytest.raises(ExchangeError, match="exchange input.*limit"):
        openvex_export(exchange)
    with pytest.raises(ExchangeError, match="output.*limit"):
        write_json({"oversized": "x" * MAX_BYTES}, tmp_path / "missing" / "statement.json")
    assert not (tmp_path / "missing").exists()


def test_openvex_writer_and_pack_preserve_existing_outputs(tmp_path):
    exchange = load_json(EXCHANGE)
    document = openvex_export(exchange)
    target = tmp_path / "statement.json"
    write_json(document, target)
    original = target.read_bytes()
    with pytest.raises(ExchangeError, match="overwrite"):
        write_json(document, target)
    assert target.read_bytes() == original
    link = tmp_path / "linked.json"
    link.symlink_to(target)
    with pytest.raises(ExchangeError, match="overwrite"):
        write_json(document, link)
    pack = tmp_path / "packet"
    build_pack(exchange, ROOT, pack)
    original_pack = {member.name: member.read_bytes() for member in pack.iterdir()}
    with pytest.raises(ExchangeError, match="overwrite"):
        build_pack(exchange, ROOT, pack)
    assert {member.name: member.read_bytes() for member in pack.iterdir()} == original_pack
