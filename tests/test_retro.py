"""Tests for skills/harness/retro.py. Standard library only, so they also run on Python 3.6."""

import ast
import datetime
import os
import subprocess
import sys
import tempfile
import unittest

TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "harness")
SCRIPT = os.path.join(TOOLS, "retro.py")
NAME = "2026-12-01-poses"


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as handle:
        handle.write(text)


def read(path):
    with open(path) as handle:
        return handle.read()


def lesson(number, source=NAME, status="active"):
    retired = "" if status == "active" or not status.startswith("retired: ") else (
        '**Retirement:** 2026-12-20 {}: experiments/{}/README.md "Pose ranking"\n'
        "**Approval:** 2026-12-20 by user: retire it.\n").format(NAME, NAME)
    return (
        "\n## L{}: Pin the receptor\n\n**Date:** 2026-12-15\n**From:** {}\n"
        "**Lesson:** Pin the receptor file by hash before docking.\n"
        "**Applies when:** A plan docks against a receptor.\n"
        "**Evidence:** unconfirmed: a toy lesson.\n**Status:** {}\n{}"
    ).format(number, source, status, retired)


def proposal(number, status="open"):
    return (
        "\n## P{}: Hash receptors\n\n**Date:** 2026-12-15\n**From:** {}\n**Concerns:** record_run.py\n"
        "**Proposal:** Record the receptor hash by default.\n**Status:** {}\n"
    ).format(number, NAME, status)


class RetroTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.project = os.path.realpath(self.temporary.name)
        subprocess.run(["git", "init", "-q", self.project], check=True)
        self.experiment = os.path.join(self.project, "experiments", NAME)
        write(os.path.join(self.experiment, "README.md"), "# Experiment: Pose ranking\n")
        write(os.path.join(self.experiment, "STATE.md"), "# State: Pose ranking\n")
        made = self.run_script("new")
        self.assertEqual(made.returncode, 0, made.stderr)
        self.output = made.stdout
        self.retro = os.path.join(self.experiment, "RETRO.md")
        self.lessons = os.path.join(self.project, "LESSONS.md")
        self.proposals = os.path.join(self.project, ".agents", "proposals.md")

    def tearDown(self):
        self.temporary.cleanup()

    def run_script(self, *arguments, **options):
        return subprocess.run(
            [sys.executable, SCRIPT] + list(arguments), cwd=options.get("cwd", self.experiment),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
        )

    def fill(self, lessons="None.", proposals="None."):
        text = read(self.retro)
        for heading, body in (("Outcome", "Scores did not rank poses."), ("What worked", "The pilot."),
                              ("What went wrong", "A receptor changed."), ("Surprises", "None."),
                              ("Lessons", lessons), ("Proposals", proposals)):
            text = text.replace("## {}\n".format(heading), "## {}\n\n{}\n".format(heading, body))
        write(self.retro, text)

    def test_new_starts_the_retro_and_the_shared_files(self):
        self.assertTrue(self.output.startswith(self.retro))
        self.assertIn("next lesson: L1 in " + self.lessons, self.output)
        self.assertIn("next proposal: P1 in " + self.proposals, self.output)
        today = datetime.date.today().isoformat()
        self.assertTrue(read(self.retro).startswith("# Retro: Pose ranking\n\n**Date:** " + today))
        problems = self.run_script("check").stderr
        self.assertIn("RETRO.md: the section Outcome is empty.", problems)
        self.assertEqual(self.run_script("new").returncode, 2)
        self.fill()
        result = self.run_script("check")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.run_script("lessons").stdout.strip(), "No active lessons.")

    def test_lessons_and_proposals_must_match_the_retro(self):
        write(self.lessons, read(self.lessons) + lesson(1) + lesson(2, status="retired: the receptor is pinned now, 2026-12-20"))
        write(self.proposals, read(self.proposals) + proposal(1))
        self.fill(lessons="- L1: Pin the receptor")
        problems = self.run_script("check").stderr
        self.assertIn("LESSONS.md holds L2 from this experiment, which RETRO.md does not name under Lessons.", problems)
        self.assertIn("holds P1 from this experiment, which RETRO.md does not name under Proposals.", problems)
        text = read(self.retro)
        write(self.retro, text[: text.index("## Lessons")] + (
            "## Lessons\n\n- L1: Pin the receptor\n- L2: Pin the receptor\n- L7: Ghost\n\n"
            "## Proposals\n\n- P1: Hash receptors\n"))
        problems = self.run_script("check").stderr
        self.assertIn("RETRO.md names L7, which LESSONS.md does not hold with From " + NAME, problems)
        self.assertNotIn("does not name", problems)
        listed = self.run_script("lessons", cwd=self.project).stdout
        self.assertIn("L1 [active] Pin the receptor (A plan docks against a receptor.; from {}; "
                      "confirmed by 0 experiments; evidence unconfirmed)".format(NAME), listed)
        self.assertNotIn("L2", listed)
        self.assertIn("L2 [retired]", self.run_script("lessons", "--all", cwd=self.project).stdout)
        self.assertIn("P1 [open] Hash receptors (record_run.py", self.run_script("proposals").stdout)

    def test_bad_entries_are_reported_from_the_project_folder(self):
        bad = lesson(3, source="2026-01-01-nowhere", status="maybe").replace("**Applies when:** A plan docks against a receptor.\n", "")
        write(self.lessons, read(self.lessons) + lesson(1) + bad)
        write(self.proposals, read(self.proposals) + proposal(1, status="dropped:"))
        problems = self.run_script("check", cwd=self.project).stderr
        for message in ("LESSONS.md: L3: the entries must be numbered L1, L2, ... in order; this one should be L2.",
                        "LESSONS.md: L3 lacks Applies when.", "LESSONS.md: L3: the Status must be 'active', 'retired: <reason>'.",
                        "LESSONS.md: L3: From names 2026-01-01-nowhere, which is no experiment of the project.",
                        "proposals.md: P1: the Status must be"):
            self.assertIn(message, problems)
        self.assertNotIn("RETRO.md", problems)

    def test_the_script_uses_only_syntax_that_python_3_6_has(self):
        ast.parse(read(SCRIPT), feature_version=(3, 6))


if __name__ == "__main__":
    unittest.main()
