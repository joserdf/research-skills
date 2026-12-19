#!/usr/bin/env python3
"""List the literature notes of the project, one line for each.

Call it from anywhere in the project, by the path of this file:

    python3 .agents/skills/harness/list_notes.py

The notes are those of the project folder, also when it is called from a
worktree, whose copy of them may be older.

It prints the name of each note in literature/notes/ and the first sentence of
its Takeaway section. The list is made from the notes each time, so there is no
index file to keep current.

It also checks the form of each note: a name that reads
<year>-<first author>-<slug>.md, a title line, the headings of
literature-template/NOTE.md, which is beside this script, in the same order,
and no empty section, and a ```bibtex block under Reference that citations.py
accepts. It lists every problem it finds, and the exit code is then 1. A note
without a ```bibtex block is listed as a warning only: such a note cannot be
cited until its entry is added.
"""

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True  # no __pycache__ in the project's committed harness
sys.path.insert(0, HERE)
import citations  # noqa: E402  (beside this script)
import worktrees  # noqa: E402

TEMPLATE = os.path.join(HERE, "literature-template", "NOTE.md")
PROJECT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
NAME = re.compile(r"[0-9]{4}(-[a-z0-9]+){2,}\.md$")
HEADING = re.compile(r"^## +(.+?)\s*$", flags=re.MULTILINE)
COMMENT = re.compile(r"<!--.*?-->", flags=re.DOTALL)
FIRST_SENTENCE = re.compile(r"(.+?[.!?])(\s|$)")
SHOWN = "Takeaway"


def notes_folder():
    """literature/notes/ of the project folder, also when this script is called in a worktree."""
    try:
        project = worktrees.project_folder(PROJECT)
    except worktrees.Refusal:
        project = PROJECT
    return os.path.join(project, "literature", "notes")


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def sections_of(text):
    """The text under each '## ' heading, without comments, in the order of the file."""
    pieces = HEADING.split(COMMENT.sub("", text))
    return list(zip(pieces[1::2], (piece.strip() for piece in pieces[2::2])))


def form_problems(name, text, template):
    """Compare the name, the title line, the headings and the sections of a note with the template."""
    problems = []
    if not NAME.match(name):
        problems.append("{}: the name must read <year>-<first author>-<slug>.md, in lowercase.".format(name))
    title = text.split("\n", 1)[0]
    if not title.startswith("# ") or title[2:].strip() in ("", "TITLE"):
        problems.append("{}: the first line must read '# <title of the paper>'.".format(name))
    expected = [heading for heading, content in sections_of(template)]
    found = sections_of(text)
    if [heading for heading, content in found] != expected:
        message = "{}: the headings must be exactly these, in this order: {}. Found: {}."
        listed = "; ".join(heading for heading, content in found) or "none"
        problems.append(message.format(name, "; ".join(expected), listed))
    for heading, content in found:
        if not content:
            problems.append("{}: the section '{}' is empty.".format(name, heading))
    return problems


def first_sentence(text):
    """The text up to the first full stop, question mark or exclamation mark that ends a word."""
    text = " ".join(text.split())
    found = FIRST_SENTENCE.match(text)
    return found.group(1) if found else text


def main():
    notes = notes_folder()
    names = sorted(name for name in os.listdir(notes) if name.endswith(".md")) if os.path.isdir(notes) else []
    template = read(TEMPLATE)
    problems, uncitable = [], []
    for name in names:
        text = read(os.path.join(notes, name))
        problems += form_problems(name, text, template)
        entry, found = citations.entry_of(name[:-3], text)
        problems += found
        if entry is None and not found:
            uncitable.append(name[:-3])
        print("{}: {}".format(name[:-3], first_sentence(dict(sections_of(text)).get(SHOWN, ""))))
    if uncitable:
        print("list_notes: warning: no ```bibtex block, so these cannot be cited yet: {}.".format(
            ", ".join(uncitable)), file=sys.stderr)
    if not problems:
        return 0
    print("list_notes: these notes do not have the agreed form:", file=sys.stderr)
    for problem in problems:
        print("  - " + problem, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
