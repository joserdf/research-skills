#!/usr/bin/env python3
"""Start, check and build a paper made from closed experiments.

A paper is papers/<slug>/ in the project folder, a shared folder: write it
there and commit it with shared.py. With an Overleaf project, papers/<slug>/
is a git submodule that tracks the Overleaf git remote instead; commit inside
it, push only when the user says so, and record the new commit in the project
with shared.py.

    python3 <skill folder>/scripts/paper.py start <slug> --experiments <a>,<b> [--language en|pt] [--overleaf <git url>]
    python3 <skill folder>/scripts/paper.py check     (inside papers/<slug>/)
    python3 <skill folder>/scripts/paper.py build     (draft PDFs in build/)
    python3 <skill folder>/scripts/paper.py final     (paper.pdf and supplement.pdf)

start refuses an experiment that is not closed, has no report/report.tex, or
has no resolved Citations section in its PLAN.md (reopen it with
finish_experiment.py reopen, amend the plan, and finish it again). It writes
paper.tex and supplement.tex from the template of the language (given, else
the project's), STATE.md with the steps in their fixed order, CITATIONS.md,
and the folders figures/ and venue/.

check lists the problems: STATE.md (its experiments, the steps unchanged and
ticked in order), figures without their script and data, citations that no
literature note holds, and the number check. Every decimal number and every
percentage in the Abstract and the Results of paper.tex, after \\ref, \\cite,
\\label and the like are removed, must appear in the report.tex of one of the
paper's experiments. Integers are not checked. It also checks CITATIONS.md:
each plan entry with a note key is cited in paper.tex or supplement.tex or
excluded there with the user's approval, and once the Discussion or the
Introduction step is ticked, its search plan has its queries and an outcome
(a search folder, or existing notes with a rationale the user approved).

build writes references.bib from the notes and makes build/paper.pdf and
build/supplement.pdf with latexmk. It stops only on a citation without a
literature note and prints the other problems as warnings. final writes paper.pdf and supplement.pdf
only when check passes, every step is ticked, no placeholder is left,
venue/CHECKLIST.md has every item ticked, and reviews/ holds a complete review
of kind paper that covers paper.tex and supplement.tex as they are now, and,
for each of them that cites notes, its claims file (paper.claims.md,
supplement.claims.md) gives every citing sentence a verdict and none is
unsupported or from the wrong source (claimcheck.py of the harness); final
prints claimcheck's notices too (partial verdicts, [uncertain] marks and
sentences that state a fact and cite nothing) without refusing on them.
After LaTeX, build and final read each build/<name>.log with latexlog.py of
the harness and print what it lists; final also refuses while it lists an
undefined reference or citation, a pending rerun, a BibTeX or Biber error or a
missing font or character.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "..", "assets")
LANGUAGES = ["en", "pt"]
SOURCES = ["paper.tex", "supplement.tex"]
PLACEHOLDERS = ["TITLE", "AUTHORS", "KEYWORDS"]
CITATIONS = "CITATIONS.md"
EXCLUSION = re.compile(r"^- +(\S+) +(baseline|dataset|metric|software) +(.+?): +(\S.*?) +"
                       r"\(approved by the user (\d{4}-\d{2}-\d{2})\)\s*$")
QUERY = re.compile(r"(?m)^- +Query: +\S.*\(\S[^()]*\)\s*$")
OUTCOME = re.compile(r"(?m)^\*\*Outcome:\*\* +(searched|existing notes): +(\S.*?)\s*$")
APPROVED = re.compile(r"\(approved by the user \d{4}-\d{2}-\d{2}\)$")
# The step a search plan must precede, by the plan's heading.
SEARCH_PLANS = (("Introduction search plan", "6. "), ("Discussion search plan", "5. "))
SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*$")
FIELD = re.compile(r"^\*\*([A-Za-z ]+):\*\* *(.*?)\s*$", flags=re.MULTILINE)
COMMENT = re.compile(r"<!--.*?-->", flags=re.DOTALL)
STEP = re.compile(r"^- \[([ xX])\] (.+?)\s*$", flags=re.MULTILINE)
CHECK_ITEM = re.compile(r"^\s*- \[([ xX])\] +\S", flags=re.MULTILINE)
FIGURE = [".py", ".pdf", ".csv"]
GRAPHIC = re.compile(r"\\includegraphics(?:\[([^\]]*)\])?\{([^}]+)\}")
SCALING = re.compile(r"\b(?:width|height|totalheight|scale)\s*=")
# Commands whose arguments hold numbers that are not results.
NOT_RESULTS = re.compile(
    r"\\(?:ref|eqref|autoref|cref|Cref|pageref|label|cite[a-zA-Z]*|includegraphics|input|include|url|href|"
    r"hspace|vspace|setlength|addtolength|resizebox|scalebox|rule)\*?(?:\[[^\]]*\])*(?:\{[^{}]*\})*"
)
RESULTS = re.compile(r"^\\section\*?\{(?:[^}]*Result[^}]*|[^}]*Resultado[^}]*)\}\s*$", flags=re.MULTILINE)


class Refusal(Exception):
    pass


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def write(path, text):
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def harness_module(name):
    """A module of the harness: the one beside this skill, else the project's copy."""
    folders = [os.path.join(HERE, "..", "..", "harness")]
    folder = os.path.realpath(os.getcwd())
    while os.path.dirname(folder) != folder:
        folders.append(os.path.join(folder, ".agents", "skills", "harness"))
        folder = os.path.dirname(folder)
    for folder in folders:
        if os.path.isfile(os.path.join(folder, name + ".py")):
            sys.dont_write_bytecode = True  # no __pycache__ in the project's harness
            sys.path.insert(0, os.path.abspath(folder))
            try:
                return __import__(name)
            finally:
                sys.path.pop(0)
    raise Refusal("{}.py of the harness was not found beside this skill nor in .agents/skills/harness/.".format(name))


