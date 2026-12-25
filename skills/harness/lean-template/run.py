#!/usr/bin/env python3
"""Run a lean validator: lake comparator on the experiment's Lean project, with the sealed files.

Called by vault.py as `python3 run.py <experiment folder>` from a copy of the
validator folder. It copies the experiment's Lean project (lean.json) to a
scratch folder without its .lake and .git, puts the sealed challenge, Lake
configuration, manifest and toolchain over it, adds comparator.json, and runs
`lake comparator --json` there. It exits 0 when comparator accepts the
solution and 1 otherwise, after printing what comparator printed.
Written by lean.py bundle; do not edit it in a sealed validator.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))


def main(experiment):
    with open(os.path.join(HERE, "lean.json"), encoding="utf-8") as handle:
        project = os.path.join(experiment, json.load(handle)["project"])
    if not os.path.isdir(project):
        print("The experiment has no Lean project {}.".format(project))
        return 1
    scratch = tempfile.mkdtemp(prefix="lean-validator-")
    try:
        workspace = os.path.join(scratch, "project")
        shutil.copytree(project, workspace, ignore=shutil.ignore_patterns(".lake", ".git"))
        sealed = os.path.join(HERE, "sealed")
        for folder, _, files in os.walk(sealed):
            for name in files:
                source = os.path.join(folder, name)
                target = os.path.join(workspace, os.path.relpath(source, sealed))
                if not os.path.isdir(os.path.dirname(target)):
                    os.makedirs(os.path.dirname(target))
                shutil.copyfile(source, target)
        shutil.copyfile(os.path.join(HERE, "comparator.json"), os.path.join(workspace, "comparator.json"))
        try:
            result = subprocess.run(["lake", "comparator", "--json"], cwd=workspace, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, universal_newlines=True)
        except OSError as error:
            print("lake comparator could not start: {}".format(error))
            return 1
        print(result.stdout.rstrip("\n"))
        if result.returncode == 2:
            print("lake comparator could not run the check (exit 2).")
        return 0 if result.returncode == 0 else 1
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(os.path.realpath(sys.argv[1])))
