#!/usr/bin/env python3
"""Watch the running runs of a machine and write down the ones in trouble.

One watchdog per machine looks, every minute, at the runs recorded as running
in the experiment folders registered with it, and gives each a state:

- DEAD: the run.json says running, but the record_run.py process that writes
  it (the pid in run.json) is gone from this machine;
- STALE: no file of the run folder or of its outputs changed for longer than
  the folder's limit (30 minutes by default);
- IDLE: the GPUs the run was given (CUDA_VISIBLE_DEVICES in run.json) are all
  below 5% use;
- OK otherwise.

It only reads and writes down; it never stops, restarts or marks a run. Each
change into DEAD, STALE or IDLE is appended to alerts.log, for the next session
to read. Register the experiment folder and start the daemon, from inside it
(locally, or through `remote.py run <machine> --detach -- python3 ...`):

    python3 ../../.agents/skills/harness/watchdog.py add . [--stale-after 30] [--start]
    python3 ../../.agents/skills/harness/watchdog.py status
    python3 ../../.agents/skills/harness/watchdog.py alerts
    python3 ../../.agents/skills/harness/watchdog.py check
    python3 ../../.agents/skills/harness/watchdog.py remove .
    python3 ../../.agents/skills/harness/watchdog.py start | stop | run [--interval 60]

`start` runs the daemon in the background (its pid in watchdog.pid); `run`
runs it in the foreground, under tmux, screen or a systemd user unit; `stop`
ends it. `check` makes one pass now and prints it, with or without a daemon.
`status` prints the last pass and whether the daemon is alive. Its files are
in ~/.research-watchdog/, or in RESEARCH_WATCHDOG_HOME.
"""

import argparse
import json
import os
import signal
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone

DEFAULT_STALE_MINUTES = 30
DEFAULT_INTERVAL = 60
GPU_IDLE_PERCENT = 5
ALERTS = ("DEAD", "STALE", "IDLE")


class Refusal(Exception):
    pass


def home():
    return os.path.realpath(os.path.expanduser(os.environ.get("RESEARCH_WATCHDOG_HOME") or "~/.research-watchdog"))


