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

It ends with an audit, which --audit runs alone, writing nothing and exiting 1
on findings:

    python3 <skills>/harness/setup_project.py --audit --project <folder>

One line per check says ok, finding, or "not checked" with the reason: the
length of AGENTS.md and CLAUDE.md (200 lines or more), a research-skills block
left in AGENTS.md, the imports of CLAUDE.md and opencode.json, AGENTS.local.md
(up to date, ignored by git), the user's rules and each installed agent's
wiring, the harness against the installed skills (only when called from them),
backticked paths that do not exist, an instruction file committed once more
than 30 days ago, the vault's deny rules (vault.py), settings that skip
permission prompts, and, where a plan declares a lean validator, whether this
machine can run it (lean.py check on each Lean project of the experiment).
Findings never fail the setup.

A CLAUDE.md that is a link to AGENTS.md is not changed: the script says how to
make it a file, since otherwise Claude Code never reads AGENTS.local.md.
"""

import argparse
import collections
import json
import os
import re
import shutil
import subprocess
import sys
import time

sys.dont_write_bytecode = True  # no __pycache__ in the project's committed harness
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
import stop_gate  # noqa: E402
import capture  # noqa: E402
import later  # noqa: E402
import lean  # noqa: E402
import vault  # noqa: E402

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
OVERRIDE = "AGENTS.override.md"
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


# A file the setup writes: who it is for (a file name, or rules, claude, opencode, codex), its path, its new text
# (None when it stays), what to say about it, and whether the user must make the change by hand.
Change = collections.namedtuple("Change", "name path text said manual")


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
    """(new text or None, what to say, whether the user must make the change) for an opencode config that should
    list entry among its instructions."""
    if os.path.isfile(path[:-len(".json")] + ".jsonc"):
        return None, "it uses opencode.jsonc, which this script does not edit: add \"{}\" to its instructions".format(
            entry), True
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
        return None, message + ": add \"{}\" to its instructions".format(entry), True
    if entry in found.get("instructions", []):
        return None, "it lists {}".format(entry), False
    found.setdefault("$schema", "https://opencode.ai/config.json")
    found["instructions"] = found.get("instructions", []) + [entry]
    return json.dumps(found, indent=2) + "\n", "{} was added to its instructions".format(entry), False


def claude_home():
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")


def codex_home():
    return os.environ.get("CODEX_HOME") or os.path.join(os.path.expanduser("~"), ".codex")


def home_changes():
    """[Change] for the user's rules file (agent "rules") and each installed agent's wiring."""
    rules = global_rules()
    wanted = WRITTEN + "\n" + GUARD + "\n" + block_body() + "\n"
    current = read(rules) if os.path.isfile(rules) else None
    changes = [Change("rules", rules, None if current == wanted else wanted,
                      "up to date" if current == wanted else ("written" if current is None else "replaced"), False)]
    if os.path.isdir(claude_home()):
        path = os.path.join(claude_home(), "CLAUDE.md")
        text = read(path) if os.path.isfile(path) else ""
        line = "@" + shown(rules)
        new, added = with_lines(text, [line])
        changes.append(Change("claude", path, new if added else None,
                              "the import {} {}".format(line, "was added" if added else "is there"), False))
    opencode = os.path.join(config_home(), "opencode")
    if os.path.isdir(opencode):
        path = os.path.join(opencode, OPENCODE)
        changes.append(Change("opencode", path, *opencode_instructions(path, shown(rules), project=False)))
    if os.path.isdir(codex_home()):
        path = os.path.join(codex_home(), "AGENTS.md")
        text = read(path) if os.path.isfile(path) else ""
        block = START + "\n" + WRITTEN_BLOCK + "\n" + GUARD + "\n" + block_body() + "\n" + END
        new = with_block(text, block, shown(path))
        said = "the block is up to date" if new == text else ("the block was written" if START not in text
                                                              else "the block was replaced")
        if os.path.isfile(os.path.join(codex_home(), OVERRIDE)):
            said += "; warning: {} is there, and Codex reads it instead".format(OVERRIDE)
        changes.append(Change("codex", path, None if new == text else new, said, False))
    return changes


def project_files(settings):
    """[Change] for AGENTS.md, AGENTS.local.md, CLAUDE.md and opencode.json."""
    changes = []
    agents = os.path.join(PROJECT, "AGENTS.md")
    if os.path.isfile(agents):
        text = read(agents)
        new, moved = without_block(text)
        changes.append(Change("AGENTS.md", agents, new if moved else None, "the research-skills block was moved out; "
                              "the project's own text is as it was" if moved else "the project's own text, unchanged",
                              False))
    else:
        changes.append(Change("AGENTS.md", agents, TITLE + "\n", "made, for the project's own rules", False))
    local = os.path.join(PROJECT, LOCAL)
    wanted = local_text(settings)
    current = read(local) if os.path.isfile(local) else None
    changes.append(Change(LOCAL, local, None if current == wanted else wanted,
                          "up to date" if current == wanted else ("written" if current is None else "replaced"), False))
    claude = os.path.join(PROJECT, "CLAUDE.md")
    if os.path.islink(claude) and os.path.realpath(claude) == os.path.realpath(agents):
        changes.append(Change("CLAUDE.md", claude, None, "it is a link to AGENTS.md, so Claude Code never reads "
                              "AGENTS.local.md: make it a file with the lines '@AGENTS.md' and '@AGENTS.local.md'",
                              True))
    else:
        text = read(claude) if os.path.isfile(claude) else ""
        wanted_lines = [line for line, pattern in (("@AGENTS.md", BRINGS_IN), ("@" + LOCAL, BRINGS_IN_LOCAL))
                        if not pattern.search(text)]
        new, added = with_lines(text, wanted_lines)
        said = ("made with " if not text else "added ") + " and ".join(added) if added else "it imports AGENTS.md and " + LOCAL
        changes.append(Change("CLAUDE.md", claude, new if added else None, said, False))
    path = os.path.join(PROJECT, OPENCODE)
    changes.append(Change(OPENCODE, path, *opencode_instructions(path, LOCAL, project=True)))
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


# The audit: what an agent reads in the project, checked without writing anything.

LIMIT = 200  # lines; an instruction file this long or longer is Context Bloat (docs/research/2026-12-19-auditing.md)
FOSSIL_DAYS = 30
SPAN = re.compile(r"`([^`\s]+)`")
NOT_A_PATH = re.compile(r"[<>*?{}\[\]|$]|://")
COMMENTS = re.compile(r"<!--.*?-->", re.S)
OK, FINDING, UNCHECKED = "ok", "finding", "not checked"


def instruction_files(project):
    """The project's AGENTS.md and CLAUDE.md that exist, each once (CLAUDE.md may be a link to AGENTS.md)."""
    found, seen = [], set()
    for name in ("AGENTS.md", "CLAUDE.md"):
        path = os.path.join(project, name)
        if os.path.isfile(path) and os.path.realpath(path) not in seen:
            seen.add(os.path.realpath(path))
            found.append((name, path))
    return found


