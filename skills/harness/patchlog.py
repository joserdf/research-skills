#!/usr/bin/env python3
"""The patch log of a revision: each fix, and whether it was applied or escalated.

    python3 <harness>/patchlog.py new FILE ORIGINAL LOG [--findings LIST] [--only 1,3] [--cap WORDS]
    python3 <harness>/patchlog.py check LOG

The harness is the project's .agents/skills/harness/, or the harness folder
beside the revise skill's folder. The revise skill and the review skill's fixes
use it; reviews.py seal uses its check.

A revision only patches the text: each fix replaces a passage of a sentence or
two, and a fix that needs more (rewriting a paragraph or a section, moving
material) is escalated to the user instead of applied. The log, written before
the first fix, holds one entry per fix to make:

    # Patch log

    **File:** `report.tex`
    **Original:** `/tmp/revise-x1/report.tex` sha256:<hex>
    **Cap:** 40 words

    ## Patches

    ### 3. [A2] Two claims in one sentence
    - **Severity:** critical | major | minor
    - **Where:** line 12
    - **Quote:** "the passage as the reviewer quoted it"
    - **Fix:** the proposed wording
    - **Status:** applied | rewritten: <the user's approval> | escalated: <why> | skipped: <why> | dropped: <the user's words>

new writes it. FILE is the text being revised; ORIGINAL is the copy of it taken
before any fix (its sha256 is recorded). With --findings it fills the entries
from a list: the revise skill's review format ('N. [pattern id] location', the
quote, 'problem:', 'fix:') or a review file of the review skill (its accepted
findings), numbered as there; --only keeps the numbers given. Without a
severity, a 'question' entry is critical (it touches a claim, a hedge or a
citation), a clarity (A) or academic (G) pattern major, and the rest minor.

check fails (exit 1) when:

- an entry has no status, or a status other than the five above, or one
  without its reason;
- a critical entry is skipped (only the user drops a critical fix);
- an entry is escalated: ask the user, then write rewritten or dropped;
- an applied entry's quoted passage is still in FILE as often as in ORIGINAL;
- a change between ORIGINAL and FILE spans more words than the cap, unless an
  entry marked rewritten quotes a passage inside it.

The changes are compared word by word; changes fewer than six words apart are
one change. When ORIGINAL is gone or no longer matches its sha256, check judges
the statuses only and says so. Standard library only, so it runs on Python 3.6.
"""

import argparse
import difflib
import hashlib
import os
import re
import sys

sys.dont_write_bytecode = True

CAP = 40
GAP = 6
SEVERITIES = ["critical", "major", "minor"]
STATUSES = ["applied", "rewritten", "escalated", "skipped", "dropped"]
ORDER = {"critical": 0, "major": 1, "minor": 2}
FIELD = r"^\*\*{}:\*\* *(.*?)\s*$"
PATHED = re.compile(r"^`([^`]+)`(?: +sha256:([0-9a-f]{64}))?$")
HEADING = re.compile(r"^## +(.+?)\s*$", flags=re.MULTILINE)
ENTRY = re.compile(r"^### +(\d+)\. *(.*?)\s*$", flags=re.MULTILINE)
ITEM = re.compile(r"^- \*\*([A-Za-z]+):\*\* *(.*?)\s*$", flags=re.MULTILINE)
COMMENT = re.compile(r"<!--.*?-->", flags=re.DOTALL)
QUOTED = re.compile(r'^\s*["“](.*)["”]\s*$')
REVISE_ENTRY = re.compile(r"^(\d+)\.\s+\[([^\]]+)\]\s*(.*?)\s*$")
REVISE_ITEM = re.compile(r"^\s+(problem|fix):\s*(.*?)\s*$", flags=re.IGNORECASE)

HEADER = """# Patch log

**File:** `{file}`
**Original:** `{original}` sha256:{digest}
**Cap:** {cap} words

## Patches

"""

