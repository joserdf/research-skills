#!/usr/bin/env python3
"""Merge the main branch into an experiment's branch, so that its worktree has the project's latest files.

    python3 ../../.agents/skills/harness/sync_worktree.py          (from inside the worktree)
    python3 .agents/skills/harness/sync_worktree.py <name>         (from anywhere in the project)

The main branch is the one the project folder is on. The script merges it into
the experiment's branch inside the worktree, and never rebases, so the commits
that runs were recorded at stay in the history. It brings in what other
sessions committed meanwhile: new literature notes, directions, lessons, and
the experiments they finished.

Sync before the plan is approved, before the report is written, and when the
experiment is finished (finish_experiment.py does it). The script refuses while
the worktree has uncommitted files. When the merge conflicts, it leaves the
merge in place and lists the files: resolve them in the worktree and commit,
or undo the merge with `git merge --abort`.
"""

import argparse
import os
import sys

sys.dont_write_bytecode = True  # no __pycache__ in the project's committed harness
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import worktrees  # noqa: E402
from worktrees import Refusal, git  # noqa: E402


class Conflict(Refusal):
    pass


def sync(project, name, path):
    """Merge the main branch into the worktree's branch. Return the number of commits it brought in."""
    target = worktrees.main_branch(project)
    uncommitted = git(path, "status", "--porcelain", "--untracked-files=all")[1]
    if uncommitted:
        raise Refusal("Commit these files in the worktree {} first:\n{}".format(path, uncommitted))
    behind = git(path, "rev-list", "--count", "HEAD.." + target)[1]
    if behind in ("", "0"):
        worktrees.copy_local(project, path)
        return 0
    merged, message = git(path, "merge", "--no-ff", "--no-edit", "-m", "Merge {} into {}".format(target, name), target)
    if not merged:
        conflicted = git(path, "diff", "--name-only", "--diff-filter=U")[1]
        raise Conflict(
            "Merging {0} into {1} conflicts in these files:\n{2}\nThe merge is left in place in {3}. Resolve the "
            "files and commit there, or undo it with `git merge --abort`.".format(
                target, name, "\n".join("  " + line for line in conflicted.splitlines()) or message, path
            )
        )
    worktrees.copy_local(project, path)  # after the merge, which brings the line that ignores it
    return int(behind)


def main():
    parser = argparse.ArgumentParser(description="Merge the main branch into an experiment's branch (never a rebase).")
    parser.add_argument("name", nargs="?", help="name of the experiment; by default the worktree around this folder")
    options = parser.parse_args()
    try:
        project = worktrees.project_folder()
        name, path, _ = worktrees.worktree_of(project, options.name)
        brought = sync(project, name, path)
        if brought:
            print("merged {} commit(s) of {} into {}".format(brought, worktrees.main_branch(project), name))
        else:
            print("{} already has every commit of {}".format(name, worktrees.main_branch(project)))
        return 0
    except Conflict as conflict:
        print("sync_worktree: {}".format(conflict), file=sys.stderr)
        return 1
    except Refusal as refusal:
        print("sync_worktree: {}".format(refusal), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
