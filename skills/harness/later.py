#!/usr/bin/env python3
"""The reading queue: papers and topics captured now, triaged and routed later.

literature/later.md of the project folder is shared by every session (see
shared.py): later.py writes it there, from a worktree too, and you commit it
with shared.py. One entry per paper or topic, from literature-template/LATER.md;
an entry is never deleted.

    python3 .agents/skills/harness/later.py add <key> --by <project|experiment> --phrase "<why it came up>"
    python3 .agents/skills/harness/later.py list [--all] [--by <experiment>]
    python3 .agents/skills/harness/later.py triage <key> --why-read ... --why-skip ... --priority high|normal|low \\
        --why "<the user's reason>" --question <roadmap slug|none> --next ingest|investigate|literature|brainstorm|drop
    python3 .agents/skills/harness/later.py route <key> --to note:<key>|search:<path>|investigation:<path>|brainstorm:<path>
    python3 .agents/skills/harness/later.py drop <key> --why "<why>"   (only after the user agrees)
    python3 .agents/skills/harness/later.py rank [--agent <key> --fit <question>=<0-1> ...]
    python3 .agents/skills/harness/later.py check

A key is doi:, arxiv:, pmid: or url: with its identifier, or topic:<slug>.
add refuses a paper already in the queue, in a literature note (its BibTeX
doi, eprint or url), in a search's records, or decided ingest or skip in an
investigation's Papers to read; it names where. A pmid is only matched against
the queue and the records. route needs a triaged entry and a target of the kind
its Next names, and the target must exist. rank writes Fit words, the word
overlap of each entry with each open roadmap question (files backend only), or
with --agent the 0-1 estimates of a fresh agent as Fit agent, labelled
uncalibrated: hints for the order of list, never decisions. list shows the
untriaged entries first, then by priority and fit, and warns how many wait and
for how long. Nothing refuses other work because of the queue. check lists the
problems of the file and exits with 1 when there are any.
"""

import argparse
import collections
import csv
import datetime
import glob
import os
import re
import sys

sys.dont_write_bytecode = True  # no __pycache__ in the project's committed harness
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import capture  # noqa: E402
import roadmap  # noqa: E402
import searches  # noqa: E402
import worktrees  # noqa: E402
from worktrees import Refusal  # noqa: E402

QUEUE = os.path.join("literature", "later.md")
TEMPLATE = os.path.join(HERE, "literature-template", "LATER.md")
TITLE = "# Reading queue"
TOPIC = re.compile(r"^topic:[a-z0-9]+(-[a-z0-9]+)*$")
HEADING = re.compile(r"^## +(.*?)\s*$")
FIELD = re.compile(r"^\*\*([A-Za-z ]+):\*\* *(.*?)\s*$")
COMMENT = re.compile(r"<!--.*?-->", flags=re.DOTALL)
CAPTURED = re.compile(r"^(\d{4}-\d{2}-\d{2}) by (\S+): +(\S.*)$")
DROPPED = re.compile(r"^dropped: +(\S.*?) +\(approved by the user (\d{4}-\d{2}-\d{2})\)$")
ROUTED = re.compile(r"^routed: +(note|search|investigation|brainstorm):(\S+)$")
FIT = re.compile(r"^([a-z0-9]+(?:-[a-z0-9]+)*) +([01](?:\.\d+)?)$")
AGENT_LABEL = re.compile(r"^(.*?) +\(uncalibrated estimate, (\d{4}-\d{2}-\d{2})\)$")
PRIORITIES = ("high", "normal", "low")
NEXT = ("ingest", "investigate", "literature", "brainstorm", "drop")
TARGET = {"ingest": "note", "investigate": "investigation", "literature": "search", "brainstorm": "brainstorm"}
TRIAGE = ["Why read", "Why skip", "Priority", "Why", "Question", "Next"]
FIELDS = ["Captured", "Status"] + TRIAGE + ["Fit words", "Fit agent"]
STALE_DAYS = 30
WORD = re.compile(r"[a-z][a-z0-9]{2,}")
STOP = set("""about above after again against also among and any are because been before being below between both
but can could does doing down during each few for from further had has have having her here hers him his how into its
itself just more most not now off once only other our out over own same she should some such than that the their them
then there these they this those through too under until very was were what when where which while who whom why will
with would you your paper method methods using used use study results show shows new based""".split())
BIBFIELD = re.compile(r"(?im)^\s*(doi|eprint|url)\s*=\s*[{\"]\s*(.+?)\s*[}\"]\s*,?\s*$")


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def write(path, text):
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def project():
    return worktrees.project_folder()


