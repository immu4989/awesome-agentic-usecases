"""Fast offline smoke for a trusted AAU checkout. No install, model, credentials or network needed."""
from __future__ import annotations

from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic


ROOT = Path(__file__).resolve().parents[4]
# Independent of the demo's generated controls: a flagged outcome is not a broken command.
EXAMPLES = {
    "pilot-flow": {
        "complete": 0, "attrition": 1, "crossover": 1,
        "no-follow-up": 1, "reversal": 1, "unequal": 1,
    },
    "pilot-window": {
        "complete": 0, "late-completion": 1, "reopened-before": 1, "reopened-after": 0,
        "partial": 1, "not-due": 1, "closed-only": 1, "late-record": 1,
    },
}
PYTHON = [sys.executable, "-I", "-B", "-S"]
ENTRY = (
    "import sys; sys.path.insert(0,sys.argv.pop(1));"
    "from aau_harness.catalog_cli import main; sys.exit(main())"
)


def require(ok, why):
    if not ok:
        raise ValueError(why)


def cli(work, args, expected):
    result = subprocess.run(
        [*PYTHON, "-c", ENTRY, ROOT / "harness/src", *args],
        cwd=work, capture_output=True, timeout=45, check=False,
    )
    require(result.returncode == expected,
            f"{args[0]} {args[1]}: expected exit {expected}, got {result.returncode}")
    if expected == 2:
        require((args[0].replace("-", "_") + "_rejected").encode() in result.stderr,
                "expected a verification rejection, not an argument parser error")


def probe(work, command, examples):
    bundle = work / command
    cli(work, [command, "demo", "--out", bundle], 0)
    pins = json.loads((bundle / "controls.json").read_bytes())
    require(pins.keys() == examples.keys(), f"{command}: review changed example inventory")
    fields = ("plan", "ledger") if command == "pilot-flow" else ("plan", "window", "records")
    for name, code in examples.items():
        packet = bundle / name
        check = [command, "verify", packet]
        for field in fields:
            check.extend([f"--{field}-sha256", pins[name][field + "_sha256"]])
        cli(work, check, code)
        report = json.loads((packet / "report.json").read_bytes())
        require(report["exit_code"] == code and report["approval"] == "not_assessed",
                f"{name}: inconsistent status or approval")
        if name == "attrition":
            bounds = report["analysis"]["contrast"]
            require(report["missing_outcomes"] == 10 and
                    bounds["lower"] == {"numerator": -1, "denominator": 5} and
                    bounds["upper"] == {"numerator": 3, "denominator": 10},
                    "attrition: expected ten missing and -20 to +30 percentage points")
        if name in {"reopened-before", "reopened-after"}:
            expected = "failure" if name == "reopened-before" else "success"
            require(report["rows"][0]["outcome"] == expected, f"{name}: wrong deadline state")
        if name == "complete":
            # Change only the fresh throwaway copy. A report edited after scoring must fail replay.
            target = packet / "review.html"
            require(target.is_file() and not target.is_symlink() and target.resolve().is_relative_to(work)
                    and target.stat().st_nlink == 1, "unsafe synthetic test destination")
            with target.open("ab") as output:
                output.write(b"<!-- changed -->")
            cli(work, check, 2)
    print(f"{command}: {len(examples)} expected results; changed report rejected")


def linked_review(work):
    """Check three independent numerical expectations and a cross-packet substitution."""
    root = work / "briefs"
    entry = ROOT / "harness/tools/pilot_brief.py"

    def call(args, code):
        completed = subprocess.run([*PYTHON, entry, *args], cwd=work, capture_output=True, timeout=45)
        require(completed.returncode == code, f"pilot-brief: {args[0]} expected exit {code}")
        if code == 2:
            require(b"Review rejected." in completed.stderr, "pilot-brief: not a verification rejection")

    def bounds(data, suffix=""):
        return tuple(Fraction(**data[key + suffix]) for key in ("lower", "upper"))

    call(["demo", "--out", root], 0)
    fields = ("plan", "window", "records", "strata")
    # Original rates in percentage points, then common-mix points, then elapsed seconds.
    expected = {
        "tradeoff": (1, (33, 33), (-7.5, -7.5), (937440, 937440)),
        "partial": (1, (33, 38), (-7.5, 5), (807840, 937440)),
        "placement": (1, (33, 38), (-7.5, 1.25), (807840, 937440)),
        "consistent": (0, (10, 10), (10, 10), (-537408, -537408)),
    }
    require({p.name for p in root.iterdir()} == set(expected), "pilot-brief: unexpected inventory")
    for name, (code, original, common, times) in expected.items():
        case = root / name
        inputs = [case / (field + ".json") for field in fields]
        controls = []
        for field, source in zip(fields, inputs):
            controls.extend([f"--{field}-sha256", sha256(source.read_bytes()).hexdigest()])
        check = ["verify", *inputs, *controls, "--report", case / "review"]
        call(check, code)
        data = json.loads((case / "review/report.json").read_bytes())
        require(data["exit_code"] == code and data["approval"] == "not_assessed"
                and data["human_review_required"] is True, f"{name}: unsupported disposition")
        require(tuple(x * 100 for x in bounds(data["endpoint_contrast"])) == original
                and tuple(x * 100 for x in bounds(data["workload"]["standardized"])) == common
                and bounds(data["time"]["contrast"], "_s") == times,
                f"{name}: deadline, common workload or elapsed time differs")
        if name in ("partial", "placement"):
            scenario = data["sensitivity"]["common_mix"]
            require(scenario["possible_at"] == 4
                    and scenario["guaranteed_at"] == (5 if name == "placement" else 4),
                    f"{name}: favorable-count threshold differs")
        if name == "tradeoff":
            # Same roster and clock, different coverage: keep the original report and controls.
            check[1 + fields.index("records")] = root / "partial/records.json"
            call(check, 2)
    print("pilot-brief: 4 linked comparisons; favorable counts checked; substituted event history rejected")


def main():
    start = monotonic()
    subprocess.run([*PYTHON, "docs/check_catalog.py"], cwd=ROOT, check=True, timeout=60)
    with TemporaryDirectory(prefix="aau-verify-") as scratch:
        for command, examples in EXAMPLES.items():
            probe(Path(scratch).resolve(), command, examples)
        linked_review(Path(scratch).resolve())
    print(f"Local catalog and synthetic pilot smoke only ({monotonic() - start:.1f}s); "
          "not full CI, a release check, or evidence of public benefit.")


if __name__ == "__main__":
    if len(sys.argv) != 1:
        sys.exit("Usage: python -I -B -S local.py")
    main()
