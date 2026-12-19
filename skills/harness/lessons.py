"""Evidence on lessons: confirmations per experiment, checked references, a consolidation draft.

Every lesson in LESSONS.md records its supporting evidence, or says it has none:

    **Evidence:** experiments/<name>/NOTES.md#anchor "a quote from that file"
    **Evidence:** unconfirmed: <why no file supports it yet>

A later experiment that confirms a lesson adds one line, repeatable:

    **Confirmed:** YYYY-MM-DD <experiment or project>: <path>[#anchor] "<quote>"

The lesson's count is the number of distinct experiments that confirm it, its
own From excluded; more lines from one experiment add evidence, not count, and
project lines are shown apart. A retired lesson records how and with whose
approval:

    **Retirement:** YYYY-MM-DD <experiment or project>: <path>[#anchor] "<quote>"
    **Approval:** YYYY-MM-DD by user: <decision>

A reference is verified when the file exists (in the main checkout, or in the
worktree of the experiment it lies in) and holds the quote, whitespace aside;
the anchor is not checked. In LESSONS.md, the evidence lines themselves are
never quotable, so a reference cannot cite itself. A verified quote is
recorded provenance, not proof. A retirement that does not verify is UNVERIFIED and
not applied: the lesson stays in the active list. A retirement from before the
evidence fields may read 'legacy: <why>' when the file's header records
'**Evidence audit:** YYYY-MM-DD by user: <decision>' on or after its date.

The form of every entry is checked always; whether the files hold the quotes is
checked, at closure, only for the closing experiment's own lines. Nothing here
edits LESSONS.md: consolidate prints a draft for the retro skill and the user.
"""

import collections
import os
import re

import capture

LESSONS = "LESSONS.md"
SINGLE = ["Date", "From", "Lesson", "Applies when", "Evidence", "Status", "Retirement", "Approval"]
REPEATED = ["Confirmed"]
EVIDENCE_FIELDS = ("Evidence", "Confirmed", "Retirement", "Approval", "Evidence audit")
COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
FIELD = re.compile(r"^\*\*([A-Za-z ]+):\*\* *(.*?)\s*$")
HEADING = re.compile(r"^## +([A-Z][0-9]+): *(.*?)\s*$")
REFERENCE = re.compile(r'(?P<path>[^\s"#]+)(?:#(?P<anchor>[^\s"]+))? +"(?P<quote>[^"]+)"')
LINE = re.compile(r"(?P<date>[0-9-]+) (?P<source>[a-z0-9-]+): (?P<reference>.+)")
APPROVAL = re.compile(r"(?P<date>[0-9-]+) by user: (?P<decision>.+)")
RETIRED = re.compile(r"retired: (?P<why>.+), (?P<date>[0-9]{4}-[0-9]{2}-[0-9]{2})")
WORD = re.compile(r"[a-z][a-z0-9]{2,}")
STOP = set("the and for with that this when from into are was were not but has have its any all can "
           "before after then than them they their each one per use".split())
DUPLICATE = 0.5  # word overlap (Jaccard) from which two active lessons are listed as a possible merge


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def parse(project):
    """(audit, entries) of LESSONS.md, or (None, None) when it does not exist.

    Each entry is a dict: id, title, fields (every single field once; repeated
    ones are reported), confirmed (the Confirmed values in order) and unknown
    (fields this format does not know).
    """
    path = os.path.join(project, LESSONS)
    if not os.path.isfile(path):
        return None, None
    audit, entries, current = None, [], None
    for line in COMMENT.sub("", read(path)).splitlines():
        heading = HEADING.match(line)
        if heading:
            current = {"id": heading.group(1), "title": heading.group(2), "fields": collections.OrderedDict(),
                       "confirmed": [], "unknown": [], "duplicate": []}
            entries.append(current)
            continue
        field = FIELD.match(line)
        if not field:
            continue
        name, value = field.groups()
        if current is None:
            if name == "Evidence audit":
                audit = value
            continue
        if name in REPEATED:
            current["confirmed"].append(value)
        elif name not in SINGLE:
            current["unknown"].append(name)
        elif name in current["fields"]:
            current["duplicate"].append(name)
        else:
            current["fields"][name] = value
    return audit, entries


