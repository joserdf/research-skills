#!/usr/bin/env python3
"""Start, check, build and critique a poster made from closed experiments.

A poster is posters/<slug>/ in the project folder, a shared folder: write it
there and commit it with shared.py.

    python3 <skill folder>/scripts/poster.py start <slug> --experiments <a>,<b> [--language en|pt]
    python3 <skill folder>/scripts/poster.py check    (inside posters/<slug>/)
    python3 <skill folder>/scripts/poster.py build    (the draft build/poster.pdf)
    python3 <skill folder>/scripts/poster.py round (--profile FILE | --baseline) [--more WORDS]
    python3 <skill folder>/scripts/poster.py final    (poster.pdf)

start refuses an experiment that is not closed or has no report/report.tex. It
copies the gemini theme (vendor/gemini, MIT) into theme/, and writes
poster.tex from the template of the language (given, else the project's),
STATE.md with the steps in their fixed order, CHECKLIST.md, and the folders
figures/ and reviews/.

check lists the problems: STATE.md (its experiments, the steps unchanged and
ticked in order), figures without their script and data (or their plan),
TikZ drawn inline, citations that no literature note holds, and the number
check: every decimal number and every percentage of the title and the body of
poster.tex, after \\ref, \\cite, \\includegraphics, lengths (12pt, 0.3\\paperwidth)
and the like are removed, must appear in the report.tex of one of the
poster's experiments. Integers are not checked.

build writes references.bib from the notes and makes build/poster.pdf with
latexmk and LuaLaTeX (the theme needs fontspec and the Raleway and Lato
fonts). It stops only on a citation without a note; it prints the other
problems as warnings, with what latexlog.py of the harness finds in the log,
and warns when the PDF is over 50 MB.

round measures build/poster.pdf and adds a critic round to poster.critique.md
(figcritic.py poster of the harness), against the poster profile or the
baseline type floors.

final writes poster.pdf only when check passes, every step is ticked, no
placeholder is left, CHECKLIST.md is all ticked, reviews/ holds a complete
review of kind poster that covers poster.tex as it is now, poster.claims.md
gives every sentence that cites a note a verdict and none is unsupported
(claimcheck.py), every included figure is unscaled and passes its critique,
the LaTeX log lists no undefined reference or citation, pending rerun,
bibliography error or missing font or character, and the last round of
poster.critique.md is of build/poster.pdf as built, judged by a critic, with
no open finding.
"""

import argparse
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "..", "assets")
THEME = os.path.join(HERE, "..", "vendor", "gemini")
THEME_FILES = ["beamerthemegemini.sty", "beamercolorthemegemini.sty", "LICENSE.md"]
SOURCES = ["poster.tex"]
PLACEHOLDERS = ["TITLE", "AUTHORS", "INSTITUTE", "FOOTER", "QUESTION", "METHODS", "RESULTS", "MESSAGE"]
CRITIQUE = "poster.critique.md"
PDF = os.path.join("build", "poster.pdf")
LARGE_MB = 50
# Lengths hold numbers that are not results: 12pt, 2.5 cm, 0.3\paperwidth, 0.9\linewidth.
LENGTH = re.compile(r"\d*[.,]?\d+\s*(?:(?:pt|mm|cm|in|ex|em|bp|pc|dd|sp)\b|\\[A-Za-z]*(?:width|height|sep|size|skip)\b)")
TITLE = re.compile(r"\\title(?:\[[^\]]*\])?\{([^{}]*)\}")
# The user's logo files, scaled to the title's height: facts, not figures to plan or critique.
LOGO = re.compile(r"\\logo(?:left|right)\{\\includegraphics(?:\[[^\]]*\])?\{[^}]+\}\}")


def paper_module():
    """The paper skill's paper.py, beside this skill: posters reuse its checks."""
    folder = os.path.join(HERE, "..", "..", "paper", "scripts")
    if not os.path.isfile(os.path.join(folder, "paper.py")):
        print("poster: the paper skill was not found beside this skill ({}).".format(os.path.abspath(folder)),
              file=sys.stderr)
        sys.exit(2)
    sys.dont_write_bytecode = True
    sys.path.insert(0, os.path.abspath(folder))
    try:
        return __import__("paper")
    finally:
        sys.path.pop(0)


paper = paper_module()
Refusal = paper.Refusal
read, write, uncommented = paper.read, paper.write, paper.uncommented


