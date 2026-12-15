#!/usr/bin/env python3
"""Write the files every session shares in the project folder, and commit them at once.

The literature notes and searches, the directions, LESSONS.md, the roadmap questions, the brainstorms,
.agents/proposals.md and the papers (with .gitmodules, for a paper kept on Overleaf) are shared by every session, also by those that work in the worktree of an
experiment. They live in the project folder, the main checkout, and are written
and committed only there, so that two sessions never hold different copies.

    python3 .agents/skills/harness/shared.py where literature/notes/2024-silva-docking.md
    python3 .agents/skills/harness/shared.py commit -m "Add the note 2024-silva-docking" literature/notes/2024-silva-docking.md

`where` prints the path of a shared file in the project folder: write the file
there. `commit` commits the files named, and only them, in the project folder,
whatever else is staged or changed there; it tries again for a few seconds while
another session commits. Paths are relative to the project folder. A worktree
gets the new commits when the main branch is merged into it (sync_worktree.py).
"""

import argparse
import os
import sys

sys.dont_write_bytecode = True  # no __pycache__ in the project's committed harness
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import worktrees  # noqa: E402
from worktrees import Refusal, git, git_retrying  # noqa: E402


def checked(paths):
    """The paths as given, after checking that each one is shared and stays inside the project folder."""
    wrong = [path for path in paths if os.path.isabs(path) or ".." in path.split("/") or not worktrees.is_shared(path)]
    if wrong:
        raise Refusal(
            "These are not shared files: {}. Shared files are {}, relative to the project folder. "
            "Commit other files where you work.".format(", ".join(wrong), ", ".join(worktrees.SHARED))
        )
    return paths


def where(path):
    project = worktrees.project_folder()
    print(os.path.join(project, checked([path])[0]))
    return 0


def commit(message, paths):
    project = worktrees.project_folder()
    checked(paths)
    worktrees.main_branch(project)
    if os.path.exists(os.path.join(project, ".git", "MERGE_HEAD")):
        raise Refusal("The project folder is in the middle of a merge. Finish or abort it first.")
    missing = [path for path in paths if not os.path.exists(os.path.join(project, path)) and not git(project, "ls-files", "--error-unmatch", "--", path)[0]]
    if missing:
        raise Refusal("These files are not in the project folder, {}: {}. Write them there.".format(project, ", ".join(missing)))
    added, output = git_retrying(project, "add", "-A", "--", *paths)
    if not added:
        raise Refusal("git could not add the files:\n" + output)
    changed = git(project, "diff", "--cached", "--name-only", "--", *paths)[1]
    if not changed:
        print("shared: nothing to commit, the files are as committed.")
        return 0
    done, output = git_retrying(project, "commit", "--quiet", "-m", message, "--only", "--", *paths)
    if not done:
        raise Refusal("git could not commit the files:\n" + output)
    print("{} {}".format(git(project, "rev-parse", "--short", "HEAD")[1], message))
    return 0


def main():
    parser = argparse.ArgumentParser(description="Write and commit the shared files of the project in the project folder.")
    commands = parser.add_subparsers(dest="command")
    found = commands.add_parser("where", help="print the path of a shared file in the project folder")
    found.add_argument("path", help="path relative to the project folder, such as literature/notes/<note>.md")
    committing = commands.add_parser("commit", help="commit shared files in the project folder, and only them")
    committing.add_argument("-m", "--message", required=True)
    committing.add_argument("paths", nargs="+", help="paths relative to the project folder")
    options = parser.parse_args()
    try:
        if options.command == "where":
            return where(options.path)
        if options.command == "commit":
            return commit(options.message, options.paths)
        parser.print_help()
        return 2
    except Refusal as refusal:
        print("shared: {}".format(refusal), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
