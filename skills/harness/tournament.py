#!/usr/bin/env python3
"""Brainstorms: an idea turned into research questions and competing hypotheses, ranked by an Elo tournament.

A brainstorm is brainstorms/<date>-<slug>.md in the project folder, from
brainstorm-template/BRAINSTORM.md. Its hypotheses compete, question by
question, in debates: two advocates argue, a fresh judge picks the winner, and
each debate is one row of the Matches table. The ratings come from that table
alone, so they cannot disagree with it:

    python3 .agents/skills/harness/tournament.py new <slug>            (prints the path of the new brainstorm)
    python3 .agents/skills/harness/tournament.py pairs <brainstorm.md>  (the matches to play next)
    python3 .agents/skills/harness/tournament.py rate <brainstorm.md>   (writes the Ratings section)
    python3 .agents/skills/harness/tournament.py check <brainstorm.md> ...

Pairing: a question with up to 5 hypotheses plays every pair once. With more,
it plays Swiss rounds: in each round the hypotheses with the fewest matches
meet the nearest-rated one they have not met, until each has played
ceil(log2 n) + 1 matches. Ratings are Elo, starting at 1000 with K = 32,
updated match by match in the order of the table; a draw scores one half.

check lists the problems and exits with 1 when there are any: the form, the
questions and hypotheses (every field filled), the matches, an unfinished
tournament, a Ratings section that is not what rate writes, and roadmap rows
that name unknown hypotheses.
"""

import argparse
import collections
import datetime
import math
import os
import re
import sys

sys.dont_write_bytecode = True  # no __pycache__ in the project's committed harness
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import worktrees  # noqa: E402

TEMPLATE = os.path.join(HERE, "brainstorm-template", "BRAINSTORM.md")
FOLDER = "brainstorms"
SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*$")
HEADING = re.compile(r"^## +(.+?)\s*$", flags=re.MULTILINE)
COMMENT = re.compile(r"<!--.*?-->", flags=re.DOTALL)
RATINGS = re.compile(r"(<!-- ratings: start -->\n)(.*?)(<!-- ratings: end -->)", flags=re.DOTALL)
QUESTION_ID = re.compile(r"^q[0-9]+$")
HYPOTHESIS = re.compile(r"^### +(q[0-9]+-h[0-9]+): *(.*?)\s*$", flags=re.MULTILINE)
FIELD = re.compile(r"^\*\*([A-Za-z ]+):\*\* *(.*)$")
SECTIONS = ["Idea", "Questions", "Hypotheses", "Matches", "Ratings", "Roadmap"]
FIELDS = ["Question", "Hypothesis", "Prediction", "Refutation", "Prior evidence", "Cost"]
QUESTION_COLUMNS = ["id", "question"]
MATCH_COLUMNS = ["match", "first", "second", "winner", "reason"]
ROADMAP_COLUMNS = ["hypothesis", "roadmap item"]
ROUND_ROBIN = 5
START, K = 1000.0, 32.0
DRAW = "draw"


class Refusal(Exception):
    pass


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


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


def hypotheses_of(text):
    """Each hypothesis block, in order: id -> {"title": ..., field: value}."""
    plain = COMMENT.sub("", sections(text).get("Hypotheses", ""))
    found = list(HYPOTHESIS.finditer(plain))
    blocks = collections.OrderedDict()
    for i, match in enumerate(found):
        body = plain[match.end(): found[i + 1].start() if i + 1 < len(found) else len(plain)]
        block, current = {"title": match.group(2)}, None
        for line in body.splitlines():
            field = FIELD.match(line.strip())
            if field:
                current = field.group(1)
                block[current] = field.group(2).strip()
            elif current and line.strip():
                block[current] = (block[current] + " " + line.strip()).strip()
        blocks.setdefault(match.group(1), block)
    return blocks


def question_of(hypothesis):
    return hypothesis.split("-")[0]


def matches_of(text):
    return table(sections(text).get("Matches", ""), MATCH_COLUMNS) or []


def ratings(hypotheses, matches):
    """Elo rating and won/lost/drawn of each hypothesis, from the matches in order."""
    rating = dict((name, START) for name in hypotheses)
    record = dict((name, [0, 0, 0]) for name in hypotheses)
    for match in matches:
        first, second, winner = match["first"], match["second"], match["winner"]
        if first not in rating or second not in rating or winner not in (first, second, DRAW):
            continue
        expected = 1.0 / (1.0 + 10 ** ((rating[second] - rating[first]) / 400.0))
        score = 0.5 if winner == DRAW else (1.0 if winner == first else 0.0)
        rating[first] += K * (score - expected)
        rating[second] -= K * (score - expected)
        if winner == DRAW:
            record[first][2] += 1
            record[second][2] += 1
        else:
            loser = second if winner == first else first
            record[winner][0] += 1
            record[loser][1] += 1
    return rating, record


