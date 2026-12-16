#!/usr/bin/env python3
"""Literature searches: a search file, its records file, and the counts of a simplified PRISMA flow.

A search answers one question from the literature. It is two files in
literature/searches/ of the project folder, with the same name:

- <date>-<slug>.md, from literature-template/SEARCH.md: the question, the
  criteria, the queries as they were run, the flow, the evidence matrix, the
  review and the gaps.
- <date>-<slug>.csv: one row per distinct record found, with the columns
  key,title,year,found_in,decision,reason,note. `key` is doi:<doi>, arxiv:<id>,
  pmid:<id> or url:<url>. `found_in` lists the ids of the queries that found
  the record, separated by ";". `decision` is empty while the record awaits
  screening, then one of:
      full-text           passed screening, awaits the full-text decision
      excluded-screening  excluded on title and abstract (reason needed)
      excluded-full-text  excluded after reading (reason needed)
      included            included (note: the name of its literature note)
  A reason is a short name that the Criteria section defines, or no-full-text.

Every count of the flow comes from the records file, so the text and the
diagram cannot disagree with it:

    python3 .agents/skills/harness/searches.py new <slug>            (prints the path of the new search)
    python3 .agents/skills/harness/searches.py flow <search.md>      (writes the Flow section)
    python3 .agents/skills/harness/searches.py check <search.md> ... (lists the problems; exit code 1)

check reads the form of the search file, the queries table against the records
(each query's `retrieved` is the number of records that name it), the records
(decisions, reasons, notes that exist), the Flow section against the records,
the evidence matrix against the included notes, and the notes the Review cites.
A record still awaiting a decision is a problem: the search is not finished.
A matrix cell may mark what the reader could not verify with
[uncertain: <why>]; a mark without the why is a problem. Each sentence of the
Review that cites a note needs a verdict in the search's claims file,
<date>-<slug>.claims.md (claimcheck.py); check lists the unsupported ones as
problems, and the partial verdicts and the [uncertain] marks as notices.
"""

import argparse
import collections
import csv
import datetime
import os
import re
import sys

sys.dont_write_bytecode = True  # no __pycache__ in the project's committed harness
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import worktrees  # noqa: E402

TEMPLATE = os.path.join(HERE, "literature-template", "SEARCH.md")
SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*$")
COLUMNS = ["key", "title", "year", "found_in", "decision", "reason", "note"]
DECISIONS = ["", "full-text", "excluded-screening", "excluded-full-text", "included"]
KEY = re.compile(r"^(doi|arxiv|pmid|url):\S+$")
HEADING = re.compile(r"^## +(.+?)\s*$", flags=re.MULTILINE)
COMMENT = re.compile(r"<!--.*?-->", flags=re.DOTALL)
FLOW = re.compile(r"(<!-- flow: start -->\n)(.*?)(<!-- flow: end -->)", flags=re.DOTALL)
CITE = re.compile(r"\[([0-9]{4}(?:-[a-z0-9]+){2,})\]")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
NO_FULL_TEXT = "no-full-text"
QUERY_COLUMNS = ["id", "database", "query", "date", "reported", "retrieved"]
MATRIX_COLUMNS = ["note", "design", "data", "finding", "limits"]
BARE_UNCERTAIN = re.compile(r"\[uncertain\s*(?::\s*)?\]", flags=re.IGNORECASE)


class Refusal(Exception):
    pass


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def records_path(search):
    return os.path.splitext(search)[0] + ".csv"


def notes_folder(search):
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(search))), "notes")


def sections(text):
    """The text under each ## heading, by heading, in order."""
    found = list(HEADING.finditer(text))
    return collections.OrderedDict(
        (match.group(1), text[match.end(): found[i + 1].start() if i + 1 < len(found) else len(text)])
        for i, match in enumerate(found)
    )


def table(text, columns):
    """The rows of the first Markdown table in a text whose header is the given columns, as dicts."""
    rows, inside = [], False
    for line in COMMENT.sub("", text).splitlines():
        line = line.strip()
        if not line.startswith("|"):
            if inside:
                break
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if not inside:
            if [cell.lower() for cell in cells] == columns:
                inside = True
            continue
        if all(set(cell) <= set("-: ") for cell in cells):
            continue
        rows.append(dict(zip(columns, cells + [""] * (len(columns) - len(cells)))))
    return rows if inside else None