def check_length(project):
    files = instruction_files(project)
    if not files:
        return [(UNCHECKED, "length", "neither AGENTS.md nor CLAUDE.md is there")]
    counts = [(name, len(read(path).splitlines())) for name, path in files]
    long = ["{} has {} lines".format(name, count) for name, count in counts if count >= LIMIT]
    lines = lambda count: "{} line{}".format(count, "" if count == 1 else "s")
    if long:
        return [(FINDING, "length", "; ".join(long) + " ({} or more is too long: move procedure into a skill or a "
                 "document the file points to)".format(LIMIT))]
    return [(OK, "length", ", ".join("{} {}".format(name, lines(count)) for name, count in counts))]


def check_block(project):
    path = os.path.join(project, "AGENTS.md")
    if not os.path.isfile(path):
        return [(FINDING, "block", "AGENTS.md is missing; setup makes it")]
    try:
        found = markers(read(path), "AGENTS.md")
    except Refusal as refusal:
        return [(FINDING, "block", str(refusal))]
    if found:
        return [(FINDING, "block", "AGENTS.md still holds the research-skills block of an earlier version; "
                 "setup moves it out")]
    return [(OK, "block", "AGENTS.md holds the project's own text only")]


def check_imports(project):
    results = []
    claude, agents = os.path.join(project, "CLAUDE.md"), os.path.join(project, "AGENTS.md")
    if os.path.islink(claude) and os.path.realpath(claude) == os.path.realpath(agents):
        results.append((FINDING, "imports", "CLAUDE.md is a link to AGENTS.md, so Claude Code never reads "
                        "AGENTS.local.md: make it a file with the lines '@AGENTS.md' and '@AGENTS.local.md'"))
    elif not os.path.isfile(claude):
        results.append((FINDING, "imports", "CLAUDE.md is missing, so Claude Code never reads AGENTS.local.md; "
                        "setup makes it"))
    else:
        text = read(claude)
        missing = [line for line, pattern in (("@AGENTS.md", BRINGS_IN), ("@" + LOCAL, BRINGS_IN_LOCAL))
                   if not pattern.search(text)]
        results.append((FINDING, "imports", "CLAUDE.md does not import " + " and ".join(missing)) if missing
                       else (OK, "imports", "CLAUDE.md imports AGENTS.md and " + LOCAL))
    text, said, manual = opencode_instructions(os.path.join(project, OPENCODE), LOCAL, project=False)
    if manual and said.startswith("it uses"):
        results.append((UNCHECKED, "imports", "opencode.json: " + said))
    elif manual or text is not None:
        results.append((FINDING, "imports", "opencode.json does not list " + LOCAL if not manual else said))
    else:
        results.append((OK, "imports", "opencode.json lists " + LOCAL))
    return results