def queue_path(folder):
    return os.path.join(folder, QUEUE)


def valid_key(key):
    return bool(searches.KEY.match(key) or TOPIC.match(key))


def normalized(key):
    """A key in the form the duplicate check compares: lower case, no doi resolver prefix."""
    kind, _, value = key.partition(":")
    value = value.strip()
    if kind == "doi":
        value = re.sub(r"^https?://(dx\.)?doi\.org/", "", value, flags=re.I).lower()
    elif kind == "url":
        value = value.rstrip("/")
    return "{}:{}".format(kind.lower(), value.lower() if kind != "url" else value)


def parse(text):
    """(entries, problems): entries is an OrderedDict key -> OrderedDict field -> value, in file order."""
    entries, problems = collections.OrderedDict(), []
    body = COMMENT.sub("", text)
    lines = body.splitlines()
    if not lines or lines[0].strip() != TITLE:
        problems.append("{}: the first line must be '{}'".format(QUEUE, TITLE))
    current = None
    for number, line in enumerate(lines[1:], 2):
        if not line.strip():
            continue
        heading = HEADING.match(line)
        if heading:
            key = heading.group(1)
            if not valid_key(key):
                problems.append("{} line {}: '{}' is not a doi:, arxiv:, pmid:, url: or topic:<slug> key".format(
                    QUEUE, number, key))
            if normalized(key) in (normalized(other) for other in entries):
                problems.append("{} line {}: {} is in the queue twice".format(QUEUE, number, key))
            current = entries.setdefault(key, collections.OrderedDict())
            continue
        field = FIELD.match(line)
        if current is None or not field:
            problems.append("{} line {}: expected an entry heading '## <key>' or a '**Field:** value' line".format(
                QUEUE, number))
            continue
        name, value = field.group(1), field.group(2)
        if name not in FIELDS:
            problems.append("{} line {}: unknown field '{}'".format(QUEUE, number, name))
        elif name in current:
            problems.append("{} line {}: '{}' appears twice in its entry".format(QUEUE, number, name))
        else:
            current[name] = value
    return entries, problems


def load(folder):
    path = queue_path(folder)
    if not os.path.exists(path):
        return collections.OrderedDict(), []
    if os.path.islink(path) or not os.path.isfile(path):
        return collections.OrderedDict(), ["{} must be a regular file, not a link or directory".format(QUEUE)]
    return parse(read(path))


def render(entries):
    """The queue file: the template's title and comment, then each entry."""
    head = read(TEMPLATE).rstrip() + "\n"
    blocks = []
    for key, fields in entries.items():
        lines = ["## " + key] + ["**{}:** {}".format(name, fields[name]) for name in FIELDS if name in fields]
        blocks.append("\n".join(lines))
    return head + "".join("\n" + block + "\n" for block in blocks)


def save(folder, entries):
    path = queue_path(folder)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    write(path, render(entries))
    return path


def initialize(folder):
    """Make the queue from the template when it is missing; keep an existing one; commit nothing."""
    path = queue_path(folder)
    if os.path.lexists(path):
        if os.path.islink(path) or not os.path.isfile(path):
            raise OSError("{} must be a regular file, not a link or directory.".format(QUEUE))
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    write(path, read(TEMPLATE))
    return True


