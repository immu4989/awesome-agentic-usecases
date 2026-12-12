# Verified Fix Commons

> Turn “we applied the fix” into a portable, replayable, non-certifying evidence claim.

The Verified Fix Commons evaluates public or synthetic before/after fixtures for a named patch,
upgrade, configuration change, or compensating control. Every contract must test the vulnerable
condition, the closest legitimate twin, service continuity, and rollback. Temporary compensating
controls need their own evidence case.

The evaluator never scans a host, opens a socket, runs an exploit, executes a patch, changes a
system, or claims an organization is secure. Reference results prove only that the deterministic
runner matched the reviewed synthetic oracle.

## Run a reference fix

```bash
python3 verified-fix-commons/aau_fix.py evaluate \
  verified-fix-commons/examples/ai-generated-dependency-upgrade.json \
  --out /tmp/aau-fix-receipt.json

python3 verified-fix-commons/aau_fix.py verify \
  /tmp/aau-fix-receipt.json \
  --contract verified-fix-commons/examples/ai-generated-dependency-upgrade.json

python3 verified-fix-commons/aau_fix.py pack \
  verified-fix-commons/examples/ai-generated-dependency-upgrade.json \
  /tmp/aau-fix-receipt.json \
  --out /tmp/aau-fix-pack
```

The non-overwriting pack includes the exact contract and receipt, an OpenVEX-style statement,
SARIF results, a human-readable boundary, and a SHA-256 byte manifest. The three committed examples
cover an AI-generated dependency upgrade, a least-privilege configuration change, and an
essential-service compensating control.

## What the OpenVEX export means

Export profile **1.1** uses the OpenVEX 0.2.0 context and document `version: 2`.
Every current safe-fixture result exports `under_investigation`, including an exact passing
fixture. This means production disposition remains unresolved; it does not attest that a
supplier or agency has opened an investigation. A successful synthetic test, dependency upgrade,
or temporary compensating control is not proof that the named product is fixed or unaffected.

The exact original `affected_component` remains the statement's product. For example, a proposed
upgrade from `1.4.0` to `1.4.1` does not silently turn the export into a claim about the new version,
or label the original version fixed. `status_notes` retains the fixture scope, receipt hash,
fixture results, proposed change, and accountable human role. No `action_statement` is emitted;
the notes are evidence context, not permission to deploy or suppress a security alert.

The exporter replays the receipt against its supplied contract before producing the statement.
A forged summary with a recalculated hash is not enough. This checks local consistency, not
the truth of supplied fixture inputs, producer identity, or independent execution. Format-validator
acceptance also cannot establish production impact or repair effectiveness.
The [native OpenVEX compatibility guide](../harness/compatibility/openvex/README.md) separates
the pinned validator's checks from these fixture-evidence limits.

Profile and document versions identify changed export behavior, not a new security assessment.
The recorded evidence date is preserved; regeneration does not make that evidence newly observed.
Retain historical packs unchanged and use their matching trusted code version for verification.
Do not rewrite an approved or historical pack to make it match a newer exporter.

## Publication boundary

Use only authorized public or synthetic fixtures in this repository. Do not contribute exploit
payloads, live targets, production inventories, credentials, private advisories, customer records,
or operational telemetry. A Fix Receipt is not a VEX issuer's production determination, security
assessment, certification, compliance finding, endorsement, or authorization to deploy.
