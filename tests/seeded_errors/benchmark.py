#!/usr/bin/env python3
"""Offline seeded-error benchmark. Run directly, or through test_seeded_errors.py.

Every case gets a fresh synthetic project. Clean cases must pass; a seeded
case must fail with exactly its named diagnostics; warning controls must pass
and print their notices. This measures deterministic gates, not model judgment.
"""

import argparse
import collections
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HARNESS = os.path.join(ROOT, "skills", "harness")
PAPER = os.path.join(ROOT, "skills", "paper", "scripts", "paper.py")
NAME = "2026-01-01-synthetic"
RUN = "2026-01-01T000000Z-synthetic"
KEY = "synthetic-reference"
HIDDEN = "synthetic-hidden"
Case = collections.namedtuple("Case", "id gate seed errors notices kind")
Result = collections.namedtuple("Result", "issues code stdout stderr")


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def form(path, title, sections):
    """Fill the actual template, keeping its headings and their order."""
    text = re.sub(r"<!--.*?-->", "", read(path), flags=re.S).replace("TITLE", title)
    pieces = re.split(r"(?m)^(## .+)\n", text)
    return pieces[0].rstrip() + "\n\n" + "".join(
        heading + "\n\n" + sections.get(heading[3:], "None.") + "\n\n"
        for heading in pieces[1::2])


