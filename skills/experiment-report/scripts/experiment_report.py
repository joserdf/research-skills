#!/usr/bin/env python3
"""Start and build the report of an experiment.

Call it from inside an experiment folder:

    python3 <skill folder>/scripts/experiment_report.py start [--language en|pt]
    python3 <skill folder>/scripts/experiment_report.py build
    python3 <skill folder>/scripts/experiment_report.py final

start copies the template to report/report.tex and fills in the project, the
experiment and the date. The template's language is the one given, else the
project's (`"language"` in .agents/research.json, which research-setup
writes), else English. build checks report/report.tex against the template
whose preamble it has, writes report/references.bib from the literature notes
of the papers that report.tex cites (citations.py of the harness), and then
makes the draft report/build/report.pdf with latexmk. final does the same and
then writes report/report.pdf, the PDF for the reader, but only when reviews/
of the experiment holds a complete review of kind report whose Covers line
matches report/report.tex as it is now (reviews.py of the harness), and, when
the report cites notes, report/report.claims.md gives every citing sentence a
verdict and none is unsupported or from the wrong source (claimcheck.py); final
prints claimcheck's notices too (partial verdicts, [uncertain] marks and
sentences that state a fact and cite nothing) without refusing on them.
final also requires a current direction checkpoint and user decision (or an
explicit still-current legacy closure exemption); drafts remain available.
After LaTeX, both read report/build/report.log with latexlog.py of the
harness and print what it lists; final also refuses while it lists an
undefined reference or citation, a pending rerun, a BibTeX error or a missing
font or character.
"""

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "..", "assets")
BIBLIOGRAPHY = "\\IfFileExists{references.bib}{\\bibliographystyle{unsrturl}\\bibliography{references}}{}"
TEMPLATES = {"en": os.path.join(ASSETS, "report.tex"), "pt": os.path.join(ASSETS, "report-pt.tex")}
PLACEHOLDERS = ["TITLE", "PROJECT", "EXPERIMENT", "AGENT", "MODEL", "DATE"]
MONTHS = {
    "en": [
        "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December",
    ],
    "pt": [
        "janeiro", "fevereiro", "março", "abril", "maio", "junho",
        "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
    ],
}
DATE = {"en": "{day} {month} {year}", "pt": "{day} de {month} de {year}"}
RUN_ID = re.compile(r"\d{4}-\d{2}-\d{2}T\d{6}Z-[a-z0-9]+(?:-[a-z0-9]+)*")
SECTION = re.compile(r"^\\section\{(.+)\}\s*$", flags=re.MULTILINE)
AUTHOR = {
    "en": (re.compile(r"Author: \S.*? \$\\cdot\$ Model: \S"), "Author: <agent> $\\cdot$ Model: <model>"),
    "pt": (re.compile(r"Autor: \S.*? \$\\cdot\$ Modelo: \S"), "Autor: <agent> $\\cdot$ Modelo: <model>"),
}


class Refusal(Exception):
    pass


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def project_name(folder):
    """The name of the project folder, also when the folder given is a worktree of it."""
    command = ("git", "-C", folder, "worktree", "list", "--porcelain")
    try:
        listing = subprocess.check_output(command, stderr=subprocess.DEVNULL).decode("utf-8")
        folder = listing.splitlines()[0][len("worktree ") :]
    except (subprocess.CalledProcessError, OSError, IndexError):
        pass
    return os.path.basename(folder)


def locate():
    experiment_folder = os.path.realpath(os.getcwd())
    experiments = os.path.dirname(experiment_folder)
    if os.path.basename(experiments) != "experiments":
        raise Refusal("Call this from inside an experiment folder, experiments/<name>/.")
    return project_name(os.path.dirname(experiments)), os.path.basename(experiment_folder)


def in_typewriter(name):
    return "\\texttt{" + re.sub(r"([_#%&$])", r"\\\1", name) + "}"


