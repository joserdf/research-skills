#!/usr/bin/env python3
"""Run the many runs of one wave as a queue: a parallel cap, GPU slots, retries.

A wave with more runs than can start at once gets a manifest,
queues/<wave>.json in the experiment folder, committed with the plan:

    {
      "wave": "W2",
      "max_parallel": 4,
      "gpus": [0, 1, 2, 3],
      "oom": {"pattern": "out of memory|OutOfMemoryError", "delay": 120, "attempts": 3},
      "jobs": [
        {"label": "seed-1", "purpose": "The full model, seed 1.",
         "command": ["python3", "train.py", "--seed", "1", "--run-dir", "{run_dir}"],
         "after": [], "needs": ["data/train.csv"], "inputs": ["train=data/train.csv"]}
      ],
      "grid": {"label": "s{seed}-n{n}", "purpose": "Seed {seed}, n {n}.",
               "command": ["python3", "fit.py", "--seed", "{seed}", "--n", "{n}", "--run-dir", "{run_dir}"],
               "values": {"seed": [1, 2, 3], "n": [64, 128]}}
    }

The jobs are those listed, and those of the grid, one per combination of its
values. Every label must be a run of that wave in the Waves of STATE.md, and
the waves before it must be accepted. Each job is one call of record_run.py.
"after" holds labels of the same queue that must complete first; "needs" holds
files that must exist first; "inputs" are passed to record_run.py --input.
With "gpus", each job gets one GPU of the list that no other job holds and
that nvidia-smi shows with less than 500 MiB used, as CUDA_VISIBLE_DEVICES.

    python3 ../../.agents/skills/harness/wave_queue.py check queues/W2.json
    python3 ../../.agents/skills/harness/wave_queue.py run queues/W2.json
    python3 ../../.agents/skills/harness/wave_queue.py show queues/W2.json

run starts the jobs, at most max_parallel at once, and follows them until none
is left to start. A job is pending, running, completed, retrying (it ran out
of memory: the log matched the "oom" pattern, or the command was killed
with exit code 137, as the kernel's out-of-memory killer does; it starts
again after "delay" seconds, up to "attempts" times), stuck (another failure, or out of memory too
often), or blocked (a job it comes after is stuck or blocked, or a file it
needs is missing with nothing left that could make it). It keeps its state and
the log of each attempt in queues/state/ (ignored by git). It can be stopped
and run again: a label with a completed run is completed, and a job left
running by a dead scheduler starts again. Start it in the background, or on
another machine with remote.py run <machine> --detach -- python3 .... The
exit code is 0 when every job completed.

On a cluster with Slurm, the queue becomes one job array instead:

    python3 ../../.agents/skills/harness/wave_queue.py slurm queues/W2.json [--submit]

It writes queues/state/<wave>.sbatch, one array task per job, at most
max_parallel at once, with the "slurm" entry of the manifest as #SBATCH lines
({"options": ["--partition=gpu", "--time=04:00:00"], "gpus_per_job": 1}).
Each task calls `wave_queue.py task <manifest> --index <n>`, which runs that job
through record_run.py with the same out-of-memory retries. A queue for Slurm
cannot use "after": put dependent jobs in the next wave. With --submit it calls
sbatch and prints the job number, for remote.py wait --job.
"""

import argparse
import itertools
import json
import os
import re
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True  # no __pycache__ in the project's committed harness
sys.path.insert(0, HERE)
import waves  # noqa: E402

LABEL = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*$")
OOM_PATTERN = r"out of memory|OutOfMemoryError|MemoryError"
KILLED = 137  # record_run.py's exit code when the kernel's out-of-memory killer ends the command
OOM_DELAY, OOM_ATTEMPTS = 120, 3
GPU_FREE_MIB = 500
POLL = 5
FINISHED = ("completed", "stuck", "blocked")
KEYS = {"wave", "max_parallel", "gpus", "oom", "slurm", "jobs", "grid"}
JOB_KEYS = {"label", "purpose", "command", "after", "needs", "inputs"}


class Refusal(Exception):
    pass


