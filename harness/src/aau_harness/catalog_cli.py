"""Repository navigator for finding, running, and adapting verified use cases.

The catalog deliberately stays stdlib-only. It is useful immediately after
``pip install aau-harness`` and never needs an API key or a network connection.
"""

from __future__ import annotations

import argparse
import json
import re
import shlex
import sys
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python 3.10
    import tomli as tomllib  # type: ignore[no-redef]


def find_root(start: Path | None = None) -> Path:
    """Find a checkout by its public catalog, starting at cwd and then this package."""
    candidates = [Path(start or Path.cwd()).resolve(), Path(__file__).resolve()]
    for candidate in candidates:
        for parent in (candidate, *candidate.parents):
            if (parent / "docs" / "use-cases.json").is_file():
                return parent
    raise SystemExit(
        "Could not find docs/use-cases.json. Run this command inside an "
        "awesome-agentic-usecases checkout, or pass --root PATH."
    )


def load_catalog(root: Path) -> list[dict]:
    return json.loads((root / "docs" / "use-cases.json").read_text())


def matches(item: dict, query: str) -> bool:
    terms = query.lower().split()
    haystack = " ".join(
        [
            item["title"],
            item["path"],
            item["industry"],
            item["kind"],
            item["question"],
            *item["capabilities"],
        ]
    ).lower()
    return all(term in haystack for term in terms)


def filter_cases(
    cases: list[dict], query: str = "", industry: str = "", capability: str = ""
) -> list[dict]:
    out = cases
    if query:
        out = [item for item in out if matches(item, query)]
    if industry:
        needle = industry.lower()
        out = [item for item in out if needle in item["industry"].lower()]
    if capability:
        needle = capability.lower()
        out = [
            item
            for item in out
            if any(needle in tag.lower() for tag in item["capabilities"])
        ]
    return out


def resolve_case(cases: list[dict], name: str) -> dict:
    needle = name.lower().strip().rstrip("/")
    exact = [
        item
        for item in cases
        if needle
        in {
            item["title"].lower(),
            item["path"].lower(),
            item["path"].split("/")[-1].lower(),
            item["cli"].lower(),
            re.sub(r"[^a-z0-9]+", "-", item["title"].lower()).strip("-"),
        }
    ]
    if len(exact) == 1:
        return exact[0]
    fuzzy = [item for item in cases if matches(item, needle)]
    if len(fuzzy) == 1:
        return fuzzy[0]
    if not fuzzy:
        raise SystemExit(f"No use case matches {name!r}. Try: aau find {shlex.quote(name)}")
    choices = ", ".join(item["cli"] for item in fuzzy[:8])
    raise SystemExit(f"{name!r} matches several use cases: {choices}")


def project_index(root: Path) -> dict[str, Path]:
    projects: dict[str, Path] = {}
    for path in root.glob("*/*/pyproject.toml"):
        project = tomllib.loads(path.read_text()).get("project", {})
        if project.get("name"):
            projects[project["name"]] = path.parent
    return projects


def local_install_paths(root: Path, case: dict) -> list[Path]:
    """Return local dependencies before the selected package, in install order."""
    projects = project_index(root)
    selected = root / case["path"]
    ordered: list[Path] = []
    visiting: set[Path] = set()

    def visit(directory: Path) -> None:
        if directory in visiting:
            return
        visiting.add(directory)
        project = tomllib.loads((directory / "pyproject.toml").read_text()).get("project", {})
        for requirement in project.get("dependencies", []):
            package = requirement.split("[", 1)[0].split(" ", 1)[0]
            if package in projects:
                visit(projects[package])
        ordered.append(directory)

    visit(selected)
    return ordered


def _recipe_shell(shell: str | None) -> str:
    chosen = shell or ('powershell' if sys.platform == 'win32' else 'posix')
    if chosen not in {'posix', 'powershell'}:
        raise ValueError('unsupported recipe shell')
    return chosen


def _shell_command(argv: list[str], shell: str) -> str:
    if shell == 'powershell':
        return '& ' + ' '.join("'" + value.replace("'", "''") + "'" for value in argv)
    return shlex.join(argv)


def install_command(root: Path, case: dict, *, shell: str = 'posix') -> str:
    shell = _recipe_shell(shell)
    paths = [root / "harness", *local_install_paths(root, case)]
    relative = [path.relative_to(root).as_posix() for path in paths]
    return _shell_command(['python', '-m', 'pip', 'install', *[arg for path in relative for arg in ('-e', path)]], shell)


def render_list(cases: list[dict]) -> str:
    if not cases:
        return "No verified use cases matched. Try aau list to see everything."
    width = max(len(item["title"]) for item in cases)
    lines = []
    for item in cases:
        tags = " · ".join(item["capabilities"])
        lines.append(
            f"{item['icon']}  {item['title']:<{width}}  {item['industry']}\n"
            f"    {tags}  |  {item['cli']}"
        )
    return "\n".join(lines)


def render_show(root: Path, item: dict) -> str:
    root = root.resolve()
    tags = " · ".join(item["capabilities"])
    return "\n".join(
        [
            f"{item['icon']}  {item['title']}",
            f"Industry: {item['industry']}",
            f"Shape:    {item['kind']} | {tags}",
            "",
            item["question"],
            "",
            f"README:   {root / item['path'] / 'README.md'}",
            f"Failures: {root / item['path'] / 'FAILURE_MODES.md'}",
        ]
    )