TEMPLATE = """<!-- One block per fix to make, critical first, numbered as in the review.

### 1. <short title>
- **Severity:** critical | major | minor
- **Where:** <line or section>
- **Quote:** "<the passage, as the reviewer quoted it>"
- **Fix:** <the proposed wording>
- **Status:**
-->
"""


class Refusal(Exception):
    pass


def read(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read()
    except (OSError, UnicodeDecodeError) as error:
        raise Refusal("cannot read {}: {}".format(path, getattr(error, "strerror", None) or error))


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 16), b""):
            digest.update(block)
    return digest.hexdigest()


def squeeze(text):
    return " ".join(text.split())


def unquote(text):
    found = QUOTED.match(text or "")
    return found.group(1) if found else (text or "").strip()


def guessed_severity(pattern, fix):
    if squeeze(fix).lower().strip('".') == "question":
        return "critical"
    return "major" if pattern[:1].upper() in ("A", "G") else "minor"


def revise_entries(text):
    """Entries of the revise skill's review format: 'N. [id] location', quote, problem, fix."""
    entries, current = [], None
    for line in text.split("\n"):
        start = REVISE_ENTRY.match(line)
        if start:
            current = {"number": int(start.group(1)), "pattern": start.group(2).strip(),
                       "where": start.group(3), "quote": "", "problem": "", "fix": ""}
            entries.append(current)
            continue
        if current is None or not line.strip():
            continue
        item = REVISE_ITEM.match(line)
        if item:
            current[item.group(1).lower()] = item.group(2)
        elif not current["quote"] and QUOTED.match(line):
            current["quote"] = unquote(line)
    found = []
    for entry in entries:
        severity = guessed_severity(entry["pattern"], entry["fix"])
        title = "[{}] {}".format(entry["pattern"], entry["problem"] or entry["where"])
        found.append((entry["number"], title, severity, entry["where"], entry["quote"], entry["fix"]))
    return found


def review_entries(text):
    """The accepted findings of a review file of the review skill."""
    found = []
    blocks = ENTRY.split(COMMENT.sub("", text))
    for number, title, body in zip(blocks[1::3], blocks[2::3], blocks[3::3]):
        items = dict(ITEM.findall(body))
        decision = items.get("Decision", "")
        if decision.split(":", 1)[0].strip() != "accepted":
            continue
        severity = items.get("Severity", "minor").strip()
        fix = decision.split(":", 1)[1].strip() if ":" in decision else items.get("Finding", "")
        found.append((int(number), title, severity, items.get("Where", ""), "", fix))
    return found


def entries_from(path, only):
    text = read(path)
    found = review_entries(text) if ENTRY.search(text) else revise_entries(text)
    if only:
        found = [entry for entry in found if entry[0] in only]
        missing = sorted(only - {entry[0] for entry in found})
        if missing:
            raise Refusal("{} has no entry {} to take".format(path, ", ".join(str(n) for n in missing)))
    if not found:
        raise Refusal("{} holds no entries in the revise or review format".format(path))
    return sorted(found, key=lambda entry: (ORDER.get(entry[2], 3), entry[0]))


def block(number, title, severity, where, quote, fix):
    lines = ["### {}. {}".format(number, squeeze(title)),
             "- **Severity:** {}".format(severity),
             "- **Where:** {}".format(squeeze(where))]
    if quote:
        lines.append('- **Quote:** "{}"'.format(squeeze(quote)))
    lines += ["- **Fix:** {}".format(squeeze(fix)), "- **Status:**", ""]
    return "\n".join(lines)


def new(file, original, log, findings=None, only=None, cap=CAP):
    for path in (file, original):
        if not os.path.isfile(path):
            raise Refusal("there is no file {}".format(path))
    if os.path.exists(log):
        raise Refusal("{} exists; a patch log is written once, before the first fix".format(log))
    folder = os.path.dirname(os.path.abspath(log))
    text = HEADER.format(file=os.path.relpath(os.path.abspath(file), folder),
                         original=os.path.abspath(original), digest=sha256_of(original), cap=cap)
    if findings:
        text += "\n".join(block(*entry) for entry in entries_from(findings, only))
    else:
        text += TEMPLATE
    with open(log, "w", encoding="utf-8") as handle:
        handle.write(text)


