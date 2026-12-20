"""Tests for skills/harness/reviews.py. Standard library only, so they also run on Python 3.6."""

import ast
import hashlib
import os
import subprocess
import sys
import tempfile
import unittest

TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "harness")
SCRIPT = os.path.join(TOOLS, "reviews.py")
sys.path.insert(0, TOOLS)
import reviews  # noqa: E402

FINDING = (
    "### {n}. A point\n- **Severity:** {severity}\n- **Role:** methods\n- **Where:** PLAN.md, Method\n"
    "- **Finding:** Something.\n- **Decision:** {decision}\n\n"
)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as handle:
        handle.write(text)


def review(findings="None.", kind="plan", roles="methods"):
    return "# Review: {}\n\n**Date:** 2026-01-02\n**Roles:** {}\n\n## Findings\n\n{}\n\n## Summary\n\nDone.\n".format(
        kind, roles, findings)


class ReviewsTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.folder = os.path.realpath(self.temporary.name)
        self.path = os.path.join(self.folder, "reviews", "2026-01-02-plan.md")

    def tearDown(self):
        self.temporary.cleanup()

    def run_script(self, *arguments):
        return subprocess.run(
            [sys.executable, SCRIPT] + list(arguments),
            cwd=self.folder,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,
        )

    def problems(self, text):
        write(self.path, text)
        return reviews.parse(self.path)[2]

    def test_a_review_without_findings_is_complete(self):
        self.assertEqual(self.problems(review()), [])

    def test_decided_findings_are_complete(self):
        findings = FINDING.format(n=1, severity="critical", decision="accepted: rewrote the method") + FINDING.format(
            n=2, severity="minor", decision="deferred: STATE.md, Pending decisions")
        self.assertEqual(self.problems(review(findings)), [])

    def test_each_problem_of_a_finding_is_listed(self):
        findings = FINDING.format(n=1, severity="huge", decision="maybe: later") + FINDING.format(
            n=3, severity="minor", decision="")
        found = " ".join(self.problems(review(findings)))
        self.assertIn("finding 1: the severity must be one of critical, major, minor", found)
        self.assertIn("finding 1: the decision must read", found)
        self.assertIn("numbered 1, 2, 3", found)
        self.assertIn("finding 3 lacks Decision", found)

    def test_the_header_lines_are_checked(self):
        found = " ".join(self.problems("# A review\n\n**Roles:**\n\n## Findings\n\nNone.\n\n## Summary\n\nDone.\n"))
        self.assertIn("'# Review: <kind>'", found)
        self.assertIn("**Date:** YYYY-MM-DD", found)
        self.assertIn("must name the roles", found)

    def test_new_writes_an_incomplete_skeleton_with_a_fresh_name(self):
        first = self.run_script("new", "plan")
        second = self.run_script("new", "plan")
        self.assertEqual((first.returncode, second.returncode), (0, 0), first.stderr + second.stderr)
        self.assertNotEqual(first.stdout.strip(), second.stdout.strip())
        self.assertTrue(second.stdout.strip().endswith("-plan-2.md"))
        kind, covers, problems = reviews.parse(os.path.join(self.folder, first.stdout.strip()))
        self.assertEqual(kind, "plan")
        self.assertTrue(any("Findings is empty" in problem for problem in problems))

    def test_seal_pins_the_files_and_covering_follows_them(self):
        report = os.path.join(self.folder, "report", "report.tex")
        write(report, "text\n")
        write(self.path, review(kind="report"))
        result = self.run_script("seal", self.path, "report/report.tex")
        self.assertEqual(result.returncode, 0, result.stderr)
        with open(report, "rb") as handle:
            digest = hashlib.sha256(handle.read()).hexdigest()
        with open(self.path) as handle:
            self.assertIn("**Covers:** `report/report.tex` sha256:" + digest, handle.read())
        self.assertEqual(reviews.covering(self.folder, "report", ["report/report.tex"]), self.path)
        self.assertIsNone(reviews.covering(self.folder, "plan", ["report/report.tex"]))
        write(report, "changed\n")
        self.assertIsNone(reviews.covering(self.folder, "report", ["report/report.tex"]))

    def test_seal_twice_keeps_one_covers_line(self):
        write(os.path.join(self.folder, "a.tex"), "a\n")
        write(self.path, review())
        self.run_script("seal", self.path, "a.tex")
        self.run_script("seal", self.path, "a.tex")
        with open(self.path) as handle:
            self.assertEqual(handle.read().count("**Covers:**"), 1)
        self.assertEqual(reviews.parse(self.path)[2], [])

    def test_seal_waits_for_every_accepted_critical_fix_in_a_patch_log(self):
        text = os.path.join(self.folder, "a.tex")
        write(text, "The split was random.\n")
        self.path = os.path.join(self.folder, "reviews", "2026-01-02-report.md")
        write(self.path, review(FINDING.format(n=1, severity="critical", decision="accepted: say the split")
                                + FINDING.format(n=2, severity="minor", decision="rejected: fine"), kind="report"))
        result = self.run_script("seal", self.path, "a.tex")
        self.assertEqual(result.returncode, 2)
        self.assertIn("critical finding 1 is in no patch log", result.stderr)
        log = os.path.join(self.folder, "reviews", "2026-01-02-report.patches.md")
        entry = "### 1. The split\n- **Severity:** critical\n- **Where:** a.tex\n- **Fix:** say it\n- **Status:** {}\n"
        header = "# Patch log\n\n**File:** `../a.tex`\n**Original:** `/gone/a.tex`\n**Cap:** 40 words\n\n## Patches\n\n"
        write(log, header + entry.format("escalated: needs the method rewritten"))
        result = self.run_script("seal", self.path, "a.tex")
        self.assertEqual(result.returncode, 2)
        self.assertIn("escalated, the user has not decided", result.stderr)
        self.assertEqual(reviews.review_files(self.folder), [self.path])
        write(log, header + entry.format("rewritten: the author rewrote the method"))
        result = self.run_script("seal", self.path, "a.tex")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_fourth_review_of_a_kind_needs_the_users_words(self):
        for _ in range(3):
            self.assertEqual(self.run_script("new", "plan").returncode, 0)
        self.assertEqual(self.run_script("new", "report").returncode, 0)
        refused = self.run_script("new", "plan")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("already holds 3 reviews of the kind plan", refused.stderr)
        self.assertEqual(self.run_script("new", "plan", "--more").returncode, 2)
        more = self.run_script("new", "plan", ".", "--more", "user:  one more,  after the new data")
        self.assertEqual(more.returncode, 0, more.stderr)
        with open(os.path.join(self.folder, more.stdout.strip())) as handle:
            self.assertIn("**More:** user: one more, after the new data\n", handle.read())

    def test_the_ledger_holds_what_the_user_declined_and_recurs_must_name_it(self):
        write(self.path, review(FINDING.format(n=1, severity="major", decision="rejected: the seeds are pinned")
                                + FINDING.format(n=2, severity="minor", decision="accepted: done")
                                + FINDING.format(n=3, severity="minor", decision="deferred: STATE.md")))
        log = os.path.join(self.folder, "reviews", "2026-01-02-plan.patches.md")
        header = "# Patch log\n\n**File:** `../a.tex`\n**Original:** `/gone/a.tex`\n**Cap:** 40 words\n\n## Patches\n\n"
        write(log, header + "### 4. Wordy\n- **Severity:** minor\n- **Where:** a.tex\n- **Quote:** \"in order to\"\n"
                            "- **Fix:** to\n- **Status:** dropped: the author likes it\n")
        result = self.run_script("ledger")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("- 2026-01-02-plan.md#1 (plan rejected, major): A point -- Something. "
                      "Reason: the seeds are pinned", result.stdout)
        self.assertIn("- 2026-01-02-plan.md#3 (plan deferred, minor)", result.stdout)
        self.assertNotIn("plan.md#2", result.stdout)
        self.assertIn("- 2026-01-02-plan.patches.md#4 (dropped): Wordy -- \"in order to\". "
                      "Reason: the author likes it", result.stdout)
        later = os.path.join(self.folder, "reviews", "2026-01-09-plan.md")
        recurs = FINDING.format(n=1, severity="major", decision="accepted: fixed") + "- **Recurs:** {}\n\n"
        cases = {
            "2026-01-02-plan.md#1: the runner ignores run.json": None,
            "2026-01-02-plan.patches.md#4: it now repeats three times": None,
            "2026-01-02-plan.md#2: again": "not a finding the user rejected",
            "2026-01-02-plan.md#1:": "must say what is new",
            "2026-01-09-plan.md#1: me": "this same review",
            "finding 1 of the plan review": "must read '<file>#<n>: <what is new>'",
        }
        for line, expected in cases.items():
            write(later, review(recurs.format(line)))
            found = " ".join(reviews.parse(later)[2])
            if expected is None:
                self.assertEqual(found, "", line)
            else:
                self.assertIn(expected, found, line)
        empty = tempfile.mkdtemp(dir=self.folder)
        self.assertIn("Nothing declined yet.", reviews.ledger(empty))

    def test_check_exits_one_on_a_problem(self):
        write(self.path, review(FINDING.format(n=1, severity="major", decision="")))
        result = self.run_script("check", self.path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("finding 1 lacks Decision", result.stderr)

    def test_the_script_uses_only_syntax_that_python_3_6_has(self):
        with open(SCRIPT) as handle:
            ast.parse(handle.read(), feature_version=(3, 6))


if __name__ == "__main__":
    unittest.main()