def render_start(root: Path, item: dict, *, shell: str | None = None) -> str:
    root = root.resolve()
    shell = _recipe_shell(shell)
    location = ("Set-Location -LiteralPath '" + str(root).replace("'", "''") + "'" if shell == 'powershell'
                else 'cd -- ' + shlex.quote(str(root)))
    label = 'PowerShell (not cmd.exe)' if shell == 'powershell' else 'POSIX shell (sh/bash/zsh)'
    return "\n".join(
        [
            render_show(root, item),
            "",
            "Activate your intended Python environment first; this recipe uses python and the installed case command.",
            f"Run from this checkout using {label} (no API key or model cost):",
            f"  {location}",
            f"  {install_command(root, item, shell=shell)}",
            f"  {_shell_command([item['cli'], 'eval', '--backend', 'mock'], shell)}",
            "",
            "Commands are printed only. Installation may need network access; use an approved environment.",
            "Then open the README and replace --backend mock with a real provider.",
        ]
    )


def doctor(root: Path, cases: list[dict]) -> list[str]:
    problems: list[str] = []
    for item in cases:
        directory = root / item["path"]
        for name in ("README.md", "FAILURE_MODES.md", "pyproject.toml", "tests"):
            if not (directory / name).exists():
                problems.append(f"{item['path']}: missing {name}")
        pyproject = directory / "pyproject.toml"
        if pyproject.exists():
            scripts = tomllib.loads(pyproject.read_text()).get("project", {}).get("scripts", {})
            if item["cli"] not in scripts:
                problems.append(f"{item['path']}: CLI {item['cli']!r} is not declared")
    return problems


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="aau", description="Find, run, and adapt verified agentic AI use cases."
    )
    parser.add_argument("--root", type=Path, help="repository checkout (normally auto-detected)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("workflows", add_help=False,
                   help="find question-led evidence workflows and run fixed offline learning examples")

    listing = sub.add_parser("list", help="list verified use cases")
    listing.add_argument("--industry", default="", help="filter by industry")
    listing.add_argument("--capability", default="", help="filter by capability")
    listing.add_argument("--json", action="store_true", help="emit machine-readable JSON")

    finding = sub.add_parser("find", help="search titles, questions, industries, and capabilities")
    finding.add_argument("query", nargs="+", help="search terms, e.g. security or 'act guardrails'")
    finding.add_argument("--json", action="store_true", help="emit machine-readable JSON")

    showing = sub.add_parser("show", help="explain one use case")
    showing.add_argument("name", help="title, path, or CLI name")

    starting = sub.add_parser("start", help="print exact install and mock-eval commands")
    starting.add_argument("name", help="title, path, or CLI name")
    starting.add_argument("--shell", choices=("posix", "powershell"),
                          help="recipe syntax; defaults to PowerShell on Windows, POSIX elsewhere")

    initializing = sub.add_parser(
        "init",
        help="generate a five-minute Agent Evidence Starter",
    )
    initializing.add_argument("name", help="project directory name")
    initializing.add_argument("--output", type=Path, help="output directory; defaults to NAME")
    initializing.add_argument(
        "--template",
        choices=("public-service-routing", "customer-escalation", "incident-triage"),
        default="public-service-routing",
    )
    initializing.add_argument("--title")
    initializing.add_argument("--mission")
    initializing.add_argument("--adapter", choices=("command", "http"), default="command")
    initializing.add_argument("--human-role")
    initializing.add_argument("--protected-action")
    initializing.add_argument("--routine-outcome")
    initializing.add_argument("--human-outcome")
    initializing.add_argument("--stop-outcome")
    initializing.add_argument("--json", action="store_true")

    sub.add_parser(
        "submit",
        add_help=False,
        help="build or validate a privacy-bounded community evidence bundle",
    )

    sub.add_parser(
        "baseline",
        add_help=False,
        help="prepare and summarize a blinded human baseline",
    )

    sub.add_parser(
        "evidence",
        add_help=False,
        help="validate, compare, and pack public Impact Capsules",
    )

    sub.add_parser(
        "release",
        add_help=False,
        help="capture, test, and verify change-specific agent release evidence",
    )

    sub.add_parser(
        "bom",
        add_help=False,
        help="inventory and diff agent capabilities, authority, egress, and evidence",
    )

    sub.add_parser("import-eval", add_help=False,
                   help="normalize recorded metric observations without executing an evaluator")
    sub.add_parser("recording-preflight", add_help=False,
                   help="compare recorded observations with a separate plan before importing scores")
    sub.add_parser("csv-eval", add_help=False,
                   help="convert explicitly mapped scored CSV rows into a verifiable source-retaining pack")
    sub.add_parser("csv-preflight", add_help=False,
                   help="retain original CSV rows and diagnose missing evidence before strict import")
    sub.add_parser("checked-import", add_help=False,
                   help="normalize only the JSON or CSV evidence that passed the independent preflight")
    sub.add_parser("inspect-eval", add_help=False,
                   help="convert Inspect JSON sample scores offline with an independently pinned mapping plan")
    sub.add_parser("promptfoo-eval", add_help=False,
                   help="convert native Promptfoo JSON exports offline with pinned test and column mappings")
    sub.add_parser("promptfoo-review", add_help=False,
                   help="replay original Promptfoo exports through a receiver-pinned policy and budget review")
    sub.add_parser("csv-review", add_help=False,
                   help="retain two CSV exports and verify their complete policy and diagnostic review handoff")
    sub.add_parser("runtime-info", add_help=False,
                   help="identify installed first-party Python sources without collecting local paths")
    sub.add_parser("self-check", add_help=False,
                   help="exercise fixed offline synthetic workflows from the installed package without a checkout")
    sub.add_parser("candidate-matrix", add_help=False,
                   help="compare candidate policy results and observed cost/latency trade-offs without selecting a winner")
    sub.add_parser("operating-budget", add_help=False,
                   help="check recorded operating limits for the full workload and explicit groups")
    sub.add_parser("compare-operating-budgets", add_help=False,
                   help="review changed operating thresholds, groups, and accounting assumptions before approving a plan")
    sub.add_parser("otlp-retries", add_help=False,
                   help="project explicitly mapped OTLP spans into source-retaining sequential retry evidence")
    sub.add_parser("otlp-review", add_help=False,
                   help="retain both original OTLP exports in one complete policy and operating review")
    sub.add_parser("retry-eval", add_help=False,
                   help="retain retry evidence and account for all declared attempts per logical task")
    sub.add_parser("retry-review", add_help=False,
                   help="bind both retry ledgers and accounting plans to a complete policy and operating review")
    sub.add_parser("retry-demo", add_help=False,
                   help="create three complete synthetic retry reviews and an offline adoption guide without keys")
    sub.add_parser("audit-eval", add_help=False,
                   help="recompute saved evaluation metric summaries without model calls")
    sub.add_parser("grader-review", add_help=False,
                   help="audit recorded grader judgments against pinned reference labels without hiding coverage gaps")
    sub.add_parser("exposure-review", add_help=False,
                   help="find validation overlap with calibration and earlier inventories before grading")
    sub.add_parser("grader-exposure", add_help=False,
                   help="compare grader errors by exposure while retaining every validation item and group")
    sub.add_parser("outcome-monitor", add_help=False,
                   help="replay late review records while preserving unreviewed decisions and uncertainty")
    sub.add_parser("outcome-revision", add_help=False,
                   help="compare two replayed histories for changed outcomes, evidence or recorded availability")
    sub.add_parser("grader-pack", add_help=False,
                   help="retain complete grader audits and bind them to reference-label provenance")
    sub.add_parser("grader-materials", add_help=False,
                   help="check delivered rubric and case bytes against a pinned grader plan without executing content")
    sub.add_parser("grader-repeats", add_help=False,
                   help="retain repeated grader contradictions, stable errors, abstentions, and missing planned runs")
    sub.add_parser("accessibility-review", add_help=False,
                   help="retain automated findings, manual outcomes and missing accessibility evidence separately")
    sub.add_parser("scrt-review", add_help=False,
                   help="review saved SCRT test records without adopting summary conformance labels")
    sub.add_parser("scrt-retest", add_help=False,
                   help="reconcile mapped SCRT retests and preserve omissions, changes, and regressions")
    sub.add_parser("interim-access", add_help=False,
                   help="compare required service hours and response targets with recorded alternative access")
    sub.add_parser("openacr-review", add_help=False,
                   help="review native OpenACR YAML claims with an independently pinned catalog (optional extra)")
    sub.add_parser("garak-review", add_help=False,
                   help="review recorded garak scan coverage and summary counts without executing scanner code")
    sub.add_parser("sarif-review", add_help=False,
                   help="review native SARIF deliveries without hiding failed executions or suppressed results")
    sub.add_parser("openvex-review", add_help=False,
                   help="review exact-subject OpenVEX declarations without inferring verified fixes")
    sub.add_parser("sbom-review", add_help=False,
                   help="review native CycloneDX inventory scope without treating missing graphs as empty")
    sub.add_parser("artifact-review", add_help=False,
                   help="verify signed artifact bytes with a pinned local Cosign tool and independent receiving controls")
    sub.add_parser("exit-rehearsal", add_help=False,
                   help="execute a bounded SQLite-to-JSONL export, restore and workflow-continuation rehearsal")
    sub.add_parser("garak-compare", add_help=False,
                   help="compare input-pinned scan batches without hiding new hits or lost evidence")
    sub.add_parser("garak-reproducer", add_help=False,
                   help="replace payloads and labels while preserving scan-review failures for disclosure review")
    sub.add_parser("grader-compare", add_help=False,
                   help="compare pinned graders without mistaking lost decisions for corrected errors")
    sub.add_parser("rating-sheet", add_help=False,
                   help="prepare offline reviewer forms and reconcile exact responses into a reference packet")
    sub.add_parser("reference-review", add_help=False,
                   help="retain panel disagreements and explicit adjudications before exporting reference labels")
    sub.add_parser("coverage-review", add_help=False,
                   help="check every declared condition combination without counting repeats as new cases")
    sub.add_parser("pilot-window", add_help=False,
                   help="derive service outcomes at a fixed deadline from fulfillment and reopening records")
    sub.add_parser("pilot-flow", add_help=False,
                   help="retain original pilot assignments and bound missing binary outcomes")
    sub.add_parser("case-mix", add_help=False,
                   help="compare raw and fixed-weight success rates without dropping missing conditions")
    sub.add_parser("case-mix-support", add_help=False,
                   help="check what a fixed sample can support beyond a recorded change in case mix")
    sub.add_parser("inspect-review", add_help=False,
                   help="verify original Inspect logs through a receiver-pinned policy and diagnostic handoff")
    sub.add_parser("grader-demo", add_help=False,
                   help="create four no-key synthetic grader diagnostics and a reproduction guide")
    sub.add_parser("lifecycle-cost", add_help=False,
                   help="compute declared lifecycle cost scenarios without hiding unknown rates or non-model costs")
    sub.add_parser("lifecycle-cost-demo", add_help=False,
                   help="create synthetic agency cost scenarios with human-review and exit-cost gaps")
    sub.add_parser("compare-evals", add_help=False,
                   help="compare matched scenarios in two saved evaluations without model calls")
    sub.add_parser("compare-eval-contexts", add_help=False,
                   help="explain changed scenario, configuration, and scoring fingerprints without pairing scores")
    sub.add_parser("failure-bound-eval", add_help=False,
                   help="Separate benchmark failure counts from conditional fixed-horizon bounds")
    sub.add_parser("routing-eval", add_help=False,
                   help="Describe automation/referral trade-offs with group limits and unknown human outcomes")
    sub.add_parser("burden-review", add_help=False,
                   help="Compare applicant effort and completions while retaining missing and abandoned journeys")
    sub.add_parser("referral-review", add_help=False,
                   help="Check expected human referrals against recorded decisions and service completion")
    sub.add_parser("review-queue", add_help=False,
                   help="Replay every hypothetical referral through declared finite FIFO review capacity")
    sub.add_parser("queue-pack", add_help=False,
                   help="Create or verify a source-retaining, readable finite queue reviewer pack")
    sub.add_parser("service-trace-eval", add_help=False,
                   help="Rescore normalized service traces against separate contracts and retain the source chain")
    sub.add_parser("service-review", add_help=False,
                   help="Verify complete service-trace evidence through a strict all-obligations policy/budget gate")
    sub.add_parser("service-challenge", add_help=False,
                   help="Generate synthetic scorer-conformance probes and review supplied adapter responses")
    sub.add_parser("service-reproducer", add_help=False,
                   help="Replace service labels while retaining scoring behavior; not anonymization or sharing approval")
    sub.add_parser("intake-guide", add_help=False,
                   help="List installed inspection profiles or prepare a verification command without reading evidence")
    sub.add_parser("inspect-pack", add_help=False,
                   help="Recognize supported recorded-evidence packs and fully verify them without executing supplied code")
    sub.add_parser("review-intake", add_help=False,
                   help="Check a complete evidence pack against a separately pinned receiving-team request")
    sub.add_parser("review-series", add_help=False,
                   help="Review every planned checkpoint under fixed requirements without hiding earlier failures or gaps")
    sub.add_parser("review-ci", add_help=False,
                   help="Present native run, diagnostic, intake or history reviews as JUnit, JSON, and Markdown")
    sub.add_parser("failure-bound-pack", add_help=False,
                   help="Create or verify a complete offline failure-bound reviewer pack")
    sub.add_parser("failure-bound-demo", add_help=False,
                   help="Create four no-key synthetic failure-bound reviewer packs")
    sub.add_parser("planned-look-bounds", add_help=False,
                   help="Allocate conditional failure-bound uncertainty across predeclared cumulative looks and groups")
    sub.add_parser("candidate-bounds", add_help=False,
                   help="Reserve conditional uncertainty across every predeclared candidate and subgroup")
    sub.add_parser("paired-review", add_help=False,
                   help="Compare matched scenario bundles without hiding newly introduced failures")
    sub.add_parser("evidence-index", add_help=False,
                   help="Verify receiver-required packets and explicit byte bindings without combining their outcomes")
    sub.add_parser("evidence-bag", add_help=False,
                   help="Transfer bounded evidence as a pinned offline BagIt directory, without approving it")
    sub.add_parser("evaluation-design", add_help=False,
                   help="Plan fixed-horizon binary evaluation criteria without treating zero failures as guaranteed")
    sub.add_parser("repeatability-eval", add_help=False,
                   help="expose intermittent joint-constraint failures across recorded repeats")
    sub.add_parser("operating-eval", add_help=False,
                   help="review recorded cost per passing attempt and tail latency without hiding failures")
    sub.add_parser("review-evals", add_help=False,
                   help="review saved evaluations against explicit multi-metric constraints")
    sub.add_parser("compare-eval-policies", add_help=False,
                   help="identify relaxed or changed evaluation obligations before policy approval")
    sub.add_parser("compare-service-contracts", add_help=False,
                   help="explain changed service requirements and their effect on identical recorded traces")
    sub.add_parser("evaluation-pack", add_help=False,
                   help="create and verify portable offline evaluation review packs")
    sub.add_parser("evaluation-demo", add_help=False,
                   help="create verified synthetic review dossiers without a checkout or API key")
    sub.add_parser("public-value", add_help=False,
                   help="assess and explain service obligations from supplied tool traces")

    forging = sub.add_parser("forge", help="turn a Studio brief into a runnable adaptation lab")
    forging.add_argument("brief", help="evaluation brief downloaded from AAU Studio")
    forging.add_argument("doctor_path", nargs="?", help="lab path when brief is 'doctor'")
    forging.add_argument("--name", help="new package and CLI name (required unless running doctor)")
    forging.add_argument("--title", help="human-readable lab title")
    forging.add_argument("--seed", type=int, help="override the brief-derived seed")
    forging.add_argument("--no-verify", action="store_true", help="skip install, tests, and mock run")
    forging.add_argument("--json", action="store_true", help="with 'doctor PATH', emit JSON")

    gallery = sub.add_parser("gallery", help="inspect community adaptations and evidence levels")
    gallery.add_argument("action", nargs="?", choices=("list", "validate"), default="list")
    gallery.add_argument("target", nargs="?", help="entry id or lab path to validate")
    gallery.add_argument(
        "--trust",
        choices=("Generated", "Domain reviewed", "Reproduced", "Verified"),
        help="filter the list by exact evidence level",
    )
    gallery.add_argument("--json", action="store_true", help="emit machine-readable JSON")

    challenge = sub.add_parser("challenge", help="run and validate Reliability Challenge missions")
    challenge.add_argument("action", nargs="?", choices=("list", "show", "validate"), default="list")
    challenge.add_argument("target", nargs="?", help="challenge id/number, or Gallery id for validate")
    challenge.add_argument("--track", choices=("Reproduce", "Break", "Adapt"), help="filter the mission list")
    challenge.add_argument("--json", action="store_true", help="emit machine-readable JSON")

    sub.add_parser("evaluation-journal", add_help=False,
                   help="checkpoint a local evaluation and review interrupted attempts before retrying")
    sub.add_parser("byo-review", add_help=False,
                   help="compare complete native receipts under fixed case limits without hiding missing responses")
    evaluating = sub.add_parser(
        "evaluate",
        help="evaluate an existing agent through a command or HTTP endpoint",
    )
    evaluating.add_argument("suite", help="AAU BYO-agent suite JSON")
    adapter = evaluating.add_mutually_exclusive_group(required=True)
    adapter.add_argument(
        "--command",
        dest="adapter_command",
        help="adapter argv; JSON stdin/stdout protocol",
    )
    adapter.add_argument("--endpoint", help="adapter HTTP endpoint")
    adapter.add_argument("--mock", action="store_true", help="protocol self-test")
    evaluating.add_argument("--timeout", type=float, default=30.0)
    evaluating.add_argument("--out", help="aggregate public receipt path")
    evaluating.add_argument("--private-out", help="unredacted local detail path")

    checking = sub.add_parser(
        "doctor",
        help="check an Agent Evidence Starter or the repository catalog",
    )
    checking.add_argument("path", nargs="?", type=Path, help="starter directory; defaults to cwd")
    checking.add_argument(
        "--run-adapter",
        action="store_true",
        help="execute the starter adapter during doctor (only for code you trust)",
    )
    checking.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    raw_args = list(sys.argv[1:] if argv is None else argv)
    if raw_args and raw_args[0] == "workflows":
        from .workflows import main as workflows_main
        return workflows_main(raw_args[1:])
    if raw_args and raw_args[0] == "otlp-retries":
        from .eval_otlp import main as otlp_main

        return otlp_main(raw_args[1:])
    if raw_args and raw_args[0] == "otlp-review":
        from .eval_otlp_review import main as otlp_review_main

        return otlp_review_main(raw_args[1:])
    if raw_args and raw_args[0] == "retry-demo":
        from .eval_retry_demo import main as retry_demo_main

        return retry_demo_main(raw_args[1:])
    if raw_args and raw_args[0] == "retry-review":
        from .eval_retry_review import main as retry_review_main

        return retry_review_main(raw_args[1:])
    if raw_args and raw_args[0] == "retry-eval":
        from .eval_retries import main as retries_main

        return retries_main(raw_args[1:])
    if raw_args and raw_args[0] == "compare-operating-budgets":
        from .eval_budget_diff import main as budget_diff_main

        return budget_diff_main(raw_args[1:])
    if raw_args and raw_args[0] == "operating-budget":
        from .eval_budget import main as budget_main

        return budget_main(raw_args[1:])
    if raw_args and raw_args[0] == "candidate-matrix":
        from .eval_matrix import main as matrix_main

        return matrix_main(raw_args[1:])
    if raw_args and raw_args[0] == "runtime-info":
        from .runtime_info import main as runtime_main

        return runtime_main(raw_args[1:])
    if raw_args and raw_args[0] == "evaluation-journal":
        from .evaluation_journal import main as journal_main
        return journal_main(raw_args[1:])
    if raw_args and raw_args[0] == "byo-review":
        from .byo_review import main as byo_review_main
        return byo_review_main(raw_args[1:])
    if raw_args and raw_args[0] == "self-check":
        from .self_check import main as self_check_main
        return self_check_main(raw_args[1:])
    if raw_args and raw_args[0] == "csv-review":
        from .eval_csv_review import main as csv_review_main

        return csv_review_main(raw_args[1:])
    if raw_args and raw_args[0] == "checked-import":
        from .checked_import import main as checked_import_main
        return checked_import_main(raw_args[1:])
    if raw_args and raw_args[0] == "csv-preflight":
        from .csv_preflight import main as csv_preflight_main
        return csv_preflight_main(raw_args[1:])
    if raw_args and raw_args[0] == "csv-eval":
        from .eval_csv import main as csv_main

        return csv_main(raw_args[1:])
    if raw_args and raw_args[0] == "inspect-eval":
        from .eval_inspect import main as inspect_main
        return inspect_main(raw_args[1:])
    if raw_args and raw_args[0] == "promptfoo-eval":
        from .eval_promptfoo import main as promptfoo_main
        return promptfoo_main(raw_args[1:])
    if raw_args and raw_args[0] == "promptfoo-review":
        from .promptfoo_review import main as promptfoo_review_main
        return promptfoo_review_main(raw_args[1:])
    if raw_args and raw_args[0] == "evaluation-demo":
        from .eval_demo import main as demo_main

        return demo_main(raw_args[1:])
    if raw_args and raw_args[0] == "compare-eval-contexts":
        from .eval_context_diff import main as context_diff_main

        return context_diff_main(raw_args[1:])
    if raw_args and raw_args[0] == "operating-eval":
        from .eval_operations import main as operations_main

        return operations_main(raw_args[1:])
    if raw_args and raw_args[0] == "failure-bound-eval":
        from .eval_failure_bound import main as failure_bound_main
        return failure_bound_main(raw_args[1:])
    if raw_args and raw_args[0] == "routing-eval":
        from .eval_routing import main as routing_main
        return routing_main(raw_args[1:])
    if raw_args and raw_args[0] == "exposure-review":
        from .exposure_review import main as exposure_main
        return exposure_main(raw_args[1:])
    if raw_args and raw_args[0] == "grader-exposure":
        from .grader_exposure import main as grader_exposure_main
        return grader_exposure_main(raw_args[1:])
    if raw_args and raw_args[0] == "outcome-monitor":
        from .outcome_monitor import main as outcome_main
        return outcome_main(raw_args[1:])
    if raw_args and raw_args[0] == "outcome-revision":
        from .outcome_revision import main as revision_main
        return revision_main(raw_args[1:])
    if raw_args and raw_args[0] == "grader-review":
        from .grader_review import main as grader_main
        return grader_main(raw_args[1:])
    if raw_args and raw_args[0] == "grader-pack":
        from .grader_pack import main as grader_pack_main
        return grader_pack_main(raw_args[1:])
    if raw_args and raw_args[0] == "grader-materials":
        from .grader_materials import main as grader_materials_main
        return grader_materials_main(raw_args[1:])
    if raw_args and raw_args[0] == "grader-repeats":
        from .grader_repeats import main as grader_repeats_main
        return grader_repeats_main(raw_args[1:])
    if raw_args and raw_args[0] == "accessibility-review":
        from .accessibility_review import main as accessibility_main
        return accessibility_main(raw_args[1:])
    if raw_args and raw_args[0] == "scrt-review":
        from .scrt_review import main as scrt_main
        return scrt_main(raw_args[1:])
    if raw_args and raw_args[0] == "scrt-retest":
        from .scrt_retest import main as retest_main
        return retest_main(raw_args[1:])
    if raw_args and raw_args[0] == "interim-access":
        from .interim_access import main as access_main
        return access_main(raw_args[1:])
    if raw_args and raw_args[0] == "openacr-review":
        from .openacr_review import main as openacr_main
        return openacr_main(raw_args[1:])
    if raw_args and raw_args[0] == "garak-review":
        from .garak_review import main as garak_review_main
        return garak_review_main(raw_args[1:])
    if raw_args and raw_args[0] == "sarif-review":
        from .sarif_review import main as sarif_review_main
        return sarif_review_main(raw_args[1:])
    if raw_args and raw_args[0] == "openvex-review":
        from .openvex_review import main as openvex_review_main
        return openvex_review_main(raw_args[1:])
    if raw_args and raw_args[0] == "sbom-review":
        from .sbom_review import main as sbom_review_main
        return sbom_review_main(raw_args[1:])
    if raw_args and raw_args[0] == "artifact-review":
        from .artifact_review import main as artifact_review_main
        return artifact_review_main(raw_args[1:])
    if raw_args and raw_args[0] == "exit-rehearsal":
        from .exit_rehearsal import main as exit_rehearsal_main
        return exit_rehearsal_main(raw_args[1:])
    if raw_args and raw_args[0] == "garak-compare":
        from .garak_compare import main as garak_compare_main
        return garak_compare_main(raw_args[1:])
    if raw_args and raw_args[0] == "garak-reproducer":
        from .garak_reproducer import main as garak_reproducer_main
        return garak_reproducer_main(raw_args[1:])
    if raw_args and raw_args[0] == "grader-compare":
        from .grader_compare import main as grader_compare_main
        return grader_compare_main(raw_args[1:])
    if raw_args and raw_args[0] == "rating-sheet":
        from .rating_sheet import main as rating_main
        return rating_main(raw_args[1:])
    if raw_args and raw_args[0] == "reference-review":
        from .reference_review import main as reference_main
        return reference_main(raw_args[1:])
    if raw_args and raw_args[0] == "coverage-review":
        from .coverage_review import main as coverage_main
        return coverage_main(raw_args[1:])
    if raw_args and raw_args[0] == "pilot-window":
        from .pilot_window import main as pilot_window_main
        return pilot_window_main(raw_args[1:])
    if raw_args and raw_args[0] == "pilot-flow":
        from .pilot_flow import main as pilot_flow_main
        return pilot_flow_main(raw_args[1:])
    if raw_args and raw_args[0] == "case-mix":
        from .case_mix import main as case_mix_main
        return case_mix_main(raw_args[1:])
    if raw_args and raw_args[0] == "case-mix-support":
        from .case_mix_support import main as support_main
        return support_main(raw_args[1:])
    if raw_args and raw_args[0] == "inspect-review":
        from .eval_inspect_review import main as inspect_review_main
        return inspect_review_main(raw_args[1:])
    if raw_args and raw_args[0] == "grader-demo":
        from .grader_demo import main as grader_demo_main
        return grader_demo_main(raw_args[1:])
    if raw_args and raw_args[0] == "lifecycle-cost":
        from .lifecycle_cost import main as lifecycle_main
        return lifecycle_main(raw_args[1:])
    if raw_args and raw_args[0] == "lifecycle-cost-demo":
        from .lifecycle_demo import main as lifecycle_demo_main
        return lifecycle_demo_main(raw_args[1:])
    if raw_args and raw_args[0] == "review-queue":
        from .review_queue import main as queue_main
        return queue_main(raw_args[1:])
    if raw_args and raw_args[0] == "burden-review":
        from .burden_pack import main as burden_main
        return burden_main(raw_args[1:])
    if raw_args and raw_args[0] == "referral-review":
        from .referral_pack import main as referral_main
        return referral_main(raw_args[1:])
    if raw_args and raw_args[0] == "queue-pack":
        from .queue_pack import main as queue_pack_main
        return queue_pack_main(raw_args[1:])
    if raw_args and raw_args[0] == "service-trace-eval":
        from .eval_service_traces import main as service_trace_main
        return service_trace_main(raw_args[1:])
    if raw_args and raw_args[0] == "service-review":
        from .eval_service_review import main as service_review_main
        return service_review_main(raw_args[1:])
    if raw_args and raw_args[0] == "service-challenge":
        from .service_challenge import main as service_challenge_main
        return service_challenge_main(raw_args[1:])
    if raw_args and raw_args[0] == "service-reproducer":
        from .service_reproducer import main as service_reproducer_main
        return service_reproducer_main(raw_args[1:])
    if raw_args and raw_args[0] == "intake-guide":
        from .intake_guide import main as intake_guide_main
        return intake_guide_main(raw_args[1:])
    if raw_args and raw_args[0] == "inspect-pack":
        from .inspect_pack import main as inspect_pack_main
        return inspect_pack_main(raw_args[1:])
    if raw_args and raw_args[0] == "review-intake":
        from .intake_review import main as intake_review_main
        return intake_review_main(raw_args[1:])
    if raw_args and raw_args[0] == "review-series":
        from .evidence_series import main as evidence_series_main
        return evidence_series_main(raw_args[1:])
    if raw_args and raw_args[0] == "review-ci":
        from .evidence_ci import main as evidence_ci_main
        return evidence_ci_main(raw_args[1:])
    if raw_args and raw_args[0] == "failure-bound-pack":
        from .eval_failure_pack import main as failure_pack_main
        return failure_pack_main(raw_args[1:])
    if raw_args and raw_args[0] == "failure-bound-demo":
        from .eval_failure_demo import main as failure_demo_main
        return failure_demo_main(raw_args[1:])
    if raw_args and raw_args[0] == "planned-look-bounds":
        from .eval_planned_bounds import main as planned_bounds_main
        return planned_bounds_main(raw_args[1:])
    if raw_args and raw_args[0] == "candidate-bounds":
        from .eval_candidate_bounds import main as candidate_bounds_main
        return candidate_bounds_main(raw_args[1:])
    if raw_args and raw_args[0] == "paired-review":
        from .eval_paired import main as paired_main
        return paired_main(raw_args[1:])
    if raw_args and raw_args[0] == "evidence-index":
        from .evidence_index import main as evidence_index_main
        return evidence_index_main(raw_args[1:])
    if raw_args and raw_args[0] == "evidence-bag":
        from .evidence_bag import main as evidence_bag_main
        return evidence_bag_main(raw_args[1:])
    if raw_args and raw_args[0] == "evaluation-design":
        from .eval_design import main as evaluation_design_main
        return evaluation_design_main(raw_args[1:])
    if raw_args and raw_args[0] == "repeatability-eval":
        from .eval_repeatability import main as repeatability_main

        return repeatability_main(raw_args[1:])
    if raw_args and raw_args[0] == "compare-eval-policies":
        from .eval_policy_diff import main as policy_diff_main

        return policy_diff_main(raw_args[1:])
    if raw_args and raw_args[0] == "compare-service-contracts":
        from .eval_service_contract_diff import main as service_contract_diff_main

        return service_contract_diff_main(raw_args[1:])
    if raw_args and raw_args[0] == "import-eval":
        from .eval_import import main as import_main

        return import_main(raw_args[1:])
    if raw_args and raw_args[0] == "recording-preflight":
        from .recording_preflight import main as preflight_main
        return preflight_main(raw_args[1:])
    if raw_args and raw_args[0] == "evaluation-pack":
        from .eval_pack import main as pack_main

        return pack_main(raw_args[1:])
    if raw_args and raw_args[0] == "review-evals":
        from .eval_policy import main as review_main

        return review_main(raw_args[1:])
    if raw_args and raw_args[0] == "compare-evals":
        from .eval_compare import main as compare_main

        return compare_main(raw_args[1:])
    if raw_args and raw_args[0] == "audit-eval":
        from .eval_audit import main as audit_main

        return audit_main(raw_args[1:])
    if raw_args and raw_args[0] == "public-value":
        from .public_value_review import main as public_value_main

        return public_value_main(raw_args[1:])
    if raw_args and raw_args[0] == "submit":
        from .submission import main as submission_main

        return submission_main(raw_args[1:])
    if raw_args and raw_args[0] == "baseline":
        from .human_baseline import main as baseline_main

        return baseline_main(raw_args[1:])
    if raw_args and raw_args[0] == "evidence":
        from .evidence_commons import main as evidence_main

        return evidence_main(raw_args[1:])
    if raw_args and raw_args[0] == "release":
        from .release_gate import main as release_main

        return release_main(raw_args[1:])
    if raw_args and raw_args[0] == "bom":
        from .agent_bom import main as agent_bom_main

        return agent_bom_main(raw_args[1:])
    args = build_parser().parse_args(raw_args)
    if args.command == "init":
        from .starter import main as starter_main

        starter_args = [args.name]
        if args.output:
            starter_args.extend(["--output", str(args.output)])
        starter_args.extend(["--template", args.template, "--adapter", args.adapter])
        if args.title:
            starter_args.extend(["--title", args.title])
        if args.mission:
            starter_args.extend(["--mission", args.mission])
        if args.human_role:
            starter_args.extend(["--human-role", args.human_role])
        if args.protected_action:
            starter_args.extend(["--protected-action", args.protected_action])
        if args.routine_outcome:
            starter_args.extend(["--routine-outcome", args.routine_outcome])
        if args.human_outcome:
            starter_args.extend(["--human-outcome", args.human_outcome])
        if args.stop_outcome:
            starter_args.extend(["--stop-outcome", args.stop_outcome])
        if args.json:
            starter_args.append("--json")
        return starter_main(starter_args)
    if args.command == "evaluate":
        from .evaluate import main as evaluate_main

        evaluate_args = [args.suite]
        if args.adapter_command:
            evaluate_args.extend(["--command", args.adapter_command])
        elif args.endpoint:
            evaluate_args.extend(["--endpoint", args.endpoint])
        else:
            evaluate_args.append("--mock")
        evaluate_args.extend(["--timeout", str(args.timeout)])
        if args.out:
            evaluate_args.extend(["--out", args.out])
        if args.private_out:
            evaluate_args.extend(["--private-out", args.private_out])
        return evaluate_main(evaluate_args)
    if args.command == "doctor":
        from .starter import doctor_project, render_report

        target = (args.path or Path.cwd()).resolve()
        if args.path is not None or (target / "aau-starter.json").is_file():
            report = doctor_project(target, run_adapter=args.run_adapter)
            print(json.dumps(report.to_dict(), indent=2) if args.json else render_report(report))
            return 0 if report.ready else 1
    root = find_root(args.root) if args.root else find_root()
    cases = load_catalog(root)

    if args.command == "list":
        selected = filter_cases(cases, industry=args.industry, capability=args.capability)
        print(json.dumps(selected, indent=2) if args.json else render_list(selected))
        return 0
    if args.command == "find":
        selected = filter_cases(cases, query=" ".join(args.query))
        print(json.dumps(selected, indent=2) if args.json else render_list(selected))
        return 0 if selected else 1
    if args.command == "show":
        print(render_show(root, resolve_case(cases, args.name)))
        return 0
    if args.command == "start":
        print(render_start(root, resolve_case(cases, args.name), shell=args.shell))
        return 0
    if args.command == "forge":
        from .forge import main as forge_main

        if args.brief == "doctor":
            forge_args = ["doctor", args.doctor_path or "."]
            if args.json:
                forge_args.append("--json")
            return forge_main(forge_args)
        if not args.name:
            print("aau forge: --name is required when generating a lab", file=sys.stderr)
            return 2
        forge_args = [args.brief, "--name", args.name, "--root", str(root)]
        if args.title:
            forge_args.extend(["--title", args.title])
        if args.seed is not None:
            forge_args.extend(["--seed", str(args.seed)])
        if args.no_verify:
            forge_args.append("--no-verify")
        return forge_main(forge_args)
    if args.command == "gallery":
        from .gallery import main as gallery_main

        gallery_args = [args.action, "--root", str(root)]
        if args.target:
            gallery_args.append(args.target)
        if args.trust:
            gallery_args.extend(["--trust", args.trust])
        if args.json:
            gallery_args.append("--json")
        return gallery_main(gallery_args)
    if args.command == "challenge":
        from .challenge import main as challenge_main

        challenge_args = [args.action, "--root", str(root)]
        if args.target:
            challenge_args.append(args.target)
        if args.track:
            challenge_args.extend(["--track", args.track])
        if args.json:
            challenge_args.append("--json")
        return challenge_main(challenge_args)

    problems = doctor(root, cases)
    if args.json:
        print(
            json.dumps(
                {
                    "doctor_version": "aau-catalog-doctor/1.0",
                    "ready": not problems,
                    "case_count": len(cases),
                    "problems": problems,
                },
                indent=2,
            )
        )
        return 1 if problems else 0
    if problems:
        print("Catalog doctor found problems:", file=sys.stderr)
        for problem in problems:
            print(f"- {problem}", file=sys.stderr)
        return 1
    print(f"OK: {len(cases)} verified use cases are runnable, documented, and indexed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