def status_of(fields):
    status = fields.get("Status", "")
    if status in ("new", "triaged"):
        return status
    if ROUTED.match(status):
        return "routed"
    if DROPPED.match(status):
        return "dropped"
    return None


def target_path(kind, value):
    """The path a routed target names, relative to the project folder, or None when the form is wrong."""
    if ".." in value.split("/") or os.path.isabs(value):
        return None
    if kind == "note":
        return os.path.join("literature", "notes", value + ".md") if re.match(r"^[0-9]{4}(-[a-z0-9]+){2,}$", value) \
            else None
    prefix = {"search": "literature/searches/", "investigation": "literature/research/",
              "brainstorm": "brainstorms/"}[kind]
    return value if value.startswith(prefix) else None


def target_problem(folder, kind, value):
    path = target_path(kind, value)
    if path is None:
        where = {"note": "a note name such as 2024-silva-docking", "search": "a path under literature/searches/",
                 "investigation": "a folder under literature/research/", "brainstorm": "a path under brainstorms/"}
        return "the {} target '{}' must be {}".format(kind, value, where[kind])
    full = os.path.join(folder, path)
    exists = os.path.isdir(full) if kind == "investigation" else os.path.isfile(full)
    if not exists:
        return "the {} target {} does not exist in the project folder".format(kind, path)
    return None


def fit_pairs(value):
    """The (question, score) pairs of a Fit line, or None when the form is wrong."""
    pairs = []
    for part in [part.strip() for part in value.split(",") if part.strip()]:
        found = FIT.match(part)
        if not found or float(found.group(2)) > 1:
            return None
        pairs.append((found.group(1), float(found.group(2))))
    return pairs


def entry_problems(folder, key, fields):
    problems = []
    where = "{} {}".format(QUEUE, key)
    for name in ("Captured", "Status"):
        if name not in fields:
            problems.append("{}: lacks **{}:**".format(where, name))
    captured = CAPTURED.match(fields.get("Captured", ""))
    if "Captured" in fields:
        if not captured or not capture.dated(captured.group(1)):
            problems.append("{}: Captured must read '<YYYY-MM-DD> by <project or experiment>: <why>'".format(where))
        elif captured.group(2) != "project" and not capture.experiment_exists(folder, captured.group(2)):
            problems.append("{}: Captured names {}, which is neither project nor an experiment".format(
                where, captured.group(2)))
    status = status_of(fields)
    if "Status" in fields and status is None:
        problems.append("{}: Status must be new, triaged, routed: <kind>:<target> or "
                        "dropped: <why> (approved by the user YYYY-MM-DD)".format(where))
    triage_found = [name for name in TRIAGE if name in fields]
    if status in ("triaged", "routed"):
        missing = [name for name in TRIAGE if not fields.get(name, "").strip()]
        if missing:
            problems.append("{}: a {} entry needs {}".format(where, status, ", ".join(missing)))
    elif status == "new" and triage_found:
        problems.append("{}: a new entry has triage fields ({}); set Status with later.py triage".format(
            where, ", ".join(triage_found)))
    if fields.get("Priority") and fields["Priority"] not in PRIORITIES:
        problems.append("{}: Priority must be high, normal or low".format(where))
    if fields.get("Next") and fields["Next"] not in NEXT:
        problems.append("{}: Next must be one of {}".format(where, ", ".join(NEXT)))
    routed = ROUTED.match(fields.get("Status", ""))
    if routed:
        kind, value = routed.groups()
        if fields.get("Next") in TARGET and TARGET[fields["Next"]] != kind:
            problems.append("{}: Next is {} but the entry is routed to a {}".format(where, fields["Next"], kind))
        problem = target_problem(folder, kind, value)
        if problem:
            problems.append("{}: {}".format(where, problem))
    dropped = DROPPED.match(fields.get("Status", ""))
    if dropped and not capture.dated(dropped.group(2)):
        problems.append("{}: the approval date of the drop is not a date".format(where))
    if "Fit words" in fields and fit_pairs(fields["Fit words"]) is None:
        problems.append("{}: Fit words must read '<question> <0-1>, ...'".format(where))
    if "Fit agent" in fields:
        label = AGENT_LABEL.match(fields["Fit agent"])
        if not label or fit_pairs(label.group(1)) is None or not capture.dated(label.group(2)):
            problems.append("{}: Fit agent must read '<question> <0-1>, ... (uncalibrated estimate, YYYY-MM-DD)'".format(
                where))
    return problems


