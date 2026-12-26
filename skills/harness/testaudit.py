#!/usr/bin/env python3
"""Collect test-audit evidence without importing tests; record a fresh review.

    testaudit.py collect --root PROJECT --tests tests --config pyproject.toml \
        --out EXPERIMENT/reviews/test-audits/NAME.json [--junit report.xml] \
        [--budget SECONDS] [--timeout SECONDS] [-- COMMAND ARG ...]
    testaudit.py collect --root PROJECT --tests tests --none "why no tests" --out RECORD
    testaudit.py complete RECORD --review REVIEW.json
    testaudit.py check RECORD

Paths in --tests, --config and --junit are relative to --root. Missing test
paths are tracked, so later additions invalidate an explicit no-tests audit.
COMMAND runs as argv, never through a shell; its output stays in the record.
A failed or timed-out command still produces evidence and exits 1. No command
means timing was not measured. JUnit XML supplies optional per-test timings.
The collector never judges redundancy or deletes anything. A fresh reviewer
supplies reviewer, summary, criteria (all four keys in CRITERIA), and findings.
Each finding has criterion, where, evidence, recommendation and an optional
decision {action: cut|keep|defer, by: user, words: ...}; open findings are allowed.
For a tests validator, keep the record at BUNDLE/TEST_AUDIT.json before sealing.
"""

import argparse
import ast
import datetime
import glob
import hashlib
import json
import math
import os
import signal
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

