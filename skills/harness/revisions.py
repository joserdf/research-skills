#!/usr/bin/env python3
"""The record of a text's revisions: each run of the revise skill, and what the user declined.

    python3 <harness>/revisions.py start FILE [--more "<the user's words>"]
    python3 <harness>/revisions.py record FILE LIST [LOG]
    python3 <harness>/revisions.py check FILE

The harness is the project's .agents/skills/harness/, or the harness folder
beside the revise skill's folder. The record is FILE.revise.md beside the text
(report.tex.revise.md for report.tex), committed with the text when it is in
git, so the next revision knows what the user declined and why:

    # Revise: report.tex

    ## Run 1

    **Date:** 2026-12-19

    - 1. [A2] line 12, "the passage": two claims in one sentence -- fixed
    - 2. [R1] line 30, "the passage": three sentences of one length -- declined: <the user's reason>

    ## Run 4

    **Date:** 2026-12-20
    **More:** <the user's words asking for a fourth run>

start opens the next run before the review and prints what the user declined in
the earlier runs, for the fresh reviewer. A text gets at most three runs: start
refuses a fourth unless --more gives the words in which the user asked for it.
A run started and never recorded is started again.

record writes the run's entries from the reviewer's list (LIST, the revise
skill's review format) and the run's patch log (LOG, patchlog.py): fixed when
the log applied or rewrote the entry, declined with the user's words when the
log dropped it, and open otherwise (the user did not choose it, or the log
skipped it). It refuses a log that still has an escalated entry or one without
a status. Write the user's reason in each open entry: declined: <their words>.

A reviewer raises a declined entry again only with new evidence, with a line
'recurs: run <r> #<n>: <what is new>' in its entry; record carries it into the
record as '(recurs run <r> #<n>: <what is new>)'.

check fails (exit 1) when a run is not numbered in order or has no date, a run
past the third has no More line, a run has no entries, an entry is open or
declined without a reason, or a recurs mark names nothing declined in an
earlier run or says nothing new. Standard library only, so it runs on Python 3.6.
"""

import argparse
import datetime
import os
import re
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import patchlog  # noqa: E402

MAX_RUNS = 3
SUFFIX = ".revise.md"
TITLE = re.compile(r"^# Revise: *(.+?)\s*$")
RUN = re.compile(r"^## Run (\d+)\s*$", flags=re.MULTILINE)
FIELD = re.compile(r"^\*\*([A-Za-z]+):\*\* *(.*?)\s*$", flags=re.MULTILINE)
ENTRY = re.compile(r"^- (\d+)\. \[([^\]]+)\] (.*)\s+--\s+(fixed|open|declined(?::.*)?)\s*$")
RECURS = re.compile(r"\(recurs\b([^)]*)\)")
RECURS_MARK = re.compile(r"^ run (\d+) #(\d+): *(.*?)\s*$")
LIST_RECURS = re.compile(r"^\s+recurs:\s*(.*?)\s*$", flags=re.IGNORECASE)
COMMENT = re.compile(r"<!--.*?-->", flags=re.DOTALL)
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

HEADER = """# Revise: {name}

<!-- One run per revision of {name}, written by revisions.py. An entry is
fixed, declined: <the user's reason>, or open until the user gives one. The
next revision's reviewer gets the declined entries and raises one again only
with new evidence, marked (recurs run <r> #<n>: <what is new>). -->
"""


class Refusal(Exception):
    pass


def record_path(file):
    return file + SUFFIX


