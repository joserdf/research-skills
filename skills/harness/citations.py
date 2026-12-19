#!/usr/bin/env python3
"""Citations of the project: the BibTeX entry of each literature note.

A paper can be cited only once it has a note, that is once it was read in full
(the ingest skill). The note ends its Reference section with one BibTeX entry
in a ```bibtex block. The key of the entry is the name of the note, so
\\cite{2024-silva-docking} cites literature/notes/2024-silva-docking.md, and the
entry has a doi field, or an eprint (arXiv) or url field when the paper has no
DOI. A references.bib is never written by hand: it is made from the notes.

The report and paper skills use this module. Called alone, it writes the
bibliography of some LaTeX files:

    python3 .agents/skills/harness/citations.py OUT.bib FILE.tex [FILE.tex ...]

It looks for the notes in literature/notes/ of the checkout that holds the
first file and, for a worktree, also of the main checkout. The exit code is 1
when a cited key has no usable entry, and nothing is written then.
"""

import os
import re
import subprocess
import sys

BLOCK = re.compile(r"```bibtex[ \t]*\n(.*?)\n```", flags=re.DOTALL)
ENTRY = re.compile(r"@([A-Za-z]+)\s*\{\s*([^,\s]+)\s*,")
IDENTIFIER = re.compile(r"\b(doi|eprint|url)\s*=\s*[{\"]\s*[^\s}\"]", flags=re.IGNORECASE)
CITE = re.compile(r"\\[A-Za-z]*cite[A-Za-z]*\*?(?:\[[^\]]*\]){0,2}\{([^}]*)\}")
COMMENT = re.compile(r"(?<!\\)%.*")


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def entry_of(name, text):
    """The BibTeX entry of a note, and the problems of its block.

    The entry is None when the note has no block, which is not a problem by
    itself: notes written before citations existed have none. A block that is
    there must hold one entry, keyed by the name of the note, with an
    identifier.
    """
    blocks = BLOCK.findall(text)
    if not blocks:
        return None, []
    if len(blocks) > 1:
        return None, ["{}.md: there must be one ```bibtex block, not {}.".format(name, len(blocks))]
    entry = blocks[0].strip()
    found = ENTRY.findall(entry)
    if len(found) != 1:
        return None, ["{}.md: the ```bibtex block must hold exactly one entry.".format(name)]
    problems = []
    if found[0][1] != name:
        problems.append("{}.md: the BibTeX key is '{}'; it must be the name of the note, '{}'.".format(
            name, found[0][1], name))
    if not IDENTIFIER.search(entry):
        problems.append("{}.md: the BibTeX entry needs a doi field, or eprint or url when the paper has no DOI.".format(name))
    return (None if problems else entry), problems


def cited_keys(text):
    """The keys cited in a LaTeX text, in the order of their first citation, comments left out."""
    keys = []
    for group in CITE.findall(COMMENT.sub("", text)):
        for key in group.split(","):
            key = key.strip()
            if key and key not in keys:
                keys.append(key)
    return keys


def checkout_roots(folder):
    """The top folder of the checkout that holds a folder and, for a worktree, the main checkout's too."""
    roots = []
    for command in (("rev-parse", "--show-toplevel"), ("worktree", "list", "--porcelain")):
        try:
            output = subprocess.check_output(("git", "-C", folder) + command, stderr=subprocess.DEVNULL)
        except (subprocess.CalledProcessError, OSError):
            continue
        line = output.decode("utf-8").splitlines()[0] if output else ""
        root = line[len("worktree "):] if line.startswith("worktree ") else line
        if root and os.path.realpath(root) not in roots:
            roots.append(os.path.realpath(root))
    return roots


def notes_folders(roots):
    return [os.path.join(root, "literature", "notes") for root in roots]


def bibliography(keys, folders):
    """The text of a .bib file with the entry of each key, and the problems that stop it."""
    entries, problems = [], []
    for key in keys:
        path = next((os.path.join(folder, key + ".md") for folder in folders
                     if os.path.isfile(os.path.join(folder, key + ".md"))), None)
        if path is None:
            problems.append("\\cite{{{}}}: there is no note literature/notes/{}.md. Cite only papers with a note "
                            "(the ingest skill).".format(key, key))
            continue
        entry, found = entry_of(key, read(path))
        if found:
            problems += found
        elif entry is None:
            problems.append("\\cite{{{}}}: the note has no ```bibtex block under Reference. Add its entry first."
                            .format(key))
        else:
            entries.append(entry)
    return "\n\n".join(entries) + ("\n" if entries else ""), problems


def main(arguments):
    if len(arguments) < 2:
        print((__doc__ or "").strip(), file=sys.stderr)
        return 2
    out, sources = arguments[0], arguments[1:]
    keys = []
    for source in sources:
        try:
            text = read(source)
        except OSError as error:
            print("citations: cannot read {}: {}".format(source, error.strerror), file=sys.stderr)
            return 2
        keys += [key for key in cited_keys(text) if key not in keys]
    roots = checkout_roots(os.path.dirname(os.path.abspath(sources[0])))
    text, problems = bibliography(keys, notes_folders(roots))
    if problems:
        print("citations: nothing written. Fix these first:", file=sys.stderr)
        for problem in problems:
            print("  - " + problem, file=sys.stderr)
        return 1
    with open(out, "w", encoding="utf-8") as handle:
        handle.write(text)
    print("citations: wrote {} with {} entries".format(out, len(keys)), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
