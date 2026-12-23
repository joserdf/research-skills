#!/usr/bin/env python3
"""Show where every experiment in a worktree stands: one block per worktree.

    python3 .agents/skills/harness/status.py          (from anywhere in the project)

For the project folder it gives the main branch, the shared files left
uncommitted there and the reading queue (later.py). For each worktree in
.worktrees/ it gives the status from README.md, the phase and the next step
from STATE.md, how many commits the branch is behind and ahead of the main
branch, the uncommitted files, the runs recorded as running, and the session
that claimed it (claim.py). It warns how many reading-queue entries (later.md)
wait untriaged. A claim older than 12 hours is shown as stale. The script
changes nothing.
"""

import glob
import json
import os
import sys

sys.dont_write_bytecode = True  # no __pycache__ in the project's committed harness
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import claim  # noqa: E402
import later  # noqa: E402
import worktrees  # noqa: E402
from worktrees import Refusal, git  # noqa: E402


def running_runs(experiment):
    running = []
    for path in sorted(glob.glob(os.path.join(experiment, "runs", "*", "run.json"))):
        try:
            with open(path, encoding="utf-8") as handle:
                if json.load(handle).get("status") == "running":
                    running.append(os.path.basename(os.path.dirname(path)))
        except (OSError, ValueError):
            continue
    return running


def describe_claim(project, name):
    held = claim.read_claim(project, name)
    if held is None:
        return "none"
    hours = claim.age_hours(held)
    stale = "" if claim.is_fresh(held) else ", stale"
    return "{} ({:.1f} h ago{})".format(held.get("by"), hours, stale)


def worktree_block(project, target, name, path, branch):
    experiment = os.path.join(path, "experiments", name)
    state = worktrees.read(os.path.join(experiment, "STATE.md"))
    readme = worktrees.read(os.path.join(experiment, "README.md"))
    counted, counts = git(path, "rev-list", "--left-right", "--count", "{}...HEAD".format(target))
    behind, ahead = counts.split() if counted and len(counts.split()) == 2 else ("?", "?")
    uncommitted = len(git(path, "status", "--porcelain", "--untracked-files=all")[1].splitlines())
    running = running_runs(experiment)
    lines = [
        name,
        "  branch:      {} ({} behind {}, {} ahead)".format(branch or "detached", behind, target, ahead),
        "  status:      {}   phase: {}".format(
            worktrees.field(worktrees.STATUS, readme) or "?", worktrees.field(worktrees.PHASE, state) or "?"
        ),
        "  next step:   {}".format(worktrees.next_step(state) or "?"),
        "  uncommitted: {} file(s)".format(uncommitted),
        "  running:     {}".format(", ".join(running) if running else "none"),
        "  claimed by:  {}".format(describe_claim(project, name)),
    ]
    return "\n".join(lines)


def status():
    project = worktrees.project_folder()
    target = worktrees.main_branch(project)
    changed = git(project, "status", "--porcelain", "--untracked-files=all")[1].splitlines()
    shared = [line[3:] for line in changed if worktrees.is_shared(line[3:].strip('"'))]
    blocks = ["project folder: {} on {}".format(project, target)]
    if shared:
        blocks[0] += "\n  shared files not committed: " + ", ".join(shared)
    waiting = later.summary(project)
    if waiting:
        blocks[0] += "\n  " + waiting
    found = worktrees.experiment_worktrees(project)
    if not found:
        blocks.append("No experiment has a worktree.")
    for name, path, branch in found:
        blocks.append(worktree_block(project, target, name, path, branch))
    print("\n\n".join(blocks))
    return 0


def main():
    if len(sys.argv) > 1 and sys.argv[1] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    try:
        return status()
    except Refusal as refusal:
        print("status: {}".format(refusal), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
