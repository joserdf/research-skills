#!/usr/bin/env python3
"""Questionnaires: questions to a person outside the session whose answers settle a decision of an experiment.

A questionnaire is questionnaires/<date>-<slug>.md inside an experiment folder,
from questionnaire-template/QUESTIONNAIRE.md. The user sends it; the agent
never does. While it is out, the decision waits in the Pending decisions of
STATE.md as `questionnaire <date>-<slug>`. When the answers come back, they are
written on the `>` lines word for word, the user settles the decision, and its
ADR is named under Decision. From inside the experiment folder:

    python3 ../../.agents/skills/harness/questionnaire.py new <slug> --to "<who>"   (prints the path)
    python3 ../../.agents/skills/harness/questionnaire.py check [questionnaire.md ...]

check, without files, checks every questionnaire of the experiment. It lists
the problems and exits with 1 when there are any: the form, the questions (each
with why it matters and an answer line), and what each status needs. `sent`
must be pending in STATE.md. `answered` needs every answer and a Decision, and
must no longer be pending. `withdrawn` needs a Decision that says why.
check_experiment.py runs the same check.
"""

import argparse
import datetime
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "questionnaire-template", "QUESTIONNAIRE.md")
FOLDER = "questionnaires"
SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*$")
HEADING = re.compile(r"^## +(.+?)\s*$", flags=re.MULTILINE)
COMMENT = re.compile(r"<!--.*?-->", flags=re.DOTALL)
FIELD = re.compile(r"^\*\*(To|From|Date|Status):\*\* *(.*?)\s*$", flags=re.MULTILINE)
QUESTION = re.compile(r"^\*\*Q([0-9]+)\.\*\* *(.*)$", flags=re.MULTILINE)
WHY = "_Why it matters:_"
SECTIONS = ["Purpose", "Context", "How to answer", "Questions", "Anything else?", "Decision"]
STATUSES = ["draft", "sent", "answered", "withdrawn"]
PLACEHOLDERS = ("", "(answer)")
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}$")


class Refusal(Exception):
    pass


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def sections_of(text):
    """The text under each '## ' heading, without comments, in the order of the file."""
    pieces = HEADING.split(COMMENT.sub("", text))
    return list(zip(pieces[1::2], (piece.strip() for piece in pieces[2::2])))


def answer_of(lines):
    """The text of the '>' lines, or None when there are none."""
    quoted = [line.strip()[1:].strip() for line in lines if line.strip().startswith(">")]
    return None if not quoted else " ".join(quoted).strip()


def questions_of(text):
    """(number, question, why, answer) for each **Qn.** of the Questions section."""
    found = []
    marks = list(QUESTION.finditer(text))
    for index, mark in enumerate(marks):
        end = marks[index + 1].start() if index + 1 < len(marks) else len(text)
        lines = text[mark.end() : end].split("\n")
        why = next((line.strip()[len(WHY) :].strip() for line in lines if line.strip().startswith(WHY)), None)
        found.append((int(mark.group(1)), mark.group(2).strip(), why, answer_of(lines)))
    return found


def pending_names(state):
    """The questionnaires that the Pending decisions of STATE.md name."""
    pending = dict(sections_of(state)).get("Pending decisions", "")
    return set(re.findall(r"questionnaire `?([0-9]{4}-[0-9]{2}-[0-9]{2}-[a-z0-9-]+?)`?(?=[\s.,;:)]|$)", pending))