def field(text, name):
    found = re.compile(FIELD.format(name), flags=re.MULTILINE).search(text)
    return found.group(1) if found else None


def parse(log):
    """The header and the entries of a patch log, with the problems of its form."""
    text = COMMENT.sub("", read(log))
    name = os.path.basename(log)
    problems = []
    if text.split("\n", 1)[0].strip() != "# Patch log":
        problems.append("{}: the first line must read '# Patch log'.".format(name))
    folder = os.path.dirname(os.path.abspath(log))
    header = {}
    for key in ("File", "Original"):
        found = PATHED.match(field(text, key) or "")
        if not found:
            problems.append("{}: the {} line must read **{}:** `<path>`. Write it with new.".format(
                name, key.lower(), key))
            continue
        header[key] = (os.path.join(folder, found.group(1)), found.group(2))
    cap = re.match(r"^(\d+) words?$", field(text, "Cap") or "")
    header["Cap"] = int(cap.group(1)) if cap else CAP
    sections = HEADING.split(text)
    patches = dict(zip(sections[1::2], sections[2::2])).get("Patches")
    if patches is None:
        problems.append("{}: the log has no '## Patches' section.".format(name))
        return header, [], problems
    entries = []
    blocks = ENTRY.split(patches)
    for number, title, body in zip(blocks[1::3], blocks[2::3], blocks[3::3]):
        items = dict(ITEM.findall(body))
        entries.append({"number": int(number), "title": title, "severity": items.get("Severity", "").strip(),
                        "quote": unquote(items.get("Quote", "")), "status": items.get("Status", "").strip()})
    if not entries:
        problems.append("{}: Patches holds no '### N. <title>' entries.".format(name))
    return header, entries, problems


def status_of(entry):
    word, _, reason = entry["status"].partition(":")
    return word.strip().lower(), reason.strip()


def status_problems(entries):
    """What the statuses leave open: missing, unknown, without a reason, a skipped critical, escalated."""
    problems, waiting = [], []
    for entry in entries:
        where = "entry {}".format(entry["number"])
        word, reason = status_of(entry)
        if entry["severity"] not in SEVERITIES:
            problems.append("{}: the severity must be one of {}.".format(where, ", ".join(SEVERITIES)))
        if not entry["status"]:
            problems.append("{} has no status: apply it, escalate it, or say why it was skipped.".format(where))
        elif word not in STATUSES:
            problems.append("{}: the status must be one of {}.".format(where, ", ".join(STATUSES)))
        elif word != "applied" and not reason:
            problems.append("{}: '{}' needs its reason after a colon.".format(where, word))
        elif word == "skipped" and entry["severity"] == "critical":
            problems.append("{} is critical and was skipped: apply it, or escalate it to the user.".format(where))
        elif word == "escalated":
            waiting.append("{} ({}): {}".format(where, entry["severity"], reason))
    return problems, waiting


def words(text):
    """The words of a text with the line each starts on."""
    found, line, at = [], 1, 0
    for match in re.finditer(r"\S+", text):
        line += text.count("\n", at, match.start())
        at = match.start()
        found.append((match.group(0), line))
    return found


def hunks(before, after, gap=GAP):
    """The changes from before to after, word by word: (line, old words, new words, size)."""
    old, new = words(before), words(after)
    matcher = difflib.SequenceMatcher(None, [w for w, _ in old], [w for w, _ in new], autojunk=False)
    merged = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        if merged and i1 - merged[-1][1] < gap and j1 - merged[-1][3] < gap:
            merged[-1] = (merged[-1][0], i2, merged[-1][2], j2)
        else:
            merged.append((i1, i2, j1, j2))
    found = []
    for i1, i2, j1, j2 in merged:
        line = old[i1][1] if i1 < len(old) else (old[-1][1] if old else 1)
        found.append((line, " ".join(w for w, _ in old[i1:i2]), " ".join(w for w, _ in new[j1:j2]),
                      max(i2 - i1, j2 - j1)))
    return found


