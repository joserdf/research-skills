#!/usr/bin/env python3
"""Review files: the record of one review of a plan, a report or a paper.

The review skill writes one file per review in the reviews/ folder beside what
it reviewed: experiments/<name>/reviews/ for a plan or a report, and
papers/<name>/reviews/ for a paper, posters/<name>/reviews/ for a poster,
slides/<name>/reviews/ for a talk. The file holds the roles that reviewed, each finding, and the user's decision on it:

    # Review: plan
    **Date:** 2026-12-15
    **Roles:** methods, statistician
    **Covers:** `report/report.tex` sha256:<hex>      (for a report or a paper)

    ## Findings
    ### 1. <short title>
    - **Severity:** critical | major | minor
    - **Role:** <one of the roles>
    - **Where:** <file and section>
    - **Finding:** <what is wrong, and why it matters>
    - **Decision:** accepted: <what was changed> | rejected: <why> | deferred: <where it is recorded>
    - **Recurs:** <file in reviews/>#<n>: <what is new>      (optional)

    ## Summary
    <a few lines>

A review is complete when every finding has a decision. A finding that raises
again one the user declined (a finding decided rejected or deferred, or a patch
log entry dropped, in the same reviews/ folder) says so with a Recurs line that
names it and what is new since; check refuses a Recurs line that names nothing
declined or gives nothing new. A Covers line pins the
file the decisions were applied to: once that file changes, the review no longer
covers it. The other scripts of the harness, and experiment_report.py, use this module.
Called alone:

    python3 .agents/skills/harness/reviews.py new KIND [FOLDER] [--more "<the user's words>"]
    python3 .agents/skills/harness/reviews.py ledger [FOLDER]
    python3 .agents/skills/harness/reviews.py check REVIEW.md [...]
    python3 .agents/skills/harness/reviews.py seal REVIEW.md PATH [PATH ...]

new writes an empty review of that kind in FOLDER/reviews/ (FOLDER is the
current folder by default) and prints its path. FOLDER/reviews/ holds at most
three reviews of a kind: new refuses a fourth unless --more gives the words in
which the user asked for it, and writes them as the review's **More:** line.
ledger prints what the user declined in FOLDER/reviews/: every finding decided
rejected or deferred, in a review of any kind, and every patch log entry
dropped, with the reason. Each fresh reviewer gets it. check lists the problems
of review files. seal writes the Covers lines of a review for the files as they are
now; PATH is relative to the folder that holds reviews/.

seal refuses while the fixes are open. The fixes of a review are applied as
patches, logged in reviews/<review>.patches.md (or reviews/<review>.<name>.patches.md,
one per file), the patch log of patchlog.py beside this script. Every accepted
critical finding must be in a log as applied, rewritten or dropped, and every
log must pass patchlog.py check.
"""

import datetime
import hashlib
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TITLE = re.compile(r"^# Review: *([a-z0-9][a-z0-9-]*)\s*$")
FIELD = re.compile(r"^\*\*{}:\*\* *(.*?)\s*$", flags=re.MULTILINE)
COVERS = re.compile(r"^\*\*Covers:\*\* *`([^`]+)` *sha256:([0-9a-f]{64})\s*$", flags=re.MULTILINE)
HEADING = re.compile(r"^## +(.+?)\s*$", flags=re.MULTILINE)
FINDING = re.compile(r"^### +(\d+)\. *(.*?)\s*$", flags=re.MULTILINE)
ITEM = re.compile(r"^- \*\*([A-Za-z]+):\*\* *(.*?)\s*$", flags=re.MULTILINE)
COMMENT = re.compile(r"<!--.*?-->", flags=re.DOTALL)
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SEVERITIES = ["critical", "major", "minor"]
DECISIONS = ["accepted", "rejected", "deferred"]
SECTIONS = ["Findings", "Summary"]
ITEMS = ["Severity", "Role", "Where", "Finding", "Decision"]
DECLINED = ["rejected", "deferred"]
RECURS = re.compile(r"^(?P<file>[^\s#/]+\.md)#(?P<number>\d+): *(?P<new>.*?)\s*$")
MAX_REVIEWS = 3
NONE = re.compile(r"^none\.?$", flags=re.IGNORECASE)