def reference(text):
    match = REFERENCE.fullmatch(text.strip())
    if not match or not capture.meaningful(match.group("quote")):
        return None
    path = match.group("path")
    parts = path.split("/")
    if path.startswith("/") or "\\" in path or any(part in ("", ".", "..") for part in parts):
        return None
    return match


def squeeze(text):
    return " ".join(text.split())


def citable(path, text):
    """The text a reference may quote: in LESSONS.md, never the evidence lines, or a quote would cite itself."""
    if path != LESSONS:
        return text
    kept = []
    for line in COMMENT.sub("", text).splitlines():
        field = FIELD.match(line)
        if not (field and field.group(1) in EVIDENCE_FIELDS):
            kept.append(line)
    return "\n".join(kept)


def verify(project, text):
    """(True, '') when the reference names a file that holds its quote, else (False, why)."""
    match = reference(text)
    if not match:
        return False, "not a reference of the form <path>[#anchor] \"<quote>\""
    path, parts = match.group("path"), match.group("path").split("/")
    roots = [project]
    if parts[0] == "experiments" and len(parts) > 2 and capture.SLUG.fullmatch(parts[1]):
        roots.append(os.path.join(project, ".worktrees", parts[1]))
    found = False
    for root in roots:
        full = os.path.join(root, path)
        inside = os.path.realpath(full).startswith(os.path.realpath(root) + os.sep)
        if not (inside and os.path.isfile(full)):
            continue
        found = True
        try:
            if squeeze(match.group("quote")) in squeeze(citable(path, read(full))):
                return True, ""
        except (OSError, UnicodeDecodeError):
            continue
    return False, "{} does not hold the quote".format(path) if found else "{} is not a file of the project".format(path)


def line_of(text):
    """(date, source, reference) of a Confirmed or Retirement value, or None."""
    match = LINE.fullmatch(text.strip())
    return match.groups() if match else None


def source_ok(project, source):
    return source == "project" or capture.experiment_exists(project, source)


def form_problems(project):
    """Problems of the evidence fields of every lesson; empty when LESSONS.md does not exist."""
    audit, entries = parse(project)
    if entries is None:
        return []
    problems = []
    if audit is not None:
        match = APPROVAL.fullmatch(audit)
        if not match or not capture.dated(match.group("date")) or not capture.meaningful(match.group("decision")):
            problems.append("LESSONS.md: the Evidence audit must read 'YYYY-MM-DD by user: <decision>'.")
            audit = None
    audited = APPROVAL.fullmatch(audit).group("date") if audit else None
    for entry in entries:
        where = "LESSONS.md: {}".format(entry["id"])
        fields = entry["fields"]
        for name in entry["unknown"]:
            problems.append("{}: unknown field {}.".format(where, name))
        for name in entry["duplicate"]:
            problems.append("{}: duplicate field {}; only Confirmed may repeat.".format(where, name))
        evidence = fields.get("Evidence", "")
        if evidence and not (reference(evidence) or (
                evidence.startswith("unconfirmed: ") and capture.meaningful(evidence[len("unconfirmed: "):]))):
            problems.append("{}: Evidence must read <path>[#anchor] \"<quote>\" or 'unconfirmed: <why>'; "
                            "never invent evidence.".format(where))
        for value in entry["confirmed"]:
            parsed = line_of(value)
            if not parsed or not capture.dated(parsed[0]) or not source_ok(project, parsed[1]) or not reference(parsed[2]):
                problems.append("{}: Confirmed must read 'YYYY-MM-DD <experiment or project>: <path>[#anchor] "
                                "\"<quote>\"', with an existing experiment: {}".format(where, value))
        status = fields.get("Status", "")
        retired = RETIRED.fullmatch(status)
        if not status.startswith("retired: "):
            for name in ("Retirement", "Approval"):
                if name in fields:
                    problems.append("{}: {} is only for a retired lesson; remove the stale field.".format(where, name))
            continue
        if not retired or not capture.dated(retired.group("date")):
            problems.append("{}: a retired Status must read 'retired: <why>, YYYY-MM-DD'.".format(where))
        retirement = fields.get("Retirement", "")
        if retirement.startswith("legacy: "):
            if "Approval" in fields:
                problems.append("{}: a legacy Retirement takes no Approval; remove the stale field.".format(where))
            if not capture.meaningful(retirement[len("legacy: "):]):
                problems.append("{}: a legacy Retirement needs its reason.".format(where))
            if not audited or not retired or retired.group("date") > audited:
                problems.append("{}: 'legacy' is only for a retirement dated on or before the Evidence audit in the "
                                "header of LESSONS.md; a new retirement needs a verifiable reference.".format(where))
            continue
        parsed = line_of(retirement)
        if not parsed or not capture.dated(parsed[0]) or not source_ok(project, parsed[1]) or not reference(parsed[2]):
            problems.append("{}: a retired lesson needs Retirement 'YYYY-MM-DD <experiment or project>: <path>[#anchor] "
                            "\"<quote>\"' (or 'legacy: <why>' under an Evidence audit).".format(where))
        approval = APPROVAL.fullmatch(fields.get("Approval", ""))
        if not approval or not capture.dated(approval.group("date")) or not capture.meaningful(approval.group("decision")):
            problems.append("{}: a retirement needs Approval 'YYYY-MM-DD by user: <decision>'.".format(where))
    return problems