def path(name):
    return os.path.join(home(), name)


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load(name, default):
    try:
        with open(path(name), encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def save(name, value):
    os.makedirs(home(), exist_ok=True)
    with open(path(name) + ".tmp", "w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2)
        handle.write("\n")
    os.replace(path(name) + ".tmp", path(name))


# The state of one run.

def alive(pid):
    """Whether a process with this pid runs on this machine, and is a record_run.py where /proc tells."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    try:
        with open("/proc/{}/cmdline".format(pid), "rb") as handle:
            return b"record_run" in handle.read()
    except OSError:
        return True


def newest_change(folder):
    """The latest modification time of the folder's files, following the outputs link."""
    latest = os.path.getmtime(folder)
    for root, folders, files in os.walk(folder, followlinks=True):
        for name in files + folders:
            try:
                latest = max(latest, os.stat(os.path.join(root, name)).st_mtime)
            except OSError:
                continue
    return latest


def gpu_use():
    """The use in percent of each GPU by index, or {} where nvidia-smi does not answer."""
    try:
        result = subprocess.run(["nvidia-smi", "--query-gpu=index,utilization.gpu", "--format=csv,noheader,nounits"],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return {}
    found = {}
    for line in result.stdout.splitlines():
        parts = [part.strip() for part in line.split(",")]
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            found[int(parts[0])] = int(parts[1])
    return found


def judge(run_folder, record, stale_after, gpus, clock):
    """The state of one running run and why: (state, detail)."""
    pid, host = record.get("pid"), record.get("host")
    if isinstance(pid, int) and host == socket.gethostname() and not alive(pid):
        return "DEAD", "record_run.py (pid {}) is gone; mark it with mark_dead.py once you know".format(pid)
    quiet = clock - newest_change(run_folder)
    if quiet > stale_after * 60:
        return "STALE", "no file changed for {} minutes".format(int(quiet // 60))
    given = str((record.get("environment") or {}).get("gpus") or "")
    indexes = [int(part) for part in given.split(",") if part.strip().isdigit()]
    if indexes and gpus and all(index in gpus for index in indexes):
        if all(gpus[index] < GPU_IDLE_PERCENT for index in indexes):
            return "IDLE", "GPUs {} below {}% use".format(given, GPU_IDLE_PERCENT)
    return "OK", "running"


def check():
    """One pass over every registered folder: the running runs and their states."""
    folders = load("folders.json", {})
    before = {entry["run"]: entry["state"] for entry in load("status.json", {}).get("runs", [])}
    gpus = gpu_use()
    clock = time.time()
    runs = []
    for folder, settings in sorted(folders.items()):
        listing = os.path.join(folder, "runs")
        if not os.path.isdir(listing):
            continue
        for name in sorted(os.listdir(listing)):
            run_folder = os.path.join(listing, name)
            try:
                with open(os.path.join(run_folder, "run.json"), encoding="utf-8") as handle:
                    record = json.load(handle)
            except (OSError, ValueError):
                continue
            if not isinstance(record, dict) or record.get("status") != "running":
                continue
            state, detail = judge(run_folder, record, settings.get("stale_after", DEFAULT_STALE_MINUTES), gpus, clock)
            runs.append({"run": run_folder, "state": state, "detail": detail})
    stamp = now()
    alerts = ["[{}] {}: {}: {}\n".format(stamp, entry["run"], entry["state"], entry["detail"])
              for entry in runs if entry["state"] in ALERTS and before.get(entry["run"]) != entry["state"]]
    if alerts:
        os.makedirs(home(), exist_ok=True)
        with open(path("alerts.log"), "a", encoding="utf-8") as handle:
            handle.writelines(alerts)
    status = {"checked_at": stamp, "host": socket.gethostname(), "runs": runs}
    save("status.json", status)
    return status


def lines_of(status):
    if not status.get("runs"):
        return ["no running run in the registered folders"]
    return ["{}: {}: {}".format(entry["state"], entry["run"], entry["detail"]) for entry in status["runs"]]


# The daemon.

def daemon_pid():
    try:
        with open(path("watchdog.pid"), encoding="utf-8") as handle:
            pid = int(handle.read().strip())
        os.kill(pid, 0)
        return pid
    except (OSError, ValueError):
        return None


def run(interval):
    if daemon_pid() and daemon_pid() != os.getpid():
        raise Refusal("A watchdog runs already, pid {}.".format(daemon_pid()))
    os.makedirs(home(), exist_ok=True)
    with open(path("watchdog.pid"), "w", encoding="utf-8") as handle:
        handle.write(str(os.getpid()))

    def end(number, frame):
        try:
            os.remove(path("watchdog.pid"))
        except OSError:
            pass
        sys.exit(0)

    signal.signal(signal.SIGTERM, end)
    signal.signal(signal.SIGINT, end)
    while True:
        try:
            check()
        except Exception as error:  # one bad pass must not end the watch
            with open(path("alerts.log"), "a", encoding="utf-8") as handle:
                handle.write("[{}] watchdog: ERROR: {}\n".format(now(), error))
        time.sleep(interval)


def start(interval):
    if daemon_pid():
        return "a watchdog runs already, pid {}".format(daemon_pid())
    os.makedirs(home(), exist_ok=True)
    with open(path("watchdog.log"), "a", encoding="utf-8") as log:
        process = subprocess.Popen([sys.executable, "-B", os.path.abspath(__file__), "run", "--interval", str(interval)],
                                   stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
    for _ in range(50):
        if daemon_pid() == process.pid:
            return "the watchdog started, pid {}".format(process.pid)
        time.sleep(0.1)
    raise Refusal("The watchdog did not start; see {}.".format(path("watchdog.log")))


def stop():
    pid = daemon_pid()
    if not pid:
        return "no watchdog runs"
    os.kill(pid, signal.SIGTERM)
    return "the watchdog (pid {}) was told to stop".format(pid)


# Registering folders.

def experiment_folder(folder):
    folder = os.path.realpath(folder)
    if os.path.basename(os.path.dirname(folder)) != "experiments" or not os.path.isfile(os.path.join(folder, "PLAN.md")):
        raise Refusal("{} is not an experiment folder, experiments/<name>/.".format(folder))
    return folder


def add(folder, stale_after):
    if stale_after <= 0:
        raise Refusal("--stale-after takes a positive number of minutes.")
    folder = experiment_folder(folder)
    folders = load("folders.json", {})
    folders[folder] = {"stale_after": stale_after, "added_at": now()}
    save("folders.json", folders)
    return "watching {} (stale after {} minutes)".format(folder, stale_after)


def remove(folder):
    folder = os.path.realpath(folder)
    folders = load("folders.json", {})
    if folders.pop(folder, None) is None:
        return "{} was not watched".format(folder)
    save("folders.json", folders)
    return "no longer watching {}".format(folder)


def main(arguments):
    parser = argparse.ArgumentParser(description="Watch the running runs of a machine and write down the ones in trouble.")
    commands = parser.add_subparsers(dest="command")
    adding = commands.add_parser("add", help="watch an experiment folder")
    adding.add_argument("folder")
    adding.add_argument("--stale-after", type=int, default=DEFAULT_STALE_MINUTES, metavar="MINUTES")
    adding.add_argument("--start", action="store_true", help="also start the daemon when none runs")
    adding.add_argument("--interval", type=int, default=DEFAULT_INTERVAL, metavar="SECONDS")
    removing = commands.add_parser("remove", help="stop watching an experiment folder")
    removing.add_argument("folder")
    for name in ("run", "start"):
        daemon = commands.add_parser(name, help="run the daemon in the foreground" if name == "run" else
                                     "run the daemon in the background")
        daemon.add_argument("--interval", type=int, default=DEFAULT_INTERVAL, metavar="SECONDS")
    for name, said in (("stop", "end the daemon"), ("check", "make one pass now and print it"),
                       ("status", "print the last pass"), ("alerts", "print the alerts")):
        commands.add_parser(name, help=said)
    options = parser.parse_args(arguments)
    try:
        if options.command == "add":
            print("watchdog: " + add(options.folder, options.stale_after))
            if options.start:
                print("watchdog: " + start(options.interval))
        elif options.command == "remove":
            print("watchdog: " + remove(options.folder))
        elif options.command == "run":
            run(options.interval)
        elif options.command == "start":
            print("watchdog: " + start(options.interval))
        elif options.command == "stop":
            print("watchdog: " + stop())
        elif options.command == "check":
            print("\n".join(lines_of(check())))
        elif options.command == "status":
            status = load("status.json", {})
            pid = daemon_pid()
            print("watchdog: {}; last pass {}".format("running, pid {}".format(pid) if pid else "not running",
                                                      status.get("checked_at", "never")))
            print("\n".join(lines_of(status)))
        elif options.command == "alerts":
            try:
                with open(path("alerts.log"), encoding="utf-8") as handle:
                    sys.stdout.write(handle.read())
            except OSError:
                print("watchdog: no alerts")
        else:
            parser.print_help()
            return 2
        return 0
    except Refusal as refusal:
        print("watchdog: {}".format(refusal), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