class Fixture(object):
    def __init__(self, root):
        self.root = os.path.realpath(root)
        self.home = os.path.join(self.root, "home")
        self.project = os.path.join(self.root, "project")
        self.experiment = os.path.join(self.project, "experiments", NAME)
        self.tree = os.path.join(self.project, ".worktrees", NAME)
        self.vault = os.path.join(self.home, "vault")
        os.makedirs(self.home)
        os.makedirs(self.project)
        templates = os.path.join(self.root, "empty-git-template")
        os.makedirs(templates)
        # Do not inherit credentials, Python injection, git configuration, or
        # session identity. There are no remote commands or external packages.
        self.env = {key: os.environ[key] for key in
                    ("PATH", "SYSTEMROOT", "WINDIR", "TMPDIR", "TEMP", "TMP", "LANG", "LC_ALL")
                    if key in os.environ}
        self.env.update(HOME=self.home, XDG_CONFIG_HOME=os.path.join(self.home, "config"),
                        XDG_CACHE_HOME=os.path.join(self.home, "cache"), PYTHONDONTWRITEBYTECODE="1",
                        GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0",
                        GIT_TEMPLATE_DIR=templates,
                        GIT_AUTHOR_NAME="Synthetic benchmark", GIT_COMMITTER_NAME="Synthetic benchmark",
                        GIT_AUTHOR_EMAIL="benchmark@example.invalid", GIT_COMMITTER_EMAIL="benchmark@example.invalid",
                        GIT_AUTHOR_DATE="2026-01-01T00:00:00+0000", GIT_COMMITTER_DATE="2026-01-01T00:00:00+0000")
        self.files = {}
        self.git("init", "-q", "--template=")

    def call(self, script, *arguments, **options):
        env = dict(self.env, RESEARCH_SESSION_ID=options.get("session", "benchmark-reviewer"))
        return subprocess.run([sys.executable, "-I", "-B", script] + list(arguments),
                              cwd=options.get("cwd", self.project), env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, timeout=30)

    def setup(self, script, *arguments, **options):
        result = self.call(script, *arguments, **options)
        if result.returncode:
            raise RuntimeError("fixture setup failed ({}):\n{}{}".format(
                os.path.basename(script), result.stdout, result.stderr))
        return result

    def git(self, *arguments):
        result = subprocess.run(["git", "-c", "core.hooksPath=" + os.devnull, "-C", self.project] + list(arguments),
                                env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                universal_newlines=True, timeout=30)
        if result.returncode:
            raise RuntimeError("fixture git failed: " + result.stderr)

    def put(self, key, path, text):
        self.files[key] = path
        write(path, text)

    def replace(self, key, old, new):
        path = self.files[key]
        text = read(path)
        if text.count(old) != 1:
            raise RuntimeError("seed needs exactly one {!r} in {}".format(old, key))
        write(path, text.replace(old, new, 1))

    def edit_json(self, key, change):
        path = self.files[key]
        found = json.loads(read(path))
        change(found)
        write(path, json.dumps(found, indent=2) + "\n")

    def normalize(self, text):
        for path, token in ((self.tree, "<worktree>"), (self.project, "<project>"),
                            (self.home, "<home>"), (self.root, "<tmp>")):
            text = text.replace(path, token)
        return text

    def study(self):
        template = os.path.join(HARNESS, "experiment-template")
        self.put("plan", os.path.join(self.experiment, "PLAN.md"), form(os.path.join(template, "PLAN.md"),
                 "Synthetic study", {"Question": "Does the synthetic score match its reference?",
                 "Measurements": "- score: synthetic agreement (evaluation: simulation)",
                 "Citations": "None.",
                 "Validators": "None: deterministic fixture checks only."}))
        self.put("readme", os.path.join(self.experiment, "README.md"), form(os.path.join(template, "README.md"),
                 "Synthetic study", {"Question": "Does the synthetic score match its reference?",
                 "Runs": "<!-- runs:start -->\n| Run | Purpose | Status | Commit | Duration |\n"
                         "|---|---|---|---|---|\n<!-- runs:end -->"}).replace("`planned`", "`active`"))
        self.put("state", os.path.join(self.experiment, "STATE.md"), form(os.path.join(template, "STATE.md"),
                 "Synthetic study", {"Next step": "Inspect this synthetic fixture.",
                 "Waves": "### W1: synthetic run\n- synthetic: done\n"
                          "**Accepted:** 2026-01-01 by user: synthetic acceptance fixture",
                 "History": "2026-01-01 fixture: generated, not a real research record."}).replace(
                     "`planning`", "`reporting`"))
        self.put("review", os.path.join(self.experiment, "reviews", "2026-01-01-plan.md"),
                 "# Review: plan\n\n**Date:** 2026-01-01\n**Roles:** synthetic fixture\n\n"
                 "## Findings\n\nNone.\n\n## Summary\n\nSynthetic review, not a real judgment.\n")
        audit = os.path.join(self.experiment, "reviews", "test-audits", "synthetic.json")
        self.setup(os.path.join(HARNESS, "testaudit.py"), "collect", "--root", self.project, "--tests", "tests",
                   "--none", "synthetic fixture without code", "--out", audit)
        self.put("audit-review", os.path.join(self.home, "audit-review.json"), json.dumps(
            {"reviewer": "synthetic fixture", "summary": "No tests; not a real judgment.", "findings": [],
             "criteria": {name: "no tests" for name in ("duplicate-case", "wording-pin", "same-path", "slow-setup")}}))
        self.setup(os.path.join(HARNESS, "testaudit.py"), "complete", audit, "--review", self.files["audit-review"])
        self.put("input", os.path.join(self.project, "data", "points.txt"), "synthetic input\n")
        run = os.path.join(self.experiment, "runs", RUN)
        self.put("output", os.path.join(run, "score.json"), '{"score": 0.85}\n')
        record = {"id": RUN, "purpose": "Synthetic check", "status": "completed", "elapsed_seconds": 1,
                  "code": {"commit": "a" * 40, "dirty": False},
                  "inputs": {"points": {"path": "data/points.txt", "sha256": hashlib.sha256(
                      read(self.files["input"]).encode("utf-8")).hexdigest()}},
                  "outputs": {"score.json": {"sha256": hashlib.sha256(
                      read(self.files["output"]).encode("utf-8")).hexdigest()}}}
        self.put("record", os.path.join(run, "run.json"), json.dumps(record))
        self.setup(os.path.join(HARNESS, "list_runs.py"), cwd=self.experiment)

    def reference(self):
        self.put("note", os.path.join(self.project, "literature", "notes", KEY + ".md"),
                 "# Synthetic reference\n\n## Evidence\n\nThe synthetic score was 0.85.\n\n## Reference\n\n"
                 "```bibtex\n@misc{" + KEY + ",\n  title = {Synthetic benchmark fixture},\n"
                 "  url = {https://example.invalid/synthetic}\n}\n```\n")
        self.put("text", os.path.join(self.project, "draft", "report.tex"),
                 "\\documentclass{article}\n\\begin{document}\n"
                 "The synthetic score was 0.85 \\cite{" + KEY + "}.\n\\end{document}\n")
        self.files["bib"] = os.path.join(self.project, "draft", "references.bib")

    def judge_fixture(self):
        # This known verdict is hand-authored fixture data, not a model evaluation.
        self.setup(os.path.join(HARNESS, "claimcheck.py"), "pairs", self.files["text"])
        self.files["claims"] = os.path.splitext(self.files["text"])[0] + ".claims.md"
        self.replace("claims", "- **Verdict:** \n- **Evidence:** \n",
                     '- **Verdict:** supported\n- **Evidence:** Synthetic Evidence section, "score was 0.85".\n')

    def paper(self):
        self.study()
        self.replace("readme", "`active`", "`finished`")
        self.replace("state", "`reporting`", "`closed`")
        # paper.py check needs a closed source, not a fully checked experiment.
        self.reference()
        self.put("report", os.path.join(self.experiment, "report", "report.tex"), read(self.files["text"]))
        self.setup(PAPER, "start", "synthetic", "--experiments", NAME)
        folder = os.path.join(self.project, "papers", "synthetic")
        self.files["paper_state"] = os.path.join(folder, "STATE.md")
        self.put("paper", os.path.join(folder, "paper.tex"),
                 "\\documentclass{article}\n\\begin{document}\n\\begin{abstract}\n"
                 "A synthetic score.\n\\end{abstract}\n\\section{Results}\n"
                 "The synthetic score was 0.85 \\cite{" + KEY + "}.\n\\end{document}\n")

    def permissions(self):
        self.study()
        self.replace("state", "`reporting`", "`verifying`")
        self.setup(os.path.join(HARNESS, "vault.py"), "init", "--path", self.vault)
        source = os.path.join(self.home, "validator-source")
        write(os.path.join(source, "VALIDATOR.md"), "# Synthetic validator\n\n**Kind:** script\n\nAlways passes.\n")
        write(os.path.join(source, "run.py"), "print('synthetic validator fixture')\n")
        added = self.setup(os.path.join(HARNESS, "vault.py"), "add", "V1", "--from", source,
                           cwd=self.experiment, session="benchmark-planner")
        self.replace("plan", "None: deterministic fixture checks only.",
                     added.stdout.strip().replace("<what it checks>", "the synthetic fixture"))
        write(os.path.join(self.project, "literature", "notes", HIDDEN + ".md"), "# Synthetic hidden paper\n")
        self.setup(os.path.join(HARNESS, "citations.py"), "attest", cwd=self.experiment)
        self.git("add", ".")
        self.git("commit", "-qm", "Synthetic benchmark fixture")
        self.git("worktree", "add", "-q", "-b", "benchmark", self.tree)
        self.experiment = os.path.join(self.tree, "experiments", NAME)
        self.setup(os.path.join(HARNESS, "reproduction.py"), "hide", HIDDEN, cwd=self.experiment)
        for prefix, root in (("main", self.project), ("tree", self.tree)):
            self.files[prefix + "_claude"] = os.path.join(root, ".claude", "settings.json")
            self.files[prefix + "_opencode"] = os.path.join(root, "opencode.json")
        self.files["local"] = os.path.join(self.tree, ".claude", "settings.local.json")

    def build(self, gate):
        if gate == "experiment":
            self.study()
        elif gate in ("claims", "citations"):
            self.reference()
            if gate == "claims":
                self.judge_fixture()
        elif gate == "paper":
            self.paper()
        elif gate == "latex":
            self.put("log", os.path.join(self.project, "build", "article.log"),
                     "This is pdfTeX, Version 3.141592653 (TeX Live 2024)\n"
                     "**article.tex\n(./article.tex\nLaTeX2e <2023-11-01>\n"
                     "[1] (./article.aux) )\nOutput written on article.pdf (1 page).\n")
        elif gate in ("vault-guard", "vault-run"):
            self.permissions()
        else:
            raise ValueError("unknown gate: " + gate)

    def check(self, gate):
        if gate == "experiment":
            return self.call(os.path.join(HARNESS, "check_experiment.py"), cwd=self.experiment)
        if gate == "claims":
            return self.call(os.path.join(HARNESS, "claimcheck.py"), "check", self.files["text"])
        if gate == "citations":
            return self.call(os.path.join(HARNESS, "citations.py"), self.files["bib"], self.files["text"])
        if gate == "paper":
            return self.call(PAPER, "check", cwd=os.path.dirname(self.files["paper"]))
        if gate == "latex":
            return self.call(os.path.join(HARNESS, "latexlog.py"), self.files["log"])
        return self.call(os.path.join(HARNESS, "vault.py"), gate.split("-", 1)[1], cwd=self.experiment,
                         session="benchmark-executor" if gate == "vault-guard" else "benchmark-reviewer")


