#!/usr/bin/env python3
"""Investigations: research on one question, with saved sources and a report checked against them.

An investigation answers one question from the web and the literature, in a
few hours, where a literature search would be too slow or too narrow. It is a
folder, literature/research/<date>-<slug>/, of the project folder:

- research.md, from literature-template/RESEARCH.md: the question, and the
  Plan, one row per researcher (topic, question, round, calls, approved).
  At most 6 researchers a round, at most 2 rounds, at most 15 tool calls
  each. A researcher starts only on a row the user approved.
- notes/<topic>.md, from literature-template/RESEARCH-NOTE.md: what one
  researcher found (Takeaway, Findings, Inferences, Queries, Gaps). Every
  finding cites the sources that say it.
- sources/<id>.txt: a snapshot of one source a researcher relied on, with a
  header (title, url, accessed, topic) and the passages read, fenced as text
  from outside the project (fence.py). Ids are s001, s002, ... in order of
  saving, and two researchers saving at once never get the same id.
- report.md, from literature-template/RESEARCH-REPORT.md: the Answer, the
  Findings, the Gaps, the Papers to read and the Sources. Every paragraph of
  the Answer and the Findings cites sources as [s001] or [s001, s004], and
  each sentence that cites one gets a verdict in report.claims.md
  (claimcheck.py, the review skill, Claim check).

    python3 .agents/skills/harness/investigate.py new <slug>                         (prints the folder)
    python3 .agents/skills/harness/investigate.py note <folder> <topic>              (prints the notes file)
    python3 .agents/skills/harness/investigate.py source <folder> --topic T --url U --title "..." [FILE]
    python3 .agents/skills/harness/investigate.py sources <folder>                   (writes the Sources section)
    python3 .agents/skills/harness/investigate.py check <folder> ...                 (lists the problems; exit 1)
    python3 .agents/skills/harness/investigate.py seed <folder> <slug>               (starts a literature search)

source reads the passages from FILE, or from the standard input, and prints
the new id. note and source refuse a topic whose Plan row is not approved.
seed starts a literature search (searches.py) on the same question and lists
the investigation's queries in it, to be run again in a database and recorded
there: a search counts its records per query, and an investigation's queries
found web pages, not records.

An investigation is never cited by an experiment's report or a paper: they
cite literature notes. Its Papers to read go to the ingest skill when the user
decides `ingest`.
"""

import argparse
import datetime
import os
import re
import sys

sys.dont_write_bytecode = True  # no __pycache__ in the project's committed harness
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import claimcheck  # noqa: E402
import fence  # noqa: E402
import later  # noqa: E402
import searches  # noqa: E402
import worktrees  # noqa: E402

TEMPLATES = os.path.join(HERE, "literature-template")
PLAN_FILE = "research.md"
REPORT_FILE = "report.md"
PLAN_COLUMNS = ["topic", "question", "round", "calls", "approved"]
QUERY_COLUMNS = ["id", "engine", "query", "date"]
PAPER_COLUMNS = ["key", "title", "why", "decision"]
PAPER_DECISIONS = ["ingest", "skip", "later"]
NOTE_SECTIONS = ["Takeaway", "Findings", "Inferences", "Queries", "Gaps"]
REPORT_SECTIONS = ["Answer", "Findings", "Gaps", "Papers to read", "Sources"]
HEADER_FIELDS = ["title", "url", "accessed", "topic"]
MAX_RESEARCHERS = 6
MAX_CALLS = 15
ROUNDS = ["1", "2"]
SLUG = searches.SLUG
DATE = searches.DATE
KEY = searches.KEY
COMMENT = searches.COMMENT
CITE = claimcheck.SOURCE_CITE
SOURCE_FILE = re.compile(r"^s([0-9]{3,})\.txt$")
SOURCES = re.compile(r"(<!-- sources: start -->\n)(.*?)(<!-- sources: end -->)", flags=re.DOTALL)
FIELD = re.compile(r"^([a-z]+): *(.*?)\s*$")
BLOCK = re.compile(r"(?:[^\n]|\n(?![ \t]*\n))+")
CONTROL = re.compile(r"[\x00-\x1f\x7f]")


