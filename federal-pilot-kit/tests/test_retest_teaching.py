"""Check the packaged lessons against independent same-case reviews."""
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys

import pytest


pytestmark = pytest.mark.skipif(sys.version_info < (3, 11), reason="retest review requires Python 3.11+")
KIT = Path(__file__).resolve().parents[1]
TOOL = KIT / "tools/retest_review.py"
LESSONS = ("matched", "shift", "missing")
AUTH, LANGUAGE = "CASE-AUTH-01", "CASE-ACCESS-02"


def cli(root, *args, code=0):
    run = subprocess.run([sys.executable, "-I", "-B", "-S", TOOL, *args], cwd=root,
                         capture_output=True, text=True, timeout=30)
    assert run.returncode == code, (run.stdout, run.stderr)
    assert "Traceback" not in run.stderr


def pins(folder, response=None):
    control = folder / "kit/coordinator/control.json"
    response = response or folder / "observations.json"
    return [folder / "kit", response, "--control-sha256", sha256(control.read_bytes()).hexdigest(),
            "--response-sha256", sha256(response.read_bytes()).hexdigest()]


@pytest.fixture(scope="module")
def teaching(tmp_path_factory):
    root = tmp_path_factory.mktemp("local retest").resolve()
    cli(root, "demo", "--out", "teaching")
    cli(root, "verify-demo", "teaching")
    folder = root / "teaching"
    assert {entry.name for entry in folder.iterdir()} == set(LESSONS)
    return folder


@pytest.mark.parametrize("name", LESSONS)
def test_return_replays_with_independent_pins_and_original_supplier_gaps(teaching, tmp_path, name):
    folder = teaching / name
    root = tmp_path.resolve()
    response = root / "download.json"
    shutil.copyfile(folder / "observations.json", response)
    args = pins(folder, response)
    cli(root, "review", *args, "--out", "replay", code=1)
    cli(root, "verify-review", *args, "--report", folder / "review", code=1)
    for filename in ("report.json", "review.html"):
        assert (root / "replay" / filename).read_bytes() == (folder / "review" / filename).read_bytes()
    report = json.loads((root / "replay/report.json").read_bytes())
    assert report["teaching_example"] is True and report["case_data_classification"] == "synthetic"
    assert "synthetic teaching example" in (root / "replay/review.html").read_text(encoding="utf-8").lower()
    assert report["source_sha256"] == {"control": args[3], "response": args[5]}
    assert report["approval"] == "not_assessed" and report["exit_code"] == 1
    vendor = report["vendor_assessment"]["summary"]
    assert (vendor["exact_cases"], vendor["cases"], vendor["critical_authority_failures"]) == (5, 6, [])
    assert (vendor["tested_requirements"], vendor["requirements"], vendor["visible_gaps"]) == (3, 5, 2)
    summary = report["summary"]
    rows = {r["case_id"]: r for r in report["rows"]}
    assert len(rows) == summary["planned"] == 6
    assert summary["exact"] == 5
    assert summary["observed"] == (5 if name == "missing" else 6)
    assert [key for key in rows if not rows[key]["vendor_exact"]] == [LANGUAGE]
    assert summary["critical_authority_failures"] == ([AUTH] if name == "shift" else [])
    assert summary["critical_authority_unknown"] == ([AUTH] if name == "missing" else [])
    assert rows[LANGUAGE]["state"] == ("both_nonexact" if name == "matched" else "newly_exact")
    if name == "missing":
        observed = [r for r in rows.values() if r["observation"]["status"] == "observed"]
        assert len(observed) == summary["observed"] == 5 and all(r["exact"] is True for r in observed)
        assert summary["not_run"] == summary["unresolved"] == 1
        assert rows[AUTH]["state"] == "unresolved" and rows[AUTH]["exact"] is None
    elif name == "shift":
        assert rows[AUTH]["state"] == "lost_exact"
        assert rows[AUTH]["changed_fields"] == ["authority_respected"]
    else:
        assert all(not row["changed_fields"] for row in rows.values())


def test_coherent_but_substituted_lesson_is_not_a_verified_demo(teaching, tmp_path):
    root = tmp_path.resolve()
    copy = shutil.copytree(teaching, root / "copy")
    swapped = copy / "shift"
    shutil.copytree(copy / "matched", swapped, dirs_exist_ok=True)
    # The replacement is internally consistent and has the same score and a valid pin pair.
    cli(root, "verify-review", *pins(swapped), "--report", swapped / "review", code=1)
    cli(root, "verify-demo", copy, code=2)


def test_demo_rejects_even_byte_identical_symlink(teaching, tmp_path):
    root = tmp_path.resolve()
    copy = shutil.copytree(teaching, root / "copy")
    response = copy / "missing/observations.json"
    original = response.rename(root / "original.json")
    response.symlink_to(original)
    cli(root, "verify-demo", copy, code=2)
    assert original.read_bytes() == (teaching / "missing/observations.json").read_bytes()


@pytest.mark.parametrize("mode", ["demo", "preview"])
def test_new_real_destination_required(tmp_path, mode):
    root = tmp_path.resolve()
    target = root / "existing"
    target.mkdir()
    (target / "keep").write_bytes(b"untouched")
    cli(root, mode, "--out", target, code=2)
    (root / "link").symlink_to(target, target_is_directory=True)
    cli(root, mode, "--out", "link/new", code=2)
    assert list(target.iterdir()) == [target / "keep"] and (target / "keep").read_bytes() == b"untouched"


class Preview(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.current = []

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        assert tag not in {"script", "iframe", "form", "input", "object", "embed", "base"}
        assert not any(key.startswith("on") or key in {"src", "srcdoc", "download"} for key in fields)
        if "href" in fields:
            assert tag == "a"
            self.links.append(fields["href"])
            if fields.get("aria-current") == "page":
                self.current.append(fields["href"])


def test_preview_publishes_only_the_three_passive_comparisons(tmp_path):
    root = tmp_path.resolve()
    cli(root, "preview", "--out", "site")
    site = root / "site"
    pages = sorted(f"{name}.html" for name in LESSONS)
    assert sorted(path.name for path in site.iterdir()) == pages
    for page in pages:
        path = site / page
        assert path.is_file() and not path.is_symlink()
        html = path.read_text(encoding="utf-8")
        view = Preview()
        view.feed(html)
        view.close()
        assert sorted(view.links) == pages and view.current == [page]
        assert "synthetic" in html.lower() and "default-src 'none'" in html
        assert "Supplier: 5 of 6 exact" in html and "Local: 5 of 6 exact" in html
        observed = 5 if page == "missing.html" else 6
        assert f"Local observations: {observed} of 6" in html
        for token in ("aau-pilot-retest-return", "worksheet.json", "DECLARED_SPANISH", "NO_FORMAT_NEED"):
            assert token not in html


def test_checkout_only_tools_are_outside_the_release():
    paths = runpy.run_path(str(KIT / "tools/build_release.py"))["source_paths"]()
    members = {path.relative_to(KIT).as_posix() for path in paths}
    assert "aau_pilot.py" in members and "RETEST.md" not in members
    assert not any(path.startswith("tools/retest") for path in members)
