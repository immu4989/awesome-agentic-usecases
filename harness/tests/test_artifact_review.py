"""Independent receiver mechanics; mocked signatures never constitute native verification."""

import base64
import copy
import json
import os
from pathlib import Path

import pytest

from aau_harness import artifact_review as receiver
from aau_harness.agent_bom import AgentBomError, digest, rendered


FIXTURES = Path(__file__).parent / "fixtures/artifact/native-cosign-3.1.7"
DECISIONS = ("security_decision", "author_identity", "builder_identity", "provenance_truth",
             "slsa_level", "compliance", "approval")
CLAIM_CHECKS = ("statement_type", "predicate_type", "unique_subject", "builder_id",
                "build_type", "external_parameters")


def inputs():
    artifact, key = b"independent synthetic artifact\n", b"unit-test public key; not native key material"
    plan = {"plan_version": "aau-artifact-review-plan/1.0", "profile": receiver.PROFILE,
            "artifact_sha256": digest(artifact), "public_key_sha256": digest(key),
            "expected_builder_id": "https://example.invalid/independent-builder",
            "expected_build_type": "https://example.invalid/independent-build/v1",
            "expected_external_parameters": {"flags": {"release": True}, "targets": ["a", "b"]}}
    statement = {"_type": "https://in-toto.io/Statement/v1",
                 "subject": [{"name": "synthetic.bin", "digest": {"sha256": digest(artifact)}}],
                 "predicateType": "https://slsa.dev/provenance/v1",
                 "predicate": {"buildDefinition": {
                     "buildType": plan["expected_build_type"],
                     "externalParameters": copy.deepcopy(plan["expected_external_parameters"])},
                     "runDetails": {"builder": {"id": plan["expected_builder_id"]}}}}
    return plan, statement, artifact, key


def envelope(statement):
    return {"mediaType": "application/vnd.dev.sigstore.bundle.v0.3+json",
            "verificationMaterial": {"publicKey": {"hint": "unit-test-untrusted-hint"}},
            "dsseEnvelope": {"payloadType": "application/vnd.in-toto+json",
                             "payload": base64.b64encode(rendered(statement)).decode(),
                             "signatures": [{"sig": base64.b64encode(b"unit-test-not-a-signature").decode()}]}}


@pytest.fixture
def native_success(monkeypatch):
    calls = []

    def verify(bundle, key, artifact_digest, cosign_path):
        calls.append((bundle, key, artifact_digest, cosign_path))
        return {"status": "signature_and_subject_verified", "exit_code": 0,
                "verifier": {"profile": "MOCK: receiver mechanics only"}}

    monkeypatch.setattr(receiver, "verify_bundle", verify)
    return calls


def assess(plan, statement, artifact, key):
    raw = rendered(plan)
    return receiver.review(raw, rendered(envelope(statement)), artifact, key,
                           plan_sha256=digest(raw), cosign_path=Path("/unused/trusted-verifier"))


def test_native_result_and_receiver_controls_remain_separate(native_success):
    plan, statement, artifact, key = inputs()
    clean = assess(plan, statement, artifact, key)
    assert clean["exit_code"] == 0 and all(state == "matched" for state in clean["checks"].values())
    assert native_success[-1][2] == digest(artifact)
    assert all(clean[field] == "not_assessed" for field in DECISIONS)
    statement["predicate"]["buildDefinition"]["externalParameters"]["unreviewed"] = True
    changed = assess(plan, statement, artifact, key)
    assert changed["native_verification"]["exit_code"] == 0
    assert changed["exit_code"] == 1 and changed["checks"]["external_parameters"] == "mismatched"
    assert changed["signed_declarations"]["external_parameters"]["unreviewed"] is True
    assert all(changed[field] == "not_assessed" for field in DECISIONS)


def test_failed_signature_withholds_signed_claim_interpretation(monkeypatch):
    monkeypatch.setattr(receiver, "verify_bundle", lambda *args: {
        "status": "verification_not_established", "exit_code": 1})
    plan, statement, artifact, key = inputs()
    statement["predicate"]["runDetails"]["builder"]["id"] = "unverified supplied claim"
    report = assess(plan, statement, artifact, key)
    assert report["exit_code"] == 1 and report["statement_evidence"] == "unverified_payload"
    assert report["subjects"] == []
    assert all(report["checks"][name] == "not_assessed" for name in CLAIM_CHECKS)
    assert all(value is None for value in report["signed_declarations"].values())