def project_language(start_folder):
    """The language in .agents/research.json of the project, looked up from a folder upwards."""
    folder = os.path.realpath(start_folder)
    while True:
        path = os.path.join(folder, ".agents", "research.json")
        if os.path.isfile(path):
            try:
                language = json.loads(read(path)).get("language", "en")
            except (ValueError, AttributeError):
                raise Refusal("{} is not a JSON object.".format(path))
            if language not in TEMPLATES:
                raise Refusal("{} sets the language {!r}; it must be one of: {}.".format(
                    path, language, ", ".join(sorted(TEMPLATES))))
            return language
        parent = os.path.dirname(folder)
        if parent == folder:
            return "en"
        folder = parent


def template_of(text):
    """The language whose template has the same preamble as the text, or None."""
    for language, path in sorted(TEMPLATES.items()):
        if preamble(text) == preamble(read(path)):
            return language
    return None


def start(language=None):
    project, experiment = locate()
    if os.path.exists("report/report.tex"):
        raise Refusal("report/report.tex already exists.")
    language = language or project_language(os.getcwd())
    today = datetime.date.today()
    date = DATE[language].format(day=today.day, month=MONTHS[language][today.month - 1], year=today.year)
    text = read(TEMPLATES[language])
    text = text.replace("\\texttt{PROJECT}", in_typewriter(project))
    text = text.replace("\\texttt{EXPERIMENT}", in_typewriter(experiment))
    text = text.replace("\\date{DATE}", "\\date{" + date + "}")
    os.makedirs("report", exist_ok=True)
    with open("report/report.tex", "w", encoding="utf-8") as handle:
        handle.write(text)
    print("report: wrote report/report.tex", file=sys.stderr)
    return 0


def preamble(text):
    lines = text.split("\\title{", 1)[0].splitlines()
    return [line.rstrip() for line in lines]


def section_problems(body, expected):
    found = SECTION.findall(body)
    if found != expected:
        return [
            "The sections must be exactly these, in this order: {}. Found: {}.".format(
                "; ".join(expected), "; ".join(found) or "none"
            )
        ]
    problems = []
    summary = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", body, flags=re.DOTALL)
    if summary is None or not summary.group(1).strip():
        problems.append("The summary, which is the abstract, is empty.")
    pieces = SECTION.split(body)[1:]
    for name, content in zip(pieces[0::2], pieces[1::2]):
        content = content.replace("\\appendix", "").replace("\\end{document}", "").replace(BIBLIOGRAPHY, "")
        if not content.strip():
            problems.append("The section '{}' is empty.".format(name))
    return problems


def float_problems(body):
    problems = []
    for kind in ("figure", "table"):
        blocks = re.findall(r"\\begin\{%s\*?\}(.*?)\\end\{%s\*?\}" % (kind, kind), body, flags=re.DOTALL)
        for number, block in enumerate(blocks, 1):
            if "\\caption" not in block:
                problems.append("{} {} has no \\caption.".format(kind.capitalize(), number))
    return problems


GRAPHIC = re.compile(r"\\includegraphics(?:\[([^\]]*)\])?\{([^}]+)\}")
SCALING = re.compile(r"\b(?:width|height|totalheight|scale)\s*=")


def included(body):
    """The figures the report includes, as paths from the experiment folder."""
    paths = []
    for _, name in GRAPHIC.findall(body):
        path = os.path.normpath(os.path.join("report", name))
        paths.append(path if os.path.splitext(path)[1] else path + ".pdf")
    return paths


def graphic_problems(body):
    problems = []
    for options, name in GRAPHIC.findall(body):
        if SCALING.search(options):
            problems.append("The figure {} is scaled ({}). Include it at its own size: draw it at the width it "
                            "is printed.".format(name, options))
    for path in included(body):
        stem = os.path.splitext(path)[0]
        if os.path.dirname(path) != "figures":
            problems.append("The figure {} is not in the figures/ folder of the experiment.".format(path))
        elif not os.path.isfile(path):
            problems.append("The figure {} does not exist.".format(path))
        elif not os.path.isfile(stem + ".plan.md"):
            for needed in (stem + ".py", stem + ".csv"):
                if not os.path.isfile(needed):
                    problems.append("The figure {} lacks {} beside it, or a plan, {}.plan.md, if it is not a "
                                    "plot.".format(path, os.path.basename(needed), os.path.basename(stem)))
    if "\\begin{tikzpicture}" in body:
        problems.append("The report draws a diagram inline. Draw it as figures/<name>.tex, a standalone file "
                        "(figcritic.py plan figures/<name> --kind diagram), and include its PDF.")
    return problems