def start(slug, experiments, language=None):
    if not paper.SLUG.match(slug):
        raise Refusal("The slug may hold lowercase letters, digits and single hyphens only.")
    project = paper.project_folder()
    names = [name.strip() for name in experiments.split(",") if name.strip()]
    if not names:
        raise Refusal("Name at least one experiment with --experiments.")
    problems = paper.experiment_problems(project, names)
    if problems:
        raise Refusal(" ".join(problems))
    folder = os.path.join(project, "posters", slug)
    if os.path.exists(folder):
        raise Refusal("posters/{} exists already.".format(slug))
    language = language or paper.project_language(project)
    for name in ("figures", "reviews", "theme"):
        os.makedirs(os.path.join(folder, name), exist_ok=True)
    for name in THEME_FILES:
        shutil.copyfile(os.path.join(THEME, name), os.path.join(folder, "theme", name))
    write(os.path.join(folder, "poster.tex"), read(os.path.join(ASSETS, "poster-pt.tex" if language == "pt" else "poster.tex")))
    write(os.path.join(folder, "CHECKLIST.md"), read(os.path.join(ASSETS, "CHECKLIST.md")))
    state = read(os.path.join(ASSETS, "STATE.md")).replace("EXPERIMENTS", ", ".join(names), 1)
    write(os.path.join(folder, "STATE.md"), state.replace("LANGUAGE", language, 1))
    return folder


def locate():
    folder = os.path.realpath(os.getcwd())
    if os.path.basename(os.path.dirname(folder)) != "posters" or not os.path.isfile("STATE.md"):
        raise Refusal("Call this from inside a poster folder, posters/<slug>/.")
    return os.path.dirname(os.path.dirname(folder))


def checked_text(poster):
    """The title and the body of the poster, without comments and lengths."""
    text = uncommented(poster)
    body = re.search(r"\\begin\{document\}(.*?)(?:\\end\{document\}|$)", text, flags=re.DOTALL)
    parts = TITLE.findall(text) + [body.group(1) if body else ""]
    return LENGTH.sub(" ", "\n".join(parts))


def number_problems(poster, project, names, language):
    known = set()
    for name in names:
        path = os.path.join(project, "experiments", name, "report", "report.tex")
        if os.path.isfile(path):
            report = read(path)
            known.update(paper.numbers_in(report, paper.language_of(report)))
    unmatched = []
    for number in paper.numbers_in(checked_text(poster), language):
        if number not in known and number not in unmatched:
            unmatched.append(number)
    if unmatched:
        return ["poster.tex: these numbers are in no report of the poster's experiments: {}. Quote each as its "
                "report gives it, or add it to the report first.".format(", ".join(unmatched))]
    return []


def check():
    project = locate()
    state = read("STATE.md")
    problems, names = paper.state_problems(state, project, os.path.join(ASSETS, "STATE.md"))
    problems += paper.figure_problems(SOURCES)
    problems += paper.bibliography(project, SOURCES)[1]
    if os.path.isfile("poster.tex"):
        language = paper.state_fields(state).get("Language", "en")
        problems += number_problems(read("poster.tex"), project, names, language)
    else:
        problems.append("poster.tex is missing.")
    return problems


def final_problems():
    problems = []
    if any(step[0] == " " for step in paper.steps_of(read("STATE.md"))):
        problems.append("STATE.md: not every step is ticked.")
    text = uncommented(read("poster.tex")) if os.path.isfile("poster.tex") else ""
    left = [word for word in PLACEHOLDERS if re.search(r"\b" + word + r"\b", text)]
    if left:
        problems.append("poster.tex still holds: {}.".format(", ".join(left)))
    items = paper.CHECK_ITEM.findall(read("CHECKLIST.md")) if os.path.isfile("CHECKLIST.md") else []
    if not items:
        problems.append("CHECKLIST.md is missing or has no '- [ ]' items.")
    elif " " in items:
        problems.append("CHECKLIST.md: {} of {} items are not ticked.".format(items.count(" "), len(items)))
    if not paper.harness_module("reviews").covering(".", "poster", SOURCES):
        problems.append("There is no complete review of kind poster in reviews/ that covers poster.tex as it is now. "
                        "Review with the review skill and seal it: reviews.py seal reviews/<review>.md poster.tex.")
    problems += paper.harness_module("claimcheck").problems("poster.tex")
    paths, scaled = paper.included(SOURCES, skip=LOGO)
    problems += scaled + paper.harness_module("figcritic").problems(paths)
    return problems


