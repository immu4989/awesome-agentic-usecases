"""Test SPARQL result checking against original bytes, not the graph or its exporter."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


KIT = Path(__file__).resolve().parents[1]
NS = "https://immu4989.github.io/awesome-agentic-usecases/ns/pilot/"
VARIABLES = ["report", "run", "state", "beforeFile", "afterFile"]
SECOND = {"late": "arrived", "replaced": "revised", "withdrawn": "withdrawn"}


def pin(file):
    return sha256(file.read_bytes()).hexdigest()


def entity(file):
    return {"type": "uri", "value": NS + "sha256/" + pin(file)}


def bindings(folder):
    series = NS + "series/" + pin(folder / "series/plan.json") + "/"
    for run in ("run-01", "run-02", "run-03"):
        state = SECOND[folder.name] if run == "run-02" else "unchanged"
        row = {"report": entity(folder / "review/report.json"), "run": {"type": "uri", "value": series + run},
               "state": {"type": "literal", "value": state}}
        for side in ("before", "after"):
            path = folder / side / (run + ".json")
            if path.is_file():  # SPARQL omits unbound variables; JSON null is not a binding.
                row[side + "File"] = entity(path)
        yield row


@unittest.skipUnless(sys.version_info >= (3, 11), "requires Python 3.11+")
class InventoryQueryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name).resolve()
        subprocess.run([sys.executable, "-I", "-B", "-S", KIT / "tools/trial_delta.py", "demo", "--out", "lessons"],
                       cwd=cls.root, capture_output=True, check=True, timeout=30)
        cls.folders = [cls.root / "lessons" / name for name in SECOND]

    def setUp(self):
        self.rows = [row for folder in self.folders for row in bindings(folder)]

    def check(self, rows, *options, code=0):
        result = self.root / "results.srj"
        result.write_bytes(json.dumps({"head": {"vars": VARIABLES}, "results": {"bindings": rows}}).encode())
        run = subprocess.run([sys.executable, "-I", "-B", "-S", KIT / "queries/check_inventory.py",
                              result, *options], cwd=self.root, capture_output=True, text=True, timeout=30)
        self.assertEqual(run.returncode, code, (run.stdout, run.stderr))
        self.assertNotIn("Traceback", run.stderr)

    def test_merged_inventory_is_unordered(self):
        self.assertEqual(len(self.rows), 9)
        self.check(self.rows[::2] + self.rows[1::2], "--demo")

    def test_only_explicitly_pinned_reports_are_in_scope(self):
        first, second = [folder / "review/report.json" for folder in self.folders[:2]]
        args = ["--report", first, pin(first)]
        self.check(self.rows[:3], *args)
        self.check(self.rows[:6], "--report", second, pin(second), *args)
        self.check(self.rows[3:6], *args, code=2)

    def test_matching_rewritten_report_iri_does_not_override_the_original_pin(self):
        original = self.folders[0] / "review/report.json"
        self.check(self.rows[:3], "--report", original, "0" * 64, code=2)
        altered = self.root / "changed.json"
        altered.write_bytes(original.read_bytes() + b" ")
        for row in self.rows[:3]:
            row["report"] = entity(altered)
        self.check(self.rows[:3], "--report", altered, pin(original), code=2)

    def test_requires_each_planned_pair_exactly_once(self):
        self.check(self.rows[:-1], "--demo", code=2)
        self.check(self.rows + [self.rows[0]], "--demo", code=2)
        self.rows[2] = self.rows[0]  # Same cardinality and all five state counts unchanged.
        self.check(self.rows, "--demo", code=2)

    def test_revised_files_cannot_trade_roles_even_if_the_state_still_matches(self):
        revised = self.rows[4]
        revised["beforeFile"], revised["afterFile"] = revised["afterFile"], revised["beforeFile"]
        self.check(self.rows, "--demo", code=2)

    def test_report_scope_cannot_be_inferred_from_a_shared_plan_and_run(self):
        arrived, withdrawn = self.rows[1], self.rows[7]
        self.assertEqual(arrived["run"], withdrawn["run"])
        arrived["report"], withdrawn["report"] = withdrawn["report"], arrived["report"]
        self.check(self.rows, "--demo", code=2)

    def test_a_file_iri_is_not_a_literal_with_the_same_spelling(self):
        self.rows[1]["afterFile"]["type"] = "literal"
        self.check(self.rows, "--demo", code=2)
