"""Tests for skills/harness/lean.py and the lean validator kind of vault.py, with a fake lake.

Standard library only, so they also run on Python 3.6. No Lean toolchain is needed: a fake lake on the
PATH records what comparator would have judged.
"""

import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from direction_fixture import checkpoint

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, "..", "skills", "harness")
LEAN = os.path.join(TOOLS, "lean.py")
VAULT = os.path.join(TOOLS, "vault.py")
NAME = "2026-12-01-bounds"
CHALLENGE = "theorem bound (n : Nat) : n < n + 1 := sorry\n"
FAKE_LAKE = """#!{python}
import json, os, sys
if sys.argv[1:] != ["comparator", "--json"]:
    sys.exit(3)
def text(path):
    return open(path, encoding="utf-8").read() if os.path.isfile(path) else None
seen = {{"challenge": text("Challenge.lean"), "lakefile": text("lakefile.toml"), "lake": os.path.isdir(".lake"),
        "config": json.loads(text("comparator.json"))}}
with open(os.environ["FAKE_LAKE_LOG"], "w", encoding="utf-8") as handle:
    json.dump(seen, handle)
proved = "PROVED" in (text("Solution.lean") or "")
print(json.dumps({{"judgment": "accepted" if proved else "rejected"}}))
sys.exit(0 if proved else 1)
"""


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def plan(validators):
    return ("# Plan: Bounds\n\n## Question\n\nIs the bound tight?\n\n## Expected result\n\nIt holds.\n\n"
            "## Citations\n\nNone.\n\n## Validators\n\n{}\n\n## Amendments\n\nNone.\n".format(validators))


def sign(path):
    """Fill the fidelity sections that lean.py bundle leaves to complete."""
    text = read(path)
    text = text.replace("## Statement in words\n\n", "## Statement in words\n\nFor every natural number n, n < n + 1.\n")
    text = text.replace("<why the user allows it>", "the choice lemma needs it")
    text = text.replace(text[text.index("**Signed off:**"):], "**Signed off:** 2026-12-20 by user: same bound.\n")
    write(path, text)


class LeanTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        top = os.path.realpath(self.temporary.name)
        self.home = os.path.join(top, "home")
        self.project = os.path.join(top, "project")
        self.bin = os.path.join(top, "bin")
        self.log = os.path.join(top, "lake.json")
        os.makedirs(self.home)
        subprocess.run(["git", "init", "-q", self.project], check=True)
        for name, body in (("lake", FAKE_LAKE.format(python=sys.executable)), ("fake-bwrap", "#!/bin/sh\n")):
            write(os.path.join(self.bin, name), body)
            os.chmod(os.path.join(self.bin, name), 0o755)
        self.experiment = os.path.join(self.project, "experiments", NAME)
        write(os.path.join(self.experiment, "PLAN.md"), plan("None: not yet."))
        write(os.path.join(self.experiment, "README.md"), "# Bounds\n\n**Status:** `active`\n")
        write(os.path.join(self.experiment, "STATE.md"), "# State: Bounds\n\n**Phase:** `executing`\n\n"
              "## Waves\n\n### W1: proof\n- proof: dropped\n**Accepted:** 2026-12-19 by user: fine.\n")
        self.lean = os.path.join(self.experiment, "lean")
        write(os.path.join(self.lean, "lakefile.toml"), 'name = "bounds"\ndefaultTargets = ["Challenge", "Solution"]\n')
        write(os.path.join(self.lean, "lake-manifest.json"), '{"version": "1.1.0", "packages": []}\n')
        write(os.path.join(self.lean, "lean-toolchain"), "leanprover/lean4:v4.37.1\n")
        write(os.path.join(self.lean, "Challenge.lean"), CHALLENGE)
        write(os.path.join(self.lean, "Solution.lean"), "theorem bound (n : Nat) : n < n + 1 := by omega -- PROVED\n")
        write(os.path.join(self.lean, ".lake", "build", "stale.olean"), "old\n")
        self.vault = os.path.join(self.home, "research-vaults", "project")
        made = self.call(VAULT, "init", cwd=self.project)
        self.assertEqual(made.returncode, 0, made.stderr)

    def tearDown(self):
        self.temporary.cleanup()

    def call(self, script, *arguments, **options):
        environment = dict((key, value) for key, value in os.environ.items()
                           if key not in ("CLAUDE_CODE_SESSION_ID", "RESEARCH_SESSION_ID", "COMPARATOR_BWRAP"))
        tools = [os.path.dirname(shutil.which("git"))]
        environment.update(HOME=self.home, PYTHONDONTWRITEBYTECODE="1", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                           GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t", FAKE_LAKE_LOG=self.log,
                           COMPARATOR_BWRAP=options.get("bwrap", "fake-bwrap"),
                           PATH=os.pathsep.join(([self.bin] if options.get("lake", True) else []) + tools))
        if options.get("session"):
            environment["RESEARCH_SESSION_ID"] = options["session"]
        return subprocess.run([sys.executable, script] + list(arguments), cwd=options.get("cwd", self.experiment),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=environment)

    def bundle(self, *extra, **options):
        target = os.path.join(self.home, options.get("name", "v-lean"))
        made = self.call(LEAN, "bundle", target, "--project", self.lean, "--theorem", "bound", *extra)
        self.assertEqual(made.returncode, 0, made.stderr)
        if options.get("signed", True):
            sign(os.path.join(target, "VALIDATOR.md"))
        return target

    def test_check_says_what_the_machine_lacks(self):
        ready = self.call(LEAN, "check", self.lean)
        self.assertEqual(ready.returncode, 0, ready.stderr)
        self.assertIn("Lean 4.37.1 and fake-bwrap", ready.stdout)
        missing = self.call(LEAN, "check", self.lean, lake=False, bwrap="no-such-bwrap")
        self.assertEqual(missing.returncode, 2)
        self.assertIn("lake is not on the PATH", missing.stderr)
        self.assertIn("no-such-bwrap (the sandbox of lake comparator) is not on the PATH", missing.stderr)
        self.assertEqual(len(missing.stderr.strip().splitlines()), 1)
        toolchain = os.path.join(self.lean, "lean-toolchain")
        write(toolchain, "leanprover/lean4:v4.34.0\n")
        self.assertIn("asks for Lean 4.34.0, and lake comparator needs 4.35.0 or later",
                      self.call(LEAN, "check", self.lean).stderr)
        write(toolchain, "leanprover/lean4:nightly-2026-12-01\n")
        self.assertIn("not a release", self.call(LEAN, "check", self.lean).stderr)
        write(toolchain, "leanprover/lean4:v4.38.0-rc2\n")
        self.assertEqual(self.call(LEAN, "check", self.lean).returncode, 0)

    def test_bundle_seals_the_trusted_files_and_vault_add_checks_them(self):
        target = self.bundle("--axiom", "Bounds.choice")
        for name in ("run.py", "VALIDATOR.md", "sealed/lakefile.toml", "sealed/lake-manifest.json",
                     "sealed/lean-toolchain", "sealed/Challenge.lean"):
            self.assertTrue(os.path.isfile(os.path.join(target, name)), name)
        self.assertFalse(os.path.exists(os.path.join(target, "sealed", "Solution.lean")))
        config = json.loads(read(os.path.join(target, "comparator.json")))
        self.assertEqual(config, {"challenge_module": "Challenge", "solution_module": "Solution",
                                  "theorem_names": ["bound"],
                                  "permitted_axioms": ["propext", "Classical.choice", "Quot.sound", "Bounds.choice"]})
        self.assertEqual(json.loads(read(os.path.join(target, "lean.json"))), {"project": "lean"})
        self.assertIn("**Kind:** lean", read(os.path.join(target, "VALIDATOR.md")))
        self.assertIn("exists", self.call(LEAN, "bundle", target, "--project", self.lean, "--theorem", "b").stderr)
        inside = self.call(LEAN, "bundle", os.path.join(self.experiment, "v"), "--project", self.lean, "--theorem", "b")
        self.assertIn("outside the experiment folder", inside.stderr)
        never = self.call(LEAN, "bundle", os.path.join(self.home, "v2"), "--project", self.lean, "--theorem", "b",
                         "--axiom", "sorryAx")
        self.assertIn("sorryAx is never a permitted axiom", never.stderr)
        added = self.call(VAULT, "add", "V1", "--from", target, session="planner")
        self.assertEqual(added.returncode, 0, added.stderr)
        self.assertRegex(added.stdout, r"^- V1 \(lean\) sha256:[0-9a-f]{64}: ")
        forged = self.bundle(name="v-forged")
        config["permitted_axioms"].append("Lean.ofReduceBool")
        write(os.path.join(forged, "comparator.json"), json.dumps(config))
        write(os.path.join(forged, "lean.json"), '{"project": "../elsewhere"}')
        refused = self.call(VAULT, "add", "V2", "--from", forged, session="planner")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("Lean.ofReduceBool is never a permitted axiom", refused.stderr)
        self.assertIn("a folder inside the experiment", refused.stderr)

    def test_vault_add_refuses_a_lean_validator_without_the_fidelity_sign_off(self):
        target = self.bundle("--axiom", "Bounds.choice", signed=False)
        text = read(os.path.join(target, "VALIDATOR.md"))
        for heading in ("## Statement in words", "## Extra axioms", "- Bounds.choice: <why the user allows it>",
                        "**Signed off:** <YYYY-MM-DD> by user:"):
            self.assertIn(heading, text)
        refused = self.call(VAULT, "add", "V1", "--from", target, session="planner")
        self.assertEqual(refused.returncode, 2)
        self.assertEqual(len(refused.stderr.strip().splitlines()), 1)
        for problem in ("needs '## Statement in words'", "needs '**Signed off:** YYYY-MM-DD by user:",
                        "beyond the standard three: Bounds.choice"):
            self.assertIn(problem, refused.stderr)
        sign(os.path.join(target, "VALIDATOR.md"))
        late = read(os.path.join(target, "VALIDATOR.md")).replace("- Bounds.choice: the choice lemma needs it\n", "")
        write(os.path.join(target, "VALIDATOR.md"), late + "\n## Extra axioms\n\n- Bounds.choice: after the sign-off\n")
        self.assertIn("Bounds.choice", self.call(VAULT, "add", "V1", "--from", target, session="planner").stderr)
        plain = self.bundle(name="v-plain", signed=False)
        sign(os.path.join(plain, "VALIDATOR.md"))
        self.assertEqual(self.call(VAULT, "add", "V1", "--from", plain, session="planner").returncode, 0)
        sealed = read(os.path.join(self.vault, NAME, "V1", "VALIDATOR.md"))
        self.assertIn("**Signed off:** 2026-12-20 by user: same bound.", sealed)
        self.assertNotIn("## Extra axioms", sealed)

    def ready_to_run(self):
        line = self.call(VAULT, "add", "V1", "--from", self.bundle(), session="planner").stdout.strip()
        write(os.path.join(self.experiment, "PLAN.md"), plan(line.replace("<what it checks>", "the bound holds")))
        self.assertEqual(self.call(VAULT, "guard", session="executor").returncode, 0)
        state = os.path.join(self.experiment, "STATE.md")
        write(state, read(state).replace("`executing`", "`verifying`"))
        checkpoint(self.experiment)

    def test_run_uses_the_sealed_challenge_on_a_clean_copy(self):
        self.ready_to_run()
        write(os.path.join(self.lean, "Challenge.lean"), "theorem bound : True := sorry\n")
        write(os.path.join(self.lean, "lakefile.toml"), 'name = "weakened"\n')
        ran = self.call(VAULT, "run", session="reviewer")
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(ran.stdout.strip(), "V1: passed")
        seen = json.loads(read(self.log))
        self.assertEqual(seen["challenge"], CHALLENGE)
        self.assertIn('name = "bounds"', seen["lakefile"])
        self.assertFalse(seen["lake"])
        self.assertEqual(seen["config"]["theorem_names"], ["bound"])
        self.assertIn('"judgment": "accepted"', read(os.path.join(self.vault, NAME, "results", "V1.md")))
        write(os.path.join(self.lean, "Solution.lean"), "theorem bound (n : Nat) : n < n + 1 := sorry\n")
        self.assertEqual(self.call(VAULT, "run", session="reviewer").stdout.strip(), "V1: failed")

    def test_run_refuses_a_machine_that_cannot_check_and_records_nothing(self):
        self.ready_to_run()
        refused = self.call(VAULT, "run", session="reviewer", lake=False)
        self.assertEqual(refused.returncode, 2)
        self.assertIn("V1 is a lean validator, and this machine cannot run it: lake is not on the PATH", refused.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.vault, NAME, "results")))
        self.assertFalse(os.path.exists(self.log))

    def test_the_scripts_use_only_syntax_that_python_3_6_has(self):
        for path in (LEAN, os.path.join(TOOLS, "lean-template", "run.py")):
            ast.parse(read(path), path, feature_version=(3, 6))


if __name__ == "__main__":
    unittest.main()
