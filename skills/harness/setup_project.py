#!/usr/bin/env python3
"""Put the conventions of research-skills in place in a project.

Where the skills are installed for the user (for example in ~/.claude/skills),
call this script there with the project folder:

    python3 <skills>/harness/setup_project.py --project <folder> [--language en|pt]

It copies its own harness folder into <folder>/.agents/skills/harness,
replacing an older copy, and then runs that copy. Where the skills were copied
into .agents/skills/ of the project instead, call the copy that is there:

    python3 .agents/skills/harness/setup_project.py [--language en|pt]

The project is the folder that holds .agents/. The script does the following:

- It makes the project a git repository, if it is not one.
- It writes the rules for agents into AGENTS.md, between two marker lines. It
  makes the file, or adds the block at the end of the file that is there, or
  replaces the block that an earlier call wrote. It never changes the text
  outside the marker lines.
- It adds to .gitignore the lines of setup/gitignore that are not in it.
- It makes .claude/skills a link to .agents/skills, which is where Claude Code
  looks for the skills.
- It records the language of the project's reports in .agents/research.json:
  the one given with --language, else the one recorded, else English. It
  records there too where the research roadmap is kept, given with --roadmap
  (files, github or plane; files by default). A recorded roadmap backend is
  changed only by the roadmap skill, which moves the questions first, so a
  different --roadmap is refused.
- It initializes the shared parked-ideas and candidate-lessons lists and the
  reading queue (literature/later.md) without overwriting them.
- It adds the stop gate (stop_gate.py) as a Stop hook to the committed
  .claude/settings.json, keeping whatever else the file holds.

Apart from that copy, it checks everything before it writes anything, prints
a summary, and commits nothing. Call it again after a newer version of the
skills, and the project is up to date.

It warns, deleting nothing, when a folder named report still holds the report
skill of an earlier version (renamed experiment-report in v0.4.0), in the
project's .agents/skills/ or in ~/.claude/skills/.

Where the project has a CLAUDE.md, Claude Code reads that file and not
AGENTS.md. The script then prints one more line, which says whether CLAUDE.md
brings AGENTS.md in. It does not change CLAUDE.md.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True  # no __pycache__ in the project's committed harness
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
import stop_gate  # noqa: E402
import capture  # noqa: E402
import later  # noqa: E402

PLACE = os.path.join(".agents", "skills", "harness")
PROJECT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
ASSETS = os.path.join(HERE, "setup")
LANGUAGES = ["en", "pt"]
ROADMAPS = ["files", "github", "plane"]
SETTINGS = os.path.join(".agents", "research.json")
START = "<!-- research-skills: start -->"
END = "<!-- research-skills: end -->"
TITLE = "# Instructions for agents"
LINK = os.path.join(".claude", "skills")
CLAUDE_SETTINGS = os.path.join(".claude", "settings.json")
TARGET = os.path.join("..", ".agents", "skills")
BRINGS_IN = re.compile(r"@(\./)?AGENTS\.md\b")


class Refusal(Exception):
    pass


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def write(path, text):
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def git(*arguments):
    """Run git in the project folder. Return whether it succeeded and what it printed."""
    try:
        result = subprocess.run(
            ("git", "-C", PROJECT) + arguments,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,
        )
    except FileNotFoundError:
        raise Refusal("git is not installed, and a project needs it.")
    return result.returncode == 0, (result.stdout + result.stderr).strip()


def has_repository():
    """Whether the project folder is a git repository. Refuse a folder that this script is not meant for."""
    if os.path.relpath(HERE, PROJECT) != PLACE:
        message = "Call this with --project <folder>, or call the copy in .agents/skills/harness/ of the project. "
        raise Refusal(message + "This one is in {}.".format(HERE))
    if os.path.isfile(os.path.join(PROJECT, ".git")):
        raise Refusal("Call this in the project folder, not in a worktree of it.")
    found, top = git("rev-parse", "--show-toplevel")
    if found and os.path.realpath(top) != PROJECT:
        raise Refusal("The project must be the top folder of its git repository, and that is {}.".format(top))
    return found


def link_is_missing():
    """Whether .claude/skills is still to be made. Refuse when something else is in its place."""
    link = os.path.join(PROJECT, LINK)
    if not os.path.lexists(link):
        return True
    if os.path.realpath(link) == os.path.join(PROJECT, ".agents", "skills"):
        return False
    message = ".claude/skills is there and is not a link to .agents/skills. "
    raise Refusal(message + "Move the skills that it holds into .agents/skills/ and remove it first.")


def old_report_skills():
    """The folders named report that still hold the report skill of research-skills, renamed experiment-report in
    v0.4.0: the project's .agents/skills/report and the user's ~/.claude/skills/report. Nothing is deleted."""
    found = []
    for folder in (os.path.join(PROJECT, ".agents", "skills", "report"),
                   os.path.join(os.path.expanduser("~"), ".claude", "skills", "report")):
        try:
            head = read(os.path.join(folder, "SKILL.md"))[:2000]
        except (OSError, UnicodeDecodeError):
            continue
        if re.search(r"^name:\s*report\s*$", head, re.M) and "research-skills" in head and folder not in found:
            found.append(folder)
    return found


def with_block(text, block):
    """The text of AGENTS.md with the block in it. Only what is between the marker lines changes."""
    lines = text.splitlines()
    starts = [number for number, line in enumerate(lines) if line.strip() == START]
    ends = [number for number, line in enumerate(lines) if line.strip() == END]
    if not starts and not ends:
        return (text.rstrip() + "\n\n" if text.strip() else TITLE + "\n\n") + block + "\n"
    if len(starts) != 1 or len(ends) != 1 or starts[0] > ends[0]:
        raise Refusal("AGENTS.md needs one line '{}' followed by one line '{}', or neither.".format(START, END))
    return "\n".join(lines[: starts[0]] + [block] + lines[ends[0] + 1 :]) + "\n"


def with_ignored(text, wanted):
    """The text of .gitignore with the wanted lines that it lacks added at the end, and how many they are."""
    present = set(line.strip() for line in text.splitlines())
    missing = [line.strip() for line in wanted.splitlines() if line.strip() and line.strip() not in present]
    if not missing:
        return text, 0
    return text + ("\n" if text and not text.endswith("\n") else "") + "\n".join(missing) + "\n", len(missing)


def claude_file():
    """What to say about CLAUDE.md, or None where the project has none."""
    path = os.path.join(PROJECT, "CLAUDE.md")
    if not os.path.isfile(path):
        return None
    if os.path.realpath(path) == os.path.join(PROJECT, "AGENTS.md") or BRINGS_IN.search(read(path)):
        return "it brings AGENTS.md in"
    return "it does not bring AGENTS.md in, so Claude Code will not read the rules. Add the line '@AGENTS.md' to it."


def recorded_settings():
    """The settings of the project as .agents/research.json holds them, or none."""
    path = os.path.join(PROJECT, SETTINGS)
    settings = {}
    if os.path.isfile(path):
        try:
            settings = json.loads(read(path))
        except ValueError:
            settings = None
        if not isinstance(settings, dict):
            raise Refusal("{} is not a JSON object. Fix it or remove it first.".format(SETTINGS))
    return settings


def claude_settings():
    """The Claude Code settings of the project with the stop gate in them, and whether they change."""
    path = os.path.join(PROJECT, CLAUDE_SETTINGS)
    found = {}
    if os.path.isfile(path):
        try:
            found = json.loads(read(path))
        except ValueError:
            found = None
        if not isinstance(found, dict):
            raise Refusal("{} is not a JSON object. Fix it first.".format(CLAUDE_SETTINGS))
    hooks = found.get("hooks", {})
    if not isinstance(hooks, dict) or not isinstance(hooks.get("Stop", []), list):
        raise Refusal("{}: hooks.Stop must be a list. Fix it first.".format(CLAUDE_SETTINGS))
    settings, present = stop_gate.installed(json.loads(json.dumps(found)))
    return settings, not present


def with_roadmap(settings, backend):
    """The settings with the roadmap backend, and what to say about it. A recorded backend changes only by migration."""
    roadmap = settings.get("roadmap")
    recorded = roadmap.get("backend") if isinstance(roadmap, dict) else None
    if recorded in ROADMAPS:
        if backend not in (None, recorded):
            raise Refusal("The roadmap backend is {}. Change it with the roadmap skill, which moves the questions first.".format(
                recorded))
        return settings, "the roadmap backend is {}".format(recorded)
    backend = backend or "files"
    return dict(settings, roadmap={"backend": backend}), "the roadmap backend was set to {}".format(backend)


def with_language(settings, language):
    """The settings of the project with its language, and what to say about it."""
    recorded = settings.get("language")
    if language is None:
        language = recorded if recorded in LANGUAGES else "en"
    if recorded == language:
        return settings, "the language is {}".format(language)
    settings = dict(settings, language=language)
    if recorded is None:
        return settings, "the language was set to {}".format(language)
    return settings, "the language was changed from {} to {}".format(recorded, language)


def install(project):
    """Copy this harness into .agents/skills/harness of the project, and return the path of the copy's script."""
    project = os.path.realpath(project)
    if not os.path.isdir(project):
        raise Refusal("The project folder {} does not exist.".format(project))
    if os.path.isfile(os.path.join(project, ".git")):
        raise Refusal("Call this in the project folder, not in a worktree of it.")
    target = os.path.join(project, PLACE)
    if os.path.realpath(target) != HERE:
        if os.path.islink(target) or (os.path.exists(target) and not os.path.isdir(target)):
            raise Refusal("{} is there and is not a folder. Remove it first.".format(PLACE))
        fresh = target + ".new"
        shutil.rmtree(fresh, ignore_errors=True)
        shutil.copytree(HERE, fresh, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        if os.path.isdir(target):
            shutil.rmtree(target)
        os.rename(fresh, target)
        print("harness: copied to {}".format(PLACE))
    else:
        print("harness: already in place")
    return os.path.join(target, "setup_project.py")


def setup_project(language=None, roadmap=None):
    repository = has_repository()
    link = link_is_missing()
    agents = os.path.join(PROJECT, "AGENTS.md")
    ignore = os.path.join(PROJECT, ".gitignore")
    before = read(agents) if os.path.isfile(agents) else None
    after = with_block(before or "", read(os.path.join(ASSETS, "agents-block.md")).strip())
    ignored = read(ignore) if os.path.isfile(ignore) else ""
    ignored_after, added = with_ignored(ignored, read(os.path.join(ASSETS, "gitignore")))
    recorded = recorded_settings()
    settings, said = with_language(recorded, language)
    settings, said_roadmap = with_roadmap(settings, roadmap)
    claude, gate = claude_settings()
    problems = capture.initialization_problems(PROJECT)
    path = later.queue_path(PROJECT)
    if os.path.lexists(path) and (os.path.islink(path) or not os.path.isfile(path)):
        problems.append("{} must be a regular file, not a link or directory.".format(later.QUEUE))
    if problems:
        raise Refusal(" ".join(problems))

    if not repository:
        made, message = git("init", "--quiet")
        if not made:
            raise Refusal("git could not make the repository:\n" + message)
    if after != before:
        write(agents, after)
    if added:
        write(ignore, ignored_after)
    if link:
        os.makedirs(os.path.join(PROJECT, ".claude"), exist_ok=True)
        os.symlink(TARGET, os.path.join(PROJECT, LINK))
    if settings != recorded:
        write(os.path.join(PROJECT, SETTINGS), json.dumps(settings, indent=2, sort_keys=True) + "\n")
    if gate:
        os.makedirs(os.path.join(PROJECT, ".claude"), exist_ok=True)
        write(os.path.join(PROJECT, CLAUDE_SETTINGS), json.dumps(claude, indent=2) + "\n")

    capture.initialize(PROJECT)
    later.initialize(PROJECT)

    if before is None:
        done = "made"
    elif after == before:
        done = "the block is up to date"
    elif START in before:
        done = "the block was replaced"
    else:
        done = "the block was added at the end, after the text that was there"
    print("git: the repository {}".format("was already there" if repository else "was made"))
    print("AGENTS.md: {}".format(done))
    print(".gitignore: {}".format("{} lines added".format(added) if added else "nothing to add"))
    print(".claude/skills: the link {}".format("was made" if link else "was already there"))
    print("{}: {}".format(SETTINGS, said))
    print("{}: {}".format(SETTINGS, said_roadmap))
    print("{}: the stop gate {}".format(CLAUDE_SETTINGS, "was added" if gate else "is in place"))
    print("capture lists: initialized in .agents/; existing entries preserved")
    print("reading queue: {}; existing entries preserved".format(later.QUEUE))
    if claude_file():
        print("CLAUDE.md: {}".format(claude_file()))
    for folder in old_report_skills():
        print("warning: {} holds the old report skill, now experiment-report; delete that folder "
              "(this script deletes nothing)".format(folder))
    return 0


def main():
    parser = argparse.ArgumentParser(description="Put the conventions of research-skills in place in a project.")
    parser.add_argument("--project", help="the project folder, when this script is not inside it")
    parser.add_argument("--language", choices=LANGUAGES, help="the language of the project's reports")
    parser.add_argument("--roadmap", choices=ROADMAPS, help="where the research roadmap is kept (first setup only)")
    options = parser.parse_args()
    try:
        if options.project and os.path.realpath(options.project) != PROJECT:
            script = install(options.project)
            sys.stdout.flush()
            command = [sys.executable, script] + (["--language", options.language] if options.language else [])
            command += ["--roadmap", options.roadmap] if options.roadmap else []
            return subprocess.call(command)
        return setup_project(options.language, options.roadmap)
    except (Refusal, OSError) as refusal:
        print("setup_project: {}".format(refusal), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