def read_json(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except OSError:
        raise Refusal("There is no manifest {}.".format(path))
    except ValueError as error:
        raise Refusal("{} is not valid JSON: {}".format(path, error))


def write_json(path, value):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2)
        handle.write("\n")
    os.replace(path + ".tmp", path)


def filled(value, values):
    """A string or a list of strings with {name} replaced by the grid values; {run_dir} stays."""
    if isinstance(value, list):
        return [filled(item, values) for item in value]
    for name, given in values.items():
        value = value.replace("{" + name + "}", str(given))
    return value


def grid_jobs(grid):
    names = sorted(grid.get("values") or {})
    if not names or any(not isinstance(grid["values"][name], list) or not grid["values"][name] for name in names):
        raise Refusal("grid: values must map each name to a non-empty list.")
    jobs = []
    for combination in itertools.product(*(grid["values"][name] for name in names)):
        values = dict(zip(names, combination))
        jobs.append({key: filled(grid[key], values) for key in ("label", "purpose", "command") if key in grid})
        for key in ("after", "needs", "inputs"):
            if key in grid:
                jobs[-1][key] = filled(grid[key], values)
    return jobs


def load(manifest):
    """The manifest with its jobs expanded and checked, or a refusal that lists every problem."""
    found = read_json(manifest)
    if not isinstance(found, dict):
        raise Refusal("{} must hold a JSON object.".format(manifest))
    problems = ["unknown key '{}'".format(key) for key in sorted(set(found) - KEYS)]
    wave = found.get("wave")
    if not isinstance(wave, str) or not re.match(r"W[1-9][0-9]*$", wave):
        problems.append("wave must name a wave of STATE.md, such as W2")
    jobs = list(found.get("jobs") or [])
    if found.get("grid") is not None:
        jobs += grid_jobs(found["grid"])
    if not jobs:
        problems.append("there is no job: give jobs, a grid, or both")
    labels = [job.get("label") for job in jobs]
    for job in jobs:
        label = job.get("label")
        problems += ["{}: unknown key '{}'".format(label, key) for key in sorted(set(job) - JOB_KEYS)]
        if not isinstance(label, str) or not LABEL.match(label):
            problems.append("{}: the label may hold lowercase letters, digits and single hyphens only".format(label))
        if not isinstance(job.get("purpose"), str) or not job["purpose"].strip():
            problems.append("{}: give a purpose, one sentence".format(label))
        command = job.get("command")
        if not isinstance(command, list) or not command or not all(isinstance(part, str) for part in command):
            problems.append("{}: the command must be a list of strings".format(label))
        elif not any("{run_dir}" in part for part in command):
            problems.append("{}: the command must contain {{run_dir}}".format(label))
        for key in ("after", "needs", "inputs"):
            if not isinstance(job.get(key, []), list):
                problems.append("{}: {} must be a list".format(label, key))
        problems += ["{}: it comes after {}, which is not in the queue".format(label, other)
                     for other in job.get("after", []) if other not in labels]
    problems += ["the label {} is used twice".format(label) for label in sorted(set(labels), key=str)
                 if labels.count(label) > 1]
    if not isinstance(found.get("max_parallel", 1), int) or found.get("max_parallel", 1) < 1:
        problems.append("max_parallel must be a positive whole number")
    gpus = found.get("gpus", [])
    if not isinstance(gpus, list) or not all(isinstance(gpu, int) and gpu >= 0 for gpu in gpus):
        problems.append("gpus must be a list of GPU numbers, such as [0, 1]")
    oom = found.get("oom", {})
    if not isinstance(oom, dict) or set(oom) - {"pattern", "delay", "attempts"}:
        problems.append("oom takes pattern, delay and attempts")
    else:
        try:
            re.compile(oom.get("pattern", OOM_PATTERN))
        except re.error as error:
            problems.append("oom: the pattern is not a regular expression: {}".format(error))
    if problems:
        raise Refusal("{} has problems:\n".format(manifest) + "\n".join("  - " + problem for problem in problems))
    found["jobs"] = jobs
    return found