def played(matches):
    return set(frozenset((match["first"], match["second"])) for match in matches)


def pairs_for(question, hypotheses, matches):
    """The matches a question still has to play, as (first, second) tuples."""
    names = [name for name in hypotheses if question_of(name) == question]
    if len(names) < 2:
        return []
    done = played(matches)
    if len(names) <= ROUND_ROBIN:
        return [(a, b) for i, a in enumerate(names) for b in names[i + 1:] if frozenset((a, b)) not in done]
    rating, record = ratings(hypotheses, matches)
    count = dict((name, sum(record[name])) for name in names)
    needed = int(math.ceil(math.log(len(names), 2))) + 1
    waiting = sorted((name for name in names if count[name] < needed), key=lambda name: (count[name], -rating[name]))
    if not waiting:
        return []
    fewest = count[waiting[0]]
    round_players = sorted((name for name in waiting if count[name] == fewest), key=lambda name: -rating[name])
    chosen, busy = [], set()
    for name in round_players:
        if name in busy:
            continue
        others = sorted(
            (other for other in names if other != name and other not in busy and frozenset((name, other)) not in done),
            key=lambda other: (other not in round_players, abs(rating[other] - rating[name])),
        )
        if others:
            chosen.append((name, others[0]))
            busy.update((name, others[0]))
    return chosen


def ratings_text(text):
    hypotheses = hypotheses_of(text)
    matches = matches_of(text)
    rating, record = ratings(hypotheses, matches)
    questions = [row["id"] for row in table(sections(text).get("Questions", ""), QUESTION_COLUMNS) or []]
    parts = []
    for question in questions:
        names = [name for name in hypotheses if question_of(name) == question]
        if len(names) < 2:
            continue
        ranked = sorted(names, key=lambda name: (-rating[name], name))
        lines = ["### " + question, "", "| rank | hypothesis | title | rating | won | lost | drawn |",
                 "|---|---|---|---|---|---|---|"]
        for place, name in enumerate(ranked, 1):
            won, lost, drawn = record[name]
            lines.append("| {} | {} | {} | {} | {} | {} | {} |".format(
                place, name, hypotheses[name]["title"], int(round(rating[name])), won, lost, drawn))
        parts.append("\n".join(lines))
    if not parts:
        return "No question has two hypotheses or more, so nothing was played.\n"
    return "\n\n".join(parts) + "\n"


def rate(path):
    text = read(path)
    if not RATINGS.search(text):
        raise Refusal("{} has no ratings markers; the Ratings section must keep them.".format(path))
    updated = RATINGS.sub(lambda match: match.group(1) + ratings_text(text) + match.group(3), text, count=1)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(updated)
    print("ratings written to {}".format(path))
    return 0


def pairs(path):
    text = read(path)
    hypotheses = hypotheses_of(text)
    matches = matches_of(text)
    questions = [row["id"] for row in table(sections(text).get("Questions", ""), QUESTION_COLUMNS) or []]
    found = [pair for question in questions for pair in pairs_for(question, hypotheses, matches)]
    for first, second in found:
        print("{} {}".format(first, second))
    if not found:
        print("no matches left to play")
    return 0


def form_problems(text):
    problems = []
    title = text.splitlines()[0] if text else ""
    if not title.startswith("# Brainstorm:"):
        problems.append("the first line must read '# Brainstorm: <title>'")
    elif "TITLE" in title:
        problems.append("the title line still reads TITLE")
    found = sections(text)
    if list(found) != SECTIONS:
        problems.append("the sections must be, in order: {}".format(", ".join(SECTIONS)))
    if not COMMENT.sub("", found.get("Idea", "")).strip():
        problems.append("the section Idea is empty")
    return problems