SKELETON = """# Review: {kind}

**Date:** {date}
**Roles:** <!-- the roles the user chose, separated by commas -->

## Findings

<!-- One block per finding, ordered by severity, numbered from 1, or the word None.

### 1. <short title>
- **Severity:** critical | major | minor
- **Role:** <role>
- **Where:** <file and section>
- **Finding:** <what is wrong, and why it matters>
- **Decision:** accepted: <what was changed> | rejected: <why> | deferred: <where it is recorded>

A finding that raises again one in the ledger (reviews.py ledger) adds:
- **Recurs:** <file>#<n>: <what is new since it was declined>
-->

## Summary

<!-- A few lines: what the reviewers found, and what was decided. -->
"""


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def field(text, name):
    found = re.compile(FIELD.pattern.format(name), flags=re.MULTILINE).search(text)
    return found.group(1) if found else None


def sections_of(text):
    pieces = HEADING.split(text)
    return list(zip(pieces[1::2], (piece.strip() for piece in pieces[2::2])))


def findings_of(text):
    """Each finding block of a review's text as (number, title, items)."""
    sections = dict(sections_of(COMMENT.sub("", text)))
    blocks = FINDING.split(sections.get("Findings", ""))
    return [(int(number), title, dict(ITEM.findall(body)))
            for number, title, body in zip(blocks[1::3], blocks[2::3], blocks[3::3])]


def patchlog_module():
    sys.dont_write_bytecode = True  # no __pycache__ in the project's harness
    sys.path.insert(0, HERE)
    try:
        return __import__("patchlog")
    finally:
        sys.path.pop(0)


def declined_in(reviews):
    """What the user declined in a reviews/ folder, keyed by (file name, number).

    Each value is (where it came from, the title, the finding or the fix, the reason)."""
    found = {}
    if not os.path.isdir(reviews):
        return found
    for name in sorted(os.listdir(reviews)):
        path = os.path.join(reviews, name)
        if name.endswith(".patches.md"):
            patchlog = patchlog_module()
            try:
                _header, entries, _problems = patchlog.parse(path)
            except patchlog.Refusal:
                continue
            for entry in entries:
                word, reason = patchlog.status_of(entry)
                if word == "dropped" and reason:
                    quote = ' "{}"'.format(entry["quote"]) if entry["quote"] else ""
                    found[(name, entry["number"])] = ("dropped", entry["title"], quote.strip(), reason)
        elif name.endswith(".md"):
            try:
                text = read(path)
            except (OSError, UnicodeDecodeError):
                continue
            title = TITLE.match(text.split("\n", 1)[0])
            kind = title.group(1) if title else "review"
            for number, heading, items in findings_of(text):
                word, _, reason = items.get("Decision", "").partition(":")
                if word.strip() in DECLINED and reason.strip():
                    where = "{} {}, {}".format(kind, word.strip(), items.get("Severity", "") or "no severity")
                    found[(name, number)] = (where, heading, items.get("Finding", ""), reason.strip())
    return found


def recurs_problems(where, recurs, folder, name):
    """Why a Recurs line does not name a declined finding of this reviews/ folder with what is new."""
    found = RECURS.match(recurs)
    if not found:
        return ["{}: the Recurs line must read '<file>#<n>: <what is new>', with a file of this reviews/ "
                "folder.".format(where)]
    if found.group("file") == name:
        return ["{}: Recurs names a finding of this same review.".format(where)]
    if not found.group("new"):
        return ["{}: Recurs must say what is new since {}#{} was declined.".format(
            where, found.group("file"), found.group("number"))]
    if folder is not None and (found.group("file"), int(found.group("number"))) not in declined_in(folder):
        return ["{}: Recurs names {}#{}, which is not a finding the user rejected, deferred or dropped in "
                "this reviews/ folder (reviews.py ledger).".format(where, found.group("file"), found.group("number"))]
    return []


