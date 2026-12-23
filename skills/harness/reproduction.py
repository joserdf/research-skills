#!/usr/bin/env python3
"""A reproduction of a paper: its ambiguity audit, the code's references to it, and the paper kept from the executor.

The `reproduce` skill plans the reproduction of a paper as an experiment.
AMBIGUITY.md, in the experiment folder, holds one entry per choice the
reproduction must make, A1, A2, ..., grouped by the ADR that settles them:

    ### A3. Learning-rate schedule
    - **Status:** partly
    - **Quote:** "the learning rate is decayed during training" (§4.1)
    - **Unclear:** the schedule and its steps
    - **Choice:** cosine decay to zero over all epochs
    - **Source:** ADR 0003; official code `train.py#L88` [FROM_OFFICIAL_CODE]

A status is `specified` (a quote and where it stands), `partly` (a quote,
what it leaves unclear, a choice and its source) or `unspecified` (a choice,
the alternatives and its source). A source names an ADR or a line of the
authors' code. `- **Code:** not in code: <why>` marks a choice no code makes.
The code cites each entry it follows as `[A3]`, best with where it stands in
the paper: `# [A3] §4.1`.

From inside the experiment folder:

    reproduction.py check [--code <folder>]... [--notes]   the audit, the code's references and the notes
    reproduction.py notes                                  write REPRODUCTION_NOTES.md from the audit
    reproduction.py hide <note name>                       deny the agents the paper, its text and its note
    reproduction.py unhide                                 at the phase reporting: lift that

check reads the code in the experiment folder, and in each --code folder,
outside runs/ and results/. It fails (exit 1) when an entry lacks what its
status needs, when a choice is neither cited by the code nor marked not in
code, when the code cites an entry the audit lacks, when the phase is
executing and the paper is not hidden, and, with --notes or when the file
exists, when REPRODUCTION_NOTES.md lacks a section or a choice. hide writes
deny rules for literature/sources/<name>* and literature/notes/<name>.md into
.claude/settings.json and opencode.json of the project folder and of the
experiment's worktree, and records them under "hidden" in
.agents/research.json; unhide, also run by vault.py reveal, removes them.
hide refuses until citations.py attest has validated the plan's Citations
(CITATIONS.attest.json), since the executor cannot open the notes later.
Exit 2 on a refusal.
"""

import argparse
import os
import re
import sys

sys.dont_write_bytecode = True  # no __pycache__ in the project's committed harness
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vault  # noqa: E402
import worktrees  # noqa: E402
from worktrees import Refusal  # noqa: E402

AUDIT = "AMBIGUITY.md"
NOTES = "REPRODUCTION_NOTES.md"
GROUPS = ["Data", "Method", "Parameters", "Software and hardware", "Evaluation"]
STATUSES = {
    "specified": ["Quote"],
    "partly": ["Quote", "Unclear", "Choice", "Source"],
    "unspecified": ["Choice", "Alternatives", "Source"],
}
NOTE_SECTIONS = ["Paper", "What this implements", "Verified against", "Unspecified choices",
                 "Known deviations", "Expected results", "Debugging tips", "Scope decisions", "References"]
LATER = "Filled at the phase reporting, after vault.py reveal."
FILLED_LATER = ["Verified against", "Expected results"]
HEADING = re.compile(r"^## +(.+?)\s*$")
ENTRY = re.compile(r"^### +A([0-9]+)\. +(\S.*?)\s*$")
FIELD = re.compile(r"^- \*\*([A-Za-z ]+):\*\* *(.*?)\s*$")
PLACE = re.compile(r"\(([^()]*[0-9A-Za-z§][^()]*)\)\s*$")
SOURCE = re.compile(r"ADR +[0-9]{4}|decisions/[0-9]{4}|#L[0-9]+")
CITED = re.compile(r"\[A([1-9][0-9]*)\]")
CODE = {".py", ".sh", ".bash", ".r", ".jl", ".c", ".h", ".cc", ".cpp", ".hpp", ".f", ".f90", ".m", ".ipynb",
        ".toml", ".yaml", ".yml", ".json", ".cfg", ".ini", ".in", ".mdp", ".conf", ".nf", ".smk", ".sql", ".tcl",
        ".js", ".ts", ".rs", ".go", ".java", ".jl"}
SKIP = {"runs", "results", ".git", "__pycache__", "decisions", "reviews", ".venv", "node_modules"}


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def write(path, text):
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


# The audit.

