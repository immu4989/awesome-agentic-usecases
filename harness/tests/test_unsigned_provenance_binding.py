"""Unsigned producer statements must recompute even after manifest hashes are repaired."""

import copy
import json
from pathlib import Path
import shutil

import pytest

from aau_harness import agent_bom, release_gate


ROOT = Path(__file__).resolve().parents[2]
PRODUCERS = {
    "capability": (agent_bom, ROOT / "agent-capability-bom/examples/reference-pack"),
    "release": (release_gate, ROOT / "agent-release-gate/examples/reference-pack"),
}
PREDICATES = {
    "capability": ("pack_version", "bom_id", "status", "unsigned", "boundary"),
    "release": ("baselineSnapshotSha256", "candidateSnapshotSha256", "diffSha256",
                "policySha256", "planSha256", "signatureStatus"),
}


def copied_pack(tmp_path, producer):
    module, reference = PRODUCERS[producer]
    directory = tmp_path / producer
    shutil.copytree(reference, directory)
    return module, directory


def replace_statement(module, directory, statement):
    """Repair byte counts and digests so rejection must come from semantic replay."""
    raw = module.rendered(statement)
    (directory / "provenance.intoto.json").write_bytes(raw)
    manifest = module.load_json(directory / "manifest.json")
    row = next(row for row in manifest["files"] if row["path"] == "provenance.intoto.json")
    row.update(bytes=len(raw), sha256=module.digest(raw))
    (directory / "manifest.json").write_bytes(module.rendered(manifest))
    assert row["bytes"] == len(raw) and row["sha256"] == module.digest(raw)


@pytest.mark.parametrize("producer", PRODUCERS)
def test_existing_canonical_unsigned_pack_still_verifies(producer):
    module, reference = PRODUCERS[producer]
    result = module.verify_pack(reference)
    statement = module.load_json(reference / "provenance.intoto.json")
    if producer == "capability":
        assert result["status"] == "human_review_required"
        assert statement["predicate"]["unsigned"] is True
        assert "not identity, authorization, or deployment approval" in statement["predicate"]["boundary"]
    else:
        assert result["review"]["approval_identity_verified"] is False
        assert statement["predicate"]["signatureStatus"] == "unsigned-local-statement"


@pytest.mark.parametrize("producer", PRODUCERS)
def test_fresh_producer_pack_replays_without_running_an_adapter(tmp_path, producer):
    module, reference = PRODUCERS[producer]
    directory = tmp_path / "generated"
    if producer == "capability":
        result = module.build_pack(module.load_json(reference / "agent-capability-bom.json"), directory)
    else:
        result = module.build_pack(
            module.load_json(reference / "baseline-snapshot.json"),
            module.load_json(reference / "candidate-snapshot.json"),
            module.load_json(reference / "release-policy.json"),
            module.load_json(reference / "evidence-plan.json"),
            {path.stem: module.load_json(path) for path in (reference / "receipts").iterdir()},
            module.load_json(reference / "release-decision.json")["adapter_kind"],
            module.load_json(reference / "approval.json"), directory,
        )
    assert module.verify_pack(directory) == result
    assert (directory / "provenance.intoto.json").read_bytes() == (reference / "provenance.intoto.json").read_bytes()


