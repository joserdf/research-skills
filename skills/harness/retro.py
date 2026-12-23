#!/usr/bin/env python3
"""Retros, lessons and proposals: what an experiment taught, kept where later work reads it.

Before an experiment is closed, finished or abandoned, the retro skill writes
its RETRO.md, from retro-template/RETRO.md. What it teaches beyond the
experiment goes to two shared files of the project folder: LESSONS.md, one
entry per lesson, which later plans and brainstorms read; and
.agents/proposals.md, one entry per change proposed to the skills or the
harness, which the user sends where they choose. Entries are never deleted:
a lesson is retired and a proposal is closed, each with a reason.

    python3 ../../.agents/skills/harness/retro.py new        (inside the experiment; prints the path and the next ids)
    python3 .agents/skills/harness/retro.py lessons [--all]  (the active lessons, most confirmed first)
    python3 .agents/skills/harness/retro.py consolidate      (a draft for the retro skill; applies nothing)
    python3 .agents/skills/harness/retro.py proposals [--all]
    python3 .agents/skills/harness/retro.py init             (initialize missing capture lists; commit nothing)
    python3 .agents/skills/harness/retro.py parked [--all]
    python3 .agents/skills/harness/retro.py later    (reading-queue entries captured by this experiment)
    python3 .agents/skills/harness/retro.py candidates [--all]
    python3 .agents/skills/harness/retro.py check            (inside an experiment, or in the project folder)

check lists the problems and exits with 1 when there are any: the form of
RETRO.md, of LESSONS.md and of .agents/proposals.md (fields, ids L1, L2, ...
and P1, P2, ... in order, statuses, an experiment that exists), and that the
Lessons and Proposals of RETRO.md name exactly the entries whose From is this
experiment. check_experiment.py requires a RETRO.md that passes once the phase
is closed. Both .agents/parked-ideas.md and .agents/candidate-lessons.md are
required, including upgrades; open entries from this experiment block closure.
Their strict grammar and promotion/routing checks live in capture.py.
Every lesson records its Evidence (a path and a quote, or 'unconfirmed: <why>'),
one Confirmed line per confirmation and, once retired, a Retirement and an
Approval; lessons.py checks them, counts distinct confirming experiments and
writes the consolidation draft. Malformed lessons fail check and closure; the
references a closing experiment wrote must verify.
"""

import argparse
import collections
import datetime
import os
import re
import sys

sys.dont_write_bytecode = True  # no __pycache__ in the project's committed harness
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import worktrees  # noqa: E402
import capture  # noqa: E402
import later  # noqa: E402
import lessons  # noqa: E402

TEMPLATES = os.path.join(HERE, "retro-template")
RETRO = "RETRO.md"
LESSONS = "LESSONS.md"
PROPOSALS = os.path.join(".agents", "proposals.md")
HEADING = re.compile(r"^## +(.+?)\s*$", flags=re.MULTILINE)
COMMENT = re.compile(r"<!--.*?-->", flags=re.DOTALL)
FIELD = re.compile(r"^\*\*([A-Za-z ]+):\*\* *(.*?)\s*$", flags=re.MULTILINE)
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}$")
SECTIONS = ["Outcome", "What worked", "What went wrong", "Surprises", "Lessons", "Proposals"]
NONE = ("none", "none.")
# kind -> (file, id letter, fields, how a status may start)
KINDS = collections.OrderedDict([
    ("lesson", (LESSONS, "L", ["Date", "From", "Lesson", "Applies when", "Evidence", "Status"], ("active", "retired: "))),
    ("proposal", (PROPOSALS, "P", ["Date", "From", "Concerns", "Proposal", "Status"],
                  ("open", "sent: ", "done: ", "dropped: "))),
])
OPEN = {"lesson": "active", "proposal": "open"}  # type: dict


class Refusal(Exception):
    pass


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def sections_of(text):
    pieces = HEADING.split(COMMENT.sub("", text))
    return list(zip(pieces[1::2], (piece.strip() for piece in pieces[2::2])))


def project_of(folder="."):
    """The project folder: the main checkout, or two levels up from an experiment outside git."""
    try:
        return worktrees.project_folder(os.path.abspath(folder))
    except worktrees.Refusal:
        return os.path.realpath(os.path.join(folder, "..", "..")) if in_experiment(folder) else os.path.realpath(folder)


def in_experiment(folder="."):
    real = os.path.realpath(folder)
    return os.path.basename(os.path.dirname(real)) == "experiments" and os.path.isfile(os.path.join(real, "STATE.md"))


