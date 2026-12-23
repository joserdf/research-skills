#!/usr/bin/env python3
"""Citations of the project: the BibTeX entry of each literature note.

A paper can be cited only once it has a note, that is once it was read in full
(the ingest skill). The note ends its Reference section with one BibTeX entry
in a ```bibtex block. The key of the entry is the name of the note, so
\\cite{2024-silva-docking} cites literature/notes/2024-silva-docking.md, and the
entry has a doi field, or an eprint (arXiv) or url field when the paper has no
DOI. A references.bib is never written by hand: it is made from the notes.

The experiment-report and paper skills use this module. Called alone, it writes the
bibliography of some LaTeX files:

    python3 .agents/skills/harness/citations.py OUT.bib FILE.tex [FILE.tex ...]

It looks for the notes in literature/notes/ of the checkout that holds the
first file and, for a worktree, also of the main checkout. The exit code is 1
when a cited key has no usable entry, and nothing is written then.

The Citations section of an experiment's PLAN.md names every baseline,
dataset, metric and software the experiment uses, one line each, with the
note that cites it or a no-citation reason the user approved:

    - dataset PDBbind v2020: 2017-wang-pdbbind
    - metric RMSD: none: a plain definition (approved by the user 2026-12-22)

Each entry must resolve (a note with a BibTeX entry) before execution. A
reproduction validates them before its paper is hidden:

    python3 .agents/skills/harness/citations.py attest

from the experiment folder writes CITATIONS.attest.json (the Citations
section's hash and each note's hash, no text). While the paper is hidden,
check_experiment.py checks the plan against that attestation and opens no
note; from the phase reporting on it validates the notes themselves.
Pattern credited to PaperOrchestra (arXiv 2604.05018, CC BY 4.0); no code
is taken from it.
"""

import datetime
import hashlib
import json
import os
import re
import subprocess
import sys

sys.dont_write_bytecode = True  # no __pycache__ in the project's committed harness
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

BLOCK = re.compile(r"```bibtex[ \t]*\n(.*?)\n```", flags=re.DOTALL)
ENTRY = re.compile(r"@([A-Za-z]+)\s*\{\s*([^,\s]+)\s*,")
IDENTIFIER = re.compile(r"\b(doi|eprint|url)\s*=\s*[{\"]\s*[^\s}\"]", flags=re.IGNORECASE)
CITE = re.compile(r"\\[A-Za-z]*cite[A-Za-z]*\*?(?:\[[^\]]*\]){0,2}\{([^}]*)\}")
COMMENT = re.compile(r"(?<!\\)%.*")
TYPES = ("baseline", "dataset", "metric", "software")
ENTITY = re.compile(r"^- +([a-z]+) +(.+?): +(.+?)\s*$")
NONE = re.compile(r"^none: +(\S.*?) +\(approved by the user (\d{4}-\d{2}-\d{2})\)$")
KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
SECTION = re.compile(r"(?ms)^## +Citations[ \t]*\n(.*?)(?=^## |\Z)")
HTML_COMMENT = re.compile(r"(?s)<!--.*?-->")
ATTESTATION = "CITATIONS.attest.json"
FORM = ("'- <type> <name>: <note key>' or '- <type> <name>: none: <why> (approved by the user YYYY-MM-DD)', "
        "with a type of: " + ", ".join(TYPES))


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


def plan_section(plan):
    """The text of the Citations section of a plan, without comments, or None when the plan has none."""
    found = SECTION.search(plan or "")
    return HTML_COMMENT.sub("", found.group(1)).strip() if found else None


def plan_entities(plan):
    """The entries of the Citations section of a plan, and the problems of its form.

    Each entry is a dict with type, name, and either key or reason and date.
    """
    text = plan_section(plan)
    if text is None:
        return [], ["PLAN.md has no Citations section."]
    if not text:
        return [], ["PLAN.md: the section 'Citations' is empty."]
    if text in ("None", "None."):
        return [], []
    entities, problems, seen = [], [], set()
    for line in text.splitlines():
        if not line.strip():
            continue
        found = ENTITY.match(line.strip())
        short = line.strip() if len(line.strip()) <= 70 else line.strip()[:67] + "..."
        if not found or found.group(1) not in TYPES:
            problems.append("PLAN.md: Citations: '{}' must read {}; or the section reads None.".format(short, FORM))
            continue
        kind, name, value = found.groups()
        if (kind, name.lower()) in seen:
            problems.append("PLAN.md: Citations: {} '{}' is listed twice.".format(kind, name))
            continue
        seen.add((kind, name.lower()))
        refused = NONE.match(value)
        if refused:
            entities.append({"type": kind, "name": name, "key": None, "reason": refused.group(1),
                             "date": refused.group(2)})
        elif value.lower().startswith("none"):
            problems.append("PLAN.md: Citations: {} '{}' gives no citation; it needs "
                            "'none: <why> (approved by the user YYYY-MM-DD)'.".format(kind, name))
        elif KEY.match(value):
            entities.append({"type": kind, "name": name, "key": value, "reason": None, "date": None})
        else:
            problems.append("PLAN.md: Citations: '{}' must read {}.".format(short, FORM))
    return entities, problems