def finding_problems(name, findings, folder=None):
    """The problems of the blocks under Findings; folder is the reviews/ folder, for Recurs lines."""
    if NONE.match(findings):
        return []
    blocks = FINDING.split(findings)
    if blocks[0].strip() or len(blocks) < 4:
        return ["{}: Findings must hold '### 1. <title>' blocks, or the word None.".format(name)]
    problems = []
    numbers = [int(number) for number in blocks[1::3]]
    if numbers != list(range(1, len(numbers) + 1)):
        problems.append("{}: the findings must be numbered 1, 2, 3 and so on.".format(name))
    for number, _title, body in zip(blocks[1::3], blocks[2::3], blocks[3::3]):
        where = "{}: finding {}".format(name, number)
        items = dict(ITEM.findall(body))
        if "Recurs" in items:
            problems += recurs_problems(where, items["Recurs"], folder, name)
        missing = [item for item in ITEMS if not items.get(item)]
        if missing:
            problems.append("{} lacks {}.".format(where, ", ".join(missing)))
        severity = items.get("Severity", "")
        if severity and severity not in SEVERITIES:
            problems.append("{}: the severity must be one of {}.".format(where, ", ".join(SEVERITIES)))
        decision = items.get("Decision", "")
        word, _, reason = decision.partition(":")
        if decision and (word.strip() not in DECISIONS or not reason.strip()):
            problems.append("{}: the decision must read '<{}>: <text>', as the user gave it.".format(
                where, "|".join(DECISIONS)))
    return problems


def parse(path):
    """The kind, the covered files and the problems of a review file."""
    name = os.path.basename(path)
    try:
        text = read(path)
    except (OSError, UnicodeDecodeError) as error:
        return None, [], ["{}: cannot be read: {}".format(name, error)]
    text = COMMENT.sub("", text)
    title = TITLE.match(text.split("\n", 1)[0])
    kind = title.group(1) if title else None
    problems = []
    if kind is None:
        problems.append("{}: the first line must read '# Review: <kind>', such as plan or report.".format(name))
    if not DATE.match(field(text, "Date") or ""):
        problems.append("{}: the date line must read **Date:** YYYY-MM-DD.".format(name))
    if not (field(text, "Roles") or "").strip(" ,"):
        problems.append("{}: the roles line must name the roles that reviewed.".format(name))
    covers = COVERS.findall(text)
    if field(text, "Covers") is not None and len(covers) != len(re.findall(r"^\*\*Covers:\*\*", text, re.M)):
        problems.append("{}: a covers line must read **Covers:** `<path>` sha256:<hex>. Write it with seal.".format(name))
    found = sections_of(text)
    expected = SECTIONS
    if kind == "direction":
        sys.dont_write_bytecode = True
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        import direction
        expected = direction.SECTIONS
        problems += [name + ": " + problem for problem in direction.assessment_problems(text)]
    if [heading for heading, _ in found] != expected:
        problems.append("{}: the headings must be exactly {}.".format(name, " and ".join(expected)))
    sections = dict(found)
    if not sections.get("Findings"):
        problems.append("{}: Findings is empty. Write the findings, or the word None.".format(name))
    else:
        problems += finding_problems(name, sections["Findings"], os.path.dirname(os.path.abspath(path)))
    if "Summary" in sections and not sections["Summary"]:
        problems.append("{}: the section 'Summary' is empty.".format(name))
    return kind, covers, problems