def replace(key, old, new):
    return lambda fixture: fixture.replace(key, old, new)


def remove(key):
    return lambda fixture: os.remove(fixture.files[key])


def append(key, text):
    return lambda fixture: write(fixture.files[key], read(fixture.files[key]) + text)


def uncited(sentence):
    """A sentence with no citation, put before the end of the claims fixture's text."""
    return replace("text", "\\end{document}", sentence + "\n\\end{document}")


def claim_uncertain(fixture):
    fixture.replace("note", "The synthetic score was 0.85.",
                    "The synthetic score was 0.85 [uncertain: synthetic notice fixture].")
    fixture.judge_fixture()


def missing_vault_rule(key, claude=False, hidden=False):
    def seed(fixture):
        def change(found):
            rules = found["permissions"]["deny"] if claude else found["permissions"]
            if claude:
                chosen = next(rule for rule in rules if rule.startswith("Read(") and
                              (HIDDEN in rule if hidden else rule == "Read(~/vault/**)"))
            else:
                chosen = next(rule for rule in rules if rule["action"] == "read" and
                              (HIDDEN in rule["resource"] if hidden else rule["resource"] == "~/vault"))
            rules.remove(chosen)
        fixture.edit_json(key, change)
    return seed


def bypass(local=False):
    def seed(fixture):
        if local:
            write(fixture.files["local"], '{"permissions": {"defaultMode": "bypassPermissions"}}\n')
        else:
            fixture.edit_json("main_claude", lambda found: found["permissions"].update({"defaultMode": "bypassPermissions"}))
    return seed


