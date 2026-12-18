#!/usr/bin/env python3
"""The vault: the external validators of the experiments, kept away from the agents that run them.

A validator checks an experiment from outside, with something its executor
never sees: a script over the run outputs, held-out data with a scorer, hidden
tests against the code, or a checklist for a person. The vault is a private git
repository of the project, outside the project folder (by default
~/research-vaults/<project>/). Its path is "vault" in .agents/research.json,
and the project's .claude/settings.json and opencode.json deny the agents'
file tools on it, so that this script is the door to it.

    python3 .agents/skills/harness/vault.py init [--path <folder>]       (in the project folder)

From inside an experiment folder:

    vault.py add V1 --from <folder> [--replace]   move a validator into the vault; prints its PLAN.md line
    vault.py hash                                  the validators in the vault, with their sha256
    vault.py guard                                 may this session execute the plan?
    vault.py run [V1 ...]                          run the validators; prints passed or failed only
    vault.py checklist V3                          print a checklist validator, to go through with the user
    vault.py record V3 --passed|--failed [--note <text>]
    vault.py decide V1 result|reopen-new|reopen-same
    vault.py reveal                                at the phase reporting: write VALIDATION.md

A validator folder holds VALIDATOR.md, with a **Kind:** line (script,
held-out, tests or checklist), what it checks and when it passes, and either
run.py, called as `python3 run.py <experiment folder>` (exit code 0 means it
passed), or CHECKLIST.md for the kind checklist. add copies the folder into
<vault>/<experiment>/<V>/, deletes the source, commits, and records the
session that added it (CLAUDE_CODE_SESSION_ID, or RESEARCH_SESSION_ID when set).
guard exits 2 in a session that added validators to this experiment and 3 when
the session has no id (ask the user); otherwise it records the session as an
executor and exits 0. run refuses those sessions, refuses a validator whose
sha256 is not the one PLAN.md declares, runs each one on a copy, and keeps the
whole output in the vault. reveal refuses before the phase reporting, and
while a validator has no result or a failure has no decision `result`; in a
reproduction it also lifts the hiding of the paper (reproduction.py unhide).
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True  # no __pycache__ in the project's committed harness
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import worktrees  # noqa: E402
from worktrees import Refusal  # noqa: E402

KINDS = ["script", "held-out", "tests", "checklist"]
DECISIONS = {
    "result": "the failure is a result, reported as it is",
    "reopen-new": "back to executing, with new validators (a plan amendment)",
    "reopen-same": "back to executing, the same validators run again",
}
SESSION_VARIABLES = ["RESEARCH_SESSION_ID", "CLAUDE_CODE_SESSION_ID"]
NAME = re.compile(r"^V[1-9][0-9]*$")
KIND = re.compile(r"^\*\*Kind:\*\* *(\S+)\s*$", flags=re.MULTILINE)
COMMENT = re.compile(r"<!--.*?-->", flags=re.DOTALL)
SECTION = re.compile(r"(?ms)^## Validators\s*\n(.*?)(?=^## |\Z)")
ENTRY = re.compile(r"^- (V[1-9][0-9]*) \(([a-z-]+)\) sha256:([0-9a-f]{64}): +(\S.*?)\s*$")
NONE = re.compile(r"^None: +\S")
FIELD = r"^\*\*{}:\*\* *(.*?)\s*$"
REVEALED = ["reporting", "closed"]
SKIP = {"__pycache__", ".git"}


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def write(path, text):
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def field(name, text):
    found = re.search(FIELD.format(re.escape(name)), text, flags=re.MULTILINE)
    return found.group(1) if found else None


def settings_path(project):
    return os.path.join(project, ".agents", "research.json")


def settings(project):
    path = settings_path(project)
    if not os.path.isfile(path):
        return {}
    try:
        found = json.loads(read(path))
    except ValueError:
        raise Refusal("{} is not valid JSON.".format(path))
    if not isinstance(found, dict):
        raise Refusal("{} is not a JSON object.".format(path))
    return found


def vault_of(project):
    """The vault folder of a project, or None when the project has none."""
    configured = settings(project).get("vault")
    return os.path.realpath(os.path.expanduser(configured)) if configured else None


def bundle_hash(folder):
    """One sha256 over the relative paths and contents of every file of a folder."""
    digest = hashlib.sha256()
    for root, folders, files in os.walk(folder):
        folders[:] = sorted(name for name in folders if name not in SKIP)
        for name in sorted(files):
            path = os.path.join(root, name)
            relative = os.path.relpath(path, folder).replace(os.sep, "/")
            with open(path, "rb") as handle:
                content = hashlib.sha256(handle.read()).hexdigest()
            digest.update("{}\0{}\n".format(relative, content).encode("utf-8"))
    return digest.hexdigest()


def session_id():
    for variable in SESSION_VARIABLES:
        if os.environ.get(variable):
            return os.environ[variable]
    return None


def git(folder, *arguments):
    done, output = worktrees.git(folder, "-c", "commit.gpgsign=false", *arguments)
    if not done:
        raise Refusal("git failed in the vault:\n" + output)
    return output


def commit(vault, message):
    git(vault, "add", "-A")
    if worktrees.git(vault, "diff", "--cached", "--quiet")[0]:
        return
    git(vault, "commit", "-q", "-m", message)


# Setting up the vault of a project.

def deny_rules(pattern):
    return ["Read({}/**)".format(pattern), "Edit({}/**)".format(pattern)]


def claude_pattern(path):
    """The path as a Claude Code rule writes it: ~/... under the home folder, //... elsewhere."""
    home = os.path.realpath(os.path.expanduser("~"))
    if path == home or path.startswith(home + os.sep):
        return "~/" + os.path.relpath(path, home).replace(os.sep, "/")
    return "/" + path


