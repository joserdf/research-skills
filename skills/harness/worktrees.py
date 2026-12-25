"""The project folder, its worktrees and the git calls that the parallel-work scripts share.

A project is one git repository. Its main checkout is the project folder, and
each experiment works in a worktree of its own, .worktrees/<name>/, on a branch
with the experiment's name. `git worktree list` always gives the main checkout
first, so every script finds the project folder from inside any worktree.

Files that every session shares (the literature notes, the directions, the
lessons, the roadmap, the papers) live only in the project folder, are written there, and
are committed there at once, so that a worktree gets them by merging the main
branch (sync_worktree.py).
"""

import os
import re
import subprocess
import time

WORKTREES = ".worktrees"
# Paths shared by every session, relative to the project folder. A folder ends in "/".
SHARED = ("literature/", "directions/", "LESSONS.md", "roadmap/", "brainstorms/", ".agents/proposals.md",
          ".agents/parked-ideas.md", ".agents/candidate-lessons.md", "papers/", "posters/",
          "slides/", ".gitmodules")
CLAIMS = os.path.join("research-skills", "claims")
STALE_HOURS = 12
STATUS = re.compile(r"(?m)^\*\*Status:\*\* *`(\w+)`")
PHASE = re.compile(r"(?m)^\*\*Phase:\*\* *`(\w+)`")
NEXT_STEP = re.compile(r"(?ms)^## Next step\s*\n(.*?)(?=^## |\Z)")
COMMENT = re.compile(r"(?s)<!--.*?-->")
LOCKED = "index.lock"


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
    return result.returncode == 0, (result.stdout + result.stderr).strip()


def git_retrying(folder, *arguments):
    """Run git, trying again for a few seconds while another session holds the index lock."""
    for wait in (0, 0.5, 1, 2, 4):
        time.sleep(wait)
        done, message = git(folder, *arguments)
        if done or LOCKED not in message:
            return done, message
    return done, message


def project_folder(folder=None):
    """The main checkout of the repository that holds a folder (the current one by default)."""
    found, listing = git(folder or os.getcwd(), "worktree", "list", "--porcelain")
    if not found:
        raise Refusal("This folder is not inside a git repository.")
    return os.path.realpath(listing.splitlines()[0][len("worktree "):])


def main_branch(project):
    """The branch the project folder is on."""
    on_a_branch, branch = git(project, "symbolic-ref", "--quiet", "--short", "HEAD")
    if not on_a_branch:
        raise Refusal("The project folder, {}, is not on a branch.".format(project))
    return branch


def experiment_worktrees(project):
    """(name, path, branch) of each worktree in .worktrees/, in name order."""
    _, listing = git(project, "worktree", "list", "--porcelain")
    found, path, branch = [], None, None
    for line in listing.splitlines() + [""]:
        if line.startswith("worktree "):
            path = os.path.realpath(line[len("worktree "):])
        elif line.startswith("branch "):
            branch = line[len("branch refs/heads/"):]
        elif not line and path:
            if os.path.dirname(path) == os.path.join(project, WORKTREES):
                found.append((os.path.basename(path), path, branch))
            path, branch = None, None
    return sorted(found)


def worktree_of(project, name=None):
    """The (name, path, branch) of an experiment's worktree: the named one, else the one around the current folder."""
    worktrees = experiment_worktrees(project)
    if name:
        for found in worktrees:
            if found[0] == name:
                return found
        raise Refusal("There is no worktree for the experiment {} in {}.".format(name, os.path.join(project, WORKTREES)))
    here = os.path.realpath(os.getcwd())
    for found in worktrees:
        if here == found[1] or here.startswith(found[1] + os.sep):
            return found
    raise Refusal("Name the experiment, or call this from inside its worktree.")


def copy_local(project, worktree):
    """Copy the project folder's AGENTS.local.md into a worktree where git ignores it. Return whether it was copied.

    The file is ignored, so a fresh checkout lacks it; OpenCode and Codex read only the worktree's own files."""
    source = os.path.join(project, "AGENTS.local.md")
    if not os.path.isfile(source) or not git(worktree, "check-ignore", "--quiet", "AGENTS.local.md")[0]:
        return False
    with open(source, encoding="utf-8") as handle:
        text = handle.read()
    with open(os.path.join(worktree, "AGENTS.local.md"), "w", encoding="utf-8") as handle:
        handle.write(text)
    return True


def is_shared(path):
    """Whether a path, relative to the project folder, is one of the shared files."""
    path = path.replace(os.sep, "/")
    return any(path.startswith(shared) if shared.endswith("/") else path == shared for shared in SHARED)


def claims_folder(project):
    """Where claims are kept: inside the repository's git folder, shared by every worktree and never committed."""
    _, common = git(project, "rev-parse", "--git-common-dir")
    return os.path.join(os.path.join(project, common) if not os.path.isabs(common) else common, CLAIMS)


def read(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read()
    except OSError:
        return ""


def field(pattern, text):
    found = pattern.search(text)
    return found.group(1) if found else None


def next_step(state):
    """The first line of text under Next step in STATE.md, without comments."""
    found = NEXT_STEP.search(state)
    if not found:
        return None
    lines = [line.strip() for line in COMMENT.sub("", found.group(1)).splitlines() if line.strip()]
    return lines[0] if lines else None
