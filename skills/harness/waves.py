#!/usr/bin/env python3
"""The waves of an experiment in STATE.md: what ran (done) apart from what was judged (accepted).

The Waves section of STATE.md lists each wave in this form:

    ### W1: the pilot runs
    - pilot-a: done
    - pilot-b: dropped
    **Accepted:** 2026-12-15 by review: reviews/2026-12-15-wave-w1.md

A run is waiting, running, done, failed or dropped. Done is a fact, read from
the run's run.json (status completed), never from belief. Accepted is a
judgment: the outputs of the wave answer what the plan asked of them. The
agent that ran the wave never accepts it. It is accepted by the user
(`by user: <their words>`) or by a review of kind wave-w<n> that a fresh
reviewer made and the user decided (`by review: reviews/<file>.md`). A wave is
accepted only when every run in it is done or dropped. The phase reporting
needs every wave accepted. Prose between the lines is allowed.

Call it from inside an experiment folder:

    python3 ../../.agents/skills/harness/waves.py show

show prints each wave, each run with what STATE.md says and what its run.json
says, and whether the wave is accepted. check_experiment.py runs the checks.
"""

import json
import os
import re
import sys

HEADING = re.compile(r"^## +(.+?)\s*$", flags=re.MULTILINE)
COMMENT = re.compile(r"<!--.*?-->", flags=re.DOTALL)
WAVE = re.compile(r"^### +(W[1-9][0-9]*)(?:: +(\S.*?))?\s*$")
RUN = re.compile(r"^- +([A-Za-z0-9._-]+): +([a-z]+)\s*$")
ACCEPTANCE = re.compile(r"^(\d{4}-\d{2}-\d{2}) by (user|review): +(\S.*)$")
STATES = ["waiting", "running", "done", "failed", "dropped"]
FINISHED = ["done", "dropped"]


def waves_section(state):
    pieces = HEADING.split(COMMENT.sub("", state))
    return dict(zip(pieces[1::2], pieces[2::2])).get("Waves", "")


def parse(state):
    """The waves of STATE.md as dicts (name, runs, accepted), and the problems of their form."""
    waves, problems, current = [], [], None
    for line in waves_section(state).splitlines():
        line = line.rstrip()
        if line.startswith("### "):
            found = WAVE.match(line)
            if not found:
                problems.append("STATE.md: Waves: '{}' must read '### W<n>: <what the wave does>'.".format(line))
                current = None
                continue
            expected = "W{}".format(len(waves) + 1)
            if found.group(1) != expected:
                problems.append("STATE.md: Waves: {} should be {}; number the waves from W1, in order.".format(
                    found.group(1), expected))
            current = {"name": found.group(1), "runs": [], "accepted": None}
            waves.append(current)
        elif current is None:
            continue
        elif line.startswith("- "):
            found = RUN.match(line)
            if not found or found.group(2) not in STATES:
                problems.append("STATE.md: Waves: {}: '{}' must read '- <run label>: <state>', with a state of: {}."
                                .format(current["name"], line, ", ".join(STATES)))
            else:
                current["runs"].append((found.group(1), found.group(2)))
        elif line.startswith("**Accepted:**"):
            found = ACCEPTANCE.match(line[len("**Accepted:**"):].strip())
            if not found:
                problems.append("STATE.md: Waves: {}: the acceptance must read '**Accepted:** YYYY-MM-DD by user: "
                                "<their words>' or '... by review: reviews/<file>.md'.".format(current["name"]))
            else:
                current["accepted"] = found.groups()
    return waves, problems


def run_status(label):
    """The status in run.json of the latest run with this label: completed, failed, ... or None."""
    if not os.path.isdir("runs"):
        return None
    found = None
    for name in sorted(os.listdir("runs")):
        if not name.endswith("-" + label):
            continue
        try:
            with open(os.path.join("runs", name, "run.json"), encoding="utf-8") as handle:
                record = json.load(handle)
        except (OSError, ValueError):
            continue
        if isinstance(record, dict):
            status = record.get("status")
            found = status if found != "completed" else found
    return found


def problems(state, phase, complete_review):
    """Every problem of the waves. complete_review(path, kind) says whether a review file is complete."""
    waves, found = parse(state)
    for wave in waves:
        name = wave["name"]
        if not wave["runs"]:
            found.append("STATE.md: Waves: {} lists no run.".format(name))
        for label, said in wave["runs"]:
            if said == "done" and run_status(label) != "completed":
                found.append("STATE.md: Waves: {} says {} is done, but runs/ holds no completed run labelled {}. "
                             "Done is read from run.json.".format(name, label, label))
        accepted = wave["accepted"]
        if accepted is None:
            continue
        unfinished = [label for label, said in wave["runs"] if said not in FINISHED]
        if unfinished:
            found.append("STATE.md: Waves: {} is accepted, but {} is not done or dropped.".format(
                name, ", ".join(unfinished)))
        if accepted[1] == "review":
            path, kind = accepted[2], "wave-" + name.lower()
            if not (path.startswith("reviews/") and os.path.isfile(path)):
                found.append("STATE.md: Waves: {} is accepted by a review, but '{}' is not a file in reviews/."
                             .format(name, path))
            elif not complete_review(path, kind):
                found.append("STATE.md: Waves: {} is accepted by '{}', which is not a complete review of kind {}."
                             .format(name, path, kind))
    if phase in ("reporting", "closed"):
        if not waves:
            found.append("STATE.md: the phase is `{}`, but Waves lists no wave in the form '### W<n>: ...'."
                         .format(phase))
        for wave in waves:
            if wave["accepted"] is None:
                found.append("STATE.md: the phase is `{}`, but {} is not accepted. The user or a fresh reviewer "
                             "accepts each wave, never the agent that ran it.".format(phase, wave["name"]))
    return found


def show():
    if not os.path.isfile("STATE.md"):
        print("waves: Call this from inside an experiment folder, which holds STATE.md.", file=sys.stderr)
        return 2
    with open("STATE.md", encoding="utf-8") as handle:
        waves, form = parse(handle.read())
    for wave in waves:
        accepted = wave["accepted"]
        print("{}: {}".format(wave["name"], "accepted {} by {}: {}".format(*accepted) if accepted else "not accepted"))
        for label, said in wave["runs"]:
            print("  {}: STATE.md says {}; run.json says {}".format(label, said, run_status(label) or "no run"))
    for problem in form:
        print("waves: " + problem, file=sys.stderr)
    return 1 if form else 0


def main(arguments):
    if arguments != ["show"]:
        print("Usage: waves.py show", file=sys.stderr)
        return 2
    return show()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
