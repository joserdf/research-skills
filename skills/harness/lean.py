#!/usr/bin/env python3
"""Lean validators: theorems an experiment must prove, checked by lake comparator.

A lean validator holds the statements an experiment must prove, as a Lean
challenge module whose proofs are `sorry`, and passes when `lake comparator`
(in Lean core since 4.35.0) accepts the experiment's solution module: each
named theorem states exactly what the challenge states, the kernel accepts
its proof, and the proof uses only the permitted axioms. Comparator trusts the
challenge, the Lake configuration and the toolchain, so the validator keeps
its own copies of them, sealed in the vault; editing them in the experiment
changes nothing. The executor sees the statements (it has to prove them) but
not the check.

    python3 .agents/skills/harness/lean.py check [<lean project>]
    python3 .agents/skills/harness/lean.py bundle <folder> --project <lean project> --theorem <name> [--theorem ...]
            [--challenge Challenge] [--solution Solution] [--axiom <name> ...]

check tells whether this machine can run the check: lake on the PATH, the
project's lean-toolchain a release of Lean 4.35.0 or later, and the sandbox
comparator needs (bubblewrap on Linux, named by COMPARATOR_BWRAP or bwrap;
sandbox-exec on macOS). It exits 0 when it can and 2 when it cannot.
vault.py run refuses a lean validator on such a machine, and records nothing.

bundle writes a validator folder outside the experiment from its Lean project
(a folder of the experiment, with lakefile.toml or lakefile.lean,
lake-manifest.json, lean-toolchain and the challenge module): run.py from
lean-template/, comparator.json, lean.json (the project's path in the
experiment), sealed/ (the trusted files) and a VALIDATOR.md to complete.
The permitted axioms are propext, Classical.choice and Quot.sound, and each
--axiom adds one; sorryAx and native evaluation are never permitted.
Then `vault.py add V<n> --from <folder>` seals it, once VALIDATOR.md holds
the fidelity sign-off: `## Statement in words` (what the challenge states, as
a fresh agent that never saw the plan read it), each extra axiom with its
reason under `## Extra axioms`, and below them
`**Signed off:** YYYY-MM-DD by user: <their words>`, the user's word that the
statement says what the plan claims.
"""

import argparse
import json
import os
import platform
import re
import shutil
import sys

sys.dont_write_bytecode = True  # no __pycache__ in the project's committed harness

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "lean-template", "run.py")
MINIMUM = (4, 35, 0)
STANDARD = ["propext", "Classical.choice", "Quot.sound"]
FORBIDDEN = re.compile(r"^sorryAx$|_native|ofReduceBool|trustCompiler")
LAKEFILES = ["lakefile.toml", "lakefile.lean"]
TRUSTED = ["lake-manifest.json", "lean-toolchain"]
RELEASE = re.compile(r"^\s*leanprover/lean4:v(\d+)\.(\d+)\.(\d+)(?:-rc\d+)?\s*$")
MODULE = re.compile(r"^[A-Za-z_][A-Za-z0-9_']*(\.[A-Za-z_][A-Za-z0-9_']*)*$")
REQUIRED = ["challenge_module", "solution_module", "theorem_names", "permitted_axioms"]
WORDS = "## Statement in words"
EXTRAS = "## Extra axioms"
SIGNED = re.compile(r"^\*\*Signed off:\*\* *\d{4}-\d{2}-\d{2} by user: *[^<\s]", flags=re.MULTILINE)


class Refusal(Exception):
    pass


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def write(path, text):
    folder = os.path.dirname(path)
    if folder and not os.path.isdir(folder):
        os.makedirs(folder)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def version_text(numbers):
    return ".".join(str(number) for number in numbers)


def toolchain(folder):
    """The Lean release of a project's lean-toolchain, as (major, minor, patch), or a problem."""
    path = os.path.join(folder, "lean-toolchain")
    if not os.path.isfile(path):
        return None, "{} has no lean-toolchain".format(folder)
    text = read(path).strip()
    found = RELEASE.match(text)
    if not found:
        return None, "lean-toolchain reads '{}', not a release such as leanprover/lean4:v{}".format(
            text, version_text(MINIMUM))
    return tuple(int(part) for part in found.groups()), None


def sandbox():
    """The sandbox executable comparator uses on this system, or None where it has none."""
    system = platform.system()
    if system == "Linux":
        return os.environ.get("COMPARATOR_BWRAP") or "bwrap"
    if system == "Darwin":
        return "sandbox-exec"
    return None


def prerequisite_problems(folder):
    """What this machine lacks to run lake comparator on the Lean project in folder."""
    problems = []
    if not shutil.which("lake"):
        problems.append("lake is not on the PATH (install elan, https://lean-lang.org/install/)")
    version, problem = toolchain(folder)
    if problem:
        problems.append(problem)
    elif version is not None and version < MINIMUM:
        problems.append("lean-toolchain asks for Lean {}, and lake comparator needs {} or later".format(
            version_text(version), version_text(MINIMUM)))
    tool = sandbox()
    if tool is None:
        problems.append("lake comparator has a sandbox only on Linux and macOS")
    elif not shutil.which(tool):
        problems.append("{} (the sandbox of lake comparator) is not on the PATH".format(tool))
    return problems


