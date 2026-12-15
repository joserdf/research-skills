#!/usr/bin/env python3
"""The research roadmap: one item per research question, in the backend the project chose.

The backend is recorded in .agents/research.json under "roadmap":

    {"backend": "files"}
    {"backend": "github", "repo": "<owner>/<name>", "root": <number of the Roadmap issue>}
    {"backend": "plane", "workspace": "<slug>", "project": "<id>", "root": "<id of the Roadmap work item>"}

Every backend holds the same text per question, from roadmap-template/QUESTION.md:
a title line "# Question: ...", a "**Status:**" line (open, in experiment
<slug>, answered or dropped) and the sections Question, Hypothesis, Prediction,
Refutation, Prior evidence, Cost, Experiments and Answer. In the files backend a
question is roadmap/<slug>.md in the project folder, and a "**Blocked by:**"
line names the questions that must be answered first; GitHub and Plane hold the
questions as sub-items of one Roadmap item, with native blocked-by relations.

    python3 .agents/skills/harness/roadmap.py backend                 (prints the backend and what it lacks)
    python3 .agents/skills/harness/roadmap.py use <backend> [key=value ...]
    python3 .agents/skills/harness/roadmap.py new <slug>              (files: prints the path of the new question)
    python3 .agents/skills/harness/roadmap.py list                    (files: one line per question)
    python3 .agents/skills/harness/roadmap.py check [question.md ...] (files: every question by default)
    python3 .agents/skills/harness/roadmap.py check --body <file|->   (the body of a GitHub or Plane item)

check lists the problems and exits with 1 when there are any.
"""

import argparse
import collections
import json
import os
import re
import sys

sys.dont_write_bytecode = True  # no __pycache__ in the project's committed harness
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import worktrees  # noqa: E402

TEMPLATE = os.path.join(HERE, "roadmap-template", "QUESTION.md")
SETTINGS = os.path.join(".agents", "research.json")
FOLDER = "roadmap"
BACKENDS = collections.OrderedDict([
    ("files", ()),
    ("github", ("repo", "root")),
    ("plane", ("workspace", "project", "root")),
])
SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*$")
TITLE = re.compile(r"^# Question: *(.*?)\s*$", flags=re.MULTILINE)
STATUS = re.compile(r"^\*\*Status:\*\* *(.*?)\s*$", flags=re.MULTILINE)
BLOCKED = re.compile(r"^\*\*Blocked by:\*\* *(.*?)\s*$", flags=re.MULTILINE)
IN_EXPERIMENT = re.compile(r"^in experiment ([a-z0-9]+(?:-[a-z0-9]+)*)$")
HEADING = re.compile(r"^## +(.+?)\s*$", flags=re.MULTILINE)
COMMENT = re.compile(r"<!--.*?-->", flags=re.DOTALL)
SECTIONS = ["Question", "Hypothesis", "Prediction", "Refutation", "Prior evidence", "Cost", "Experiments", "Answer"]
REQUIRED = SECTIONS[:6]
STATUSES = "open, in experiment <slug>, answered or dropped"
SETTLED = ("answered", "dropped")


class Refusal(Exception):
    pass


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def project():
    try:
        return worktrees.project_folder()
    except worktrees.Refusal:
        return os.getcwd()


def settings_of(folder):
    """The settings of the project, and the path they are kept in."""
    path = os.path.join(folder, SETTINGS)
    if not os.path.isfile(path):
        return {}, path
    try:
        settings = json.loads(read(path))
    except ValueError:
        settings = None
    if not isinstance(settings, dict):
        raise Refusal("{} is not a JSON object.".format(SETTINGS))
    return settings, path


def lacking(roadmap):
    """The keys a roadmap setting still lacks for its backend."""
    return [key for key in BACKENDS.get(roadmap.get("backend"), ()) if roadmap.get(key) in (None, "")]


def backend():
    settings, _ = settings_of(project())
    roadmap = settings.get("roadmap")
    if not isinstance(roadmap, dict) or roadmap.get("backend") not in BACKENDS:
        print("no roadmap backend is recorded; choose one with the research-setup skill")
        return 1
    print(json.dumps(roadmap, sort_keys=True))
    missing = lacking(roadmap)
    if missing:
        print("it lacks {}: make the Roadmap item with the roadmap skill, then record it with `roadmap.py use`".format(
            ", ".join(missing)))
        return 1
    return 0