def check_local(project, settings):
    results = []
    path = os.path.join(project, LOCAL)
    if not os.path.isfile(path):
        results.append((FINDING, "local", LOCAL + " is missing; setup writes it"))
    elif settings is None:
        results.append((UNCHECKED, "local", "{} is not a JSON object, so the text {} should hold is not known".format(
            SETTINGS, LOCAL)))
    elif read(path) != local_text(settings):
        results.append((FINDING, "local", LOCAL + " is out of date; setup writes it again"))
    else:
        results.append((OK, "local", LOCAL + " is up to date"))
    if not os.path.isdir(os.path.join(project, ".git")):
        results.append((UNCHECKED, "local", "the project is not a git repository, so whether git ignores {} is "
                        "not known".format(LOCAL)))
    elif subprocess.call(("git", "-C", project, "check-ignore", "-q", LOCAL)) != 0:
        results.append((FINDING, "local", "git does not ignore {}, or it is committed: it must stay out of the "
                        "repository (setup adds /{} to .gitignore)".format(LOCAL, LOCAL)))
    return results


def check_global(home):
    if not home:
        return [(UNCHECKED, "global", "--no-global")]
    results = []
    changes = home_changes()
    rules = changes[0]
    if rules.text is not None:
        results.append((FINDING, "global", "{} {}; run setup again".format(shown(rules.path), "is missing"
                        if rules.said == "written" else "differs from the rules of this harness (a project set up "
                        "with another version may have written it)")))
    else:
        results.append((OK, "global", "{} is up to date".format(shown(rules.path))))
    wired = changes[1:]
    if not wired:
        results.append((UNCHECKED, "global", "no agent's folder was found ({}, {}, {})".format(
            shown(claude_home()), shown(os.path.join(config_home(), "opencode")), shown(codex_home()))))
    for change in wired:
        if change.manual and change.said.startswith("it uses"):
            results.append((UNCHECKED, "global", "{}: {}".format(shown(change.path), change.said)))
        elif change.manual or change.text is not None:
            results.append((FINDING, "global", "{}: {}".format(shown(change.path), change.said if change.manual
                            else "not wired to the rules, or out of date; run setup again")))
        else:
            results.append((OK, "global", "{} is wired to the rules".format(shown(change.path))))
        if change.name == "codex" and os.path.isfile(os.path.join(codex_home(), OVERRIDE)):
            results.append((FINDING, "global", "{} is there, and Codex reads it instead of {}".format(
                shown(os.path.join(codex_home(), OVERRIDE)), shown(change.path))))
    return results