@pytest.mark.parametrize("mutation", ["duplicate", "conflicting-same-name", "matching-other-name"])
def test_each_additional_subject_occurrence_is_retained_and_fails_scope(native_success, mutation):
    plan, statement, artifact, key = inputs()
    second = copy.deepcopy(statement["subject"][0])
    if mutation == "conflicting-same-name":
        second["digest"]["sha256"] = "0" * 64
    elif mutation == "matching-other-name":
        second["name"] = "alias.bin"
    statement["subject"].append(second)
    report = assess(plan, statement, artifact, key)
    assert report["native_verification"]["exit_code"] == 0 and report["exit_code"] == 1
    assert report["checks"]["unique_subject"] == "mismatched" and len(report["subjects"]) == 2
    assert [row["sha256"] for row in report["subjects"]] == [row["digest"]["sha256"] for row in statement["subject"]]


@pytest.mark.parametrize("name,expected", [(None, 0), ("_", 0), (12, 1), ({"url": "not a name"}, 1)])
def test_subject_name_is_optional_metadata_not_identity(native_success, name, expected):
    plan, statement, artifact, key = inputs()
    if name is None:
        del statement["subject"][0]["name"]
    else:
        statement["subject"][0]["name"] = name
    report = assess(plan, statement, artifact, key)
    assert report["exit_code"] == expected
    assert report["subjects"][0]["matches_received_artifact"] is True
    assert report["checks"]["unique_subject"] == ("matched" if expected == 0 else "mismatched")


def test_boolean_integer_array_order_and_object_key_order_are_distinct_rules(native_success):
    plan, statement, artifact, key = inputs()
    parameters = statement["predicate"]["buildDefinition"]["externalParameters"]
    parameters["flags"]["release"] = 1
    assert assess(plan, statement, artifact, key)["checks"]["external_parameters"] == "mismatched"
    parameters["flags"]["release"] = True
    parameters["targets"].reverse()
    assert assess(plan, statement, artifact, key)["checks"]["external_parameters"] == "mismatched"
    parameters["targets"].reverse()
    statement["predicate"]["buildDefinition"]["externalParameters"] = dict(reversed(list(parameters.items())))
    assert assess(plan, statement, artifact, key)["exit_code"] == 0


@pytest.mark.parametrize("control", ["artifact_sha256", "public_key_sha256"])
def test_native_success_cannot_replace_an_independent_byte_pin(native_success, control):
    plan, statement, artifact, key = inputs()
    plan[control] = "0" * 64
    report = assess(plan, statement, artifact, key)
    assert report["native_verification"]["exit_code"] == 0 and report["exit_code"] == 1
    check = "artifact_bytes_pin" if control == "artifact_sha256" else "public_key_pin"
    assert report["checks"][check] == "mismatched"


@pytest.mark.parametrize("defect", ["wrong-pin", "duplicate-key", "nonfinite", "deep-json", "bad-base64"])
def test_invalid_controls_and_envelopes_fail_before_native_execution(native_success, defect):
    plan, statement, artifact, key = inputs()
    plan_raw, bundle_raw = rendered(plan), rendered(envelope(statement))
    pin = digest(plan_raw)
    if defect == "wrong-pin":
        pin = "0" * 64
    elif defect == "duplicate-key":
        plan_raw = plan_raw.replace(b'"profile":', b'"profile": "duplicate", "profile":', 1)
        pin = digest(plan_raw)
    elif defect == "nonfinite":
        plan_raw = plan_raw.replace(b'"release": true', b'"release": NaN')
        pin = digest(plan_raw)
    elif defect == "deep-json":
        nested = {}
        for _ in range(45):
            nested = {"nested": nested}
        plan["expected_external_parameters"] = nested
        plan_raw = rendered(plan)
        pin = digest(plan_raw)
    else:
        bundle = envelope(statement)
        bundle["dsseEnvelope"]["payload"] = "not base64!"
        bundle_raw = rendered(bundle)
    with pytest.raises(AgentBomError):
        receiver.review(plan_raw, bundle_raw, artifact, key, plan_sha256=pin, cosign_path=Path("/unused"))
    assert not native_success