def read(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read()
    except (OSError, UnicodeDecodeError) as error:
        raise Refusal("cannot read {}: {}".format(path, getattr(error, "strerror", None) or error))


def write(path, text):
    try:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
    except OSError as error:
        raise Refusal("cannot write {}: {}".format(path, error.strerror or error))


def squeeze(text):
    return " ".join((text or "").split())


def runs(text):
    """Each run of a record as a dict: number, fields, entries (number, pattern, body, status) and stray lines."""
    text = COMMENT.sub("", text)
    found = list(RUN.finditer(text))
    result = []
    for index, match in enumerate(found):
        end = found[index + 1].start() if index + 1 < len(found) else len(text)
        body = text[match.end():end]
        entries, stray = [], []
        for line in body.splitlines():
            if not line.startswith("- "):
                continue
            entry = ENTRY.match(line.strip())
            if entry:
                entries.append((int(entry.group(1)), entry.group(2), entry.group(3), entry.group(4)))
            else:
                stray.append(line.strip())
        result.append({"number": int(match.group(1)), "fields": dict(FIELD.findall(body)),
                       "entries": entries, "stray": stray})
    return result


def declined(found):
    """The declined entries of these runs, keyed by (run, number), with their pattern, text and reason."""
    return {(run["number"], number): (pattern, body, status[len("declined:"):].strip())
            for run in found for number, pattern, body, status in run["entries"]
            if status.startswith("declined:") and status[len("declined:"):].strip()}


def ledger(name, found):
    """The declined entries of earlier runs as Markdown, for the fresh reviewer."""
    items = declined(found)
    lines = ["# Declined in earlier revisions of {}".format(name), ""]
    if not items:
        return "\n".join(lines + ["Nothing declined yet.", ""])
    lines += ["The user declined these, for the reasons given. Do not list one again unless you have",
              "new evidence; then add to your entry a line 'recurs: run <r> #<n>: <what is new>'.", ""]
    for (run, number), (pattern, body, reason) in sorted(items.items()):
        lines.append("- run {} #{} [{}] {} -- declined: {}".format(run, number, pattern, body, reason))
    return "\n".join(lines + [""])


def start(file, more=None):
    """Open the next run of FILE's record; return the ledger of the earlier runs."""
    if not os.path.isfile(file):
        raise Refusal("there is no file {}".format(file))
    path = record_path(file)
    name = os.path.basename(file)
    text = read(path) if os.path.isfile(path) else HEADER.format(name=name)
    found = runs(text)
    if found and not found[-1]["entries"]:
        number = found[-1]["number"]
        text = text[:list(RUN.finditer(text))[-1].start()].rstrip("\n") + "\n"
        found = found[:-1]
        print("revisions: run {} was started and never recorded; starting it again.".format(number),
              file=sys.stderr)
    else:
        number = found[-1]["number"] + 1 if found else 1
    more = squeeze(more)
    if number > MAX_RUNS and not more:
        raise Refusal("{} already has {} runs. Show the user what each run fixed and declined, and ask "
                      "whether another revision is worth it; pass --more with their words only when they "
                      "ask for one.".format(path, number - 1))
    lines = ["", "## Run {}".format(number), "", "**Date:** {}".format(datetime.date.today().isoformat())]
    if more:
        lines.append("**More:** {}".format(more))
    write(path, text.rstrip("\n") + "\n" + "\n".join(lines) + "\n")
    print("revisions: run {} opened in {}".format(number, path), file=sys.stderr)
    return ledger(name, found)


def list_entries(text):
    """The entries of a reviewer's list: number, pattern, location, quote, problem and recurs line."""
    entries, current = [], None
    for line in text.split("\n"):
        begin = patchlog.REVISE_ENTRY.match(line)
        if begin:
            current = {"number": int(begin.group(1)), "pattern": begin.group(2).strip(),
                       "where": begin.group(3), "quote": "", "problem": "", "recurs": ""}
            entries.append(current)
            continue
        if current is None or not line.strip():
            continue
        recurs = LIST_RECURS.match(line)
        item = patchlog.REVISE_ITEM.match(line)
        if recurs:
            current["recurs"] = recurs.group(1)
        elif item and item.group(1).lower() == "problem":
            current["problem"] = item.group(2)
        elif not current["quote"] and patchlog.QUOTED.match(line):
            current["quote"] = patchlog.unquote(line)
    return entries


def statuses(log):
    """The status of each entry of a patch log, as fixed, declined or open; refused while one is unsettled."""
    if not log:
        return {}
    _header, entries, problems = patchlog.parse(log)
    if problems:
        raise Refusal("the patch log does not have its form: " + " ".join(problems))
    result, unsettled = {}, []
    for entry in entries:
        word, reason = patchlog.status_of(entry)
        if word in ("applied", "rewritten"):
            result[entry["number"]] = "fixed"
        elif word == "dropped":
            result[entry["number"]] = "declined: " + squeeze(reason)
        elif word == "skipped":
            result[entry["number"]] = "open"
        else:
            unsettled.append(str(entry["number"]))
    if unsettled:
        raise Refusal("the patch log still has entries escalated or without a status: {}. Settle them "
                      "(patchlog.py check) before recording the run.".format(", ".join(unsettled)))
    return result


def record(file, list_path, log=None):
    """Write the run's entries into the last run of FILE's record."""
    path = record_path(file)
    if not os.path.isfile(path):
        raise Refusal("{} has no record; run revisions.py start first.".format(file))
    text = read(path)
    found = runs(text)
    if not found or found[-1]["entries"]:
        raise Refusal("{} has no open run; run revisions.py start first.".format(path))
    entries = list_entries(read(list_path))
    if not entries:
        raise Refusal("{} holds no entries in the revise skill's review format.".format(list_path))
    done = statuses(log)
    lines = []
    for entry in entries:
        body = squeeze(entry["where"])
        if entry["quote"]:
            body += ', "{}"'.format(squeeze(entry["quote"]))
        if entry["problem"]:
            body += ": " + squeeze(entry["problem"])
        if entry["recurs"]:
            body += " (recurs {})".format(squeeze(entry["recurs"]))
        lines.append("- {}. [{}] {} -- {}".format(entry["number"], entry["pattern"], body,
                                                  done.get(entry["number"], "open")))
    write(path, text.rstrip("\n") + "\n\n" + "\n".join(lines) + "\n")
    left = sum(1 for line in lines if line.endswith("-- open"))
    print("revisions: recorded run {} in {}: {} entries, {} open".format(
        found[-1]["number"], path, len(lines), left), file=sys.stderr)
    return 0


def problems(file):
    """Why FILE's record is not complete."""
    path = record_path(file)
    name = os.path.basename(path)
    if not os.path.isfile(path):
        return ["{}: there is no record (revisions.py start).".format(name)]
    text = read(path)
    found = runs(text)
    result = []
    if not TITLE.match(text.split("\n", 1)[0]):
        result.append("{}: the first line must read '# Revise: <file>'.".format(name))
    if not found:
        return result + ["{}: it has no run.".format(name)]
    if [run["number"] for run in found] != list(range(1, len(found) + 1)):
        result.append("{}: the runs must be numbered 1, 2, 3 and so on.".format(name))
    for index, run in enumerate(found):
        where = "{}: run {}".format(name, run["number"])
        if not DATE.match(run["fields"].get("Date", "")):
            result.append("{}: the date line must read **Date:** YYYY-MM-DD.".format(where))
        if run["number"] > MAX_RUNS and not run["fields"].get("More", "").strip():
            result.append("{}: a run past the third needs the user's words on a **More:** line.".format(where))
        if not run["entries"]:
            result.append("{} has no entries: record it (revisions.py record).".format(where))
        result += ["{}: '{}' is not an entry '- N. [pattern] text -- fixed | declined: <reason> | open'.".format(
            where, line) for line in run["stray"]]
        left = [str(number) for number, _, _, status in run["entries"] if status == "open"]
        if left:
            result.append("{}: entries {} are open: ask the user and write declined: <their reason>.".format(
                where, ", ".join(left)))
        bare = [str(number) for number, _, _, status in run["entries"]
                if status.startswith("declined") and not status[len("declined"):].strip(" :")]
        if bare:
            result.append("{}: declined entries need the user's reason: {}.".format(where, ", ".join(bare)))
        earlier = declined(found[:index])
        for number, _pattern, body, _status in run["entries"]:
            for mark in RECURS.findall(body):
                parts = RECURS_MARK.match(mark)
                if not parts:
                    result.append("{} #{}: a recurs mark reads '(recurs run <r> #<n>: <what is new>)'.".format(
                        where, number))
                elif not parts.group(3):
                    result.append("{} #{}: the recurs mark must say what is new since run {} #{} was declined."
                                  .format(where, number, parts.group(1), parts.group(2)))
                elif (int(parts.group(1)), int(parts.group(2))) not in earlier:
                    result.append("{} #{}: run {} #{} is not an entry the user declined in an earlier run."
                                  .format(where, number, parts.group(1), parts.group(2)))
    return result


def check(file):
    found = problems(file)
    for problem in found:
        print("  - " + problem, file=sys.stderr)
    if not found:
        print("revisions: {} is complete.".format(record_path(file)), file=sys.stderr)
    return 1 if found else 0


def main(arguments=None):
    parser = argparse.ArgumentParser(description="The record of a text's revisions.")
    commands = parser.add_subparsers(dest="command")
    command = commands.add_parser("start", help="open the next run and print what was declined before")
    command.add_argument("file")
    command.add_argument("--more", metavar="WORDS", help="a run past the third: the user's words asking for it")
    command = commands.add_parser("record", help="write the run's entries from the list and the patch log")
    command.add_argument("file")
    command.add_argument("list", help="the reviewer's list, as saved")
    command.add_argument("log", nargs="?", help="the run's patch log, when a fix was chosen")
    command = commands.add_parser("check", help="list why the record is not complete")
    command.add_argument("file")
    options = parser.parse_args(arguments)
    try:
        if options.command == "start":
            if options.more is not None and not options.more.strip():
                raise Refusal("--more takes the words in which the user asked for another run.")
            print(start(options.file, options.more), end="")
            return 0
        if options.command == "record":
            return record(options.file, options.list, options.log)
        if options.command == "check":
            return check(options.file)
        parser.print_help()
        return 2
    except (Refusal, patchlog.Refusal) as refusal:
        print("revisions: {}".format(refusal), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
