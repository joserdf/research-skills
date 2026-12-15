"""Tests for skills/voice/scripts/voice.py. Standard library only."""

import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.join(HERE, "..", "skills", "voice")
SCRIPT = os.path.join(SKILL, "scripts", "voice.py")


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def filled():
    """The template with every section filled in and approved."""
    with open(os.path.join(SKILL, "assets", "profile.md"), encoding="utf-8") as handle:
        text = handle.read()
    text = text.replace("# Voice: LANGUAGE", "# Voice: English").replace(
        "**Approved:** never", "**Approved:** 2026-12-14")
    return text.replace("-->\n", "-->\nFilled from the interview.\n")


class VoiceTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        root = os.path.realpath(self.temporary.name)
        self.config = os.path.join(root, "config")
        self.project = os.path.join(root, "project")
        self.worktree = os.path.join(self.project, ".worktrees", "2026-01-01-toy")
        os.makedirs(os.path.join(self.project, ".agents", "skills"))
        os.makedirs(self.worktree)
        self.environment = dict(os.environ, XDG_CONFIG_HOME=self.config)

    def tearDown(self):
        self.temporary.cleanup()

    def run_script(self, *arguments):
        return subprocess.run(
            [sys.executable, SCRIPT] + list(arguments), env=self.environment,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
        )

    def test_find_reports_none_without_a_profile(self):
        result = self.run_script("find", "en", "--project", self.worktree)
        self.assertEqual(result.returncode, 1)
        self.assertIn("no en profile", result.stderr)

    def test_find_falls_back_to_the_global_profile(self):
        path = os.path.join(self.config, "research-skills", "voice", "en.md")
        write(path, filled())
        result = self.run_script("find", "en", "--project", self.worktree)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), path + "\tglobal")

    def test_the_project_profile_overrides_the_global_one(self):
        write(os.path.join(self.config, "research-skills", "voice", "pt.md"), filled())
        path = os.path.join(self.project, ".agents", "voice", "pt.md")
        write(path, filled())
        result = self.run_script("find", "pt", "--project", self.worktree)
        self.assertEqual(result.stdout.strip(), path + "\tproject")

    def test_each_language_is_looked_up_on_its_own(self):
        write(os.path.join(self.project, ".agents", "voice", "pt.md"), filled())
        self.assertEqual(self.run_script("find", "en", "--project", self.worktree).returncode, 1)

    def test_a_filled_and_approved_profile_passes(self):
        path = os.path.join(self.project, "en.md")
        write(path, filled())
        result = self.run_script("check", path)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_the_raw_template_fails(self):
        result = self.run_script("check", os.path.join(SKILL, "assets", "profile.md"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("'# Voice: <language>'", result.stderr)
        self.assertIn("not approved", result.stderr)
        self.assertIn("Section '## Words' is empty", result.stderr)
        self.assertNotIn("'## Do not change' is empty", result.stderr)

    def test_a_missing_section_fails(self):
        path = os.path.join(self.project, "en.md")
        write(path, filled().replace("## Claims and hedging", "## Claims"))
        result = self.run_script("check", path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Section '## Claims and hedging' is missing", result.stderr)


if __name__ == "__main__":
    unittest.main()
