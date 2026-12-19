"""Tests for the parallel-work scripts: shared.py, claim.py, status.py and sync_worktree.py. Standard library only."""

import ast
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "harness")
SCRIPTS = ["worktrees.py", "shared.py", "claim.py", "status.py", "sync_worktree.py"]
IDENTITY = {
    "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.org",
    "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.org",
}
IGNORED = ".worktrees/\n/outputs/\nexperiments/*/runs/*/outputs\nexperiments/*/report/build/\n__pycache__/\n"


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as handle:
        handle.write(text)


def read(path):
    with open(path) as handle:
        return handle.read()


class ParallelTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.project = os.path.join(os.path.realpath(self.temporary.name), "my_project")
        write(os.path.join(self.project, ".gitignore"), IGNORED)
        write(os.path.join(self.project, "literature", "notes", ".keep"), "")
        for filename in ("parked-ideas.md", "candidate-lessons.md"):
            with open(os.path.join(TOOLS, "retro-template", filename)) as handle:
                path = os.path.join(self.project, ".agents", filename)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                write(path, handle.read())
        self.git("init", "-q")
        self.git("config", "commit.gpgsign", "false")
        self.commit("Start")
        self.main = self.git("rev-parse", "--abbrev-ref", "HEAD")
        self.name = self.new_experiment("toy")
        self.worktree = os.path.join(self.project, ".worktrees", self.name)

    def tearDown(self):
        self.temporary.cleanup()

    def run_in(self, folder, command):
        return subprocess.run(
            command, cwd=folder, env=dict(os.environ, **IDENTITY),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
        )

    def tool(self, script, *arguments, **options):
        return self.run_in(options.get("folder", self.project), [sys.executable, os.path.join(TOOLS, script)] + list(arguments))

    def git(self, *arguments, **options):
        result = self.run_in(options.get("folder", self.project), ("git",) + arguments)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def commit(self, message, folder=None):
        self.git("add", "-A", folder=folder or self.project)
        self.git("commit", "-q", "-m", message, folder=folder or self.project)

    def new_experiment(self, slug):
        created = self.tool("new_experiment.py", slug)
        self.assertEqual(created.returncode, 0, created.stderr)
        return os.path.basename(created.stdout.strip())

    # shared.py

    def test_a_note_written_from_a_worktree_is_committed_in_the_project_folder_alone(self):
        where = self.tool("shared.py", "where", "literature/notes/2024-silva-docking.md", folder=self.worktree)
        self.assertEqual(where.returncode, 0, where.stderr)
        path = where.stdout.strip()
        self.assertEqual(path, os.path.join(self.project, "literature", "notes", "2024-silva-docking.md"))
        write(path, "# A note\n")
        write(os.path.join(self.project, "draft.txt"), "the user's own work\n")
        self.git("add", "draft.txt")
        committed = self.tool("shared.py", "commit", "-m", "Add a note", "literature/notes/2024-silva-docking.md",
                              folder=self.worktree)
        self.assertEqual(committed.returncode, 0, committed.stderr)
        self.assertEqual(self.git("log", "-1", "--format=%s"), "Add a note")
        self.assertEqual(self.git("show", "--name-only", "--format=", "HEAD"), "literature/notes/2024-silva-docking.md")
        self.assertEqual(self.git("status", "--porcelain"), "A  draft.txt")

    def test_only_shared_files_are_committed_in_the_project_folder(self):
        for path in ("experiments/x/PLAN.md", "../outside.md", "/etc/passwd", "literature-old/x.md"):
            result = self.tool("shared.py", "commit", "-m", "x", path)
            self.assertEqual(result.returncode, 2, path)
            self.assertIn("are not shared files", result.stderr)

    def test_a_shared_file_that_is_not_in_the_project_folder_is_refused(self):
        write(os.path.join(self.worktree, "directions", "docking.md"), "# Docking\n")
        result = self.tool("shared.py", "commit", "-m", "x", "directions/docking.md", folder=self.worktree)
        self.assertEqual(result.returncode, 2)
        self.assertIn("Write them there", result.stderr)

    def test_nothing_to_commit_is_not_an_error(self):
        result = self.tool("shared.py", "commit", "-m", "x", "literature/notes/.keep")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("nothing to commit", result.stdout)

    def test_capture_lists_are_read_and_committed_in_main_from_a_real_worktree(self):
        for filename, command, title, letter in (
                ("parked-ideas.md", "parked", "Parked ideas", "I"),
                ("candidate-lessons.md", "candidates", "Candidate lessons", "C")):
            path = ".agents/" + filename
            located = self.tool("shared.py", "where", path, folder=self.worktree)
            self.assertEqual(located.stdout.strip(), os.path.join(self.project, path))
            text = ("# {}\n\n## {}1: Pin inputs\n**Date:** 2026-12-19\n**From:** {}\n"
                    "**Origin:** Pilot run\n**Evidence:** NOTES.md, input changed during pilot\n"
                    "**Status:** open\n").format(title, letter, self.name)
            text += "**Idea:** Pin inputs in a future experiment.\n" if command == "parked" else (
                "**Lesson:** Pin inputs.\n**Applies when:** An input can change.\n")
            write(os.path.join(self.project, path), text)
            # The stale branch copy deliberately remains empty: listing must use main.
            listed = self.tool("retro.py", command, folder=self.worktree)
            self.assertEqual(listed.returncode, 0, listed.stderr)
            self.assertIn(letter + "1 [open]", listed.stdout)
            self.assertNotIn("Pin inputs", read(os.path.join(self.worktree, path)))
            committed = self.tool("shared.py", "commit", "-m", "Capture " + command, path, folder=self.worktree)
            self.assertEqual(committed.returncode, 0, committed.stderr)
            self.assertEqual(self.git("show", "--name-only", "--format=", "HEAD"), path)

    # claim.py

    def claim(self, by, name=None):
        return self.tool("claim.py", name or self.name, "--by", by, folder=self.worktree)

    def test_a_second_session_is_warned_but_still_claims(self):
        self.assertEqual(self.claim("session one").stderr, "")
        again = self.claim("session one")
        self.assertEqual((again.returncode, again.stderr), (0, ""))
        other = self.claim("session two")
        self.assertEqual(other.returncode, 0)
        self.assertIn("warning: session one claimed " + self.name, other.stderr)
        self.assertIn("session two", self.tool("status.py").stdout)

    def test_a_stale_claim_gives_no_warning(self):
        self.claim("session one")
        common = self.git("rev-parse", "--git-common-dir")
        path = os.path.join(self.project, common, "research-skills", "claims", self.name + ".json")
        record = json.loads(read(path))
        record["at"] = (datetime.datetime(2000, 1, 1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        write(path, json.dumps(record))
        self.assertIn("stale", self.tool("status.py").stdout)
        self.assertEqual(self.claim("session two").stderr, "")

    def test_a_claim_is_released_and_is_never_a_file_to_commit(self):
        self.claim("session one")
        self.assertEqual(self.git("status", "--porcelain", folder=self.worktree), "")
        self.assertEqual(self.git("status", "--porcelain"), "")
        released = self.tool("claim.py", self.name, "--release")
        self.assertEqual(released.returncode, 0, released.stderr)
        self.assertIn("claimed by:  none", self.tool("status.py").stdout)

    def test_a_claim_needs_a_worktree(self):
        result = self.claim("session one", name="2000-01-01-nothing")
        self.assertEqual(result.returncode, 2)
        self.assertIn("There is no worktree", result.stderr)

    # status.py

    def test_the_board_shows_each_worktree(self):
        other = self.new_experiment("other")
        state = os.path.join(self.worktree, "experiments", self.name, "STATE.md")
        write(state, read(state).replace("<!-- The one thing", "Write the plan.\n\n<!-- The one thing"))
        self.commit("Next step", folder=self.worktree)
        write(os.path.join(self.project, "elsewhere.txt"), "x\n")
        self.commit("Something else")
        write(os.path.join(self.project, "literature", "notes", "2024-a-b.md"), "x\n")
        board = self.tool("status.py")
        self.assertEqual(board.returncode, 0, board.stderr)
        self.assertIn("project folder: {} on {}".format(self.project, self.main), board.stdout)
        self.assertIn("shared files not committed: literature/notes/2024-a-b.md", board.stdout)
        block = board.stdout.split(self.name + "\n")[1]
        self.assertIn("(1 behind {}, 2 ahead)".format(self.main), block)
        self.assertIn("phase: planning", block)
        self.assertIn("next step:   Write the plan.", block)
        self.assertIn("\n" + other + "\n", board.stdout)

    def test_the_board_without_worktrees(self):
        self.git("worktree", "remove", "--force", self.worktree)
        self.assertIn("No experiment has a worktree.", self.tool("status.py").stdout)

    # sync_worktree.py

    def test_sync_brings_the_main_branch_into_the_worktree(self):
        write(os.path.join(self.project, "literature", "notes", "2024-a-b.md"), "x\n")
        self.tool("shared.py", "commit", "-m", "Add a note", "literature/notes/2024-a-b.md")
        synced = self.tool("sync_worktree.py", folder=self.worktree)
        self.assertEqual(synced.returncode, 0, synced.stderr)
        self.assertIn("merged 1 commit(s)", synced.stdout)
        self.assertTrue(os.path.isfile(os.path.join(self.worktree, "literature", "notes", "2024-a-b.md")))
        self.assertEqual(len(self.git("log", "-1", "--format=%P", folder=self.worktree).split()), 2)
        again = self.tool("sync_worktree.py", self.name)
        self.assertIn("already has every commit", again.stdout)

    def test_sync_refuses_uncommitted_files(self):
        write(os.path.join(self.worktree, "loose.txt"), "x\n")
        result = self.tool("sync_worktree.py", folder=self.worktree)
        self.assertEqual(result.returncode, 2)
        self.assertIn("loose.txt", result.stderr)

    def test_a_conflict_is_left_in_the_worktree(self):
        write(os.path.join(self.project, "same.txt"), "main\n")
        self.commit("Main side")
        write(os.path.join(self.worktree, "same.txt"), "branch\n")
        self.commit("Branch side", folder=self.worktree)
        result = self.tool("sync_worktree.py", folder=self.worktree)
        self.assertEqual(result.returncode, 1)
        self.assertIn("conflicts in these files:\n  same.txt\n", result.stderr)
        self.assertIn("AA same.txt", self.git("status", "--porcelain", folder=self.worktree))  # added on both sides

    def test_sync_outside_a_worktree_needs_a_name(self):
        result = self.tool("sync_worktree.py")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Name the experiment", result.stderr)

    # list_notes.py

    def test_list_notes_reads_the_project_folder_from_a_worktree(self):
        harness = os.path.join(self.worktree, ".agents", "skills", "harness")
        os.makedirs(os.path.dirname(harness))
        os.symlink(os.path.realpath(TOOLS), harness)
        write(os.path.join(self.project, "literature", "notes", "2024-silva-docking.md"), "# A note\n")
        listed = self.run_in(self.worktree, [sys.executable, os.path.join(harness, "list_notes.py")])
        self.assertIn("2024-silva-docking", listed.stdout + listed.stderr)

    def test_the_scripts_leave_no_bytecode_and_use_python_3_6_syntax(self):
        harness = os.path.join(self.temporary.name, "harness")
        shutil.copytree(TOOLS, harness, ignore=shutil.ignore_patterns("__pycache__"))
        for script in ("status.py", "sync_worktree.py", "claim.py"):
            self.run_in(self.worktree, [sys.executable, os.path.join(harness, script), "--help"])
        self.run_in(self.worktree, [sys.executable, os.path.join(harness, "status.py")])
        self.assertFalse(os.path.exists(os.path.join(harness, "__pycache__")))
        for script in SCRIPTS:
            ast.parse(read(os.path.join(TOOLS, script)), feature_version=(3, 6))


if __name__ == "__main__":
    unittest.main()
