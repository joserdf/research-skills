"""Tests for skills/skill-evals/scripts/skill_lint.py. Standard library only."""

import ast
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "skills", "skill-evals", "scripts", "skill_lint.py")
sys.path.insert(0, os.path.dirname(SCRIPT))
sys.dont_write_bytecode = True

import skill_lint  # noqa: E402

GOOD = "---\nname: {name}\ndescription: Does one thing. Use when the user asks for it.\n---\n# {name}\n"


def write(path, text):
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


class LintTest(unittest.TestCase):
    def setUp(self):
        self.root = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)

    def skill(self, name, body="", frontmatter=None):
        text = frontmatter if frontmatter is not None else GOOD.format(name=name)
        write(os.path.join(self.root, name, "SKILL.md"), text + body)

    def lint(self):
        return skill_lint.lint(self.root)

    def test_the_repository_skills_pass(self):
        failures, warnings = skill_lint.lint(os.path.join(ROOT, "skills"))
        self.assertEqual(failures, [])
        self.assertEqual(warnings, [])

    def test_frontmatter_names_and_descriptions(self):
        self.skill("no-block", frontmatter="# no frontmatter\n")
        self.skill("other", frontmatter=GOOD.format(name="different"))
        self.skill("Bad_Name", frontmatter=GOOD.format(name="Bad_Name"))
        self.skill("long", frontmatter="---\nname: long\ndescription: " + "x" * 1030 + " use when\n---\n")
        self.skill("angle", frontmatter="---\nname: angle\ndescription: Use when <tag> shows.\n---\n")
        self.skill("bare", frontmatter="---\nname: bare\n---\n")
        failures, _ = self.lint()
        text = "\n".join(failures)
        self.assertIn("no-block/SKILL.md: no frontmatter", text)
        self.assertIn("name 'different' is not the folder's name 'other'", text)
        self.assertIn("name 'Bad_Name' is not kebab-case", text)
        self.assertIn("long/SKILL.md: description has 1039 characters", text)
        self.assertIn("angle/SKILL.md: description holds < or >", text)
        self.assertIn("bare/SKILL.md: no description", text)

    def test_folded_and_quoted_descriptions_are_read_whole(self):
        self.skill("folded", frontmatter="---\nname: folded\ndescription: >\n  Does a thing.\n  Use when asked.\n---\n")
        self.skill("quoted", frontmatter='---\nname: quoted\ndescription: "Use when asked."\n---\n')
        self.assertEqual(self.lint(), ([], []))

    def test_warnings_for_length_trigger_keys_and_orphans(self):
        self.skill("big", frontmatter="---\nname: big\ndescription: Does a thing.\nflavour: x\n---\n",
                   body="line\n" * 510)
        write(os.path.join(self.root, "big", "references", "lost.md"), "nobody names me\n")
        failures, warnings = self.lint()
        self.assertEqual(failures, [])
        text = "\n".join(warnings)
        self.assertIn("big/SKILL.md: 516 lines", text)
        self.assertIn("says nothing of when to use", text)
        self.assertIn("unknown frontmatter key 'flavour'", text)
        self.assertIn("big/references/lost.md: no file of the skills folder names it", text)

    def test_files_named_by_folder_pattern_or_import_are_not_orphans(self):
        self.skill("kit", body="Cases live in `selftest/cases`. The template is `assets/paper-<lang>.tex`.\n"
                               "Run `scripts/run.py`.\n")
        write(os.path.join(self.root, "kit", "selftest", "cases", "one.yaml"), "x\n")
        write(os.path.join(self.root, "kit", "assets", "paper-pt.tex"), "x\n")
        write(os.path.join(self.root, "kit", "scripts", "run.py"), "from pkg import helper\n")
        write(os.path.join(self.root, "kit", "scripts", "pkg", "helper.py"), "X = 1\n")
        write(os.path.join(self.root, "kit", "LICENSE-upstream"), "MIT\n")
        self.assertEqual(self.lint(), ([], []))

    def test_paths_resolve_in_the_own_skill_or_the_skill_named_before(self):
        self.skill("report", body="")
        write(os.path.join(self.root, "report", "references", "writing.md"), "# Writing\n")
        self.skill("poster", body=(
            "Read the `report` skill's `references/writing.md`.\n"
            "Then the `report` skill's guide, with its `references/style.md`, which is gone.\n"
            "Our own `references/missing.md` too.\n"
            "A placeholder `references/<name>.md`, a folder `assets/` and a project path `figures/plot.pdf` are skipped.\n"
            "The harness: `.agents/skills/report/references/writing.md` and [a link](references/nope.md).\n"
            "| kind | the `report` skill's notes | `references/own.md` |\n"
            "Ours ends. Then `references/writing.md` of the `report` skill, and `references/plan.md` in the report skill.\n"))
        write(os.path.join(self.root, "poster", "references", "own.md"), "x\n")
        write(os.path.join(self.root, "poster", "references", "deep.md"),
              "See `../SKILL.md` and `../report/SKILL.md` and `../../poster/references/own.md` and `../gone.md`.\n")
        failures, _ = self.lint()
        self.assertEqual(sorted(failures), sorted([
            "poster/SKILL.md:7: names references/style.md which does not exist",
            "poster/SKILL.md:8: names references/missing.md which does not exist",
            "poster/SKILL.md:10: names references/nope.md which does not exist",
            "poster/SKILL.md:12: names references/plan.md which does not exist",
            "poster/references/deep.md:1: names ../gone.md which does not exist",
        ]))

    def test_an_explicit_path_to_a_missing_skill_is_not_silently_skipped(self):
        self.skill("kit", body="Run `.agents/skills/gone/scripts/main.py`.\n")
        failures, _ = self.lint()
        self.assertEqual(failures, ["kit/SKILL.md:6: names .agents/skills/gone/scripts/main.py which does not exist"])

    def test_vendor_folders_are_skipped(self):
        self.skill("figures", body="Uses `vendor/tool/SKILL.md`.\n")
        write(os.path.join(self.root, "figures", "vendor", "tool", "SKILL.md"),
              "---\nname: Upstream Name\n---\nSee `scripts/absent.js`.\n")
        write(os.path.join(self.root, "vendor", "SKILL.md"), "not a skill to lint\n")
        self.assertEqual(self.lint(), ([], []))

    def test_the_command_line(self):
        self.skill("good")
        done = subprocess.run([sys.executable, SCRIPT, self.root], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertIn("1 skills, 0 failures, 0 warnings", done.stdout)
        self.skill("bad", frontmatter="---\nname: wrong\ndescription: Use when.\n---\n")
        done = subprocess.run([sys.executable, SCRIPT, self.root], stdout=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 1)
        self.assertIn("FAIL bad/SKILL.md: name 'wrong'", done.stdout)
        empty = tempfile.mkdtemp(dir=self.root)
        self.assertEqual(subprocess.run([sys.executable, SCRIPT, empty], stderr=subprocess.PIPE).returncode, 2)
        usage = subprocess.run([sys.executable, SCRIPT], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               universal_newlines=True)
        self.assertEqual((usage.returncode, usage.stdout), (2, ""))
        self.assertIn("skill_lint.py", usage.stderr)
        asked = subprocess.run([sys.executable, SCRIPT, "--help"], stdout=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(asked.returncode, 0)
        self.assertIn("skill_lint.py", asked.stdout)

    def test_the_script_uses_only_syntax_that_python_3_6_has(self):
        with open(SCRIPT, encoding="utf-8") as handle:
            ast.parse(handle.read(), feature_version=(3, 6))


if __name__ == "__main__":
    unittest.main()