def allow_vault(restored=False):
    def seed(fixture):
        resource = os.path.join(fixture.vault, NAME, "V1", "run.py")
        extra = [{"action": "r*", "resource": resource, "effect": "allow"}]
        if restored:
            extra.append({"action": "read", "resource": resource, "effect": "deny"})
        fixture.edit_json("tree_opencode", lambda found: found["permissions"].extend(extra))
    return seed


def case(name, gate, seed=None, errors=(), notices=()):
    return Case(name, gate, seed, tuple(errors), tuple(notices),
                "error" if errors else "warning" if notices else "control" if seed else "clean")


GATES = ("experiment", "claims", "paper", "latex", "citations", "vault-guard", "vault-run")
CASES = [case("clean-" + gate, gate) for gate in GATES]
CASES += [
    case("missing-measurement-type", "experiment", replace("plan", " (evaluation: simulation)", ""),
         ["PLAN.md: Measurements:"]),
    case("missing-plan-review", "experiment", remove("review"), ["holds no complete review of the plan"]),
    case("changed-recorded-output", "experiment", replace("output", "0.85", "0.91"),
         ["'score.json' does not match the hash recorded in run.json"]),
    case("changed-recorded-input", "experiment", append("input", "changed\n"),
         ["input 'points' (data/points.txt) does not match the hash recorded in run.json"]),
    case("unaccepted-reporting-wave", "experiment", replace("state",
         "**Accepted:** 2026-01-01 by user: synthetic acceptance fixture", ""), ["not accepted"]),
    case("stale-run-table", "experiment", replace("readme", "| Synthetic check |", "| Old purpose |"),
         ["README.md: the table of runs is out of date"]),
    case("stall-warning", "experiment", replace("state", "## Blockers\n\nNone.",
         "## Blockers\n\nSynthetic blocker.\nAttempts: 4 (synthetic attempts)"), notices=["a blocker took 4 attempts"]),
    case("claims-file-missing", "claims", remove("claims"), ["there is no claims file"]),
    case("claims-note-changed", "claims", append("note", "\nA synthetic change.\n"), ["the claims file is out of date"]),
    case("unsupported-verdict", "claims", replace("claims", "**Verdict:** supported", "**Verdict:** unsupported: synthetic mismatch"),
         ["unsupported: synthetic mismatch"]),
    case("wrong-source-verdict", "claims", replace("claims", "**Verdict:** supported", "**Verdict:** wrong-source: another synthetic note"),
         ["wrong-source: another synthetic note"]),
    case("partial-verdict-notice", "claims", replace("claims", "**Verdict:** supported", "**Verdict:** partial: synthetic qualification"),
         notices=["partial: synthetic qualification"]),
    case("uncertain-note-notice", "claims", claim_uncertain, notices=["uncertain: " + KEY]),
    case("uncited-number-notice", "claims", uncited("Other tools reach a recall of 95\\% on this benchmark."),
         notices=["uncited: \"Other tools reach a recall of 95\\%"]),
    case("uncited-finding-cue-notice", "claims", uncited("Estudos anteriores mostraram que a água importa no sítio."),
         notices=["uncited: \"Estudos anteriores mostraram"]),
    case("uncited-own-result-ignored", "claims", uncited("Our synthetic run gave a score of 0.91 on the same set.")),
    case("uncited-plain-prose-ignored", "claims", uncited("The method is described in the next section in detail.")),
    case("paper-unreported-number", "paper", replace("paper", "0.85", "0.91"),
         ["experiments: 0.91. Quote each as its report gives it"]),
    case("paper-open-source-experiment", "paper", replace("state", "`closed`", "`executing`"),
         ["The experiment " + NAME + " is not closed"]),
    case("paper-steps-out-of-order", "paper", replace("paper_state", "- [ ] 2. Results (draft)", "- [x] 2. Results (draft)"),
         ["'1. Figures and tables, one by one' is not done, but a later step is ticked"]),
    case("paper-inline-diagram", "paper", replace("paper", "\\end{document}", "\\begin{tikzpicture}\\end{tikzpicture}\n\\end{document}"),
         ["paper.tex: a diagram is drawn inline"]),
    case("paper-comment-number-ignored", "paper", append("paper", "% not a result: 0.99\n")),
    case("undefined-reference", "latex", append("log", "LaTeX Warning: Reference `missing' on page 1 undefined on input line 4.\n\n"),
         ["undefined reference 'missing'"]),
    case("undefined-citation", "latex", append("log", "LaTeX Warning: Citation `missing' on page 1 undefined on input line 4.\n\n"),
         ["undefined citation 'missing'"]),
    case("pending-rerun", "latex", append("log", "LaTeX Warning: Label(s) may have changed. Rerun to get cross-references right.\n\n"),
         ["LaTeX asks for another run: Label(s) may have changed."]),
    case("missing-glyph", "latex", append("log", "Missing character: There is no \u2265 (U+2265) in font lmroman10-regular!\n"),
         ["the font lmroman10-regular has no ≥ (U+2265); it is not in the PDF"]),
    case("biber-error", "latex", lambda f: write(os.path.splitext(f.files["log"])[0] + ".blg",
         "[281] Utils.pm:410> ERROR - BibTeX subsystem: refs.bib, line 3, syntax error\n"), ["Biber"]),
    case("overfull-box-warning", "latex", append("log", "Overfull \\hbox (12.3pt too wide) in paragraph at lines 9--11\n[]wide\n\n"),
         notices=["overfull \\hbox 12.3 pt too wide"]),
    case("font-shape-warning", "latex", append("log", "LaTeX Font Warning: Font shape `OT1/cmr/bx/sc' undefined\n"
         "(Font)              using `OT1/cmr/bx/n' instead on input line 6.\n\n"), notices=["font shape"]),
    case("cited-note-missing", "citations", remove("note"), ["there is no note literature/notes/" + KEY + ".md"]),
    case("bibtex-key-mismatch", "citations", replace("note", "@misc{" + KEY + ",", "@misc{wrong-key,"),
         ["the BibTeX key is 'wrong-key'"]),
    case("bibtex-identifier-missing", "citations", replace("note", "  url = {https://example.invalid/synthetic}\n", ""),
         ["the BibTeX entry needs a doi field"]),
    case("bibtex-block-missing", "citations", replace("note", "```bibtex", "```text"), ["the note has no ```bibtex block"]),
    case("arxiv-identifier-allowed", "citations", replace("note", "url = {https://example.invalid/synthetic}", "eprint = {0000.00000}")),
    case("comment-citation-ignored", "citations", append("text", "% \\cite{not-a-note}\n")),
]
for gate in ("vault-guard", "vault-run"):
    CASES += [
        case("main-vault-claude-deny-missing-" + gate, gate, missing_vault_rule("main_claude", claude=True),
             ["<project>/.claude/settings.json lacks the deny rules Read(~/vault/**)"]),
        case("worktree-vault-claude-deny-missing-" + gate, gate, missing_vault_rule("tree_claude", claude=True),
             ["<worktree>/.claude/settings.json lacks the deny rules Read(~/vault/**)"]),
        case("main-vault-opencode-deny-missing-" + gate, gate, missing_vault_rule("main_opencode"),
             ["<project>/opencode.json lacks the deny rules for read ~/vault"]),
        case("worktree-narrow-allow-" + gate, gate, allow_vault(),
             ["<worktree>/opencode.json: later rules"]),
        case("hidden-paper-claude-deny-missing-" + gate, gate, missing_vault_rule("main_claude", claude=True, hidden=True),
             ["<project>/.claude/settings.json lacks the deny rules Read("]),
        case("hidden-paper-opencode-deny-missing-" + gate, gate, missing_vault_rule("tree_opencode", hidden=True),
             ["<worktree>/opencode.json lacks the deny rules for read"]),
        case("shared-bypass-warning-" + gate, gate, bypass(), notices=["<project>/.claude/settings.json sets defaultMode bypassPermissions"]),
        case("local-bypass-warning-" + gate, gate, bypass(local=True), notices=["<worktree>/.claude/settings.local.json sets defaultMode bypassPermissions"]),
        case("later-deny-restores-protection-" + gate, gate, allow_vault(restored=True)),
    ]


