"""Tests for skills/harness/reproduction.py. Standard library only, so they also run on Python 3.6."""

import ast
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, "..", "skills", "harness")
SCRIPT = os.path.join(TOOLS, "reproduction.py")
TEMPLATE = os.path.join(HERE, "..", "skills", "reproduce", "assets", "AMBIGUITY.md")
sys.path.insert(0, TOOLS)
import reproduction  # noqa: E402

NAME = "2026-12-01-reproduce-gnn"
PAPER = "2024-silva-gnn"

AUDIT = """# Ambiguity audit: GNN

**Paper:** `literature/notes/2024-silva-gnn.md`
**Authors' code:** https://github.com/x/gnn (MIT, commit abc123)

## Data

### A1. Data set
- **Status:** specified
- **Quote:** "we use PDBbind v2020, refined set" (§4.1)

## Method

### A2. Message passing steps
- **Status:** partly
- **Quote:** "several rounds of message passing" (§3.2)
- **Unclear:** how many rounds
- **Choice:** 3 rounds
- **Source:** ADR 0002; official code `model.py#L40` [FROM_OFFICIAL_CODE]

## Parameters

### A3. Seed
- **Status:** unspecified
- **Choice:** seeds 0, 1, 2
- **Alternatives:** one seed
- **Source:** ADR 0003

## Software and hardware

None.

## Evaluation

None.
"""

CODE = "def model():\n    rounds = 3  # [A2] §3.2\n    return rounds\n\nSEEDS = [0, 1, 2]  # [A3] unspecified, ADR 0003\n"


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


class ReproductionTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        top = os.path.realpath(self.temporary.name)
        self.home = os.path.join(top, "home")
        self.project = os.path.join(top, "project")
        os.makedirs(self.home)
        subprocess.run(["git", "init", "-q", self.project], check=True)
        self.experiment = os.path.join(self.project, "experiments", NAME)
        write(os.path.join(self.experiment, "PLAN.md"), "# Plan: GNN\n\n## Citations\n\nNone.\n")
        self.phase("planning")
        write(os.path.join(self.experiment, "AMBIGUITY.md"), AUDIT)
        write(os.path.join(self.experiment, "code", "model.py"), CODE)
        write(os.path.join(self.project, "literature", "notes", PAPER + ".md"), "# Note\n")
        write(os.path.join(self.project, ".claude", "settings.json"),
              json.dumps({"permissions": {"deny": ["Read(~/research-vaults/project/**)"]}}))

    def tearDown(self):
        self.temporary.cleanup()

    def phase(self, phase):
        write(os.path.join(self.experiment, "STATE.md"), "# State: GNN\n\n**Phase:** `{}`\n".format(phase))

    def run_script(self, *arguments):
        environment = dict(os.environ, HOME=self.home, PYTHONDONTWRITEBYTECODE="1")
        return subprocess.run([sys.executable, SCRIPT] + list(arguments), cwd=self.experiment,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=environment)

    def check(self, *extra):
        return self.run_script("check", *extra)

    def test_a_complete_audit_cited_by_the_code_passes(self):
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("3 entries, 2 choices", result.stderr)

    def test_the_template_parses_with_no_entries_and_every_group(self):
        entries, problems = reproduction.parse(read(TEMPLATE))
        self.assertEqual((entries, problems), ([], []))

    def test_each_problem_of_an_entry_is_listed(self):
        broken = (AUDIT.replace("- **Status:** specified", "- **Status:** clear")
                  .replace("(§3.2)", "").replace("- **Source:** ADR 0003", "- **Source:** my guess")
                  .replace("`model.py#L40` [FROM", "`model.py` [FROM").replace("## Evaluation\n\nNone.\n", "")
                  .replace("### A3.", "### A4."))
        found = " ".join(reproduction.parse(broken)[1])
        self.assertIn("A1: the status must be one of", found)
        self.assertIn("A2: the quote must end with where it stands", found)
        self.assertIn("A2: a choice from the authors' code names its file and line", found)
        self.assertIn("A4: the source must name an ADR", found)
        self.assertIn("numbered A1, A2, ... in order; found A1, A2, A4", found)
        self.assertIn("lacks the groups Evaluation", found)

    def test_a_partly_entry_needs_its_quote_unclear_choice_and_source(self):
        found = " ".join(reproduction.parse(AUDIT.replace("- **Unclear:** how many rounds\n", "")
                                            .replace("- **Choice:** 3 rounds\n", ""))[1])
        self.assertIn("A2 (partly) lacks Unclear", found)
        self.assertIn("A2 (partly) lacks Choice", found)

    def test_a_choice_the_code_does_not_cite_fails_unless_marked(self):
        write(os.path.join(self.experiment, "code", "model.py"), CODE.replace("# [A3] unspecified, ADR 0003", ""))
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("A3 (Seed) is cited nowhere in the code", result.stderr)
        audit = os.path.join(self.experiment, "AMBIGUITY.md")
        write(audit, AUDIT.replace("- **Source:** ADR 0003\n",
                                   "- **Source:** ADR 0003\n- **Code:** not in code: set on the command line\n"))
        self.assertEqual(self.check().returncode, 0)

    def test_code_outside_the_folder_and_an_unknown_entry(self):
        os.remove(os.path.join(self.experiment, "code", "model.py"))
        outside = os.path.join(self.project, "src", "gnn.py")
        write(outside, CODE + "# [A9] §5\n")
        write(os.path.join(self.experiment, "runs", "r1", "log.py"), "# [A8]\n")
        result = self.check("--code", os.path.join(self.project, "src"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("The code cites A9", result.stderr)
        self.assertNotIn("A8", result.stderr)
        self.assertNotIn("cited nowhere", result.stderr)

    def test_notes_list_every_choice_and_wait_for_the_reporting(self):
        made = self.run_script("notes")
        self.assertEqual(made.returncode, 0, made.stderr)
        notes = read(os.path.join(self.experiment, "REPRODUCTION_NOTES.md"))
        self.assertIn("| A2 | Message passing steps: 3 rounds | partly |", notes)
        self.assertIn("| A3 | Seed: seeds 0, 1, 2 | unspecified |", notes)
        self.assertNotIn("| A1 |", notes)
        self.assertIn("exists; edit it instead", self.run_script("notes").stderr)
        self.assertIn("'## Known deviations' is empty", self.check("--notes").stderr)
        notes = re.sub(r"<!--.*?-->", "Written.", notes)
        write(os.path.join(self.experiment, "REPRODUCTION_NOTES.md"), notes)
        result = self.check("--notes")
        self.assertEqual(result.returncode, 0, result.stderr)
        write(os.path.join(self.experiment, "REPRODUCTION_NOTES.md"), notes.replace("| A3 |", "| A? |"))
        self.assertIn("Unspecified choices lacks A3", self.check().stderr)
        write(os.path.join(self.experiment, "REPRODUCTION_NOTES.md"), notes)
        self.phase("reporting")
        result = self.check("--notes")
        self.assertEqual(result.returncode, 1)
        self.assertIn("'## Expected results' still waits for the reporting", result.stderr)
        self.assertIn("'## Verified against' still waits", result.stderr)

    def attest(self):
        attested = subprocess.run([sys.executable, os.path.join(TOOLS, "citations.py"), "attest"], cwd=self.experiment,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                                  env=dict(os.environ, HOME=self.home, PYTHONDONTWRITEBYTECODE="1"))
        self.assertEqual(attested.returncode, 0, attested.stderr)
        return attested

    def test_citations_are_attested_before_hiding_and_checked_without_the_notes(self):
        sys.path.insert(0, TOOLS)
        import citations
        plan = "# Plan: GNN\n\n## Citations\n\n- baseline Silva GNN: {}\n".format(PAPER)
        write(os.path.join(self.experiment, "PLAN.md"), plan)
        environment = dict(os.environ, HOME=self.home, PYTHONDONTWRITEBYTECODE="1")
        refused = subprocess.run([sys.executable, os.path.join(TOOLS, "citations.py"), "attest"], cwd=self.experiment,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                                 env=environment)
        self.assertEqual(refused.returncode, 1)
        self.assertIn("no ```bibtex block", refused.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.experiment, "CITATIONS.attest.json")))
        note = os.path.join(self.project, "literature", "notes", PAPER + ".md")
        write(note, "# Note\n\nSecret method text.\n\n## Reference\n\n```bibtex\n@article{" + PAPER +
              ",\n  doi = {10.1/x}\n}\n```\n")
        self.attest()
        attestation = read(os.path.join(self.experiment, "CITATIONS.attest.json"))
        self.assertIn(PAPER, attestation)
        self.assertNotIn("Secret", attestation)
        write(os.path.join(self.experiment, "PLAN.md"), plan + "- dataset Toy: none: made here (approved by the user "
              "2026-12-22)\n")
        self.assertIn("citations.py attest", self.run_script("hide", PAPER).stderr)
        write(os.path.join(self.experiment, "PLAN.md"), plan)
        self.assertEqual(self.run_script("hide", PAPER).returncode, 0)
        self.assertIn("hidden", subprocess.run(
            [sys.executable, os.path.join(TOOLS, "citations.py"), "attest"], cwd=self.experiment,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=environment).stderr)
        os.remove(note)  # while hidden, the check must not need the note
        self.assertEqual(citations.plan_problems(self.experiment, plan, "executing", reproduction=True), ([], []))
        changed = plan.replace("Silva GNN", "Silva graph network")
        self.assertIn("differs from the one", citations.plan_problems(
            self.experiment, changed, "executing", reproduction=True)[0][0])
        self.assertIn("there is no note", citations.plan_problems(self.experiment, plan, "reporting")[0][0])
        os.remove(os.path.join(self.experiment, "CITATIONS.attest.json"))
        self.assertIn("has no CITATIONS.attest.json", citations.plan_problems(
            self.experiment, plan, "executing", reproduction=True)[0][0])

    def test_check_notes_wants_the_file(self):
        self.assertIn("REPRODUCTION_NOTES.md is missing", self.check("--notes").stderr)

    def test_hide_denies_the_paper_until_the_reporting(self):
        self.phase("executing")
        self.assertIn("the paper is not hidden", self.check().stderr)
        self.assertIn("no note", self.run_script("hide", "2023-other-paper").stderr)
        self.assertIn("citations.py attest", self.run_script("hide", PAPER).stderr)
        self.attest()
        hidden = self.run_script("hide", PAPER)
        self.assertEqual(hidden.returncode, 0, hidden.stderr)
        deny = json.loads(read(os.path.join(self.project, ".claude", "settings.json")))["permissions"]["deny"]
        source = "Read(/{}/literature/sources/{}*)".format(self.project, PAPER)
        self.assertIn(source, deny)
        self.assertIn("Read(/{}/literature/notes/{}.md)".format(self.project, PAPER), deny)
        opencode = json.loads(read(os.path.join(self.project, "opencode.json")))["permissions"]
        self.assertIn({"action": "read", "resource": os.path.join(self.project, "literature", "notes", PAPER + ".md"),
                       "effect": "deny"}, opencode)
        record = json.loads(read(os.path.join(self.project, ".agents", "research.json")))["hidden"][NAME]
        self.assertEqual(record["paper"], PAPER)
        self.assertEqual(self.check().returncode, 0, self.check().stderr)
        self.assertIn("at the phase reporting", self.run_script("unhide").stderr)
        self.phase("reporting")
        shown = self.run_script("unhide")
        self.assertEqual(shown.returncode, 0, shown.stderr)
        self.assertIn("shown again", shown.stdout)
        deny = json.loads(read(os.path.join(self.project, ".claude", "settings.json")))["permissions"]["deny"]
        self.assertEqual(deny, ["Read(~/research-vaults/project/**)"])
        self.assertEqual(json.loads(read(os.path.join(self.project, "opencode.json")))["permissions"], [])
        self.assertEqual(json.loads(read(os.path.join(self.project, ".agents", "research.json")))["hidden"], {})
        self.assertIn("Nothing was hidden", self.run_script("unhide").stdout)

    def test_a_worktree_is_hidden_too(self):
        subprocess.run(["git", "-C", self.project, "-c", "user.name=t", "-c", "user.email=t@t", "-c",
                        "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", "start"], check=True)
        tree = os.path.join(self.project, ".worktrees", NAME)
        subprocess.run(["git", "-C", self.project, "worktree", "add", "-q", tree], check=True)
        self.experiment = os.path.join(tree, "experiments", NAME)
        write(os.path.join(self.experiment, "PLAN.md"), "# Plan: GNN\n\n## Citations\n\nNone.\n")
        self.phase("executing")
        write(os.path.join(self.experiment, "AMBIGUITY.md"), AUDIT)
        write(os.path.join(self.experiment, "model.py"), CODE)
        self.attest()
        self.assertEqual(self.run_script("hide", PAPER).returncode, 0)
        deny = json.loads(read(os.path.join(tree, ".claude", "settings.json")))["permissions"]["deny"]
        self.assertIn("Read(/{}/literature/notes/{}.md)".format(tree, PAPER), deny)
        self.assertIn("Read(/{}/literature/notes/{}.md)".format(self.project, PAPER), deny)
        self.assertEqual(self.check().returncode, 0, self.check().stderr)

    def test_runs_on_python_3_6(self):
        with open(SCRIPT, encoding="utf-8") as handle:
            ast.parse(handle.read(), feature_version=(3, 6))


if __name__ == "__main__":
    unittest.main()