def home_relative(path):
    home = os.path.realpath(os.path.expanduser("~"))
    if path.startswith(home + os.sep):
        return "~/" + os.path.relpath(path, home).replace(os.sep, "/")
    return path


def merged_json(path, change):
    found = {}
    if os.path.isfile(path):
        try:
            found = json.loads(read(path))
        except ValueError:
            raise Refusal("{} is not valid JSON; fix it, then run init again.".format(path))
    change(found)
    folder = os.path.dirname(path)
    if folder and not os.path.isdir(folder):
        os.makedirs(folder)
    write(path, json.dumps(found, indent=2) + "\n")


def init(path=None):
    project = worktrees.project_folder()
    if os.path.realpath(os.getcwd()) != project:
        raise Refusal("Run init in the project folder, {}.".format(project))
    current = vault_of(project)
    wanted = os.path.realpath(os.path.expanduser(path or os.path.join("~", "research-vaults", os.path.basename(project))))
    if current and current != wanted:
        raise Refusal("The project's vault is {} already. Move it by hand and change \"vault\" in "
                      ".agents/research.json if it must move.".format(current))
    if wanted == project or wanted.startswith(project + os.sep):
        raise Refusal("The vault must be outside the project folder, or every checkout would hold it.")
    if not os.path.isdir(os.path.join(wanted, ".git")):
        if not os.path.isdir(wanted):
            os.makedirs(wanted)
        git(wanted, "init", "-q")
        write(os.path.join(wanted, "README.md"), "# Vault of {}\n\nExternal validators of the experiments. "
              "Reached through .agents/skills/harness/vault.py of the project only.\n".format(os.path.basename(project)))
        commit(wanted, "Start the vault")
    stored = home_relative(wanted)
    merged_json(settings_path(project), lambda found: found.update({"vault": stored}))
    pattern = claude_pattern(wanted)

    def claude(found):
        deny = found.setdefault("permissions", {}).setdefault("deny", [])
        deny.extend(rule for rule in deny_rules(pattern) if rule not in deny)

    def opencode(found):
        found.setdefault("$schema", "https://opencode.ai/config.json")
        rules = found.setdefault("permissions", [])
        for action in ("external_directory", "read", "edit"):
            for resource in (stored, stored + "/*"):
                rule = {"action": action, "resource": resource, "effect": "deny"}
                if rule not in rules:
                    rules.append(rule)

    merged_json(os.path.join(project, ".claude", "settings.json"), claude)
    merged_json(os.path.join(project, "opencode.json"), opencode)
    return wanted


# An experiment and its validators.

def locate():
    folder = os.path.realpath(os.getcwd())
    if os.path.basename(os.path.dirname(folder)) != "experiments" or not os.path.isfile("PLAN.md"):
        raise Refusal("Call this from inside an experiment folder, experiments/<name>/.")
    project = os.path.dirname(os.path.dirname(folder))
    vault = vault_of(project)
    if not vault:
        raise Refusal("The project has no vault. Run vault.py init in the project folder first.")
    if not os.path.isdir(vault):
        raise Refusal("The vault, {}, is not on this machine.".format(vault))
    return folder, vault, os.path.join(vault, os.path.basename(folder))