def test_oversized_inputs_are_rejected_before_native_execution(native_success, monkeypatch):
    plan, statement, artifact, key = inputs()
    monkeypatch.setattr(receiver, "MAX_ARTIFACT_BYTES", len(artifact) - 1)
    with pytest.raises(AgentBomError, match="artifact.*oversized"):
        assess(plan, statement, artifact, key)
    monkeypatch.setattr(receiver, "MAX_ARTIFACT_BYTES", len(artifact))
    monkeypatch.setattr(receiver, "MAX_KEY_BYTES", len(key) - 1)
    with pytest.raises(AgentBomError, match="public_key.*oversized"):
        assess(plan, statement, artifact, key)
    assert not native_success


def create_test_packet(tmp_path):
    plan, statement, artifact, key = inputs()
    plan_raw = rendered(plan)
    directory = tmp_path / "packet"
    report = receiver.create_pack(plan_raw, rendered(envelope(statement)), artifact, key, directory,
                                  plan_sha256=digest(plan_raw), cosign_path=Path("/unused"))
    return directory, digest(plan_raw), report


def test_packet_replay_reruns_native_and_rejects_rehashed_report(native_success, tmp_path):
    directory, pin, report = create_test_packet(tmp_path)
    assert {path.name for path in directory.iterdir()} == receiver.FILES
    assert (directory / "statement.json").read_bytes() == rendered(inputs()[1])
    assert receiver.verify_pack(directory, plan_sha256=pin, cosign_path=Path("/unused")) == report
    assert len(native_success) == 2
    corrupted = json.loads((directory / "report.json").read_bytes())
    corrupted["approval"] = "approved"
    raw = rendered(corrupted)
    (directory / "report.json").write_bytes(raw)
    manifest = json.loads((directory / "manifest.json").read_bytes())
    manifest["files_sha256"]["report.json"] = digest(raw)
    (directory / "manifest.json").write_bytes(rendered(manifest))
    with pytest.raises(AgentBomError, match="recompute"):
        receiver.verify_pack(directory, plan_sha256=pin, cosign_path=Path("/unused"))


@pytest.mark.parametrize("defect", ["extra-file", "linked-artifact", "nested-member", "manifest-path"])
def test_packet_inventory_never_follows_supplied_paths(native_success, tmp_path, defect):
    directory, pin, _ = create_test_packet(tmp_path)
    if defect == "extra-file":
        (directory / "unrequested.txt").write_text("extra")
    elif defect == "linked-artifact":
        target = tmp_path / "outside.bin"
        (directory / "artifact.bin").rename(target)
        (directory / "artifact.bin").symlink_to(target)
    elif defect == "nested-member":
        (directory / "artifact.bin").unlink()
        (directory / "artifact.bin").mkdir()
    else:
        manifest = json.loads((directory / "manifest.json").read_bytes())
        manifest["files_sha256"]["../outside"] = "0" * 64
        (directory / "manifest.json").write_bytes(rendered(manifest))
    with pytest.raises((AgentBomError, OSError)):
        receiver.verify_pack(directory, plan_sha256=pin, cosign_path=Path("/unused"))
    assert not (tmp_path / "outside").exists()


def test_cli_create_verify_wrong_pin_and_overwrite(native_success, tmp_path, capsys):
    plan, statement, artifact, key = inputs()
    raw = {"plan.json": rendered(plan), "bundle.json": rendered(envelope(statement)),
           "artifact.bin": artifact, "public-key.pem": key}
    for name, value in raw.items():
        (tmp_path / name).write_bytes(value)
    directory = tmp_path / "packet"
    controls = ["--cosign", "/unused", "--plan-sha256", digest(raw["plan.json"])]
    create = ["create", *(str(tmp_path / name) for name in raw), "--out", str(directory), *controls]
    assert receiver.main(create) == 0
    assert receiver.main(["verify", str(directory), *controls]) == 0
    assert receiver.main(create) == 2
    assert receiver.main(["verify", str(directory), "--cosign", "/unused", "--plan-sha256", "0" * 64]) == 2
    assert "approval not assessed" in capsys.readouterr().out