def closure_problems(project, experiment):
    """The references this experiment wrote that do not verify: its lessons, confirmations and retirements."""
    entries = parse(project)[1]
    problems = []
    for entry in entries or []:
        where = "LESSONS.md: {}".format(entry["id"])
        fields = entry["fields"]
        cited = []
        if fields.get("From") == experiment and reference(fields.get("Evidence", "")):
            cited.append(("Evidence", fields["Evidence"]))
        for value in entry["confirmed"]:
            parsed = line_of(value)
            if parsed and parsed[1] == experiment:
                cited.append(("Confirmed", parsed[2]))
        parsed = line_of(fields.get("Retirement", ""))
        if parsed and parsed[1] == experiment:
            cited.append(("Retirement", parsed[2]))
        for name, text in cited:
            ok, why = verify(project, text)
            if not ok:
                problems.append("{}: the {} from {} does not verify: {}.".format(where, name, experiment, why))
    return problems


def summary(project, entry):
    """What a lesson's evidence amounts to, as a dict, with every reference verified now."""
    fields = entry["fields"]
    evidence = fields.get("Evidence", "")
    if evidence.startswith("unconfirmed: "):
        origin = ("unconfirmed", evidence[len("unconfirmed: "):])
    else:
        ok, why = verify(project, evidence)
        origin = ("verified", evidence) if ok else ("UNVERIFIED", why)
    confirmations, counted, project_lines = [], [], 0
    for value in entry["confirmed"]:
        parsed = line_of(value)
        if not parsed:
            continue
        date, source, text = parsed
        ok, why = verify(project, text)
        note = ""
        if source == "project":
            project_lines += 1
            note = "project evidence; counted apart"
        elif source == fields.get("From"):
            note = "the lesson's own experiment; not counted"
        elif source in counted:
            note = "same experiment again; not counted again"
        else:
            counted.append(source)
        confirmations.append((date, source, text, ok, why, note))
    status = fields.get("Status", "")
    retirement = fields.get("Retirement", "")
    if not status.startswith("retired: "):
        effective, retire = "active", None
    elif retirement.startswith("legacy: "):
        effective, retire = "retired", ("legacy", retirement[len("legacy: "):])
    else:
        parsed = line_of(retirement)
        ok, why = verify(project, parsed[2]) if parsed else (False, "no Retirement reference")
        effective = "retired" if ok else "active"
        retire = ("verified", retirement) if ok else ("UNVERIFIED", why)
    dates = sorted(date for date, source, text, ok, why, note in confirmations if source != "project")
    return {"origin": origin, "confirmations": confirmations, "experiments": counted, "project": project_lines,
            "effective": effective, "retirement": retire, "last": dates[-1] if dates else None}


def number(entry):
    digits = entry["id"][1:]
    return int(digits) if digits.isdigit() else 0


def ordered(project, entries):
    """Lessons with their summaries, the most confirmed first, then by id."""
    rows = [(entry, summary(project, entry)) for entry in entries]
    return sorted(rows, key=lambda row: (-len(row[1]["experiments"]), -row[1]["project"], number(row[0])))


def plural(count, word):
    return "{} {}{}".format(count, word, "" if count == 1 else "s")