def read_records(search):
    path = records_path(search)
    if not os.path.isfile(path):
        raise Refusal("{} has no records file, {}.".format(search, path))
    with open(path, encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != COLUMNS:
            raise Refusal("{}: the columns must be {}.".format(path, ",".join(COLUMNS)))
        return list(reader)


def found_in(record):
    return [query.strip() for query in record.get("found_in", "").split(";") if query.strip()]


def counts(records, queries):
    """The numbers of the flow."""
    by = collections.Counter(record["decision"] for record in records)
    retrieved = sum(int(query["retrieved"]) for query in queries if query["retrieved"].isdigit())
    numbers = collections.OrderedDict()
    numbers["identified"] = retrieved
    numbers["duplicates removed"] = retrieved - len(records)
    numbers["screened"] = len(records) - by[""]
    numbers["awaiting screening"] = by[""]
    numbers["excluded at screening"] = by["excluded-screening"]
    numbers["assessed in full text"] = by["full-text"] + by["excluded-full-text"] + by["included"]
    numbers["awaiting full text"] = by["full-text"]
    numbers["excluded in full text"] = by["excluded-full-text"]
    numbers["included"] = by["included"]
    return numbers


def reasons(records, decision):
    found = collections.Counter(record["reason"].strip() for record in records if record["decision"] == decision)
    return ", ".join("{} {}".format(reason, number) for reason, number in sorted(found.items()))


def by_database(queries):
    found = collections.Counter()
    for query in queries:
        if query["retrieved"].isdigit():
            found[query["database"]] += int(query["retrieved"])
    return ", ".join("{} {}".format(database, number) for database, number in sorted(found.items()))


def flow_text(records, queries):
    numbers = counts(records, queries)
    lines = ["| Stage | Records |", "|---|---|"]
    lines += ["| {} | {} |".format(stage[0].upper() + stage[1:], number) for stage, number in numbers.items()
              if number or not stage.startswith("awaiting")]
    lines.append("")
    screening, full = reasons(records, "excluded-screening"), reasons(records, "excluded-full-text")
    if screening:
        lines.append("Excluded at screening: {}.".format(screening))
    if full:
        lines.append("Excluded in full text: {}.".format(full))
    if screening or full:
        lines.append("")

    def box(label, number, detail=""):
        return '"{}: {}{}"'.format(label, number, "<br/>" + detail.replace(", ", "<br/>") if detail else "")

    lines += [
        "```mermaid",
        "flowchart TD",
        "  identified[{}] --> screened[{}]".format(box("Identified", numbers["identified"], by_database(queries)),
                                                   box("Screened", numbers["screened"])),
        "  identified -.-> duplicates[{}]".format(box("Duplicates removed", numbers["duplicates removed"])),
        "  screened --> assessed[{}]".format(box("Assessed in full text", numbers["assessed in full text"])),
        "  screened -.-> out1[{}]".format(box("Excluded", numbers["excluded at screening"], screening)),
        "  assessed --> included[{}]".format(box("Included", numbers["included"])),
        "  assessed -.-> out2[{}]".format(box("Excluded", numbers["excluded in full text"], full)),
        "```",
        "",
    ]
    return "\n".join(lines)


def queries_of(text):
    return table(sections(text).get("Queries", ""), QUERY_COLUMNS)


def flow(search):
    text = read(search)
    queries = queries_of(text)
    if queries is None:
        raise Refusal("{}: the Queries section has no table with the columns {}.".format(search, " | ".join(QUERY_COLUMNS)))
    if not FLOW.search(text):
        raise Refusal("{}: the Flow section lacks the lines <!-- flow: start --> and <!-- flow: end -->.".format(search))
    written = FLOW.sub(lambda match: match.group(1) + flow_text(read_records(search), queries) + match.group(3), text)
    with open(search, "w", encoding="utf-8") as handle:
        handle.write(written)
    print("wrote the flow of {}".format(search))
    return 0


def form_problems(text):
    problems = []
    expected = list(sections(read(TEMPLATE)))
    found = list(sections(text))
    if found != expected:
        problems.append("the headings must be, in this order: {}".format(", ".join(expected)))
    for name in ("Question", "Criteria", "Review", "Gaps"):
        if name in sections(text) and not COMMENT.sub("", sections(text)[name]).strip():
            problems.append("the section {} is empty".format(name))
    if not text.startswith("# Search: ") or text.splitlines()[0].strip() in ("# Search:", "# Search: TITLE"):
        problems.append("the title line still reads TITLE")
    return problems


def query_problems(queries, records):
    problems, seen = [], set()
    named = collections.Counter(query for record in records for query in found_in(record))
    for query in queries:
        name = query["id"]
        if not name or name in seen:
            problems.append("query ids must be present and distinct: {!r}".format(name))
        seen.add(name)
        if not DATE.match(query["date"]):
            problems.append("query {}: the date must read YYYY-MM-DD".format(name))
        if not query["query"]:
            problems.append("query {}: the query as it was run is missing".format(name))
        if not query["retrieved"].isdigit():
            problems.append("query {}: retrieved must be a number".format(name))
        elif int(query["retrieved"]) != named[name]:
            problems.append("query {}: retrieved is {}, but {} records name it in found_in".format(
                name, query["retrieved"], named[name]))
    unknown = sorted(set(named) - seen)
    if unknown:
        problems.append("records name queries that the Queries table lacks: {}".format(", ".join(unknown)))
    return problems


def record_problems(records, criteria, notes):
    problems, keys = [], set()
    pending = collections.Counter()
    for number, record in enumerate(records, start=2):
        where = "records line {}".format(number)
        key, decision = record["key"].strip(), record["decision"].strip()
        if not KEY.match(key):
            problems.append("{}: the key must read doi:, arxiv:, pmid: or url: and the identifier".format(where))
        elif key in keys:
            problems.append("{}: {} is listed twice; one row per record, with every query in found_in".format(where, key))
        keys.add(key)
        if not found_in(record):
            problems.append("{}: found_in names no query".format(where))
        if decision not in DECISIONS:
            problems.append("{}: the decision must be one of {}".format(where, ", ".join(d for d in DECISIONS if d)))
        elif decision in ("", "full-text"):
            pending[decision] += 1
        elif decision.startswith("excluded"):
            reason = record["reason"].strip()
            if not reason:
                problems.append("{}: an excluded record needs a reason".format(where))
            elif reason != NO_FULL_TEXT and not re.search(r"(?<![\w-]){}(?![\w-])".format(re.escape(reason)), criteria):
                problems.append("{}: the reason {} is not named in the Criteria".format(where, reason))
        elif decision == "included":
            note = record["note"].strip()
            if not note:
                problems.append("{}: an included record needs the name of its literature note".format(where))
            elif not os.path.isfile(os.path.join(notes, note + ".md")):
                problems.append("{}: the note {} is not in literature/notes/".format(where, note))
    if pending[""]:
        problems.append("{} record(s) await screening".format(pending[""]))
    if pending["full-text"]:
        problems.append("{} record(s) await the full-text decision".format(pending["full-text"]))
    return problems


def matrix_problems(text, records):
    matrix = table(sections(text).get("Evidence matrix", ""), MATRIX_COLUMNS)
    if matrix is None:
        return ["the Evidence matrix has no table with the columns {}".format(" | ".join(MATRIX_COLUMNS))]
    problems = []
    included = {record["note"].strip() for record in records if record["decision"] == "included"}
    listed = [row["note"].strip("` ") for row in matrix]
    for row in matrix:
        if not all(row[column] for column in MATRIX_COLUMNS):
            problems.append("the Evidence matrix row of {} has an empty cell".format(row["note"] or "?"))
        for column in MATRIX_COLUMNS:
            if BARE_UNCERTAIN.search(row[column] or ""):
                problems.append("the Evidence matrix row of {} marks {} [uncertain] without saying why; write "
                                "[uncertain: <why>]".format(row["note"] or "?", column))
    if sorted(listed) != sorted(included):
        missing, extra = sorted(included - set(listed)), sorted(set(listed) - included)
        if missing:
            problems.append("the Evidence matrix lacks the included notes {}".format(", ".join(missing)))
        if extra:
            problems.append("the Evidence matrix lists notes that are not included: {}".format(", ".join(extra)))
        if len(listed) != len(set(listed)):
            problems.append("the Evidence matrix lists a note twice")
    return problems


def review_problems(text, records, notes):
    review = COMMENT.sub("", sections(text).get("Review", ""))
    cited = CITE.findall(review)
    problems = ["the Review cites [{}], which has no note".format(name) for name in sorted(set(cited))
                if not os.path.isfile(os.path.join(notes, name + ".md"))]
    if any(record["decision"] == "included" for record in records) and not cited:
        problems.append("the Review cites no note; cite each claim as [<note name>]")
    return problems


def problems_of(search):
    try:
        text = read(search)
    except OSError:
        return ["there is no such file"]
    problems = form_problems(text)
    queries = queries_of(text)
    if queries is None:
        return problems + ["the Queries section has no table with the columns {}".format(" | ".join(QUERY_COLUMNS))]
    try:
        records = read_records(search)
    except (Refusal, csv.Error) as refusal:
        return problems + [str(refusal)]
    criteria = COMMENT.sub("", sections(text).get("Criteria", ""))
    notes = notes_folder(search)
    problems += query_problems(queries, records)
    problems += record_problems(records, criteria, notes)
    written = FLOW.search(text)
    if not written:
        problems.append("the Flow section lacks the lines <!-- flow: start --> and <!-- flow: end -->")
    elif written.group(2) != flow_text(records, queries):
        problems.append("the Flow section does not match the records; run searches.py flow")
    problems += matrix_problems(text, records)
    problems += review_problems(text, records, notes)
    import claimcheck  # here, not at the top: claimcheck imports citations, and the check needs it only now
    problems += claimcheck.problems(search)
    return problems


def check(paths):
    failed = False
    for path in paths:
        if path.endswith(".claims.md"):
            continue  # the claims file of a search, checked with its search
        problems = problems_of(path)
        if os.path.isfile(path):
            import claimcheck
            for notice in claimcheck.review(path)[1]:
                print(notice)
        if problems:
            failed = True
            print("{}:".format(path), file=sys.stderr)
            for problem in problems:
                print("  - {}".format(problem), file=sys.stderr)
        else:
            print("{}: complete".format(path))
    return 1 if failed else 0


def new(slug):
    if not SLUG.match(slug):
        raise Refusal("The slug may hold lowercase letters, digits and single hyphens only.")
    try:
        project = worktrees.project_folder()
    except worktrees.Refusal:
        project = os.getcwd()
    today = datetime.date.today().isoformat()
    name = "{}-{}".format(today, slug)
    folder = os.path.join(project, "literature", "searches")
    search = os.path.join(folder, name + ".md")
    if os.path.exists(search) or os.path.exists(records_path(search)):
        raise Refusal("The search {} already exists.".format(name))
    os.makedirs(folder, exist_ok=True)
    with open(search, "w", encoding="utf-8") as handle:
        handle.write(read(TEMPLATE).replace("DATE", today))
    with open(records_path(search), "w", encoding="utf-8", newline="") as handle:
        handle.write(",".join(COLUMNS) + "\n")
    return search


def main():
    parser = argparse.ArgumentParser(description="Literature searches with a simplified PRISMA flow.")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("new", help="start a search in literature/searches/ of the project folder").add_argument("slug")
    commands.add_parser("flow", help="write the Flow section from the records").add_argument("search")
    commands.add_parser("check", help="list the problems of search files").add_argument("searches", nargs="+")
    options = parser.parse_args()
    try:
        if options.command == "new":
            print(new(options.slug))
            return 0
        if options.command == "flow":
            return flow(options.search)
        if options.command == "check":
            return check(options.searches)
        parser.print_help()
        return 2
    except (Refusal, OSError, csv.Error) as refusal:
        print("searches: {}".format(refusal), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