def review_files(folder):
    """The review files in folder/reviews/, oldest name first."""
    reviews = os.path.join(folder, "reviews")
    if not os.path.isdir(reviews):
        return []
    return [os.path.join(reviews, name) for name in sorted(os.listdir(reviews))
            if name.endswith(".md") and not name.endswith(".patches.md")]


def patch_logs(review):
    """The patch logs of a review: <review>.patches.md and <review>.<name>.patches.md beside it."""
    folder, name = os.path.split(os.path.abspath(review))
    stem = name[:-3] if name.endswith(".md") else name
    return [os.path.join(folder, other) for other in sorted(os.listdir(folder))
            if other.endswith(".patches.md") and (other == stem + ".patches.md" or other.startswith(stem + "."))]


def accepted_critical(review):
    """The numbers of the accepted critical findings of a review file."""
    return [number for number, _title, items in findings_of(read(review))
            if items.get("Severity") == "critical" and items.get("Decision", "").split(":")[0].strip() == "accepted"]


def patch_problems(review):
    """What keeps a review's fixes open: a log that fails, or a critical finding not settled in one."""
    logs, critical = patch_logs(review), accepted_critical(review)
    if not logs and not critical:
        return []
    patchlog = patchlog_module()
    problems, settled = [], set()
    for log in logs:
        name = os.path.basename(log)
        try:
            entries, found, waiting, _notes = patchlog.check(log)
        except patchlog.Refusal as refusal:
            problems.append("{}: {}".format(name, refusal))
            continue
        problems += ["{}: {}".format(name, line) for line in found]
        problems += ["{}: escalated, the user has not decided: {}".format(name, line) for line in waiting]
        settled |= {entry["number"] for entry in entries
                    if patchlog.status_of(entry)[0] in ("applied", "rewritten", "dropped")}
    for number in critical:
        if number not in settled:
            problems.append("critical finding {} is in no patch log as applied, rewritten or dropped".format(number))
    return problems


def problems_in(folder):
    problems = []
    for path in review_files(folder):
        problems += ["reviews/" + problem for problem in parse(path)[2]]
    return problems


def complete(folder, kind):
    """The complete reviews of a kind in folder/reviews/, newest name last."""
    found = []
    for path in review_files(folder):
        review_kind, covers, problems = parse(path)
        if review_kind == kind and not problems:
            found.append((path, covers))
    return found


def covering(folder, kind, paths):
    """The complete review of a kind whose Covers lines match every path as it is now, or None."""
    current = {}
    for path in paths:
        full = os.path.join(folder, path)
        if not os.path.isfile(full):
            return None
        current[path] = sha256_of(full)
    for review, covers in reversed(complete(folder, kind)):
        if current and all(dict(covers).get(path) == digest for path, digest in current.items()):
            return review
    return None


def kind_of(path):
    try:
        with open(path, encoding="utf-8") as handle:
            title = TITLE.match(handle.readline())
    except (OSError, UnicodeDecodeError):
        return None
    return title.group(1) if title else None


def new(kind, folder, more=None, direction_checkpoint=False):
    if kind == "direction" and not direction_checkpoint:
        raise ValueError("Use direction.py start to capture evidence before the panel reads it.")
    if not re.match(r"^[a-z0-9][a-z0-9-]*$", kind):
        raise ValueError("the kind must be lowercase letters, digits and hyphens, such as plan or report")
    more = " ".join((more or "").split())
    done = [path for path in review_files(folder) if kind_of(path) == kind]
    if len(done) >= MAX_REVIEWS and not more:
        raise ValueError("{} already holds {} reviews of the kind {}. Show the user the ledger "
                         "(reviews.py ledger) and ask whether another review is worth it; pass --more with "
                         "their words only when they ask for one.".format(
                             os.path.join(folder, "reviews"), len(done), kind))
    reviews = os.path.join(folder, "reviews")
    if not os.path.isdir(reviews):
        os.makedirs(reviews)
    date = datetime.date.today().isoformat()
    stem, number = "{}-{}".format(date, kind), 1
    path = os.path.join(reviews, stem + ".md")
    while os.path.exists(path):
        number += 1
        path = os.path.join(reviews, "{}-{}.md".format(stem, number))
    text = SKELETON.format(kind=kind, date=date)
    if more:
        text = text.replace("**Date:** {}\n".format(date), "**Date:** {}\n**More:** {}\n".format(date, more), 1)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


