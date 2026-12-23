"""Project-shared side ideas and tentative lessons; never promote or route automatically.

The grammar is deliberately line-based: one titled entry and one field per line.
Unknown text/fields and malformed entries are errors, not silently skipped items.
Evidence and approval are recorded provenance, not proof of truth or user identity.
"""

import datetime
import os
import re
import urllib.parse

KINDS = {
    "parked": (".agents/parked-ideas.md", "Parked ideas", "I", ["Idea"]),
    "candidates": (".agents/candidate-lessons.md", "Candidate lessons", "C", ["Lesson", "Applies when"]),
}
TEMPLATES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "retro-template")
COMMON = ["Date", "From", "Origin", "Evidence", "Status"]
OPTIONAL = ["Route", "Target", "Approval", "Reason"]
COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
FIELD = re.compile(r"^\*\*([A-Za-z ]+):\*\* *(.*?)\s*$")
APPROVAL = re.compile(r"(?P<date>[0-9-]+) by user: (?P<decision>.+)")
WORD = re.compile(r"[a-z][a-z0-9]{2,}")
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*$")


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def words(text, stop):
    """The set of lower-case words of three or more letters in text, without the stop words."""
    return set(word for word in WORD.findall(text.lower()) if word not in stop)


def jaccard(first, second):
    """Word overlap of two sets: shared words over all words, 0.0 when either is empty."""
    return len(first & second) / float(len(first | second)) if first and second else 0.0


def initialization_problems(project):
    problems = []
    for path, title, letter, fields in KINDS.values():
        full = os.path.join(project, path)
        if os.path.lexists(full) and (os.path.islink(full) or not os.path.isfile(full)):
            problems.append("{} must be a regular file, not a link or directory.".format(path))
    return problems


def initialize(project):
    """Create missing lists in the main checkout; preserve existing files, commit nothing."""
    problems = initialization_problems(project)
    if problems:
        raise OSError(" ".join(problems))
    for path, title, letter, fields in KINDS.values():
        full = os.path.join(project, path)
        if not os.path.exists(full):
            os.makedirs(os.path.dirname(full), exist_ok=True)
            try:
                with open(full, "x", encoding="utf-8") as handle:
                    handle.write(read(os.path.join(TEMPLATES, os.path.basename(path))))
            except FileExistsError:
                pass  # another session initialized it; never overwrite


def experiment_exists(project, name):
    if not SLUG.fullmatch(name):
        return False
    return any(os.path.isdir(os.path.join(project, folder, name))
               for folder in ("experiments", os.path.join(".worktrees", name, "experiments")))


