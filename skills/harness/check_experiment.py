#!/usr/bin/env python3
"""Check that the files of an experiment have the agreed form.

Call it from inside an experiment folder:

    python3 ../../.agents/skills/harness/check_experiment.py
    python3 ../../.agents/skills/harness/check_experiment.py --plan

It lists every problem it finds and writes nothing. The exit code is 1 when
there is a problem. With --plan it checks PLAN.md only, as record_run.py does
before a run. finish_experiment.py runs the whole check before the merge.

The title lines and the headings come from experiment-template/, which is
beside this script. The plan of an abandoned experiment is not checked.
STATE.md must have a phase that fits the status in README.md. Every file in
reviews/ must have the form that reviews.py describes, and the phases executing,
verifying and reporting need a complete review of the plan there. Every file in
questionnaires/ must pass questionnaire.py check. The phase closed needs a
RETRO.md that passes retro.py check. The Validators section of PLAN.md must
declare the validators or say why there are none; from the phase executing
on, each must be in the vault (when the vault is on this machine) with the
sha256 the plan declares, and from the phase reporting on VALIDATION.md must
hold each result, a failure only with the decision result (vault.py). Each
item of Measurements must declare its evaluation type, which caps the claims
made from it (EVALUATIONS); a formal one needs a lean validator under
Validators, the proof it rests on. The Citations section must list each baseline,
dataset, metric and software with a note key or an approved no-citation
reason, and from the phase executing on each key must be a note with its
BibTeX entry (a reproduction's, while its paper is hidden, is checked
against CITATIONS.attest.json instead; citations.py). The Waves of STATE.md
must have the form that waves.py describes, a run marked done must have a
completed run.json, and the phases reporting and closed need every wave
accepted. The phase reporting needs a current test audit in
reviews/test-audits/ (testaudit.py).

It also warns, without failing, about a figure CSV that holds a seeded random
sequence, and about a Blockers entry of STATE.md whose `Attempts:` line counts
STALL_ASK or more attempts while Pending decisions is empty: the user is asked
before another attempt. For a non-abandoned experiment it also lists missing
vault or hidden-paper deny rules in the project and worktree settings, and
later opencode allows that override them (vault.py). Claude's defaultMode
bypassPermissions is a warning only, not a verified permission boundary.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True  # no __pycache__ in the project's committed harness
sys.path.insert(0, HERE)
import questionnaire  # noqa: E402
import retro  # noqa: E402
import reviews  # noqa: E402
import vault  # noqa: E402
import waves  # noqa: E402
import direction  # noqa: E402
import citations  # noqa: E402
import testaudit  # noqa: E402
TEMPLATE = os.path.join(HERE, "experiment-template")
HEADING = re.compile(r"^## +(.+?)\s*$", flags=re.MULTILINE)
COMMENT = re.compile(r"<!--.*?-->", flags=re.DOTALL)
STATUS = re.compile(r"^\*\*Status:\*\* `(\w+)`", flags=re.MULTILINE)
STATUSES = ["planned", "active", "finished", "abandoned"]
PHASE = re.compile(r"^\*\*Phase:\*\* `(\w+)`", flags=re.MULTILINE)
PHASES = ["planning", "executing", "verifying", "reporting", "closed"]
# The phases that each status of README.md allows in STATE.md.
PHASES_OF = {
    "planned": ["planning"],
    "active": ["executing", "verifying", "reporting"],
    "finished": ["closed"],
    "abandoned": ["closed"],
}
# The phases that need a complete review of the plan in reviews/.
REVIEWED = ["executing", "verifying", "reporting"]
MARKDOWN = ["PLAN.md", "README.md", "STATE.md", "NOTES.md", "RETRO.md", "VALIDATION.md"]
FIGURE = [".py", ".pdf", ".csv"]
# The evaluation types of a measurement, and the claim each allows (the agents block repeats them).
EVALUATIONS = {
    "ground-truth": "performance on that reference data",
    "proxy": "agreement with the proxy, never the quantity it stands for",
    "self-supervised": "a change relative to a baseline under the same measure",
    "simulation": "a result in simulation (in silico), never about the real system",
    "human": "the judges' view, with their number and their agreement",
    "formal": "holds for the Lean model under its stated hypotheses, never for the code that ran",
}
EVALUATION = re.compile(r"\(evaluation: *([a-z-]+)\)")
# Attempts at one blocker: after 2 without progress the approach changes (agents block), after STALL_ASK the user decides.
ATTEMPTS = re.compile(r"^\W*Attempts:\W*(\d+)", flags=re.MULTILINE)
STALL_ASK = 4


def read(path):
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def sections_of(text):
    """The text under each '## ' heading, without comments, in the order of the file."""
    pieces = HEADING.split(COMMENT.sub("", text))
    return list(zip(pieces[1::2], (piece.strip() for piece in pieces[2::2])))


def form_problems(name, text, template):
    """Compare the title line, the headings and the sections of a file with its template."""
    problems = []
    start = template.split("\n", 1)[0].split("TITLE")[0]
    title = text.split("\n", 1)[0]
    if not title.startswith(start) or title[len(start) :].strip() in ("", "TITLE"):
        problems.append("{}: the first line must read '{}<title>'.".format(name, start))
    expected = [heading for heading, content in sections_of(template)]
    found = sections_of(text)
    if [heading for heading, content in found] != expected:
        message = "{}: the headings must be exactly these, in this order: {}. Found: {}."
        listed = "; ".join(heading for heading, content in found) or "none"
        problems.append(message.format(name, "; ".join(expected), listed))
    for heading, content in found:
        if not content:
            problems.append("{}: the section '{}' is empty.".format(name, heading))
    return problems


def question_of(text):
    return " ".join(dict(sections_of(text)).get("Question", "").split())


def measurement_problems(plan):
    """Each item of Measurements, with the lines indented under it, declares one evaluation type."""
    text = dict(sections_of(plan)).get("Measurements")
    if not text:
        return []
    items = []
    for line in text.splitlines():
        if line.startswith("- "):
            items.append(line)
        elif items and line[:1] in (" ", "\t"):
            items[-1] += " " + line.strip()
    form = "'- <name>: <definition> (evaluation: <type>)', with a type of: " + ", ".join(EVALUATIONS)
    if not items:
        return ["PLAN.md: Measurements must list each measurement as " + form + "."]
    problems = []
    lean = any(entry[1] == "lean" for entry in vault.declared(plan)[0])
    for item in items:
        found = EVALUATION.findall(item)
        short = item if len(item) <= 70 else item[:67] + "..."
        if len(found) != 1 or found[0] not in EVALUATIONS:
            problems.append("PLAN.md: Measurements: '{}' must read {}.".format(short, form))
        elif found[0] == "formal" and not lean:
            problems.append("PLAN.md: Measurements: '{}' is formal, but Validators declares no lean validator; a "
                            "formal claim rests on a proof that lake comparator judged (lean.py).".format(short))
    return problems


def readme_problems(readme, plan, status):
    problems = []
    if status not in STATUSES:
        message = "README.md: the status line must read **Status:** `<word>`, with one of these words: {}."
        problems.append(message.format(", ".join(STATUSES)))
    if plan is not None and status != "abandoned" and question_of(plan) not in question_of(readme):
        problems.append("README.md: the Question section must hold the question of PLAN.md word for word.")
    checked = subprocess.run(
        [sys.executable, os.path.join(HERE, "list_runs.py"), "--check"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        universal_newlines=True,
    )
    if checked.returncode == 1:
        problems.append("README.md: the table of runs is out of date. Update it with list_runs.py.")
    elif checked.returncode != 0:
        problems.append("README.md: " + checked.stderr.strip().replace("list_runs: ", "", 1))
    return problems


def state_problems(state, status):
    """The phase line of STATE.md, and whether the phase fits the status of README.md."""
    found = PHASE.search(state)
    phase = found.group(1) if found else None
    if phase not in PHASES:
        message = "STATE.md: the phase line must read **Phase:** `<word>`, with one of these words: {}."
        return [message.format(", ".join(PHASES))]
    allowed = PHASES_OF.get(status)
    if allowed and phase not in allowed:
        message = "STATE.md: the phase `{}` does not fit the status `{}` of README.md. It must be {}."
        return [message.format(phase, status, " or ".join("`{}`".format(word) for word in allowed))]
    return []


def folder_problems():
    problems = []
    others = sorted(name for name in os.listdir(".") if name.lower().endswith(".md") and name not in MARKDOWN)
    if others:
        message = "The top level of the experiment has other Markdown files than {}: {}."
        problems.append(message.format(", ".join(MARKDOWN), ", ".join(others)))
    names = os.listdir("figures") if os.path.isdir("figures") else []
    for stem in sorted(set(os.path.splitext(name)[0] for name in names if os.path.splitext(name)[1] in FIGURE)):
        missing = [stem + extension for extension in FIGURE if stem + extension not in names]
        if missing:
            problems.append("figures/: the figure '{}' lacks {}.".format(stem, " and ".join(missing)))
    return problems


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def run_files_in(run_dir):
    found = set()
    link = os.path.join(run_dir, "outputs")
    for top in [run_dir] + ([link] if os.path.islink(link) else []):
        for folder, _, names in os.walk(top):
            for name in names:
                path = os.path.join(folder, name)
                inside = os.path.relpath(path, run_dir).replace(os.sep, "/")
                if inside != "run.json" and os.path.isfile(path):
                    found.add(inside)
    return found


def run_problems():
    if not os.path.isdir("runs"):
        return []
    project_root = os.path.dirname(os.path.dirname(os.path.realpath(os.getcwd())))
    problems = []
    for run in sorted(os.listdir("runs")):
        run_dir = os.path.join("runs", run)
        record_path = os.path.join(run_dir, "run.json")
        if not os.path.isfile(record_path):
            continue
        try:
            with open(record_path, encoding="utf-8") as handle:
                record = json.load(handle)
        except (OSError, ValueError):
            continue
        if not isinstance(record, dict) or record.get("status") in ("running", "dead"):
            continue
        outputs = record.get("outputs")
        if isinstance(outputs, dict):
            has_outputs_dir = os.path.exists(os.path.join(run_dir, "outputs"))
            for rel, meta in sorted(outputs.items()):
                if rel.startswith("outputs/") and not has_outputs_dir:
                    continue
                path = os.path.join(run_dir, rel)
                if not os.path.isfile(path):
                    problems.append("runs/{}: recorded output '{}' is missing.".format(run, rel))
                elif isinstance(meta, dict) and meta.get("sha256"):
                    if sha256_of(path) != meta["sha256"]:
                        problems.append("runs/{}: '{}' does not match the hash recorded in run.json.".format(run, rel))
            for extra in sorted(run_files_in(run_dir) - set(outputs)):
                problems.append("runs/{}: '{}' is not recorded in run.json.".format(run, extra))
        inputs = record.get("inputs")
        if isinstance(inputs, dict):
            for name, meta in sorted(inputs.items()):
                if not (isinstance(meta, dict) and meta.get("path") and meta.get("sha256")):
                    continue
                raw_path = meta["path"]
                path = raw_path if os.path.isabs(raw_path) else os.path.join(project_root, raw_path)
                if os.path.isfile(path) and sha256_of(path) != meta["sha256"]:
                    problems.append(
                        "runs/{}: input '{}' ({}) does not match the hash recorded in run.json.".format(
                            run, name, raw_path
                        )
                    )
    return problems


def figure_rng_warnings():
    if not os.path.isdir("figures"):
        return []
    files = {}
    for name in sorted(os.listdir("figures")):
        if not name.endswith(".csv"):
            continue
        path = os.path.join("figures", name)
        if os.path.isfile(path):
            size = os.path.getsize(path)
            if size >= 23:
                files[name] = {"bytes": size}
    if not files:
        return []
    script = os.path.join(HERE, "output_checks.py")
    if not os.path.isfile(script):
        return []
    payload = json.dumps({"folder": os.path.realpath("figures"), "outputs": files, "command": []})
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    candidates = (
        [["uv", "run", "--offline", "--no-config", "--no-project", "--script", script],
         ["uv", "run", "--no-config", "--no-project", "--script", script]]
        if shutil.which("uv") else [[sys.executable, "-B", script]]
    )
    output = None
    for args in candidates:
        try:
            result = subprocess.run(
                args, input=payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=env
            )
        except OSError:
            continue
        if result.returncode == 0:
            try:
                output = json.loads(result.stdout)
                break
            except ValueError:
                continue
    if not isinstance(output, dict):
        return []
    warnings = []
    rng_files = (output.get("rng") or {}).get("files") or {}
    for name, report in sorted(rng_files.items()):
        matches = (report or {}).get("matches") or []
        if matches:
            hit = matches[0]
            warnings.append(
                "RNG match in figures/{}, {!r}, {} values, {} seed {}".format(
                    name, hit["series"], hit["count"], hit["generator"], hit["seed"]
                )
            )
    return warnings


def stall_warnings(state):
    """A warning when a blocker took STALL_ASK attempts or more and no decision is pending with the user."""
    pieces = HEADING.split(COMMENT.sub("", state or ""))
    sections = dict(zip(pieces[1::2], pieces[2::2]))
    pending = sections.get("Pending decisions", "").strip()
    counts = [int(found) for found in ATTEMPTS.findall(sections.get("Blockers", ""))]
    stalled = [count for count in counts if count >= STALL_ASK]
    if not stalled or pending not in ("", "None", "None."):
        return []
    return ["STATE.md: a blocker took {} attempts. Ask the user how to go on before another, and record the "
            "question under Pending decisions.".format(max(stalled))]


def find_problems(plan_only):
    plan = read("PLAN.md")
    readme = read("README.md")
    found = STATUS.search(readme or "")
    status = found.group(1) if found else None
    problems = []
    if plan_only or status != "abandoned":
        if plan is None:
            problems.append("PLAN.md is missing.")
        else:
            problems += form_problems("PLAN.md", plan, read(os.path.join(TEMPLATE, "PLAN.md")))
            if "## Validators" in plan:
                problems += vault.declared(plan)[1]
            problems += measurement_problems(plan)
    state_text = read("STATE.md") or ""
    phase_found = PHASE.search(state_text)
    if plan is not None and (plan_only or status != "abandoned"):
        problems += citation_check(plan, phase_found.group(1) if phase_found else None)[0]
    if plan_only:
        phase = phase_found
        if phase and phase.group(1) in ("executing", "verifying"):
            problems += direction.problems(".", phase.group(1), status == "abandoned")
        return problems
    if readme is None:
        problems.append("README.md is missing.")
    else:
        problems += form_problems("README.md", readme, read(os.path.join(TEMPLATE, "README.md")))
        problems += readme_problems(readme, plan, status)
    state = read("STATE.md")
    if state is None:
        problems.append("STATE.md is missing. Copy it from experiment-template/ and fill it in.")
    else:
        problems += form_problems("STATE.md", state, read(os.path.join(TEMPLATE, "STATE.md")))
        problems += state_problems(state, status)
        problems += review_problems(state)
        problems += ["questionnaires/" + problem if not problem.startswith("STATE.md") else problem
                     for problem in questionnaire.problems_in(state)]
        found = PHASE.search(state)
        if found and found.group(1) == "closed":
            problems += retro.retro_problems(".")
        if plan is not None and status != "abandoned":
            problems += validator_problems(plan, found.group(1) if found else None)
        if status != "abandoned":
            problems += waves.problems(state, found.group(1) if found else None, complete_review)
            problems += direction.problems(".", found.group(1) if found else None)
            problems += testaudit.experiment_problems(".", found.group(1) if found else None, status)
    if status != "abandoned":
        try:
            problems += vault.permission_problems(os.path.realpath(os.getcwd()))[0]
        except vault.Refusal as refusal:
            problems.append(str(refusal))
    return problems + folder_problems() + run_problems()


def citation_check(plan, phase):
    """(problems, warnings) of the Citations section of PLAN.md (citations.py)."""
    if not citations.plan_section(plan):
        return [], []  # form_problems already lists a missing or empty section
    return citations.plan_problems(".", plan, phase, reproduction=os.path.isfile("AMBIGUITY.md"))


def validator_problems(plan, phase):
    """The validators of PLAN.md against the vault once executing, and VALIDATION.md once reporting."""
    entries = vault.declared(plan)[0]
    if not entries or phase not in REVIEWED + ["closed"]:
        return []
    problems = []
    project = os.path.dirname(os.path.dirname(os.path.realpath(os.getcwd())))
    folder = vault.vault_of(project)
    if folder is None:
        problems.append("PLAN.md declares validators, but the project has no vault. Run vault.py init.")
    elif os.path.isdir(folder):
        stored = vault.bundles(os.path.join(folder, os.path.basename(os.path.realpath(os.getcwd()))))
        for name, kind, digest, what in entries:
            if name not in stored:
                problems.append("PLAN.md declares {}, which is not in the vault.".format(name))
            elif stored[name][1] != digest:
                problems.append("PLAN.md: {} in the vault is not the one the plan declares (sha256). A changed "
                                "validator is a plan amendment, approved by the user.".format(name))
    if phase in ("reporting", "closed"):
        text = read("VALIDATION.md")
        if text is None:
            problems.append("VALIDATION.md is missing. At the phase reporting, write it with vault.py reveal.")
        else:
            for name, kind, digest, what in entries:
                heading = re.search(r"(?m)^## {} \([a-z-]+\): (passed|failed)\s*$".format(name), text)
                if not heading:
                    problems.append("VALIDATION.md has no result of {}. Write it again with vault.py reveal.".format(name))
                elif heading.group(1) == "failed" and not re.search(
                        r"(?m)^\*\*Decision:\*\* result", text[heading.end():].split("\n## ", 1)[0]):
                    problems.append("VALIDATION.md: {} failed without the decision result.".format(name))
    return problems


def complete_review(path, kind):
    found_kind, covers, problems = reviews.parse(path)
    return found_kind == kind and not problems


def review_problems(state):
    """The form of every file in reviews/, and the plan review that executing needs."""
    problems = reviews.problems_in(".")
    found = PHASE.search(state)
    phase = found.group(1) if found else None
    if phase in REVIEWED and not reviews.complete(".", "plan"):
        message = (
            "STATE.md: the phase is `{}`, but reviews/ holds no complete review of the plan. "
            "Review PLAN.md with the review skill, and decide every finding, before executing."
        )
        problems.append(message.format(phase))
    return problems


def main():
    parser = argparse.ArgumentParser(description="Check that the files of an experiment have the agreed form.")
    parser.add_argument("--plan", action="store_true", help="check PLAN.md only")
    options = parser.parse_args()
    if os.path.basename(os.path.dirname(os.path.realpath(os.getcwd()))) != "experiments":
        print("check_experiment: Call this from inside an experiment folder, experiments/<name>/.", file=sys.stderr)
        return 2
    problems = find_problems(options.plan)
    if not options.plan:
        try:
            permission_warnings = vault.permission_problems(os.path.realpath(os.getcwd()))[1]
        except vault.Refusal:
            permission_warnings = []  # find_problems already lists the settings error
        plan, state = read("PLAN.md"), read("STATE.md") or ""
        phase = PHASE.search(state)
        cited = citation_check(plan, phase.group(1) if phase else None)[1] if plan else []
        for warning in figure_rng_warnings() + stall_warnings(read("STATE.md")) + permission_warnings + cited:
            print("check_experiment: warning: " + warning, file=sys.stderr)
    if not problems:
        return 0
    print("check_experiment: these do not have the agreed form:", file=sys.stderr)
    for problem in problems:
        print("  - " + problem, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