def project_folder():
    worktrees = harness_module("worktrees")
    try:
        return worktrees.project_folder()
    except worktrees.Refusal as refusal:
        raise Refusal(str(refusal))


def project_language(project):
    path = os.path.join(project, ".agents", "research.json")
    if not os.path.isfile(path):
        return "en"
    try:
        language = json.loads(read(path)).get("language", "en")
    except (ValueError, AttributeError):
        raise Refusal("{} is not a JSON object.".format(path))
    return language if language in LANGUAGES else "en"


def template(name, language):
    stem, extension = os.path.splitext(name)
    return read(os.path.join(ASSETS, stem + ("-pt" if language == "pt" else "") + extension))


def experiment_problems(project, names):
    """Why each experiment cannot feed a paper: not merged, not closed, or without a report."""
    problems = []
    for name in names:
        folder = os.path.join(project, "experiments", name)
        if not os.path.isdir(folder):
            problems.append("The experiment {} is not in experiments/ of the project folder; "
                            "only closed, merged experiments are reported.".format(name))
            continue
        readme = read(os.path.join(folder, "README.md")) if os.path.isfile(os.path.join(folder, "README.md")) else ""
        state = read(os.path.join(folder, "STATE.md")) if os.path.isfile(os.path.join(folder, "STATE.md")) else ""
        status = re.search(r"(?m)^\*\*Status:\*\* `(\w+)`", readme)
        phase = re.search(r"(?m)^\*\*Phase:\*\* `(\w+)`", state)
        if not (status and status.group(1) in ("finished", "abandoned") and phase and phase.group(1) == "closed"):
            problems.append("The experiment {} is not closed.".format(name))
        if not os.path.isfile(os.path.join(folder, "report", "report.tex")):
            problems.append("The experiment {} has no report/report.tex. Write it with the experiment-report skill first.".format(name))
    return problems


def plan_citation_problems(project, names):
    """Why the Citations of each experiment's PLAN.md cannot feed a paper (citations.py of the harness)."""
    citations = harness_module("citations")
    problems = []
    for name in names:
        folder = os.path.join(project, "experiments", name)
        plan = os.path.join(folder, "PLAN.md")
        found = (citations.plan_problems(folder, read(plan), "closed")[0] if os.path.isfile(plan)
                 else ["PLAN.md is missing."])
        if found:
            problems.append("The experiment {} has no resolved Citations in its PLAN.md ({}). Reopen it "
                            "(finish_experiment.py reopen {} --words ...), amend the plan, obtain a fresh direction "
                            "checkpoint, and finish it again.".format(name, " ".join(found), name))
    return problems


