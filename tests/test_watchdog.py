"""Tests for skills/harness/watchdog.py. Standard library only."""

import ast
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, "..", "skills", "harness")
SCRIPT = os.path.join(TOOLS, "watchdog.py")
sys.dont_write_bytecode = True
sys.path.insert(0, TOOLS)
import watchdog  # noqa: E402


def write(path, text):
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


class WatchdogTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        root = os.path.realpath(self.temporary.name)
        self.home = os.path.join(root, "watch")
        self.toy = os.path.join(root, "project", "experiments", "toy")
        write(os.path.join(self.toy, "PLAN.md"), "# Plan: Toy\n")
        self.environment = dict(os.environ, RESEARCH_WATCHDOG_HOME=self.home)
        os.environ["RESEARCH_WATCHDOG_HOME"] = self.home
        # A process that looks like record_run.py to the watchdog (its command line names it).
        self.recorder = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)", "record_run"])

    def tearDown(self):
        self.call("stop")
        self.recorder.kill()
        self.recorder.wait()
        os.environ.pop("RESEARCH_WATCHDOG_HOME", None)
        self.temporary.cleanup()

    def call(self, *arguments):
        return subprocess.run([sys.executable, "-B", SCRIPT] + list(arguments), env=self.environment, cwd=self.toy,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)

    def running(self, name, minutes_ago=0, **fields):
        folder = os.path.join(self.toy, "runs", name)
        record = dict({"status": "running", "host": socket.gethostname(), "pid": self.recorder.pid, "environment": {}},
                      **fields)
        write(os.path.join(folder, "run.json"), json.dumps(record))
        then = time.time() - minutes_ago * 60
        for path in (os.path.join(folder, "run.json"), folder):
            os.utime(path, (then, then))
        return folder

    def test_add_refuses_a_folder_that_is_not_an_experiment(self):
        refused = self.call("add", os.path.dirname(self.toy))
        self.assertEqual(refused.returncode, 2)
        self.assertIn("is not an experiment folder", refused.stderr)
        self.assertEqual(self.call("add", ".", "--stale-after", "0").returncode, 2)

    def test_each_running_run_gets_a_state(self):
        self.assertEqual(self.call("add", ".", "--stale-after", "10").returncode, 0)
        self.running("2026-12-15T100000Z-ok")
        self.running("2026-12-15T100000Z-quiet", minutes_ago=20)
        self.running("2026-12-15T100000Z-gone", pid=2 ** 22 + 12345)
        self.running("2026-12-15T100000Z-elsewhere", host="another-machine", pid=2 ** 22 + 12345)
        self.running("2026-12-15T100000Z-ended", status="completed")
        found = {os.path.basename(entry["run"]): entry["state"] for entry in watchdog.check()["runs"]}
        self.assertEqual(found, {"2026-12-15T100000Z-ok": "OK", "2026-12-15T100000Z-quiet": "STALE",
                                 "2026-12-15T100000Z-gone": "DEAD", "2026-12-15T100000Z-elsewhere": "OK"})

    def test_an_alert_is_written_once_per_change(self):
        self.call("add", ".")
        self.running("2026-12-15T100000Z-gone", pid=2 ** 22 + 12345)
        watchdog.check()
        watchdog.check()
        alerts = self.call("alerts").stdout.splitlines()
        self.assertEqual(len(alerts), 1)
        self.assertIn("2026-12-15T100000Z-gone: DEAD: record_run.py (pid", alerts[0])
        self.assertIn("DEAD", self.call("status").stdout)

    def test_idle_gpus_are_flagged(self):
        record = {"environment": {"gpus": "0,1"}}
        folder = self.running("2026-12-15T100000Z-train", **record)
        self.assertEqual(watchdog.judge(folder, record, 30, {0: 2, 1: 0}, time.time())[0], "IDLE")
        self.assertEqual(watchdog.judge(folder, record, 30, {0: 2, 1: 80}, time.time())[0], "OK")
        self.assertEqual(watchdog.judge(folder, record, 30, {}, time.time())[0], "OK")

    def test_the_daemon_starts_once_and_stops(self):
        self.running("2026-12-15T100000Z-gone", pid=2 ** 22 + 12345)
        started = self.call("add", ".", "--start", "--interval", "1")
        self.assertEqual(started.returncode, 0, started.stderr)
        self.assertIn("the watchdog started", started.stdout)
        self.assertIn("runs already", self.call("start").stdout)
        for _ in range(50):
            if "DEAD" in self.call("status").stdout:
                break
            time.sleep(0.1)
        self.assertIn("running, pid", self.call("status").stdout)
        self.assertIn("DEAD", self.call("status").stdout)
        self.assertIn("was told to stop", self.call("stop").stdout)
        for _ in range(50):
            if watchdog.daemon_pid() is None:
                break
            time.sleep(0.1)
        self.assertIsNone(watchdog.daemon_pid())
        self.assertIn("no longer watching", self.call("remove", ".").stdout)

    def test_the_script_uses_only_syntax_that_python_3_6_has(self):
        with open(SCRIPT, encoding="utf-8") as handle:
            ast.parse(handle.read(), feature_version=(3, 6))


if __name__ == "__main__":
    unittest.main()
