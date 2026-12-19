"""Tests for skills/harness/questionnaire.py. Standard library only, so they also run on Python 3.6."""

import ast
import datetime
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "harness")
SCRIPT = os.path.join(TOOLS, "questionnaire.py")
STATE = os.path.join(TOOLS, "experiment-template", "STATE.md")


def write(path, text):
    with open(path, "w") as handle:
        handle.write(text)


def read(path):
    with open(path) as handle:
        return handle.read()


FILLED = {
    "TITLE": "Which assay counts as a hit",
    "**From:** FROM": "**From:** Ana",
    "## Purpose\n": "## Purpose\n\nThe threshold of a hit waits on your assay.\n",
    "## Context\n": "## Context\n\nWe rank docked poses and test the top ones.\n",
    "## How to answer\n": "## How to answer\n\nFive minutes; reply by email.\n",
    "## Questions\n": (
        "## Questions\n\n**Q1.** What IC50 counts as a hit?\n_Why it matters:_ It sets the threshold.\n> (answer)\n\n"
        "**Q2.** How many compounds fit in one plate?\n_Why it matters:_ It caps the list.\n> (answer)\n"
    ),
}


class QuestionnaireTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.folder = os.path.join(os.path.realpath(self.temporary.name), "experiments", "2026-12-15-hits")
        os.makedirs(self.folder)
        write(os.path.join(self.folder, "PLAN.md"), "# Plan: Hits\n")
        shutil.copy(STATE, os.path.join(self.folder, "STATE.md"))
        made = self.run_script("new", "hit-threshold", "--to", "Bruno, assay lab")
        self.assertEqual(made.returncode, 0, made.stderr)
        self.path = made.stdout.strip()
        self.name = datetime.date.today().isoformat() + "-hit-threshold"

    def tearDown(self):
        self.temporary.cleanup()

    def run_script(self, *arguments, cwd=None):
        return subprocess.run(
            [sys.executable, SCRIPT] + list(arguments), cwd=cwd or self.folder,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
        )

    def edit(self, path, replacements):
        text = read(path)
        for old, new in replacements.items():
            self.assertIn(old, text)
            text = text.replace(old, new, 1)
        write(path, text)

    def pending(self, entry):
        self.edit(os.path.join(self.folder, "STATE.md"), {"\nNone.\n\n## History": "\n" + entry + "\n\n## History"})

    def test_new_starts_an_unfinished_questionnaire_inside_an_experiment(self):
        self.assertEqual(self.path, os.path.join(self.folder, "questionnaires", self.name + ".md"))
        self.assertIn("**To:** Bruno, assay lab", read(self.path))
        problems = self.run_script("check").stderr
        for message in ("the first line must read", "the From line must name a person",
                        "the section Purpose is empty", "there are no questions"):
            self.assertIn(message, problems)
        self.assertEqual(self.run_script("new", "hit-threshold", "--to", "x").returncode, 2)
        elsewhere = self.run_script("new", "other", "--to", "x", cwd=os.path.dirname(self.folder))
        self.assertEqual(elsewhere.returncode, 2)
        self.assertIn("inside an experiment folder", elsewhere.stderr)

    def test_a_draft_passes_with_unanswered_questions(self):
        self.edit(self.path, FILLED)
        result = self.run_script("check")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_sent_questionnaire_must_be_pending_in_state(self):
        self.edit(self.path, dict(FILLED, **{"`draft`": "`sent`"}))
        self.assertIn("must list `questionnaire {}` under Pending decisions".format(self.name),
                      self.run_script("check").stderr)
        self.pending("- 2026-12-15 questionnaire {}: the hit threshold.".format(self.name))
        result = self.run_script("check")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_an_answered_questionnaire_needs_answers_a_decision_and_no_pending_entry(self):
        self.edit(self.path, dict(FILLED, **{"`draft`": "`answered`"}))
        self.pending("- 2026-12-15 questionnaire {}: the hit threshold.".format(self.name))
        problems = self.run_script("check").stderr
        for message in ("Q1, Q2 still have no answer", "Anything else? has no answer",
                        "the section Decision must say what was decided and the ADR",
                        "must no longer list it under Pending decisions"):
            self.assertIn(message, problems)
        text = read(self.path).replace("> (answer)", "> 10 µM.", 1).replace("> (answer)", "> 96, minus controls.", 1)
        text = text.replace("> (answer)", "> no answer")
        text = text.replace("## Decision\n", "## Decision\n\nA hit is IC50 ≤ 10 µM: decisions/0003-hit-threshold.md.\n")
        write(self.path, text)
        self.edit(os.path.join(self.folder, "STATE.md"), {"- 2026-12-15 questionnaire {}: the hit threshold.".format(self.name): "None."})
        result = self.run_script("check")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_pending_entry_without_its_questionnaire_is_reported(self):
        self.edit(self.path, FILLED)
        self.pending("- 2026-12-15 questionnaire 2026-12-01-gone: the plate size.")
        self.assertIn("names questionnaire 2026-12-01-gone, which is not in questionnaires/",
                      self.run_script("check").stderr)

    def test_broken_questions_are_reported(self):
        self.edit(self.path, dict(FILLED, **{
            "_Why it matters:_ It caps the list.\n> (answer)\n": "\n**Q4.** Who runs it?\n_Why it matters:_ Planning.\n",
            "`draft`": "`asked`",
        }))
        problems = self.run_script("check").stderr
        for message in ("the status line must read", "Q2 lacks the line '_Why it matters:_",
                        "Q2 lacks an answer line", "numbered Q1, Q2, ... in order", "Q4 lacks an answer line"):
            self.assertIn(message, problems)

    def test_the_script_uses_only_syntax_that_python_3_6_has(self):
        ast.parse(read(SCRIPT), feature_version=(3, 6))


if __name__ == "__main__":
    unittest.main()
