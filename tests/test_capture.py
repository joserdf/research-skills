"""Shared capture lists, strict parsing, routing and source-scoped closure gates."""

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

NAME = "2026-12-01-toy"
OTHER = "2026-12-02-other"


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def entry(kind="parked", number=1, source=NAME, status="open", extra=""):
    specific = "**Idea:** Try a second input format.\n" if kind == "parked" else (
        "**Lesson:** Pin input files before execution.\n**Applies when:** Inputs can change during a run.\n")
    return ("\n## {letter}{number}: Keep inputs stable\n\n**Date:** 2026-12-19\n"
            "**From:** {source}\n**Origin:** Run pilot, review of changed inputs.\n"
            "**Evidence:** experiments/{source}/NOTES.md#input-change\n{specific}"
            "**Status:** {status}\n{extra}").format(
                letter=capture.KINDS[kind][2], number=number, source=source,
                specific=specific, status=status, extra=extra)


class CaptureTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.project = os.path.realpath(self.temporary.name)
        for name in (NAME, OTHER):
            write(os.path.join(self.project, "experiments", name, "README.md"), "# Toy\n")
            write(os.path.join(self.project, "experiments", name, "STATE.md"), "# State: Toy\n")
            write(os.path.join(self.project, "experiments", name, "PLAN.md"), "# Plan\n\n## Amendments\n")
        self.experiment = os.path.join(self.project, "experiments", NAME)
        capture.initialize(self.project)

    def tearDown(self):
        self.temporary.cleanup()

    def path(self, kind):
        return os.path.join(self.project, capture.KINDS[kind][0])

    def put(self, kind, body):
        write(self.path(kind), "# " + capture.KINDS[kind][1] + "\n" + body)

    def check(self, source=None, lessons=None):
        return "\n".join(capture.problems(self.project, source, lessons or []))

    def cli(self, *args, **options):
        return subprocess.run([sys.executable, "-I", "-B", os.path.join(TOOLS, "retro.py")] + list(args),
                              cwd=options.get("cwd", self.project), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True)

    def test_initialization_is_empty_idempotent_and_preserves_existing_content(self):
        self.assertEqual(self.check(NAME), "")
        self.put("parked", entry())
        before = capture.read(self.path("parked"))
        capture.initialize(self.project)
        self.assertEqual(capture.read(self.path("parked")), before)
        self.assertIn("I1 is open", self.check(NAME))
        self.assertEqual(self.cli("init").returncode, 0)
        self.assertEqual(capture.read(self.path("parked")), before)

    def test_initialization_refuses_links_and_directories_without_overwriting(self):
        for directory in (False, True):
            with self.subTest(directory=directory):
                path = self.path("parked")
                os.unlink(path)
                if directory:
                    os.mkdir(path)
                else:
                    os.symlink(self.path("candidates"), path)
                with self.assertRaises(OSError):
                    capture.initialize(self.project)
                self.assertIn("regular file", self.check())
                if directory:
                    os.rmdir(path)
                else:
                    os.unlink(path)
                capture.initialize(self.project)

    def test_both_lists_are_required_even_when_empty(self):
        for kind in ("parked", "candidates"):
            os.unlink(self.path(kind))
        result = self.cli("check", cwd=self.experiment)
        self.assertEqual(result.returncode, 1)
        self.assertIn("parked-ideas.md is missing", result.stderr)
        self.assertIn("candidate-lessons.md is missing", result.stderr)
        self.assertEqual(self.cli("init", cwd=self.experiment).returncode, 0)
        self.assertEqual(self.check(NAME), "")

    def test_only_open_items_owned_by_this_experiment_block_closing(self):
        for kind in ("parked", "candidates"):
            self.put(kind, entry(kind, 1, "project") + entry(kind, 2, OTHER))
        self.assertEqual(self.check(NAME), "")
        for kind in ("parked", "candidates"):
            self.put(kind, entry(kind, 1, "project") + entry(kind, 2, NAME))
        problems = self.check(NAME)
        self.assertIn("I2 is open from " + NAME, problems)
        self.assertIn("C2 is open from " + NAME, problems)
        self.assertNotIn("I1 is open", problems)
        self.assertEqual(self.check(), "")

    def test_dropping_requires_a_meaningful_reason_and_keeps_provenance(self):
        for kind in ("parked", "candidates"):
            for reason in ("", "TODO", "<reason>", "None."):
                self.put(kind, entry(kind, status="dropped", extra="**Reason:** " + reason + "\n"))
                self.assertIn("Reason needs a meaningful value", self.check(NAME))
            self.put(kind, entry(kind, status="dropped", extra="**Reason:** Confounded by changing inputs.\n"))
        self.assertEqual(self.check(NAME), "")

    def test_routing_requires_an_existing_destination_and_amendment_approval(self):
        for route, target in (("roadmap", "roadmap/inputs.md"), ("brainstorm", "brainstorms/inputs.md"),
                              ("experiment", "experiments/" + OTHER + "/PLAN.md"),
                              ("amendment", "experiments/" + NAME + "/PLAN.md#amendments"),
                              ("roadmap", "https://example.org/issues/7")):
            with self.subTest(route=route, target=target):
                if target.startswith(("roadmap/", "brainstorms/")):
                    write(os.path.join(self.project, target), "# Inputs\n")
                extra = "**Route:** {}\n**Target:** {}\n".format(route, target)
                self.put("parked", entry(status="routed", extra=extra))
                if route == "amendment":
                    self.assertIn("Approval", self.check(NAME))
                    extra += "**Approval:** 2026-12-19 by user: Accept the dated input amendment.\n"
                    self.put("parked", entry(status="routed", extra=extra))
                self.assertEqual(self.check(NAME), "")
        for target in ("roadmap/missing.md", "../outside", "file:///etc/passwd", "https://", "experiments/" + NAME):
            self.put("parked", entry(status="routed", extra="**Route:** roadmap\n**Target:** " + target + "\n"))
            self.assertIn("existing route destination", self.check(NAME))
        self.put("parked", entry(status="routed", extra="**Route:** amendment\n**Target:** experiments/" + OTHER + "/PLAN.md#amendments\n"))
        self.assertIn("existing route destination", self.check(NAME))

    def test_candidate_promotion_requires_existing_same_source_lesson_and_user_approval(self):
        extra = "**Target:** L1\n**Approval:** 2026-12-19 by user: Keep this lesson for later plans.\n"
        self.put("candidates", entry("candidates", status="promoted", extra=extra))
        self.assertIn("one lesson with the same From", self.check(NAME))
        lessons = [("L1", "Pin inputs", {"From": OTHER, "Status": "active"})]
        self.assertIn("one lesson with the same From", self.check(NAME, lessons))
        lessons[0][2]["From"] = NAME
        self.assertEqual(self.check(NAME, lessons), "")
        # Later retirement must not invalidate a historical promotion.
        lessons[0][2]["Status"] = "retired: replaced by a stronger rule"
        self.assertEqual(self.check(NAME, lessons), "")
        for approval in ("2026-12-19 by agent: keep", "2026-02-30 by user: keep", "2026-12-19 by user: TODO"):
            self.put("candidates", entry("candidates", status="promoted", extra=extra.replace(
                "2026-12-19 by user: Keep this lesson for later plans.", approval)))
            self.assertIn("Approval must read", self.check(NAME, lessons))

    def test_malformed_entries_never_disappear_silently(self):
        valid = entry()
        cases = [("# Wrong\n" + valid, "first line"),
                 ("# Parked ideas\n## I0: Wrong\n", "expected '## I<n>"),
                 ("# Parked ideas\n## O1: Wrong\n", "expected '## I<n>"),
                 ("# Parked ideas\n" + valid + valid, "unique and numbered"),
                 ("# Parked ideas\n" + valid.replace("I1:", "I3:"), "unique and numbered"),
                 ("# Parked ideas\n" + valid + "**From:** project\n", "duplicate field From"),
                 ("# Parked ideas\n" + valid + "**Oops:** ignored\n", "unknown field"),
                 ("# Parked ideas\n" + valid + "unparsed idea\n", "unexpected text"),
                 ("# Parked ideas\n" + valid.replace("2026-12-19", "2026-02-30"), "valid YYYY-MM-DD"),
                 ("# Parked ideas\n" + valid.replace(NAME, "../outside"), "existing experiment"),
                 ("# Parked ideas\n" + valid.replace("**Status:** open", "**Status:** done"), "Status must be"),
                 ("# Parked ideas\n" + valid.replace("**Evidence:**", "**Evidence:**\n"), "Evidence needs"),
                 ("# Parked ideas\n<!-- unfinished", "unbalanced comments")]
        for text, expected in cases:
            with self.subTest(expected=expected):
                write(self.path("parked"), text)
                self.assertIn(expected, self.check(NAME))
                result = self.cli("parked")
                self.assertEqual(result.returncode, 1, result.stderr)

    def test_unused_resolution_fields_are_rejected(self):
        self.put("parked", entry(extra="**Target:** roadmap/a.md\n"))
        self.assertIn("stale field", self.check())
        self.put("candidates", entry("candidates", status="routed"))
        self.assertIn("Status must be open, promoted, dropped", self.check())

    def test_cli_lists_open_entries_and_all_includes_resolved_entries(self):
        for kind in ("parked", "candidates"):
            self.put(kind, entry(kind) + entry(kind, 2, "project", "dropped", "**Reason:** Not relevant to this project.\n"))
            result = self.cli(kind)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("[open] Keep inputs stable", result.stdout)
            self.assertIn("origin Run pilot", result.stdout)
            self.assertNotIn("[dropped]", result.stdout)
            self.assertIn("[dropped]", self.cli(kind, "--all", cwd=self.experiment).stdout)
        self.assertEqual(self.cli("check").returncode, 0)
        self.assertEqual(self.cli("unknown").returncode, 2)

    def test_project_sourced_lesson_is_valid_after_approved_promotion(self):
        write(os.path.join(self.project, "LESSONS.md"), "# Lessons\n\n## L1: Pin inputs\n\n"
              "**Date:** 2026-12-19\n**From:** project\n**Lesson:** Pin inputs.\n"
              "**Applies when:** Inputs change.\n**Evidence:** unconfirmed: promoted from C1.\n**Status:** active\n")
        self.put("candidates", entry("candidates", source="project", status="promoted", extra=(
            "**Target:** L1\n**Approval:** 2026-12-19 by user: Keep for future plans.\n")))
        result = self.cli("check")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_scripts_use_python_3_6_syntax(self):
        for script in ("capture.py", "retro.py", "new_experiment.py", "setup_project.py"):
            ast.parse(capture.read(os.path.join(TOOLS, script)), feature_version=(3, 6))


if __name__ == "__main__":
    unittest.main()