def harness_files(folder):
    found = set()
    for root, folders, names in os.walk(folder):
        folders[:] = [name for name in folders if name != "__pycache__"]
        found.update(os.path.relpath(os.path.join(root, name), folder) for name in names if not name.endswith(".pyc"))
    return found


def check_harness(project, installed):
    copy = os.path.join(project, PLACE)
    if not os.path.isdir(copy):
        return [(FINDING, "harness", "{} is missing; run setup".format(PLACE))]
    if installed is None or os.path.realpath(installed) == os.path.realpath(copy):
        return [(UNCHECKED, "harness", "this is the project's own copy; call the installed setup_project.py with "
                 "--audit --project <folder> to compare it")]
    ours, theirs = harness_files(copy), harness_files(installed)
    differ = sorted((ours ^ theirs) | set(name for name in ours & theirs if not same_bytes(
        os.path.join(copy, name), os.path.join(installed, name))))
    if differ:
        return [(FINDING, "harness", "{} file{} differ{} from the installed skills in {} ({}); run setup again".format(
            len(differ), "" if len(differ) == 1 else "s", "s" if len(differ) == 1 else "", shown(installed), ", ".join(differ[:3]) + (", ..." if len(differ) > 3 else "")))]
    return [(OK, "harness", "the same as the installed skills in {}".format(shown(installed)))]


def same_bytes(first, second):
    with open(first, "rb") as one, open(second, "rb") as other:
        return one.read() == other.read()


def path_of(project, token):
    """The path a backticked span names, or None when it does not look like a path."""
    token = re.sub(r":\d+(:\d+)?$", "", token)
    if "/" not in token or NOT_A_PATH.search(token) or token.startswith("-"):
        return None
    if token.startswith("~"):
        return os.path.expanduser(token)
    if os.path.isabs(token):
        return token
    first = token.split("/")[0]
    if token.endswith("/") or token.startswith(".") or re.search(r"\.\w+$", token) or os.path.exists(
            os.path.join(project, first)):
        return os.path.join(project, token)
    return None  # owner/repo and the like


def check_paths(project):
    files = instruction_files(project)
    if not files:
        return [(UNCHECKED, "paths", "neither AGENTS.md nor CLAUDE.md is there")]
    dead, seen = [], 0
    for name, path in files:
        lines = read(path).splitlines()
        try:
            found = markers(read(path), name)
        except Refusal:
            found = None
        for number, line in enumerate(lines):
            if found and found[0] <= number <= found[1]:
                continue
            tokens = SPAN.findall(line)
            if line.startswith("@") and line[1:].strip():
                tokens.append(line[1:].strip() if "/" in line else "./" + line[1:].strip())
            for token in tokens:
                target = path_of(project, token)
                if target is None:
                    continue
                seen += 1
                if not os.path.lexists(target):
                    dead.append("{}:{} {}".format(name, number + 1, token))
    if dead:
        return [(FINDING, "paths", "these paths do not exist: " + "; ".join(dead))]
    return [(OK, "paths", "{} paths checked, all there".format(seen))]


def own_lines(text):
    """The lines that hold rules: no title, heading, import or comment."""
    return [line for line in COMMENTS.sub("", text).splitlines()
            if line.strip() and not line.startswith("#") and not line.startswith("@")]