def declared(plan):
    """The validators PLAN.md declares, as (name, kind, sha256, what), and the problems of its section."""
    found = SECTION.search(plan)
    if not found:
        return [], ["PLAN.md has no Validators section."]
    lines = [line for line in COMMENT.sub("", found.group(1)).splitlines() if line.strip()]
    if not lines:
        return [], ["PLAN.md: the Validators section is empty. Declare the validators, or write "
                    "'None: <why the experiment has none>'."]
    if len(lines) == 1 and NONE.match(lines[0].strip()):
        return [], []
    entries, problems = [], []
    for line in lines:
        entry = ENTRY.match(line)
        if not entry:
            problems.append("PLAN.md: Validators: '{}' is not '- V<n> (<kind>) sha256:<hex>: <what it checks>', "
                            "nor 'None: <why>'.".format(line.strip()))
            continue
        name, kind = entry.group(1), entry.group(2)
        if kind not in KINDS:
            problems.append("PLAN.md: Validators: {} has the kind {}; the kinds are {}.".format(name, kind, ", ".join(KINDS)))
        if name != "V{}".format(len(entries) + 1):
            problems.append("PLAN.md: Validators: {} should be V{}; number them in order.".format(name, len(entries) + 1))
        entries.append(entry.groups())
    return entries, problems


def bundles(folder):
    """The validators of an experiment in the vault: {name: (kind, sha256)}."""
    found = {}
    if not os.path.isdir(folder):
        return found
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        if NAME.match(name) and os.path.isdir(path):
            description = os.path.join(path, "VALIDATOR.md")
            kind = KIND.search(read(description)) if os.path.isfile(description) else None
            found[name] = (kind.group(1) if kind else "", bundle_hash(path))
    return found


def sessions(folder):
    path = os.path.join(folder, "sessions.json")
    found = json.loads(read(path)) if os.path.isfile(path) else {}
    return {"planners": found.get("planners", []), "executors": found.get("executors", [])}


def add_session(folder, role, session):
    found = sessions(folder)
    if session and session not in found[role]:
        found[role].append(session)
        write(os.path.join(folder, "sessions.json"), json.dumps(found, indent=2) + "\n")


def bundle_problems(source):
    if not os.path.isfile(os.path.join(source, "VALIDATOR.md")):
        return ["The folder has no VALIDATOR.md."]
    kind = KIND.search(read(os.path.join(source, "VALIDATOR.md")))
    if not kind or kind.group(1) not in KINDS:
        return ["VALIDATOR.md needs a line **Kind:** with one of {}.".format(", ".join(KINDS))]
    if kind.group(1) == "checklist":
        checklist = os.path.join(source, "CHECKLIST.md")
        if not os.path.isfile(checklist) or not re.search(r"(?m)^- \[ \] +\S", read(checklist)):
            return ["A checklist validator needs CHECKLIST.md with '- [ ] ' items."]
    elif not os.path.isfile(os.path.join(source, "run.py")):
        return ["A {} validator needs run.py, called as python3 run.py <experiment folder>.".format(kind.group(1))]
    return []


def add(name, source, replace=False):
    if not NAME.match(name):
        raise Refusal("Name a validator V1, V2, ...")
    experiment, vault, folder = locate()
    source = os.path.realpath(source)
    if source.startswith(experiment + os.sep) or source == experiment:
        raise Refusal("Write the validator outside the experiment folder, so that it is never committed there.")
    problems = bundle_problems(source) if os.path.isdir(source) else ["There is no folder {}.".format(source)]
    if problems:
        raise Refusal(" ".join(problems))
    target = os.path.join(folder, name)
    if os.path.exists(target):
        if not replace:
            raise Refusal("{} is in the vault already. Replacing it is a plan amendment: use --replace.".format(name))
        shutil.rmtree(target)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    shutil.copytree(source, target, ignore=shutil.ignore_patterns(*SKIP))
    shutil.rmtree(source)
    add_session(folder, "planners", session_id())
    commit(vault, "{} {}".format("Replace" if replace else "Add", os.path.join(os.path.basename(experiment), name)))
    kind = KIND.search(read(os.path.join(target, "VALIDATOR.md"))).group(1)
    return "- {} ({}) sha256:{}: <what it checks>".format(name, kind, bundle_hash(target))


