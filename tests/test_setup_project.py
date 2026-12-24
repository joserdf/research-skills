"""Tests for skills/harness/setup_project.py. Standard library only, so they also run on Python 3.6."""

import ast
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

SKILLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills")
PLACE = ".agents/skills/harness"
START = "<!-- research-skills: start -->"
END = "<!-- research-skills: end -->"
IDENTITY = {
    "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.org",
    "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.org",
}
OWN_RULES = "# Rules of my project\n\nNever write to /storage/shared.\n"


def read(path):
    with open(path) as handle:
        return handle.read()


def write(path, text):
    with open(path, "w") as handle:
        handle.write(text)


BLOCK = read(os.path.join(SKILLS, "harness", "setup", "agents-block.md")).strip()
IGNORED = read(os.path.join(SKILLS, "harness", "setup", "gitignore"))


class SetupProjectTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.project = os.path.join(os.path.realpath(self.temporary.name), "my_project")
        self.copy_skills(self.project)
        self.home = os.path.join(os.path.realpath(self.temporary.name), "home")  # not the real ~/.claude/skills
        os.makedirs(self.home)
        self.agents = os.path.join(self.project, "AGENTS.md")
        self.ignore = os.path.join(self.project, ".gitignore")
        self.link = os.path.join(self.project, ".claude", "skills")

    def tearDown(self):
        self.temporary.cleanup()

    def copy_skills(self, project):
        target = os.path.join(project, ".agents", "skills")
        shutil.copytree(SKILLS, target, ignore=shutil.ignore_patterns("__pycache__"))

    def run_in(self, folder, command):
        return subprocess.run(
            command,
            cwd=folder,
            env=dict(os.environ, HOME=self.home, **IDENTITY),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,
        )

    def git(self, *arguments, **options):
        result = self.run_in(options.get("folder", self.project), ("git",) + arguments)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def setup_project(self, script=None, folder=None, *options):
        script = script or os.path.join(self.project, PLACE, "setup_project.py")
        return self.run_in(folder or self.project, [sys.executable, script] + list(options))

    def settings(self, project=None):
        return json.loads(read(os.path.join(project or self.project, ".agents", "research.json")))

    def assert_set_up(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")

    def assert_refused(self, result, message):
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn(message, result.stderr)
        self.assertEqual(result.stdout, "")

    def test_the_block_has_the_two_marker_lines_around_it(self):
        self.assertEqual((BLOCK.splitlines()[0], BLOCK.splitlines()[-1]), (START, END))
        self.assertEqual((BLOCK.count(START), BLOCK.count(END)), (1, 1))

    def test_the_block_stays_under_the_bloat_line(self):
        # Instruction files of 200 lines or more are Context Bloat (docs/research/2026-12-19-auditing.md);
        # procedure belongs in the skill that uses it.
        self.assertLessEqual(len(BLOCK.splitlines()), 200)

    def test_in_an_empty_folder_it_makes_everything(self):
        result = self.setup_project()
        self.assert_set_up(result)
        self.assertTrue(os.path.isdir(os.path.join(self.project, ".git")))
        self.assertEqual(read(self.agents), "# Instructions for agents\n\n" + BLOCK + "\n")
        self.assertEqual(read(self.ignore), IGNORED)
        self.assertTrue(os.path.islink(self.link))
        self.assertEqual(os.readlink(self.link), os.path.join("..", ".agents", "skills"))
        self.assertTrue(os.path.isfile(os.path.join(self.link, "experiment", "SKILL.md")))
        expected = [
            "git: the repository was made",
            "AGENTS.md: made",
            ".gitignore: {} lines added".format(len(IGNORED.splitlines())),
            ".claude/skills: the link was made",
            ".agents/research.json: the language was set to en",
            ".agents/research.json: the roadmap backend was set to files",
            ".claude/settings.json: the stop gate was added",
            "capture lists: initialized in .agents/; existing entries preserved",
            "reading queue: literature/later.md; existing entries preserved",
        ]
        self.assertEqual(result.stdout.splitlines(), expected)

    def test_a_second_call_changes_nothing(self):
        self.setup_project()
        before = (read(self.agents), read(self.ignore))
        result = self.setup_project()
        self.assert_set_up(result)
        self.assertEqual((read(self.agents), read(self.ignore)), before)
        expected = [
            "git: the repository was already there",
            "AGENTS.md: the block is up to date",
            ".gitignore: nothing to add",
            ".claude/skills: the link was already there",
            ".agents/research.json: the language is en",
            ".agents/research.json: the roadmap backend is files",
            ".claude/settings.json: the stop gate is in place",
            "capture lists: initialized in .agents/; existing entries preserved",
            "reading queue: literature/later.md; existing entries preserved",
        ]
        self.assertEqual(result.stdout.splitlines(), expected)

    def test_setup_preserves_capture_entries_and_refuses_invalid_capture_paths_before_writes(self):
        self.assert_set_up(self.setup_project())
        for filename in ("parked-ideas.md", "candidate-lessons.md"):
            path = os.path.join(self.project, ".agents", filename)
            self.assertTrue(os.path.isfile(path))
            write(path, "Keep this existing file unchanged.\n")
        self.assert_set_up(self.setup_project())
        for filename in ("parked-ideas.md", "candidate-lessons.md"):
            self.assertEqual(read(os.path.join(self.project, ".agents", filename)), "Keep this existing file unchanged.\n")
        queue = os.path.join(self.project, "literature", "later.md")
        write(queue, "# Reading queue\n\nKeep me.\n")
        self.assert_set_up(self.setup_project())
        self.assertEqual(read(queue), "# Reading queue\n\nKeep me.\n")
        os.unlink(queue)
        os.mkdir(queue)
        write(self.agents, "Do not change before validation.\n")
        self.assert_refused(self.setup_project(), "literature/later.md must be a regular file")
        self.assertEqual(read(self.agents), "Do not change before validation.\n")
        os.rmdir(queue)
        path = os.path.join(self.project, ".agents", "parked-ideas.md")
        os.unlink(path)
        os.mkdir(path)
        write(self.agents, "Do not change before validation.\n")
        self.assert_refused(self.setup_project(), "must be a regular file")
        self.assertEqual(read(self.agents), "Do not change before validation.\n")

    def test_it_can_be_called_from_any_folder_and_through_the_link(self):
        self.setup_project()
        os.remove(self.agents)
        through_link = os.path.join(self.link, "harness", "setup_project.py")
        result = self.setup_project(script=through_link, folder=os.path.dirname(self.project))
        self.assert_set_up(result)
        self.assertEqual(read(self.agents), "# Instructions for agents\n\n" + BLOCK + "\n")

    def test_in_a_project_with_rules_of_its_own_it_adds_the_block_after_them(self):
        write(self.agents, OWN_RULES)
        result = self.setup_project()
        self.assert_set_up(result)
        self.assertEqual(read(self.agents), OWN_RULES + "\n" + BLOCK + "\n")
        self.assertIn("AGENTS.md: the block was added at the end, after the text that was there", result.stdout)

    def test_an_update_replaces_the_block_and_nothing_else(self):
        below = "\n## More rules of mine\n\nAsk before using a GPU.\n"
        write(self.agents, OWN_RULES + "\n" + START + "\n## Experiments\n\nAn older text.\n" + END + "\n" + below)
        result = self.setup_project()
        self.assert_set_up(result)
        self.assertEqual(read(self.agents), OWN_RULES + "\n" + BLOCK + "\n" + below)
        self.assertNotIn("An older text.", read(self.agents))
        self.assertIn("AGENTS.md: the block was replaced", result.stdout)

    def test_it_adds_only_the_ignore_lines_that_are_not_there(self):
        write(self.ignore, "*.pdb\n.worktrees/\n/outputs/")
        result = self.setup_project()
        self.assert_set_up(result)
        lines = read(self.ignore).splitlines()
        self.assertEqual(lines[:3], ["*.pdb", ".worktrees/", "/outputs/"])
        self.assertEqual(sorted(lines[3:]), sorted(set(IGNORED.splitlines()) - {".worktrees/", "/outputs/"}))
        self.assertEqual(len(lines), len(set(lines)))
        self.assertIn(".gitignore: {} lines added".format(len(IGNORED.splitlines()) - 2), result.stdout)

    def test_it_keeps_the_repository_that_is_there(self):
        self.git("init", "-q")
        self.git("config", "commit.gpgsign", "false")
        write(os.path.join(self.project, "notes.txt"), "x\n")
        self.git("add", "notes.txt")
        self.git("commit", "-q", "-m", "Start")
        start = self.git("rev-parse", "HEAD")
        result = self.setup_project()
        self.assert_set_up(result)
        self.assertIn("git: the repository was already there", result.stdout)
        self.assertEqual(self.git("rev-parse", "HEAD"), start)

    def test_after_the_first_commit_an_experiment_can_be_created(self):
        self.setup_project()
        self.git("config", "commit.gpgsign", "false")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Set the project up")
        self.assertEqual(self.git("status", "--porcelain"), "")
        created = self.run_in(self.project, [sys.executable, PLACE + "/new_experiment.py", "toy"])
        self.assertEqual(created.returncode, 0, created.stderr)
        worktree = os.path.join(self.project, ".worktrees", datetime.date.today().isoformat() + "-toy")
        self.assertEqual(created.stdout.strip(), worktree)
        self.assertTrue(os.path.isfile(os.path.join(worktree, PLACE, "record_run.py")))
        self.assertTrue(os.path.isfile(os.path.join(worktree, ".claude", "skills", "experiment-report", "SKILL.md")))
        self.assertEqual(read(os.path.join(worktree, "AGENTS.md")), read(self.agents))

    def test_it_says_when_a_claude_file_does_not_bring_the_rules_in(self):
        claude = os.path.join(self.project, "CLAUDE.md")
        write(claude, "# Notes for Claude\n\nPrefer short answers.\n")
        result = self.setup_project()
        self.assert_set_up(result)
        self.assertEqual(len(result.stdout.splitlines()), 10)
        self.assertTrue(os.path.isfile(os.path.join(self.project, "literature", "later.md")))
        self.assertIn("CLAUDE.md: it does not bring AGENTS.md in", result.stdout)
        self.assertIn("Add the line '@AGENTS.md' to it.", result.stdout)
        self.assertEqual(read(claude), "# Notes for Claude\n\nPrefer short answers.\n")

    def test_it_accepts_a_claude_file_that_brings_the_rules_in(self):
        claude = os.path.join(self.project, "CLAUDE.md")
        for text in ("Prefer short answers.\n\n@AGENTS.md\n", "See @./AGENTS.md for the rules.\n"):
            with self.subTest(text):
                write(claude, text)
                self.assertIn("CLAUDE.md: it brings AGENTS.md in", self.setup_project().stdout)
        os.remove(claude)
        os.symlink("AGENTS.md", claude)
        result = self.setup_project()
        self.assertIn("CLAUDE.md: it brings AGENTS.md in", result.stdout)
        self.assertNotIn("@AGENTS.md", read(self.agents))

    def test_it_warns_about_the_old_report_skill_and_deletes_nothing(self):
        old = "---\nname: report\ndescription: Write the PDF report of one experiment in a research project that " \
              "follows the research-skills conventions. Use when the user asks for a report of an experiment.\n---\n"
        other = "---\nname: report\ndescription: File a bug report. Use when something breaks.\n---\n"
        project_old = os.path.join(self.project, ".agents", "skills", "report")
        user_old = os.path.join(self.home, ".claude", "skills", "report")
        self.assertNotIn("warning:", self.setup_project().stdout)
        os.makedirs(user_old)  # someone else's skill named report: no warning
        write(os.path.join(user_old, "SKILL.md"), other)
        self.assertNotIn("warning:", self.setup_project().stdout)
        os.makedirs(project_old)
        write(os.path.join(project_old, "SKILL.md"), old)
        write(os.path.join(user_old, "SKILL.md"), old)
        result = self.setup_project()
        self.assert_set_up(result)
        warnings = [line for line in result.stdout.splitlines() if line.startswith("warning:")]
        self.assertEqual(len(warnings), 2)
        self.assertIn(project_old, warnings[0])
        self.assertIn(user_old, warnings[1])
        self.assertIn("experiment-report", warnings[0])
        self.assertTrue(os.path.isfile(os.path.join(project_old, "SKILL.md")))
        self.assertTrue(os.path.isfile(os.path.join(user_old, "SKILL.md")))

    def test_it_refuses_marker_lines_that_do_not_pair_and_writes_nothing(self):
        for text in (START + "\nOld text.\n", END + "\n" + START + "\n", START + "\n" + END + "\n" + START + "\n"):
            with self.subTest(text):
                write(self.agents, text)
                self.assert_refused(self.setup_project(), "AGENTS.md needs one line")
                self.assertEqual(read(self.agents), text)
                self.assertFalse(os.path.exists(self.ignore))
                self.assertFalse(os.path.lexists(self.link))
                self.assertFalse(os.path.exists(os.path.join(self.project, ".git")))

    def test_it_refuses_when_claude_skills_is_a_folder_of_its_own_and_writes_nothing(self):
        os.makedirs(os.path.join(self.link, "mine"))
        self.assert_refused(self.setup_project(), ".claude/skills is there and is not a link to .agents/skills")
        self.assertFalse(os.path.exists(self.agents))
        self.assertFalse(os.path.exists(self.ignore))
        self.assertFalse(os.path.exists(os.path.join(self.project, ".git")))

    def test_it_refuses_the_copy_that_is_not_inside_a_project(self):
        script = os.path.join(SKILLS, "harness", "setup_project.py")
        self.assert_refused(self.setup_project(script=script), "Call this with --project <folder>")

    def test_it_refuses_in_a_worktree(self):
        write(os.path.join(self.project, ".git"), "gitdir: /somewhere/else\n")
        self.assert_refused(self.setup_project(), "not in a worktree of it")
        self.assertFalse(os.path.exists(self.agents))

    def test_it_refuses_a_folder_below_the_top_of_a_repository(self):
        above = os.path.dirname(self.project)
        self.git("init", "-q", folder=above)
        self.assert_refused(self.setup_project(), "must be the top folder of its git repository")
        self.assertFalse(os.path.exists(self.agents))
        self.assertFalse(os.path.exists(os.path.join(self.project, ".git")))

    def test_the_language_is_set_kept_and_changed(self):
        result = self.setup_project(None, None, "--language", "pt")
        self.assert_set_up(result)
        self.assertEqual(self.settings(), {"language": "pt", "roadmap": {"backend": "files"}})
        self.assertIn(".agents/research.json: the language was set to pt", result.stdout)
        self.assertIn(".agents/research.json: the language is pt", self.setup_project().stdout)
        self.assertEqual(self.settings(), {"language": "pt", "roadmap": {"backend": "files"}})
        result = self.setup_project(None, None, "--language", "en")
        self.assertIn("the language was changed from pt to en", result.stdout)
        self.assertEqual(self.settings(), {"language": "en", "roadmap": {"backend": "files"}})

    def test_the_roadmap_backend_is_set_once_and_changed_only_by_migration(self):
        result = self.setup_project(None, None, "--roadmap", "github")
        self.assert_set_up(result)
        self.assertIn(".agents/research.json: the roadmap backend was set to github", result.stdout)
        self.assertEqual(self.settings()["roadmap"], {"backend": "github"})
        self.assertIn("the roadmap backend is github", self.setup_project(None, None, "--roadmap", "github").stdout)
        settings = self.settings()
        settings["roadmap"].update(repo="me/project", root=4)
        write(os.path.join(self.project, ".agents", "research.json"), json.dumps(settings))
        self.assert_set_up(self.setup_project())
        self.assertEqual(self.settings()["roadmap"], {"backend": "github", "repo": "me/project", "root": 4})
        os.remove(self.agents)
        self.assert_refused(self.setup_project(None, None, "--roadmap", "files"), "Change it with the roadmap skill")
        self.assertFalse(os.path.exists(self.agents))

    def test_the_stop_gate_joins_the_claude_settings_once(self):
        claude = os.path.join(self.project, ".claude", "settings.json")
        os.makedirs(os.path.dirname(claude))
        write(claude, '{"permissions": {"deny": ["Read(~/x/**)"]}, "hooks": {"Stop": [{"hooks": []}]}}\n')
        self.assert_set_up(self.setup_project())
        self.assert_set_up(self.setup_project())
        found = json.loads(read(claude))
        self.assertEqual(found["permissions"], {"deny": ["Read(~/x/**)"]})
        commands = [hook["command"] for group in found["hooks"]["Stop"] for hook in group["hooks"]]
        self.assertEqual(len(commands), 1)
        self.assertIn(".agents/skills/harness/stop_gate.py", commands[0])
        write(claude, "[]\n")
        self.assert_refused(self.setup_project(), ".claude/settings.json is not a JSON object")

    def test_it_keeps_other_settings_and_refuses_settings_that_are_not_an_object(self):
        settings = os.path.join(self.project, ".agents", "research.json")
        write(settings, '{"other": 1}\n')
        self.assert_set_up(self.setup_project())
        self.assertEqual(self.settings(), {"language": "en", "other": 1, "roadmap": {"backend": "files"}})
        write(settings, "[1, 2]\n")
        os.remove(self.agents)
        self.assert_refused(self.setup_project(), "is not a JSON object")
        self.assertFalse(os.path.exists(self.agents))
        self.assertEqual(read(settings), "[1, 2]\n")

    def test_from_an_installed_copy_it_copies_the_harness_into_the_project(self):
        project = os.path.join(os.path.dirname(self.project), "other_project")
        os.makedirs(project)
        script = os.path.join(SKILLS, "harness", "setup_project.py")
        result = self.setup_project(script, None, "--project", project, "--language", "pt")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines()[0], "harness: copied to .agents/skills/harness")
        self.assertIn("AGENTS.md: made", result.stdout)
        harness = os.path.join(project, PLACE)
        for name in ("record_run.py", "setup/agents-block.md", "experiment-template/STATE.md"):
            self.assertTrue(os.path.isfile(os.path.join(harness, name)), name)
        self.assertFalse(os.path.exists(os.path.join(harness, "__pycache__")))
        self.assertEqual(self.settings(project), {"language": "pt", "roadmap": {"backend": "files"}})
        self.assertTrue(os.path.islink(os.path.join(project, ".claude", "skills")))

    def test_an_update_from_an_installed_copy_replaces_the_old_harness(self):
        project = os.path.join(os.path.dirname(self.project), "other_project")
        stale = os.path.join(project, PLACE, "gone.py")
        os.makedirs(os.path.dirname(stale))
        write(stale, "x\n")
        script = os.path.join(SKILLS, "harness", "setup_project.py")
        result = self.setup_project(script, None, "--project", project)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(os.path.exists(stale))
        self.assertTrue(os.path.isfile(os.path.join(project, PLACE, "setup_project.py")))
        self.assertFalse(os.path.exists(os.path.join(project, PLACE + ".new")))

    def test_an_installed_copy_refuses_a_worktree_and_a_missing_folder(self):
        script = os.path.join(SKILLS, "harness", "setup_project.py")
        missing = os.path.join(os.path.dirname(self.project), "nowhere")
        self.assert_refused(self.setup_project(script, None, "--project", missing), "does not exist")
        worktree = os.path.join(os.path.dirname(self.project), "worktree")
        os.makedirs(worktree)
        write(os.path.join(worktree, ".git"), "gitdir: /somewhere/else\n")
        self.assert_refused(self.setup_project(script, None, "--project", worktree), "not in a worktree of it")
        self.assertFalse(os.path.exists(os.path.join(worktree, ".agents")))

    def test_the_script_uses_only_syntax_that_python_3_6_has(self):
        with open(os.path.join(SKILLS, "harness", "setup_project.py")) as handle:
            ast.parse(handle.read(), feature_version=(3, 6))


if __name__ == "__main__":
    unittest.main()