def sections(text):
    pieces = re.split(r"(?m)^## +(.+?)\s*$", text)
    return dict(zip(pieces[1::2], (COMMENT.sub("", piece).strip() for piece in pieces[2::2])))


def citation_problems(project, names, state):
    """CITATIONS.md: plan entries cited or excluded, and the search plans of the ticked steps."""
    if not os.path.isfile(CITATIONS):
        return ["{} is missing. Copy it from the paper skill's assets/ and fill it in.".format(CITATIONS)]
    citations = harness_module("citations")
    found = sections(read(CITATIONS))
    problems = []
    entities = {}
    for name in names:
        plan = os.path.join(project, "experiments", name, "PLAN.md")
        if os.path.isfile(plan):
            entities[name] = citations.plan_entities(read(plan))[0]
    excluded = set()
    lines = [line.strip() for line in found.get("Exclusions", "").splitlines() if line.strip()]
    if lines and lines != ["None."]:
        for line in lines:
            match = EXCLUSION.match(line)
            if not match:
                problems.append("{}: Exclusions: '{}' must read '- <experiment> <type> <name>: <why> (approved by "
                                "the user YYYY-MM-DD)'.".format(CITATIONS, line[:70]))
                continue
            experiment, kind, entity = match.group(1), match.group(2), match.group(3)
            if not any(item["type"] == kind and item["name"].lower() == entity.lower()
                       for item in entities.get(experiment, [])):
                problems.append("{}: Exclusions: {} {} is not in the Citations of the experiment {}.".format(
                    CITATIONS, kind, entity, experiment))
            excluded.add((experiment, kind, entity.lower()))
    cited = set()
    for source in SOURCES:
        if os.path.isfile(source):
            cited.update(citations.cited_keys(uncommented(read(source))))
    for name, items in entities.items():
        for item in items:
            if item["key"] and item["key"] not in cited and (name, item["type"], item["name"].lower()) not in excluded:
                problems.append("The {} {} of the experiment {} ({}) is cited in neither paper.tex nor supplement.tex. "
                                "Cite it, or exclude it in {} with the user's approval.".format(
                                    item["type"], item["name"], name, item["key"], CITATIONS))
    ticked = [step[1] for step in steps_of(state) if step[0] != " "]
    for heading, step in SEARCH_PLANS:
        if not any(name.startswith(step) for name in ticked):
            continue
        text = found.get(heading, "")
        outcomes = OUTCOME.findall(text)
        if not QUERY.search(text) or len(outcomes) != 1:
            problems.append("{}: the {} needs its queries ('- Query: <query> (<databases>)') and one outcome line "
                            "before step {} is ticked.".format(CITATIONS, heading, step.strip(". ")))
            continue
        kind, value = outcomes[0]
        if kind == "searched" and not os.path.isdir(os.path.join(project, value.strip("`/"))):
            problems.append("{}: the {} names the search {}, which is not a folder of the project.".format(
                CITATIONS, heading, value))
        elif kind == "existing notes" and not APPROVED.search(value):
            problems.append("{}: the {} rests on existing notes without the user's approval: '(approved by the user "
                            "YYYY-MM-DD)'.".format(CITATIONS, heading))
    return problems


def git(folder, *arguments):
    result = subprocess.run(["git", "-C", folder] + list(arguments), stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, universal_newlines=True)
    return result.returncode == 0, result.stdout.strip()


