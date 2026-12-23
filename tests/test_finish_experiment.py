"""Tests for skills/harness/finish_experiment.py. Standard library only, so they also run on Python 3.6."""

import ast
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

from direction_fixture import checkpoint

TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "harness")
RETRO = (
    "# Retro: A toy\n\n**Date:** 2026-01-09\n\n## Outcome\n\nIt answered.\n\n## What worked\n\nThe pilot.\n\n"
    "## What went wrong\n\nNothing.\n\n## Surprises\n\nNone.\n\n## Lessons\n\nNone.\n\n## Proposals\n\nNone.\n"
)
SCRIPT = os.path.join(TOOLS, "finish_experiment.py")
IDENTITY = {
    "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.org",
    "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.org",
}
IGNORED = ".worktrees/\n/outputs/\nexperiments/*/runs/*/outputs\nexperiments/*/report/build/\n"
WRITE_RESULTS = (
    "import os, sys\n"
    "open(os.path.join(sys.argv[1], 'summary.json'), 'w').write('{}\\n')\n"
    "open(os.path.join(sys.argv[1], 'outputs', 'table.csv'), 'w').write('a,b\\n1,2\\n')\n"
)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as handle:
        handle.write(text)


def template(name):
    with open(os.path.join(TOOLS, "experiment-template", name)) as handle:
        return handle.read()


def filled(name):
    """A template with a title and some text under every heading."""
    text = re.sub(r"(?m)^(## .+)$", r"\1\n\nSome text.", template(name).replace("TITLE", "A toy"))
    return text.replace("## Validators\n\nSome text.", "## Validators\n\nNone: a toy experiment.").replace(
        "## Measurements\n\nSome text.", "## Measurements\n\n- score: a toy score (evaluation: simulation)").replace(
        "## Citations\n\nSome text.", "## Citations\n\nNone.").replace(
        "## Waves\n\nSome text.", "## Waves\n\n### W1: toy\n- toy: dropped\n**Accepted:** 2026-12-15 by user: fine.")


class FinishExperimentTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.project = os.path.join(os.path.realpath(self.temporary.name), "my_project")
        write(os.path.join(self.project, ".gitignore"), IGNORED)
        write(os.path.join(self.project, "shared.txt"), "one\n")
        for filename in ("parked-ideas.md", "candidate-lessons.md"):
            with open(os.path.join(TOOLS, "retro-template", filename)) as handle:
                path = os.path.join(self.project, ".agents", filename)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                write(path, handle.read())
        self.git("init", "-q")
        self.git("config", "commit.gpgsign", "false")
        self.commit("Start")
        self.name = datetime.date.today().isoformat() + "-toy"
        self.worktree = os.path.join(self.project, ".worktrees", self.name)
        self.experiment = os.path.join(self.worktree, "experiments", self.name)
        created = self.run_in(self.project, [sys.executable, os.path.join(TOOLS, "new_experiment.py"), "toy"])
        self.assertEqual(created.returncode, 0, created.stderr)
        write(os.path.join(self.experiment, "PLAN.md"), filled("PLAN.md"))
        write(os.path.join(self.experiment, "README.md"), filled("README.md"))
        write(os.path.join(self.experiment, "STATE.md"), filled("STATE.md"))
        self.commit("Write the plan", folder=self.worktree)

    def tearDown(self):
        self.temporary.cleanup()

    def run_in(self, folder, command):
        return subprocess.run(
            command,
            cwd=folder,
            env=dict(os.environ, **IDENTITY),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,
        )

    def git(self, *arguments, **options):
        result = self.run_in(options.get("folder", self.project), ("git",) + arguments)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def commit(self, message, folder=None):
        self.git("add", "-A", folder=folder or self.project)
        self.git("commit", "-q", "-m", message, folder=folder or self.project)

    def set_status(self, status):
        if status == "finished":
            checkpoint(self.experiment)
        readme = os.path.join(self.experiment, "README.md")
        with open(readme) as handle:
            text = handle.read()
        changed = re.sub(r"(?m)^\*\*Status:\*\* `\w+`", "**Status:** `{}`".format(status), text)
        self.assertNotEqual(changed, text)
        write(readme, changed)
        phase = {"planned": "planning", "active": "executing"}.get(status, "closed")
        if phase == "closed":
            write(os.path.join(self.experiment, "RETRO.md"), RETRO)
        state = os.path.join(self.experiment, "STATE.md")
        with open(state) as handle:
            text = handle.read()
        write(state, re.sub(r"(?m)^\*\*Phase:\*\* `\w+`", "**Phase:** `{}`".format(phase), text))
        self.commit("Mark the experiment as " + status, folder=self.worktree)

    def record_a_run(self):
        write(os.path.join(self.experiment, "results.py"), WRITE_RESULTS)
        self.set_status("active")
        record = [sys.executable, os.path.join(TOOLS, "record_run.py"), "--label", "full", "--purpose", "Answer."]
        result = self.run_in(self.experiment, record + ["--", sys.executable, "results.py", "{run_dir}"])
        self.assertEqual(result.returncode, 0, result.stderr)
        listed = self.run_in(self.experiment, [sys.executable, os.path.join(TOOLS, "list_runs.py")])
        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.commit("Add the run", folder=self.worktree)
        (run,) = os.listdir(os.path.join(self.experiment, "runs"))
        with open(os.path.join(self.experiment, "runs", run, "run.json")) as handle:
            return run, json.load(handle)["code"]["commit"]

    def finish(self, folder=None, name=None):
        return self.run_in(folder or self.project, [sys.executable, SCRIPT, name or self.name])

    def assert_refused(self, result, message):
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn(message, result.stderr)

    def assert_nothing_changed(self, head):
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertTrue(os.path.isdir(self.worktree))
        self.git("show-ref", "--verify", "--quiet", "refs/heads/" + self.name)

    def assert_finished(self, result, subject):
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), os.path.join(self.project, "experiments", self.name))
        self.assertEqual(self.git("log", "-1", "--format=%s"), subject)
        self.assertEqual(len(self.git("log", "-1", "--format=%P").split()), 2)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertFalse(os.path.exists(self.worktree))
        self.assertEqual(len(self.git("worktree", "list").splitlines()), 1)
        self.assertEqual(self.git("branch", "--list", self.name), "")

    def test_it_merges_keeps_the_outputs_and_removes_the_worktree_and_the_branch(self):
        head = self.git("rev-parse", "HEAD")
        run, commit_of_the_run = self.record_a_run()
        write(os.path.join(self.experiment, "report", "build", "report.log"), "x\n")
        self.set_status("finished")
        self.assert_finished(self.finish(), "Finish experiment " + self.name)
        self.assertEqual(self.git("rev-parse", "HEAD^1"), head)
        self.git("merge-base", "--is-ancestor", commit_of_the_run, "HEAD")
        merged = os.path.join(self.project, "experiments", self.name)
        with open(os.path.join(self.project, "outputs", self.name, run, "table.csv")) as handle:
            self.assertEqual(handle.read(), "a,b\n1,2\n")
        self.assertTrue(os.path.isfile(os.path.join(merged, "runs", run, "summary.json")))
        self.assertFalse(os.path.exists(os.path.join(merged, "report")))

    def test_a_closed_experiment_is_reopened_back_at_verifying(self):
        reopen = [sys.executable, SCRIPT, "reopen", self.name, "--words"]
        self.set_status("finished")
        self.assert_finished(self.finish(), "Finish experiment " + self.name)
        self.assert_refused(self.run_in(self.project, reopen + ["  "]), "Record the user's words")
        self.assert_refused(self.run_in(self.project, [sys.executable, SCRIPT, "reopen", "nothing", "--words", "x"]),
                            "There is no experiment nothing")
        reopened = self.run_in(self.project, reopen + ["Reopen it to add the paper's citations."])
        self.assertEqual(reopened.returncode, 0, reopened.stderr)
        self.assertEqual(reopened.stdout.strip(), self.worktree)
        self.assertEqual(self.git("rev-parse", "--abbrev-ref", "HEAD", folder=self.worktree), self.name)
        self.assertEqual(self.git("status", "--porcelain", folder=self.worktree), "")
        self.assertEqual(self.git("log", "-1", "--format=%s", folder=self.worktree),
                         "Reopen experiment {}: Reopen it to add the paper's citations.".format(self.name))
        with open(os.path.join(self.experiment, "STATE.md")) as handle:
            state = handle.read()
        self.assertIn("**Phase:** `verifying`", state)
        self.assertIn("Amend PLAN.md", state)
        with open(os.path.join(self.experiment, "README.md")) as handle:
            self.assertIn("**Status:** `active`", handle.read())
        with open(os.path.join(self.experiment, "DIRECTION.json")) as handle:
            event = json.load(handle)["events"][-1]
        self.assertEqual((event["kind"], event["reason"]),
                         ("reopen", "Reopened after closing: Reopen it to add the paper's citations."))
        sys.path.insert(0, TOOLS)
        import direction
        self.assertIn("fresh direction checkpoint", " ".join(direction.problems(self.experiment, "reporting")))
        self.assert_refused(self.run_in(self.project, reopen + ["again"]), "still has a worktree")

    def test_an_abandoned_experiment_is_merged_too(self):
        self.set_status("abandoned")
        self.assert_finished(self.finish(), "Abandon experiment " + self.name)
        self.assertTrue(os.path.isfile(os.path.join(self.project, "experiments", self.name, "PLAN.md")))

    def test_finish_refuses_open_candidate_even_if_worktree_copy_is_empty(self):
        path = os.path.join(self.project, ".agents", "candidate-lessons.md")
        write(path, ("# Candidate lessons\n\n## C1: Pin inputs\n**Date:** 2026-12-19\n"
                     "**From:** {}\n**Origin:** Pilot review\n**Evidence:** NOTES.md, changed input\n"
                     "**Lesson:** Pin inputs.\n**Applies when:** Inputs can change.\n**Status:** open\n").format(self.name))
        self.commit("Capture candidate in main")
        for status in ("finished", "abandoned"):
            self.set_status(status)
            self.assert_refused(self.finish(), "C1 is open from " + self.name)
        self.assertTrue(os.path.isdir(self.worktree))

    def test_the_claim_on_the_worktree_is_dropped(self):
        claimed = self.run_in(self.worktree, [sys.executable, os.path.join(TOOLS, "claim.py"), self.name, "--by", "one"])
        self.assertEqual(claimed.returncode, 0, claimed.stderr)
        claims = os.path.join(self.project, ".git", "research-skills", "claims")
        self.assertEqual(os.listdir(claims), [self.name + ".json"])
        self.set_status("finished")
        self.assert_finished(self.finish(), "Finish experiment " + self.name)
        self.assertEqual(os.listdir(claims), [])

    def test_main_is_merged_into_the_branch_first_and_the_experiment_is_checked_as_it_lands(self):
        write(os.path.join(self.project, "experiments", self.name, "NOTES-extra.md"), "x\n")
        self.commit("A stray file in the experiment, on the main branch")
        self.set_status("finished")
        result = self.finish()
        self.assert_refused(result, "After merging")
        self.assertIn("NOTES-extra.md", result.stderr)

    def test_a_change_on_the_other_side_that_does_not_conflict_is_merged(self):
        write(os.path.join(self.project, "other.txt"), "x\n")
        self.commit("Something else")
        self.set_status("finished")
        self.assert_finished(self.finish(), "Finish experiment " + self.name)

    def test_a_conflict_is_left_for_the_worktree_and_the_project_folder_is_as_it_was(self):
        write(os.path.join(self.worktree, "shared.txt"), "two\n")
        self.set_status("finished")
        write(os.path.join(self.project, "shared.txt"), "three\n")
        self.commit("Change the same file")
        head = self.git("rev-parse", "HEAD")
        branch = self.git("rev-parse", "--abbrev-ref", "HEAD")
        result = self.finish()
        self.assert_refused(result, "Merging {} into {} conflicts".format(branch, self.name))
        self.assertIn("  shared.txt\n", result.stderr)
        self.assert_nothing_changed(head)
        self.assertIn("UU shared.txt", self.git("status", "--porcelain", folder=self.worktree))

        write(os.path.join(self.worktree, "shared.txt"), "two and three\n")
        self.commit("Merge the other side", folder=self.worktree)
        self.assert_finished(self.finish(), "Finish experiment " + self.name)
        with open(os.path.join(self.project, "shared.txt")) as handle:
            self.assertEqual(handle.read(), "two and three\n")

    def test_it_refuses_while_the_status_is_not_finished_or_abandoned(self):
        head = self.git("rev-parse", "HEAD")
        self.assert_refused(self.finish(), "It is planned.")
        self.set_status("active")
        self.assert_refused(self.finish(), "It is active.")
        self.assert_nothing_changed(head)

    def test_it_refuses_while_the_worktree_has_uncommitted_files(self):
        head = self.git("rev-parse", "HEAD")
        self.set_status("finished")
        write(os.path.join(self.experiment, "NOTES.md"), "# Notes\n")
        write(os.path.join(self.worktree, "shared.txt"), "two\n")
        result = self.finish()
        self.assert_refused(result, "Commit these files in the worktree first")
        self.assertIn("  experiments/{}/NOTES.md\n".format(self.name), result.stderr)
        self.assertIn("  shared.txt\n", result.stderr)
        self.assert_nothing_changed(head)

    def test_it_refuses_while_a_run_is_recorded_as_running(self):
        head = self.git("rev-parse", "HEAD")
        self.set_status("finished")
        record = {"status": "running", "code": {"commit": head}}
        write(os.path.join(self.experiment, "runs", "2026-01-01T000000Z-long", "run.json"), json.dumps(record))
        self.commit("Plant a running record after the synthetic closure", folder=self.worktree)
        refused = self.finish()
        self.assert_refused(refused, "still running: 2026-01-01T000000Z-long")
        self.assertIn("mark_dead.py", refused.stderr)
        self.assert_nothing_changed(head)

    def test_it_refuses_when_the_history_has_lost_the_commit_of_a_run(self):
        head = self.git("rev-parse", "HEAD")
        run, _ = self.record_a_run()
        self.git("reset", "-q", "--soft", "HEAD~2", folder=self.worktree)
        self.commit("Squash the script and the run", folder=self.worktree)
        self.set_status("finished")
        self.assert_refused(self.finish(), "as after a rebase: " + run)
        self.assert_nothing_changed(head)

    def test_it_refuses_while_a_run_keeps_its_outputs_inside_the_worktree(self):
        head = self.git("rev-parse", "HEAD")
        run, _ = self.record_a_run()
        self.set_status("finished")
        inside = os.path.join("experiments", self.name, "runs", run, "outputs")
        os.unlink(os.path.join(self.worktree, inside))
        write(os.path.join(self.worktree, inside, "table.csv"), "a,b\n1,2\n")
        self.assert_refused(self.finish(), "would be deleted with it")
        self.assertIn(inside, self.finish().stderr)
        self.assert_nothing_changed(head)

    def test_it_refuses_while_the_worktree_holds_an_ignored_file_that_may_be_worth_keeping(self):
        write(os.path.join(self.worktree, ".gitignore"), IGNORED + "*.ckpt\n")
        self.commit("Ignore the checkpoints", folder=self.worktree)
        head = self.git("rev-parse", "HEAD")
        self.record_a_run()
        self.set_status("finished")
        write(os.path.join(self.experiment, "model.ckpt"), "weights\n")
        result = self.finish()
        self.assert_refused(result, "Git ignores these files in the worktree, and they would be deleted with it.")
        self.assertEqual(result.stderr.strip().splitlines()[-1].strip(), "experiments/{}/model.ckpt".format(self.name))
        self.assert_nothing_changed(head)
        os.remove(os.path.join(self.experiment, "model.ckpt"))
        self.assert_finished(self.finish(), "Finish experiment " + self.name)

    def test_it_lists_at_most_twenty_ignored_files(self):
        write(os.path.join(self.worktree, ".gitignore"), IGNORED + "*.ckpt\n")
        self.commit("Ignore the checkpoints", folder=self.worktree)
        self.set_status("abandoned")
        for number in range(23):
            write(os.path.join(self.experiment, "step-{:02d}.ckpt".format(number)), "weights\n")
        lines = self.finish().stderr.strip().splitlines()
        self.assertEqual(len(lines), 22)
        self.assertEqual(lines[-1].strip(), "and 3 more")

    def test_the_leftovers_that_the_conventions_ignore_are_deleted_with_the_worktree(self):
        self.record_a_run()
        self.set_status("finished")
        write(os.path.join(self.experiment, "report", "build", "report.log"), "built\n")
        self.assertEqual(self.git("status", "--porcelain", folder=self.worktree), "")
        self.assert_finished(self.finish(), "Finish experiment " + self.name)

    def test_it_refuses_an_experiment_that_does_not_pass_the_check(self):
        head = self.git("rev-parse", "HEAD")
        write(os.path.join(self.experiment, "PLAN.md"), template("PLAN.md"))
        write(os.path.join(self.experiment, "SUMMARY.md"), "# Summary\n")
        self.set_status("finished")
        result = self.finish()
        self.assert_refused(result, "The experiment cannot be finished as it is.")
        self.assertIn("PLAN.md: the section 'Question' is empty.", result.stderr)
        self.assertIn("SUMMARY.md", result.stderr)
        self.assert_nothing_changed(head)

    def test_an_abandoned_experiment_needs_no_plan(self):
        write(os.path.join(self.experiment, "PLAN.md"), template("PLAN.md"))
        self.set_status("abandoned")
        self.assert_finished(self.finish(), "Abandon experiment " + self.name)

    def test_it_refuses_from_inside_the_worktree(self):
        self.set_status("finished")
        self.assert_refused(self.finish(folder=self.experiment), "Call this from the project folder")
        self.assertTrue(os.path.isdir(self.worktree))

    def test_it_refuses_an_experiment_without_a_worktree(self):
        self.assert_refused(self.finish(name="2026-01-01-other"), "There is no worktree")

    def test_the_script_uses_only_syntax_that_python_3_6_has(self):
        with open(SCRIPT) as handle:
            ast.parse(handle.read(), feature_version=(3, 6))


if __name__ == "__main__":
    unittest.main()