class Refusal(Exception):
    pass


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def write(path, text):
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def folder_of(path):
    """The folder of an investigation, from the folder or from one of its files."""
    path = os.path.abspath(path)
    if os.path.isfile(path):
        path = os.path.dirname(path)
    if not os.path.isfile(os.path.join(path, PLAN_FILE)):
        raise Refusal("{} is not an investigation: it has no {}.".format(path, PLAN_FILE))
    return path


def plan_rows(folder):
    """The rows of the Plan table, or None when research.md has no such table."""
    return searches.table(searches.sections(read(os.path.join(folder, PLAN_FILE))).get("Plan", ""), PLAN_COLUMNS)


def approved_row(folder, topic):
    rows = plan_rows(folder) or []
    row = next((row for row in rows if row["topic"] == topic), None)
    if row is None:
        raise Refusal("The Plan of {} has no topic '{}'.".format(os.path.basename(folder), topic))
    if not DATE.match(row["approved"]):
        raise Refusal("The Plan row of '{}' is not approved: the user approves it first, and its date goes in "
                      "the approved column.".format(topic))
    return row


def text_of(section):
    return COMMENT.sub("", section).strip()


def source_header(path):
    """The header fields of a source snapshot, by name."""
    fields = {}
    for line in read(path).split("\n\n", 1)[0].splitlines():
        match = FIELD.match(line)
        if match:
            fields[match.group(1)] = match.group(2)
    return fields


def source_ids(folder):
    found = []
    sources = os.path.join(folder, "sources")
    if os.path.isdir(sources):
        for name in os.listdir(sources):
            match = SOURCE_FILE.match(name)
            if match:
                found.append(int(match.group(1)))
    return sorted(found)


def cited(text):
    names = []
    for group in CITE.findall(text):
        for name in group.split(","):
            name = name.strip()
            if name not in names:
                names.append(name)
    return names


def new(slug):
    if not SLUG.match(slug):
        raise Refusal("The slug may hold lowercase letters, digits and single hyphens only.")
    try:
        project = worktrees.project_folder()
    except worktrees.Refusal:
        project = os.getcwd()
    today = datetime.date.today().isoformat()
    folder = os.path.join(project, "literature", "research", "{}-{}".format(today, slug))
    if os.path.exists(folder):
        raise Refusal("The investigation {} already exists.".format(os.path.basename(folder)))
    os.makedirs(os.path.join(folder, "notes"))
    os.makedirs(os.path.join(folder, "sources"))
    write(os.path.join(folder, PLAN_FILE), read(os.path.join(TEMPLATES, "RESEARCH.md")).replace("DATE", today))
    write(os.path.join(folder, REPORT_FILE), read(os.path.join(TEMPLATES, "RESEARCH-REPORT.md")))
    return folder


def note(folder, topic):
    folder = folder_of(folder)
    approved_row(folder, topic)
    path = os.path.join(folder, "notes", topic + ".md")
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        write(path, read(os.path.join(TEMPLATES, "RESEARCH-NOTE.md")).replace("TOPIC", topic))
    return path


def source(folder, topic, url, title, text):
    """Save one source's passages as a fenced snapshot. Returns its id."""
    folder = folder_of(folder)
    approved_row(folder, topic)
    url, title = CONTROL.sub("", url).strip(), " ".join(CONTROL.sub(" ", title).split())
    if not url or re.search(r"\s", url):
        raise Refusal("The url must be one word with no spaces, such as https://... or doi:10....")
    if not title:
        raise Refusal("The title must not be empty.")
    if not text.strip():
        raise Refusal("There are no passages to save: give the passages you read, in a file or on the standard input.")
    sources = os.path.join(folder, "sources")
    os.makedirs(sources, exist_ok=True)
    number = (source_ids(folder) or [0])[-1] + 1
    while True:
        identifier = "s{:03d}".format(number)
        path = os.path.join(sources, identifier + ".txt")
        try:
            descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        except FileExistsError:
            number += 1  # another researcher saved one at the same moment
            continue
        break
    header = "title: {}\nurl: {}\naccessed: {}\ntopic: {}\n\n".format(
        title, url, datetime.date.today().isoformat(), topic)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(header + fence.wrap(text, url))
    return identifier