def diagnostics(gate, stdout, stderr):
    """Separate hard diagnostics, notices, and protocol errors without hiding extra failures."""
    errors, notices, unexpected = [], [], []
    for line in stderr.splitlines():
        if not line.strip():
            continue
        if gate == "experiment":
            if line == "check_experiment: these do not have the agreed form:":
                continue
            if line.startswith("check_experiment: warning: "):
                notices.append(line)
            elif line.startswith("  - "):
                errors.append(line[4:])
            else:
                unexpected.append(line)
        elif gate in ("claims", "citations"):
            if gate == "citations" and (line == "citations: nothing written. Fix these first:" or
                    re.match(r"^citations: wrote .+ with [0-9]+ entries$", line)):
                continue
            if line.startswith("  - "):
                errors.append(line[4:])
            else:
                unexpected.append(line)
        elif gate == "paper":
            errors.append(line)
        elif gate == "latex":
            if not re.match(r"^latexlog: [0-9]+ stop, [0-9]+ warn(?:, LaTeX errors)?$", line):
                unexpected.append(line)
        else:
            if line.startswith("vault: warning: "):
                notices.append(line)
            elif line not in ("This session may execute the plan.", "The plan declares no validators."):
                errors.append(line[len("vault: "):] if line.startswith("vault: ") else line)
    for line in stdout.splitlines():
        if not line.strip():
            continue
        if gate == "claims" and line.endswith(": every claim is backed by its notes"):
            continue
        if gate == "claims" and re.search(r" line [0-9]+: (partial:|uncertain:|uncited:)", line):
            notices.append(line)
        elif gate == "latex" and line.startswith(("stop: ", "error: ")):
            errors.append(line.split(": ", 1)[1])
        elif gate == "latex" and line.startswith(("warn: ", "note: ")):
            notices.append(line.split(": ", 1)[1])
        elif gate == "vault-run" and line == "V1: passed":
            continue
        else:
            unexpected.append(line)
    return errors, notices, unexpected


