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
- It writes the research-skills rules (setup/agents-block.md) once for the
  user, in ~/.config/research-skills/AGENTS.md ($XDG_CONFIG_HOME when set), and
  wires every agent that is installed to that file: an @ import in
  ~/.claude/CLAUDE.md (or $CLAUDE_CONFIG_DIR), an entry in the instructions of
  OpenCode's global opencode.json, and a block between two marker lines in
  ~/.codex/AGENTS.md (or $CODEX_HOME), since Codex has no imports. An agent
  whose folder is missing is left alone; an OpenCode .jsonc or unreadable
  config is not edited, and the line to add is printed. --no-global writes
  nothing in the home folder.
- It leaves AGENTS.md to the project's own rules. A research-skills block that
  an earlier version wrote between two marker lines is moved out of it; the
  text outside the marker lines never changes. It makes AGENTS.md, with a
  title only, when there is none.
- It writes AGENTS.local.md, which git ignores: a few lines that say the
  project follows research-skills, with its language, roadmap and vault, and
  where the rules are. CLAUDE.md imports AGENTS.md and AGENTS.local.md (the
  script adds the lines it lacks, or makes the file), and opencode.json lists
  AGENTS.local.md among its instructions. Codex reads the global block.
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

A CLAUDE.md that is a link to AGENTS.md is not changed: the script says how to
make it a file, since otherwise Claude Code never reads AGENTS.local.md.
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
BRINGS_IN_LOCAL = re.compile(r"@(\./)?AGENTS\.local\.md\b")
LOCAL = "AGENTS.local.md"
OPENCODE = "opencode.json"
LANGUAGE_NAMES = {"en": "English", "pt": "Portuguese"}
ROADMAP_NAMES = {"files": "files in roadmap/", "github": "GitHub issues", "plane": "Plane work items"}
GUARD = """# research-skills

These rules apply only in a project whose folder holds `.agents/research.json`,
a project set up by research-skills. Elsewhere, ignore them.
"""
WRITTEN = """<!-- Written by the research-skills setup (setup_project.py) and replaced on
every setup. Do not edit it: put your own rules in your agent's own file. -->
"""
WRITTEN_BLOCK = """<!-- The research-skills setup writes the text between the two marker lines
and replaces it on every setup. Put your own rules outside them. -->
"""


def config_home():
    return os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")


def global_rules():
    """The path of the user's research-skills rules."""
    return os.path.join(config_home(), "research-skills", "AGENTS.md")


def shown(path):
    """A path as the user would write it: ~/... under the home folder."""
    home = os.path.expanduser("~")
    return "~/" + os.path.relpath(path, home) if path.startswith(home + os.sep) else path


def block_body():
    """The rules without their marker lines and the comment that follows the first one."""
    lines = read(os.path.join(ASSETS, "agents-block.md")).strip().splitlines()[1:-1]
    text = "\n".join(lines).strip()
    return re.sub(r"^<!--.*?-->\s*", "", text, flags=re.S)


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


def markers(text, name):
    """The line numbers of the start and end marker lines, or None when there are none."""
    lines = text.splitlines()
    starts = [number for number, line in enumerate(lines) if line.strip() == START]
    ends = [number for number, line in enumerate(lines) if line.strip() == END]
    if not starts and not ends:
        return None
    if len(starts) != 1 or len(ends) != 1 or starts[0] > ends[0]:
        raise Refusal("{} needs one line '{}' followed by one line '{}', or neither.".format(name, START, END))
    return starts[0], ends[0]


def with_block(text, block, name="AGENTS.md"):
    """The text with the block in it. Only what is between the marker lines changes."""
    found = markers(text, name)
    if found is None:
        return (text.rstrip() + "\n\n" if text.strip() else TITLE + "\n\n") + block + "\n"
    lines = text.splitlines()
    return "\n".join(lines[: found[0]] + [block] + lines[found[1] + 1 :]) + "\n"


def without_block(text, name="AGENTS.md"):
    """The text with the block between the marker lines taken out, and whether there was one."""
    found = markers(text, name)
    if found is None:
        return text, False
    lines = text.splitlines()
    before, after = "\n".join(lines[: found[0]]).rstrip(), "\n".join(lines[found[1] + 1 :]).strip("\n")
    joined = before + ("\n\n" + after if before and after else after)
    return (joined.rstrip() + "\n" if joined.strip() else TITLE + "\n"), True


