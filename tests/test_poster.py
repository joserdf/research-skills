"""Tests for skills/poster/scripts/poster.py. Standard library only, so they also run on Python 3.6; the
build test needs latexmk, LuaLaTeX and the Raleway and Lato fonts, and the critic round uv and PyMuPDF."""

import ast
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.join(HERE, "..", "skills", "poster")
SCRIPT = os.path.join(SKILL, "scripts", "poster.py")
REVIEWS = os.path.join(HERE, "..", "skills", "harness", "reviews.py")
NAME = "2026-12-01-poses"
REPORT = (
    "\\documentclass{article}\n\\begin{document}\n\\section{What was found}\n"
    "The top pose had an RMSD of 1.42 \\AA{} in 85\\% of the targets, and the score 0.85.\n\\end{document}\n"
)
NOTE = "# A paper\n\n## Reference\n\n```bibtex\n@article{{{0},\n  title = {{A}},\n  doi = {{10.1/x}}\n}}\n```\n"
FILLED = {"TITLE": "Docking finds the pose", "AUTHORS": "A. Author\\inst{1}", "INSTITUTE": "\\inst{1} A lab",
          "FOOTER": "a@example.org", "QUESTION": "Does docking find the pose?", "METHODS": "We docked.",
          "RESULTS": "It did, in most targets.", "MESSAGE": "Docking finds the pose."}


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def git(folder, *arguments):
    subprocess.run(["git", "-C", folder, "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
                   + list(arguments), check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def experiment(project, name, status="finished", phase="closed", report=REPORT):
    folder = os.path.join(project, "experiments", name)
    write(os.path.join(folder, "README.md"), "# Experiment: Poses\n\n**Status:** `{}`\n".format(status))
    write(os.path.join(folder, "STATE.md"), "# State: Poses\n\n**Phase:** `{}`\n".format(phase))
    if report:
        write(os.path.join(folder, "report", "report.tex"), report)


class PosterTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.project = os.path.join(os.path.realpath(self.temporary.name), "project")
        os.makedirs(self.project)
        git(self.project, "init", "-q")
        experiment(self.project, NAME)
        experiment(self.project, "2026-12-02-open", status="running", phase="executing")
        git(self.project, "add", "-A")
        git(self.project, "commit", "-q", "-m", "start")
        self.poster = os.path.join(self.project, "posters", "docking")

    def tearDown(self):
        self.temporary.cleanup()

    def run_script(self, *arguments, **options):
        environment = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        return subprocess.run(
            [sys.executable, SCRIPT] + list(arguments), cwd=options.get("cwd", self.poster),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=environment,
        )

    def start(self, *extra):
        made = self.run_script("start", "docking", "--experiments", NAME, *extra, cwd=self.project)
        self.assertEqual(made.returncode, 0, made.stderr)
        return made

    def edit(self, old, new):
        path = os.path.join(self.poster, "poster.tex")
        text = read(path)
        self.assertIn(old, text)
        write(path, text.replace(old, new, 1))

    def fill(self):
        path = os.path.join(self.poster, "poster.tex")
        text = read(path)
        for word, value in FILLED.items():
            text = text.replace(word, value)
        write(path, text)

    def test_start_takes_closed_experiments_and_copies_the_theme(self):
        refused = self.run_script("start", "docking", "--experiments", NAME + ",2026-12-02-open", cwd=self.project)
        self.assertEqual(refused.returncode, 2)
        self.assertIn("The experiment 2026-12-02-open is not closed.", refused.stderr)
        self.assertEqual(self.run_script("start", "Bad_Slug", "--experiments", NAME, cwd=self.project).returncode, 2)
        made = self.start("--language", "pt")
        self.assertEqual(made.stdout.strip(), self.poster)
        for name in ("poster.tex", "STATE.md", "CHECKLIST.md", "figures", "reviews",
                     "theme/beamerthemegemini.sty", "theme/beamercolorthemegemini.sty", "theme/LICENSE.md"):
            self.assertTrue(os.path.exists(os.path.join(self.poster, name)), name)
        poster = read(os.path.join(self.poster, "poster.tex"))
        self.assertIn("\\usepackage[brazilian]{babel}", poster)
        self.assertIn("\\begin{block}{Resultados}", poster)
        self.assertIn("**Experiments:** " + NAME + "\n**Language:** pt\n", read(os.path.join(self.poster, "STATE.md")))
        self.assertEqual(self.run_script("start", "docking", "--experiments", NAME, cwd=self.project).returncode, 2)

    def test_check_keeps_the_poster_steps_in_order(self):
        self.start()
        path = os.path.join(self.poster, "STATE.md")
        state = read(path)
        self.assertNotIn("STATE.md", self.run_script("check").stderr)
        write(path, state.replace("- [ ] 3. Text, block by block", "- [x] 3. Text, block by block"))
        self.assertIn("STATE.md: '1. Venue, page and story' is not done, but a later step is ticked.",
                      self.run_script("check").stderr)
        write(path, state.replace("- [ ] 5. Build and look\n", ""))
        self.assertIn("the steps must be exactly those of the template", self.run_script("check").stderr)
        self.assertIn("Call this from inside a poster folder", self.run_script("check", cwd=self.project).stderr)

    def test_numbers_of_the_title_and_the_body_must_be_in_a_report(self):
        self.start()
        self.edit("\\title{TITLE}", "\\title{Docking finds 85\\% of poses, 9.5 times faster}")
        self.edit("RESULTS", "An RMSD of 1.42~\\AA{} and a score of 0.91 (Figure~\\ref{fig:2.5}).\n% left out: 3.33\n"
                             "\\includegraphics[width=0.8\\linewidth]{a} \\vspace{2.5cm} 0.45\\colwidth")
        problems = self.run_script("check").stderr
        self.assertIn("poster.tex: these numbers are in no report of the poster's experiments: 9.5, 0.91.", problems)
        listed = problems.split("experiments:")[-1]
        for number in ("1.42", "85", "2.5", "3.33", "0.8", "0.45", "0.025", "118.9", "1.2"):
            self.assertNotIn(number, listed)

    def test_a_portuguese_poster_reads_the_decimal_comma(self):
        self.start("--language", "pt")
        self.edit("RESULTS", "Um RMSD de 1{,}42~\\AA{} em 85\\% dos alvos; o outro 0,7.")
        self.assertIn("experiments: 0.7.", self.run_script("check").stderr)

    def test_figures_and_citations_are_checked(self):
        self.start()
        write(os.path.join(self.poster, "figures", "curve.py"), "")
        self.edit("METHODS", "As before \\cite{2024-silva-docking,2025-lee-poses}. "
                             "\\begin{tikzpicture}\\draw (0,0) -- (1,0);\\end{tikzpicture}")
        write(os.path.join(self.project, "literature", "notes", "2024-silva-docking.md"), NOTE.format("2024-silva-docking"))
        problems = self.run_script("check").stderr
        self.assertIn("figures/: the figure 'curve' lacks curve.pdf and curve.csv.", problems)
        self.assertIn("\\cite{2025-lee-poses}: there is no note literature/notes/2025-lee-poses.md", problems)
        self.assertIn("poster.tex: a diagram is drawn inline.", problems)
        refused = self.run_script("build")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("2025-lee-poses", refused.stderr)

    def test_final_needs_every_step_the_checklist_a_sealed_review_and_unscaled_figures(self):
        self.start()
        for extension in (".py", ".csv", ".pdf"):
            write(os.path.join(self.poster, "figures", "curve" + extension), "x\n")
        self.edit("RESULTS", "RESULTS \\includegraphics[width=0.8\\linewidth]{curve}")
        refused = self.run_script("final")
        self.assertEqual(refused.returncode, 2)
        for message in ("STATE.md: not every step is ticked.",
                        "poster.tex still holds: TITLE, AUTHORS, INSTITUTE, FOOTER, QUESTION, METHODS, RESULTS, MESSAGE.",
                        "CHECKLIST.md: 25 of 25 items are not ticked.", "There is no complete review of kind poster",
                        "poster.tex: the figure curve is scaled (width=0.8\\linewidth).",
                        "curve.pdf: there is no critique, figures/curve.critique.md"):
            self.assertIn(message, refused.stderr)
        os.remove(os.path.join(self.poster, "CHECKLIST.md"))
        self.assertIn("CHECKLIST.md is missing", self.run_script("final").stderr)

    def test_the_logos_of_the_template_are_not_figures(self):
        self.start()
        self.edit("% \\logoleft{", "\\logoleft{")
        self.edit("% \\logoright{", "\\logoright{")
        refused = self.run_script("final").stderr
        self.assertNotIn("logo", refused)
        self.assertIn("There is no complete review of kind poster", refused)

    def test_round_needs_a_draft(self):
        self.start()
        refused = self.run_script("round", "--baseline")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("There is no build/poster.pdf", refused.stderr)

    @unittest.skipIf(shutil.which("latexmk") is None or shutil.which("lualatex") is None, "no latexmk or LuaLaTeX")
    def test_a_poster_is_built_measured_judged_and_made_final(self):
        self.start()
        self.fill()
        built = self.run_script("build")
        if built.returncode != 0 and ("Raleway" in built.stderr or "Lato" in built.stderr):
            self.skipTest("the Raleway or Lato font is not installed")
        self.assertEqual(built.returncode, 0, built.stderr)
        self.assertIn("poster: wrote build/poster.pdf (draft).", built.stderr)
        if shutil.which("uv") is None:
            self.skipTest("uv is not installed")
        measured = self.run_script("round", "--baseline")
        if measured.returncode == 0 and "measurement failed" in read(os.path.join(self.poster, "poster.critique.md")):
            self.skipTest("measure_figure.py could not run (no PyMuPDF in the uv cache and no network)")
        self.assertEqual(measured.returncode, 0, measured.stderr)
        critique = os.path.join(self.poster, "poster.critique.md")
        self.assertIn("**Measured:** pass", read(critique))
        write(critique, read(critique).replace("**Critic:** not yet", "**Critic:** fresh subagent, a model"))
        state = os.path.join(self.poster, "STATE.md")
        write(state, read(state).replace("- [ ] ", "- [x] "))
        checklist = os.path.join(self.poster, "CHECKLIST.md")
        write(checklist, read(checklist).replace("- [ ] ", "- [x] "))
        review = os.path.join(self.poster, "reviews", "2026-12-20-poster.md")
        write(review, "# Review: poster\n\n**Date:** 2026-12-20\n**Roles:** cold reader\n\n## Findings\n\nNone.\n\n"
                      "## Summary\n\nNothing to change.\n")
        sealed = subprocess.run([sys.executable, REVIEWS, "seal", review, "poster.tex"], cwd=self.poster,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(sealed.returncode, 0, sealed.stderr)
        final = self.run_script("final")
        self.assertEqual(final.returncode, 0, final.stderr)
        self.assertTrue(os.path.isfile(os.path.join(self.poster, "poster.pdf")))

    def test_the_skill_names_itself_and_every_command(self):
        skill = read(os.path.join(SKILL, "SKILL.md"))
        self.assertTrue(skill.startswith("---\nname: poster\ndescription: "))
        self.assertIn("Use when", skill.split("\n---\n")[0])
        for command in ("start", "check", "build", "round", "final"):
            self.assertIn("scripts/poster.py " + command, skill)

    def test_without_the_paper_skill_beside_it_it_refuses_with_exit_2(self):
        alone = tempfile.mkdtemp()
        try:
            shutil.copytree(SKILL, os.path.join(alone, "skills", "poster"), ignore=shutil.ignore_patterns("__pycache__"))
            done = subprocess.run([sys.executable, "-B", os.path.join(alone, "skills", "poster", "scripts", "poster.py"), "--help"],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        finally:
            shutil.rmtree(alone)
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("poster: the paper skill was not found beside this skill", done.stderr)

    def test_the_script_uses_only_syntax_that_python_3_6_has(self):
        ast.parse(read(SCRIPT), feature_version=(3, 6))


if __name__ == "__main__":
    unittest.main()
