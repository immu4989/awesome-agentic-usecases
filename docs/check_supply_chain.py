#!/usr/bin/env python3
"""Fail when workflow dependencies or repository trust controls drift."""

from __future__ import annotations

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
PINNED_ACTION = re.compile(
    r"^\s*-?\s*uses:\s+[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+@[a-f0-9]{40}(?:\s+#.*)?$"
)
CODEQL_V4_COMMIT = "cdf488f595d80d6e07e03d4674febd5ab45fa938"


def fail(message: str) -> None:
    raise SystemExit(f"Supply-chain check failed: {message}")


def main() -> None:
    workflow_paths = sorted(WORKFLOWS.glob("*.yml"))
    if not workflow_paths:
        fail("no GitHub Actions workflows found")
    action_count = 0
    for path in workflow_paths:
        source = path.read_text()
        uses = [line for line in source.splitlines() if re.match(r"^\s*-?\s*uses:", line)]
        action_count += len(uses)
        for line in uses:
            if not PINNED_ACTION.fullmatch(line):
                fail(f"{path.relative_to(ROOT)} has a mutable or malformed Action ref: {line.strip()}")
        if "permissions:" not in source:
            fail(f"{path.relative_to(ROOT)} does not declare permissions")
        checkouts = source.count("uses: actions/checkout@")
        if source.count("persist-credentials: false") != checkouts:
            fail(f"{path.relative_to(ROOT)} must disable persisted credentials on every checkout")

    security_source = (WORKFLOWS / "security.yml").read_text()
    codeql_refs = re.findall(r"github/codeql-action/[a-z-]+@([a-f0-9]{40})", security_source)
    if codeql_refs != [CODEQL_V4_COMMIT] * 3:
        fail("CodeQL init, analyze, and SARIF upload must use the reviewed v4.37.9 commit")

    required = {
        ROOT / ".github" / "dependabot.yml": ("package-ecosystem: github-actions",),
        WORKFLOWS / "security.yml": (
            "github/codeql-action/init@",
            "actions/dependency-review-action@",
            "ossf/scorecard-action@",
        ),
        WORKFLOWS / "federal-pilot-release.yml": (
            "actions/attest@",
            "sbom-path:",
            "SHA256SUMS",
            "build_release.py",
        ),
        WORKFLOWS / "harness-release.yml": (
            "pypa/gh-action-pypi-publish@",
            "actions/attest@",
            "check_release_version.py",
            "audit_package_contents.py",
        ),
        WORKFLOWS / "federal-portfolio-release.yml": (
            "actions/attest@",
            "sbom-path:",
            "SHA256SUMS",
            "build_release.py",
        ),
        WORKFLOWS / "reproduction-bundle.yml": (
            "aau_reproduction.py verify-pack",
            "aau_reproduction.py bundle",
            "actions/attest@",
            "SHA256SUMS",
        ),
        WORKFLOWS / "fork-to-reproduce.yml": (
            "workflow_dispatch",
            "actions/attest@",
            "verify-campaign",
            "persist-credentials: false",
        ),
        WORKFLOWS / "policy-freshness.yml": (
            "schedule:",
            "aau_freshness.py scan",
            "open_review_issue.py",
            "issues: write",
        ),
        ROOT / ".github" / "actions" / "aau-evaluate" / "action.yml": (
            'python -I -B "$GITHUB_ACTION_PATH/run.py"',
            "AAU_SUITE_SHA256:",
            "AAU_MODE:",
            "shell: bash",
        ),
        ROOT / ".github" / "actions" / "aau-evaluate" / "run.py": (
            "evaluate.evaluate_suite(",
            "run_ci.export_run(",
            "GITHUB_OUTPUT",
        ),
        ROOT / ".github" / "actions" / "aau-release" / "action.yml": (
            "aau_harness.release_gate assess",
            "aau_harness.release_gate verify",
            "github.action_path",
            "set -euo pipefail",
        ),
        ROOT / "federal-portfolio-observatory" / "README.md": (
            "AAU Federal AI Portfolio Observatory",
            "does not",
        ),
        ROOT / "federal-portfolio-observatory" / "RELEASE_VERIFICATION.md": (
            "gh attestation verify",
            "SHA256SUMS",
        ),
        ROOT / "federal-pilot-kit" / "THREAT_MODEL.md": ("## Security invariants",),
        ROOT / "federal-pilot-kit" / "RELEASE_VERIFICATION.md": ("gh attestation verify",),
        ROOT / "independent-reproduction-exchange" / "RELEASE_VERIFICATION.md": (
            "gh attestation verify",
            "protocol_demonstration",
        ),
        ROOT / "reproduction-challenges" / "RELEASE_VERIFICATION.md": (
            "gh attestation verify",
            "SHA256SUMS",
            "verify-receipt",
            "FORK_OWNER/awesome-agentic-usecases",
        ),
        ROOT / "workflow-dependency-trust" / "README.md": (
            "verify --online",
            "commit-signature metadata",
            "does not audit Action",
        ),
        ROOT / "workflow-dependency-trust" / "action-trust-lock.json": (
            "aau-github-action-trust-lock/1.1",
            "repository_membership_failure_count",
        ),
        ROOT / "federal-pilot-kit" / "pilot-launch" / "README.md": ("30-Day",),
        ROOT / "federal-pilot-kit" / "lesson-record.schema.json": ("aau-federal-ai-lesson/0.4",),
        ROOT / "federal-pilot-kit" / "lessons" / "source-ledger.json": ("aau-federal-ai-lesson-sources/0.4",),
    }
    for path, tokens in required.items():
        if not path.is_file():
            fail(f"missing {path.relative_to(ROOT)}")
        source = path.read_text()
        for token in tokens:
            if token not in source:
                fail(f"{path.relative_to(ROOT)} is missing {token!r}")

    print(
        f"Supply-chain controls verified: {len(workflow_paths)} workflows, "
        f"{action_count} immutable Action references, origin trust lock, release provenance, "
        "SBOM, and threat model"
    )


if __name__ == "__main__":
    main()