def run_problems(body):
    recorded = []
    if os.path.isdir("runs"):
        recorded = sorted(name for name in os.listdir("runs") if os.path.isfile(os.path.join("runs", name, "run.json")))
    named = set(RUN_ID.findall(body))
    problems = ["The run {} is not named in the report.".format(run) for run in recorded if run not in named]
    problems += ["The report names the run {}, which does not exist.".format(run) for run in sorted(named - set(recorded))]
    return problems


def harness_module(name):
    """A module of the harness: the one beside this skill, else the project's copy."""
    folders = [os.path.join(HERE, "..", "..", "harness")]
    experiments = os.path.dirname(os.path.realpath(os.getcwd()))
    folders.append(os.path.join(os.path.dirname(experiments), ".agents", "skills", "harness"))
    for folder in folders:
        if os.path.isfile(os.path.join(folder, name + ".py")):
            sys.dont_write_bytecode = True  # no __pycache__ in the project's harness
            sys.path.insert(0, os.path.abspath(folder))
            try:
                return __import__(name)
            finally:
                sys.path.pop(0)
    raise Refusal("{}.py of the harness was not found beside this skill nor in .agents/skills/harness/.".format(name))


def citations_module():
    return harness_module("citations")


def review_problems():
    """Why report/report.pdf cannot be written yet: no complete report review that covers report.tex as it is."""
    reviews = harness_module("reviews")
    if reviews.covering(".", "report", ["report/report.tex"]):
        return []
    return [
        "There is no complete review of kind report in reviews/ that covers report/report.tex as it is now. "
        "Review the report with the review skill, decide every finding, apply the accepted ones, and seal "
        "the review: reviews.py seal reviews/<review>.md report/report.tex. Any later edit needs a new review."
    ]


def bibliography(body):
    """The text of report/references.bib for the citations of the report, and the problems that stop it."""
    citations = citations_module()
    keys = citations.cited_keys(body)
    if not keys:
        return "", []
    problems = []
    if "\\bibliography{references}" not in body:
        problems.append("The report cites papers but has no bibliography. Put this line before \\appendix: "
                        + BIBLIOGRAPHY)
    project = os.path.dirname(os.path.dirname(os.path.realpath(os.getcwd())))
    roots = [project] + [root for root in citations.checkout_roots(os.getcwd()) if root != project]
    text, found = citations.bibliography(keys, citations.notes_folders(roots))
    return text, problems + found


def find_problems(text, template, language="en"):
    problems = []
    if "\\title{" not in text or "\\begin{document}" not in text:
        return ["The report has no \\title or no \\begin{document}."]
    if preamble(text) != preamble(template):
        problems.append("The preamble differs from the template's. Restore the lines above \\title.")
    title_block = text.split("\\title{", 1)[1].split("\\begin{document}", 1)[0]
    left = [word for word in PLACEHOLDERS if re.search(r"\b" + word + r"\b", title_block)]
    if left:
        problems.append("The title block still holds: {}.".format(", ".join(left)))
    author, form = AUTHOR[language]
    if not author.search(title_block):
        problems.append("The author line must read: {}.".format(form))
    body = re.sub(r"(?<!\\)%.*", "", text)
    problems += section_problems(body, SECTION.findall(template))
    problems += float_problems(body)
    problems += graphic_problems(body)
    problems += run_problems(body)
    problems += bibliography(body)[1]
    return problems