def start(slug, experiments, language=None, overleaf=None):
    if not SLUG.match(slug):
        raise Refusal("The slug may hold lowercase letters, digits and single hyphens only.")
    project = project_folder()
    names = [name.strip() for name in experiments.split(",") if name.strip()]
    if not names:
        raise Refusal("Name at least one experiment with --experiments.")
    problems = experiment_problems(project, names)
    problems += plan_citation_problems(project, [name for name in names
                                                 if os.path.isdir(os.path.join(project, "experiments", name))])
    if problems:
        raise Refusal(" ".join(problems))
    folder = os.path.join(project, "papers", slug)
    if os.path.exists(folder):
        raise Refusal("papers/{} exists already.".format(slug))
    language = language or project_language(project)
    if overleaf:
        added, output = git(project, "submodule", "add", "--quiet", overleaf, os.path.join("papers", slug))
        if not added:
            raise Refusal("git could not add the Overleaf project as a submodule:\n" + output)
    for name in ("figures", "venue", "reviews"):
        os.makedirs(os.path.join(folder, name), exist_ok=True)
    for name in SOURCES:
        write(os.path.join(folder, name), template(name, language))
    write(os.path.join(folder, CITATIONS), read(os.path.join(ASSETS, CITATIONS)))
    state = read(os.path.join(ASSETS, "STATE.md")).replace("EXPERIMENTS", ", ".join(names), 1)
    write(os.path.join(folder, "STATE.md"), state.replace("LANGUAGE", language, 1))
    if overleaf:
        git(folder, "add", "-A")
        committed, output = git(folder, "commit", "--quiet", "-m", "Start the paper " + slug)
        if not committed:
            raise Refusal("git could not commit in papers/{}:\n{}".format(slug, output))
    return folder


def state_fields(state):
    return dict(FIELD.findall(COMMENT.sub("", state)))


def steps_of(text):
    return STEP.findall(COMMENT.sub("", text))


def state_problems(state, project, template_path=None):
    """The problems of a STATE.md against its template (the paper's, or the one at template_path)."""
    problems = []
    fields = state_fields(state)
    names = [name.strip() for name in fields.get("Experiments", "").split(",") if name.strip()]
    if not names or names == ["EXPERIMENTS"]:
        problems.append("STATE.md: the Experiments line must name the paper's experiments.")
    else:
        problems += ["STATE.md: " + problem for problem in experiment_problems(project, names)]
    if fields.get("Language") not in LANGUAGES:
        problems.append("STATE.md: the Language line must read en or pt.")
    if fields.get("Voice") not in ("yes", "no", "not asked"):
        problems.append("STATE.md: the Voice line must read yes, no or not asked.")
    if fields.get("Figure style") not in ("yes", "no", "not asked"):
        problems.append("STATE.md: the Figure style line must read yes, no or not asked.")
    found = steps_of(state)
    expected = [step[1] for step in steps_of(read(template_path or os.path.join(ASSETS, "STATE.md")))]
    if [step[1] for step in found] != expected:
        problems.append("STATE.md: the steps must be exactly those of the template, in their order.")
    else:
        ticks = [step[0] != " " for step in found]
        if ticks != sorted(ticks, reverse=True):
            first = ticks.index(False)
            problems.append("STATE.md: '{}' is not done, but a later step is ticked. "
                            "The steps are done in order.".format(expected[first]))
    return problems, names


def figure_problems(sources=SOURCES):
    names = os.listdir("figures") if os.path.isdir("figures") else []
    planned = set(name[: -len(".plan.md")] for name in names if name.endswith(".plan.md"))
    problems = []
    for stem in sorted(set(os.path.splitext(name)[0] for name in names if os.path.splitext(name)[1] in FIGURE)):
        missing = [stem + extension for extension in FIGURE if stem + extension not in names]
        if missing and stem not in planned:
            problems.append("figures/: the figure '{}' lacks {}.".format(stem, " and ".join(missing)))
    for name in sources:
        if os.path.isfile(name) and "\\begin{tikzpicture}" in uncommented(read(name)):
            problems.append("{}: a diagram is drawn inline. Draw it as figures/<name>.tex, a standalone file "
                            "(figcritic.py plan figures/<name> --kind diagram), and include its PDF.".format(name))
    return problems


def included(sources=SOURCES, skip=None):
    """The figures the sources include, as paths from their folder, and the scaled ones.

    skip, a compiled pattern, removes spans that include graphics which are not figures (a poster's logos)."""
    paths, scaled = [], []
    for source in sources:
        text = uncommented(read(source)) if os.path.isfile(source) else ""
        text = skip.sub("", text) if skip else text
        for options, name in GRAPHIC.findall(text):
            path = os.path.normpath(name if os.path.dirname(name) else os.path.join("figures", name))
            path = path if os.path.splitext(path)[1] else path + ".pdf"
            if path not in paths:
                paths.append(path)
            if SCALING.search(options):
                scaled.append("{}: the figure {} is scaled ({}). Include it at its own size: draw it at the "
                              "width it is printed.".format(source, name, options))
    return paths, scaled