def problems_of(folder):
    entries, problems = load(folder)
    for key, fields in entries.items():
        problems.extend(entry_problems(folder, key, fields))
    return problems


def waiting(entries, today=None):
    """(count, days) of the untriaged entries: how many, and the age of the oldest in days."""
    today = today or datetime.date.today()
    ages = []
    for fields in entries.values():
        if status_of(fields) != "new":
            continue
        found = CAPTURED.match(fields.get("Captured", ""))
        if found and capture.dated(found.group(1)):
            ages.append((today - datetime.datetime.strptime(found.group(1), "%Y-%m-%d").date()).days)
        else:
            ages.append(0)
    return len(ages), max(ages) if ages else 0


def summary(folder):
    """One line on the queue for status.py, or None when nothing waits."""
    entries, problems = load(folder)
    if problems or any(entry_problems(folder, key, fields) for key, fields in entries.items()):
        return "reading queue: {} has problems; run later.py check".format(QUEUE)
    count, days = waiting(entries)
    if not count:
        return None
    return "reading queue: {} untriaged, the oldest captured {} days ago (the later skill)".format(count, days)


# -- the duplicate check --------------------------------------------------------------------------------


def note_keys(folder):
    """normalized key -> note name, from the BibTeX of every literature note."""
    found = {}
    for path in sorted(glob.glob(os.path.join(folder, "literature", "notes", "*.md"))):
        name = os.path.splitext(os.path.basename(path))[0]
        for field, value in BIBFIELD.findall(read(path)):
            kind = {"doi": "doi", "eprint": "arxiv", "url": "url"}[field.lower()]
            found.setdefault(normalized("{}:{}".format(kind, value)), name)
    return found


def record_keys(folder):
    """normalized key -> search file, from the records of every literature search."""
    found = {}
    for path in sorted(glob.glob(os.path.join(folder, "literature", "searches", "*.csv"))):
        try:
            with open(path, encoding="utf-8", newline="") as handle:
                for row in csv.DictReader(handle):
                    if row.get("key"):
                        found.setdefault(normalized(row["key"]), os.path.relpath(path, folder))
        except (OSError, csv.Error, UnicodeDecodeError):
            continue
    return found


def investigation_keys(folder):
    """normalized key -> (report, decision), from the Papers to read of every investigation."""
    found = {}
    for path in sorted(glob.glob(os.path.join(folder, "literature", "research", "*", "report.md"))):
        parts = roadmap.sections(read(path))
        rows = searches.table(parts.get("Papers to read", ""), ["key", "title", "why", "decision"]) or []
        for row in rows:
            if row.get("key"):
                found.setdefault(normalized(row["key"]), (os.path.relpath(path, folder), row.get("decision", "")))
    return found


def duplicate(folder, key, entries):
    """Where a key already is, in words, or None."""
    wanted = normalized(key)
    for other in entries:
        if normalized(other) == wanted:
            return "it is already in the queue as {}".format(other)
    if key.startswith("topic:"):
        return None
    if not key.startswith("pmid:"):
        note = note_keys(folder).get(wanted)
        if note:
            return "the literature note {} already holds it".format(note)
    search = record_keys(folder).get(wanted)
    if search:
        return "the search records {} already hold it".format(search)
    if not key.startswith("pmid:"):
        report = investigation_keys(folder).get(wanted)
        if report and report[1] in ("ingest", "skip"):
            return "the investigation {} already decided it: {}".format(report[0], report[1])
    return None