def parse(text):
    """The entries of AMBIGUITY.md, as dicts with number, title, group and fields, and the problems of its form."""
    entries, problems, group, entry, groups = [], [], None, None, []
    for line in vault.COMMENT.sub("", text).splitlines():
        heading, found, field = HEADING.match(line), ENTRY.match(line), FIELD.match(line)
        if heading:
            group, entry = heading.group(1), None
            groups.append(group)
            if group not in GROUPS:
                problems.append("'## {}' is not a group; the groups are {}.".format(group, ", ".join(GROUPS)))
        elif found:
            entry = {"number": int(found.group(1)), "title": found.group(2), "group": group, "fields": {}}
            entries.append(entry)
            if group is None:
                problems.append("A{} stands before any group.".format(entry["number"]))
        elif field and entry is not None:
            entry["fields"][field.group(1).strip()] = field.group(2)
    missing = [name for name in GROUPS if name not in groups]
    if missing:
        problems.append("{} lacks the groups {} (write 'None.' under one with no entry).".format(
            AUDIT, ", ".join(missing)))
    numbers = [entry["number"] for entry in entries]
    if numbers != list(range(1, len(numbers) + 1)):
        problems.append("The entries must be numbered A1, A2, ... in order; found {}.".format(
            ", ".join("A{}".format(number) for number in numbers) or "none"))
    for entry in entries:
        problems.extend(entry_problems(entry))
    return entries, problems


def entry_problems(entry):
    name, fields = "A{}".format(entry["number"]), entry["fields"]
    status = fields.get("Status", "")
    if status not in STATUSES:
        return ["{}: the status must be one of {}, not '{}'.".format(name, ", ".join(STATUSES), status)]
    problems = ["{} ({}) lacks {}.".format(name, status, wanted)
                for wanted in STATUSES[status] if not fields.get(wanted)]
    if fields.get("Quote") and not PLACE.search(fields["Quote"]):
        problems.append("{}: the quote must end with where it stands in the paper, as (§3.2) or (Table 2).".format(name))
    if fields.get("Source") and not SOURCE.search(fields["Source"]):
        problems.append("{}: the source must name an ADR (ADR 0003) or a line of the authors' code (file#L42).".format(name))
    if "FROM_OFFICIAL_CODE" in fields.get("Source", "") and not re.search(r"#L[0-9]+", fields["Source"]):
        problems.append("{}: a choice from the authors' code names its file and line (file#L42).".format(name))
    return problems


def chosen(entries):
    return [entry for entry in entries if entry["fields"].get("Status") in ("partly", "unspecified")]


def not_in_code(entry):
    return entry["fields"].get("Code", "").startswith("not in code:")


# The code's references.

def citations(folders):
    """{entry number: [file, ...]} over the code files under the folders."""
    found = {}
    for folder in folders:
        for root, names, files in os.walk(folder):
            names[:] = sorted(name for name in names if name not in SKIP)
            for name in sorted(files):
                if os.path.splitext(name)[1].lower() not in CODE:
                    continue
                path = os.path.join(root, name)
                try:
                    text = read(path)
                except (UnicodeDecodeError, OSError):
                    continue
                for number in set(int(cited) for cited in CITED.findall(text)):
                    found.setdefault(number, []).append(os.path.relpath(path, folders[0]))
    return found


def code_problems(entries, folders):
    found = citations(folders)
    known = set(entry["number"] for entry in entries)
    problems = ["The code cites A{}, which {} lacks: {}.".format(number, AUDIT, ", ".join(found[number]))
                for number in sorted(found) if number not in known]
    for entry in chosen(entries):
        cited = entry["number"] in found
        if not cited and not not_in_code(entry):
            problems.append("A{} ({}) is cited nowhere in the code; cite it as [A{}], or mark it "
                            "'- **Code:** not in code: <why>'.".format(entry["number"], entry["title"], entry["number"]))
    return problems


# REPRODUCTION_NOTES.md.

def sections(text):
    found, name = {}, None
    for line in text.splitlines():
        heading = HEADING.match(line)
        if heading:
            name = heading.group(1)
            found[name] = []
        elif name is not None:
            found[name].append(line)
    return dict((name, "\n".join(lines).strip()) for name, lines in found.items())


def notes_problems(text, entries, phase):
    found = sections(vault.COMMENT.sub("", text))
    problems = ["{} lacks the section '## {}'.".format(NOTES, name) for name in NOTE_SECTIONS if name not in found]
    table = found.get("Unspecified choices", "")
    for entry in chosen(entries):
        if not re.search(r"\|\s*A{}\s*\|".format(entry["number"]), table):
            problems.append("{}: Unspecified choices lacks A{}.".format(NOTES, entry["number"]))
    for name in NOTE_SECTIONS:
        body = found.get(name)
        if body is None:
            continue
        if not body:
            problems.append("{}: '## {}' is empty.".format(NOTES, name))
        elif phase in vault.REVEALED and name in FILLED_LATER and LATER in body:
            problems.append("{}: '## {}' still waits for the reporting; fill it from the paper and VALIDATION.md.".format(
                NOTES, name))
    return problems