@pytest.mark.parametrize("producer", PRODUCERS)
@pytest.mark.parametrize("mutation", [
    "wrong_type", "wrong_predicate_type", "extra_top_level", "missing_predicate",
    "extra_predicate", "null_predicate", "subject_not_list", "missing_subject",
    "extra_subject", "renamed_subject", "wrong_digest", "extra_digest", "extra_subject_field",
    "duplicate_identical", "duplicate_conflicting_first", "duplicate_conflicting_last",
])
def test_statement_substitution_rejected_after_manifest_repair(tmp_path, producer, mutation):
    module, directory = copied_pack(tmp_path, producer)
    statement = module.load_json(directory / "provenance.intoto.json")
    if mutation == "wrong_type":
        statement["_type"] = "https://example.invalid/unsupported-statement"
    elif mutation == "wrong_predicate_type":
        statement["predicateType"] = "https://example.invalid/unsupported-predicate"
    elif mutation == "extra_top_level":
        statement["signatureStatus"] = "verified"
    elif mutation == "missing_predicate":
        del statement["predicate"]
    elif mutation == "extra_predicate":
        statement["predicate"]["approval"] = True
    elif mutation == "null_predicate":
        statement["predicate"] = None
    elif mutation == "subject_not_list":
        statement["subject"] = {}
    elif mutation == "missing_subject":
        statement["subject"].pop()
    elif mutation == "extra_subject":
        statement["subject"].append({"name": "unrelated-artifact", "digest": {"sha256": "0" * 64}})
    elif mutation == "renamed_subject":
        statement["subject"][0]["name"] = "unrelated-artifact"
    elif mutation == "wrong_digest":
        statement["subject"][0]["digest"]["sha256"] = "0" * 64
    elif mutation == "extra_digest":
        statement["subject"][0]["digest"]["sha512"] = "0" * 128
    elif mutation == "extra_subject_field":
        statement["subject"][0]["approval"] = True
    else:
        duplicate = copy.deepcopy(statement["subject"][0])
        if mutation != "duplicate_identical":
            duplicate["digest"]["sha256"] = "0" * 64
        statement["subject"].insert(0 if mutation.endswith("first") else len(statement["subject"]), duplicate)
    replace_statement(module, directory, statement)
    error = agent_bom.AgentBomError if producer == "capability" else release_gate.ReleaseGateError
    with pytest.raises(error, match="provenance"):
        module.verify_pack(directory)


@pytest.mark.parametrize("producer,field", [(producer, field) for producer, fields in PREDICATES.items() for field in fields])
@pytest.mark.parametrize("operation", ["replace", "remove"])
def test_every_producer_predicate_field_is_bound(tmp_path, producer, field, operation):
    module, directory = copied_pack(tmp_path, producer)
    statement = module.load_json(directory / "provenance.intoto.json")
    if operation == "remove":
        del statement["predicate"][field]
    else:
        # JSON true and 1 compare equal in Python; the unsigned boundary must remain boolean.
        statement["predicate"][field] = (1 if field == "unsigned" else "0" * 64
                                       if field.endswith("Sha256") else "substituted")
    replace_statement(module, directory, statement)
    error = agent_bom.AgentBomError if producer == "capability" else release_gate.ReleaseGateError
    with pytest.raises(error, match="provenance"):
        module.verify_pack(directory)


@pytest.mark.parametrize("producer", PRODUCERS)
def test_json_formatting_object_key_order_and_subject_order_do_not_change_statement_meaning(tmp_path, producer):
    module, directory = copied_pack(tmp_path, producer)
    statement = module.load_json(directory / "provenance.intoto.json")
    statement["subject"].reverse()
    statement = json.loads(json.dumps(statement, sort_keys=True, separators=(",", ":")))
    replace_statement(module, directory, statement)
    assert module.verify_pack(directory) == module.verify_pack(PRODUCERS[producer][1])


@pytest.mark.parametrize("producer", PRODUCERS)
@pytest.mark.parametrize("field", ["_type", "subject", "predicateType"])
def test_missing_statement_fields_fail_with_a_provenance_error(tmp_path, producer, field):
    module, directory = copied_pack(tmp_path, producer)
    statement = module.load_json(directory / "provenance.intoto.json")
    del statement[field]
    replace_statement(module, directory, statement)
    error = agent_bom.AgentBomError if producer == "capability" else release_gate.ReleaseGateError
    with pytest.raises(error, match="provenance"):
        module.verify_pack(directory)


@pytest.mark.parametrize("producer", PRODUCERS)
def test_subject_digest_binds_stored_bytes_not_reserialized_json(tmp_path, producer):
    module, directory = copied_pack(tmp_path, producer)
    statement = module.load_json(directory / "provenance.intoto.json")
    subject = statement["subject"][0]
    path = directory / subject["name"]
    raw = path.read_bytes() + b"\n"
    path.write_bytes(raw)
    manifest = module.load_json(directory / "manifest.json")
    row = next(row for row in manifest["files"] if row["path"] == subject["name"])
    row.update(bytes=len(raw), sha256=module.digest(raw))
    (directory / "manifest.json").write_bytes(module.rendered(manifest))
    error = agent_bom.AgentBomError if producer == "capability" else release_gate.ReleaseGateError
    with pytest.raises(error, match="provenance"):
        module.verify_pack(directory)
    subject["digest"]["sha256"] = module.digest(raw)
    replace_statement(module, directory, statement)
    assert module.verify_pack(directory) == module.verify_pack(PRODUCERS[producer][1])
