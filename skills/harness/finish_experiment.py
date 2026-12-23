#!/usr/bin/env python3
"""Finish an experiment: merge its branch and remove its worktree.

Call it from the project folder:

    python3 .agents/skills/harness/finish_experiment.py <name>

<name> is the name of the experiment's folder, which is also the name of its
branch and of its worktree in .worktrees/. The script merges the branch into
the branch the project folder is on, always with a merge commit. It then
removes the worktree and deletes the branch. The outputs of the runs are not in
the worktree, so they stay where they are, in outputs/<name>/ of the project
folder. The leftovers that the lines of setup/gitignore make git ignore, such
as a build folder, are deleted with the worktree.

It refuses while the worktree has uncommitted files, while the status in the
experiment's README.md is neither finished nor abandoned, while a run is
recorded as running, when the history of the branch has lost the commit that a
run names, while a run keeps an outputs folder of its own inside the worktree,
while the worktree holds a file that git ignores for another reason, which may
be worth keeping, and while the experiment does not pass check_experiment.py.

Before it merges, it merges the main branch into the experiment's branch inside
the worktree (sync_worktree.py), so the experiment is checked as it will land.
When that merge conflicts, it is left in place in the worktree to resolve and
commit there. It does not resolve conflicts: when the merge into the main
branch fails, it undoes that merge and says so. It drops the session's claim
on the worktree (claim.py).
"""

import argparse
import glob
import json
import os
import re
import subprocess
import sys

sys.dont_write_bytecode = True  # no __pycache__ in the project's committed harness
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import claim  # noqa: E402
import direction  # noqa: E402
import sync_worktree  # noqa: E402
import worktrees  # noqa: E402

STATUS = re.compile(r"^\*\*Status:\*\* `(\w+)`", flags=re.MULTILINE)
VERBS = {"finished": "Finish", "abandoned": "Abandon"}
WORKTREES = ".worktrees"
LEFTOVERS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "setup", "gitignore")
SHOWN = 20


class Refusal(Exception):
    pass


def git(folder, *arguments):
    """Run git in a folder. Return whether it succeeded and what it printed."""
    result = subprocess.run(
        ("git", "-C", folder) + arguments,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        universal_newlines=True,
    )
    return result.returncode == 0, (result.stdout + result.stderr).rstrip()


def find_project_folder():
    found, listing = git(os.getcwd(), "worktree", "list", "--porcelain")
    if not found:
        raise Refusal("This folder is not inside a git repository.")
    return listing.splitlines()[0][len("worktree ") :]


def read_status(readme):
    try:
        with open(readme, encoding="utf-8") as handle:
            found = STATUS.search(handle.read())
    except OSError:
        return None
    return found.group(1) if found else None


def read_records(experiment_folder):
    """The record of each run of the experiment, by the name of the run."""
    records = {}
    for path in sorted(glob.glob(os.path.join(experiment_folder, "runs", "*", "run.json"))):
        try:
            with open(path, encoding="utf-8") as handle:
                records[os.path.basename(os.path.dirname(path))] = json.load(handle)
        except ValueError:
            raise Refusal("This run record cannot be read: " + path)
    return records


def form_problems(experiment_folder):
    checker = os.path.join(os.path.dirname(os.path.abspath(__file__)), "check_experiment.py")
    result = subprocess.run(
        [sys.executable, checker],
        cwd=experiment_folder,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        universal_newlines=True,
    )
    if result.returncode == 0 and result.stderr:
        sys.stderr.write(result.stderr)
    return result.stderr.strip() if result.returncode != 0 else ""


def has_commit(worktree, record):
    commit = record.get("code", {}).get("commit") or "none"
    return git(worktree, "merge-base", "--is-ancestor", commit, "HEAD")[0]


def outputs_inside(worktree):
    """The outputs folders that are not links to the shared folder, so removing the worktree would delete them."""
    pattern = os.path.join(worktree, "experiments", "*", "runs", "*", "outputs")
    return [os.path.relpath(path, worktree) for path in sorted(glob.glob(pattern)) if not os.path.islink(path)]