def note_problem(key, folders):
    """Why a key does not resolve to a literature note with a BibTeX entry, or None."""
    path = next((os.path.join(folder, key + ".md") for folder in folders
                 if os.path.isfile(os.path.join(folder, key + ".md"))), None)
    if path is None:
        return "there is no note literature/notes/{}.md (the ingest skill)".format(key)
    entry, found = entry_of(key, read(path))
    if found:
        return "; ".join(found)
    if entry is None:
        return "the note literature/notes/{}.md has no ```bibtex block under Reference".format(key)
    return None


def note_path(key, folders):
    return next((os.path.join(folder, key + ".md") for folder in folders
                 if os.path.isfile(os.path.join(folder, key + ".md"))), None)


def sha256_of(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def section_hash(plan):
    return hashlib.sha256((plan_section(plan) or "").encode("utf-8")).hexdigest()


def read_attestation(folder):
    """The attestation of an experiment folder, or None when there is none; a ValueError when it is malformed."""
    path = os.path.join(folder, ATTESTATION)
    if not os.path.lexists(path):
        return None
    if os.path.islink(path):
        raise ValueError("{} must not be a symlink.".format(ATTESTATION))
    try:
        data = json.loads(read(path))
    except (OSError, ValueError):
        raise ValueError("{} cannot be read as JSON.".format(ATTESTATION))
    notes = data.get("notes") if isinstance(data, dict) else None
    if (not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("citations"), str)
            or not isinstance(notes, dict) or not all(isinstance(key, str) and isinstance(value, str)
                                                       for key, value in notes.items())):
        raise ValueError("{} needs version 1, the Citations hash and a notes object.".format(ATTESTATION))
    return data


def hidden(folder):
    """Whether the experiment's paper is hidden from its executor (reproduction.py hide)."""
    import vault
    import worktrees
    try:
        project = worktrees.project_folder(folder)
    except worktrees.Refusal:
        return False
    return os.path.basename(os.path.realpath(folder)) in vault.settings(project).get("hidden", {})


def attested_problems(plan, data):
    """The Citations of a plan against an attestation, without opening a note."""
    if data["citations"] != section_hash(plan):
        return ["PLAN.md: the Citations section differs from the one {} validated. Restore it: while the paper is "
                "hidden the entries cannot be validated again.".format(ATTESTATION)]
    entities = plan_entities(plan)[0]
    missing = [entity["key"] for entity in entities if entity["key"] and entity["key"] not in data["notes"]]
    if missing:
        return ["{} does not cover {}.".format(ATTESTATION, ", ".join(missing))]
    return []


def plan_problems(folder, plan, phase, reproduction=False):
    """(problems, warnings) of the Citations of a plan at a phase.

    The form is checked at every phase; the entries resolve from the phase
    executing on. While the paper is hidden (executing, verifying), a
    reproduction is checked against its attestation and no note is opened.
    """
    entities, problems = plan_entities(plan)
    if problems or phase not in ("executing", "verifying", "reporting", "closed"):
        return problems, []
    try:
        data = read_attestation(folder)
    except ValueError as error:
        return [str(error)], []
    if phase in ("executing", "verifying") and (reproduction or data is not None):
        if data is None:
            return ["This reproduction has no {}. Before its paper is hidden, the planning session validates the "
                    "Citations with citations.py attest.".format(ATTESTATION)], []
        return attested_problems(plan, data), []
    folders = notes_folders(checkout_roots(folder))
    warnings = []
    for entity in entities:
        if not entity["key"]:
            continue
        problem = note_problem(entity["key"], folders)
        if problem:
            problems.append("PLAN.md: Citations: {} '{}': {}. Resolve every entry before execution: a note with "
                            "its BibTeX entry, or a no-citation reason the user approves.".format(
                                entity["type"], entity["name"], problem))
        elif data is not None and entity["key"] in data["notes"] and \
                sha256_of(note_path(entity["key"], folders)) != data["notes"][entity["key"]]:
            warnings.append("literature/notes/{}.md changed after {}; it still resolves.".format(
                entity["key"], ATTESTATION))
    return problems, warnings


def attest(folder):
    """Validate the Citations of the experiment in a folder and write its attestation. Returns its path."""
    plan_path = os.path.join(folder, "PLAN.md")
    if not os.path.isfile(plan_path):
        raise ValueError("Call this from inside an experiment folder, experiments/<name>/.")
    if hidden(folder):
        raise ValueError("The paper of this experiment is hidden; attest before reproduction.py hide.")
    plan = read(plan_path)
    entities, problems = plan_entities(plan)
    folders = notes_folders(checkout_roots(folder))
    for entity in entities:
        if entity["key"]:
            problem = note_problem(entity["key"], folders)
            if problem:
                problems.append("{} '{}': {}.".format(entity["type"], entity["name"], problem))
    if problems:
        raise ValueError("nothing written. Fix these first:\n  - " + "\n  - ".join(problems))
    notes = dict((entity["key"], sha256_of(note_path(entity["key"], folders)))
                 for entity in entities if entity["key"])
    data = {"version": 1, "date": datetime.date.today().isoformat(), "citations": section_hash(plan), "notes": notes}
    path = os.path.join(folder, ATTESTATION)
    if os.path.islink(path):
        raise ValueError("{} must not be a symlink.".format(ATTESTATION))
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(data, indent=2, sort_keys=True) + "\n")
    return path


def main(arguments):
    if arguments[:1] == ["attest"]:
        try:
            path = attest(os.getcwd())
        except ValueError as error:
            print("citations: " + str(error), file=sys.stderr)
            return 1
        print("citations: wrote " + path, file=sys.stderr)
        return 0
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
