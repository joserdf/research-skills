"""Tests for skills/harness/stop_gate.py and the stall warning of check_experiment.py. Standard library only."""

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
import stop_gate  # noqa: E402


def write(path, text):
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def state(blocks, phase="executing", blockers="None.", pending="None."):
    return ("# State: Toy\n\n**Phase:** `{}`\n\n## Next step\n\nGo.\n\n## Waves\n\n{}\n\n## Blockers\n\n{}\n\n"
            "## Pending decisions\n\n{}\n\n## History\n\nNone.\n").format(phase, blocks, blockers, pending)


class StopGateTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.project = os.path.realpath(self.temporary.name)
        self.toy = os.path.join(self.project, "experiments", "toy")

    def tearDown(self):
        self.temporary.cleanup()

    def experiment(self, blocks, status="active", phase="executing"):
        write(os.path.join(self.toy, "README.md"), "# Toy\n\n**Status:** `{}`\n".format(status))
        write(os.path.join(self.toy, "STATE.md"), state(blocks, phase))

    def stop(self, event=None, cwd=None, **environment):
        event = {"cwd": cwd or self.toy, "stop_hook_active": False} if event is None else event
        env = dict(os.environ)
        env.pop("RESEARCH_STOP_GATE", None)
        env.update(environment)
        result = subprocess.run([sys.executable, "-B", os.path.join(TOOLS, "stop_gate.py")],
                                input=event if isinstance(event, str) else json.dumps(event),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout) if result.stdout.strip() else None

    def test_an_open_wave_blocks_the_stop_once(self):
        self.experiment("### W1: pilot\n- a: done\n- b: running\n\n### W2: full\n- c: waiting")
        said = self.stop()
        self.assertEqual(said["decision"], "block")
        self.assertIn("experiments/toy: W1: runs not finished: b", said["reason"])
        self.assertIn("experiments/toy: W2: runs not finished: c", said["reason"])
        self.assertIsNone(self.stop({"cwd": self.toy, "stop_hook_active": True}))
        self.assertIsNone(self.stop(RESEARCH_STOP_GATE="off"))

    def test_a_finished_wave_waits_for_its_acceptance(self):
        self.experiment("### W1: pilot\n- a: done\n- b: dropped")
        self.assertIn("W1: every run finished, not accepted yet", self.stop(cwd=self.project)["reason"])
        self.experiment("### W1: pilot\n- a: done\n**Accepted:** 2026-12-15 by user: fine.")
        self.assertIsNone(self.stop())

    def test_only_an_active_experiment_that_runs_counts(self):
        self.experiment("### W1: pilot\n- a: waiting", status="planned", phase="planning")
        self.assertIsNone(self.stop())
        self.experiment("### W1: pilot\n- a: waiting", phase="reporting")
        self.assertIsNone(self.stop())
        self.assertIsNone(self.stop(cwd=os.path.dirname(self.project)))

    def test_what_it_cannot_read_lets_the_stop_through(self):
        self.experiment("### W1: pilot\n- a: waiting")
        self.assertIsNone(self.stop("not json"))
        self.assertIsNone(self.stop([1, 2]))

    def test_install_adds_the_hook_once_and_keeps_the_rest(self):
        settings = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "other"}]}]}, "model": "x"}
        settings, present = stop_gate.installed(settings)
        self.assertFalse(present)
        self.assertEqual(stop_gate.installed(settings)[1], True)
        self.assertEqual(len(settings["hooks"]["Stop"]), 2)
        self.assertEqual(settings["model"], "x")

    def test_a_long_blocker_asks_the_user(self):
        blocker = "The node runs out of memory.\nAttempts: {} (more memory; smaller batch)"
        self.assertEqual(check_experiment.stall_warnings(state("", blockers=blocker.format(3))), [])
        found = check_experiment.stall_warnings(state("", blockers=blocker.format(4)))
        self.assertIn("a blocker took 4 attempts", found[0])
        pending = "2026-12-15: drop the run or move it to the cluster?"
        self.assertEqual(check_experiment.stall_warnings(state("", blockers=blocker.format(5), pending=pending)), [])

    def test_the_script_uses_only_syntax_that_python_3_6_has(self):
        with open(os.path.join(TOOLS, "stop_gate.py"), encoding="utf-8") as handle:
            ast.parse(handle.read(), feature_version=(3, 6))


if __name__ == "__main__":
    unittest.main()