def uncommented(text):
    return re.sub(r"(?<!\\)%.*", "", text)


def numbers_in(text, language):
    """The decimal numbers and percentages of a LaTeX text, as strings with a dot for the decimal mark."""
    text = NOT_RESULTS.sub(" ", uncommented(text)).replace("{,}", ",").replace("{.}", ".")
    mark = "," if language == "pt" else "."
    pattern = r"(?<![\w.,])(\d+(?:{0}\d+)?)(?=\s*\\?%)|(?<![\w.,])(\d+{0}\d+)(?![\w])".format(re.escape(mark))
    found = []
    for percent, decimal in re.findall(pattern, text):
        found.append((percent or decimal).replace(",", "."))
    return found


def checked_text(paper):
    """The Abstract and the Results of the paper, without comments."""
    body = uncommented(paper)
    parts = re.findall(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", body, flags=re.DOTALL)
    results = RESULTS.search(body)
    if results:
        rest = body[results.end():]
        end = re.search(r"^\\(?:section|appendix|bibliography|end\{document\})", rest, flags=re.MULTILINE)
        parts.append(rest[: end.start()] if end else rest)
    return "\n".join(parts), results is not None


def language_of(text):
    """pt for a LaTeX text set in Portuguese with babel, else en."""
    return "pt" if re.search(r"\\usepackage\[[^\]]*brazilian[^\]]*\]\{babel\}", text) else "en"


def number_problems(paper, project, names, language):
    text, has_results = checked_text(paper)
    problems = [] if has_results else ["paper.tex: there is no Results section (\\section{Results} or \\section{Resultados})."]
    known = set()
    for name in names:
        path = os.path.join(project, "experiments", name, "report", "report.tex")
        if os.path.isfile(path):
            report = read(path)
            known.update(numbers_in(report, language_of(report)))
    unmatched = []
    for number in numbers_in(text, language):
        if number not in known and number not in unmatched:
            unmatched.append(number)
    if unmatched:
        problems.append("paper.tex: these numbers of the Abstract and the Results are in no report of the paper's "
                        "experiments: {}. Quote each as its report gives it, or add it to the report first.".format(
                            ", ".join(unmatched)))
    return problems


def bibliography(project, sources=SOURCES):
    """The text of references.bib for the citations of the sources, and the problems that stop it."""
    citations = harness_module("citations")
    keys = []
    for name in sources:
        if os.path.isfile(name):
            keys += [key for key in citations.cited_keys(uncommented(read(name))) if key not in keys]
    if not keys:
        return "", []
    roots = [project] + [root for root in citations.checkout_roots(os.getcwd()) if root != project]
    return citations.bibliography(keys, citations.notes_folders(roots))


def locate():
    folder = os.path.realpath(os.getcwd())
    if os.path.basename(os.path.dirname(folder)) != "papers" or not os.path.isfile("STATE.md"):
        raise Refusal("Call this from inside a paper folder, papers/<slug>/.")
    return os.path.dirname(os.path.dirname(folder))


def check():
    project = locate()
    state = read("STATE.md")
    problems, names = state_problems(state, project)
    problems += ["STATE.md: " + problem for problem in plan_citation_problems(project, names)]
    problems += citation_problems(project, names, state)
    problems += figure_problems()
    problems += bibliography(project)[1]
    if os.path.isfile("paper.tex"):
        language = state_fields(state).get("Language", "en")
        problems += number_problems(read("paper.tex"), project, names, language)
    else:
        problems.append("paper.tex is missing.")
    return problems


def final_problems():
    problems = []
    if any(step[0] == " " for step in steps_of(read("STATE.md"))):
        problems.append("STATE.md: not every step is ticked.")
    for name in SOURCES:
        text = read(name) if os.path.isfile(name) else ""
        left = [word for word in PLACEHOLDERS if re.search(r"\b" + word + r"\b", uncommented(text))]
        if left:
            problems.append("{} still holds: {}.".format(name, ", ".join(left)))
    checklist = os.path.join("venue", "CHECKLIST.md")
    items = CHECK_ITEM.findall(read(checklist)) if os.path.isfile(checklist) else []
    if not items:
        problems.append("venue/CHECKLIST.md is missing or has no '- [ ]' items. Write it from the venue's guidelines.")
    elif " " in items:
        problems.append("venue/CHECKLIST.md: {} of {} items are not ticked.".format(items.count(" "), len(items)))
    reviews = harness_module("reviews")
    if not reviews.covering(".", "paper", SOURCES):
        problems.append("There is no complete review of kind paper in reviews/ that covers paper.tex and supplement.tex "
                        "as they are now. Review with the review skill and seal it: reviews.py seal reviews/<review>.md "
                        "paper.tex supplement.tex.")
    claimcheck = harness_module("claimcheck")
    for name in SOURCES:
        if os.path.isfile(name):
            found, notices = claimcheck.review(name)
            problems += found
            for notice in notices:  # partial verdicts, [uncertain] marks and uncited sentences: never a refusal
                print(notice)
    paths, scaled = included()
    problems += scaled + harness_module("figcritic").problems(paths)
    return problems


def latex(name, latexlog):
    """(errors, log problems) of one latexmk run; errors stop every build, log problems only the final one."""
    command = ["latexmk", "-pdf", "-interaction=nonstopmode", "-halt-on-error", "-outdir=build", name]
    environment = dict(os.environ, max_print_line="10000")  # unwrapped log lines, for latexlog
    result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=environment)
    log = os.path.join("build", os.path.splitext(name)[0] + ".log")
    if result.returncode != 0:
        return ["LaTeX stopped on {}:".format(name)] + ["  " + line for line in latexlog.errors(log)], []
    for line in latexlog.warnings(log):
        print("paper: warning: {}: {}".format(name, line), file=sys.stderr)
    return [], ["{} (LaTeX log): {}".format(name, line) for line in latexlog.problems(log)]


