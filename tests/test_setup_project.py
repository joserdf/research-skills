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
TITLE = "# Instructions for agents\n"
UNSET = ("XDG_CONFIG_HOME", "CLAUDE_CONFIG_DIR", "CODEX_HOME")  # the real ones must never be written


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
        self.environment = {}  # extra variables for the scripts, such as a PATH with a fake lake

    def tearDown(self):
        self.temporary.cleanup()

    def copy_skills(self, project):
        target = os.path.join(project, ".agents", "skills")
        shutil.copytree(SKILLS, target, ignore=shutil.ignore_patterns("__pycache__"))

    def run_in(self, folder, command):
        return subprocess.run(
            command,
            cwd=folder,
            env=dict(dict(((key, value) for key, value in os.environ.items() if key not in UNSET), HOME=self.home,
                          **IDENTITY), **self.environment),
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

    def setup_lines(self, result):
        return [line for line in result.stdout.splitlines() if not line.startswith("audit: ")]

    def audit(self, *options, **where):
        script = where.get("script") or os.path.join(self.project, PLACE, "setup_project.py")
        return self.setup_project(script, None, "--audit", *options)

    def snapshot(self, *folders):
        """Every file under the folders, with its bytes: what an audit must leave as it was."""
        found = {}
        for folder in folders:
            for root, _, names in os.walk(folder):
                for name in names:
                    path = os.path.join(root, name)
                    if not os.path.islink(path):
                        with open(path, "rb") as handle:
                            found[path] = handle.read()
        return found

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
        self.assertLess(len(BLOCK.splitlines()), 200)

    def test_in_an_empty_folder_it_makes_everything(self):
        result = self.setup_project()
        self.assert_set_up(result)
        self.assertTrue(os.path.isdir(os.path.join(self.project, ".git")))
        self.assertEqual(read(self.agents), TITLE)
        self.assertEqual(read(os.path.join(self.project, "CLAUDE.md")), "@AGENTS.md\n@AGENTS.local.md\n")
        self.assertEqual(json.loads(read(os.path.join(self.project, "opencode.json")))["instructions"],
                         ["AGENTS.local.md"])
        self.assertIn("Reports: written in English.", read(os.path.join(self.project, "AGENTS.local.md")))
        rules = read(os.path.join(self.home, ".config", "research-skills", "AGENTS.md"))
        self.assertIn("apply only in a project whose folder holds `.agents/research.json`", rules)
        self.assertIn("## Questions to the user", rules)
        self.assertNotIn(START, rules)
        self.assertEqual(read(self.ignore), IGNORED)
        self.assertTrue(os.path.islink(self.link))
        self.assertEqual(os.readlink(self.link), os.path.join("..", ".agents", "skills"))
        self.assertTrue(os.path.isfile(os.path.join(self.link, "experiment", "SKILL.md")))
        expected = [
            "git: the repository was made",
            "AGENTS.md: made, for the project's own rules",
            "AGENTS.local.md: written",
            "CLAUDE.md: made with @AGENTS.md and @AGENTS.local.md",
            "opencode.json: AGENTS.local.md was added to its instructions",
            ".gitignore: {} lines added".format(len(IGNORED.splitlines())),
            ".claude/skills: the link was made",
            ".agents/research.json: the language was set to en",
            ".agents/research.json: the roadmap backend was set to files",
            ".claude/settings.json: the stop gate was added",
            "capture lists: initialized in .agents/; existing entries preserved",
            "reading queue: literature/later.md; existing entries preserved",
            "~/.config/research-skills/AGENTS.md: written",
        ]
        self.assertEqual(self.setup_lines(result), expected)
        self.assertTrue(result.stdout.splitlines()[-1].startswith("audit: 0 findings"), result.stdout)

    def test_a_second_call_changes_nothing(self):
        self.setup_project()
        before = (read(self.agents), read(self.ignore))
        result = self.setup_project()
        self.assert_set_up(result)
        self.assertEqual((read(self.agents), read(self.ignore)), before)
        expected = [
            "git: the repository was already there",
            "AGENTS.md: the project's own text, unchanged",
            "AGENTS.local.md: up to date",
            "CLAUDE.md: it imports AGENTS.md and AGENTS.local.md",
            "opencode.json: it lists AGENTS.local.md",
            ".gitignore: nothing to add",
            ".claude/skills: the link was already there",
            ".agents/research.json: the language is en",
            ".agents/research.json: the roadmap backend is files",
            ".claude/settings.json: the stop gate is in place",
            "capture lists: initialized in .agents/; existing entries preserved",
            "reading queue: literature/later.md; existing entries preserved",
            "~/.config/research-skills/AGENTS.md: up to date",
        ]
        self.assertEqual(self.setup_lines(result), expected)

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
        self.assertEqual(read(self.agents), TITLE)

    def test_in_a_project_with_rules_of_its_own_agents_md_keeps_only_them(self):
        write(self.agents, OWN_RULES)
        result = self.setup_project()
        self.assert_set_up(result)
        self.assertEqual(read(self.agents), OWN_RULES)
        self.assertIn("AGENTS.md: the project's own text, unchanged", result.stdout)

    def test_an_update_moves_an_old_block_out_and_keeps_the_rest(self):
        below = "\n## More rules of mine\n\nAsk before using a GPU.\n"
        write(self.agents, OWN_RULES + "\n" + START + "\n## Experiments\n\nAn older text.\n" + END + "\n" + below)
        result = self.setup_project()
        self.assert_set_up(result)
        self.assertEqual(read(self.agents), OWN_RULES + "\n" + below.lstrip("\n"))
        self.assertIn("AGENTS.md: the research-skills block was moved out; the project's own text is as it was",
                      result.stdout)
        write(self.agents, START + "\nonly the block\n" + END + "\n")
        self.assert_set_up(self.setup_project())
        self.assertEqual(read(self.agents), TITLE)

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
        local = os.path.join(worktree, "AGENTS.local.md")
        self.assertEqual(read(local), read(os.path.join(self.project, "AGENTS.local.md")))
        self.assertEqual(self.git("status", "--porcelain", folder=worktree), "")
        os.remove(local)
        synced = self.run_in(worktree, [sys.executable, os.path.join(self.project, PLACE, "sync_worktree.py")])
        self.assertEqual(synced.returncode, 0, synced.stderr)
        self.assertTrue(os.path.isfile(local))

    def test_a_claude_file_gets_the_imports_it_lacks(self):
        claude = os.path.join(self.project, "CLAUDE.md")
        write(claude, "# Notes for Claude\n\nPrefer short answers.\n")
        result = self.setup_project()
        self.assert_set_up(result)
        self.assertIn("CLAUDE.md: added @AGENTS.md and @AGENTS.local.md", result.stdout)
        self.assertEqual(read(claude), "# Notes for Claude\n\nPrefer short answers.\n@AGENTS.md\n@AGENTS.local.md\n")
        write(claude, "See @./AGENTS.md for the rules.\n")
        self.assertIn("CLAUDE.md: added @AGENTS.local.md", self.setup_project().stdout)

    def test_a_claude_file_that_links_to_agents_md_is_left_with_a_note(self):
        claude = os.path.join(self.project, "CLAUDE.md")
        write(self.agents, OWN_RULES)
        os.symlink("AGENTS.md", claude)
        result = self.setup_project()
        self.assert_set_up(result)
        self.assertIn("CLAUDE.md: it is a link to AGENTS.md, so Claude Code never reads AGENTS.local.md", result.stdout)
        self.assertEqual(read(self.agents), OWN_RULES)

    def test_each_installed_agent_is_wired_to_the_user_rules(self):
        for folder in (".claude", ".codex", os.path.join(".config", "opencode")):
            os.makedirs(os.path.join(self.home, folder))
        write(os.path.join(self.home, ".claude", "CLAUDE.md"), "Mine.\n")
        write(os.path.join(self.home, ".codex", "AGENTS.md"), "My Codex rules.\n")
        write(os.path.join(self.home, ".config", "opencode", "opencode.json"), '{"model": "m", "instructions": ["a.md"]}')
        result = self.setup_project()
        self.assert_set_up(result)
        self.assertEqual(read(os.path.join(self.home, ".claude", "CLAUDE.md")),
                         "Mine.\n@~/.config/research-skills/AGENTS.md\n")
        codex = read(os.path.join(self.home, ".codex", "AGENTS.md"))
        self.assertTrue(codex.startswith("My Codex rules.\n\n" + START + "\n"))
        self.assertIn("## Questions to the user", codex)
        opencode = json.loads(read(os.path.join(self.home, ".config", "opencode", "opencode.json")))
        self.assertEqual((opencode["model"], opencode["instructions"]), ("m", ["a.md", "~/.config/research-skills/AGENTS.md"]))
        for line in ("~/.claude/CLAUDE.md: the import @~/.config/research-skills/AGENTS.md was added",
                     "~/.config/opencode/opencode.json: ~/.config/research-skills/AGENTS.md was added to its instructions",
                     "~/.codex/AGENTS.md: the block was written"):
            self.assertIn(line, result.stdout)
        before = [read(os.path.join(self.home, name)) for name in (".claude/CLAUDE.md", ".codex/AGENTS.md")]
        again = self.setup_project()
        self.assertEqual([read(os.path.join(self.home, name)) for name in (".claude/CLAUDE.md", ".codex/AGENTS.md")],
                         before)
        self.assertIn("~/.codex/AGENTS.md: the block is up to date", again.stdout)
        write(os.path.join(self.home, ".codex", "AGENTS.override.md"), "x\n")
        os.remove(os.path.join(self.home, ".config", "opencode", "opencode.json"))
        write(os.path.join(self.home, ".config", "opencode", "opencode.jsonc"), "// mine\n{}\n")
        result = self.setup_project()
        self.assert_set_up(result)
        self.assertIn("Codex reads it instead", result.stdout)
        self.assertIn("uses opencode.jsonc, which this script does not edit", result.stdout)
        self.assertEqual(read(os.path.join(self.home, ".config", "opencode", "opencode.jsonc")), "// mine\n{}\n")

    def test_no_global_writes_nothing_in_the_home_folder(self):
        os.makedirs(os.path.join(self.home, ".claude"))
        result = self.setup_project(None, None, "--no-global")
        self.assert_set_up(result)
        self.assertEqual(os.listdir(self.home), [".claude"])
        self.assertEqual(os.listdir(os.path.join(self.home, ".claude")), [])
        self.assertIn("global rules: not written (--no-global)", result.stdout)

    def test_a_project_opencode_file_that_is_not_an_object_is_refused_before_writes(self):
        write(os.path.join(self.project, "opencode.json"), "[1]\n")
        self.assert_refused(self.setup_project(), "is not a JSON object with an instructions list")
        self.assertFalse(os.path.exists(self.agents))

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
        self.assertIn("AGENTS.md: made, for the project's own rules", result.stdout)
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

    def test_the_audit_of_a_fresh_project_finds_nothing_and_writes_nothing(self):
        os.makedirs(os.path.join(self.home, ".claude"))
        self.assert_set_up(self.setup_project())
        before = self.snapshot(self.project, self.home)
        result = self.audit()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertEqual(self.snapshot(self.project, self.home), before)
        self.assertIn("audit: length: ok: AGENTS.md 1 line, CLAUDE.md 2 lines", result.stdout)
        self.assertIn("audit: global: ok: ~/.claude/CLAUDE.md is wired to the rules", result.stdout)
        self.assertIn("audit: harness: not checked: this is the project's own copy", result.stdout)
        self.assertIn("audit: vault: not checked: no vault and no hidden paper", result.stdout)
        self.assertTrue(result.stdout.splitlines()[-1].startswith("audit: 0 findings, "), result.stdout)

    def test_the_audit_lists_each_problem_and_exits_1(self):
        self.assert_set_up(self.setup_project())
        os.makedirs(os.path.join(self.project, "src"))
        rules = ["rule {}".format(number) for number in range(200)]
        write(self.agents, "# Mine\n\nRead `docs/gone.md`, `src/` and `owner/repo`.\n" + START + "\nold\n" + END
              + "\n" + "\n".join(rules) + "\n")
        write(os.path.join(self.project, "CLAUDE.md"), "@AGENTS.md\n")
        os.remove(os.path.join(self.project, "AGENTS.local.md"))
        before = self.snapshot(self.project, self.home)
        result = self.audit()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(self.snapshot(self.project, self.home), before)
        for line in ("audit: length: finding: AGENTS.md has 206 lines",
                     "audit: block: finding: AGENTS.md still holds the research-skills block",
                     "audit: imports: finding: CLAUDE.md does not import @AGENTS.local.md",
                     "audit: local: finding: AGENTS.local.md is missing",
                     "audit: paths: finding: these paths do not exist: AGENTS.md:3 docs/gone.md"):
            self.assertIn(line, result.stdout)
        self.assertNotIn("owner/repo", result.stdout)
        self.assertNotIn("src/", result.stdout)
        self.assertIn("audit: 5 findings", result.stdout)

    def test_the_audit_says_what_it_could_not_check(self):
        self.assert_set_up(self.setup_project(None, None, "--no-global"))
        write(os.path.join(self.project, "opencode.jsonc"), "{}\n")
        result = self.audit("--no-global")
        self.assertIn("audit: global: not checked: --no-global", result.stdout)
        self.assertIn("audit: imports: not checked: opencode.json: it uses opencode.jsonc", result.stdout)
        self.assertIn("audit: fossil: not checked: no instruction file holds rules of its own", result.stdout)
        result = self.audit()
        self.assertIn("audit: global: finding: ~/.config/research-skills/AGENTS.md is missing", result.stdout)
        self.assertIn("audit: global: not checked: no agent's folder was found", result.stdout)

    def test_the_audit_checks_the_wiring_of_each_installed_agent(self):
        self.assert_set_up(self.setup_project())
        for folder in (".claude", ".codex"):
            os.makedirs(os.path.join(self.home, folder))
        write(os.path.join(self.home, ".codex", "AGENTS.override.md"), "x\n")
        result = self.audit()
        self.assertEqual(result.returncode, 1)
        self.assertIn("audit: global: finding: ~/.claude/CLAUDE.md: not wired to the rules", result.stdout)
        self.assertIn("audit: global: finding: ~/.codex/AGENTS.md: not wired to the rules", result.stdout)
        self.assertIn("audit: global: finding: ~/.codex/AGENTS.override.md is there, and Codex reads it instead",
                      result.stdout)
        self.assert_set_up(self.setup_project())
        self.assertIn("audit: global: ok: ~/.codex/AGENTS.md is wired to the rules", self.audit().stdout)

    def test_the_audit_flags_rules_committed_once_long_ago(self):
        self.assert_set_up(self.setup_project())
        write(self.agents, OWN_RULES)
        self.git("add", "AGENTS.md")
        old = dict(os.environ, **IDENTITY)
        old.update(GIT_AUTHOR_DATE="2020-01-01T00:00:00", GIT_COMMITTER_DATE="2020-01-01T00:00:00")
        subprocess.check_call(("git", "commit", "-qm", "Rules"), cwd=self.project, env=old)
        result = self.audit()
        self.assertRegex(result.stdout, r"audit: fossil: finding: AGENTS.md was committed once, \d+ days ago")
        write(self.agents, OWN_RULES + "Keep runs small.\n")
        self.assertIn("audit: fossil: ok: AGENTS.md: 1 commit,", self.audit().stdout)
        self.git("commit", "-qam", "More rules")
        self.assertIn("audit: fossil: ok: AGENTS.md: 2 commits, the last 0 days ago", self.audit().stdout)

    def test_the_audit_checks_git_ignores_the_local_file(self):
        self.assert_set_up(self.setup_project())
        write(self.ignore, "\n".join(line for line in read(self.ignore).splitlines() if line != "/AGENTS.local.md"))
        self.assertIn("audit: local: finding: git does not ignore AGENTS.local.md", self.audit().stdout)

    def test_the_audit_checks_the_vault_rules_and_prompt_skips(self):
        self.assert_set_up(self.setup_project())
        vault = os.path.join(os.path.dirname(self.project), "vault")
        made = self.run_in(self.project, [sys.executable, os.path.join(self.project, PLACE, "vault.py"), "init",
                                          "--path", vault])
        self.assertEqual(made.returncode, 0, made.stderr)
        self.assert_set_up(self.setup_project())
        self.assertIn("audit: vault: ok: the deny rules", self.audit().stdout)
        claude = os.path.join(self.project, ".claude", "settings.json")
        found = json.loads(read(claude))
        found["permissions"] = {"defaultMode": "bypassPermissions"}
        write(claude, json.dumps(found))
        result = self.audit()
        self.assertEqual(result.returncode, 1)
        self.assertIn("lacks the deny rules Read(", result.stdout)
        self.assertIn("audit: prompts: finding: ", result.stdout)
        self.assertIn("sets defaultMode bypassPermissions", result.stdout)

    def test_the_audit_says_whether_this_machine_can_run_the_lean_validators(self):
        self.assert_set_up(self.setup_project())
        self.assertNotIn("audit: lean:", self.audit().stdout)
        tools = os.path.join(os.path.dirname(self.project), "bin")
        os.makedirs(tools)
        for name in ("lake", "fake-bwrap"):
            write(os.path.join(tools, name), "#!/bin/sh\n")
            os.chmod(os.path.join(tools, name), 0o755)
        self.environment = {"PATH": tools + os.pathsep + os.path.dirname(shutil.which("git")),
                            "COMPARATOR_BWRAP": "fake-bwrap"}
        experiments = os.path.join(self.project, "experiments")
        line = "- V1 (lean) sha256:{}: the bound holds\n".format("0" * 64)
        for name, status in (("2026-12-01-bounds", "active"), ("2026-11-01-old", "finished")):
            os.makedirs(os.path.join(experiments, name))
            write(os.path.join(experiments, name, "PLAN.md"), "# Plan\n\n## Validators\n\n" + line)
            write(os.path.join(experiments, name, "README.md"), "# X\n\n**Status:** `{}`\n".format(status))
        result = self.audit()
        self.assertEqual(result.returncode, 1)
        self.assertIn("audit: lean: finding: 2026-12-01-bounds: Validators declares a lean validator, and the "
                      "experiment holds no Lean project", result.stdout)
        self.assertNotIn("2026-11-01-old", result.stdout)
        toolchain = os.path.join(experiments, "2026-12-01-bounds", "lean", "lean-toolchain")
        os.makedirs(os.path.dirname(toolchain))
        write(toolchain, "leanprover/lean4:v4.36.0\n")
        result = self.audit()
        self.assertIn("audit: lean: ok: experiments/2026-12-01-bounds/lean: lake, Lean 4.36.0 and fake-bwrap are here",
                      result.stdout)
        write(toolchain, "leanprover/lean4:v4.30.0\n")
        self.assertIn("audit: lean: finding: this machine cannot run the lean validators of "
                      "experiments/2026-12-01-bounds/lean: lean-toolchain asks for Lean 4.30.0", self.audit().stdout)
        shutil.rmtree(os.path.join(experiments, "2026-12-01-bounds"))
        self.assertIn("audit: lean: not checked: the lean validators are in finished or abandoned experiments only "
                      "(2026-11-01-old)", self.audit().stdout)

    def test_the_installed_copy_compares_the_project_harness_with_itself(self):
        self.assert_set_up(self.setup_project())
        script = os.path.join(SKILLS, "harness", "setup_project.py")
        result = self.audit("--project", self.project, script=script)
        self.assertIn("audit: harness: ok: the same as the installed skills", result.stdout)
        write(os.path.join(self.project, PLACE, "gone.py"), "x\n")
        result = self.audit("--project", self.project, script=script)
        self.assertIn("audit: harness: finding: 1 file differs from the installed skills", result.stdout)
        self.assertIn("(gone.py)", result.stdout)
        self.assertFalse(os.path.exists(os.path.join(SKILLS, "harness", "__pycache__")))

    def test_the_audit_refuses_a_folder_that_was_never_set_up(self):
        script = os.path.join(SKILLS, "harness", "setup_project.py")
        folder = os.path.join(os.path.dirname(self.project), "plain")
        os.makedirs(folder)
        self.assert_refused(self.audit("--project", folder, script=script), "research-skills is not set up there")
        self.assertEqual(os.listdir(folder), [])

    def test_the_script_uses_only_syntax_that_python_3_6_has(self):
        with open(os.path.join(SKILLS, "harness", "setup_project.py")) as handle:
            ast.parse(handle.read(), feature_version=(3, 6))


if __name__ == "__main__":
    unittest.main()