def with_lines(text, lines):
    """The text with the lines it lacks added at the end, and the lines added."""
    missing = [line for line in lines if line not in text.splitlines()]
    if not missing:
        return text, []
    return text + ("\n" if text and not text.endswith("\n") else "") + "\n".join(missing) + "\n", missing


def local_text(settings):
    vault = "recorded in `.agents/research.json`" if settings.get("vault") else "not set up yet"
    roadmap = (settings.get("roadmap") or {}).get("backend", "files")
    return """# research-skills in this project

<!-- Written by the research-skills setup and replaced on every setup. Git
ignores it: put the project's own rules in AGENTS.md. -->

This project follows the research-skills conventions.

- Reports: written in {}.
- Research questions: kept as {}.
- Vault: {}.

The research-skills rules are in your global instructions, from
`{}`. If they are not there, read
`.agents/skills/harness/setup/agents-block.md` before any work, and follow it.
""".format(LANGUAGE_NAMES.get(settings.get("language"), "English"), ROADMAP_NAMES.get(roadmap, roadmap), vault,
           shown(global_rules()))


def opencode_instructions(path, entry, project):
    """(new text or None, what to say) for an opencode config that should list entry among its instructions."""
    if os.path.isfile(path[:-len(".json")] + ".jsonc"):
        return None, "it uses opencode.jsonc, which this script does not edit: add \"{}\" to its instructions".format(entry)
    found = {}
    if os.path.isfile(path):
        try:
            found = json.loads(read(path))
        except ValueError:
            found = None
    if not isinstance(found, dict) or not isinstance(found.get("instructions", []), list):
        message = "{} is not a JSON object with an instructions list".format(shown(path))
        if project:
            raise Refusal(message + ". Fix it first.")
        return None, message + ": add \"{}\" to its instructions".format(entry)
    if entry in found.get("instructions", []):
        return None, "it lists {}".format(entry)
    found.setdefault("$schema", "https://opencode.ai/config.json")
    found["instructions"] = found.get("instructions", []) + [entry]
    return json.dumps(found, indent=2) + "\n", "{} was added to its instructions".format(entry)


def home_changes():
    """[(path, new text or None, what to say)] for the user's rules file and each installed agent's wiring."""
    rules = global_rules()
    wanted = WRITTEN + "\n" + GUARD + "\n" + block_body() + "\n"
    current = read(rules) if os.path.isfile(rules) else None
    changes = [(rules, None if current == wanted else wanted,
                "up to date" if current == wanted else ("written" if current is None else "replaced"))]
    claude = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    if os.path.isdir(claude):
        path = os.path.join(claude, "CLAUDE.md")
        text = read(path) if os.path.isfile(path) else ""
        line = "@" + shown(rules)
        new, added = with_lines(text, [line])
        changes.append((path, new if added else None, "the import {} {}".format(line, "was added" if added else "is there")))
    opencode = os.path.join(config_home(), "opencode")
    if os.path.isdir(opencode):
        path = os.path.join(opencode, OPENCODE)
        new, said = opencode_instructions(path, shown(rules), project=False)
        changes.append((path, new, said))
    codex = os.environ.get("CODEX_HOME") or os.path.join(os.path.expanduser("~"), ".codex")
    if os.path.isdir(codex):
        path = os.path.join(codex, "AGENTS.md")
        text = read(path) if os.path.isfile(path) else ""
        block = START + "\n" + WRITTEN_BLOCK + "\n" + GUARD + "\n" + block_body() + "\n" + END
        new = with_block(text, block, shown(path))
        said = "the block is up to date" if new == text else ("the block was written" if START not in text
                                                              else "the block was replaced")
        if os.path.isfile(os.path.join(codex, "AGENTS.override.md")):
            said += "; warning: AGENTS.override.md is there, and Codex reads it instead"
        changes.append((path, None if new == text else new, said))
    return changes