def guard():
    if os.path.isfile("PLAN.md") and not declared(read("PLAN.md"))[0]:
        return 0, "The plan declares no validators."
    experiment, vault, folder = locate()
    found = sessions(folder)
    session = session_id()
    if session is None:
        return 3, "This agent gives no session id. Ask the user whether this is a new session, not the one that planned."
    if session in found["planners"]:
        return 2, "This session added validators to {}. Execute the plan in a new session.".format(os.path.basename(experiment))
    if bundles(folder):
        add_session(folder, "executors", session)
        commit(vault, "Executor of {}".format(os.path.basename(experiment)))
    return 0, "This session may execute the plan."


def checked_names(experiment, folder, names):
    entries, problems = declared(read(os.path.join(experiment, "PLAN.md")))
    if problems:
        raise Refusal(" ".join(problems))
    stored = bundles(folder)
    wanted = names or [entry[0] for entry in entries]
    known = dict((entry[0], entry) for entry in entries)
    for name in wanted:
        if name not in known:
            raise Refusal("PLAN.md declares no validator {}.".format(name))
        if name not in stored:
            raise Refusal("{} is not in the vault.".format(name))
        if stored[name][1] != known[name][2]:
            raise Refusal("{} in the vault is not the one PLAN.md declares (sha256). A changed validator is a plan "
                          "amendment, approved by the user.".format(name))
    return wanted, known


def refuse_insiders(folder):
    found = sessions(folder)
    session = session_id()
    if session and (session in found["planners"] or session in found["executors"]):
        raise Refusal("This session planned or executed the experiment. Run the validators in a new session.")


def result_text(name, kind, digest, status, body, code=None):
    lines = ["# Result: {}".format(name), "", "**Kind:** {}".format(kind),
             "**Date:** {}".format(datetime.datetime.now().replace(microsecond=0).isoformat()),
             "**Bundle:** sha256:{}".format(digest), "**Status:** {}".format(status)]
    if code is not None:
        lines.append("**Exit code:** {}".format(code))
    lines += ["**Decision:** none", "", "## Output", "", "```", body.rstrip("\n"), "```", ""]
    return "\n".join(lines)


def save_result(vault, folder, name, text):
    results = os.path.join(folder, "results")
    if not os.path.isdir(results):
        os.makedirs(results)
    write(os.path.join(results, name + ".md"), text)
    commit(vault, "Result of {}/{}".format(os.path.basename(folder), name))


def run(names):
    experiment, vault, folder = locate()
    refuse_insiders(folder)
    wanted, known = checked_names(experiment, folder, names)
    lines = []
    for name in wanted:
        kind, digest = known[name][1], known[name][2]
        if kind == "checklist":
            lines.append("{}: checklist. Go through it with the user (vault.py checklist {}) and record the answer "
                         "(vault.py record {} --passed|--failed).".format(name, name, name))
            continue
        scratch = tempfile.mkdtemp(prefix="validator-")
        try:
            copy = os.path.join(scratch, name)
            shutil.copytree(os.path.join(folder, name), copy)
            result = subprocess.run([sys.executable, "-B", "run.py", experiment], cwd=copy, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, universal_newlines=True)
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        status = "passed" if result.returncode == 0 else "failed"
        save_result(vault, folder, name, result_text(name, kind, digest, status, result.stdout, result.returncode))
        lines.append("{}: {}".format(name, status))
    return lines


def checklist(name):
    experiment, vault, folder = locate()
    refuse_insiders(folder)
    wanted, known = checked_names(experiment, folder, [name])
    if known[name][1] != "checklist":
        raise Refusal("{} is not a checklist; run it with vault.py run {}.".format(name, name))
    return read(os.path.join(folder, name, "CHECKLIST.md"))


def record(name, passed, note):
    experiment, vault, folder = locate()
    refuse_insiders(folder)
    wanted, known = checked_names(experiment, folder, [name])
    if known[name][1] != "checklist":
        raise Refusal("Only a checklist is recorded by hand; run {} with vault.py run.".format(name))
    status = "passed" if passed else "failed"
    save_result(vault, folder, name, result_text(name, "checklist", known[name][2], status, note or "(no note)"))
    return "{}: {}".format(name, status)