def ignored_to_keep(worktree):
    """The files that git ignores in the worktree for a reason that the lines of setup/gitignore do not give."""
    with open(LEFTOVERS, encoding="utf-8") as handle:
        leftovers = set(line.strip() for line in handle if line.strip())
    options = {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE, "universal_newlines": True}
    listing = ("git", "-C", worktree, "ls-files", "-z", "--others", "--ignored", "--exclude-standard")
    listed = subprocess.run(listing, **options)
    paths = [path for path in listed.stdout.split("\0") if path]
    if not paths:
        return []
    asked = ("git", "-C", worktree, "check-ignore", "-z", "--verbose", "--non-matching", "--stdin")
    fields = subprocess.run(asked, input="\0".join(paths) + "\0", **options).stdout.split("\0")
    return sorted(path for pattern, path in zip(fields[2::4], fields[3::4]) if pattern.strip() not in leftovers)


def check(project, worktree, name):
    """Refuse unless the experiment can be finished. Return its status."""
    if not os.path.isdir(worktree):
        raise Refusal("There is no worktree for the experiment {}.".format(name))
    here = os.path.realpath(os.getcwd()) + os.sep
    if here.startswith(os.path.realpath(worktree) + os.sep):
        raise Refusal("Call this from the project folder, {}, because the worktree will be removed.".format(project))
    if git(worktree, "rev-parse", "--abbrev-ref", "HEAD")[1] != name:
        raise Refusal("The worktree is not on the branch {}.".format(name))
    uncommitted = git(worktree, "status", "--porcelain", "--untracked-files=all")[1]
    if uncommitted:
        listing = "\n".join("  " + line[3:] for line in uncommitted.splitlines())
        raise Refusal("Commit these files in the worktree first:\n" + listing)
    status = read_status(os.path.join(worktree, "experiments", name, "README.md"))
    if status not in VERBS:
        message = "Set the status in the experiment's README.md to finished or abandoned first. It is {}."
        raise Refusal(message.format(status or "missing"))
    records = read_records(os.path.join(worktree, "experiments", name))
    running = [run for run, record in records.items() if record.get("status") == "running"]
    if running:
        message = "These runs are recorded as still running: {}\nMark a run that was killed outright with mark_dead.py."
        raise Refusal(message.format(", ".join(running)))
    lost = [run for run, record in records.items() if not has_commit(worktree, record)]
    if lost:
        message = "The history of the branch no longer has the commits that these runs name, as after a rebase: "
        raise Refusal(message + ", ".join(lost))
    inside = outputs_inside(worktree)
    if inside:
        message = (
            "These folders are inside the worktree and would be deleted with it. Move each one to "
            "outputs/<experiment>/<run>/ in the project folder first:\n"
        )
        raise Refusal(message + "\n".join("  " + path for path in inside))
    kept = ignored_to_keep(worktree)
    if kept:
        message = (
            "Git ignores these files in the worktree, and they would be deleted with it. Move the ones to keep "
            "to outputs/<experiment>/<run>/ in the project folder, delete the others, and call this again:\n"
        )
        more = ["  and {} more".format(len(kept) - SHOWN)] if len(kept) > SHOWN else []
        raise Refusal(message + "\n".join(["  " + path for path in kept[:SHOWN]] + more))
    problems = form_problems(os.path.join(worktree, "experiments", name))
    if problems:
        raise Refusal("The experiment cannot be finished as it is.\n" + problems)
    return status


def finish_experiment(name):
    project = find_project_folder()
    worktree = os.path.join(project, WORKTREES, name)
    status = check(project, worktree, name)
    on_a_branch, target = git(project, "symbolic-ref", "--quiet", "--short", "HEAD")
    if not on_a_branch:
        raise Refusal("The project folder is not on a branch.")
    try:
        brought = sync_worktree.sync(project, name, worktree)
    except worktrees.Refusal as refusal:
        raise Refusal(str(refusal))
    if brought:
        problems = form_problems(os.path.join(worktree, "experiments", name))
        if problems:
            raise Refusal("After merging {} into the branch, the experiment cannot be finished as it is.\n{}".format(target, problems))

    merged, message = git(project, "merge", "--no-ff", "-m", "{} experiment {}".format(VERBS[status], name), name)
    if not merged:
        git(project, "merge", "--abort")
        raise Refusal(
            "The merge into {0} failed, and the project folder is as it was:\n{1}\n"
            "If {0} and the experiment changed the same files, merge {0} into the branch inside the "
            "worktree, commit, and call this again.".format(target, message)
        )
    removed, message = git(project, "worktree", "remove", worktree)
    if not removed:
        raise Refusal("The merge is done, but git could not remove the worktree:\n" + message)
    claim.release(project, name)
    deleted, message = git(project, "branch", "-d", name)
    if not deleted:
        raise Refusal("The merge is done and the worktree is removed, but git could not delete the branch:\n" + message)
    print(os.path.join(project, "experiments", name))
    return 0