def notes_text(entries, paper):
    rows = ["| Entry | Choice | Status | Source | Alternatives |", "|---|---|---|---|---|"]
    for entry in chosen(entries):
        fields = entry["fields"]
        rows.append("| A{} | {}: {} | {} | {} | {} |".format(
            entry["number"], entry["title"], fields.get("Choice", "").replace("|", "/"), fields["Status"],
            fields.get("Source", "").replace("|", "/"), fields.get("Alternatives", "-").replace("|", "/") or "-"))
    if len(rows) == 2:
        rows.append("| - | none: the paper specifies every choice | - | - | - |")
    parts = [
        "# Reproduction notes", "",
        "## Paper", "", "`{}`: <!-- title, authors, year, DOI or arXiv number -->".format(paper or "<note name>"), "",
        "## What this implements", "", "<!-- What the code reproduces, and what of the paper it leaves out. -->", "",
        "## Verified against", "", LATER, "",
        "## Unspecified choices", "", "From {}; each choice is cited in the code as [A<n>].".format(AUDIT), ""] + rows + [
        "",
        "## Known deviations", "", "<!-- Every place the code departs from the paper on purpose, and why. -->", "",
        "## Expected results", "", LATER, "",
        "## Debugging tips", "", "<!-- What went wrong while it was built, and how it showed. -->", "",
        "## Scope decisions", "", "<!-- What was left out, with the ADR that left it out. -->", "",
        "## References", "", "<!-- The paper, the authors' code (URL, licence, commit), and the papers it follows. -->", ""]
    return "\n".join(parts)


# Hiding the paper.

def locate():
    experiment = os.path.realpath(os.getcwd())
    if os.path.basename(os.path.dirname(experiment)) != "experiments" or not os.path.isfile("PLAN.md"):
        raise Refusal("Call this from inside an experiment folder, experiments/<name>/.")
    return experiment, worktrees.project_folder(experiment), os.path.dirname(os.path.dirname(experiment))


def phase_of(experiment):
    path = os.path.join(experiment, "STATE.md")
    found = re.search(r"(?m)^\*\*Phase:\*\* *`(\w+)`", read(path)) if os.path.isfile(path) else None
    return found.group(1) if found else None


def paper_of(experiment):
    path = os.path.join(experiment, AUDIT)
    found = re.search(r"(?m)^\*\*Paper:\*\* *`?literature/notes/([^`/\s]+)\.md", read(path)) if os.path.isfile(path) else None
    return found.group(1) if found else None


def hidden(project):
    return vault.settings(project).get("hidden", {})


def paper_paths(root, name):
    return [os.path.join(root, "literature", "sources", name) + "*",
            os.path.join(root, "literature", "notes", name + ".md")]


def apply_rules(roots, claude_rules, opencode_rules, add):
    def claude(found):
        deny = found.setdefault("permissions", {}).setdefault("deny", [])
        if add:
            deny.extend(rule for rule in claude_rules if rule not in deny)
        else:
            deny[:] = [rule for rule in deny if rule not in claude_rules]

    def opencode(found):
        found.setdefault("$schema", "https://opencode.ai/config.json")
        rules = found.setdefault("permissions", [])
        if add:
            rules.extend(rule for rule in opencode_rules if rule not in rules)
        else:
            rules[:] = [rule for rule in rules if rule not in opencode_rules]

    for root in roots:
        vault.merged_json(os.path.join(root, ".claude", "settings.json"), claude)
        vault.merged_json(os.path.join(root, "opencode.json"), opencode)


