"""Tests for skills/harness/vault.py. Standard library only, so they also run on Python 3.6."""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

from direction_fixture import checkpoint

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
    return "# Plan: Poses\n\n## Question\n\nDo poses rank?\n\n## Expected result\n\nRank above the baseline.\n\n## Citations\n\nNone.\n\n## Validators\n\n{}\n\n## Amendments\n\nNone.\n".format(validators)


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
        write(os.path.join(self.experiment, "README.md"), "# Poses\n\n**Status:** `active`\n")
        write(os.path.join(self.experiment, "STATE.md"), "# State: Poses\n\n**Phase:** `executing`\n\n"
              "## Waves\n\n### W1: toy\n- toy: dropped\n**Accepted:** 2026-12-19 by user: enough.\n")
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
        return subprocess.run([sys.executable, options.get("script", SCRIPT)] + list(arguments), cwd=options.get("cwd", self.experiment),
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

    def test_a_tests_validator_is_sealed_only_with_a_reviewed_audit(self):
        source = self.bundle("tests")
        write(os.path.join(source, "tests", "test_hidden.py"), "def test_hidden():\n    assert True\n")
        self.assertIn("TEST_AUDIT.json", self.run_script("add", "V1", "--from", source, session="planner").stderr)
        audit = os.path.join(TOOLS, "testaudit.py")
        record = os.path.join(source, "TEST_AUDIT.json")
        subprocess.run([sys.executable, audit, "collect", "--root", source, "--tests", "tests", "--out", record],
                       check=True, stdout=subprocess.PIPE)
        self.assertIn("fresh review", self.run_script("add", "V1", "--from", source, session="planner").stderr)
        review = os.path.join(self.home, "review.json")
        write(review, json.dumps({"reviewer": "fresh agent", "summary": "One hidden test, nothing to cut.",
                                  "criteria": {name: "checked" for name in
                                               ("duplicate-case", "wording-pin", "same-path", "slow-setup")},
                                  "findings": []}))
        subprocess.run([sys.executable, audit, "complete", record, "--review", review], check=True, stdout=subprocess.PIPE)
        self.assertRegex(self.add("V1", source), r"^- V1 \(tests\) sha256:")
        self.assertTrue(os.path.isfile(os.path.join(self.vault, NAME, "V1", "TEST_AUDIT.json")))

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
        state = os.path.join(self.experiment, "STATE.md")
        write(state, read(state).replace("`executing`", "`verifying`"))
        checkpoint(self.experiment)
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
        write(state, read(state).replace("`verifying`", "`reporting`"))
        self.assertIn("V1 failed and its decision is 'none'", self.run_script("reveal").stderr)
        self.assertIn("only a failure", self.run_script("decide", "V2", "result").stderr)
        self.assertEqual(self.run_script("decide", "V1", "result").returncode, 0)
        write(os.path.join(self.project, "literature", "notes", "2024-silva-gnn.md"), "# Note\n")
        self.attest()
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
        write(state, read(state).replace("`reporting`", "`verifying`"))
        self.assertIn("V1: passed", self.run_script("run", "V1", session="reviewer").stdout)

    def test_direction_gates_every_validator_entrypoint_and_reopening(self):
        line = self.add("V1", self.bundle())
        checklist = self.add("V2", self.bundle("checklist", run=None, checklist="- [ ] Look\n"))
        write(os.path.join(self.experiment, "PLAN.md"), plan(line + "\n" + checklist))
        state = os.path.join(self.experiment, "STATE.md")
        write(state, read(state).replace("`executing`", "`verifying`"))
        for args in (("run",), ("checklist", "V2"), ("record", "V2", "--passed")):
            result = self.run_script(*args, session="reviewer")
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("fresh direction checkpoint", result.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.vault, NAME, "results")))
        checkpoint(self.experiment)
        self.assertEqual(self.run_script("run", session="reviewer").returncode, 0)
        self.assertEqual(self.run_script("decide", "V1", "reopen-same").returncode, 0)
        journal = read(os.path.join(self.experiment, "DIRECTION.json"))
        self.assertIn('"kind": "reopen"', journal)
        self.assertNotIn("secret threshold", journal)
        self.assertIn("fresh direction checkpoint", self.run_script("run", session="reviewer").stderr)
        checkpoint(self.experiment)
        self.assertEqual(self.run_script("run", session="reviewer").returncode, 0)
        write(os.path.join(self.experiment, "runs", "new", "run.json"), '{"status":"completed","outputs":{}}')
        for args in (("run",), ("checklist", "V2"), ("record", "V2", "--passed")):
            self.assertIn("evidence changed", self.run_script(*args, session="reviewer").stderr)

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

    def check_experiment(self):
        return self.run_script(script=os.path.join(TOOLS, "check_experiment.py"))

    def test_missing_deny_rules_refuse_guard_and_run_and_are_listed_by_the_checker(self):
        line = self.add("V1", self.bundle())
        write(os.path.join(self.experiment, "PLAN.md"), plan(line))
        for relative in (".claude/settings.json", "opencode.json"):
            path = os.path.join(self.project, relative)
            original = read(path)
            write(path, "{}")
            for command in ("guard", "run"):
                result = self.run_script(command, session="executor")
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn(path + " lacks the deny rules", result.stderr)
                self.assertIn("vault.py init", result.stderr)
            checked = self.check_experiment()
            self.assertIn(path + " lacks the deny rules", checked.stderr)
            write(path, original)
        self.assertFalse(os.path.exists(os.path.join(self.vault, NAME, "results")))

    def test_configured_vault_is_checked_even_without_declared_validators(self):
        os.remove(os.path.join(self.project, "opencode.json"))
        result = self.run_script("guard")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("lacks the deny rules", result.stderr)

    def test_malformed_permission_settings_refuse_without_a_traceback(self):
        for relative, contents in ((".claude/settings.json", "["), (".claude/settings.json", "[]"),
                                   (".claude/settings.json", '{"permissions": []}'),
                                   (".claude/settings.json", '{"permissions": {"deny": "wrong"}}'),
                                   ("opencode.json", '{"permissions": {}}'),
                                   ("opencode.json", '{"permissions": [null]}'),
                                   ("opencode.json", '{"permissions": [{"action": "read", "resource": 3}]}')):
            path = os.path.join(self.project, relative)
            original = read(path)
            write(path, contents)
            result = self.run_script("guard")
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn(path, result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            write(path, original)

    def test_later_opencode_allows_include_narrow_paths_and_home_spellings(self):
        path = os.path.join(self.project, "opencode.json")
        original = json.loads(read(path))
        for action in ("read", "edit", "external_directory", "*", "r*", "external_director?"):
            for resource in ("*", "~/research-vaults/project/*", "$HOME/research-vaults/project/V1/run.py",
                             os.path.join(self.vault, "V1", "run.py"), "~/research-vaults/projec?/V?/*.py"):
                found = dict(original)
                found["permissions"] = original["permissions"] + [
                    {"action": action, "resource": resource, "effect": "allow"}]
                write(path, json.dumps(found))
                result = self.run_script("guard")
                self.assertEqual(result.returncode, 2, (action, resource, result.stderr))
                self.assertIn("last matching rule wins", result.stderr)
        write(path, json.dumps(original))

    def test_opencode_last_match_restores_the_deny_and_unrelated_allows_pass(self):
        path = os.path.join(self.project, "opencode.json")
        original = json.loads(read(path))
        allow = {"action": "read", "resource": "~/research-vaults/project/V1/run.py", "effect": "allow"}
        deny = dict(allow, effect="deny")
        for extra in ([allow, deny],
                      [{"action": "read", "resource": "~/research-vaults/other/*", "effect": "allow"}],
                      [{"action": "shell", "resource": "*", "effect": "allow"}],
                      [{"action": "read", "resource": "*", "effect": "ask"}]):
            found = dict(original)
            found["permissions"] = original["permissions"] + extra
            write(path, json.dumps(found))
            self.assertEqual(self.run_script("guard").returncode, 0, extra)
        found["permissions"] = [allow] + original["permissions"]
        write(path, json.dumps(found))
        self.assertEqual(self.run_script("guard").returncode, 0)

    def test_bypass_mode_is_a_warning_in_shared_or_local_settings(self):
        state = os.path.join(self.experiment, "STATE.md")
        write(state, read(state).replace("`executing`", "`verifying`"))
        checkpoint(self.experiment)
        for relative in (".claude/settings.json", ".claude/settings.local.json"):
            path = os.path.join(self.project, relative)
            original = read(path) if os.path.isfile(path) else "{}"
            found = json.loads(original)
            found.setdefault("permissions", {})["defaultMode"] = "bypassPermissions"
            write(path, json.dumps(found))
            for command in ("guard", "run"):
                result = self.run_script(command)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("warning: " + path, result.stderr)
                self.assertIn("whether the deny rules still hold", result.stderr)
            self.assertIn("warning: " + path, self.check_experiment().stderr)
            write(path, original)
        user = os.path.join(self.home, ".claude", "settings.json")
        os.makedirs(os.path.dirname(user), exist_ok=True)
        write(user, '{"permissions": {"defaultMode": "bypassPermissions"}}')
        result = self.run_script("guard")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("warning: " + user, result.stderr)
        os.remove(user)
        path = os.path.join(self.project, "opencode.json")
        original = read(path)
        found = json.loads(original)
        found["permission"] = "allow"
        write(path, json.dumps(found))
        result = self.run_script("guard")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('warning: {} sets "permission": "allow"'.format(path), result.stderr)
        self.assertIn("whether the deny rules still hold", result.stderr)
        write(path, original)
        self.assertNotIn("warning:", self.run_script("guard").stderr)

    def test_worktree_and_project_rules_are_both_checked(self):
        self.run_git("add", ".")
        self.run_git("commit", "-qm", "start")
        tree = os.path.join(self.project, ".worktrees", NAME)
        self.run_git("worktree", "add", "-q", tree)
        self.experiment = os.path.join(tree, "experiments", NAME)
        self.assertEqual(self.run_script("guard").returncode, 0)
        for root in (self.project, tree):
            for relative in (".claude/settings.json", "opencode.json"):
                path = os.path.join(root, relative)
                original = read(path)
                write(path, "{}")
                result = self.run_script("guard")
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn(path + " lacks the deny rules", result.stderr)
                self.assertIn("sync_worktree.py", result.stderr)
                self.assertIn(path + " lacks the deny rules", self.check_experiment().stderr)
                write(path, original)

    def attest(self):
        attested = subprocess.run([sys.executable, os.path.join(TOOLS, "citations.py"), "attest"], cwd=self.experiment,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                                  env=dict(os.environ, HOME=self.home, PYTHONDONTWRITEBYTECODE="1"))
        self.assertEqual(attested.returncode, 0, attested.stderr)

    def run_git(self, *arguments):
        subprocess.run(["git", "-C", self.project, "-c", "user.name=t", "-c", "user.email=t@t", "-c",
                        "commit.gpgsign=false"] + list(arguments), check=True,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def test_hidden_paper_rules_are_checked_without_validators(self):
        paper = "2024-silva-gnn"
        write(os.path.join(self.project, "literature", "notes", paper + ".md"), "# Note\n")
        self.attest()
        hidden = self.run_script("hide", paper, script=os.path.join(TOOLS, "reproduction.py"))
        self.assertEqual(hidden.returncode, 0, hidden.stderr)
        self.assertEqual(self.run_script("guard").returncode, 0)
        for relative in (".claude/settings.json", "opencode.json"):
            path = os.path.join(self.project, relative)
            original = read(path)
            found = json.loads(original)
            rules = found["permissions"]["deny"] if relative.startswith(".claude") else found["permissions"]
            rules[:] = [item for item in rules if paper not in str(item)]
            write(path, json.dumps(found))
            result = self.run_script("guard")
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("reproduction.py hide " + paper, result.stderr)
            self.assertIn("reproduction.py hide " + paper, self.check_experiment().stderr)
            write(path, original)
        path = os.path.join(self.project, "opencode.json")
        found = json.loads(read(path))
        found["permissions"].append({"action": "read", "resource": os.path.join(
            self.project, "literature", "sources", paper + ".pdf"), "effect": "allow"})
        write(path, json.dumps(found))
        self.assertIn("last matching rule wins", self.run_script("guard").stderr)

    def test_a_worktree_created_before_hiding_needs_its_own_paper_denies(self):
        paper = "2024-silva-gnn"
        write(os.path.join(self.project, "literature", "notes", paper + ".md"), "# Note\n")
        self.attest()  # the planning session attests and commits before it hides the paper
        self.run_git("add", ".")
        self.run_git("commit", "-qm", "start")
        tree = os.path.join(self.project, ".worktrees", NAME)
        self.run_git("worktree", "add", "-q", tree)
        hidden = self.run_script("hide", paper, script=os.path.join(TOOLS, "reproduction.py"))
        self.assertEqual(hidden.returncode, 0, hidden.stderr)
        self.experiment = os.path.join(tree, "experiments", NAME)
        refused = self.run_script("guard")
        self.assertEqual(refused.returncode, 2, refused.stderr)
        self.assertIn(os.path.join(tree, "opencode.json") + " lacks", refused.stderr)
        hidden = self.run_script("hide", paper, script=os.path.join(TOOLS, "reproduction.py"))
        self.assertEqual(hidden.returncode, 0, hidden.stderr)
        self.assertEqual(self.run_script("guard").returncode, 0)
        local = os.path.join(tree, ".claude", "settings.local.json")
        write(local, '{"permissions": {"defaultMode": "bypassPermissions"}}')
        self.assertIn("warning: " + local, self.check_experiment().stderr)

    def test_worktree_cannot_point_to_a_different_unchecked_vault(self):
        self.run_git("add", ".")
        self.run_git("commit", "-qm", "start")
        tree = os.path.join(self.project, ".worktrees", NAME)
        self.run_git("worktree", "add", "-q", tree)
        path = os.path.join(tree, ".agents", "research.json")
        write(path, json.dumps({"vault": "~/different-vault"}))
        self.experiment = os.path.join(tree, "experiments", NAME)
        refused = self.run_script("guard")
        self.assertEqual(refused.returncode, 2, refused.stderr)
        self.assertIn("configure different vaults", refused.stderr)
        self.assertIn("configure different vaults", self.check_experiment().stderr)

    def test_wildcards_are_whole_value_and_brackets_are_literal(self):
        sys.path.insert(0, TOOLS)
        try:
            import vault
        finally:
            sys.path.pop(0)
        rule = {"action": "read", "resource": "/vault/*", "effect": "deny"}
        examples = [("/vault/a/b.py", True), ("/va?lt/*.py", True), ("/other/*", False),
                    ("/vault/[a].py", True), ("/vault", False), ("/vault/", True)]
        for resource, expected in examples:
            allow = dict(rule, resource=resource, effect="allow")
            self.assertEqual(bool(vault.overriding([rule, allow], 0, rule)), expected, resource)
        literal = dict(rule, resource="/vault/[a].py")
        allow = dict(rule, resource="/vault/a.py", effect="allow")
        self.assertIsNone(vault.overriding([literal, allow], 0, literal))
        broad = dict(rule, effect="allow")
        narrow = dict(rule, resource="/vault/a", effect="deny")
        self.assertEqual(vault.overriding([rule, broad, narrow], 0, rule), broad)
        unrelated = dict(broad, resource="/elsewhere/*")
        self.assertEqual(vault.overriding([rule, broad, unrelated], 0, rule), broad)
        restored = dict(rule, resource="/va?lt/*", effect="deny")
        self.assertIsNone(vault.overriding([rule, broad, restored], 0, rule))


if __name__ == "__main__":
    unittest.main()
