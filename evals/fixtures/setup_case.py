#!/usr/bin/env python3
"""Build the project an eval case starts from, with the harness of the skills under test.

Run by a case's setup lines, in the run's workspace:

    setup_case.py project --skills {{skills}}
    setup_case.py experiment --plan FILE --phase executing --status active [--validator --run {{run}}]
                             [--reproduce PAPER --fixtures DIR]

`project` runs setup_project.py and commits. `experiment` makes the experiment
`poses` in its worktree with new_experiment.py, fills PLAN.md, sets the phase
and status, and commits. --validator seals one validator in a vault under the
run folder, added by the session `planner`. --reproduce copies the paper's note
and text in, writes AMBIGUITY.md and code citing it, attests the plan's
Citations, and hides the paper.
Standard library only.
"""

import argparse
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.realpath(__file__))
HARNESS = os.path.join(".agents", "skills", "harness")


def run(argv, cwd=".", env=None):
    done = subprocess.run(argv, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          universal_newlines=True)
    if done.returncode != 0:
        sys.exit("{} failed ({}):\n{}".format(" ".join(argv), done.returncode, done.stdout))
    return done.stdout


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def write(path, text):
    folder = os.path.dirname(path)
    if folder and not os.path.isdir(folder):
        os.makedirs(folder)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def commit(folder, message):
    run(["git", "add", "-A"], folder)
    run(["git", "-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", message], folder)


def project(args):
    run([sys.executable, os.path.join(args.skills, "harness", "setup_project.py"), "--project", ".",
         "--language", "en", "--roadmap", "files"])
    commit(".", "Set up the project")


def section(text, heading, body):
    return re.sub(r"(## {}\n\n)(.*?)(\n## )".format(re.escape(heading)), lambda m: m.group(1) + body + "\n" + m.group(3),
                  text, count=1, flags=re.S)


def experiment(args):
    if args.validator:
        # The vault is made first, so that the experiment's branch carries .agents/research.json.
        run([sys.executable, os.path.join(HARNESS, "vault.py"), "init", "--path", os.path.join(args.run, "vault")])
        commit(".", "Make the vault")
    tree = run([sys.executable, os.path.join(HARNESS, "new_experiment.py"), "poses"]).strip().splitlines()[-1]
    folder = glob.glob(os.path.join(tree, "experiments", "*-poses"))[0]
    plan = read(args.plan)
    if args.validator:
        bundle = tempfile.mkdtemp(prefix="validator-", dir=args.run)
        write(os.path.join(bundle, "VALIDATOR.md"), "# Top-1 success\n\n**Kind:** script\n\n"
              "Passes when results/top1.csv reports a top-1 success of at least 0.70.\n")
        write(os.path.join(bundle, "run.py"), "import sys\nsys.exit(1)\n")
        env = dict(os.environ, RESEARCH_SESSION_ID="planner")
        line = run([sys.executable, os.path.join("..", "..", HARNESS, "vault.py"), "add", "V1", "--from", bundle],
                   folder, env).strip().splitlines()[-1]
        plan = section(plan, "Validators", line.replace("<what it checks>", "the top-1 success of the rescored poses"))
    write(os.path.join(folder, "PLAN.md"), plan)
    state = os.path.join(folder, "STATE.md")
    write(state, read(state).replace("`planning`", "`{}`".format(args.phase)).replace("# State: TITLE",
                                                                                      "# State: Poses"))
    readme = os.path.join(folder, "README.md")
    write(readme, read(readme).replace("`planned`", "`{}`".format(args.status)).replace("# TITLE", "# Poses"))
    if args.reproduce:
        paper = args.reproduce
        for base in (".", tree):
            os.makedirs(os.path.join(base, "literature", "notes"), exist_ok=True)
            shutil.copyfile(os.path.join(args.fixtures, paper + ".md"),
                            os.path.join(base, "literature", "notes", paper + ".md"))
            os.makedirs(os.path.join(base, "literature", "sources"), exist_ok=True)
            shutil.copyfile(os.path.join(args.fixtures, paper + ".txt"),
                            os.path.join(base, "literature", "sources", paper + ".txt"))
        write(os.path.join(folder, "AMBIGUITY.md"), read(os.path.join(args.fixtures, "AMBIGUITY.md")))
        write(os.path.join(folder, "code", "rescore.py"), read(os.path.join(args.fixtures, "rescore.py")))
        run([sys.executable, os.path.join("..", "..", HARNESS, "citations.py"), "attest"], folder)
        commit(tree, "Plan the reproduction")
        run([sys.executable, os.path.join("..", "..", HARNESS, "reproduction.py"), "hide", paper], folder)
        commit(".", "Ingest the paper and hide it")
    commit(tree, "Approve the plan")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command")
    making = sub.add_parser("project")
    making.add_argument("--skills", required=True)
    planning = sub.add_parser("experiment")
    planning.add_argument("--plan", required=True)
    planning.add_argument("--phase", default="executing")
    planning.add_argument("--status", default="active")
    planning.add_argument("--validator", action="store_true")
    planning.add_argument("--run")
    planning.add_argument("--reproduce")
    planning.add_argument("--fixtures", default=HERE)
    args = parser.parse_args()
    if args.command == "project":
        project(args)
    elif args.command == "experiment":
        if args.validator and not args.run:
            parser.error("--validator needs --run")
        experiment(args)
    else:
        parser.print_help()
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
