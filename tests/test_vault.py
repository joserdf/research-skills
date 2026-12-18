"""Tests for skills/harness/vault.py. Standard library only, so they also run on Python 3.6."""

import ast
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, "..", "skills", "harness")
SCRIPT = os.path.join(TOOLS, "vault.py")
NAME = "2026-12-01-poses"
RUN = "import os, sys\nfound = os.path.isfile(os.path.join(sys.argv[1], 'results.csv'))\nprint('secret threshold 0.7')\nsys.exit(0 if found else 1)\n"


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def plan(validators):
    return "# Plan: Poses\n\n## Question\n\nDo poses rank?\n\n## Validators\n\n{}\n\n## Amendments\n\nNone.\n".format(validators)


class VaultTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        top = os.path.realpath(self.temporary.name)
        self.home = os.path.join(top, "home")
        self.project = os.path.join(top, "project")
        os.makedirs(self.home)
        os.makedirs(self.project)
        subprocess.run(["git", "init", "-q", self.project], check=True)
        self.experiment = os.path.join(self.project, "experiments", NAME)
        write(os.path.join(self.experiment, "PLAN.md"), plan("None: not yet."))
        write(os.path.join(self.experiment, "STATE.md"), "# State: Poses\n\n**Phase:** `executing`\n")
        self.vault = os.path.join(self.home, "research-vaults", "project")
        made = self.run_script("init", cwd=self.project)
        self.assertEqual(made.returncode, 0, made.stderr)

    def tearDown(self):
        self.temporary.cleanup()

    def run_script(self, *arguments, **options):
        environment = dict((key, value) for key, value in os.environ.items()
                           if key not in ("CLAUDE_CODE_SESSION_ID", "RESEARCH_SESSION_ID"))
        environment.update(HOME=self.home, PYTHONDONTWRITEBYTECODE="1", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                           GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        if options.get("session"):
            environment["RESEARCH_SESSION_ID"] = options["session"]
        return subprocess.run([sys.executable, SCRIPT] + list(arguments), cwd=options.get("cwd", self.experiment),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=environment)

    def bundle(self, kind="script", run=RUN, checklist=None):
        source = tempfile.mkdtemp(dir=self.home)
        write(os.path.join(source, "VALIDATOR.md"), "# V\n\n**Kind:** {}\n\nPasses when results.csv exists.\n".format(kind))
        if run:
            write(os.path.join(source, "run.py"), run)
        if checklist:
            write(os.path.join(source, "CHECKLIST.md"), checklist)
        return source

    def add(self, name, source, session="planner", *extra):
        added = self.run_script("add", name, "--from", source, *extra, session=session)
        self.assertEqual(added.returncode, 0, added.stderr)
        return added.stdout.strip().replace("<what it checks>", "the results exist")

    def test_init_makes_the_vault_and_the_deny_rules(self):
        self.assertTrue(os.path.isdir(os.path.join(self.vault, ".git")))
        self.assertEqual(json.loads(read(os.path.join(self.project, ".agents", "research.json")))["vault"],
                         "~/research-vaults/project")
        deny = json.loads(read(os.path.join(self.project, ".claude", "settings.json")))["permissions"]["deny"]
        self.assertEqual(deny, ["Read(~/research-vaults/project/**)", "Edit(~/research-vaults/project/**)"])
        rules = json.loads(read(os.path.join(self.project, "opencode.json")))["permissions"]
        self.assertIn({"action": "read", "resource": "~/research-vaults/project/*", "effect": "deny"}, rules)
        self.assertEqual(self.run_script("init", cwd=self.project).returncode, 0)
        self.assertEqual(len(json.loads(read(os.path.join(self.project, "opencode.json")))["permissions"]), 6)
        moved = self.run_script("init", "--path", os.path.join(self.home, "elsewhere"), cwd=self.project)
        self.assertIn("The project's vault is", moved.stderr)

    def test_add_moves_the_validator_and_prints_its_plan_line(self):
        source = self.bundle()
        line = self.add("V1", source)
        self.assertRegex(line, r"^- V1 \(script\) sha256:[0-9a-f]{64}: the results exist$")
        self.assertFalse(os.path.exists(source))
        self.assertTrue(os.path.isfile(os.path.join(self.vault, NAME, "V1", "run.py")))
        log = subprocess.check_output(["git", "-C", self.vault, "log", "--format=%s"], universal_newlines=True)
        self.assertIn("Add {}/V1".format(NAME), log)
        self.assertIn("--replace", self.run_script("add", "V1", "--from", self.bundle(), session="planner").stderr)
        self.assertIn("needs run.py", self.run_script("add", "V2", "--from", self.bundle(run=None)).stderr)
        self.assertIn("CHECKLIST.md", self.run_script("add", "V2", "--from", self.bundle("checklist", run=None)).stderr)
        inside = os.path.join(self.experiment, "v")
        write(os.path.join(inside, "VALIDATOR.md"), "**Kind:** script\n")
        self.assertIn("outside the experiment folder", self.run_script("add", "V2", "--from", inside).stderr)
        self.assertIn(line.split(": ", 1)[0][2:], self.run_script("hash").stdout)

    def test_guard_keeps_the_planning_session_out(self):
        self.assertEqual(self.run_script("guard").returncode, 0)  # no validators declared
        line = self.add("V1", self.bundle())
        write(os.path.join(self.experiment, "PLAN.md"), plan(line))
        self.assertEqual(self.run_script("guard", session="planner").returncode, 2)
        self.assertEqual(self.run_script("guard").returncode, 3)
        self.assertEqual(self.run_script("guard", session="executor").returncode, 0)
        self.assertEqual(json.loads(read(os.path.join(self.vault, NAME, "sessions.json"))),
                         {"planners": ["planner"], "executors": ["executor"]})

    def test_run_record_decide_and_reveal(self):
        line = self.add("V1", self.bundle())
        checklist = self.add("V2", self.bundle("checklist", run=None, checklist="- [ ] The poses look sane\n"))
        write(os.path.join(self.experiment, "PLAN.md"), plan(line + "\n" + checklist.replace("the results exist", "a look")))
        self.run_script("guard", session="executor")
        self.assertIn("planned or executed", self.run_script("run", session="executor").stderr)
        ran = self.run_script("run", session="reviewer")
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertIn("V1: failed", ran.stdout)
        self.assertIn("V2: checklist", ran.stdout)
        self.assertNotIn("secret", ran.stdout + ran.stderr)
        self.assertIn("secret threshold 0.7", read(os.path.join(self.vault, NAME, "results", "V1.md")))
        self.assertIn("The poses look sane", self.run_script("checklist", "V2", session="reviewer").stdout)
        self.assertEqual(self.run_script("record", "V2", "--passed", "--note", "fine", session="reviewer").returncode, 0)
        self.assertIn("at the phase reporting", self.run_script("reveal").stderr)
        state = os.path.join(self.experiment, "STATE.md")
        write(state, read(state).replace("`executing`", "`reporting`"))
        self.assertIn("V1 failed and its decision is 'none'", self.run_script("reveal").stderr)
        self.assertIn("only a failure", self.run_script("decide", "V2", "result").stderr)
        self.assertEqual(self.run_script("decide", "V1", "result").returncode, 0)
        write(os.path.join(self.project, "literature", "notes", "2024-silva-gnn.md"), "# Note\n")
        hidden = subprocess.run([sys.executable, os.path.join(TOOLS, "reproduction.py"), "hide", "2024-silva-gnn"],
                                cwd=self.experiment, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                universal_newlines=True, env=dict(os.environ, HOME=self.home))
        self.assertEqual(hidden.returncode, 0, hidden.stderr)
        settings = os.path.join(self.project, ".claude", "settings.json")
        self.assertIn("2024-silva-gnn", read(settings))
        revealed = self.run_script("reveal")
        self.assertEqual(revealed.returncode, 0, revealed.stderr)
        self.assertNotIn("2024-silva-gnn", read(settings))
        self.assertIn("Read(~/research-vaults/project/**)", read(settings))
        text = read(os.path.join(self.experiment, "VALIDATION.md"))
        self.assertIn("## V1 (script): failed", text)
        self.assertRegex(text, r"\*\*Decision:\*\* result, \d{4}-\d{2}-\d{2}")
        self.assertIn("secret threshold 0.7", text)
        self.assertIn("## V2 (checklist): passed", text)
        write(os.path.join(self.experiment, "results.csv"), "a\n")
        self.assertIn("V1: passed", self.run_script("run", "V1", session="reviewer").stdout)

    def test_a_changed_validator_is_refused(self):
        line = self.add("V1", self.bundle())
        write(os.path.join(self.experiment, "PLAN.md"), plan(line))
        with open(os.path.join(self.vault, NAME, "V1", "run.py"), "a") as handle:
            handle.write("# loosened\n")
        self.assertIn("not the one PLAN.md declares", self.run_script("run", session="reviewer").stderr)
        sys.path.insert(0, TOOLS)
        try:
            import check_experiment
            here = os.getcwd()
            os.chdir(self.experiment)
            os.environ["HOME"], home = self.home, os.environ.get("HOME")
            try:
                problems = check_experiment.validator_problems(read("PLAN.md"), "executing")
                reporting = check_experiment.validator_problems(read("PLAN.md"), "reporting")
            finally:
                os.chdir(here)
                os.environ["HOME"] = home
        finally:
            sys.path.pop(0)
        self.assertEqual(len(problems), 1)
        self.assertIn("is not the one the plan declares", problems[0])
        self.assertIn("VALIDATION.md is missing. At the phase reporting, write it with vault.py reveal.", reporting)

    def test_the_plan_section_is_checked(self):
        sys.path.insert(0, TOOLS)
        try:
            import vault
        finally:
            sys.path.pop(0)
        self.assertEqual(vault.declared(plan("None: a literature survey."))[1], [])
        self.assertIn("empty", vault.declared(plan("<!-- nothing -->"))[1][0])
        problems = vault.declared(plan("- V2 (magic) sha256:{}: x\nNone.".format("a" * 64)))[1]
        self.assertTrue(any("the kind magic" in problem for problem in problems))
        self.assertTrue(any("V2 should be V1" in problem for problem in problems))
        self.assertTrue(any(re.search("'None.' is not", problem) for problem in problems))

    def test_the_script_uses_only_syntax_that_python_3_6_has(self):
        ast.parse(read(SCRIPT), feature_version=(3, 6))


if __name__ == "__main__":
    unittest.main()