def problems(path, state=None):
    """The problems of one questionnaire. state is the text of STATE.md, or None when there is none."""
    name = os.path.splitext(os.path.basename(path))[0]
    text = read(path)
    found = []

    def problem(message):
        found.append("{}: {}".format(os.path.basename(path), message))

    title = text.split("\n", 1)[0]
    if not title.startswith("# Questionnaire: ") or title[len("# Questionnaire: ") :].strip() in ("", "TITLE"):
        problem("the first line must read '# Questionnaire: <title>'.")
    fields = dict(FIELD.findall(COMMENT.sub("", text)))
    for field, placeholder in (("To", "TO"), ("From", "FROM")):
        if fields.get(field, placeholder) in ("", placeholder):
            problem("the {} line must name a person.".format(field))
    if not DATE.match(fields.get("Date", "")):
        problem("the Date line must read **Date:** YYYY-MM-DD.")
    status = fields.get("Status", "").strip("`")
    if status not in STATUSES:
        problem("the status line must read **Status:** `<word>`, with one of: {}.".format(", ".join(STATUSES)))
    sections = sections_of(text)
    if [heading for heading, content in sections] != SECTIONS:
        problem("the headings must be exactly these, in this order: {}.".format("; ".join(SECTIONS)))
    content = dict(sections)
    for heading in ("Purpose", "Context", "How to answer"):
        if heading in content and not content[heading]:
            problem("the section {} is empty.".format(heading))
    questions = questions_of(content.get("Questions", ""))
    if not questions:
        problem("there are no questions; write each as **Q1.** <question>.")
    numbers = [number for number, question, why, answer in questions]
    if numbers != list(range(1, len(numbers) + 1)):
        problem("the questions must be numbered Q1, Q2, ... in order.")
    unanswered = []
    for number, question, why, answer in questions:
        if not question:
            problem("Q{} has no question.".format(number))
        if not why:
            problem("Q{} lacks the line '{} <what changes with the answer>'.".format(number, WHY))
        if answer is None:
            problem("Q{} lacks an answer line starting with '>'.".format(number))
        elif answer in PLACEHOLDERS:
            unanswered.append("Q{}".format(number))
    other = answer_of(content.get("Anything else?", "").split("\n"))
    if other is None:
        problem("the section Anything else? lacks an answer line starting with '>'.")
    pending = name in pending_names(state) if state is not None else None
    if status == "sent" and pending is False:
        problem("it is sent, so STATE.md must list `questionnaire {}` under Pending decisions.".format(name))
    if status in ("answered", "withdrawn"):
        if not content.get("Decision"):
            problem("it is {}, so the section Decision must say {}.".format(
                status, "what was decided and the ADR" if status == "answered" else "why"))
        if pending:
            problem("it is {}, so STATE.md must no longer list it under Pending decisions.".format(status))
    if status == "answered":
        if unanswered:
            problem("it is answered, but {} still have no answer; write the reader's words, or 'no answer'.".format(
                ", ".join(unanswered)))
        if other in PLACEHOLDERS:
            problem("it is answered, but Anything else? has no answer; write the reader's words, or 'no answer'.")
    return found


def problems_in(state):
    """The problems of every questionnaire of the experiment in the current folder, and of pending entries without one."""
    names = sorted(name for name in (os.listdir(FOLDER) if os.path.isdir(FOLDER) else []) if name.endswith(".md"))
    found = [problem for name in names for problem in problems(os.path.join(FOLDER, name), state)]
    message = "STATE.md: Pending decisions names questionnaire {}, which is not in {}/."
    for name in sorted(pending_names(state or "") - set(os.path.splitext(name)[0] for name in names)):
        found.append(message.format(name, FOLDER))
    return found


def new(slug, to):
    if not SLUG.match(slug):
        raise Refusal("The slug may hold lowercase letters, digits and single hyphens only.")
    if not (os.path.isfile("PLAN.md") and os.path.isfile("STATE.md")):
        raise Refusal("Run it from inside an experiment folder, the one that holds PLAN.md and STATE.md.")
    today = datetime.date.today().isoformat()
    path = os.path.join(os.getcwd(), FOLDER, "{}-{}.md".format(today, slug))
    if os.path.exists(path):
        raise Refusal("The questionnaire {} already exists.".format(os.path.basename(path)))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    text = read(TEMPLATE).replace("DATE", today).replace("**To:** TO", "**To:** " + to)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


def main():
    parser = argparse.ArgumentParser(description="Questionnaires whose answers settle a decision of an experiment.")
    commands = parser.add_subparsers(dest="command")
    made = commands.add_parser("new", help="start a questionnaire in questionnaires/ of this experiment")
    made.add_argument("slug")
    made.add_argument("--to", required=True, help="who will answer it")
    commands.add_parser("check", help="list the problems of questionnaires").add_argument("questionnaires", nargs="*")
    arguments = parser.parse_args()
    if not arguments.command:
        parser.error("choose a command: new or check")
    try:
        if arguments.command == "new":
            print(new(arguments.slug, arguments.to))
            return 0
        state = read("STATE.md") if os.path.isfile("STATE.md") else None
        if arguments.questionnaires:
            found = [problem for path in arguments.questionnaires for problem in problems(path, state)]
        else:
            found = problems_in(state)
    except (Refusal, OSError) as refusal:
        print("questionnaire: {}".format(refusal), file=sys.stderr)
        return 2
    for problem in found:
        print(problem, file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