sys.dont_write_bytecode = True
CRITERIA = ("duplicate-case", "wording-pin", "same-path", "slow-setup")
SKIP = {".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".venv", "node_modules"}
PRIVATE_RECORD = "TEST_AUDIT.json"


class Refusal(ValueError):
    pass


def load(path):
    with open(path, encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise Refusal("The JSON must be an object.")
    return value


def save(path, value, exclusive=False):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "x" if exclusive else "w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, sort_keys=True, allow_nan=False)
        handle.write("\n")


def inside(root, relative):
    if not isinstance(relative, str) or not relative or os.path.isabs(relative):
        raise Refusal("Declare paths relative to the audit root.")
    path = os.path.abspath(os.path.join(root, relative))
    if os.path.commonpath([root, path]) != root or os.path.realpath(path) != path:
        raise Refusal("Audit inputs must stay within the root without symlinks.")
    return path


def snapshot(root, tests, configs, record):
    if not isinstance(tests, list) or not tests or not isinstance(configs, list):
        raise Refusal("Declare at least one test path, and a list of runner configuration paths.")
    files = set()
    for relative in tests:
        path = inside(root, relative)
        if os.path.isdir(path):
            for folder, dirs, names in os.walk(path):
                dirs[:] = sorted(name for name in dirs if name not in SKIP)
                for name in dirs + names:
                    if os.path.islink(os.path.join(folder, name)):
                        raise Refusal("Audit inputs must not contain symlinks.")
                files.update(os.path.join(folder, name) for name in names)
        elif os.path.isfile(path):
            files.add(path)
    test_files = files - {record}
    for relative in configs:
        path = inside(root, relative)
        if not os.path.isfile(path) or path == record:
            raise Refusal("A runner configuration path is not a file.")
        files.add(path)
    manifest = {}
    for path in sorted(files - {record}):
        with open(path, "rb") as handle:
            digest = hashlib.sha256(handle.read()).hexdigest()
        manifest[os.path.relpath(path, root).replace(os.sep, "/")] = digest
    return manifest, sorted(test_files)


def static_signals(root, files):
    bodies, unparsed = {}, []
    for path in files:
        if not path.endswith(".py"):
            continue
        relative = os.path.relpath(path, root).replace(os.sep, "/")
        try:
            with open(path, encoding="utf-8") as handle:
                tree = ast.parse(handle.read(), filename=relative)
        except (SyntaxError, UnicodeError) as error:
            unparsed.append({"path": relative, "reason": str(error)})
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
                body = "\n".join(ast.dump(item) for item in node.body)
                bodies.setdefault(body, []).append("{}:{}:{}".format(relative, node.lineno, node.name))
    return {"identical_bodies": sorted(group for group in bodies.values() if len(group) > 1),
            "unparsed": unparsed}


def positive(value):
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("Use a finite positive number of seconds.")
    return number


def junit(path):
    with open(path, "rb") as handle:
        content = handle.read()
    if b"<!DOCTYPE" in content.upper() or b"<!ENTITY" in content.upper():
        raise Refusal("JUnit XML must not declare a DTD or entities.")
    tests = []
    for item in ET.fromstring(content).iter():
        if item.tag.rsplit("}", 1)[-1] != "testcase":
            continue
        duration = item.get("time")
        if duration is None:
            continue
        seconds = float(duration)
        if not math.isfinite(seconds) or seconds < 0:
            raise Refusal("JUnit durations must be finite and nonnegative.")
        tests.append({"test": item.get("classname", "") + "::" + item.get("name", ""), "seconds": seconds})
    return sorted(tests, key=lambda item: (-item["seconds"], item["test"]))


def measure(root, command, timeout):
    start = time.monotonic()
    timed_out = False
    with tempfile.TemporaryFile() as output:
        process = subprocess.Popen(command, cwd=root, stdout=output, stderr=subprocess.STDOUT,
                                   start_new_session=(os.name == "posix"))
        try:
            code = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            if os.name == "posix":
                os.killpg(process.pid, signal.SIGKILL)
            else:
                process.kill()
            code = process.wait()
        seconds = time.monotonic() - start
        length = output.tell()
        output.seek(max(0, length - 65536))
        tail = output.read().decode("utf-8", errors="replace")
    return {"argv": command, "seconds": seconds, "exit_code": code, "timed_out": timed_out,
            "output_tail": tail, "output_truncated": length > 65536}


def text(value):
    return isinstance(value, str) and bool(value.strip())


def review_problems(review):
    if not isinstance(review, dict):
        return ["A fresh review is missing; mechanical signals alone are not an audit."]
    problems = []
    if not all(text(review.get(key)) for key in ("reviewer", "summary")):
        problems.append("The fresh review needs a reviewer and a summary of coverage and gaps.")
    criteria = review.get("criteria")
    if not isinstance(criteria, dict) or not all(text(criteria.get(key)) for key in CRITERIA):
        problems.append("The fresh review must assess all four audit criteria with evidence or a stated gap.")
    findings = review.get("findings")
    if not isinstance(findings, list):
        return problems + ["The fresh review needs a findings list, which may be empty."]
    for finding in findings:
        if not isinstance(finding, dict) or finding.get("criterion") not in CRITERIA or not all(
                text(finding.get(key)) for key in ("where", "evidence", "recommendation")):
            problems.append("Each finding needs a criterion, location, evidence and recommendation.")
            continue
        decision = finding.get("decision")
        if decision is not None and (not isinstance(decision, dict) or decision.get("action") not in
                                     ("cut", "keep", "defer") or decision.get("by") != "user" or
                                     not text(decision.get("words"))):
            problems.append("A finding decision must record cut, keep or defer and the user's words.")
    return problems


def input_problems(record, value, expected_root=None):
    if value.get("version") != 1 or not text(value.get("root")):
        raise Refusal("This is not a version 1 test-audit record.")
    root = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(record)), value["root"]))
    if expected_root is not None and root != os.path.realpath(expected_root):
        raise Refusal("The test-audit root does not match the project or validator bundle.")
    manifest, files = snapshot(root, value.get("tests"), value.get("configs"), os.path.abspath(record))
    problems = []
    if manifest != value.get("manifest"):
        problems.append("Test inputs changed (added, removed or edited); collect and review a new audit.")
    if value.get("none") is not None:
        if not text(value["none"]) or files:
            problems.append("A no-tests audit needs a reason and test paths containing no files.")
    elif not files:
        problems.append("There are no test files; explicitly record why with --none.")
    return problems