def warn_figure_rng():
    if not os.path.isdir("figures"):
        return
    files = {}
    for name in sorted(os.listdir("figures")):
        if name.endswith(".csv"):
            path = os.path.join("figures", name)
            if os.path.isfile(path) and os.path.getsize(path) >= 23:
                files[name] = {"bytes": os.path.getsize(path)}
    if not files:
        return
    script = os.path.normpath(
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "harness", "output_checks.py")
    )
    if not os.path.isfile(script):
        return
    payload = json.dumps({"folder": os.path.realpath("figures"), "outputs": files, "command": []})
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    candidates = (
        [["uv", "run", "--offline", "--no-config", "--no-project", "--script", script],
         ["uv", "run", "--no-config", "--no-project", "--script", script]]
        if shutil.which("uv") else [[sys.executable, "-B", script]]
    )
    for args in candidates:
        try:
            result = subprocess.run(
                args, input=payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=env
            )
        except OSError:
            continue
        if result.returncode == 0:
            try:
                rng_files = (json.loads(result.stdout).get("rng") or {}).get("files") or {}
            except ValueError:
                return
            for name, report in sorted(rng_files.items()):
                matches = (report or {}).get("matches") or []
                if matches:
                    hit = matches[0]
                    print(
                        "report: warning: RNG match in figures/{}, {!r}, {} values, {} seed {}".format(
                            name, hit["series"], hit["count"], hit["generator"], hit["seed"]
                        ),
                        file=sys.stderr,
                    )
            return


def build(final=False):
    locate()
    if not os.path.isfile("report/report.tex"):
        raise Refusal("There is no report/report.tex. Run start first.")
    text = read("report/report.tex")
    language = template_of(text) or project_language(os.getcwd())
    problems = find_problems(text, read(TEMPLATES[language]), language)
    if final:
        direction = harness_module("direction")
        try:
            direction.require(os.getcwd())
        except (OSError, ValueError, direction.worktrees.Refusal) as error:
            problems.append("direction: " + str(error))
        problems += review_problems()
        found, notices = harness_module("claimcheck").review("report/report.tex")
        problems += found
        for notice in notices:  # partial verdicts, [uncertain] marks and uncited sentences: to know, not to stop
            print(notice)
        problems += harness_module("figcritic").problems(included(re.sub(r"(?<!\\)%.*", "", text)))
    if problems:
        print("report: not built. Fix these first:", file=sys.stderr)
        for problem in problems:
            print("  - " + problem, file=sys.stderr)
        return 1
    warn_figure_rng()
    references = bibliography(re.sub(r"(?<!\\)%.*", "", text))[0]
    if references:
        with open("report/references.bib", "w", encoding="utf-8") as handle:
            handle.write(references)
    elif os.path.exists("report/references.bib"):
        os.remove("report/references.bib")
    if shutil.which("latexmk") is None:
        raise Refusal("latexmk is not installed.")
    latexlog = harness_module("latexlog")
    command = ["latexmk", "-pdf", "-interaction=nonstopmode", "-halt-on-error", "-outdir=build", "report.tex"]
    environment = dict(os.environ, max_print_line="10000")  # unwrapped log lines, for latexlog
    result = subprocess.run(command, cwd="report", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            env=environment)
    log = "report/build/report.log"
    if result.returncode != 0:
        print("report: LaTeX stopped with an error. From {}:".format(log), file=sys.stderr)
        for line in latexlog.errors(log):
            print("  " + line, file=sys.stderr)
        return 1
    stops = latexlog.problems(log)
    for line in latexlog.warnings(log):
        print("report: warning: " + line, file=sys.stderr)
    if stops and final:
        print("report: not final. The LaTeX log ({}) lists:".format(log), file=sys.stderr)
        for line in stops:
            print("  - " + line, file=sys.stderr)
        return 1
    for line in stops:
        print("report: warning (final refuses it): " + line, file=sys.stderr)
    if not final:
        print("report: wrote the draft report/build/report.pdf. After the review, final writes report/report.pdf.",
              file=sys.stderr)
        return 0
    shutil.copyfile("report/build/report.pdf", "report/report.pdf")
    print("report: wrote report/report.pdf", file=sys.stderr)
    return 0


def main():
    parser = argparse.ArgumentParser(description="Start and build the report of an experiment.")
    parser.add_argument("action", choices=["start", "build", "final"])
    parser.add_argument("--language", choices=sorted(TEMPLATES), help="for start: the template's language")
    options = parser.parse_args()
    try:
        if options.action == "start":
            return start(options.language)
        return build(final=options.action == "final")
    except Refusal as refusal:
        print("report: {}".format(refusal), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
