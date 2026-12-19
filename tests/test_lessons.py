"""Lesson evidence: references, distinct-experiment counts, verified retirements, consolidation drafts."""

import ast
import os
import subprocess
import sys
import tempfile
import unittest

TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "harness")
sys.dont_write_bytecode = True
sys.path.insert(0, TOOLS)
import capture  # noqa: E402
import lessons  # noqa: E402
import retro  # noqa: E402

FIRST = "2026-12-01-poses"
SECOND = "2026-12-05-ligands"
THIRD = "2026-12-09-scoring"
QUOTE = "the receptor file changed between runs"
NOTE = 'experiments/{}/NOTES.md#receptor "{}"'.format(FIRST, QUOTE)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def lesson(number, title="Pin the receptor", text="Pin the receptor file by hash before docking.",
           applies="A plan docks against a receptor.", source=FIRST, evidence=NOTE, status="active", extra=""):
    block = "\n## L{}: {}\n\n**Date:** 2026-12-15\n**From:** {}\n**Lesson:** {}\n**Applies when:** {}\n".format(
        number, title, source, text, applies)
    if evidence is not None:
        block += "**Evidence:** {}\n".format(evidence)
    return block + "**Status:** {}\n{}".format(status, extra)


def confirmed(date, source, path, quote):
    return '**Confirmed:** {} {}: {} "{}"\n'.format(date, source, path, quote)


class LessonsTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.project = os.path.realpath(self.temporary.name)
        for name in (FIRST, SECOND, THIRD):
            folder = os.path.join(self.project, "experiments", name)
            write(os.path.join(folder, "README.md"), "# Experiment: {}\n".format(name))
            write(os.path.join(folder, "STATE.md"), "# State\n")
        write(os.path.join(self.project, "experiments", FIRST, "NOTES.md"),
              "# Notes\n\n## Receptor\n\nIn the pilot, the receptor file\nchanged between runs.\n")
        write(os.path.join(self.project, "experiments", SECOND, "RETRO.md"), "Pinning caught a changed receptor again.\n")
        write(os.path.join(self.project, "experiments", THIRD, "RETRO.md"), "Hash pinning held for every receptor.\n")
        capture.initialize(self.project)
        self.path = os.path.join(self.project, "LESSONS.md")

    def tearDown(self):
        self.temporary.cleanup()

    def put(self, body, header=""):
        write(self.path, "# Lessons\n" + header + body)

    def cli(self, *args, **options):
        return subprocess.run([sys.executable, "-I", "-B", os.path.join(TOOLS, "retro.py")] + list(args),
                              cwd=options.get("cwd", self.project), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True)

    def problems(self):
        return "\n".join(retro.lesson_problems(self.project))

    def test_an_unaudited_lesson_fails_every_lesson_command_until_its_evidence_is_recorded(self):
        self.put(lesson(1, evidence=None))
        experiment = os.path.join(self.project, "experiments", FIRST)
        for args, cwd in ((["check"], self.project), (["check"], experiment), (["lessons"], self.project),
                          (["consolidate"], self.project)):
            with self.subTest(args=args, cwd=cwd):
                result = self.cli(*args, cwd=cwd)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn("LESSONS.md: L1 lacks Evidence.", result.stderr)
        self.assertIn("Audit LESSONS.md first", self.cli("lessons").stderr)
        self.assertIn("LESSONS.md: L1 lacks Evidence.", "\n".join(retro.retro_problems(experiment)))
        self.put(lesson(1, evidence="unconfirmed: written before evidence fields; no file records it"))
        result = self.cli("check")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("evidence unconfirmed", self.cli("lessons").stdout)

    def test_evidence_must_be_a_reference_or_an_explicit_unconfirmed_declaration(self):
        for evidence in ("NOTES.md", 'experiments/x/NOTES.md "TODO"', '../outside.md "a real quote here"',
                         '/etc/passwd "root"', "unconfirmed: TODO", "unconfirmed:", "see the notes",
                         'experiments/a//b.md "a real quote"'):
            with self.subTest(evidence=evidence):
                self.put(lesson(1, evidence=evidence))
                self.assertIn("Evidence must read", self.problems())
        self.put(lesson(1))
        self.assertEqual(self.problems(), "")

    def test_references_verify_only_when_the_file_holds_the_quote(self):
        self.assertEqual(lessons.verify(self.project, NOTE), (True, ""))
        self.assertIn("does not hold the quote", lessons.verify(self.project, NOTE.replace("changed", "moved"))[1])
        self.assertIn("is not a file", lessons.verify(self.project, 'experiments/{}/GONE.md "a quote"'.format(FIRST))[1])
        self.assertIn("is not a file", lessons.verify(self.project, 'experiments "a quote"')[1])
        outside = os.path.join(os.path.dirname(self.project), "outside-{}.md".format(os.getpid()))
        write(outside, "a secret quote\n")
        self.addCleanup(os.unlink, outside)
        os.symlink(outside, os.path.join(self.project, "link.md"))
        self.assertFalse(lessons.verify(self.project, 'link.md "a secret quote"')[0])
        worktree = os.path.join(self.project, ".worktrees", SECOND, "experiments", SECOND, "DRAFT.md")
        write(worktree, "Only in the worktree so far.\n")
        self.assertTrue(lessons.verify(self.project, 'experiments/{}/DRAFT.md "Only in the worktree"'.format(SECOND))[0])

    def test_confirmations_count_distinct_experiments_and_sort_the_listing(self):
        second = "experiments/{}/RETRO.md".format(SECOND)
        third = "experiments/{}/RETRO.md".format(THIRD)
        busy = (confirmed("2026-12-06", SECOND, second, "Pinning caught a changed receptor")
                + confirmed("2026-12-07", SECOND, second, "a changed receptor again")
                + confirmed("2026-12-10", THIRD, third, "Hash pinning held")
                + confirmed("2026-12-02", FIRST, NOTE.split(" ")[0], QUOTE)
                + confirmed("2026-12-11", "project", NOTE.split(" ")[0], QUOTE))
        self.put(lesson(1, title="Write seeds") + lesson(2, extra=busy))
        self.assertEqual(self.problems(), "")
        listed = self.cli("lessons").stdout.splitlines()
        self.assertTrue(listed[0].startswith("L2 [active] Pin the receptor"), listed)
        self.assertIn("confirmed by 2 experiments, last 2026-12-10; project evidence 1; evidence verified", listed[0])
        self.assertIn("L1 [active] Write seeds", listed[1])
        self.assertIn("confirmed by 0 experiments; evidence verified", listed[1])
        draft = self.cli("consolidate").stdout
        self.assertIn("same experiment again; not counted again", draft)
        self.assertIn("the lesson's own experiment; not counted", draft)
        self.assertIn("project evidence; counted apart", draft)
        self.assertIn("2 distinct experiments ({}, {})".format(SECOND, THIRD), draft)

    def test_malformed_confirmations_and_fields_are_reported(self):
        for line, expected in ((confirmed("2026-02-30", SECOND, "a.md", "a real quote"), "Confirmed must read"),
                               (confirmed("2026-12-06", "2026-01-01-nowhere", "a.md", "a real quote"), "Confirmed must read"),
                               ("**Confirmed:** 2026-12-06 {}: no reference\n".format(SECOND), "Confirmed must read"),
                               ("**Confirmed by:** {}\n".format(SECOND), "unknown field Confirmed by"),
                               ("**Lesson:** Again.\n", "duplicate field Lesson")):
            with self.subTest(expected=expected):
                self.put(lesson(1, extra=line))
                self.assertIn(expected, self.problems())

    def test_a_retirement_needs_a_reference_and_approval_and_applies_only_when_verified(self):
        retired = "retired: hashing is automatic now, 2026-12-20"
        approval = "**Approval:** 2026-12-20 by user: retire it, record_run hashes inputs.\n"
        good = '**Retirement:** 2026-12-20 {}: experiments/{}/RETRO.md "Hash pinning held"\n'.format(THIRD, THIRD)
        self.put(lesson(1, status=retired))
        self.assertIn("needs Retirement", self.problems())
        self.put(lesson(1, status=retired, extra=good))
        self.assertIn("needs Approval", self.problems())
        self.put(lesson(1, status="retired: no date", extra=good + approval))
        self.assertIn("'retired: <why>, YYYY-MM-DD'", self.problems())
        self.put(lesson(1, extra=good + approval))
        self.assertIn("only for a retired lesson; remove the stale field", self.problems())
        self.put(lesson(1, status=retired, extra=good + approval))
        self.assertEqual(self.problems(), "")
        self.assertEqual(self.cli("lessons").stdout.strip(), "No active lessons.")
        self.assertIn("L1 [retired]", self.cli("lessons", "--all").stdout)
        self.put(lesson(1, status=retired, extra=good.replace("Hash pinning held", "Hash pinning failed") + approval))
        self.assertEqual(self.problems(), "")  # the form is right; the content is checked at its closure
        listed = self.cli("lessons").stdout
        self.assertIn("L1 [active; retirement UNVERIFIED, not applied]", listed)
        draft = self.cli("consolidate").stdout
        self.assertIn("L1: retirement UNVERIFIED, not applied", draft)
        self.assertIn("(not applied: the lesson stays active)", draft)
        self.assertIn("does not verify", "\n".join(lessons.closure_problems(self.project, THIRD)))

    def test_a_merge_may_cite_the_kept_lesson_but_never_its_own_evidence_line(self):
        approval = "**Approval:** 2026-12-20 by user: merge into L1.\n"
        selfish = '**Retirement:** 2026-12-20 project: LESSONS.md "a sentence only this line holds"\n'
        merged = '**Retirement:** 2026-12-20 project: LESSONS.md "Pin the receptor file by hash before docking."\n'
        status = "retired: merged into L1, 2026-12-20"
        self.put(lesson(1) + lesson(2, title="Hash receptors", text="Hash receptors.", status=status, extra=selfish + approval))
        self.assertIn("L2 [active; retirement UNVERIFIED, not applied]", self.cli("lessons").stdout)
        self.put(lesson(1) + lesson(2, title="Hash receptors", text="Hash receptors.", status=status, extra=merged + approval))
        self.assertNotIn("L2", self.cli("lessons").stdout)
        self.assertIn("L2 [retired]", self.cli("lessons", "--all").stdout)

    def test_legacy_retirements_need_a_dated_audit_on_or_after_them(self):
        old = lesson(1, status="retired: superseded by L2, 2026-12-10", evidence="unconfirmed: predates evidence fields",
                     extra="**Retirement:** legacy: retired before evidence fields\n")
        audit = "\n**Evidence audit:** 2026-12-19 by user: audited L1; no evidence invented.\n"
        self.put(old)
        self.assertIn("'legacy' is only for a retirement dated on or before the Evidence audit", self.problems())
        self.put(old, header=audit)
        self.assertEqual(self.problems(), "")
        self.put(old.replace("2026-12-10", "2026-12-21"), header=audit)
        self.assertIn("'legacy' is only for", self.problems())
        self.put(old.replace("before evidence fields\n", "before evidence fields\n**Approval:** 2026-12-19 by user: ok\n"),
                 header=audit)
        self.assertIn("legacy Retirement takes no Approval", self.problems())
        self.put(old, header=audit.replace("by user", "by agent"))
        self.assertIn("Evidence audit must read", self.problems())

    def test_closure_checks_only_the_closing_experiments_references(self):
        stale = confirmed("2026-12-06", SECOND, "experiments/{}/RETRO.md".format(SECOND), "a sentence nobody wrote")
        self.put(lesson(1, extra=stale) + lesson(2, source=THIRD, evidence='experiments/{}/RETRO.md "gone"'.format(THIRD)))
        self.assertEqual(lessons.closure_problems(self.project, FIRST), [])
        problems = "\n".join(lessons.closure_problems(self.project, SECOND))
        self.assertIn("L1: the Confirmed from {} does not verify".format(SECOND), problems)
        self.assertIn("L2: the Evidence from {} does not verify".format(THIRD),
                      "\n".join(lessons.closure_problems(self.project, THIRD)))
        experiment = os.path.join(self.project, "experiments", SECOND)
        self.assertIn("does not verify", "\n".join(retro.retro_problems(experiment)))

    def test_consolidation_is_deterministic_proposal_only_and_hints_duplicates(self):
        body = (lesson(1) + lesson(2, title="Pin the receptor file", text="Pin each receptor file by hash before docking.")
                + lesson(3, title="Record seeds", text="Write every random seed to run.json.",
                         applies="A run draws random numbers.", evidence="unconfirmed: from a discussion, 2026-12-15"))
        self.put(body)
        before = capture.read(self.path)
        first, second = self.cli("consolidate"), self.cli("consolidate")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(first.stdout, second.stdout)
        self.assertEqual(capture.read(self.path), before)
        draft = first.stdout
        self.assertTrue(draft.startswith("# Lesson consolidation draft\n\nProposal only: nothing here is applied."))
        self.assertIn("- L1 ~ L2: word overlap", draft)
        self.assertNotIn("L1 ~ L3", draft)
        self.assertNotIn("L2 ~ L3", draft)
        self.assertIn("- L3: origin evidence unconfirmed: from a discussion, 2026-12-15", draft)
        self.assertIn("- L1: never confirmed by another experiment.", draft)
        self.put(lesson(1, title="Record seeds", text="Write every random seed.", applies="A run draws numbers."))
        self.assertIn("None at word overlap 0.50 or more.", self.cli("consolidate").stdout)

    def test_scripts_use_python_3_6_syntax(self):
        for script in ("lessons.py", "retro.py"):
            ast.parse(capture.read(os.path.join(TOOLS, script)), feature_version=(3, 6))


if __name__ == "__main__":
    unittest.main()