def sources_text(folder, report_text):
    """The Sources section's list: one line per source the report cites, in the order of the ids."""
    checked = claimcheck.UNCHECKED.sub("", COMMENT.sub("", report_text))
    lines = []
    for name in sorted(cited(checked), key=lambda name: int(name[1:])):
        path = os.path.join(folder, "sources", name + ".txt")
        if not os.path.isfile(path):
            continue
        fields = source_header(path)
        lines.append("- [{}] {}. {}, accessed {}.".format(
            name, fields.get("title", "?"), fields.get("url", "?"), fields.get("accessed", "?")))
    return "".join(line + "\n" for line in lines)


def write_sources(folder):
    folder = folder_of(folder)
    path = os.path.join(folder, REPORT_FILE)
    text = read(path)
    if not SOURCES.search(text):
        raise Refusal("{} lacks the lines <!-- sources: start --> and <!-- sources: end -->.".format(path))
    write(path, SOURCES.sub(lambda match: match.group(1) + sources_text(folder, text) + match.group(3), text, count=1))
    return path


def plan_problems(folder, rows):
    if rows is None:
        return ["research.md: the Plan section has no table with the columns {}".format(" | ".join(PLAN_COLUMNS))]
    problems = []
    text = read(os.path.join(folder, PLAN_FILE))
    if text.startswith("# Investigation: TITLE"):
        problems.append("research.md: the first line still reads TITLE; name the investigation")
    if not text_of(searches.sections(text).get("Question", "")):
        problems.append("research.md: the Question is empty")
    if not rows:
        problems.append("research.md: the Plan has no researcher")
    topics = [row["topic"] for row in rows]
    for topic in sorted(set(topic for topic in topics if topics.count(topic) > 1)):
        problems.append("research.md: the Plan names the topic '{}' twice".format(topic))
    for row in rows:
        where = "research.md: the Plan row '{}'".format(row["topic"])
        if not SLUG.match(row["topic"]):
            problems.append("{}: a topic is a slug of lowercase letters, digits and hyphens".format(where))
        if not row["question"]:
            problems.append("{} has no question".format(where))
        if row["round"] not in ROUNDS:
            problems.append("{}: round is 1, or 2 for the one extra round".format(where))
        if not row["calls"].isdigit() or not 1 <= int(row["calls"]) <= MAX_CALLS:
            problems.append("{}: calls is a whole number from 1 to {}".format(where, MAX_CALLS))
        if row["approved"] and not DATE.match(row["approved"]):
            problems.append("{}: approved is a date, YYYY-MM-DD, or empty".format(where))
    for round_number in ROUNDS:
        count = sum(1 for row in rows if row["round"] == round_number)
        if count > MAX_RESEARCHERS:
            problems.append("research.md: round {} has {} researchers; at most {}".format(
                round_number, count, MAX_RESEARCHERS))
    return problems


def note_problems(folder, rows, existing):
    problems = []
    approved = {row["topic"] for row in rows if DATE.match(row["approved"])}
    planned = {row["topic"] for row in rows}
    notes = os.path.join(folder, "notes")
    files = sorted(name[:-3] for name in os.listdir(notes) if name.endswith(".md")) if os.path.isdir(notes) else []
    for topic in sorted(approved - set(files)):
        problems.append("notes/{}.md is missing: the researcher of '{}' has not reported".format(topic, topic))
    if not approved:
        problems.append("research.md: no Plan row is approved; the user approves the plan before any search")
    for topic in files:
        where = "notes/{}.md".format(topic)
        if topic not in planned:
            problems.append("{}: '{}' is not a topic of the Plan".format(where, topic))
            continue
        if topic not in approved:
            problems.append("{}: the Plan row of '{}' is not approved".format(where, topic))
        parts = searches.sections(read(os.path.join(notes, topic + ".md")))
        missing = [name for name in NOTE_SECTIONS if name not in parts]
        if missing:
            problems.append("{} lacks the sections {}".format(where, ", ".join(missing)))
            continue
        if not text_of(parts["Takeaway"]):
            problems.append("{}: the Takeaway is empty".format(where))
        findings = [line.strip() for line in text_of(parts["Findings"]).splitlines() if line.strip().startswith("- ")]
        if not findings:
            problems.append("{}: the Findings list nothing; write one bullet per finding".format(where))
        for finding in findings:
            if not CITE.search(finding):
                problems.append("{}: a finding cites no source: \"{}\"".format(where, finding[2:62]))
            for name in cited(finding):
                if name not in existing:
                    problems.append("{}: a finding cites [{}], which has no file in sources/".format(where, name))
        queries = searches.table(parts["Queries"], QUERY_COLUMNS)
        if queries is None:
            problems.append("{}: the Queries section has no table with the columns {}".format(
                where, " | ".join(QUERY_COLUMNS)))
        elif not queries:
            problems.append("{}: the Queries table is empty; record every search as it was run".format(where))
        else:
            for query in queries:
                if not query["query"] or not query["engine"] or not DATE.match(query["date"]):
                    problems.append("{}: the query '{}' needs an engine, the query and a date".format(
                        where, query["id"]))
    return problems