# -- ranking ---------------------------------------------------------------------------------------------


def words(text):
    return set(word for word in WORD.findall(text.lower().replace("-", " ")) if word not in STOP)


def open_questions(folder):
    """slug -> words of each open roadmap question (files backend), or None when the backend is not files."""
    settings, _ = roadmap.settings_of(folder)
    setting = settings.get("roadmap")
    if isinstance(setting, dict) and setting.get("backend") not in (None, "files"):
        return None
    questions = collections.OrderedDict()
    for path in roadmap.question_paths(folder):
        text = read(path)
        status = roadmap.status_of(text) or ""
        if status != "open" and not roadmap.IN_EXPERIMENT.match(status):
            continue
        parts = roadmap.sections(text)
        title = roadmap.TITLE.search(text)
        questions[roadmap.slug_of(path)] = words(" ".join(
            [title.group(1) if title else ""] + [parts.get(name, "") for name in ("Question", "Hypothesis")]))
    return questions


def entry_words(key, fields):
    text = [key.split(":", 1)[1] if key.startswith("topic:") else ""]
    captured = CAPTURED.match(fields.get("Captured", ""))
    text.append(captured.group(3) if captured else fields.get("Captured", ""))
    text.extend(fields.get(name, "") for name in ("Why read", "Why"))
    return words(" ".join(text))


def overlap(first, second):
    if not first or not second:
        return 0.0
    return len(first & second) / float(len(first | second))


def best_fit(fields):
    """The best score of an entry: its agent estimate when there is one, else its word overlap."""
    if "Fit agent" in fields:
        label = AGENT_LABEL.match(fields["Fit agent"])
        pairs = fit_pairs(label.group(1)) if label else None
    else:
        pairs = fit_pairs(fields.get("Fit words", "")) if fields.get("Fit words") else None
    return max([score for _, score in pairs or []] or [0.0])


# -- commands --------------------------------------------------------------------------------------------


def refuse_problems(folder):
    problems = problems_of(folder)
    if problems:
        raise Refusal("{} has problems; fix them first:\n- {}".format(QUEUE, "\n- ".join(problems)))


def entry(entries, key):
    if key not in entries:
        raise Refusal("{} is not in the queue. later.py list --all shows the entries.".format(key))
    return entries[key]


def add(key, by, phrase):
    folder = project()
    if not valid_key(key):
        raise Refusal("'{}' is not a key: use doi:, arxiv:, pmid: or url: with the identifier, or topic:<slug>.".format(
            key))
    if not phrase.strip():
        raise Refusal("Say in --phrase why it came up.")
    if by != "project" and not capture.experiment_exists(folder, by):
        raise Refusal("--by must be project or the name of an experiment; {} is neither.".format(by))
    refuse_problems(folder)
    entries, _ = load(folder)
    found = duplicate(folder, key, entries)
    if found:
        raise Refusal("Not added: {}.".format(found))
    entries[key] = collections.OrderedDict([
        ("Captured", "{} by {}: {}".format(datetime.date.today().isoformat(), by, " ".join(phrase.split()))),
        ("Status", "new")])
    path = save(folder, entries)
    print(path)
    print("Commit it: python3 .agents/skills/harness/shared.py commit -m \"Queue {}\" {}".format(key, QUEUE))


def triage(key, why_read, why_skip, priority, why, question, next_step):
    folder = project()
    refuse_problems(folder)
    entries, _ = load(folder)
    fields = entry(entries, key)
    if status_of(fields) not in ("new", "triaged"):
        raise Refusal("{} is already {}; it cannot be triaged again.".format(key, status_of(fields)))
    values = [why_read, why_skip, why, question]
    if not all(value.strip() for value in values):
        raise Refusal("Give every field: --why-read, --why-skip, --why and --question (a roadmap question or none).")
    questions = open_questions(folder)
    if question != "none":
        if not roadmap.SLUG.match(question):
            raise Refusal("--question must be a roadmap question's slug or none.")
        if questions is not None and question not in questions:
            raise Refusal("There is no open roadmap question {} in roadmap/.".format(question))
    for name, value in (("Why read", why_read), ("Why skip", why_skip), ("Priority", priority), ("Why", why),
                        ("Question", question), ("Next", next_step)):
        fields[name] = " ".join(value.split())
    fields["Status"] = "triaged"
    print(save(folder, entries))
    if questions is None and question != "none":
        print("warning: the roadmap is not kept in files, so the question {} was not checked".format(question))