def wave_problems(wave, labels):
    """Whether STATE.md lists every label in the wave, and the waves before it are accepted."""
    try:
        with open("STATE.md", encoding="utf-8") as handle:
            parsed = waves.parse(handle.read())[0]
    except OSError:
        return ["Call this from inside an experiment folder, which holds STATE.md."]
    names = [entry["name"] for entry in parsed]
    if wave not in names:
        return ["STATE.md has no wave {} in Waves.".format(wave)]
    position = names.index(wave)
    problems = ["{} is not accepted, and {} comes after it.".format(entry["name"], wave)
                for entry in parsed[:position] if not entry["accepted"]]
    listed = [run[0] for run in parsed[position]["runs"]]
    missing = [label for label in labels if label not in listed]
    if missing:
        problems.append("These jobs are not runs of {} in STATE.md: {}.".format(wave, ", ".join(missing)))
    return problems


def state_folder(manifest):
    return os.path.join(os.path.dirname(manifest) or ".", "state")


# Running the queue on this machine.

def free_gpus(allowed, held):
    """The GPUs of the list that no job holds and that nvidia-smi shows nearly empty, where it answers."""
    used = {}
    try:
        result = subprocess.run(["nvidia-smi", "--query-gpu=index,memory.used", "--format=csv,noheader,nounits"],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=10)
        for line in result.stdout.splitlines():
            parts = [part.strip() for part in line.split(",")]
            if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
                used[int(parts[0])] = int(parts[1])
    except (OSError, subprocess.SubprocessError):
        pass
    return [gpu for gpu in allowed if gpu not in held and used.get(gpu, 0) < GPU_FREE_MIB]


def record_run_command(job):
    command = [sys.executable, "-B", os.path.join(HERE, "record_run.py"), "--label", job["label"],
               "--purpose", job["purpose"]]
    for given in job.get("inputs", []):
        command += ["--input", given]
    return command + ["--"] + job["command"]


def out_of_memory(log, pattern, code=None):
    if code == KILLED:
        return True
    try:
        with open(log, encoding="utf-8", errors="replace") as handle:
            return re.search(pattern, handle.read()) is not None
    except OSError:
        return False


def last_line(log):
    try:
        with open(log, encoding="utf-8", errors="replace") as handle:
            lines = [line.strip() for line in handle if line.strip()]
        return lines[-1] if lines else ""
    except OSError:
        return ""


def pid_alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except OSError:
        return True