def change_problems(header, entries, before, after):
    problems = []
    for entry in entries:
        quote = squeeze(entry["quote"])
        if status_of(entry)[0] == "applied" and quote and squeeze(before).count(quote) and \
                squeeze(after).count(quote) >= squeeze(before).count(quote):
            problems.append("entry {} is marked applied, but its quoted passage is still in the file.".format(
                entry["number"]))
    rewritten = [squeeze(entry["quote"]) for entry in entries
                 if status_of(entry)[0] == "rewritten" and entry["quote"].strip()]
    for line, old, new, size in hunks(before, after):
        if size <= header["Cap"]:
            continue
        if any(quote in old or old in quote for quote in rewritten if old):
            continue
        shown = (old or new)[:70]
        problems.append("line {}: a change of {} words (cap {}) that no rewritten entry covers: \"{}...\"".format(
            line, size, header["Cap"], shown))
    return problems


def check(log):
    """Problems, escalated entries and notes of a patch log against its file."""
    header, entries, problems = parse(log)
    found, waiting = status_problems(entries)
    problems += found
    notes = []
    if "File" in header and "Original" in header:
        file_path, _ = header["File"]
        original, digest = header["Original"]
        if not os.path.isfile(file_path):
            problems.append("there is no file {}".format(file_path))
        elif not os.path.isfile(original) or (digest and sha256_of(original) != digest):
            notes.append("the original copy is gone or changed; only the statuses were judged.")
        else:
            problems += change_problems(header, entries, read(original), read(file_path))
    return entries, problems, waiting, notes


def summary(entries):
    counts = {}
    for entry in entries:
        word = status_of(entry)[0] or "no status"
        counts[word] = counts.get(word, 0) + 1
    return ", ".join("{} {}".format(counts[word], word) for word in STATUSES + ["no status"] if word in counts)


def main(arguments=None):
    parser = argparse.ArgumentParser(description="The patch log of a revision.")
    sub = parser.add_subparsers(dest="action")
    making = sub.add_parser("new", help="write the log before the first fix")
    making.add_argument("file")
    making.add_argument("original")
    making.add_argument("log")
    making.add_argument("--findings", help="the review's list, to fill the entries from")
    making.add_argument("--only", help="the entry numbers to take, such as 1,3,5")
    making.add_argument("--cap", type=int, default=CAP, help="words a change may span (default %(default)s)")
    checking = sub.add_parser("check", help="judge the log and the changes")
    checking.add_argument("log")
    options = parser.parse_args(arguments)
    try:
        if options.action == "new":
            only = None
            if options.only:
                try:
                    only = {int(part) for part in options.only.split(",") if part.strip()}
                except ValueError:
                    raise Refusal("--only takes numbers separated by commas, such as 1,3,5")
            if options.cap < 1:
                raise Refusal("--cap must be at least 1")
            new(options.file, options.original, options.log, options.findings, only, options.cap)
            print("patchlog: wrote {}".format(options.log), file=sys.stderr)
            return 0
        if options.action == "check":
            entries, problems, waiting, notes = check(options.log)
            print("patchlog: {}".format(summary(entries) or "no entries"), file=sys.stderr)
            for note in notes:
                print("patchlog: note: " + note, file=sys.stderr)
            if waiting:
                print("patchlog: escalated, waiting for the user's decision:", file=sys.stderr)
                for line in waiting:
                    print("  - " + line, file=sys.stderr)
            if problems:
                print("patchlog: the revision went beyond its patches:", file=sys.stderr)
                for line in problems:
                    print("  - " + line, file=sys.stderr)
            return 1 if problems or waiting else 0
    except Refusal as refusal:
        print("patchlog: {}".format(refusal), file=sys.stderr)
        return 2
    parser.print_help(sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