def check(folder):
    problems = prerequisite_problems(folder)
    if problems:
        raise Refusal("This machine cannot run lean validators: {}.".format("; ".join(problems)))
    return "lean: lake, Lean {} and {} are here; lean validators can run.".format(
        version_text(toolchain(folder)[0]), sandbox())


def module_path(module):
    return os.path.join(*module.split(".")) + ".lean"


def axiom_problems(axioms):
    return ["{} is never a permitted axiom".format(name) for name in axioms if FORBIDDEN.search(name)]


def config_problems(config):
    """The problems of a comparator.json, read as a dict."""
    if not isinstance(config, dict):
        return ["comparator.json must hold one JSON object"]
    problems = ["comparator.json lacks {}".format(key) for key in REQUIRED if key not in config]
    if problems:
        return problems
    for key in ("challenge_module", "solution_module"):
        if not isinstance(config[key], str) or not MODULE.match(config[key]):
            problems.append("comparator.json: {} must be a module name".format(key))
    names = config["theorem_names"]
    if not isinstance(names, list) or not names or not all(isinstance(name, str) and name for name in names):
        problems.append("comparator.json: theorem_names must list one theorem or more")
    axioms = config["permitted_axioms"]
    if not isinstance(axioms, list) or not all(isinstance(name, str) for name in axioms):
        problems.append("comparator.json: permitted_axioms must be a list of names")
    else:
        problems += axiom_problems(axioms)
    return problems


def bundle_problems(source):
    """The problems of a lean validator folder (vault.py add calls this for the kind lean)."""
    if not os.path.isfile(os.path.join(source, "run.py")):
        return ["A lean validator needs run.py; write the folder with lean.py bundle."]
    try:
        config = json.loads(read(os.path.join(source, "comparator.json")))
        place = json.loads(read(os.path.join(source, "lean.json")))
    except (OSError, ValueError) as error:
        return ["A lean validator needs comparator.json and lean.json ({}); write it with lean.py bundle.".format(
            error.__class__.__name__)]
    problems = config_problems(config)
    if not isinstance(place, dict) or not isinstance(place.get("project"), str) or not place["project"]:
        problems.append("lean.json must name the project's folder in the experiment")
    elif os.path.isabs(place["project"]) or ".." in place["project"].replace("\\", "/").split("/"):
        problems.append("lean.json: the project must be a folder inside the experiment")
    if isinstance(config, dict) and not config_problems(config):
        problems += fidelity_problems(read_or_empty(os.path.join(source, "VALIDATOR.md")),
                                      config["permitted_axioms"])
    sealed = os.path.join(source, "sealed")
    if not any(os.path.isfile(os.path.join(sealed, name)) for name in LAKEFILES):
        problems.append("sealed/ needs lakefile.toml or lakefile.lean")
    problems += ["sealed/ needs {}".format(name) for name in TRUSTED if not os.path.isfile(os.path.join(sealed, name))]
    if not problems:
        challenge = module_path(config["challenge_module"])
        if not os.path.isfile(os.path.join(sealed, challenge)):
            problems.append("sealed/ needs the challenge module {}".format(challenge))
    return problems


def read_or_empty(path):
    return read(path) if os.path.isfile(path) else ""


def section(text, heading):
    """The body of a Markdown section, without HTML comments, or None when the heading is missing."""
    lines = text.splitlines()
    if heading not in [line.strip() for line in lines]:
        return None
    start = [line.strip() for line in lines].index(heading) + 1
    body = []
    for line in lines[start:]:
        if line.startswith("#") or line.startswith("**Signed off:**"):
            break
        body.append(line)
    return re.sub(r"<!--.*?-->", "", "\n".join(body), flags=re.DOTALL).strip()


def fidelity_problems(text, axioms):
    """What a lean VALIDATOR.md lacks of the fidelity sign-off: the statement in words, the user's
    sign-off, and a reason for each axiom beyond the standard three, above the sign-off."""
    problems = []
    words = section(text, WORDS)
    if not words:
        problems.append("VALIDATOR.md needs '{}' with what the challenge states, written by a fresh agent "
                        "that never saw the plan".format(WORDS))
    signed = SIGNED.search(text)
    if not signed:
        problems.append("VALIDATOR.md needs '**Signed off:** YYYY-MM-DD by user: <their words>', the user's word "
                        "that the statement in words says what the plan claims")
    extras = [name for name in axioms if name not in STANDARD]
    if extras:
        above = text[:signed.start()] if signed else text
        listed = section(above, EXTRAS) or ""
        reasons = dict(re.findall(r"(?m)^- *`?([^`:\s]+)`?: *([^<\s].*)$", listed))
        missing = [name for name in extras if name not in reasons]
        if missing:
            problems.append("VALIDATOR.md must give, under '{}' above the sign-off, the reason for each axiom "
                            "beyond the standard three: {}".format(EXTRAS, ", ".join(missing)))
    return problems


