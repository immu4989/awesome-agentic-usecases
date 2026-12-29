"""Offline regression examples for the AAU status check. Run with Python -I -B -S."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import published as status  # noqa: E402


HEAD = "a" * 40
OLD = "b" * 40


def run(file, number=1, **changes):
    data = dict(id=number, run_number=number, run_attempt=1, head_sha=HEAD, head_branch="main",
                event="push", path=".github/workflows/" + file, status="completed", conclusion="success")
    return {**data, **changes}


def report(*runs, **changes):
    payload = {"workflow_runs": list(runs), "total_count": len(runs)}
    return {"main": HEAD, "local_head": HEAD, "local_changes": False, "workbook_source": HEAD,
            **status.checks(payload, HEAD), **changes}


class StatusTests(unittest.TestCase):
    def setUp(self):
        self.base = [run("ci.yml"), run("security.yml")]
        self.all = [*self.base, run("pages.yml")]

    def test_published(self):
        self.assertTrue(status.verdict(report(*self.all), True))

    def test_commit_not_equivalent_to_contents(self):
        for changes in ({"local_head": OLD}, {"local_changes": True}):
            self.assertFalse(status.verdict(report(*self.all, **changes), False))

    def test_deployment_independent_of_checks(self):
        self.assertTrue(status.verdict(report(*self.base), False))
        self.assertFalse(status.verdict(report(*self.base), True))
        self.assertFalse(status.verdict(report(*self.all, workbook_source=OLD), True))

    def test_new_pending_or_failed_run_overrides_previous_success(self):
        for extra in ({"status": "queued", "conclusion": None}, {"status": "in_progress", "conclusion": None},
                      {"conclusion": "failure"}, {"conclusion": "cancelled"}, {"conclusion": "skipped"}):
            self.assertFalse(status.verdict(report(run("ci.yml", 9, **extra), *self.all), True))

    def test_success_from_another_ref_or_event_cannot_fill_a_gap(self):
        for changes in ({"head_sha": OLD}, {"head_branch": "dev"}, {"event": "schedule"},
                        {"event": "pull_request"}, {"path": ".github/workflows/other.yml"}):
            self.assertFalse(status.verdict(report(run("ci.yml"), run("security.yml", **changes)), False))
        self.assertTrue(status.verdict(report(*self.base, run("pages.yml", event="workflow_dispatch")), True))

    def test_incomplete_response(self):
        with self.assertRaises(ValueError):
            status.checks({"total_count": 4, "workflow_runs": self.all}, HEAD)

    def test_only_untracked_asset_directories_are_exempt(self):
        for raw, dirty in [(b"?? tmp/\0?? output/\0?? social-assets/\0", False),
                           (b"A  tmp/new.txt\0", True), (b"?? output-unrelated/\0", True),
                           (b"?? .agents/\0", True), (b" M README.md\0", True)]:
            with patch.object(status.subprocess, "check_output", side_effect=[HEAD.encode(), raw]):
                self.assertEqual(status.local_state(), (HEAD, dirty))

    def test_head_moved_mid_check(self):
        def ref(sha):
            return {"object": {"sha": sha}}
        with patch.object(status, "gh", side_effect=[ref(HEAD), {"total_count": 2, "workflow_runs": self.base},
                                                     ref(OLD)]), self.assertRaises(ValueError):
            status.snapshot(report(), False)


if __name__ == "__main__":
    unittest.main()