def run(manifest, poll=POLL):
    queue = load(manifest)
    problems = wave_problems(queue["wave"], [job["label"] for job in queue["jobs"]])
    if problems:
        raise Refusal("The queue cannot start:\n" + "\n".join("  - " + problem for problem in problems))
    folder = state_folder(manifest)
    state_path = os.path.join(folder, queue["wave"] + ".json")
    logs = os.path.join(folder, queue["wave"])
    os.makedirs(logs, exist_ok=True)
    state = read_json(state_path) if os.path.isfile(state_path) else {}
    if state.get("pid") and state["pid"] != os.getpid() and pid_alive(state["pid"]):
        raise Refusal("A queue for {} runs already, pid {}.".format(queue["wave"], state["pid"]))
    known = state.get("jobs", {})
    jobs = {}
    for job in queue["jobs"]:
        entry = dict(known.get(job["label"], {"state": "pending", "attempts": 0}))
        if waves.run_status(job["label"]) == "completed":
            entry.update(state="completed")
        elif entry["state"] in ("running", "blocked") or (entry["state"] == "stuck" and entry.get("why") == "stopped"):
            entry.update(state="pending")
        entry.pop("pid", None)
        jobs[job["label"]] = entry
    state = {"wave": queue["wave"], "pid": os.getpid(), "jobs": jobs}
    oom = queue.get("oom", {})
    pattern, delay = oom.get("pattern", OOM_PATTERN), oom.get("delay", OOM_DELAY)
    attempts = oom.get("attempts", OOM_ATTEMPTS)
    by_label = {job["label"]: job for job in queue["jobs"]}
    children = {}

    def stop(number, frame):
        for label, child in children.items():
            if child.poll() is None:
                child.terminate()
                jobs[label].update(state="stuck", why="stopped")
        for child in children.values():
            child.wait()
        state["pid"] = None
        write_json(state_path, state)
        sys.exit(1)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    while True:
        for label, child in list(children.items()):
            code = child.poll()
            if code is None:
                continue
            del children[label]
            entry = jobs[label]
            entry.pop("gpu", None)
            if code == 0:
                entry.update(state="completed", why="")
            elif out_of_memory(entry["log"], pattern, code) and entry["attempts"] < attempts:
                entry.update(state="retrying", not_before=time.time() + delay, why="out of memory")
            elif out_of_memory(entry["log"], pattern, code):
                entry.update(state="stuck", why="out of memory {} times".format(entry["attempts"]))
            else:
                entry.update(state="stuck", why="exit code {}: {}".format(code, last_line(entry["log"])))
        held = [entry["gpu"] for entry in jobs.values() if entry.get("gpu") is not None]
        on_gpus = []  # ready, waiting for a GPU that something outside the queue uses
        for label in [job["label"] for job in queue["jobs"]]:
            entry, job = jobs[label], by_label[label]
            if entry["state"] not in ("pending", "retrying") or len(children) >= queue.get("max_parallel", 1):
                continue
            if entry["state"] == "retrying" and time.time() < entry.get("not_before", 0):
                continue
            before = [jobs[other]["state"] for other in job.get("after", [])]
            if any(said in ("stuck", "blocked") for said in before):
                entry.update(state="blocked", why="a job it comes after did not complete")
                continue
            if any(said != "completed" for said in before):
                continue
            if any(not os.path.exists(needed) for needed in job.get("needs", [])):
                continue
            env = dict(os.environ)
            if queue.get("gpus"):
                free = free_gpus(queue["gpus"], held)
                if not free:
                    on_gpus.append(label)
                    continue
                entry["gpu"] = free[0]
                held.append(free[0])
                env["CUDA_VISIBLE_DEVICES"] = str(free[0])
            entry["attempts"] += 1
            entry["log"] = os.path.join(logs, "{}-{}.log".format(label, entry["attempts"]))
            with open(entry["log"], "w", encoding="utf-8") as log:
                children[label] = subprocess.Popen(record_run_command(job), stdout=log, stderr=subprocess.STDOUT,
                                                   stdin=subprocess.DEVNULL, env=env)
            entry.update(state="running", pid=children[label].pid, why="")
        waiting = [label for label, entry in jobs.items() if entry["state"] in ("pending", "retrying")]
        if not children and waiting and not on_gpus and not any(jobs[label]["state"] == "retrying" for label in waiting):
            for label in waiting:
                missing = [needed for needed in by_label[label].get("needs", []) if not os.path.exists(needed)]
                jobs[label].update(state="blocked", why="missing: " + ", ".join(missing) if missing else
                                   "nothing left that it waits for")
            waiting = []
        write_json(state_path, state)
        if not children and not waiting:
            break
        time.sleep(poll)
    state["pid"] = None
    write_json(state_path, state)
    for line in show_lines(manifest, queue):
        print(line)
    return 0 if all(entry["state"] == "completed" for entry in jobs.values()) else 1


def show_lines(manifest, queue):
    state_path = os.path.join(state_folder(manifest), queue["wave"] + ".json")
    jobs = read_json(state_path).get("jobs", {}) if os.path.isfile(state_path) else {}
    lines = []
    for job in queue["jobs"]:
        entry = jobs.get(job["label"], {"state": "pending", "attempts": 0})
        why = " ({})".format(entry["why"]) if entry.get("why") else ""
        lines.append("{}: {}{}, attempts {}; run.json says {}".format(
            job["label"], entry["state"], why, entry.get("attempts", 0), waves.run_status(job["label"]) or "no run"))
    return lines


# Slurm.