def source_problems(folder, rows):
    problems = []
    planned = {row["topic"] for row in rows}
    sources = os.path.join(folder, "sources")
    for name in sorted(os.listdir(sources)) if os.path.isdir(sources) else []:
        if name.startswith("."):
            continue
        where = "sources/" + name
        if not SOURCE_FILE.match(name):
            problems.append("{}: a source file is named s<number>.txt; save sources with investigate.py source".format(
                where))
            continue
        text = read(os.path.join(sources, name))
        fields = source_header(os.path.join(sources, name))
        missing = [field for field in HEADER_FIELDS if not fields.get(field)]
        if missing:
            problems.append("{}: the header lacks {}".format(where, ", ".join(missing)))
        if fields.get("accessed") and not DATE.match(fields["accessed"]):
            problems.append("{}: accessed is a date, YYYY-MM-DD".format(where))
        if fields.get("topic") and fields["topic"] not in planned:
            problems.append("{}: the topic '{}' is not in the Plan".format(where, fields["topic"]))
        if fence.body(text) == text:
            problems.append("{}: the passages are not fenced; save sources with investigate.py source".format(where))
    return problems


def report_problems(folder, existing):
    path = os.path.join(folder, REPORT_FILE)
    if not os.path.isfile(path):
        return ["report.md is missing; copy literature-template/RESEARCH-REPORT.md"]
    text = read(path)
    if text.startswith("# TITLE"):
        return ["report.md: the report is not written yet"]
    parts = searches.sections(text)
    missing = [name for name in REPORT_SECTIONS if name not in parts]
    if missing:
        return ["report.md lacks the sections {}".format(", ".join(missing))]
    problems = []
    for name in ["Answer", "Findings"]:
        body = "\n".join(line for line in text_of(parts[name]).splitlines() if not line.lstrip().startswith("#"))
        if not body.strip():
            problems.append("report.md: the {} is empty".format(name))
        for block in BLOCK.findall(body):
            if block.strip() and not CITE.search(block):
                problems.append("report.md: a paragraph of the {} cites no source: \"{}\"".format(
                    name, " ".join(block.split())[:60]))
    for name in cited(claimcheck.UNCHECKED.sub("", COMMENT.sub("", text))):
        if name not in existing:
            problems.append("report.md cites [{}], which has no file in sources/".format(name))
    written = SOURCES.search(text)
    if not written:
        problems.append("report.md: the Sources section lacks the lines <!-- sources: start --> and "
                        "<!-- sources: end -->")
    elif written.group(2) != sources_text(folder, text):
        problems.append("report.md: the Sources section does not match the citations; run investigate.py sources")
    papers = searches.table(parts["Papers to read"], PAPER_COLUMNS)
    if papers is None:
        problems.append("report.md: Papers to read has no table with the columns {}".format(" | ".join(PAPER_COLUMNS)))
    else:
        for paper in papers:
            if not KEY.match(paper["key"]):
                problems.append("report.md: the paper key '{}' is not doi:, arxiv:, pmid: or url:".format(paper["key"]))
            if not paper["decision"]:
                problems.append("report.md: the paper {} awaits the user's decision (ingest, skip or later)".format(
                    paper["key"]))
            elif paper["decision"] not in PAPER_DECISIONS:
                problems.append("report.md: the paper {} has the decision '{}'; use ingest, skip or later".format(
                    paper["key"], paper["decision"]))
            elif paper["decision"] == "later":
                queued = [key for key in later.load(worktrees.project_folder(folder))[0]
                          if later.normalized(key) == later.normalized(paper["key"])]
                if not queued:
                    problems.append("report.md: the paper {} is decided later but is not in the reading queue; "
                                    "run later.py add {} --by project --phrase \"<why>\" (the later skill)".format(
                                        paper["key"], paper["key"]))
    return problems + claimcheck.problems(path)


