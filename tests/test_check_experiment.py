"""Tests for skills/harness/check_experiment.py. Standard library only, so they also run on Python 3.6."""

import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from direction_fixture import checkpoint

TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "harness")
SCRIPT = os.path.join(TOOLS, "check_experiment.py")
# The RNG index is a verified cache: share the user's, so a temporary HOME does not rebuild it (~20 s).
CACHE = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as handle:
        handle.write(text)


def template(name):
    with open(os.path.join(TOOLS, "experiment-template", name)) as handle:
        return handle.read()


RETRO = (
    "# Retro: A toy\n\n**Date:** 2026-01-09\n\n## Outcome\n\nIt answered.\n\n## What worked\n\nThe pilot.\n\n"
    "## What went wrong\n\nNothing.\n\n## Surprises\n\nNone.\n\n## Lessons\n\nNone.\n\n## Proposals\n\nNone.\n"
)


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def filled(name):
    """A template with a title and some text under every heading."""
    text = re.sub(r"(?m)^(## .+)$", r"\1\n\nSome text.", template(name).replace("TITLE", "A toy"))
    return text.replace("## Validators\n\nSome text.", "## Validators\n\nNone: a toy experiment.").replace(
        "## Measurements\n\nSome text.", "## Measurements\n\n- score: a toy score (evaluation: simulation)").replace(
        "## Citations\n\nSome text.", "## Citations\n\nNone.").replace(
        "## Waves\n\nSome text.", "## Waves\n\n### W1: toy\n- toy: dropped\n**Accepted:** 2026-12-15 by user: fine.")


def audit_without_tests(experiment):
    """A reviewed test audit of a project without tests, as reporting needs."""
    record = os.path.join(experiment, "reviews", "test-audits", "audit.json")
    root = os.path.dirname(os.path.dirname(experiment))
    script = os.path.join(TOOLS, "testaudit.py")
    subprocess.run([sys.executable, script, "collect", "--root", root, "--tests", "tests", "--none",
                    "a toy without code", "--out", record], check=True, stdout=subprocess.PIPE)
    review = record + ".review"
    write(review, json.dumps({"reviewer": "fresh agent", "summary": "No tests to audit.", "findings": [],
                              "criteria": {name: "no tests" for name in
                                           ("duplicate-case", "wording-pin", "same-path", "slow-setup")}}))
    subprocess.run([sys.executable, script, "complete", record, "--review", review], check=True, stdout=subprocess.PIPE)
    os.remove(review)


class CheckExperimentTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        root = os.path.join(os.path.realpath(self.temporary.name), "my_project")
        self.home = os.path.join(os.path.realpath(self.temporary.name), "home")  # the user's own settings stay out
        os.makedirs(self.home)
        self.experiment = os.path.join(root, "experiments", "2026-01-01-toy")
        self.plan = os.path.join(self.experiment, "PLAN.md")
        self.readme = os.path.join(self.experiment, "README.md")
        self.state = os.path.join(self.experiment, "STATE.md")
        write(self.plan, filled("PLAN.md"))
        write(self.readme, filled("README.md"))
        write(self.state, filled("STATE.md"))
        for filename in ("parked-ideas.md", "candidate-lessons.md"):
            with open(os.path.join(TOOLS, "retro-template", filename)) as handle:
                write(os.path.join(root, ".agents", filename), handle.read())

    def tearDown(self):
        self.temporary.cleanup()

    def check(self, *arguments, **options):
        return subprocess.run(
            [sys.executable, SCRIPT] + list(arguments),
            cwd=options.get("cwd", self.experiment),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,
            env=dict(os.environ, HOME=self.home, XDG_CACHE_HOME=CACHE),
        )

    def change(self, path, old, new):
        with open(path) as handle:
            text = handle.read()
        self.assertIn(old, text)
        write(path, text.replace(old, new))

    def assert_passes(self, *arguments):
        result = self.check(*arguments)
        self.assertEqual((result.returncode, result.stderr), (0, ""))

    def assert_problem(self, message, *arguments):
        result = self.check(*arguments)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(message, result.stderr)
        return result

    def test_citations_have_their_form_and_resolve_before_execution(self):
        self.change(self.plan, "## Citations\n\nNone.", "## Citations\n\n- dataset PDBbind v2020: 2017-wang-pdbbind\n"
                    "- metric RMSD: none: a plain distance (approved by the user 2026-12-22)")
        self.assert_passes("--plan")  # entries resolve from the phase executing on
        for bad, message in (
                ("- dataset PDBbind v2020: 2017-wang-pdbbind\n- dataset pdbbind V2020: other",
                 "dataset 'pdbbind V2020' is listed twice"),
                ("- dataset PDBbind v2020: none: everyone knows it", "gives no citation"),
                ("- figure PDBbind: 2017-wang-pdbbind", "with a type of: baseline, dataset, metric, software"),
                ("PDBbind", "must read '- <type> <name>: <note key>'")):
            text = read(self.plan)
            write(self.plan, re.sub(r"(?s)## Citations\n\n.*?\n\n## Out of scope",
                                    "## Citations\n\n" + bad + "\n\n## Out of scope", text))
            self.assert_problem(message, "--plan")
            write(self.plan, text)
        self.change(self.state, "`planning`", "`executing`")
        self.assert_problem("PLAN.md: Citations: dataset 'PDBbind v2020': there is no note "
                            "literature/notes/2017-wang-pdbbind.md", "--plan")
        root = os.path.dirname(os.path.dirname(self.experiment))
        subprocess.run(["git", "init", "-q", root], check=True)
        note = os.path.join(root, "literature", "notes", "2017-wang-pdbbind.md")
        write(note, "# PDBbind\n")
        self.assert_problem("has no ```bibtex block under Reference", "--plan")
        write(note, "# PDBbind\n\n## Reference\n\n```bibtex\n@article{2017-wang-pdbbind,\n  doi = {10.1/x}\n}\n```\n")
        self.assertNotIn("Citations", self.check("--plan").stderr)

    def test_an_experiment_in_the_agreed_form_passes(self):
        self.assert_passes()
        self.assert_passes("--plan")

    def test_the_templates_as_they_are_copied_do_not_pass(self):
        write(self.plan, template("PLAN.md"))
        write(self.readme, template("README.md"))
        result = self.assert_problem("PLAN.md: the first line must read '# Plan: <title>'.")
        for message in (
            "PLAN.md: the section 'Question' is empty.",
            "PLAN.md: the section 'Out of scope' is empty.",
            "README.md: the first line must read '# <title>'.",
            "README.md: the section 'Question' is empty.",
        ):
            self.assertIn(message, result.stderr)
        self.assertNotIn("'Amendments' is empty", result.stderr)
        self.assertNotIn("'Result' is empty", result.stderr)

    def test_each_kind_of_problem_in_the_plan_is_reported(self):
        cases = [
            ("a renamed heading", "## Expected result", "## Hypothesis", "the headings must be exactly these"),
            ("a missing heading", "## Inputs\n\nSome text.\n", "", "Found: Question; Background; Expected result; Method"),
            ("an added heading", "## Method", "## Decision criteria\n\nText.\n\n## Method", "Found: Question"),
            ("a heading out of order", "## Question\n\nSome text.", "## Question\n\nSome text.\n\n## Amendments\n\nNone.", "exactly these"),
            ("an empty section", "## Method\n\nSome text.", "## Method\n", "PLAN.md: the section 'Method' is empty."),
            ("another title line", "# Plan: A toy", "# Plan for a toy", "PLAN.md: the first line must read '# Plan: <title>'."),
        ]
        for name, old, new, message in cases:
            with self.subTest(name):
                write(self.plan, filled("PLAN.md"))
                self.change(self.plan, old, new)
                self.assert_problem(message)
                self.assert_problem(message, "--plan")

    def test_a_dated_amendment_under_a_smaller_heading_passes(self):
        text = read(self.plan)
        at = text.rindex("None.")  # the Amendments section, the last one
        write(self.plan, text[:at] + "### 2026-01-02\n\nThe full run uses 400 repetitions, because 200 were too few." +
              text[at + len("None."):])
        self.assert_passes()

    def test_each_kind_of_problem_in_the_readme_is_reported(self):
        cases = [
            ("a status that is not one of the four", "`planned`", "`done`", "README.md: the status line must read"),
            ("no status line", "**Status:** `planned`\n", "", "README.md: the status line must read"),
            ("a renamed heading", "## Result", "## Findings", "README.md: the headings must be exactly these"),
            ("an empty section", "## Question\n\nSome text.", "## Question\n", "README.md: the section 'Question' is empty."),
            ("a table that is out of date", "|---|---|---|---|---|\n", "", "README.md: the table of runs is out of date."),
            ("no marker lines", "<!-- runs:end -->\n", "", "README.md: README.md needs one line"),
        ]
        for name, old, new, message in cases:
            with self.subTest(name):
                write(self.readme, filled("README.md"))
                self.change(self.readme, old, new)
                self.assert_problem(message)
                self.assert_passes("--plan")

    def test_the_readme_must_hold_the_question_of_the_plan_word_for_word(self):
        self.change(self.plan, "## Question\n\nSome text.", "## Question\n\nDoes the error shrink\nwith the sample size?")
        self.assert_problem("README.md: the Question section must hold the question of PLAN.md word for word.")
        question = "## Question\n\nDoes the error shrink with the\nsample size? `PLAN.md` has the design."
        self.change(self.readme, "## Question\n\nSome text.", question)
        self.assert_passes()
        self.change(self.readme, "Does the error shrink", "Does the error grow")
        self.assert_problem("README.md: the Question section must hold the question of PLAN.md word for word.")

    def test_other_markdown_files_at_the_top_level_are_reported(self):
        write(os.path.join(self.experiment, "NOTES.md"), "# Notes\n")
        write(os.path.join(self.experiment, "report", "review.md"), "Fine.\n")
        self.assert_passes()
        write(os.path.join(self.experiment, "SUMMARY.md"), "# Summary\n")
        self.assert_problem("The top level of the experiment has other Markdown files than")

    def test_a_figure_without_its_three_files_is_reported(self):
        for extension in ("py", "pdf", "csv"):
            write(os.path.join(self.experiment, "figures", "curve." + extension), "x\n")
        self.assert_passes()
        write(os.path.join(self.experiment, "figures", "other.pdf"), "x\n")
        self.assert_problem("figures/: the figure 'other' lacks other.py and other.csv.")

    def test_questionnaires_and_their_pending_entries_are_checked(self):
        with open(os.path.join(TOOLS, "questionnaire-template", "QUESTIONNAIRE.md")) as handle:
            text = handle.read()
        write(os.path.join(self.experiment, "questionnaires", "2026-01-02-plate.md"), text)
        self.assert_problem("questionnaires/2026-01-02-plate.md: the first line must read")
        os.remove(os.path.join(self.experiment, "questionnaires", "2026-01-02-plate.md"))
        self.change(self.state, "## History", "- 2026-01-02 questionnaire 2026-01-02-plate: the plate.\n\n## History")
        self.assert_problem("STATE.md: Pending decisions names questionnaire 2026-01-02-plate, which is not in")

    def test_a_missing_file_is_reported(self):
        os.remove(self.plan)
        self.assert_problem("PLAN.md is missing.")
        os.remove(self.readme)
        self.assert_problem("README.md is missing.")

    def test_a_missing_state_is_reported_but_not_by_the_plan_check(self):
        os.remove(self.state)
        self.assert_problem("STATE.md is missing.")
        self.assert_passes("--plan")

    def test_the_state_template_as_it_is_copied_does_not_pass(self):
        write(self.state, template("STATE.md"))
        result = self.assert_problem("STATE.md: the first line must read '# State: <title>'.")
        self.assertIn("STATE.md: the section 'History' is empty.", result.stderr)
        self.assertNotIn("'Blockers' is empty", result.stderr)

    def test_the_state_needs_a_known_phase(self):
        self.change(self.state, "`planning`", "`thinking`")
        self.assert_problem("STATE.md: the phase line must read **Phase:** `<word>`")

    def test_the_phase_must_fit_the_status(self):
        allowed = {
            "planned": ["planning"],
            "active": ["executing", "verifying", "reporting"],
            "finished": ["closed"],
            "abandoned": ["closed"],
        }
        phases = ["planning", "executing", "verifying", "reporting", "closed"]
        self.write_review()
        checkpoint(self.experiment)
        audit_without_tests(self.experiment)
        write(os.path.join(self.experiment, "RETRO.md"), RETRO)
        for status, fitting in allowed.items():
            for phase in phases:
                with self.subTest(status=status, phase=phase):
                    write(self.readme, filled("README.md").replace("`planned`", "`{}`".format(status)))
                    write(self.state, filled("STATE.md").replace("`planning`", "`{}`".format(phase)))
                    if phase in fitting:
                        self.assert_passes()
                    else:
                        self.assert_problem("STATE.md: the phase `{}` does not fit the status `{}`".format(phase, status))

    def write_review(self, kind="plan", decision="rejected: the baseline is the one the field uses"):
        write(
            os.path.join(self.experiment, "reviews", "2026-01-02-{}.md".format(kind)),
            "# Review: {}\n\n**Date:** 2026-01-02\n**Roles:** methods, statistician\n\n## Findings\n\n"
            "### 1. Weak baseline\n- **Severity:** major\n- **Role:** methods\n- **Where:** PLAN.md, Method\n"
            "- **Finding:** The baseline is too weak.\n- **Decision:** {}\n\n"
            "## Summary\n\nOne point, rejected.\n".format(kind, decision),
        )

    def start_executing(self):
        self.change(self.readme, "`planned`", "`active`")
        self.change(self.state, "`planning`", "`executing`")

    def test_executing_needs_a_review_of_the_plan(self):
        self.start_executing()
        self.assert_problem("STATE.md: the phase is `executing`, but reviews/ holds no complete review of the plan.")
        self.write_review()
        self.assert_passes()

    def test_reporting_needs_current_direction_but_verifying_can_await_it(self):
        self.start_executing()
        self.write_review()
        self.change(self.state, "`executing`", "`verifying`")
        self.assert_passes()
        self.change(self.state, "`verifying`", "`reporting`")
        self.assert_problem("fresh direction checkpoint")
        checkpoint(self.experiment)
        self.assert_problem("A current test audit is required before reporting")
        audit_without_tests(self.experiment)
        self.assert_passes()
        write(self.plan, filled("PLAN.md") + "\nChanged evidence.\n")
        self.assert_problem("Direction evidence changed")

    def test_planning_needs_no_review(self):
        self.assert_passes()

    def test_a_report_review_is_not_a_plan_review(self):
        self.start_executing()
        self.write_review(kind="report")
        self.assert_problem("holds no complete review of the plan")

    def test_a_finding_without_a_decision_is_a_problem(self):
        self.write_review(decision="")
        self.assert_problem("reviews/2026-01-02-plan.md: finding 1 lacks Decision.")
        self.start_executing()
        self.assert_problem("holds no complete review of the plan")

    def test_a_decision_needs_its_reason(self):
        self.write_review(decision="rejected")
        self.assert_problem("the decision must read '<accepted|rejected|deferred>: <text>'")

    def test_the_plan_of_an_abandoned_experiment_is_not_checked(self):
        write(self.plan, template("PLAN.md"))
        self.change(self.readme, "`planned`", "`abandoned`")
        self.change(self.state, "`planning`", "`closed`")
        self.assert_problem("RETRO.md is missing. Write the retro with the retro skill")
        write(os.path.join(self.experiment, "RETRO.md"), RETRO)
        self.assert_passes()
        self.assert_problem("PLAN.md: the section 'Question' is empty.", "--plan")

    def test_closed_finished_and_abandoned_require_capture_files_and_resolved_own_items(self):
        root = os.path.dirname(os.path.dirname(self.experiment))
        parked = os.path.join(root, ".agents", "parked-ideas.md")
        candidate = os.path.join(root, ".agents", "candidate-lessons.md")
        checkpoint(self.experiment)
        for status in ("finished", "abandoned"):
            with self.subTest(status=status):
                write(self.readme, filled("README.md").replace("`planned`", "`{}`".format(status)))
                write(self.state, filled("STATE.md").replace("`planning`", "`closed`"))
                self.write_review()
                write(os.path.join(self.experiment, "RETRO.md"), RETRO)
                for path, title in ((parked, "Parked ideas"), (candidate, "Candidate lessons")):
                    write(path, "# " + title + "\n")
                    os.unlink(path)
                    self.assert_problem(os.path.basename(path) + " is missing")
                    write(path, "# " + title + "\n")
                text = ("# Parked ideas\n\n## I1: Add a format\n**Date:** 2026-12-19\n"
                        "**From:** 2026-01-01-toy\n**Origin:** Pilot notes\n**Evidence:** NOTES.md, pilot\n"
                        "**Idea:** Add a new input format.\n**Status:** open\n")
                write(parked, text)
                self.assert_problem("I1 is open from 2026-01-01-toy")
                write(parked, text.replace("**From:** 2026-01-01-toy", "**From:** project"))
                self.assert_passes()
                write(parked, text.replace("**Status:** open", "**Status:** dropped\n**Reason:** Out of scope for this project."))
                self.assert_passes()

    def test_it_refuses_outside_an_experiment_folder(self):
        result = self.check(cwd=os.path.dirname(self.experiment))
        self.assertEqual(result.returncode, 2)
        self.assertIn("inside an experiment folder", result.stderr)

    def test_run_output_and_input_hashes_and_unrecorded_files_are_checked(self):
        project = os.path.dirname(os.path.dirname(self.experiment))
        data_file = os.path.join(project, "data", "points.txt")
        write(data_file, "1 2 3\n")
        run_id = "2026-01-01T000000Z-full"
        run_dir = os.path.join(self.experiment, "runs", run_id)
        summary = os.path.join(run_dir, "summary.json")
        write(summary, '{"loss": 0.1}\n')
        record = {
            "id": run_id,
            "purpose": "Check hashes.",
            "status": "completed",
            "elapsed_seconds": 1.0,
            "code": {"commit": "a" * 40, "dirty": False},
            "inputs": {
                "points": {"path": "data/points.txt", "bytes": 6, "sha256": hashlib.sha256(b"1 2 3\n").hexdigest()},
            },
            "outputs": {
                "summary.json": {"bytes": 14, "sha256": hashlib.sha256(b'{"loss": 0.1}\n').hexdigest()},
                "outputs/remote_only.csv": {"bytes": 8, "sha256": "0" * 64},
            },
        }
        write(os.path.join(run_dir, "run.json"), json.dumps(record))
        # Dead runs keep empty outputs in run.json even when partial files were left behind.
        dead_dir = os.path.join(self.experiment, "runs", "2026-01-01T000001Z-dead")
        write(os.path.join(dead_dir, "partial.txt"), "leftover\n")
        write(os.path.join(dead_dir, "run.json"), json.dumps({
            "id": "2026-01-01T000001Z-dead", "purpose": "Killed.", "status": "dead",
            "elapsed_seconds": None, "code": {"commit": "a" * 40, "dirty": False}, "outputs": {},
        }))
        self.assertEqual(
            subprocess.run([sys.executable, os.path.join(TOOLS, "list_runs.py")], cwd=self.experiment).returncode, 0
        )
        # Missing remote outputs/ folder and dead-run leftovers are allowed.
        self.assert_passes()

        # Tampering with a recorded output is caught.
        write(summary, '{"loss": 0.01}\n')
        self.assert_problem("runs/{}: 'summary.json' does not match the hash recorded in run.json.".format(run_id))
        write(summary, '{"loss": 0.1}\n')

        # Adding an unrecorded file to a run folder is caught.
        extra = os.path.join(run_dir, "fabricated.csv")
        write(extra, "x\n1\n")
        self.assert_problem("runs/{}: 'fabricated.csv' is not recorded in run.json.".format(run_id))
        os.remove(extra)

        # Removing a recorded local output is caught.
        os.remove(summary)
        self.assert_problem("runs/{}: recorded output 'summary.json' is missing.".format(run_id))
        write(summary, '{"loss": 0.1}\n')

        # Mutating a recorded local input is caught.
        write(data_file, "9 9 9\n")
        self.assert_problem("runs/{}: input 'points' (data/points.txt) does not match the hash".format(run_id))

    def test_figure_csv_rng_match_warns_without_failing(self):
        rng = random.Random(7654321)
        values = [rng.random() for _ in range(20)]
        write(os.path.join(self.experiment, "figures", "curve.py"), "SEED = 7654321\n")
        write(os.path.join(self.experiment, "figures", "curve.pdf"), "%PDF-1.4\n")
        write(
            os.path.join(self.experiment, "figures", "curve.csv"),
            "i,y\n" + "".join("{},{}\n".format(i, v) for i, v in enumerate(values)),
        )
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("warning: RNG match in figures/curve.csv", result.stderr)
        self.assertIn("seed 7654321", result.stderr)

    def test_it_leaves_no_bytecode_in_the_harness(self):
        # The harness is committed in a project; a __pycache__ there would make record_run refuse.
        harness = os.path.join(self.temporary.name, "harness")
        shutil.copytree(TOOLS, harness, ignore=shutil.ignore_patterns("__pycache__"))
        subprocess.run([sys.executable, os.path.join(harness, "check_experiment.py")], cwd=self.experiment,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=dict(os.environ, HOME=self.home))
        self.assertFalse(os.path.exists(os.path.join(harness, "__pycache__")))


if __name__ == "__main__":
    unittest.main()