def content_problems(text):
    problems = []
    questions = table(sections(text).get("Questions", ""), QUESTION_COLUMNS)
    if questions is None:
        return ["the Questions table is missing its header"]
    ids = [row["id"] for row in questions]
    if not ids:
        problems.append("there are no questions")
    for row in questions:
        if not QUESTION_ID.match(row["id"]):
            problems.append("the question id {} must read q<number>".format(row["id"]))
        if not row["question"]:
            problems.append("the question {} is empty".format(row["id"]))
    for name in set(name for name in ids if ids.count(name) > 1):
        problems.append("the question {} is listed twice".format(name))
    hypotheses = hypotheses_of(text)
    for name, block in hypotheses.items():
        if question_of(name) not in ids:
            problems.append("{} belongs to no question in the Questions table".format(name))
        if not block["title"]:
            problems.append("{} has no title".format(name))
        for field in FIELDS:
            if not block.get(field):
                problems.append("{} lacks {}".format(name, field))
        if block.get("Question") and block["Question"] != question_of(name):
            problems.append("{} names the question {}, but its id says {}".format(name, block["Question"], question_of(name)))
    for question in ids:
        if not any(question_of(name) == question for name in hypotheses):
            problems.append("the question {} has no hypothesis".format(question))
    matches = table(sections(text).get("Matches", ""), MATCH_COLUMNS)
    if matches is None:
        return problems + ["the Matches table is missing its header"]
    seen = set()
    for number, match in enumerate(matches, 1):
        label = "match {}".format(match["match"] or number)
        if match["match"] != str(number):
            problems.append("{}: matches are numbered 1, 2, ... in the order played; expected {}".format(label, number))
        first, second = match["first"], match["second"]
        for name in (first, second):
            if name not in hypotheses:
                problems.append("{}: {} is not a hypothesis".format(label, name))
        if first == second or question_of(first) != question_of(second):
            problems.append("{}: a match is between two hypotheses of one question".format(label))
        if match["winner"] not in (first, second, DRAW):
            problems.append("{}: the winner must be {}, {} or draw".format(label, first, second))
        if not match["reason"]:
            problems.append("{}: the judge's reason is missing".format(label))
        pair = frozenset((first, second))
        if pair in seen:
            problems.append("{}: {} and {} already met".format(label, first, second))
        seen.add(pair)
    for question in ids:
        if pairs_for(question, hypotheses, matches):
            problems.append("the tournament of {} is not finished; tournament.py pairs lists the matches to play".format(question))
    ratings_found = RATINGS.search(text)
    if not ratings_found:
        problems.append("the Ratings section lost its markers")
    elif ratings_found.group(2) != ratings_text(text):
        problems.append("the Ratings section does not match the matches; run tournament.py rate")
    roadmap = table(sections(text).get("Roadmap", ""), ROADMAP_COLUMNS)
    if roadmap is None:
        problems.append("the Roadmap table is missing its header")
    for row in roadmap or []:
        if row["hypothesis"] not in hypotheses:
            problems.append("the Roadmap names {}, which is not a hypothesis".format(row["hypothesis"]))
        if not row["roadmap item"]:
            problems.append("the Roadmap row of {} names no item".format(row["hypothesis"]))
    return problems


def check(paths):
    failed = False
    for path in paths:
        try:
            text = read(path)
        except OSError as error:
            print("{}: {}".format(path, error), file=sys.stderr)
            failed = True
            continue
        problems = form_problems(text) + content_problems(text)
        for problem in problems:
            print("{}: {}".format(path, problem), file=sys.stderr)
        failed = failed or bool(problems)
    if not failed:
        print("{} brainstorm(s) checked, no problems".format(len(paths)))
    return 1 if failed else 0


def new(slug):
    if not SLUG.match(slug):
        raise Refusal("The slug may hold lowercase letters, digits and single hyphens only.")
    try:
        project = worktrees.project_folder()
    except worktrees.Refusal:
        project = os.getcwd()
    today = datetime.date.today().isoformat()
    path = os.path.join(project, FOLDER, "{}-{}.md".format(today, slug))
    if os.path.exists(path):
        raise Refusal("The brainstorm {} already exists.".format(os.path.basename(path)))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(read(TEMPLATE).replace("DATE", today))
    print(path)
    return 0


def main():
    parser = argparse.ArgumentParser(description="Brainstorms ranked by an Elo tournament of debates.")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("new", help="start a brainstorm in brainstorms/ of the project folder").add_argument("slug")
    commands.add_parser("pairs", help="print the matches to play next").add_argument("brainstorm")
    commands.add_parser("rate", help="write the Ratings section from the matches").add_argument("brainstorm")
    commands.add_parser("check", help="list the problems of brainstorm files").add_argument("brainstorms", nargs="+")
    options = parser.parse_args()
    try:
        if options.command == "new":
            return new(options.slug)
        if options.command == "pairs":
            return pairs(options.brainstorm)
        if options.command == "rate":
            return rate(options.brainstorm)
        if options.command == "check":
            return check(options.brainstorms)
        parser.print_help()
        return 2
    except (Refusal, OSError) as refusal:
        print("tournament: {}".format(refusal), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