def hide(name):
    experiment, project, root = locate()
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]*$", name):
        raise Refusal("'{}' is not a note name, such as 2024-silva-docking.".format(name))
    if not os.path.isfile(os.path.join(project, "literature", "notes", name + ".md")):
        raise Refusal("The project has no note literature/notes/{}.md.".format(name))
    import citations  # the Citations are validated while the notes can still be read
    try:
        attested = citations.read_attestation(experiment)
    except ValueError as error:
        raise Refusal(str(error))
    plan = read(os.path.join(experiment, "PLAN.md"))
    if attested is None or citations.attested_problems(plan, attested) or citations.plan_entities(plan)[1]:
        raise Refusal("Validate the plan's Citations first, while the notes can be read: citations.py attest. "
                      "Hide the paper after that.")
    roots = sorted(set([project, root]))
    paths = [path for folder in roots for path in paper_paths(folder, name)]
    claude_rules = ["{}({})".format(tool, vault.claude_pattern(path)) for path in paths for tool in ("Read", "Edit")]
    opencode_rules = [{"action": action, "resource": vault.home_relative(path), "effect": "deny"}
                      for path in paths for action in ("read", "edit")]
    apply_rules(roots, claude_rules, opencode_rules, True)
    record = {"paper": name, "roots": [vault.home_relative(folder) for folder in roots],
              "claude": claude_rules, "opencode": opencode_rules}
    vault.merged_json(vault.settings_path(project),
                      lambda found: found.setdefault("hidden", {}).update({os.path.basename(experiment): record}))
    return paths


def unhide(experiment=None, project=None):
    """Lift the hiding of an experiment's paper; returns the paper's name, or None when nothing was hidden."""
    if experiment is None:
        experiment, project, _ = locate()
        if phase_of(experiment) not in vault.REVEALED:
            raise Refusal("The paper is shown again at the phase reporting, not before.")
    record = hidden(project).get(os.path.basename(experiment))
    if not record:
        return None
    roots = [os.path.realpath(os.path.expanduser(folder)) for folder in record["roots"]]
    apply_rules([folder for folder in roots if os.path.isdir(folder)], record["claude"], record["opencode"], False)
    vault.merged_json(vault.settings_path(project),
                      lambda found: found.get("hidden", {}).pop(os.path.basename(experiment), None))
    return record["paper"]


# check.

def check(folders, want_notes):
    experiment, project, _ = locate()
    if not os.path.isfile(os.path.join(experiment, AUDIT)):
        raise Refusal("This experiment has no {}; it is not a reproduction.".format(AUDIT))
    text = read(os.path.join(experiment, AUDIT))
    entries, problems = parse(text)
    if not paper_of(experiment):
        problems.append("{} lacks its '**Paper:** `literature/notes/<name>.md`' line.".format(AUDIT))
    if not re.search(r"(?m)^\*\*Authors' code:\*\* *\S", text):
        problems.append("{} lacks its \"**Authors' code:**\" line (URL, licence and commit, or 'none found: <where "
                        "looked>').".format(AUDIT))
    problems += code_problems(entries, [experiment] + [os.path.realpath(folder) for folder in folders])
    phase = phase_of(experiment)
    if phase in ("executing", "verifying") and os.path.basename(experiment) not in hidden(project):
        problems.append("The phase is {} and the paper is not hidden; run reproduction.py hide <note name>.".format(phase))
    notes = os.path.join(experiment, NOTES)
    if want_notes and not os.path.isfile(notes):
        problems.append("{} is missing; write it with reproduction.py notes.".format(NOTES))
    elif os.path.isfile(notes):
        problems += notes_problems(read(notes), entries, phase)
    return entries, problems


def main():
    parser = argparse.ArgumentParser(description="The ambiguity audit of a reproduction, and the paper kept hidden.")
    commands = parser.add_subparsers(dest="command")
    checking = commands.add_parser("check")
    checking.add_argument("--code", action="append", default=[])
    checking.add_argument("--notes", action="store_true")
    commands.add_parser("notes")
    hiding = commands.add_parser("hide")
    hiding.add_argument("name")
    commands.add_parser("unhide")
    options = parser.parse_args()
    if not options.command:
        parser.error("choose a command")
    try:
        if options.command == "check":
            entries, problems = check(options.code, options.notes)
            if problems:
                print("\n".join(problems), file=sys.stderr)
                return 1
            print("{} entries, {} choices; the audit, the code and the notes agree.".format(
                len(entries), len(chosen(entries))), file=sys.stderr)
        elif options.command == "notes":
            experiment = locate()[0]
            path = os.path.join(experiment, NOTES)
            if os.path.isfile(path):
                raise Refusal("{} exists; edit it instead.".format(NOTES))
            entries, problems = parse(read(os.path.join(experiment, AUDIT)))
            if problems:
                raise Refusal("fix {} first:\n{}".format(AUDIT, "\n".join(problems)))
            write(path, notes_text(entries, paper_of(experiment)))
            print(path)
        elif options.command == "hide":
            print("\n".join(hide(options.name)))
        else:
            paper = unhide()
            print("The paper {} is shown again.".format(paper) if paper else "Nothing was hidden.")
        return 0
    except Refusal as refusal:
        print("reproduction: {}".format(refusal), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