def listing(project, everything=False):
    """One line per active lesson (or every lesson), the most confirmed first."""
    entries = parse(project)[1]
    lines = []
    for entry, info in ordered(project, entries or []):
        status = entry["fields"].get("Status", "")
        if not everything and info["effective"] != "active":
            continue
        shown = status.split(":")[0]
        if status.startswith("retired: ") and info["effective"] == "active":
            shown = "active; retirement UNVERIFIED, not applied"
        confirmed = "confirmed by " + plural(len(info["experiments"]), "experiment")
        if info["last"]:
            confirmed += ", last " + info["last"]
        if info["project"]:
            confirmed += "; project evidence " + str(info["project"])
        origin = info["origin"][0] if info["origin"][0] != "UNVERIFIED" else "UNVERIFIED: " + info["origin"][1]
        lines.append("{} [{}] {} ({}; from {}; {}; evidence {})".format(
            entry["id"], shown, entry["title"], entry["fields"].get("Applies when", "-"),
            entry["fields"].get("From", "-"), confirmed, origin))
    return "\n".join(lines) if lines else "No {}lessons.".format("" if everything else "active ")


def words(entry):
    text = "{} {} {}".format(entry["title"], entry["fields"].get("Lesson", ""), entry["fields"].get("Applies when", ""))
    return set(word for word in WORD.findall(text.lower()) if word not in STOP)


def consolidate(project):
    """A deterministic Markdown draft: evidence inventory, items to look at, mechanical duplicate hints."""
    entries = parse(project)[1]
    rows = ordered(project, entries or [])
    out = ["# Lesson consolidation draft", "",
           "Proposal only: nothing here is applied. The retro skill reads the lessons for semantic merges, "
           "contradictions and retirements and asks the user; a retirement needs a verified reference "
           "(path and quote), else it is UNVERIFIED and not written.", "", "## Evidence inventory", ""]
    attention = []
    if not rows:
        out += ["No lessons.", ""]
    for entry, info in rows:
        lesson = entry["id"]
        out.append("### {}: {} [{}]".format(lesson, entry["title"], info["effective"]))
        kind, detail = info["origin"]
        out.append("- Origin evidence (from {}): {}: {}".format(entry["fields"].get("From", "-"), kind, detail))
        if kind != "verified":
            attention.append("- {}: origin evidence {}: {}".format(lesson, kind, detail))
        out.append("- Confirmations: {} ({}); project evidence {}".format(
            plural(len(info["experiments"]), "distinct experiment"), ", ".join(info["experiments"]) or "none",
            info["project"]))
        for date, source, text, ok, why, note in info["confirmations"]:
            state = "verified" if ok else "UNVERIFIED: " + why
            out.append("  - {} {}: {}: {}{}".format(date, source, state, text, " ({})".format(note) if note else ""))
            if not ok:
                attention.append("- {}: confirmation {} {} UNVERIFIED: {}".format(lesson, date, source, why))
        if info["retirement"]:
            kind, detail = info["retirement"]
            applied = "" if info["effective"] == "retired" else " (not applied: the lesson stays active)"
            out.append("- Retirement: {}: {}{}".format(kind, detail, applied))
            if kind == "UNVERIFIED":
                attention.append("- {}: retirement UNVERIFIED, not applied: {}".format(lesson, detail))
        elif not info["experiments"] and info["effective"] == "active":
            attention.append("- {}: never confirmed by another experiment.".format(lesson))
        out.append("")
    out += ["## Attention", ""] + (sorted(attention, key=lambda item: (int(re.search(r"[0-9]+", item).group()), item))
                                   or ["None."]) + [""]
    active = [(entry, words(entry)) for entry, info in sorted(rows, key=lambda row: number(row[0]))
              if info["effective"] == "active"]
    hints = []
    for index, (first, first_words) in enumerate(active):
        for second, second_words in active[index + 1:]:
            union = first_words | second_words
            overlap = len(first_words & second_words) / float(len(union)) if union else 0.0
            if overlap >= DUPLICATE:
                hints.append("- {} ~ {}: word overlap {:.2f} (title, Lesson, Applies when). Check for a merge "
                             "or a contradiction.".format(first["id"], second["id"], overlap))
    out += ["## Duplicate hints (mechanical)", ""] + (hints or ["None at word overlap {:.2f} or more.".format(DUPLICATE)])
    return "\n".join(out) + "\n"
