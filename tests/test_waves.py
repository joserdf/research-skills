"""Tests for skills/harness/waves.py and the evaluation types of check_experiment.py. Standard library only."""

import ast
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, "..", "skills", "harness")
sys.dont_write_bytecode = True
sys.path.insert(0, TOOLS)
import check_experiment  # noqa: E402
import waves  # noqa: E402

REVIEW = "# Review: {}\n\n**Date:** 2026-12-15\n**Roles:** methods\n\n## Findings\n\nNone.\n\n## Summary\n\nThe outputs answer the plan.\n"


def state(blocks, phase="executing"):
    return "# State: Toy\n\n**Phase:** `{}`\n\n## Next step\n\nGo.\n\n## Waves\n\n{}\n\n## Blockers\n\nNone.\n".format(
        phase, blocks)


def write(path, text):
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


class WavesTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.here = os.getcwd()
        os.chdir(self.temporary.name)

    def tearDown(self):
        os.chdir(self.here)
        self.temporary.cleanup()

    def problems(self, blocks, phase="executing"):
        return waves.problems(state(blocks, phase), phase, check_experiment.complete_review)

    def run_folder(self, label, status, stamp="2026-12-15T100000Z"):
        write(os.path.join("runs", stamp + "-" + label, "run.json"), json.dumps({"status": status}))

    def test_the_form_is_checked(self):
        found = self.problems("### W2: late\n- a: finished\n**Accepted:** yesterday\n### Wave 3\nSome prose.")
        self.assertTrue(any("W2 should be W1" in problem for problem in found))
        self.assertTrue(any("'- a: finished'" in problem for problem in found))
        self.assertTrue(any("the acceptance must read" in problem for problem in found))
        self.assertTrue(any("'### Wave 3'" in problem for problem in found))
        self.assertEqual(self.problems("None yet."), [])

    def test_done_is_read_from_run_json(self):
        blocks = "### W1: pilot\n- pilot: done\n- spare: waiting"
        self.assertIn("no completed run labelled pilot", self.problems(blocks)[0])
        self.run_folder("pilot", "failed")
        self.assertEqual(len(self.problems(blocks)), 1)
        self.run_folder("pilot", "completed", stamp="2026-12-15T110000Z")
        self.run_folder("pilot", "failed", stamp="2026-12-15T120000Z")
        self.assertEqual(self.problems(blocks), [])
        self.assertIn("lists no run", self.problems("### W1: empty")[0])

    def test_acceptance_needs_finished_runs_and_a_complete_review(self):
        self.run_folder("pilot", "completed")
        blocks = "### W1: pilot\n- pilot: done\n- other: running\n**Accepted:** 2026-12-15 by user: looks right."
        self.assertIn("other is not done or dropped", self.problems(blocks)[0])
        review = "### W1: pilot\n- pilot: done\n**Accepted:** 2026-12-15 by review: reviews/w1.md"
        self.assertIn("is not a file in reviews/", self.problems(review)[0])
        write("reviews/w1.md", REVIEW.format("plan"))
        self.assertIn("not a complete review of kind wave-w1", self.problems(review)[0])
        write("reviews/w1.md", REVIEW.format("wave-w1"))
        self.assertEqual(self.problems(review), [])

    def test_reporting_needs_every_wave_accepted(self):
        self.assertIn("lists no wave", self.problems("Some prose.", "reporting")[0])
        blocks = "### W1: a\n- a: dropped\n**Accepted:** 2026-12-15 by user: fine.\n\n### W2: b\n- b: dropped"
        found = self.problems(blocks, "reporting")
        self.assertEqual(len(found), 1)
        self.assertIn("W2 is not accepted", found[0])
        self.assertEqual(self.problems(blocks, "verifying"), [])

    def test_show_prints_what_state_and_run_json_say(self):
        self.run_folder("pilot", "completed")
        write("STATE.md", state("### W1: pilot\n- pilot: done\n- next: waiting"))
        shown = subprocess.run([sys.executable, "-B", os.path.join(TOOLS, "waves.py"), "show"],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(shown.returncode, 0, shown.stderr)
        self.assertIn("W1: not accepted", shown.stdout)
        self.assertIn("pilot: STATE.md says done; run.json says completed", shown.stdout)
        self.assertIn("next: STATE.md says waiting; run.json says no run", shown.stdout)

    def test_each_measurement_declares_its_evaluation_type(self):
        def plan(measurements):
            return "# Plan: Toy\n\n## Measurements\n\n{}\n\n## Out of scope\n\nNone.\n".format(measurements)
        self.assertEqual(check_experiment.measurement_problems(plan(
            "- rmsd: pose RMSD to the crystal pose (evaluation: ground-truth)\n"
            "- score: the docking score of the best pose,\n  in kcal/mol (evaluation: proxy)")), [])
        found = check_experiment.measurement_problems(plan("- a: one\n- b: two (evaluation: magic)\nProse."))
        self.assertEqual(len(found), 2)
        self.assertIn("ground-truth, proxy, self-supervised, simulation, human, formal", found[0])
        self.assertIn("must list each measurement", check_experiment.measurement_problems(plan("Just prose."))[0])
        formal = "- bound: n < n + 1 for every n (evaluation: formal)"
        found = check_experiment.measurement_problems(plan(formal))
        self.assertEqual(len(found), 1)
        self.assertIn("'- bound: n < n + 1 for every n (evaluation: formal)' is formal, but Validators declares no "
                      "lean validator", found[0])
        validators = "\n\n## Validators\n\n- V1 (lean) sha256:{}: the bound holds".format("0" * 64)
        self.assertEqual(check_experiment.measurement_problems(plan(formal + validators)), [])
        script = validators.replace("(lean)", "(script)")
        self.assertEqual(len(check_experiment.measurement_problems(plan(formal + script))), 1)

    def test_the_script_uses_only_syntax_that_python_3_6_has(self):
        with open(os.path.join(TOOLS, "waves.py"), encoding="utf-8") as handle:
            ast.parse(handle.read(), feature_version=(3, 6))


if __name__ == "__main__":
    unittest.main()