def route(key, to):
    folder = project()
    refuse_problems(folder)
    entries, _ = load(folder)
    fields = entry(entries, key)
    if status_of(fields) != "triaged":
        raise Refusal("Triage {} first (later.py triage); it is {}.".format(key, status_of(fields)))
    kind, _, value = to.partition(":")
    if kind not in TARGET.values() or not value:
        raise Refusal("--to must be note:<key>, search:<path>, investigation:<path> or brainstorm:<path>.")
    if fields["Next"] == "drop":
        raise Refusal("The Next step of {} is drop: use later.py drop once the user agrees.".format(key))
    if TARGET[fields["Next"]] != kind:
        raise Refusal("The Next step of {} is {}, so it is routed to a {}, not a {}.".format(
            key, fields["Next"], TARGET[fields["Next"]], kind))
    problem = target_problem(folder, kind, value.rstrip("/"))
    if problem:
        raise Refusal("Not routed: {}.".format(problem))
    fields["Status"] = "routed: {}:{}".format(kind, value.rstrip("/"))
    print(save(folder, entries))


def drop(key, why):
    folder = project()
    refuse_problems(folder)
    entries, _ = load(folder)
    fields = entry(entries, key)
    if status_of(fields) not in ("new", "triaged"):
        raise Refusal("{} is already {}.".format(key, status_of(fields)))
    if not why.strip():
        raise Refusal("Say in --why why it is dropped.")
    fields["Status"] = "dropped: {} (approved by the user {})".format(" ".join(why.split()),
                                                                     datetime.date.today().isoformat())
    print(save(folder, entries))


def rank(agent_key=None, fits=None):
    folder = project()
    refuse_problems(folder)
    entries, _ = load(folder)
    questions = open_questions(folder)
    if questions is None:
        print("warning: the roadmap is not kept in files; nothing ranked")
        return
    if agent_key:
        fields = entry(entries, agent_key)
        pairs = []
        for item in fits or []:
            slug, _, score = item.partition("=")
            try:
                value = float(score)
            except ValueError:
                value = -1.0
            if slug not in questions or not 0 <= value <= 1:
                raise Refusal("--fit {}: give an open roadmap question and a score from 0 to 1.".format(item))
            pairs.append("{} {:.2f}".format(slug, value))
        if not pairs:
            raise Refusal("Give at least one --fit <question>=<score>.")
        fields["Fit agent"] = "{} (uncalibrated estimate, {})".format(", ".join(pairs), datetime.date.today().isoformat())
    else:
        for key, fields in entries.items():
            if status_of(fields) not in ("new", "triaged"):
                continue
            mine = entry_words(key, fields)
            scores = sorted(((overlap(mine, theirs), slug) for slug, theirs in questions.items()), reverse=True)
            kept = ["{} {:.2f}".format(slug, score) for score, slug in scores[:3] if score > 0]
            if kept:
                fields["Fit words"] = ", ".join(kept)
            else:
                fields.pop("Fit words", None)
    print(save(folder, entries))