def problems_of(folder):
    rows = plan_rows(folder)
    problems = plan_problems(folder, rows)
    if rows is None:
        return problems
    existing = {"s{:03d}".format(number) for number in source_ids(folder)}
    problems += note_problems(folder, rows, existing)
    problems += source_problems(folder, rows)
    problems += report_problems(folder, existing)
    return problems


def check(paths):
    failed = False
    for path in paths:
        try:
            folder = folder_of(path)
        except Refusal as refusal:
            print("  - {}".format(refusal), file=sys.stderr)
            failed = True
            continue
        report = os.path.join(folder, REPORT_FILE)
        if os.path.isfile(report):
            for notice in claimcheck.review(report)[1]:
                print(notice)
        problems = problems_of(folder)
        if problems:
            failed = True
            print("{}:".format(folder), file=sys.stderr)
            for problem in problems:
                print("  - {}".format(problem), file=sys.stderr)
        else:
            print("{}: complete".format(folder))
    return 1 if failed else 0


def seed(folder, slug):
    """Start a literature search on the investigation's question, listing its queries to run again."""
    folder = folder_of(folder)
    question = text_of(searches.sections(read(os.path.join(folder, PLAN_FILE))).get("Question", ""))
    queries = []
    notes = os.path.join(folder, "notes")
    for name in sorted(os.listdir(notes)) if os.path.isdir(notes) else []:
        if name.endswith(".md"):
            for row in searches.table(searches.sections(read(os.path.join(notes, name))).get("Queries", ""),
                                      QUERY_COLUMNS) or []:
                if row["query"] and (row["engine"], row["query"]) not in queries:
                    queries.append((row["engine"], row["query"]))
    if not question:
        raise Refusal("The investigation has no Question to start a search from.")
    search = searches.new(slug)
    name = os.path.basename(folder)
    text = read(search)
    text = re.sub(r"(## Question\n\n<!--.*?-->\n)", lambda match: "{}\n{}\n\nFrom the investigation "
                  "literature/research/{}/.\n".format(match.group(1), question, name), text, count=1, flags=re.DOTALL)
    listed = "".join("- {}: {}\n".format(engine, query.replace("--", "- -")) for engine, query in queries)
    text = text.replace("| id | database | query |", "<!-- The queries of the investigation {}, to adapt to a "
                        "database, run again and record in the table:\n{}-->\n\n| id | database | query |".format(
                            name, listed or "(none recorded)\n"), 1)
    write(search, text)
    return search


def main(arguments):
    parser = argparse.ArgumentParser(description="Investigations: research on one question with saved sources.")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("new", help="start an investigation in literature/research/").add_argument("slug")
    noted = commands.add_parser("note", help="start the notes file of an approved topic")
    noted.add_argument("folder")
    noted.add_argument("topic")
    saved = commands.add_parser("source", help="save the passages of one source as a fenced snapshot")
    saved.add_argument("folder")
    saved.add_argument("file", nargs="?", help="the passages; the standard input when left out")
    saved.add_argument("--topic", required=True)
    saved.add_argument("--url", required=True)
    saved.add_argument("--title", required=True)
    commands.add_parser("sources", help="write the Sources section of report.md").add_argument("folder")
    commands.add_parser("check", help="list the problems of investigations").add_argument("folders", nargs="+")
    seeded = commands.add_parser("seed", help="start a literature search from an investigation")
    seeded.add_argument("folder")
    seeded.add_argument("slug")
    options = parser.parse_args(arguments)
    try:
        if options.command == "new":
            print(new(options.slug))
        elif options.command == "note":
            print(note(options.folder, options.topic))
        elif options.command == "source":
            if options.file:
                with open(options.file, encoding="utf-8", errors="replace") as handle:
                    text = handle.read()
            else:
                text = sys.stdin.read()
            print(source(options.folder, options.topic, options.url, options.title, text))
        elif options.command == "sources":
            print(write_sources(options.folder))
        elif options.command == "check":
            return check(options.folders)
        elif options.command == "seed":
            print(seed(options.folder, options.slug))
        else:
            parser.print_help()
            return 2
        return 0
    except (Refusal, searches.Refusal, OSError) as refusal:
        print("investigate: {}".format(refusal), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