def use(name, pairs):
    if name not in BACKENDS:
        raise Refusal("The backend must be one of {}.".format(", ".join(BACKENDS)))
    roadmap = {"backend": name}  # type: dict
    for pair in pairs:
        key, equals, value = pair.partition("=")
        if not equals or key not in BACKENDS[name]:
            raise Refusal("The {} backend takes {}.".format(
                name, ", ".join(key + "=..." for key in BACKENDS[name]) or "no other setting"))
        roadmap[key] = int(value) if key == "root" and value.isdigit() else value
    missing = lacking(roadmap)
    if missing:
        raise Refusal("The {} backend needs {}.".format(name, ", ".join(key + "=..." for key in missing)))
    if name == "github" and not re.match(r"^[\w.-]+/[\w.-]+$", roadmap["repo"]):
        raise Refusal("repo is <owner>/<name>.")
    folder = project()
    settings, path = settings_of(folder)
    settings["roadmap"] = roadmap
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(settings, indent=2, sort_keys=True) + "\n")
    print("{}: the roadmap backend is {}".format(SETTINGS, json.dumps(roadmap, sort_keys=True)))
    return 0


def sections(text):
    """The text under each ## heading, without comments, by heading, in order."""
    found = list(HEADING.finditer(text))
    return collections.OrderedDict(
        (match.group(1), COMMENT.sub("", text[match.end(): found[i + 1].start() if i + 1 < len(found) else len(text)]).strip())
        for i, match in enumerate(found)
    )


def status_of(text):
    found = STATUS.search(COMMENT.sub("", text))
    return found.group(1) if found else None


def blockers_of(text):
    found = BLOCKED.search(COMMENT.sub("", text))
    if not found or found.group(1).strip().lower() in ("", "none"):
        return []
    return [slug.strip() for slug in found.group(1).split(",") if slug.strip()]


def experiment_exists(folder, slug):
    if os.path.isdir(os.path.join(folder, "experiments", slug)):
        return True
    return any(name == slug for name, _, _ in worktrees.experiment_worktrees(folder))


def text_problems(text, folder):
    """The problems of one question's text that do not depend on the other questions."""
    problems = []
    plain = COMMENT.sub("", text)
    title = TITLE.search(plain)
    if not title:
        problems.append("the first line must read '# Question: <title>'")
    elif title.group(1) in ("", "TITLE"):
        problems.append("the title line still reads TITLE")
    status = status_of(text)
    experiment = IN_EXPERIMENT.match(status or "")
    if status is None:
        problems.append("there is no '**Status:**' line")
    elif status not in ("open",) + SETTLED and not experiment:
        problems.append("the status '{}' is not one of {}".format(status, STATUSES))
    found = sections(text)
    if list(found) != SECTIONS:
        problems.append("the sections must be, in order: {}".format(", ".join(SECTIONS)))
    for name in REQUIRED:
        if name in found and not found[name]:
            problems.append("the section {} is empty".format(name))
    if status in SETTLED and not found.get("Answer"):
        problems.append("a question {} needs the Answer section ({})".format(
            status, "the answer and the reports that give it" if status == "answered" else "why it was dropped"))
    if experiment:
        slug = experiment.group(1)
        if not experiment_exists(folder, slug):
            problems.append("the experiment {} is neither in experiments/ nor in a worktree".format(slug))
        if slug not in found.get("Experiments", ""):
            problems.append("the Experiments section does not name {}".format(slug))
    return problems


def question_paths(folder):
    place = os.path.join(folder, FOLDER)
    if not os.path.isdir(place):
        return []
    return sorted(os.path.join(place, name) for name in os.listdir(place) if name.endswith(".md"))


def slug_of(path):
    return os.path.splitext(os.path.basename(path))[0]


def cycle_from(slug, graph):
    """A list of slugs that leads from slug back to itself, or None."""
    path, seen = [slug], set()

    def walk(node):
        for nxt in graph.get(node, ()):
            if nxt == slug:
                return path + [slug]
            if nxt not in seen:
                seen.add(nxt)
                path.append(nxt)
                found = walk(nxt)
                if found:
                    return found
                path.pop()
        return None

    return walk(slug)