def ledger(folder):
    """The ledger of a reviews/ folder as Markdown: what the user declined, and why."""
    reviews = os.path.join(folder, "reviews")
    found = declined_in(reviews)
    lines = ["# Declined findings: {}".format(os.path.normpath(reviews)), ""]
    if not found:
        return "\n".join(lines + ["Nothing declined yet.", ""])
    lines += ["The user declined these, for the reasons given. Do not raise one again unless you",
              "have new evidence; then add to your finding `- **Recurs:** <file>#<n>: <what is new>`.", ""]
    for (name, number), (where, title, finding, reason) in sorted(found.items()):
        lines.append("- {}#{} ({}): {}{}. Reason: {}".format(
            name, number, where, title.rstrip("."), " -- " + finding.rstrip(".") if finding else "", reason))
    return "\n".join(lines + [""])


def seal(review, paths):
    """Replace the Covers lines of a review with the files as they are now."""
    if kind_of(review) == "direction":
        raise ValueError("Use direction.py seal; a direction snapshot must never be refreshed by reviews.py seal.")
    base = os.path.dirname(os.path.dirname(os.path.abspath(review)))
    problems = patch_problems(review)
    if problems:
        raise ValueError("the fixes are not all settled:\n  - " + "\n  - ".join(problems))
    lines = []
    for path in paths:
        full = os.path.join(base, path)
        if not os.path.isfile(full):
            raise ValueError("there is no file {} beside reviews/".format(path))
        lines.append("**Covers:** `{}` sha256:{}".format(path, sha256_of(full)))
    text = read(review)
    kept = [line for line in text.split("\n") if not line.startswith("**Covers:**")]
    at = next((index + 1 for index, line in enumerate(kept) if line.startswith("**Roles:**")), None)
    if at is None:
        raise ValueError("the review has no **Roles:** line to put the covers lines under")
    with open(review, "w", encoding="utf-8") as handle:
        handle.write("\n".join(kept[:at] + lines + kept[at:]))


def main(arguments):
    usage = (__doc__ or "").strip()
    if not arguments or arguments[0] not in ("new", "ledger", "check", "seal"):
        print(usage, file=sys.stderr)
        return 2
    action, rest = arguments[0], arguments[1:]
    more = None
    if action == "new" and "--more" in rest:
        at = rest.index("--more")
        if at + 1 >= len(rest) or not rest[at + 1].strip():
            print("reviews: --more takes the user's words, in quotes.", file=sys.stderr)
            return 2
        more, rest = rest[at + 1], rest[:at] + rest[at + 2:]
    try:
        if action == "new" and 1 <= len(rest) <= 2:
            print(new(rest[0], rest[1] if len(rest) == 2 else ".", more))
            return 0
        if action == "ledger" and len(rest) <= 1:
            print(ledger(rest[0] if rest else "."), end="")
            return 0
        if action == "seal" and len(rest) >= 2:
            seal(rest[0], rest[1:])
            print("reviews: sealed {} for {}".format(rest[0], ", ".join(rest[1:])), file=sys.stderr)
            return 0
        if action == "check" and rest:
            problems = []
            for path in rest:
                problems += parse(path)[2]
            if not problems:
                return 0
            print("reviews: these do not have the agreed form:", file=sys.stderr)
            for problem in problems:
                print("  - " + problem, file=sys.stderr)
            return 1
    except (OSError, ValueError) as error:
        print("reviews: {}".format(error), file=sys.stderr)
        return 2
    print(usage, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