def slurm(manifest, submit):
    queue = load(manifest)
    problems = wave_problems(queue["wave"], [job["label"] for job in queue["jobs"]])
    problems += ["{} comes after another job; a Slurm queue cannot order jobs, so put it in the next wave"
                 .format(job["label"]) for job in queue["jobs"] if job.get("after")]
    if problems:
        raise Refusal("The queue cannot become a job array:\n" + "\n".join("  - " + problem for problem in problems))
    settings = queue.get("slurm") or {}
    folder = state_folder(manifest)
    logs = os.path.join(folder, queue["wave"])
    os.makedirs(logs, exist_ok=True)
    lines = ["#!/bin/bash", "#SBATCH --job-name=queue-{}".format(queue["wave"].lower()),
             "#SBATCH --array=0-{}%{}".format(len(queue["jobs"]) - 1, queue.get("max_parallel", 1)),
             "#SBATCH --output={}/slurm-%A_%a.out".format(logs)]
    if settings.get("gpus_per_job"):
        lines.append("#SBATCH --gres=gpu:{}".format(int(settings["gpus_per_job"])))
    lines += ["#SBATCH " + option for option in settings.get("options", [])]
    harness = os.path.relpath(HERE, os.getcwd())
    lines += ["", "python3 -B {}/wave_queue.py task {} --index \"$SLURM_ARRAY_TASK_ID\"".format(harness, manifest)]
    script = os.path.join(folder, queue["wave"] + ".sbatch")
    with open(script, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    print("wave_queue: wrote {}, {} array tasks".format(script, len(queue["jobs"])))
    if submit:
        result = subprocess.run(["sbatch", "--parsable", script], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                universal_newlines=True)
        if result.returncode != 0:
            raise Refusal("sbatch refused the array:\n" + result.stderr.strip())
        print("wave_queue: submitted job {}".format(result.stdout.strip().split(";")[0]))
    return 0


def task(manifest, index):
    """One job of the queue, in a Slurm array task, with the out-of-memory retries."""
    queue = load(manifest)
    if not 0 <= index < len(queue["jobs"]):
        raise Refusal("There is no job {} in the queue; it holds {}.".format(index, len(queue["jobs"])))
    job = queue["jobs"][index]
    oom = queue.get("oom", {})
    logs = os.path.join(state_folder(manifest), queue["wave"])
    os.makedirs(logs, exist_ok=True)
    code = 2
    for attempt in range(1, oom.get("attempts", OOM_ATTEMPTS) + 1):
        log = os.path.join(logs, "{}-{}.log".format(job["label"], attempt))
        with open(log, "w", encoding="utf-8") as handle:
            code = subprocess.call(record_run_command(job), stdout=handle, stderr=subprocess.STDOUT)
        if code == 0 or not out_of_memory(log, oom.get("pattern", OOM_PATTERN), code):
            return code
        time.sleep(oom.get("delay", OOM_DELAY))
    return code


def main(arguments):
    parser = argparse.ArgumentParser(description="Run the many runs of one wave as a queue.")
    commands = parser.add_subparsers(dest="command")
    for name, said in (("check", "check the manifest and list its jobs"), ("run", "run the queue on this machine"),
                       ("show", "print the state of each job"), ("slurm", "write the queue as a Slurm job array"),
                       ("task", "run one job of the queue (a Slurm array task)")):
        command = commands.add_parser(name, help=said)
        command.add_argument("manifest")
        if name == "slurm":
            command.add_argument("--submit", action="store_true", help="also submit it with sbatch")
        if name == "task":
            command.add_argument("--index", type=int, required=True)
        if name == "run":
            command.add_argument("--poll", type=float, default=POLL, help=argparse.SUPPRESS)
    options = parser.parse_args(arguments)
    try:
        if options.command == "check":
            queue = load(options.manifest)
            problems = wave_problems(queue["wave"], [job["label"] for job in queue["jobs"]])
            for job in queue["jobs"]:
                print("{}: {}: {}".format(job["label"], job["purpose"], json.dumps(job["command"])))
            for problem in problems:
                print("wave_queue: " + problem, file=sys.stderr)
            return 1 if problems else 0
        if options.command == "run":
            return run(options.manifest, options.poll)
        if options.command == "show":
            print("\n".join(show_lines(options.manifest, load(options.manifest))))
            return 0
        if options.command == "slurm":
            return slurm(options.manifest, options.submit)
        if options.command == "task":
            return task(options.manifest, options.index)
        parser.print_help()
        return 2
    except Refusal as refusal:
        print("wave_queue: {}".format(refusal), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
