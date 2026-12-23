"""Integration tests for skills/harness/wave_queue.py. Standard library only."""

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
SCRIPT = os.path.join(TOOLS, "wave_queue.py")
sys.dont_write_bytecode = True
sys.path.insert(0, TOOLS)

WRITE = "import os, sys\nopen(os.path.join(sys.argv[1], 'done.txt'), 'w').write(sys.argv[2])\n"
# Fails with an out-of-memory message until the counter file holds the number given, then writes.
FLAKY = (
    "import os, sys\n"
    "counter = sys.argv[2]\n"
    "seen = int(open(counter).read()) if os.path.exists(counter) else 0\n"
    "open(counter, 'w').write(str(seen + 1))\n"
    "if seen + 1 < int(sys.argv[3]):\n"
    "    print('RuntimeError: CUDA out of memory'); sys.exit(1)\n"
    "open(os.path.join(sys.argv[1], 'done.txt'), 'w').write('ok')\n"
)


def write(path, text):
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def template(name):
    with open(os.path.join(TOOLS, "experiment-template", name), encoding="utf-8") as handle:
        return handle.read()


def filled(name, waves=""):
    text = re.sub(r"(?m)^(## .+)$", r"\1\n\nSome text.", template(name).replace("TITLE", "A toy"))
    return text.replace("## Validators\n\nSome text.", "## Validators\n\nNone: a toy experiment.").replace(
        "## Measurements\n\nSome text.", "## Measurements\n\n- score: a toy score (evaluation: simulation)").replace(
        "## Citations\n\nSome text.", "## Citations\n\nNone.").replace(
        "## Waves\n\nSome text.", "## Waves\n\n" + waves).replace("`planning`", "`executing`")


class QueueTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.outside = os.path.realpath(self.temporary.name)
        self.root = os.path.join(self.outside, "project")
        self.toy = os.path.join(self.root, "experiments", "toy")
        write(os.path.join(self.toy, "PLAN.md"), filled("PLAN.md"))
        write(os.path.join(self.toy, "README.md"), filled("README.md").replace("`planned`", "`active`"))
        write(os.path.join(self.root, ".gitignore"),
              "experiments/*/runs/*/outputs\n/outputs/\n.worktrees/\nexperiments/*/queues/state/\n")
        self.state("### W1: pilot\n- pilot: dropped\n**Accepted:** 2026-12-15 by user: fine.\n\n"
                   "### W2: grid\n- s1-n2: waiting\n- s1-n3: waiting\n- s2-n2: waiting\n- s2-n3: waiting\n"
                   "- after: waiting\n- flaky: waiting\n- broken: waiting\n- late: waiting")
        self.git("init", "-q")
        self.commit()

    def tearDown(self):
        self.temporary.cleanup()

    def git(self, *arguments):
        identity = ("-c", "user.name=Test", "-c", "user.email=test@example.org", "-c", "commit.gpgsign=false")
        subprocess.check_output(("git", "-C", self.root) + identity + arguments)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Change", "--allow-empty")

    def state(self, waves):
        write(os.path.join(self.toy, "STATE.md"), filled("STATE.md", waves))

    def manifest(self, queue, name="W2"):
        write(os.path.join(self.toy, "queues", name + ".json"), json.dumps(dict({"wave": "W2"}, **queue)))
        self.commit()
        return "queues/{}.json".format(name)

    def call(self, *arguments):
        return subprocess.run([sys.executable, "-B", SCRIPT] + list(arguments), cwd=self.toy,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)

    def statuses(self):
        found = {}
        for name in sorted(os.listdir(os.path.join(self.toy, "runs"))):
            with open(os.path.join(self.toy, "runs", name, "run.json"), encoding="utf-8") as handle:
                found.setdefault(name.split("-", 3)[-1], []).append(json.load(handle)["status"])
        return found

    def test_a_grid_runs_in_parallel_and_in_order(self):
        manifest = self.manifest({
            "max_parallel": 3,
            "grid": {"label": "s{seed}-n{n}", "purpose": "Seed {seed}, n {n}.",
                     "command": [sys.executable, "-c", WRITE, "{run_dir}", "{seed}-{n}"],
                     "values": {"seed": [1, 2], "n": [2, 3]}},
            "jobs": [{"label": "after", "purpose": "After the grid.", "after": ["s1-n2", "s2-n3"],
                      "command": [sys.executable, "-c", WRITE, "{run_dir}", "after"]}]})
        checked = self.call("check", manifest)
        self.assertEqual(checked.returncode, 0, checked.stderr)
        self.assertEqual(len(checked.stdout.splitlines()), 5)
        done = self.call("run", manifest, "--poll", "0.1")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.statuses(), {label: ["completed"] for label in
                                           ("s1-n2", "s1-n3", "s2-n2", "s2-n3", "after")})
        self.assertIn("after: completed, attempts 1; run.json says completed", done.stdout)
        again = self.call("run", manifest, "--poll", "0.1")
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertEqual(len(os.listdir(os.path.join(self.toy, "runs"))), 5)

    def test_out_of_memory_retries_and_other_failures_stick(self):
        counter = os.path.join(self.outside, "counter")
        manifest = self.manifest({
            "oom": {"delay": 1, "attempts": 3},
            "jobs": [
                {"label": "flaky", "purpose": "Fails twice.",
                 "command": [sys.executable, "-c", FLAKY, "{run_dir}", counter, "3"]},
                {"label": "broken", "purpose": "Fails.", "command": [sys.executable, "-c", "raise SystemExit(3)",
                                                                       "{run_dir}"]},
                {"label": "late", "purpose": "After the broken one.", "after": ["broken"],
                 "command": [sys.executable, "-c", WRITE, "{run_dir}", "late"]}]})
        done = self.call("run", manifest, "--poll", "0.1")
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn("flaky: completed, attempts 3", done.stdout)
        self.assertIn("broken: stuck (exit code 3", done.stdout)
        self.assertIn("late: blocked (a job it comes after did not complete)", done.stdout)
        self.assertEqual(self.statuses()["flaky"], ["failed", "failed", "completed"])
        self.assertTrue(os.path.isfile(os.path.join(self.toy, "queues", "state", "W2", "flaky-3.log")))

    def test_a_missing_input_blocks_and_the_wave_must_be_ready(self):
        manifest = self.manifest({"jobs": [{"label": "late", "purpose": "Needs a file.", "needs": ["missing.csv"],
                                            "command": [sys.executable, "-c", WRITE, "{run_dir}", "x"]}]})
        done = self.call("run", manifest, "--poll", "0.1")
        self.assertEqual(done.returncode, 1)
        self.assertIn("late: blocked (missing: missing.csv)", done.stdout)
        self.state("### W1: pilot\n- pilot: dropped\n\n### W2: grid\n- other: waiting")
        self.commit()
        refused = self.call("run", manifest)
        self.assertEqual(refused.returncode, 2)
        self.assertIn("W1 is not accepted", refused.stderr)
        self.assertIn("These jobs are not runs of W2 in STATE.md: late.", refused.stderr)

    def test_the_manifest_is_checked(self):
        manifest = self.manifest({"max_parallel": 0, "extra": 1, "jobs": [
            {"label": "Bad_Label", "purpose": "", "command": ["x"]},
            {"label": "late", "purpose": "p", "command": ["{run_dir}"], "after": ["nobody"]},
            {"label": "late", "purpose": "p", "command": ["{run_dir}"]}]})
        refused = self.call("check", manifest)
        self.assertEqual(refused.returncode, 2)
        for said in ("unknown key 'extra'", "Bad_Label: the label may hold", "Bad_Label: give a purpose",
                     "must contain {run_dir}", "comes after nobody", "the label late is used twice",
                     "max_parallel must be a positive"):
            self.assertIn(said, refused.stderr)

    def test_a_slurm_array_runs_each_job_as_a_task(self):
        manifest = self.manifest({
            "max_parallel": 2, "slurm": {"options": ["--time=01:00:00"], "gpus_per_job": 1},
            "grid": {"label": "s{seed}-n{n}", "purpose": "Seed {seed}.", "values": {"seed": [1, 2], "n": [2, 3]},
                     "command": [sys.executable, "-c", WRITE, "{run_dir}", "{seed}"]}})
        written = self.call("slurm", manifest)
        self.assertEqual(written.returncode, 0, written.stderr)
        with open(os.path.join(self.toy, "queues", "state", "W2.sbatch"), encoding="utf-8") as handle:
            script = handle.read()
        for line in ("#SBATCH --array=0-3%2", "#SBATCH --gres=gpu:1", "#SBATCH --time=01:00:00",
                     'wave_queue.py task queues/W2.json --index "$SLURM_ARRAY_TASK_ID"'):
            self.assertIn(line, script)
        ran = self.call("task", manifest, "--index", "3")
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(self.statuses(), {"s2-n3": ["completed"]})
        ordered = self.manifest({"jobs": [
            {"label": "s1-n2", "purpose": "p", "command": ["{run_dir}"]},
            {"label": "after", "purpose": "p", "command": ["{run_dir}"], "after": ["s1-n2"]}]}, name="W2b")
        refused = self.call("slurm", ordered)
        self.assertEqual(refused.returncode, 2)
        self.assertIn("after comes after another job", refused.stderr)

    def test_the_script_uses_only_syntax_that_python_3_6_has(self):
        with open(SCRIPT, encoding="utf-8") as handle:
            ast.parse(handle.read(), feature_version=(3, 6))


if __name__ == "__main__":
    unittest.main()