def entries(kind, project):
    """(id, title, fields) of each entry of the shared file of a kind, or None when the file does not exist."""
    path = os.path.join(project, KINDS[kind][0])
    if not os.path.isfile(path):
        return None
    text = COMMENT.sub("", read(path))
    marks = list(re.finditer(r"^## +([A-Z][0-9]+): *(.*?)\s*$", text, flags=re.MULTILINE))
    found = []
    for index, mark in enumerate(marks):
        end = marks[index + 1].start() if index + 1 < len(marks) else len(text)
        fields = dict(FIELD.findall(text[mark.end() : end]))
        found.append((mark.group(1), mark.group(2), fields))
    return found


def experiment_exists(project, name):
    return any(os.path.isdir(os.path.join(project, folder, name))
               for folder in ("experiments", os.path.join(".worktrees", name, "experiments")))


def entry_problems(kind, project):
    name, letter, fields, statuses = KINDS[kind]
    listed = entries(kind, project)
    if listed is None:
        return []
    problems = []
    for number, (entry, title, values) in enumerate(listed, 1):
        where = "{}: {}".format(name, entry)
        if entry != "{}{}".format(letter, number):
            problems.append("{}: the entries must be numbered {}1, {}2, ... in order; this one should be {}{}.".format(
                where, letter, letter, letter, number))
        if not title:
            problems.append("{} has no title.".format(where))
        for field in fields:
            if not values.get(field):
                problems.append("{} lacks {}.".format(where, field))
        if values.get("Date") and not DATE.match(values["Date"]):
            problems.append("{}: the Date must read YYYY-MM-DD.".format(where))
        status = values.get("Status", "")
        if status and not (status in statuses or any(status.startswith(start) and status[len(start):].strip()
                                                    for start in statuses if start.endswith(" "))):
            problems.append("{}: the Status must be {}.".format(where, ", ".join(
                "'{}<reason>'".format(start) if start.endswith(" ") else "'{}'".format(start) for start in statuses)))
        source = values.get("From")
        if source and not (kind == "lesson" and source == "project") and not experiment_exists(project, source):
            problems.append("{}: From names {}, which is no experiment of the project.".format(where, values["From"]))
    return problems


def named_ids(section):
    """The ids that a Lessons or Proposals section of RETRO.md names, or None when it says None."""
    if section.strip().lower() in NONE:
        return None
    return re.findall(r"^- +([A-Z][0-9]+):", section, flags=re.MULTILINE)


def retro_problems(folder="."):
    """The problems of the RETRO.md of the experiment in a folder, with its entries in the shared files."""
    project = project_of(folder)
    experiment = os.path.basename(os.path.realpath(folder))
    routed = (capture.problems(project, experiment, entries("lesson", project) or []) + lesson_problems(project)
              + lessons.closure_problems(project, experiment))
    path = os.path.join(folder, RETRO)
    if not os.path.isfile(path):
        return ["RETRO.md is missing. Write the retro with the retro skill before the experiment is closed."] + routed
    text = read(path)
    problems = routed
    title = text.split("\n", 1)[0]
    if not title.startswith("# Retro: ") or title[len("# Retro: "):].strip() in ("", "TITLE"):
        problems.append("RETRO.md: the first line must read '# Retro: <title>'.")
    if not DATE.match(dict(FIELD.findall(COMMENT.sub("", text))).get("Date", "")):
        problems.append("RETRO.md: the Date line must read **Date:** YYYY-MM-DD.")
    sections = sections_of(text)
    if [heading for heading, content in sections] != SECTIONS:
        problems.append("RETRO.md: the headings must be exactly these, in this order: {}.".format("; ".join(SECTIONS)))
    content = dict(sections)
    for heading in SECTIONS:
        if heading in content and not content[heading]:
            problems.append("RETRO.md: the section {} is empty.".format(heading))
    for kind, heading in (("lesson", "Lessons"), ("proposal", "Proposals")):
        if not content.get(heading):
            continue
        name, letter = KINDS[kind][:2]
        named = named_ids(content[heading])
        if named is not None and not named:
            problems.append("RETRO.md: list the {}s as '- {}<n>: <title>', or write None.".format(kind, letter))
        listed = entries(kind, project) or []
        mine = [entry for entry, title, values in listed if values.get("From") == experiment]
        for entry in sorted(set(named or []) - set(mine)):
            problems.append("RETRO.md names {}, which {} does not hold with From {}.".format(entry, name, experiment))
        for entry in [entry for entry in mine if entry not in (named or [])]:
            problems.append("{} holds {} from this experiment, which RETRO.md does not name under {}.".format(
                name, entry, heading))
    return problems