def check_files(paths):
    folder = project()
    everything = {slug_of(path): read(path) for path in question_paths(folder)}
    paths = paths or [os.path.join(folder, FOLDER, slug + ".md") for slug in sorted(everything)]
    if not paths:
        print("there are no questions in {}/".format(FOLDER))
        return 0
    graph = {slug: blockers_of(text) for slug, text in everything.items()}
    failed = False
    for path in paths:
        slug = slug_of(path)
        text = read(path)
        problems = [] if SLUG.match(slug) else ["the file name must be a slug: lowercase letters, digits, single hyphens"]
        problems += text_problems(text, folder)
        blockers = blockers_of(text)
        for blocker in blockers:
            if blocker not in everything:
                problems.append("it is blocked by {}, which is not in {}/".format(blocker, FOLDER))
        cycle = cycle_from(slug, graph)
        if cycle:
            problems.append("it blocks itself: {}".format(" -> ".join(cycle)))
        status = status_of(text) or ""
        open_blockers = [b for b in blockers if b in everything and status_of(everything[b]) not in SETTLED]
        if IN_EXPERIMENT.match(status) and open_blockers:
            problems.append("an experiment works on it while {} is not answered".format(", ".join(open_blockers)))
        if problems:
            failed = True
            for problem in problems:
                print("{}: {}".format(os.path.relpath(path, folder), problem), file=sys.stderr)
    if not failed:
        print("{} question(s) checked, no problems".format(len(paths)))
    return 1 if failed else 0


def check_body(source):
    text = sys.stdin.read() if source == "-" else read(source)
    problems = text_problems(text, project())
    if BLOCKED.search(COMMENT.sub("", text)):
        problems.append("a GitHub or Plane item keeps its blockers as native relations, not as a Blocked by line")
    for problem in problems:
        print("body: {}".format(problem), file=sys.stderr)
    if not problems:
        print("the body has no problems")
    return 1 if problems else 0


def listing():
    folder = project()
    everything = collections.OrderedDict((slug_of(path), read(path)) for path in question_paths(folder))
    if not everything:
        print("there are no questions in {}/".format(FOLDER))
        return 0
    for slug, text in everything.items():
        title = TITLE.search(COMMENT.sub("", text))
        waiting = [b for b in blockers_of(text) if status_of(everything.get(b, "")) not in SETTLED]
        line = "{}  [{}]  {}".format(slug, status_of(text) or "no status", title.group(1) if title else "")
        print(line + ("  (blocked by {})".format(", ".join(waiting)) if waiting else ""))
    return 0


def new(slug):
    if not SLUG.match(slug):
        raise Refusal("The slug may hold lowercase letters, digits and single hyphens only.")
    path = os.path.join(project(), FOLDER, slug + ".md")
    if os.path.exists(path):
        raise Refusal("The question {} already exists.".format(slug))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(read(TEMPLATE))
    print(path)
    return 0


def main():
    parser = argparse.ArgumentParser(description="The research roadmap: one item per research question.")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("backend", help="print the roadmap backend and what it lacks")
    using = commands.add_parser("use", help="record the roadmap backend in .agents/research.json")
    using.add_argument("backend", choices=list(BACKENDS))
    using.add_argument("settings", nargs="*", help="key=value: repo and root for github; workspace, project and root for plane")
    commands.add_parser("new", help="start a question in roadmap/ of the project folder").add_argument("slug")
    commands.add_parser("list", help="one line per question in roadmap/")
    checking = commands.add_parser("check", help="list the problems of questions")
    checking.add_argument("questions", nargs="*")
    checking.add_argument("--body", help="check the body of a GitHub or Plane item, from a file or - for stdin")
    options = parser.parse_args()
    try:
        if options.command == "backend":
            return backend()
        if options.command == "use":
            return use(options.backend, options.settings)
        if options.command == "new":
            return new(options.slug)
        if options.command == "list":
            return listing()
        if options.command == "check":
            return check_body(options.body) if options.body else check_files(options.questions)
        parser.print_help()
        return 2
    except (Refusal, OSError) as refusal:
        print("roadmap: {}".format(refusal), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