def dated(value):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        return False
    try:
        datetime.datetime.strptime(value, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def meaningful(value):
    return bool(value.strip()) and value.strip().lower().rstrip(".") not in (
        "none", "n/a", "todo", "tbd", "reason", "evidence", "origin", "target", "title", "verify") and not re.search(r"<[^>]+>|\[verify\]", value)


def route_exists(project, values):
    """Check a durable destination, without fetching URLs or writing a tracker."""
    route, target = values.get("Route"), values.get("Target", "")
    url = urllib.parse.urlsplit(target)
    if url.scheme:
        return route == "roadmap" and url.scheme in ("http", "https") and bool(url.netloc)
    path = target.split("#", 1)[0]
    parts = path.split("/")
    if any(part in ("", ".", "..") for part in parts) or "\\" in path:
        return False
    expected = {"roadmap": "roadmap", "brainstorm": "brainstorms",
                "experiment": "experiments", "amendment": "experiments"}.get(route)
    if len(parts) < 2 or parts[0] != expected:
        return False
    if route == "amendment" and (len(parts) != 3 or parts[1] != values.get("From") or parts[2] != "PLAN.md" or not url.fragment):
        return False
    roots = [project]
    if expected == "experiments" and SLUG.fullmatch(parts[1]):
        roots.append(os.path.join(project, ".worktrees", parts[1]))
    return any(os.path.exists(os.path.join(root, path)) for root in roots)


def parse(kind, project):
    """Return (entries, problems), including errors for text no valid entry owns."""
    path, title, letter, specific = KINDS[kind]
    full = os.path.join(project, path)
    if not os.path.isfile(full) or os.path.islink(full):
        return [], ["{} is missing or not a regular file. Run retro.py init in the project folder.".format(path)]
    text = read(full)
    problems, entries, current = [], [], None
    if text.count("<!--") != text.count("-->"):
        problems.append("{}: unbalanced comments.".format(path))
    lines = COMMENT.sub("", text).splitlines()
    if not lines or lines[0] != "# " + title:
        problems.append("{}: the first line must read '# {}'.".format(path, title))
    for number, line in enumerate(lines[1:], 2):
        if not line.strip():
            continue
        where = "{}:{}".format(path, number)
        if line.startswith("##"):
            current = None
            match = re.fullmatch(r"## (" + letter + r"[1-9][0-9]*): (.+)", line)
            if not match:
                problems.append("{}: expected '## {}<n>: <title>'.".format(where, letter))
                continue
            entry, heading = match.groups()
            current = (entry, heading, {})
            entries.append(current)
            if entry != letter + str(len(entries)):
                problems.append("{}: ids must be unique and numbered {}1, {}2, ... in order.".format(where, letter, letter))
            if not meaningful(heading):
                problems.append("{}: write a meaningful title.".format(where))
            continue
        match = FIELD.fullmatch(line)
        if current is None or not match:
            problems.append("{}: unexpected text; use one **Field:** value per line inside an entry.".format(where))
            continue
        field, value = match.groups()
        values = current[2]
        if field not in COMMON + specific + OPTIONAL:
            problems.append("{}: unknown field {}.".format(where, field))
        if field in values:
            problems.append("{}: duplicate field {}.".format(where, field))
        values[field] = value
    for entry, heading, values in entries:
        where = "{}: {}".format(path, entry)
        for field in COMMON + specific:
            if not meaningful(values.get(field, "")):
                problems.append("{}: {} needs a meaningful value.".format(where, field))
        if not dated(values.get("Date", "")):
            problems.append("{}: Date must be a valid YYYY-MM-DD.".format(where))
        source = values.get("From", "")
        if source != "project" and not experiment_exists(project, source):
            problems.append("{}: From must name project or an existing experiment.".format(where))
        status = values.get("Status", "")
        allowed = ("open", "routed", "dropped") if kind == "parked" else ("open", "promoted", "dropped")
        if status not in allowed:
            problems.append("{}: Status must be {}.".format(where, ", ".join(allowed)))
        needed = []
        if status == "dropped":
            needed = ["Reason"]
        elif status == "routed":
            needed = ["Route", "Target"]
            if values.get("Route") not in ("roadmap", "brainstorm", "experiment", "amendment"):
                problems.append("{}: Route must be roadmap, brainstorm, experiment or amendment.".format(where))
            try:
                exists = route_exists(project, values)
            except ValueError:
                exists = False
            if not exists:
                problems.append("{}: Target must be an existing route destination (roadmap URL also allowed).".format(where))
            if values.get("Route") == "amendment":
                needed.append("Approval")
        elif status == "promoted":
            needed = ["Target", "Approval"]
            if not re.fullmatch(r"L[1-9][0-9]*", values.get("Target", "")):
                problems.append("{}: Target must name an existing L<n> in LESSONS.md.".format(where))
        for field in needed:
            if not meaningful(values.get(field, "")):
                problems.append("{}: {} needs a meaningful value for {}.".format(where, field, status))
        for field in OPTIONAL:
            if field in values and field not in needed:
                problems.append("{}: {} is not used with this status/route; remove the stale field.".format(where, field))
        if "Approval" in needed:
            approval = APPROVAL.fullmatch(values.get("Approval", ""))
            if not approval or not dated(approval.group("date")) or not meaningful(approval.group("decision")):
                problems.append("{}: Approval must read 'YYYY-MM-DD by user: <decision>'.".format(where))
    return entries, problems


def problems(project, experiment=None, lessons=None):
    """Structure is checked globally; only this experiment's unresolved entries block closure."""
    found = []
    for kind in ("parked", "candidates"):
        entries, invalid = parse(kind, project)
        found.extend(invalid)
        for entry, title, values in entries:
            where = "{}: {}".format(KINDS[kind][0], entry)
            if experiment and values.get("From") == experiment and values.get("Status") == "open":
                found.append("{} is open from {}. Route or drop it before closing.".format(where, experiment))
            if kind == "candidates" and values.get("Status") == "promoted" and lessons is not None:
                matching = [item for item in lessons if item[0] == values.get("Target")]
                if len(matching) != 1 or matching[0][2].get("From") != values.get("From"):
                    found.append("{}: promoted Target must be one lesson with the same From in LESSONS.md.".format(where))
    return found


def listing(kind, project, everything=False):
    entries, invalid = parse(kind, project)
    if invalid:
        raise ValueError("\n".join(invalid))
    lines = ["{} [{}] {} (from {}; origin {}; evidence {})".format(
        entry, values["Status"], title, values["From"], values["Origin"], values["Evidence"])
        for entry, title, values in entries if everything or values["Status"] == "open"]
    return "\n".join(lines) if lines else "No {} {}.".format("recorded" if everything else "open", KINDS[kind][1].lower())
