#!/usr/bin/env python3
"""Say that a session works in the worktree of an experiment, and warn when another one does.

A session claims an experiment's worktree when it starts to work there:

    python3 .agents/skills/harness/claim.py <name> --by "<who: agent, skill, date>"

A claim is a warning, never a lock. When another label claimed the worktree in
the last 12 hours, the script prints who and when on stderr, takes the claim
anyway and exits 0: tell the user, who decides whether both sessions go on.
The same label claims again without a warning. `--release` drops the claim, and
finish_experiment.py drops it when the worktree is removed. status.py shows the
claims. They are kept in the repository's git folder, which every worktree
shares and git never commits.
"""

import argparse
import datetime
import json
import os
import socket
import sys

sys.dont_write_bytecode = True  # no __pycache__ in the project's committed harness
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import worktrees  # noqa: E402
from worktrees import Refusal  # noqa: E402

FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def now():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0, tzinfo=None)


def read_claim(project, name):
    """The claim on a worktree, or None."""
    path = os.path.join(worktrees.claims_folder(project), name + ".json")
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


def age_hours(claim):
    try:
        return (now() - datetime.datetime.strptime(claim["at"], FORMAT)).total_seconds() / 3600
    except (KeyError, TypeError, ValueError):
        return float("inf")


def is_fresh(claim):
    return claim is not None and age_hours(claim) < worktrees.STALE_HOURS


def release(project, name):
    path = os.path.join(worktrees.claims_folder(project), name + ".json")
    if os.path.exists(path):
        os.remove(path)


def claim(name, by):
    if not by.strip():
        raise Refusal("Give a label that tells this session apart, such as \"claude execute 2026-01-31\".")
    project = worktrees.project_folder()
    worktrees.worktree_of(project, name)
    held = read_claim(project, name)
    if held is not None and is_fresh(held) and held.get("by") != by:
        print(
            "claim: warning: {} claimed {} {:.1f} hours ago (at {} UTC on {}). Another session may be working "
            "in this worktree. Tell the user before going on.".format(
                held.get("by"), name, age_hours(held), held.get("at"), held.get("host")
            ),
            file=sys.stderr,
        )
    folder = worktrees.claims_folder(project)
    os.makedirs(folder, exist_ok=True)
    record = {"by": by, "at": now().strftime(FORMAT), "host": socket.gethostname()}
    with open(os.path.join(folder, name + ".json"), "w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print("claimed {} for {}".format(name, by))
    return 0


def main():
    parser = argparse.ArgumentParser(description="Claim the worktree of an experiment for this session (a warning, never a lock).")
    parser.add_argument("name", help="name of the experiment, such as 2026-01-31-error-scaling")
    parser.add_argument("--by", help="a label that tells this session apart, such as \"claude execute 2026-01-31\"")
    parser.add_argument("--release", action="store_true", help="drop the claim")
    options = parser.parse_args()
    try:
        if options.release:
            project = worktrees.project_folder()
            release(project, options.name)
            print("released {}".format(options.name))
            return 0
        if options.by is None:
            parser.error("--by is needed to claim")
        return claim(options.name, options.by)
    except Refusal as refusal:
        print("claim: {}".format(refusal), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