def check_fossil(project):
    if not os.path.isdir(os.path.join(project, ".git")):
        return [(UNCHECKED, "fossil", "the project is not a git repository")]
    results = []
    for name, path in instruction_files(project):
        if not own_lines(read(path)):
            continue
        log = subprocess.run(("git", "-C", project, "log", "--follow", "--format=%ct", "--", name),
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        dates = log.stdout.split()
        changed = subprocess.run(("git", "-C", project, "status", "--porcelain", "--", name),
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True).stdout.strip()
        if log.returncode != 0 or not dates:
            results.append((UNCHECKED, "fossil", "{} is not committed".format(name)))
            continue
        days = int((time.time() - int(dates[0])) // 86400)
        if len(dates) == 1 and days > FOSSIL_DAYS and not changed:
            results.append((FINDING, "fossil", "{} was committed once, {} days ago, and never changed since: check "
                            "that its rules still hold".format(name, days)))
        else:
            results.append((OK, "fossil", "{}: {} commit{}, the last {} days ago".format(
                name, len(dates), "" if len(dates) == 1 else "s", days)))
    return results or [(UNCHECKED, "fossil", "no instruction file holds rules of its own")]


def check_vault(project):
    try:
        settings = vault.settings(project)
        folder = vault.vault_of(project)
    except Exception as error:  # vault.Refusal: the settings are not a JSON object
        return [(UNCHECKED, "vault", str(error))]
    hidden = settings.get("hidden") if isinstance(settings.get("hidden"), dict) else {}
    results = []
    if not folder and not hidden:
        results.append((UNCHECKED, "vault", "no vault and no hidden paper are recorded in " + SETTINGS))
    else:
        problems = []
        if folder:
            problems += vault.rule_problems(project, vault.deny_rules(vault.claude_pattern(folder)),
                                            vault.opencode_rules(vault.home_relative(folder)),
                                            "Put them back with vault.py init in the project folder.")
        for name in sorted(hidden):
            experiment = os.path.join(project, "experiments", name)
            if os.path.isdir(experiment):
                problems += [problem for problem in vault.permission_problems(experiment)[0]
                             if problem not in problems]
        results += [(FINDING, "vault", problem) for problem in problems] or [
            (OK, "vault", "the deny rules of the vault and the hidden papers are in place")]
    skips = vault.skip_warnings([project])
    results += [(FINDING, "prompts", warning) for warning in skips] or [
        (OK, "prompts", "no setting lets the agents skip their permission prompts")]
    return results


CLOSED = ("finished", "abandoned")


def lean_projects(folder):
    """The Lean projects under an experiment folder: each folder with a lean-toolchain, not looking inside one."""
    found = []
    for root, folders, names in os.walk(folder):
        if "lean-toolchain" in names:
            found.append(root)
            folders[:] = []
        else:
            folders[:] = sorted(name for name in folders if not name.startswith("."))
    return found


def check_lean(project):
    """Whether this machine can run the lean validators that the experiments' plans declare (PLAN.md only:
    the audit never reads the vault). No line when no plan declares one."""
    root = os.path.join(project, "experiments")
    results, closed = [], []
    for name in sorted(os.listdir(root)) if os.path.isdir(root) else []:
        folder = os.path.join(root, name)
        plan = os.path.join(folder, "PLAN.md")
        if not os.path.isfile(plan) or not any(entry[1] == "lean" for entry in vault.declared(read(plan))[0]):
            continue
        readme = os.path.join(folder, "README.md")
        status = re.search(r"(?m)^\*\*Status:\*\* `(\w+)`", read(readme)) if os.path.isfile(readme) else None
        if status and status.group(1) in CLOSED:
            closed.append(name)
            continue
        projects = lean_projects(folder)
        if not projects:
            results.append((FINDING, "lean", "{}: Validators declares a lean validator, and the experiment holds no "
                                             "Lean project (no lean-toolchain)".format(name)))
        for path in projects:
            where = os.path.relpath(path, project)
            problems = lean.prerequisite_problems(path)
            if problems:
                results.append((FINDING, "lean", "this machine cannot run the lean validators of {}: {}".format(
                    where, "; ".join(problems))))
            else:
                results.append((OK, "lean", "{}: lake, Lean {} and {} are here".format(
                    where, lean.version_text(lean.toolchain(path)[0]), lean.sandbox())))
    if closed and not results:
        results.append((UNCHECKED, "lean", "the lean validators are in finished or abandoned experiments only ({})"
                        .format(", ".join(closed))))
    return results


def audit(project, installed=None, home=True):
    """Print one line per check of the project's instructions and return how many findings there are."""
    global PROJECT
    PROJECT = project
    try:
        settings = recorded_settings()
    except Refusal:
        settings = None
    results = (check_length(project) + check_block(project) + check_imports(project) + check_local(project, settings)
               + check_global(home) + check_harness(project, installed) + check_paths(project)
               + check_fossil(project) + check_vault(project) + check_lean(project))
    for state, name, message in results:
        print("audit: {}: {}: {}".format(name, state, message))
    findings = sum(1 for state, _, _ in results if state == FINDING)
    unchecked = sum(1 for state, _, _ in results if state == UNCHECKED)
    print("audit: {} finding{}, {} not checked".format(findings, "" if findings == 1 else "s", unchecked))
    return findings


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


def setup_project(language=None, roadmap=None, home=True, installed=None):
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
    for change in files + homes:
        if change.text is not None:
            folder = os.path.dirname(change.path)
            if not os.path.isdir(folder):
                os.makedirs(folder)
            write(change.path, change.text)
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
    for change in files:
        print("{}: {}".format(os.path.relpath(change.path, PROJECT), change.said))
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
    for change in homes:
        print("{}: {}".format(shown(change.path), change.said))
    for folder in old_report_skills():
        print("warning: {} holds the old report skill, now experiment-report; delete that folder "
              "(this script deletes nothing)".format(folder))
    audit(PROJECT, installed, home)  # findings are for the user to decide; they never fail the setup
    return 0


def audit_main(project, installed, home):
    """Audit a project set up by research-skills: exit 1 on findings, 0 without."""
    if project is None:
        if os.path.relpath(HERE, PROJECT) != PLACE:
            raise Refusal("Call this with --project <folder>, or call the copy in .agents/skills/harness/ of the "
                          "project.")
        project = PROJECT
    project = os.path.realpath(project)
    if not os.path.isfile(os.path.join(project, SETTINGS)):
        raise Refusal("{} holds no {}, so research-skills is not set up there: run the setup first.".format(
            project, SETTINGS))
    if installed is None and os.path.realpath(os.path.join(project, PLACE)) != HERE:
        installed = HERE
    return 1 if audit(project, installed, home) else 0


def main():
    parser = argparse.ArgumentParser(description="Put the conventions of research-skills in place in a project.")
    parser.add_argument("--project", help="the project folder, when this script is not inside it")
    parser.add_argument("--language", choices=LANGUAGES, help="the language of the project's reports")
    parser.add_argument("--roadmap", choices=ROADMAPS, help="where the research roadmap is kept (first setup only)")
    parser.add_argument("--no-global", action="store_true", help="write nothing in the home folder")
    parser.add_argument("--audit", action="store_true",
                        help="check the project's instructions and write nothing; exit 1 on findings")
    parser.add_argument("--installed", help=argparse.SUPPRESS)  # the installed harness, to compare the copy with
    options = parser.parse_args()
    try:
        if options.audit:
            return audit_main(options.project, options.installed, not options.no_global)
        if options.project and os.path.realpath(options.project) != PROJECT:
            script = install(options.project)
            sys.stdout.flush()
            command = [sys.executable, script] + (["--language", options.language] if options.language else [])
            command += ["--roadmap", options.roadmap] if options.roadmap else []
            command += ["--no-global"] if options.no_global else []
            command += ["--installed", HERE]
            return subprocess.call(command)
        return setup_project(options.language, options.roadmap, not options.no_global, options.installed)
    except (Refusal, OSError) as refusal:
        print("setup_project: {}".format(refusal), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
