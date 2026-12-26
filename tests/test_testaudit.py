"""Tests for skills/harness/testaudit.py. Standard library only."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "harness")
SCRIPT = os.path.join(TOOLS, "testaudit.py")
sys.path.insert(0, TOOLS)
import testaudit  # noqa: E402

TEST = "def test_one():\n    assert 1 + 1 == 2\n\n\ndef test_two():\n    assert 1 + 1 == 2\n"


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def review(**extra):
    found = {"reviewer": "fresh agent", "summary": "Two tests, one duplicate.",
             "criteria": dict((name, "checked") for name in testaudit.CRITERIA),
             "findings": [{"criterion": "duplicate-case", "where": "tests/test_a.py", "evidence": "same body",
                           "recommendation": "cut test_two"}]}
    found.update(extra)
    return found


def collect(root, record, *extra):
    return audit("collect", "--root", root, "--tests", "tests", "--out", record, *extra)


def audit(*arguments):
    return subprocess.run([sys.executable, SCRIPT] + list(arguments), stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, universal_newlines=True)


def complete(record, folder, value):
    path = os.path.join(folder, "review.json")
    write(path, json.dumps(value))
    return audit("complete", record, "--review", path)


class TestAuditTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = os.path.join(os.path.realpath(self.temporary.name), "project")
        self.record = os.path.join(self.root, "experiments", "e", "reviews", "test-audits", "a.json")
        write(os.path.join(self.root, "tests", "test_a.py"), TEST)

    def tearDown(self):
        self.temporary.cleanup()

    def test_collect_needs_a_fresh_review_and_expires_when_the_tests_change(self):
        made = collect(self.root, self.record, "--budget", "60", "--", sys.executable, "-c", "pass")
        self.assertEqual(made.returncode, 0, made.stderr)
        found = testaudit.load(self.record)
        self.assertEqual(len(found["signals"]["identical_bodies"]), 1)
        self.assertEqual((found["run"]["exit_code"], found["over_budget"]), (0, False))
        self.assertEqual(audit("check", self.record).returncode, 1)
        criteria = dict((name, "checked") for name in testaudit.CRITERIA[:3])
        self.assertEqual(complete(self.record, self.temporary.name, review(criteria=criteria)).returncode, 2)
        self.assertEqual(complete(self.record, self.temporary.name, review()).returncode, 0)
        self.assertEqual(audit("check", self.record).returncode, 0)  # the open finding does not block
        self.assertIn("already has a review", complete(self.record, self.temporary.name, review()).stderr)
        self.assertIn("output exists", collect(self.root, self.record).stderr)
        write(os.path.join(self.root, "tests", "test_b.py"), "def test_three():\n    pass\n")
        self.assertIn("Test inputs changed", audit("check", self.record).stderr)

    def test_a_failing_command_is_recorded_and_no_tests_needs_a_reason(self):
        failed = collect(self.root, self.record, "--", sys.executable, "-c", "import sys; print('boom'); sys.exit(3)")
        self.assertEqual(failed.returncode, 1, failed.stderr)
        self.assertEqual(testaudit.load(self.record)["run"]["exit_code"], 3)
        self.assertIn("boom", testaudit.load(self.record)["run"]["output_tail"])
        other = os.path.join(self.root, "none.json")
        self.assertIn("--none", collect(self.root, other, "--none", "no code").stderr)
        empty = os.path.join(os.path.realpath(self.temporary.name), "empty")
        os.makedirs(empty)
        self.assertIn("--none", collect(empty, other).stderr)
        self.assertEqual(collect(empty, other, "--none", "a literature survey").returncode, 0)
        self.assertIn("must not run", collect(empty, other + "2", "--none", "x", "--", "true").stderr)

    def test_reporting_needs_a_current_audit(self):
        experiment = os.path.dirname(os.path.dirname(os.path.dirname(self.record)))
        self.assertEqual(testaudit.experiment_problems(experiment, "verifying", "active"), [])
        self.assertTrue(testaudit.experiment_problems(experiment, "reporting", "active"))
        collect(self.root, self.record)
        self.assertTrue(testaudit.experiment_problems(experiment, "reporting", "active"))
        complete(self.record, self.temporary.name, review())
        self.assertEqual(testaudit.experiment_problems(experiment, "reporting", "active"), [])
        self.assertEqual(testaudit.experiment_problems(experiment, "closed", "finished"), [])


if __name__ == "__main__":
    unittest.main()