def problems(record, expected_root=None):
    try:
        value = load(record)
        return input_problems(record, value, expected_root) + review_problems(value.get("review"))
    except (OSError, ValueError, TypeError) as error:
        return ["Cannot use test audit: {}".format(error)]


def experiment_problems(experiment, phase, status):
    # Only at reporting: experiments closed before this gate existed keep passing.
    if phase != "reporting" or status == "abandoned":
        return []
    root = os.path.dirname(os.path.dirname(os.path.realpath(experiment)))
    records = sorted(glob.glob(os.path.join(experiment, "reviews", "test-audits", "*.json")))
    if any(not problems(path, root) for path in records):
        return []
    return ["A current test audit is required before reporting; collect evidence and obtain a fresh review "
            "in reviews/test-audits/ (testaudit.py), including an explicit reason when there are no tests."]


def collect(options):
    record = os.path.abspath(options.out)
    if os.path.lexists(record):
        raise Refusal("The output exists; keep the earlier audit and choose a new record path.")
    root = os.path.realpath(options.root)
    if not os.path.isdir(root):
        raise Refusal("The audit root is not a folder.")
    manifest, files = snapshot(root, options.tests, options.config, record)
    if options.none is not None and (not text(options.none) or files):
        raise Refusal("Use --none with a reason only when the declared test paths contain no files.")
    if not files and options.none is None:
        raise Refusal("No test files were found; declare the paths and explicitly record why with --none.")
    command = options.command[1:] if options.command[:1] == ["--"] else options.command
    if options.none is not None and command:
        raise Refusal("A no-tests audit must not run a test command.")
    signals = static_signals(root, files)
    run = measure(root, command, options.timeout) if command else None
    if snapshot(root, options.tests, options.config, record)[0] != manifest:
        raise Refusal("Test inputs changed during measurement; collect again with outputs outside the test paths.")
    timings = junit(inside(root, options.junit)) if options.junit else None
    value = {"version": 1, "date": datetime.datetime.now().replace(microsecond=0).isoformat(),
             "root": os.path.relpath(root, os.path.dirname(record)), "tests": options.tests,
             "configs": options.config, "manifest": manifest, "none": options.none,
             "signals": signals, "run": run, "timings": timings, "budget_seconds": options.budget,
             "over_budget": run["seconds"] > options.budget if run and options.budget else None,
             "review": None}
    save(record, value, exclusive=True)
    print("Collected {}; fresh review required; timing {}.".format(record, "measured" if run else "not measured"))
    return 1 if run and (run["exit_code"] != 0 or run["timed_out"]) else 0


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    actions = parser.add_subparsers(dest="action")
    gather = actions.add_parser("collect")
    gather.add_argument("--root", required=True)
    gather.add_argument("--tests", action="append", required=True)
    gather.add_argument("--config", action="append", default=[])
    gather.add_argument("--out", required=True)
    gather.add_argument("--none")
    gather.add_argument("--junit")
    gather.add_argument("--budget", type=positive)
    gather.add_argument("--timeout", type=positive, default=120.0)
    gather.add_argument("command", nargs=argparse.REMAINDER)
    finish = actions.add_parser("complete")
    finish.add_argument("record")
    finish.add_argument("--review", required=True)
    check = actions.add_parser("check")
    check.add_argument("record")
    options = parser.parse_args(arguments)
    try:
        if options.action == "collect":
            return collect(options)
        if options.action == "complete":
            value, review = load(options.record), load(options.review)
            found = input_problems(options.record, value) + review_problems(review)
            if found:
                raise Refusal(" ".join(found))
            if value.get("review") is not None:
                raise Refusal("This audit already has a review; collect a new record for another pass.")
            value["review"] = review
            save(options.record, value)
            print("Test audit complete; open findings are allowed and cuts need user approval.")
            return 0
        if options.action == "check":
            found = problems(options.record)
            if found:
                print("testaudit: " + " ".join(found), file=sys.stderr)
                return 1
            return 0
        raise Refusal("Choose collect, complete or check.")
    except (OSError, ValueError, TypeError, ET.ParseError) as error:
        print("testaudit: " + " ".join(str(error).split()), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