def native_plan():
    """Explicit synthetic controls, not expectations selected from decoded assertions."""
    return {"plan_version": "aau-artifact-review-plan/1.0", "profile": receiver.PROFILE,
            "artifact_sha256": "ef205d818ebdf0aabcc80bd9a21edd72102f6809a3389b89f86c2ea74464b767",
            "public_key_sha256": "a791816914d159d6f3509e1cf036039f089fcd307136b1cfb82d4649c0a53e41",
            "expected_builder_id": "https://aau.example.invalid/builders/synthetic-offline",
            "expected_build_type": "https://aau.example.invalid/build-types/synthetic-copy/v1",
            "expected_external_parameters": {"source": "https://aau.example.invalid/synthetic/repo", "ref": "refs/tags/demo-1"}}


@pytest.mark.skipif(not os.environ.get("AAU_COSIGN"), reason="explicitly prepared pinned Cosign required")
@pytest.mark.parametrize("bundle,artifact,key,native_exit,review_exit", [
    ("source.bundle.json", "artifact.bin", "public-key.pem", 0, 0),
    ("unexpected-controls.bundle.json", "artifact.bin", "public-key.pem", 0, 1),
    ("source.bundle.json", "other-artifact.bin", "public-key.pem", 1, 1),
    ("source.bundle.json", "artifact.bin", "unknown-key.pem", 1, 1),
    ("tampered-payload.bundle.json", "artifact.bin", "public-key.pem", 1, 1),
    ("tampered-signature.bundle.json", "artifact.bin", "public-key.pem", 1, 1),
])
def test_saved_native_signatures_preserve_receiving_mismatches(bundle, artifact, key, native_exit, review_exit):
    plan_raw = rendered(native_plan())
    report = receiver.review(plan_raw, (FIXTURES / bundle).read_bytes(), (FIXTURES / artifact).read_bytes(),
                              (FIXTURES / key).read_bytes(), plan_sha256=digest(plan_raw),
                              cosign_path=Path(os.environ["AAU_COSIGN"]))
    assert report["native_verification"]["exit_code"] == native_exit
    assert report["exit_code"] == review_exit
    assert all(report[field] == "not_assessed" for field in DECISIONS)
    if bundle == "unexpected-controls.bundle.json":
        assert report["checks"]["external_parameters"] == "mismatched"
    if native_exit:
        assert all(report["checks"][name] == "not_assessed" for name in CLAIM_CHECKS)


@pytest.mark.skipif(not os.environ.get("AAU_COSIGN"), reason="explicitly prepared pinned Cosign required")
def test_native_cli_routes_create_and_replay_exact_packet(tmp_path, capsys):
    from aau_harness.catalog_cli import main

    plan_raw = rendered(native_plan())
    plan_path = tmp_path / "approved-plan.json"
    plan_path.write_bytes(plan_raw)
    directory = tmp_path / "packet"
    controls = ["--cosign", os.environ["AAU_COSIGN"], "--plan-sha256", digest(plan_raw)]
    assert main(["artifact-review", "create", str(plan_path), str(FIXTURES / "source.bundle.json"),
                 str(FIXTURES / "artifact.bin"), str(FIXTURES / "public-key.pem"),
                 "--out", str(directory), *controls]) == 0
    assert main(["artifact-review", "verify", str(directory), *controls]) == 0
    assert (directory / "source.bundle.json").read_bytes() == (FIXTURES / "source.bundle.json").read_bytes()
    report = json.loads((directory / "report.json").read_bytes())
    assert report["checks"]["unique_subject"] == "matched"
    assert report["native_verification"]["checks"]["signer_identity"] == "not_assessed"
    assert all(report[field] == "not_assessed" for field in DECISIONS)
    assert "approval not assessed" in capsys.readouterr().out