def latex(latexlog):
    """(errors, log problems) of the latexmk run; errors stop every build, log problems only the final one."""
    command = ["latexmk", "-lualatex", "-interaction=nonstopmode", "-halt-on-error", "-outdir=build", "poster.tex"]
    environment = dict(os.environ, max_print_line="10000")  # unwrapped log lines, for latexlog
    result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=environment)
    log = os.path.join("build", "poster.log")
    if result.returncode != 0:
        return ["LaTeX stopped on poster.tex:"] + ["  " + line for line in latexlog.errors(log)], []
    for line in latexlog.warnings(log):
        print("poster: warning: poster.tex: {}".format(line), file=sys.stderr)
    return [], ["poster.tex (LaTeX log): {}".format(line) for line in latexlog.problems(log)]


def build(final=False):
    project = locate()
    references, missing = paper.bibliography(project, SOURCES)
    problems = check() + (final_problems() if final else [])
    # A draft stops only where LaTeX would: on citations without an entry. The rest is told.
    stopping = problems if final else missing
    if stopping:
        raise Refusal("not built. Fix these first:\n  - " + "\n  - ".join(stopping))
    for problem in problems:
        print("poster: warning: " + problem, file=sys.stderr)
    if references:
        write("references.bib", references)
    elif os.path.exists("references.bib"):
        os.remove("references.bib")
    if shutil.which("latexmk") is None:
        raise Refusal("latexmk is not installed.")
    errors, logged = latex(paper.harness_module("latexlog"))
    if errors:
        raise Refusal("\n".join(errors))
    if os.path.getsize(PDF) > LARGE_MB * 1024 * 1024:
        print("poster: warning: build/poster.pdf is over {} MB: too large to send by email; check the venue's "
              "and the printer's limits.".format(LARGE_MB), file=sys.stderr)
    if final:
        logged += paper.harness_module("figcritic").critique_problems(PDF, CRITIQUE)
        if logged:
            raise Refusal("not final. Fix these first:\n  - " + "\n  - ".join(logged))
        shutil.copyfile(PDF, "poster.pdf")
        print("poster: wrote poster.pdf", file=sys.stderr)
        return 0
    for line in logged:
        print("poster: warning (final refuses it): " + line, file=sys.stderr)
    print("poster: wrote build/poster.pdf (draft).", file=sys.stderr)
    return 0


def critic_round(profile=None, more=None):
    locate()
    if not os.path.isfile(PDF):
        raise Refusal("There is no build/poster.pdf: run poster.py build first.")
    figcritic = paper.harness_module("figcritic")
    try:
        return figcritic.poster_round(PDF, CRITIQUE, profile, more)
    except figcritic.Refusal as refusal:
        raise Refusal(str(refusal))


def main():
    parser = argparse.ArgumentParser(description="Start, check, build and critique a poster made from closed experiments.")
    commands = parser.add_subparsers(dest="command")
    starting = commands.add_parser("start", help="start posters/<slug>/ in the project folder")
    starting.add_argument("slug")
    starting.add_argument("--experiments", required=True, help="the closed experiments, comma-separated")
    starting.add_argument("--language", choices=paper.LANGUAGES)
    for name in ("check", "build", "final"):
        commands.add_parser(name)
    rounding = commands.add_parser("round", help="measure build/poster.pdf and add a critic round")
    group = rounding.add_mutually_exclusive_group(required=True)
    group.add_argument("--profile", help="the poster profile (figures-poster.md)")
    group.add_argument("--baseline", action="store_true", help="no profile: measure against the type floors")
    rounding.add_argument("--more", metavar="WORDS", help="a round past the third: the user's words asking for it")
    options = parser.parse_args()
    if not options.command:
        parser.error("choose a command: start, check, build, round or final")
    try:
        if options.command == "start":
            print(start(options.slug, options.experiments, options.language))
            return 0
        if options.command == "check":
            problems = check()
            for problem in problems:
                print(problem, file=sys.stderr)
            return 1 if problems else 0
        if options.command == "round":
            return critic_round(options.profile, options.more)
        return build(final=options.command == "final")
    except Refusal as refusal:
        print("poster: {}".format(refusal), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