def assess(case, code, stdout, stderr):
    errors, notices, unexpected = diagnostics(case.gate, stdout, stderr)
    wanted_code = (2 if case.gate.startswith("vault-") else 1) if case.errors else 0
    issues = []
    if code != wanted_code:
        issues.append("exit {} instead of {}".format(code, wanted_code))
    for kind, actual, expected in (("hard diagnostics", errors, case.errors), ("notices", notices, case.notices)):
        if len(actual) != len(expected) or any(fragment not in line for fragment, line in zip(expected, actual)):
            issues.append("{}: expected {}; got {}".format(kind, list(expected), actual))
    if unexpected:
        issues.append("unexpected output: " + repr(unexpected))
    return issues


def run_case(case):
    with tempfile.TemporaryDirectory(prefix="research-seeded-") as root:
        fixture = Fixture(root)
        fixture.build(case.gate)
        if case.seed:
            case.seed(fixture)
        if case.gate in ("experiment", "vault-run"):
            # Known synthetic review of this fixture's bytes; direction freshness
            # has its own tests. Keep each older gate's planted fault isolated.
            sys.path.insert(0, os.path.join(ROOT, "tests"))
            from direction_fixture import checkpoint
            checkpoint(fixture.experiment)
        result = fixture.check(case.gate)
        stdout, stderr = fixture.normalize(result.stdout), fixture.normalize(result.stderr)
        issues = assess(case, result.returncode, stdout, stderr)
        if case.gate.startswith("vault-"):
            folder = os.path.join(fixture.vault, NAME)
            results = os.path.join(folder, "results")
            sessions = json.loads(read(os.path.join(folder, "sessions.json")))
            if case.errors:
                # Refusal must precede validator execution or executor registration.
                if os.path.exists(results):
                    issues.append("refused operation nevertheless wrote validator results")
                if sessions.get("executors"):
                    issues.append("refused operation nevertheless recorded an executor")
            elif case.gate == "vault-guard":
                if sessions.get("executors") != ["benchmark-executor"]:
                    issues.append("successful guard did not record the executor")
            else:
                result_path = os.path.join(results, "V1.md")
                if not os.path.isfile(result_path):
                    issues.append("successful run did not write a validator result")
                elif "**Status:** passed" not in read(result_path) or "synthetic validator fixture" not in read(result_path):
                    issues.append("validator result lacks passing status or fixture output")
        if case.gate == "citations":
            exists = os.path.isfile(fixture.files["bib"])
            if exists != (not case.errors):
                issues.append("bibliography {} despite expected {}".format(
                    "written" if exists else "missing", "refusal" if case.errors else "success"))
            elif exists and "@misc{" + KEY not in read(fixture.files["bib"]):
                issues.append("bibliography does not contain the expected entry")
        return Result(issues, result.returncode, stdout, stderr)


def main(arguments):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gate", choices=GATES, help="run one check family only")
    options = parser.parse_args(arguments)
    selected = [item for item in CASES if options.gate is None or item.gate == options.gate]
    failed = 0
    counts = collections.Counter()
    for item in selected:
        try:
            result = run_case(item)
            issues = result.issues
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            issues = ["setup or execution error: " + str(error)]
        failed += bool(issues)
        counts[item.kind] += 1
        print("{} {}/{} ({})".format("FAIL" if issues else "PASS", item.gate, item.id, item.kind))
        for issue in issues:
            print("  " + issue)
    print("{} cases: {} clean, {} seeded errors, {} warning controls, {} other controls; {} failures".format(
        len(selected), counts["clean"], counts["error"], counts["warning"], counts["control"], failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