def listing(everything=False, by=None):
    folder = project()
    entries, problems = load(folder)
    for problem in problems:
        print("problem: " + problem)
    order = {"new": 0, "triaged": 1, "routed": 2, "dropped": 3}
    rows = []
    for key, fields in entries.items():
        status = status_of(fields)
        if not everything and status not in ("new", "triaged"):
            continue
        captured = CAPTURED.match(fields.get("Captured", ""))
        if by and (not captured or captured.group(2) != by):
            continue
        rows.append((order.get(status or "", 4),
                     PRIORITIES.index(fields["Priority"]) if fields.get("Priority") in PRIORITIES else 1,
                     -best_fit(fields), captured.group(1) if captured else "", key, fields))
    for _, _, _, _, key, fields in sorted(rows, key=lambda row: row[:5]):
        captured = CAPTURED.match(fields.get("Captured", ""))
        line = "{}  [{}]".format(key, fields.get("Status", "?"))
        if fields.get("Priority"):
            line += " {} -> {}".format(fields["Priority"], fields.get("Next", "?"))
        print(line)
        print("    {}".format(captured.group(3) if captured else fields.get("Captured", "")))
        for name in ("Fit agent", "Fit words"):
            if name in fields:
                print("    {}: {}".format(name, fields[name]))
    if not rows:
        print("The queue holds no {}entries.".format("" if everything else "open "))
    count, days = waiting(entries)
    if count:
        print("warning: {} untriaged {}; the oldest was captured {} days ago{}".format(
            count, "entry" if count == 1 else "entries", days,
            " (over {}: triage with the later skill)".format(STALE_DAYS) if days > STALE_DAYS else ""))


def check():
    folder = project()
    problems = problems_of(folder)
    for problem in problems:
        print(problem)
    entries, _ = load(folder)
    count, days = waiting(entries)
    if count and days > STALE_DAYS:
        print("warning: {} untriaged, the oldest captured {} days ago".format(count, days))
    if problems:
        return 1
    print("{}: {} entries, no problems".format(QUEUE, len(entries)))
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command")
    commands.required = True
    added = commands.add_parser("add", help="queue a paper or a topic")
    added.add_argument("key")
    added.add_argument("--by", required=True, help="project, or the experiment it came up in")
    added.add_argument("--phrase", required=True, help="why it came up")
    listed = commands.add_parser("list", help="the open entries, untriaged first")
    listed.add_argument("--all", action="store_true", help="routed and dropped entries too")
    listed.add_argument("--by", help="only the entries captured by this experiment (or project)")
    triaged = commands.add_parser("triage", help="record the pitch and the user's decision")
    triaged.add_argument("key")
    triaged.add_argument("--why-read", required=True)
    triaged.add_argument("--why-skip", required=True)
    triaged.add_argument("--priority", required=True, choices=PRIORITIES)
    triaged.add_argument("--why", required=True, help="the user's reason")
    triaged.add_argument("--question", required=True, help="a roadmap question's slug, or none")
    triaged.add_argument("--next", required=True, choices=NEXT)
    routed = commands.add_parser("route", help="close an entry with what read it")
    routed.add_argument("key")
    routed.add_argument("--to", required=True)
    dropped = commands.add_parser("drop", help="close an entry the user drops")
    dropped.add_argument("key")
    dropped.add_argument("--why", required=True)
    ranked = commands.add_parser("rank", help="fit against the open roadmap questions")
    ranked.add_argument("--agent", help="record a fresh agent's estimates for this entry")
    ranked.add_argument("--fit", action="append", help="<question>=<0-1>, with --agent")
    commands.add_parser("check", help="the problems of the queue")
    args = parser.parse_args()
    try:
        if args.command == "add":
            add(args.key, args.by, args.phrase)
        elif args.command == "list":
            listing(args.all, args.by)
        elif args.command == "triage":
            triage(args.key, args.why_read, args.why_skip, args.priority, args.why, args.question, args.next)
        elif args.command == "route":
            route(args.key, args.to)
        elif args.command == "drop":
            drop(args.key, args.why)
        elif args.command == "rank":
            if args.fit and not args.agent:
                raise Refusal("--fit goes with --agent <key>.")
            rank(args.agent, args.fit)
        else:
            return check()
    except (Refusal, roadmap.Refusal) as refusal:
        print("later: {}".format(refusal), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