def decide(name, decision):
    experiment, vault, folder = locate()
    path = os.path.join(folder, "results", name + ".md")
    if not os.path.isfile(path):
        raise Refusal("{} has no result yet.".format(name))
    text = read(path)
    if field("Status", text) != "failed":
        raise Refusal("{} passed; only a failure takes a decision.".format(name))
    line = "**Decision:** {}, {}".format(decision, datetime.date.today().isoformat())
    save_result(vault, folder, name, re.sub(r"(?m)^\*\*Decision:\*\*.*$", lambda found: line, text, count=1))
    return "{}: {} ({})".format(name, decision, DECISIONS[decision])


def reveal():
    experiment, vault, folder = locate()
    state = read(os.path.join(experiment, "STATE.md")) if os.path.isfile(os.path.join(experiment, "STATE.md")) else ""
    phase = re.search(r"(?m)^\*\*Phase:\*\* *`(\w+)`", state)
    if not phase or phase.group(1) not in REVEALED:
        raise Refusal("The results are revealed at the phase reporting, not before.")
    wanted, known = checked_names(experiment, folder, [])
    parts = ["# Validation", "",
             "The external validators of this experiment, written before it ran and kept from its executor. "
             "Written by vault.py reveal.", ""]
    problems = []
    for name in wanted:
        path = os.path.join(folder, "results", name + ".md")
        if not os.path.isfile(path):
            problems.append("{} has no result.".format(name))
            continue
        result = read(path)
        status, decision = field("Status", result), field("Decision", result) or "none"
        if status == "failed" and not decision.startswith("result"):
            problems.append("{} failed and its decision is '{}', not result.".format(name, decision))
        description = read(os.path.join(folder, name, "VALIDATOR.md")).strip()
        output = result[result.index("## Output"):] if "## Output" in result else ""
        parts += ["## {} ({}): {}".format(name, known[name][1], status), "",
                  "**Bundle:** sha256:{}".format(known[name][2]), "**Decision:** {}".format(decision), "",
                  "### What it checks", "", re.sub(r"(?m)^#", "###", description), "",
                  output.replace("## Output", "### Output", 1).strip(), ""]
    if problems:
        raise Refusal(" ".join(problems))
    write(os.path.join(experiment, "VALIDATION.md"), "\n".join(parts).rstrip("\n") + "\n")
    import reproduction  # a reproduction's paper, kept from the executor, is shown again with the results
    reproduction.unhide(experiment, worktrees.project_folder(experiment))
    return os.path.join(experiment, "VALIDATION.md")


def main():
    parser = argparse.ArgumentParser(description="The vault of the external validators.")
    commands = parser.add_subparsers(dest="command")
    starting = commands.add_parser("init")
    starting.add_argument("--path")
    adding = commands.add_parser("add")
    adding.add_argument("name")
    adding.add_argument("--from", dest="source", required=True)
    adding.add_argument("--replace", action="store_true")
    commands.add_parser("hash")
    commands.add_parser("guard")
    running = commands.add_parser("run")
    running.add_argument("names", nargs="*")
    showing = commands.add_parser("checklist")
    showing.add_argument("name")
    recording = commands.add_parser("record")
    recording.add_argument("name")
    outcome = recording.add_mutually_exclusive_group(required=True)
    outcome.add_argument("--passed", action="store_true")
    outcome.add_argument("--failed", action="store_true")
    recording.add_argument("--note")
    deciding = commands.add_parser("decide")
    deciding.add_argument("name")
    deciding.add_argument("decision", choices=sorted(DECISIONS))
    commands.add_parser("reveal")
    options = parser.parse_args()
    if not options.command:
        parser.error("choose a command")
    try:
        if options.command == "init":
            print(init(options.path))
        elif options.command == "add":
            print(add(options.name, options.source, options.replace))
        elif options.command == "hash":
            for name, (kind, digest) in sorted(bundles(locate()[2]).items()):
                print("{} ({}) sha256:{}".format(name, kind, digest))
        elif options.command == "guard":
            code, message = guard()
            print(message, file=sys.stderr)
            return code
        elif options.command == "run":
            print("\n".join(run(options.names)))
        elif options.command == "checklist":
            print(checklist(options.name))
        elif options.command == "record":
            print(record(options.name, options.passed, options.note))
        elif options.command == "decide":
            print(decide(options.name, options.decision))
        else:
            print(reveal())
        return 0
    except Refusal as refusal:
        print("vault: {}".format(refusal), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