def project_files(settings):
    """[(path, new text or None, what to say)] for AGENTS.md, AGENTS.local.md, CLAUDE.md and opencode.json."""
    changes = []
    agents = os.path.join(PROJECT, "AGENTS.md")
    if os.path.isfile(agents):
        text = read(agents)
        new, moved = without_block(text)
        changes.append((agents, new if moved else None, "the research-skills block was moved out; the project's "
                        "own text is as it was" if moved else "the project's own text, unchanged"))
    else:
        changes.append((agents, TITLE + "\n", "made, for the project's own rules"))
    local = os.path.join(PROJECT, LOCAL)
    wanted = local_text(settings)
    current = read(local) if os.path.isfile(local) else None
    changes.append((local, None if current == wanted else wanted,
                    "up to date" if current == wanted else ("written" if current is None else "replaced")))
    claude = os.path.join(PROJECT, "CLAUDE.md")
    if os.path.islink(claude) and os.path.realpath(claude) == os.path.realpath(agents):
        changes.append((claude, None, "it is a link to AGENTS.md, so Claude Code never reads AGENTS.local.md: make "
                        "it a file with the lines '@AGENTS.md' and '@AGENTS.local.md'"))
    else:
        text = read(claude) if os.path.isfile(claude) else ""
        wanted_lines = [line for line, pattern in (("@AGENTS.md", BRINGS_IN), ("@" + LOCAL, BRINGS_IN_LOCAL))
                        if not pattern.search(text)]
        new, added = with_lines(text, wanted_lines)
        said = ("made with " if not text else "added ") + " and ".join(added) if added else "it imports AGENTS.md and " + LOCAL
        changes.append((claude, new if added else None, said))
    path = os.path.join(PROJECT, OPENCODE)
    new, said = opencode_instructions(path, LOCAL, project=True)
    changes.append((path, new, said))
    return changes


def with_ignored(text, wanted):
    """The text of .gitignore with the wanted lines that it lacks added at the end, and how many they are."""
    present = set(line.strip() for line in text.splitlines())
    missing = [line.strip() for line in wanted.splitlines() if line.strip() and line.strip() not in present]
    if not missing:
        return text, 0
    return text + ("\n" if text and not text.endswith("\n") else "") + "\n".join(missing) + "\n", len(missing)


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


def setup_project(language=None, roadmap=None, home=True):
    repository = has_repository()
    link = link_is_missing()
    ignore = os.path.join(PROJECT, ".gitignore")
    ignored = read(ignore) if os.path.isfile(ignore) else ""
    ignored_after, added = with_ignored(ignored, read(os.path.join(ASSETS, "gitignore")))
    recorded = recorded_settings()
    settings, said = with_language(recorded, language)
    settings, said_roadmap = with_roadmap(settings, roadmap)
    claude, gate = claude_settings()
    files = project_files(settings)
    homes = home_changes() if home else []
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
    for target, text, _ in files + homes:
        if text is not None:
            folder = os.path.dirname(target)
            if not os.path.isdir(folder):
                os.makedirs(folder)
            write(target, text)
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

    print("git: the repository {}".format("was already there" if repository else "was made"))
    for target, _, done in files:
        print("{}: {}".format(os.path.relpath(target, PROJECT), done))
    print(".gitignore: {}".format("{} lines added".format(added) if added else "nothing to add"))
    print(".claude/skills: the link {}".format("was made" if link else "was already there"))
    print("{}: {}".format(SETTINGS, said))
    print("{}: {}".format(SETTINGS, said_roadmap))
    print("{}: the stop gate {}".format(CLAUDE_SETTINGS, "was added" if gate else "is in place"))
    print("capture lists: initialized in .agents/; existing entries preserved")
    print("reading queue: {}; existing entries preserved".format(later.QUEUE))
    if not home:
        print("global rules: not written (--no-global); {} is what to read".format(
            os.path.join(PLACE, "setup", "agents-block.md")))
    for target, _, done in homes:
        print("{}: {}".format(shown(target), done))
    for folder in old_report_skills():
        print("warning: {} holds the old report skill, now experiment-report; delete that folder "
              "(this script deletes nothing)".format(folder))
    return 0


def main():
    parser = argparse.ArgumentParser(description="Put the conventions of research-skills in place in a project.")
    parser.add_argument("--project", help="the project folder, when this script is not inside it")
    parser.add_argument("--language", choices=LANGUAGES, help="the language of the project's reports")
    parser.add_argument("--roadmap", choices=ROADMAPS, help="where the research roadmap is kept (first setup only)")
    parser.add_argument("--no-global", action="store_true", help="write nothing in the home folder")
    options = parser.parse_args()
    try:
        if options.project and os.path.realpath(options.project) != PROJECT:
            script = install(options.project)
            sys.stdout.flush()
            command = [sys.executable, script] + (["--language", options.language] if options.language else [])
            command += ["--roadmap", options.roadmap] if options.roadmap else []
            command += ["--no-global"] if options.no_global else []
            return subprocess.call(command)
        return setup_project(options.language, options.roadmap, not options.no_global)
    except (Refusal, OSError) as refusal:
        print("setup_project: {}".format(refusal), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