def lesson_problems(project):
    """The form of LESSONS.md: the shared entry checks and the evidence fields."""
    return entry_problems("lesson", project) + lessons.form_problems(project)


def ids_after(kind, project):
    listed = entries(kind, project) or []
    return "{}{}".format(KINDS[kind][1], len(listed) + 1)


def new():
    if not in_experiment():
        raise Refusal("Run it from inside an experiment folder, experiments/<name>/.")
    if os.path.exists(RETRO):
        raise Refusal("RETRO.md exists already.")
    capture.initialize(project_of())
    readme = read("README.md") if os.path.isfile("README.md") else ""
    title = readme.split("\n", 1)[0].split(":", 1)[-1].strip() if readme.startswith("# ") else ""
    text = read(os.path.join(TEMPLATES, RETRO)).replace("DATE", datetime.date.today().isoformat())
    if title and title != "TITLE":
        text = text.replace("TITLE", title, 1)
    with open(RETRO, "w", encoding="utf-8") as handle:
        handle.write(text)
    project = project_of()
    for kind, template in (("lesson", "LESSONS.md"), ("proposal", "PROPOSALS.md")):
        path = os.path.join(project, KINDS[kind][0])
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(read(os.path.join(TEMPLATES, template)))
    return "{}\nnext lesson: {} in {}\nnext proposal: {} in {}".format(
        os.path.abspath(RETRO), ids_after("lesson", project), os.path.join(project, LESSONS),
        ids_after("proposal", project), os.path.join(project, PROPOSALS))


def listing(kind, everything):
    lines = []
    for entry, title, values in entries(kind, project_of()) or []:
        status = values.get("Status", "")
        if everything or status == OPEN[kind]:
            extra = values.get("Applies when") if kind == "lesson" else values.get("Concerns")
            lines.append("{} [{}] {} ({}; from {})".format(entry, status.split(":")[0], title, extra or "-",
                                                            values.get("From", "-")))
    return "\n".join(lines) if lines else "No {} {}s.".format("" if everything else OPEN[kind], kind).replace("  ", " ")


def check():
    project = project_of()
    if in_experiment():
        return retro_problems() + entry_problems("proposal", project)
    return (capture.problems(project, lessons=entries("lesson", project) or []) + lesson_problems(project)
            + entry_problems("proposal", project))


def main():
    parser = argparse.ArgumentParser(description="Retros, lessons and proposals of a research project.")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("new", help="start the RETRO.md of this experiment")
    for kind in KINDS:
        commands.add_parser(kind + "s", help="list the {} {}s".format(OPEN[kind], kind)).add_argument(
            "--all", action="store_true", help="list every {}, whatever its status".format(kind))
    commands.add_parser("init", help="initialize missing capture lists in the main checkout; commit nothing")
    for kind in ("parked", "candidates"):
        commands.add_parser(kind, help="list open " + kind).add_argument("--all", action="store_true")
    commands.add_parser("later", help="reading-queue entries captured by this experiment (information only)")
    commands.add_parser("consolidate", help="print a lesson consolidation draft; nothing is applied")
    commands.add_parser("check", help="list the problems of the retro and the shared files")
    arguments = parser.parse_args()
    if not arguments.command:
        parser.error("choose a command: new, init, lessons, proposals, parked, candidates, later, consolidate "
                     "or check")
    try:
        if arguments.command == "init":
            capture.initialize(project_of())
            print("Capture lists initialized in {} (existing files preserved; commit shared changes there).".format(project_of()))
            return 0
        if arguments.command in ("parked", "candidates"):
            try:
                print(capture.listing(arguments.command, project_of(), arguments.all))
            except ValueError as invalid:
                print(str(invalid), file=sys.stderr)
                return 1
            return 0
        if arguments.command == "later":
            later.listing(everything=True, by=os.path.basename(os.path.realpath(".")))
            return 0
        if arguments.command == "new":
            print(new())
            return 0
        if arguments.command in ("lessons", "consolidate"):
            project = project_of()
            invalid = lesson_problems(project)
            if invalid:
                print("\n".join(invalid + ["Audit LESSONS.md first; see skills/retro/references/evidence.md."]),
                      file=sys.stderr)
                return 1
            print(lessons.listing(project, arguments.all) if arguments.command == "lessons"
                  else lessons.consolidate(project), end="" if arguments.command == "consolidate" else "\n")
            return 0
        if arguments.command == "proposals":
            print(listing("proposal", arguments.all))
            return 0
        found = check()
    except (Refusal, OSError) as refusal:
        print("retro: {}".format(refusal), file=sys.stderr)
        return 2
    for problem in found:
        print(problem, file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
