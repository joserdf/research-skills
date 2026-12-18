"""Tests for skills/harness/patchlog.py. Standard library only, so they also run on Python 3.6."""

import ast
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "harness")
SCRIPT = os.path.join(TOOLS, "patchlog.py")
sys.path.insert(0, TOOLS)
import patchlog  # noqa: E402

TEXT = (
    "We trained the model on 1,200 images and it is the case that the accuracy reached 0.93 "
    "which is a result that may suggest that the method works.\n"
    "\n"
    "In this section, we will discuss the second experiment. The second experiment repeated the first one "
    "with a different seed and a different split of the data into training, validation and test sets, "
    "keeping every other setting as it was in the first experiment, including the learning rate, "
    "the batch size, the number of epochs, the optimiser and its momentum, the augmentation and the "
    "early stopping rule.\n"
)

REVISE_LIST = """1. [A2] paragraph 1
   "it is the case that the accuracy reached 0.93"
   problem: an empty phrase before the result
   fix: "the accuracy reached 0.93"
2. [G1] paragraph 1
   "may suggest that the method works"
   problem: two stacked hedges
   fix: question
3. [F3] paragraph 2
   "In this section, we will discuss the second experiment."
   problem: writing about the document
   fix: delete the sentence
"""

REVIEW = """# Review: report

**Date:** 2026-01-02
**Roles:** methods

## Findings

### 1. The second experiment is not described
- **Severity:** critical
- **Role:** methods
- **Where:** report.tex, paragraph 2
- **Finding:** The split is not given.
- **Decision:** accepted: say which split

### 2. Wording
- **Severity:** minor
- **Role:** methods
- **Where:** report.tex, paragraph 1
- **Finding:** Wordy.
- **Decision:** rejected: the author likes it

## Summary

Done.
"""


def write(path, text):
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


class PatchlogTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.folder = os.path.realpath(self.temporary.name)
        self.file = os.path.join(self.folder, "report.tex")
        self.original = os.path.join(self.folder, "copy", "report.tex")
        self.log = os.path.join(self.folder, "patches.md")
        os.makedirs(os.path.dirname(self.original))
        write(self.file, TEXT)
        shutil.copy(self.file, self.original)

    def tearDown(self):
        self.temporary.cleanup()

    def run_script(self, *arguments):
        return subprocess.run([sys.executable, SCRIPT] + list(arguments), cwd=self.folder,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)

    def new(self, findings_text, *extra):
        findings = os.path.join(self.folder, "findings.md")
        write(findings, findings_text)
        result = self.run_script("new", self.file, self.original, self.log, "--findings", findings, *extra)
        self.assertEqual(result.returncode, 0, result.stderr)
        return read(self.log)

    def set_status(self, number, status):
        text = read(self.log)
        head, _, rest = text.partition("### {}. ".format(number))
        body, mark, tail = rest.partition("- **Status:**")
        line_end = tail.find("\n")
        write(self.log, head + "### {}. ".format(number) + body + mark + " " + status + tail[line_end:])

    def check(self):
        return self.run_script("check", self.log)

    def test_new_fills_the_entries_from_a_revise_list_critical_first(self):
        text = self.new(REVISE_LIST)
        self.assertIn("**File:** `report.tex`", text)
        self.assertIn("**Original:** `{}` sha256:".format(self.original), text)
        self.assertIn("**Cap:** 40 words", text)
        self.assertLess(text.index("### 2. [G1]"), text.index("### 1. [A2]"))
        self.assertLess(text.index("### 1. [A2]"), text.index("### 3. [F3]"))
        entries = {entry["number"]: entry for entry in patchlog.parse(self.log)[1]}
        self.assertEqual(entries[2]["severity"], "critical")
        self.assertEqual(entries[1]["severity"], "major")
        self.assertEqual(entries[3]["severity"], "minor")
        self.assertEqual(entries[3]["quote"], "In this section, we will discuss the second experiment.")
        self.assertEqual(self.check().returncode, 1)

    def test_new_takes_only_the_accepted_findings_of_a_review(self):
        text = self.new(REVIEW)
        self.assertIn("### 1. The second experiment is not described", text)
        self.assertIn("- **Fix:** say which split", text)
        self.assertNotIn("### 2.", text)

    def test_only_keeps_the_numbers_given_and_refuses_an_unknown_one(self):
        text = self.new(REVISE_LIST, "--only", "1,3")
        self.assertNotIn("### 2.", text)
        os.remove(self.log)
        findings = os.path.join(self.folder, "findings.md")
        result = self.run_script("new", self.file, self.original, self.log, "--findings", findings, "--only", "9")
        self.assertEqual(result.returncode, 2)
        self.assertIn("no entry 9", result.stderr)

    def test_new_refuses_to_overwrite_a_log(self):
        self.new(REVISE_LIST)
        result = self.run_script("new", self.file, self.original, self.log)
        self.assertEqual(result.returncode, 2)
        self.assertIn("written once", result.stderr)

    def test_small_patches_with_every_status_pass(self):
        self.new(REVISE_LIST)
        write(self.file, TEXT.replace("it is the case that the accuracy", "the accuracy").replace(
            "In this section, we will discuss the second experiment. ", ""))
        self.set_status(1, "applied")
        self.set_status(2, "dropped: the author keeps both hedges")
        self.set_status(3, "applied")
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("2 applied, 1 dropped", result.stderr)

    def test_a_skipped_critical_and_a_missing_status_fail(self):
        self.new(REVISE_LIST)
        self.set_status(2, "skipped: too hard")
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("entry 2 is critical and was skipped", result.stderr)
        self.assertIn("entry 1 has no status", result.stderr)

    def test_a_status_needs_its_reason(self):
        self.new(REVISE_LIST, "--only", "3")
        self.set_status(3, "skipped")
        self.assertIn("'skipped' needs its reason", self.check().stderr)

    def test_an_escalated_entry_waits_for_the_user(self):
        self.new(REVISE_LIST, "--only", "2")
        self.set_status(2, "escalated: narrowing the claim needs the paragraph rewritten")
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("waiting for the user's decision", result.stderr)
        self.assertIn("entry 2 (critical): narrowing the claim", result.stderr)

    def test_applied_with_the_quote_still_there_fails(self):
        self.new(REVISE_LIST, "--only", "3")
        self.set_status(3, "applied")
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("entry 3 is marked applied, but its quoted passage is still in the file", result.stderr)

    def test_a_rewrite_beyond_the_cap_fails_unless_a_rewritten_entry_covers_it(self):
        self.new(REVISE_LIST, "--only", "3")
        paragraph = TEXT.split("\n\n")[1]
        shorter = "The second experiment changed only the seed and the split; every other setting stayed.\n"
        write(self.file, TEXT.replace(paragraph, shorter))
        self.set_status(3, "applied")
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("words (cap 40) that no rewritten entry covers", result.stderr)
        self.set_status(3, "rewritten: the author approved a shorter paragraph")
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_the_cap_can_be_set(self):
        self.new(REVISE_LIST, "--only", "1", "--cap", "2")
        write(self.file, TEXT.replace("it is the case that the accuracy", "the accuracy"))
        self.set_status(1, "applied")
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("(cap 2)", result.stderr)

    def test_hunks_merge_changes_close_together(self):
        before = "a b c d e f g h i j k l m n o p q r"
        after = "a B c d e f g H i j k l m n o P q r"
        found = patchlog.hunks(before, after)
        self.assertEqual([(found_line, size) for found_line, _, _, size in found], [(1, 7), (1, 1)])

    def test_without_the_original_only_the_statuses_are_judged(self):
        self.new(REVISE_LIST, "--only", "3")
        self.set_status(3, "applied")
        os.remove(self.original)
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("only the statuses were judged", result.stderr)

    def test_runs_on_python_3_6(self):
        with open(SCRIPT, encoding="utf-8") as handle:
            ast.parse(handle.read(), feature_version=(3, 6))


if __name__ == "__main__":
    unittest.main()