def reopen_experiment(name, user_words):
    """Reopen a closed, merged experiment in a new worktree, back at verifying."""
    project = find_project_folder()
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]*$", name):
        raise Refusal("'{}' is not an experiment name.".format(name))
    experiment = os.path.join(project, "experiments", name)
    worktree = os.path.join(project, WORKTREES, name)
    if not os.path.isdir(experiment):
        raise Refusal("There is no experiment {} in the project folder.".format(name))
    if os.path.lexists(worktree) or git(project, "rev-parse", "--verify", "--quiet", "refs/heads/" + name)[0]:
        raise Refusal("The experiment {} still has a worktree or a branch; it is not closed and merged.".format(name))
    try:
        state = open(os.path.join(experiment, "STATE.md"), encoding="utf-8").read()
    except OSError:
        state = ""
    phase = re.search(r"(?m)^\*\*Phase:\*\* `(\w+)`", state)
    if read_status(os.path.join(experiment, "README.md")) not in VERBS or not phase or phase.group(1) != "closed":
        raise Refusal("Only a closed experiment (status finished or abandoned, phase closed) is reopened.")
    try:
        user_words = direction.words(user_words)
    except direction.Refusal as refusal:
        raise Refusal(str(refusal))
    if git(project, "status", "--porcelain", "--", "experiments/" + name)[1]:
        raise Refusal("Commit or drop the changes to experiments/{} in the project folder first.".format(name))
    made, message = git(project, "worktree", "add", "--quiet", "-b", name, worktree, "HEAD")
    if not made:
        raise Refusal("git could not make the branch and the worktree:\n" + message)
    folder = os.path.join(worktree, "experiments", name)
    next_step = ("Amend PLAN.md (a dated amendment the user approves), obtain a fresh direction checkpoint, then "
                 "report and finish the experiment again.")
    try:
        direction.transition(folder, "verifying", next_step, apply=False)
        direction.reopen(folder, reason="Reopened after closing: " + user_words)
        direction.transition(folder, "verifying", next_step)
    except (OSError, ValueError, worktrees.Refusal) as error:
        raise Refusal("The worktree {} was made, but the reopening failed: {}".format(worktree, error))
    git(worktree, "add", "experiments/" + name)
    committed, message = git(worktree, "commit", "--quiet", "-m", "Reopen experiment {}: {}".format(name, user_words))
    if not committed:
        raise Refusal("The experiment was reopened in {}, but the commit failed:\n{}".format(worktree, message))
    print(worktree)
    return 0


def main():
    if sys.argv[1:2] == ["reopen"]:
        parser = argparse.ArgumentParser(prog="finish_experiment.py reopen",
                                         description="Reopen a closed, merged experiment in a new worktree.")
        parser.add_argument("name", help="name of the experiment's folder")
        parser.add_argument("--words", required=True, help="the user's words that approve the reopening")
        options = parser.parse_args(sys.argv[2:])
        try:
            return reopen_experiment(options.name, options.words)
        except Refusal as refusal:
            print("finish_experiment: {}".format(refusal), file=sys.stderr)
            return 2
    parser = argparse.ArgumentParser(description="Finish an experiment: merge its branch and remove its worktree.")
    parser.add_argument("name", help="name of the experiment's folder, such as 2026-01-31-error-scaling")
    options = parser.parse_args()
    try:
        return finish_experiment(options.name)
    except Refusal as refusal:
        print("finish_experiment: {}".format(refusal), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