def bundle(target, project, theorems, challenge="Challenge", solution="Solution", axioms=()):
    project = os.path.realpath(project)
    target = os.path.realpath(target)
    if os.path.exists(target):
        raise Refusal("{} exists; bundle writes a new folder.".format(target))
    experiment = experiment_of(project)
    if target == experiment or target.startswith(experiment + os.sep):
        raise Refusal("Write the validator outside the experiment folder, so that it is never committed there.")
    config = {"challenge_module": challenge, "solution_module": solution, "theorem_names": list(theorems),
              "permitted_axioms": STANDARD + [name for name in axioms if name not in STANDARD]}
    problems = config_problems(config)
    lakefiles = [name for name in LAKEFILES if os.path.isfile(os.path.join(project, name))]
    if not lakefiles:
        problems.append("{} has no lakefile.toml or lakefile.lean".format(project))
    problems += ["{} has no {}".format(project, name) for name in TRUSTED
                 if not os.path.isfile(os.path.join(project, name))]
    if not problems and not os.path.isfile(os.path.join(project, module_path(challenge))):
        problems.append("{} has no challenge module {}".format(project, module_path(challenge)))
    if problems:
        raise Refusal("Cannot write the validator: {}.".format("; ".join(problems)))
    sealed = os.path.join(target, "sealed")
    for name in lakefiles + TRUSTED + [module_path(challenge)]:
        destination = os.path.join(sealed, name)
        if not os.path.isdir(os.path.dirname(destination)):
            os.makedirs(os.path.dirname(destination))
        shutil.copyfile(os.path.join(project, name), destination)
    shutil.copyfile(TEMPLATE, os.path.join(target, "run.py"))
    write(os.path.join(target, "comparator.json"), json.dumps(config, indent=2) + "\n")
    write(os.path.join(target, "lean.json"), json.dumps({"project": os.path.relpath(project, experiment)}, indent=2) + "\n")
    write(os.path.join(target, "VALIDATOR.md"), validator_text(config, os.path.relpath(project, experiment)))
    return ("Wrote {}. Complete its VALIDATOR.md (the statement in words and the user's sign-off), then seal it "
            "with vault.py add V<n> --from {}.".format(target, target))


def experiment_of(path):
    """The experiment folder that holds path: the nearest folder above it with a PLAN.md."""
    folder = path
    while True:
        if os.path.isfile(os.path.join(folder, "PLAN.md")):
            return folder
        parent = os.path.dirname(folder)
        if parent == folder:
            raise Refusal("{} is not inside an experiment folder (no PLAN.md above it).".format(path))
        folder = parent


def validator_text(config, project):
    extras = [name for name in config["permitted_axioms"] if name not in STANDARD]
    return "\n".join([
        "# Lean validator", "",
        "**Kind:** lean", "",
        "Passes when `lake comparator` accepts the solution module `{}` of the Lean project `{}` against the "
        "sealed challenge `{}`: each theorem below states exactly what the challenge states, Lean's kernel "
        "accepts its proof, and it uses only the permitted axioms.".format(
            config["solution_module"], project, config["challenge_module"]), "",
        "**Theorems:** " + ", ".join(config["theorem_names"]),
        "**Permitted axioms:** " + ", ".join(config["permitted_axioms"]), "",
        "<!-- Say what each theorem stands for in the experiment's question. -->", "",
        WORDS, "",
        "<!-- What the challenge states, as written by a fresh agent that read only the challenge module, never "
        "the plan. -->", ""] + ([
        EXTRAS, "",
        "<!-- Why the user allows each axiom beyond propext, Classical.choice and Quot.sound. -->"] + [
        "- {}: <why the user allows it>".format(name) for name in extras] + [""] if extras else []) + [
        "**Signed off:** <YYYY-MM-DD> by user: <their words, after comparing the statement in words with the "
        "plan's claim>", ""])


def main():
    parser = argparse.ArgumentParser(description="Lean validators checked by lake comparator.")
    commands = parser.add_subparsers(dest="command")
    checking = commands.add_parser("check")
    checking.add_argument("project", nargs="?", default=".")
    bundling = commands.add_parser("bundle")
    bundling.add_argument("folder")
    bundling.add_argument("--project", required=True)
    bundling.add_argument("--theorem", action="append", required=True)
    bundling.add_argument("--challenge", default="Challenge")
    bundling.add_argument("--solution", default="Solution")
    bundling.add_argument("--axiom", action="append", default=[])
    options = parser.parse_args()
    if not options.command:
        parser.error("choose a command")
    try:
        if options.command == "check":
            print(check(os.path.realpath(options.project)))
        else:
            print(bundle(options.folder, options.project, options.theorem, options.challenge, options.solution,
                         options.axiom))
        return 0
    except Refusal as refusal:
        print("lean: {}".format(refusal), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
