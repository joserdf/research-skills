"""Tests for skills/harness/roadmap.py. Standard library only, so they also run on Python 3.6."""

import ast
import json
import os
import subprocess
import sys
import tempfile
import unittest

TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "harness")
SCRIPT = os.path.join(TOOLS, "roadmap.py")
FILLED = {
    "Question": "Do docking scores rank poses?",
    "Hypothesis": "Vina ranks the native pose first in most complexes.",
    "Prediction": "Top-1 success above 70% on PDBbind core.",
    "Refutation": "Top-1 success below 50%.",
    "Prior evidence": "[2024-silva-docking].",
    "Cost": "Two days of CPU.",
}


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as handle:
        handle.write(text)


def read(path):
    with open(path) as handle:
        return handle.read()


def filled(title="Docking scores", status="open", blocked=None, experiments="", answer=""):
    lines = ["# Question: " + title, "", "**Status:** " + status]
    if blocked is not None:
        lines.append("**Blocked by:** " + blocked)
    for name, text in list(FILLED.items()) + [("Experiments", experiments), ("Answer", answer)]:
        lines += ["", "## " + name, "", text]
    return "\n".join(lines) + "\n"


class RoadmapTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.project = os.path.realpath(self.temporary.name)
        subprocess.run(["git", "init", "-q", self.project], check=True)

    def tearDown(self):
        self.temporary.cleanup()

    def run_script(self, *arguments, **options):
        return subprocess.run(
            [sys.executable, SCRIPT] + list(arguments), cwd=options.get("cwd", self.project),
            input=options.get("input"), stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
        )

    def question(self, slug, text):
        write(os.path.join(self.project, "roadmap", slug + ".md"), text)

    def problems(self, *arguments):
        result = self.run_script("check", *arguments)
        self.assertEqual(result.returncode, 1, result.stdout)
        return result.stderr

    def test_new_starts_a_question_that_does_not_pass_until_filled(self):
        made = self.run_script("new", "docking-scores")
        self.assertEqual(made.returncode, 0, made.stderr)
        path = os.path.join(self.project, "roadmap", "docking-scores.md")
        self.assertEqual(made.stdout.strip(), path)
        self.assertIn("**Status:** open", read(path))
        problems = self.problems()
        self.assertIn("the title line still reads TITLE", problems)
        self.assertIn("the section Hypothesis is empty", problems)
        self.assertEqual(self.run_script("new", "docking-scores").returncode, 2)
        self.assertEqual(self.run_script("new", "Bad Slug").returncode, 2)

    def test_a_filled_question_passes_and_lists(self):
        self.question("docking-scores", filled())
        result = self.run_script("check")
        self.assertEqual(result.returncode, 0, result.stderr)
        listed = self.run_script("list").stdout
        self.assertEqual(listed.strip(), "docking-scores  [open]  Docking scores")

    def test_a_settled_question_needs_an_answer(self):
        self.question("docking-scores", filled(status="answered"))
        self.assertIn("a question answered needs the Answer section", self.problems())
        self.question("docking-scores", filled(status="dropped"))
        self.assertIn("why it was dropped", self.problems())
        self.question("docking-scores", filled(status="maybe"))
        self.assertIn("the status 'maybe' is not one of", self.problems())

    def test_in_experiment_needs_the_experiment_and_its_line(self):
        self.question("docking-scores", filled(status="in experiment pose-ranking"))
        problems = self.problems()
        self.assertIn("the experiment pose-ranking is neither in experiments/ nor in a worktree", problems)
        self.assertIn("the Experiments section does not name pose-ranking", problems)
        os.makedirs(os.path.join(self.project, "experiments", "pose-ranking"))
        self.question("docking-scores", filled(status="in experiment pose-ranking", experiments="- pose-ranking"))
        self.assertEqual(self.run_script("check").returncode, 0)

    def test_blockers_must_exist_form_no_cycle_and_hold_back_experiments(self):
        self.question("a", filled(blocked="b, ghost"))
        self.question("b", filled(blocked="a"))
        problems = self.problems()
        self.assertIn("roadmap/a.md: it is blocked by ghost, which is not in roadmap/", problems)
        self.assertIn("it blocks itself: a -> b -> a", problems)
        self.question("a", filled(blocked="b"))
        self.question("b", filled())
        self.assertIn("a  [open]  Docking scores  (blocked by b)", self.run_script("list").stdout)
        os.makedirs(os.path.join(self.project, "experiments", "x"))
        self.question("a", filled(status="in experiment x", blocked="b", experiments="- x"))
        self.assertIn("an experiment works on it while b is not answered", self.problems())
        self.question("b", filled(status="answered", answer="Yes [report of x]."))
        self.assertEqual(self.run_script("check").returncode, 0)
        self.assertNotIn("blocked by", self.run_script("list").stdout)

    def test_a_remote_body_is_checked_alike_but_keeps_blockers_native(self):
        result = self.run_script("check", "--body", "-", input=filled())
        self.assertEqual(result.returncode, 0, result.stderr)
        result = self.run_script("check", "--body", "-", input=filled(blocked="other"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("native relations", result.stderr)

    def test_the_backend_is_recorded_with_what_it_needs(self):
        self.assertEqual(self.run_script("backend").returncode, 1)
        refused = self.run_script("use", "github", "repo=me/project")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("needs root=...", refused.stderr)
        self.assertEqual(self.run_script("use", "plane", "repo=x").returncode, 2)
        write(os.path.join(self.project, ".agents", "research.json"), '{"language": "pt"}\n')
        used = self.run_script("use", "github", "repo=me/project", "root=12")
        self.assertEqual(used.returncode, 0, used.stderr)
        settings = json.loads(read(os.path.join(self.project, ".agents", "research.json")))
        self.assertEqual(settings, {"language": "pt", "roadmap": {"backend": "github", "repo": "me/project", "root": 12}})
        self.assertEqual(self.run_script("backend").returncode, 0)
        write(os.path.join(self.project, ".agents", "research.json"), '{"roadmap": {"backend": "plane"}}\n')
        lacks = self.run_script("backend")
        self.assertEqual(lacks.returncode, 1)
        self.assertIn("it lacks workspace, project, root", lacks.stdout)

    def test_it_works_from_a_worktree_on_the_project_folder(self):
        subprocess.run(["git", "-C", self.project, "commit", "-q", "--allow-empty", "-m", "start"], check=True,
                       env=dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                                GIT_COMMITTER_EMAIL="t@t"))
        worktree = os.path.join(self.project, ".worktrees", "x")
        subprocess.run(["git", "-C", self.project, "worktree", "add", "-q", "-b", "x", worktree], check=True)
        made = self.run_script("new", "from-worktree", cwd=worktree)
        self.assertEqual(made.stdout.strip(), os.path.join(self.project, "roadmap", "from-worktree.md"))
        self.question("from-worktree", filled(status="in experiment x", experiments="- x"))
        self.assertEqual(self.run_script("check", cwd=worktree).returncode, 0)

    def test_the_script_uses_only_syntax_that_python_3_6_has(self):
        ast.parse(read(SCRIPT), feature_version=(3, 6))


if __name__ == "__main__":
    unittest.main()