def build(final=False):
    project = locate()
    references, missing = bibliography(project)
    problems = check() + (final_problems() if final else [])
    # A draft stops only where LaTeX would: on citations without an entry. The rest is told.
    stopping = problems if final else missing
    if stopping:
        raise Refusal("not built. Fix these first:\n  - " + "\n  - ".join(stopping))
    for problem in problems:
        print("paper: warning: " + problem, file=sys.stderr)
    if references:
        write("references.bib", references)
    elif os.path.exists("references.bib"):
        os.remove("references.bib")
    if shutil.which("latexmk") is None:
        raise Refusal("latexmk is not installed.")
    latexlog = harness_module("latexlog")
    errors, logged = [], []
    for name in SOURCES:
        failed, listed = latex(name, latexlog)
        errors += failed
        logged += listed
    if errors:
        raise Refusal("\n".join(errors))
    if logged and final:
        raise Refusal("not final. Fix these first:\n  - " + "\n  - ".join(logged))
    for line in logged:
        print("paper: warning (final refuses it): " + line, file=sys.stderr)
    if not final:
        print("paper: wrote build/paper.pdf and build/supplement.pdf (drafts).", file=sys.stderr)
        return 0
    for name in SOURCES:
        pdf = os.path.splitext(name)[0] + ".pdf"
        shutil.copyfile(os.path.join("build", pdf), pdf)
    print("paper: wrote paper.pdf and supplement.pdf", file=sys.stderr)
    return 0


def main():
    parser = argparse.ArgumentParser(description="Start, check and build a paper made from closed experiments.")
    commands = parser.add_subparsers(dest="command")
    starting = commands.add_parser("start", help="start papers/<slug>/ in the project folder")
    starting.add_argument("slug")
    starting.add_argument("--experiments", required=True, help="the closed experiments, comma-separated")
    starting.add_argument("--language", choices=LANGUAGES)
    starting.add_argument("--overleaf", help="the git URL of an Overleaf project, added as a submodule")
    for name in ("check", "build", "final"):
        commands.add_parser(name)
    options = parser.parse_args()
    if not options.command:
        parser.error("choose a command: start, check, build or final")
    try:
        if options.command == "start":
            print(start(options.slug, options.experiments, options.language, options.overleaf))
            return 0
        if options.command == "check":
            problems = check()
            for problem in problems:
                print(problem, file=sys.stderr)
            return 1 if problems else 0
        return build(final=options.command == "final")
    except Refusal as refusal:
        print("paper: {}".format(refusal), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
