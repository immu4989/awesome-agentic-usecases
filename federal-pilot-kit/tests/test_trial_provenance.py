"""Check the restricted N-Triples profile against bytes on disk, without importing the exporter."""
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


TOOLS = Path(__file__).resolve().parents[1] / "tools"
A = "https://immu4989.github.io/awesome-agentic-usecases/ns/pilot/"
P = "http://www.w3.org/ns/prov#"
TYPE = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"
HASH = A + "sha256/"


def pin(path):
    return sha256(path.read_bytes()).hexdigest()


@unittest.skipUnless(sys.version_info >= (3, 11), "requires Python 3.11+")
class ProvenanceTests(unittest.TestCase):
    def cli(self, *args, tool="trial_delta.py", code=0):
        run = subprocess.run([sys.executable, "-I", "-B", "-S", TOOLS / tool, *args],
                             cwd=self.root, capture_output=True, text=True, timeout=30)
        self.assertEqual(run.returncode, code, (run.stdout, run.stderr))
        return run.stdout

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.cli("demo", "--out", "teaching")

    def test_exact_graph_from_native_inventory_and_actual_files(self):
        self.cli("verify-demo", "teaching")
        for name in ("late", "replaced", "withdrawn"):
            folder = self.root / "teaching" / name
            raw = (folder / "review/provenance.nt").read_bytes()
            lines = raw.decode("ascii").splitlines(keepends=True)
            self.assertEqual(lines, sorted(set(lines)))
            pattern = re.compile(r"<([^<>\s]+)> <([^<>\s]+)> <([^<>\s]+)> \.\n")
            self.assertTrue(all(pattern.fullmatch(line) for line in lines))
            actual = {pattern.fullmatch(line).groups() for line in lines}
            result, plan = pin(folder / "review/report.json"), pin(folder / "series/plan.json")
            activity = A + "comparison/" + result
            expected = {(activity, TYPE, P + "Activity"), (HASH + result, TYPE, P + "Entity"),
                        (HASH + result, P + "wasGeneratedBy", activity), (activity, A + "seriesPlan", HASH + plan)}
            used = {HASH + plan}
            for side in ("before", "after"):
                text = self.cli("inspect-returns", folder / "series", folder / side, "--series-sha256", plan,
                                tool="trial_review.py")
                digest, = re.findall(r"^returns_sha256=([a-f0-9]{64})$", text, re.MULTILINE)
                inventory = HASH + digest
                used.add(inventory)
                expected.update({(activity, A + side + "Inventory", inventory), (inventory, TYPE, P + "Collection")})
                for run in ("run-01", "run-02", "run-03"):
                    slot = A + "series/" + plan + "/" + run
                    expected.add((HASH + plan, A + "plannedRun", slot))
                    path = folder / side / (run + ".json")
                    if path.is_file():
                        member = HASH + pin(path)
                        used.add(member)
                        expected.update({(inventory, P + "hadMember", member), (member, A + "forRun", slot)})
                    else:
                        expected.add((inventory, A + "missingRun", slot))
            expected.update((activity, P + "used", member) for member in used)
            expected.update((member, TYPE, P + "Entity") for member in used)
            self.assertEqual(actual, expected, name)  # No extra case content, local paths or chronology.

    def test_verify_rejects_changed_or_injected_links_even_in_canonical_order(self):
        path = self.root / "teaching/late/review/provenance.nt"
        original = path.read_bytes()
        extra = f"<{HASH}{'a' * 64}> <{P}wasRevisionOf> <{HASH}{'b' * 64}> .\n".encode()
        for modified in (original.replace(b"beforeInventory", b"afterInventory"), original + extra):
            changed = b"".join(sorted(set(modified.splitlines(keepends=True))))
            path.write_bytes(changed)
            self.cli("verify-demo", "teaching", code=2)
            self.assertEqual(path.read_bytes(), changed)
