"""Read-only snapshot of the public upstream's main, Actions checks and optional Pages marker."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[4]
UPSTREAM = "immu4989/awesome-agentic-usecases"
BUILD = "https://immu4989.github.io/awesome-agentic-usecases/evaluator-workbook/build.json"
PATHS = {"ci": "ci.yml", "security": "security.yml", "pages": "pages.yml"}


def gh(path):
    raw = subprocess.check_output(
        ["gh", "api", "--hostname", "github.com", "--method", "GET", f"repos/{UPSTREAM}/{path}"],
        cwd=ROOT, timeout=25, stderr=subprocess.PIPE,
    )
    return json.loads(raw)


def checks(response, sha):
    runs = response["workflow_runs"]
    if len(runs) != response["total_count"]:
        raise ValueError("incomplete run list")
    result = {}
    for name, file in PATHS.items():
        allowed = {"push", "workflow_dispatch"} if name == "pages" else {"push"}
        matching = [run for run in runs if run["head_sha"] == sha and run["head_branch"] == "main"
                    and run["event"] in allowed and run["path"] == ".github/workflows/" + file]
        if not matching:
            result[name] = {"state": "no matching run"}
            continue
        run = max(matching, key=lambda item: (item["run_number"], item["run_attempt"]))
        result[name] = {
            "state": run["conclusion"] if run["status"] == "completed" else run["status"],
            "attempt": run["run_attempt"],
            "url": f"https://github.com/{UPSTREAM}/actions/runs/{run['id']}",
        }
    return result


def verdict(report, pages):
    if report.get("main") != report["local_head"] or report["local_changes"]:
        return False
    required = ("ci", "security", "pages") if pages else ("ci", "security")
    return (all(report.get(name, {}).get("state") == "success" for name in required)
            and (not pages or report.get("workbook_source") == report["main"]))


def snapshot(report, pages):
    sha = gh("git/ref/heads/main")["object"]["sha"]
    if not re.fullmatch("[0-9a-f]{40}", sha):
        raise ValueError("invalid upstream revision")
    report["main"] = sha
    report["head_matches_main"] = sha == report["local_head"]
    # Only the SHA already published by this repository is used in network requests.
    response = gh(f"actions/runs?branch=main&head_sha={sha}&per_page=100")
    report.update(checks(response, sha))
    if pages:
        with urlopen(f"{BUILD}?rev={sha}", timeout=15) as response:
            if response.url != f"{BUILD}?rev={sha}":
                raise ValueError("unexpected redirect")
            descriptor = json.loads(response.read(65_537))
        report["workbook_source"] = descriptor["source_commit"]
    if gh("git/ref/heads/main")["object"]["sha"] != sha:
        raise ValueError("upstream moved during inspection")
    if local_state() != (report["local_head"], report["local_changes"]):
        raise ValueError("local revision or status changed")
    return 0 if verdict(report, pages) else 1


def local_state():
    def git(*args):
        return subprocess.check_output(["git", "--no-optional-locks", *args], cwd=ROOT, timeout=15)

    head = git("rev-parse", "--verify", "HEAD").decode("ascii").strip()
    # Exclude only local untracked asset folders. Never hide staged or tracked modifications.
    changes = git("status", "--porcelain=v1", "-z", "--untracked-files=normal", "--no-renames")
    private = {b"?? output/", b"?? social-assets/", b"?? tmp/"}
    return head, any(entry and entry not in private for entry in changes.split(b"\0"))


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--pages", action="store_true", help="also require a matching Pages run and live workbook build")
    args = parser.parse_args()
    report = {"upstream": UPSTREAM, "scope": "Git-visible files except untracked output/, social-assets/, tmp/",
              "require_pages": args.pages}
    try:
        report["local_head"], report["local_changes"] = local_state()
        code = snapshot(report, args.pages)
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError, AttributeError):
        code = 2
        report["error"] = "Could not confirm a complete snapshot; check Git, gh access, network and revision stability."
    report["result"] = ("matched", "not confirmed", "unavailable")[code]
    print(json.dumps(report, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())
