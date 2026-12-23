"""Tests for skills/paper/scripts/paper.py. Standard library only, so they also run on Python 3.6."""

import ast
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "skills", "paper", "scripts", "paper.py")
REVIEWS = os.path.join(HERE, "..", "skills", "harness", "reviews.py")
NAME = "2026-12-01-poses"
REPORT = (
    "\\documentclass{article}\n\\begin{document}\n\\section{What was found}\n"
    "The top pose had an RMSD of 1.42 \\AA{} in 85\\% of the targets, and the score 0.85.\n"
    "% a draft value: 0.99\n\\end{document}\n"
)
NOTE = "# A paper\n\n## Reference\n\n```bibtex\n@article{{{0},\n  title = {{A}},\n  doi = {{10.1/x}}\n}}\n```\n"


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


def experiment(project, name, status="finished", phase="closed", report=REPORT, citations="None."):
    folder = os.path.join(project, "experiments", name)
    write(os.path.join(folder, "PLAN.md"), "# Plan: Poses\n\n## Citations\n\n{}\n".format(citations))
    write(os.path.join(folder, "README.md"), "# Experiment: Poses\n\n**Status:** `{}`\n".format(status))
    write(os.path.join(folder, "STATE.md"), "# State: Poses\n\n**Phase:** `{}`\n".format(phase))
    if report:
        write(os.path.join(folder, "report", "report.tex"), report)


class PaperTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.project = os.path.join(os.path.realpath(self.temporary.name), "project")
        os.makedirs(self.project)
        git(self.project, "init", "-q")
        experiment(self.project, NAME)
        experiment(self.project, "2026-12-02-open", status="running", phase="executing")
        git(self.project, "add", "-A")
        git(self.project, "commit", "-q", "-m", "start")
        self.paper = os.path.join(self.project, "papers", "docking")

    def tearDown(self):
        self.temporary.cleanup()

    def run_script(self, *arguments, **options):
        environment = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", **options.get("env", {}))
        return subprocess.run(
            [sys.executable, SCRIPT] + list(arguments), cwd=options.get("cwd", self.paper),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=environment,
        )

    def start(self, *extra):
        made = self.run_script("start", "docking", "--experiments", NAME, *extra, cwd=self.project)
        self.assertEqual(made.returncode, 0, made.stderr)
        return made

    def results(self, text, language="en"):
        heading = "Resultados" if language == "pt" else "Results"
        paper = read(os.path.join(self.paper, "paper.tex"))
        write(os.path.join(self.paper, "paper.tex"),
              paper.replace("\\section{%s}\n" % heading, "\\section{%s}\n\n%s\n" % (heading, text), 1))

    def search_plans(self):
        path = os.path.join(self.paper, "CITATIONS.md")
        outcome = "**Outcome:** existing notes: the notes cover it (approved by the user 2026-12-22)"
        write(path, read(path).replace("## Discussion search plan", "- Query: docking pose ranking (OpenAlex)\n" +
                                       outcome + "\n\n## Discussion search plan") +
              "\n- Query: rescoring methods (OpenAlex, PubMed)\n" + outcome + "\n")

    def test_plan_citations_are_cited_or_excluded_and_the_search_plans_come_first(self):
        closed = "2026-12-03-legacy"
        experiment(self.project, closed, citations="Some text.")
        os.remove(os.path.join(self.project, "experiments", closed, "PLAN.md"))
        refused = self.run_script("start", "docking", "--experiments", NAME + "," + closed, cwd=self.project)
        self.assertEqual(refused.returncode, 2)
        self.assertIn("The experiment {} has no resolved Citations in its PLAN.md (PLAN.md is missing.)".format(closed),
                      refused.stderr)
        self.assertIn("finish_experiment.py reopen " + closed, refused.stderr)
        experiment(self.project, closed, citations="- dataset Toy: 2025-lee-toy")
        self.assertIn("there is no note literature/notes/2025-lee-toy.md", self.run_script(
            "start", "docking", "--experiments", closed, cwd=self.project).stderr)
        write(os.path.join(self.project, "literature", "notes", "2025-lee-toy.md"), NOTE.format("2025-lee-toy"))
        experiment(self.project, closed, citations="- dataset Toy: 2025-lee-toy\n- metric RMSD: none: a plain "
                                                   "distance (approved by the user 2026-12-22)")
        made = self.run_script("start", "docking", "--experiments", NAME + "," + closed, cwd=self.project)
        self.assertEqual(made.returncode, 0, made.stderr)
        self.assertTrue(os.path.isfile(os.path.join(self.paper, "CITATIONS.md")))
        problems = self.run_script("check").stderr
        self.assertIn("The dataset Toy of the experiment {} (2025-lee-toy) is cited in neither".format(closed), problems)
        self.assertNotIn("RMSD", problems)
        self.assertNotIn("search plan", problems)
        path = os.path.join(self.paper, "CITATIONS.md")
        original = read(path)
        write(path, original.replace("\nNone.\n", "\n- {} dataset Toy: the paper drops the toy set\n".format(closed)))
        self.assertIn("must read '- <experiment> <type> <name>: <why> (approved", self.run_script("check").stderr)
        write(path, original.replace("\nNone.\n", "\n- {} dataset Toy: the paper drops the toy set (approved by the "
                                     "user 2026-12-22)\n- {} software Vina: unused (approved by the user 2026-12-22)\n"
                                     .format(closed, closed)))
        problems = self.run_script("check").stderr
        self.assertNotIn("cited in neither", problems)
        self.assertIn("software Vina is not in the Citations of the experiment", problems)
        write(path, original)
        self.results("The toy set \\cite{2025-lee-toy}.")
        self.assertNotIn("cited in neither", self.run_script("check").stderr)
        state = os.path.join(self.paper, "STATE.md")
        write(state, read(state).replace("- [ ] ", "- [x] ", 5))
        problems = self.run_script("check").stderr
        self.assertIn("the Discussion search plan needs its queries", problems)
        self.assertNotIn("the Introduction search plan", problems)
        write(path, read(path) + "\n- Query: rescoring (OpenAlex)\n**Outcome:** existing notes: they cover it\n")
        self.assertIn("rests on existing notes without the user's approval", self.run_script("check").stderr)
        write(path, original + "\n- Query: rescoring (OpenAlex)\n**Outcome:** searched: literature/searches/rescoring\n")
        self.assertIn("names the search literature/searches/rescoring, which is not a folder", self.run_script(
            "check").stderr)
        os.makedirs(os.path.join(self.project, "literature", "searches", "rescoring"))
        self.assertNotIn("search plan", self.run_script("check").stderr)
        write(state, read(state).replace("- [ ] ", "- [x] ", 1))
        self.assertIn("the Introduction search plan needs its queries", self.run_script("check").stderr)
        os.remove(path)
        self.assertIn("CITATIONS.md is missing", self.run_script("check").stderr)

    def test_start_takes_closed_experiments_with_a_report(self):
        refused = self.run_script("start", "docking", "--experiments", NAME + ",2026-12-02-open,nothing", cwd=self.project)
        self.assertEqual(refused.returncode, 2)
        self.assertIn("The experiment 2026-12-02-open is not closed.", refused.stderr)
        self.assertIn("The experiment nothing is not in experiments/", refused.stderr)
        self.assertEqual(self.run_script("start", "Bad_Slug", "--experiments", NAME, cwd=self.project).returncode, 2)
        made = self.start("--language", "pt")
        self.assertEqual(made.stdout.strip(), self.paper)
        for name in ("paper.tex", "supplement.tex", "STATE.md", "figures", "reviews", "venue"):
            self.assertTrue(os.path.exists(os.path.join(self.paper, name)), name)
        self.assertIn("\\section{Resultados}", read(os.path.join(self.paper, "paper.tex")))
        state = read(os.path.join(self.paper, "STATE.md"))
        self.assertIn("**Experiments:** " + NAME + "\n**Language:** pt\n", state)
        self.assertEqual(self.run_script("start", "docking", "--experiments", NAME, cwd=self.project).returncode, 2)

    def test_check_keeps_the_steps_in_order(self):
        self.start()
        path = os.path.join(self.paper, "STATE.md")
        state = read(path)
        self.assertNotIn("STATE.md", self.run_script("check").stderr)
        write(path, state.replace("- [ ] 2. Results (draft)", "- [x] 2. Results (draft)"))
        self.assertIn("STATE.md: '1. Figures and tables, one by one' is not done, but a later step is ticked.",
                      self.run_script("check").stderr)
        write(path, state.replace("- [ ] 3. Equations\n", ""))
        self.assertIn("the steps must be exactly those of the template", self.run_script("check").stderr)
        write(path, state.replace("**Voice:** not asked", "**Voice:** maybe"))
        self.assertIn("the Voice line must read yes, no or not asked", self.run_script("check").stderr)

    def test_numbers_of_the_results_must_be_in_a_report(self):
        self.start()
        self.results("An RMSD of 1.42~\\AA{} (Figure~\\ref{fig:2.5}) in 85\\% of targets, "
                     "score 0.85 and 0.91, 12 targets in all.\n% left out: 3.33\n"
                     "\\begin{figure}\\includegraphics[width=0.8\\linewidth]{a}\\end{figure}")
        problems = self.run_script("check").stderr
        self.assertIn("are in no report of the paper's experiments: 0.91.", problems)
        for number in ("1.42,", "2.5", "3.33", "0.8,", " 85"):
            self.assertNotIn(number, problems.split("experiments:")[-1])
        paper = read(os.path.join(self.paper, "paper.tex"))
        write(os.path.join(self.paper, "paper.tex"), paper.replace("\\end{abstract}", "0.99 of poses.\n\\end{abstract}"))
        self.assertIn("experiments: 0.99, 0.91.", self.run_script("check").stderr)

    def test_a_portuguese_paper_reads_the_decimal_comma(self):
        self.start("--language", "pt")
        self.results("Um RMSD de 1{,}42~\\AA{} em 85\\% dos alvos e escore 0,85; o outro 0,7.", "pt")
        problems = self.run_script("check").stderr
        self.assertIn("experiments: 0.7.", problems)

    def test_figures_and_citations_are_checked(self):
        self.start()
        write(os.path.join(self.paper, "figures", "curve.py"), "")
        write(os.path.join(self.paper, "figures", "curve.pdf"), "")
        self.results("As shown before \\cite{2024-silva-docking,2025-lee-poses}.")
        write(os.path.join(self.project, "literature", "notes", "2024-silva-docking.md"), NOTE.format("2024-silva-docking"))
        problems = self.run_script("check").stderr
        self.assertIn("figures/: the figure 'curve' lacks curve.csv.", problems)
        self.assertIn("\\cite{2025-lee-poses}: there is no note literature/notes/2025-lee-poses.md", problems)
        self.assertNotIn("2024-silva-docking", problems)
        refused = self.run_script("build")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("2025-lee-poses", refused.stderr)
        self.assertNotIn("curve.csv", refused.stderr)

    def test_planned_figures_inline_diagrams_and_the_figure_style_line(self):
        self.start()
        write(os.path.join(self.paper, "figures", "flow.pdf"), "")
        write(os.path.join(self.paper, "figures", "flow.plan.md"), "# Figure plan: flow\n")
        self.results("\\begin{tikzpicture}\\draw (0,0) -- (1,0);\\end{tikzpicture}\n% \\begin{tikzpicture} in a comment")
        problems = self.run_script("check").stderr
        self.assertNotIn("'flow' lacks", problems)
        self.assertIn("paper.tex: a diagram is drawn inline.", problems)
        self.assertNotIn("supplement.tex: a diagram", problems)
        state = os.path.join(self.paper, "STATE.md")
        self.assertIn("**Figure style:** not asked\n", read(state))
        write(state, read(state).replace("**Figure style:** not asked", "**Figure style:** maybe"))
        self.assertIn("the Figure style line must read yes, no or not asked", self.run_script("check").stderr)

    def test_final_needs_figures_at_their_own_size_with_a_critique(self):
        self.start()
        for extension in (".py", ".csv", ".pdf"):
            write(os.path.join(self.paper, "figures", "curve" + extension), "x\n")
        self.results("\\begin{figure}\\includegraphics[width=0.8\\linewidth]{curve}\\caption{C.}\\end{figure}")
        refused = self.run_script("final").stderr
        self.assertIn("paper.tex: the figure curve is scaled (width=0.8\\linewidth).", refused)
        self.assertIn("curve.pdf: there is no critique, figures/curve.critique.md", refused)

    def test_final_needs_every_step_the_checklist_and_a_sealed_review(self):
        self.start()
        refused = self.run_script("final")
        self.assertEqual(refused.returncode, 2)
        for message in ("STATE.md: not every step is ticked.", "paper.tex still holds: TITLE, AUTHORS, KEYWORDS.",
                        "venue/CHECKLIST.md is missing", "There is no complete review of kind paper"):
            self.assertIn(message, refused.stderr)
        state = os.path.join(self.paper, "STATE.md")
        write(state, read(state).replace("- [ ] ", "- [x] "))
        self.search_plans()
        for name in ("paper.tex", "supplement.tex"):
            path = os.path.join(self.paper, name)
            write(path, read(path).replace("TITLE", "Poses").replace("AUTHORS", "A. Author").replace("KEYWORDS", "docking"))
        write(os.path.join(self.paper, "venue", "CHECKLIST.md"), "# Checklist\n\n- [x] Length\n- [ ] Figures as TIFF\n")
        refused = self.run_script("final").stderr
        self.assertIn("venue/CHECKLIST.md: 1 of 2 items are not ticked.", refused)
        self.assertNotIn("STATE.md", refused)
        self.assertNotIn("still holds", refused)
        write(os.path.join(self.paper, "venue", "CHECKLIST.md"), "# Checklist\n\n- [x] Length\n- [x] Figures as TIFF\n")
        review = os.path.join(self.paper, "reviews", "2026-12-20-paper.md")
        write(review, "# Review: paper\n\n**Date:** 2026-12-20\n**Roles:** cold reader\n\n## Findings\n\nNone.\n\n"
                      "## Summary\n\nNothing to change.\n")
        sealed = subprocess.run([sys.executable, REVIEWS, "seal", review, "paper.tex", "supplement.tex"],
                                cwd=self.paper, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(sealed.returncode, 0, sealed.stderr)
        if shutil.which("latexmk") is None:
            return
        final = self.run_script("final")
        self.assertEqual(final.returncode, 0, final.stderr)
        self.assertTrue(os.path.isfile(os.path.join(self.paper, "paper.pdf")))
        path = os.path.join(self.paper, "paper.tex")
        write(path, read(path) + "% an edit after the seal\n")
        self.assertIn("There is no complete review of kind paper", self.run_script("final").stderr)

    def test_final_needs_a_verdict_for_each_citing_sentence(self):
        self.start()
        write(os.path.join(self.project, "literature", "notes", "2024-silva-docking.md"), NOTE.format("2024-silva-docking"))
        self.results("As shown before \\cite{2024-silva-docking}.")
        refused = self.run_script("final").stderr
        self.assertIn("paper.tex: 1 sentence cites a note and there is no claims file", refused)
        self.assertNotIn("supplement.tex: ", refused)

    def test_build_writes_the_drafts(self):
        if shutil.which("latexmk") is None:
            self.skipTest("latexmk is not installed")
        self.start()
        self.results("A score of 0.91.")
        built = self.run_script("build")
        self.assertEqual(built.returncode, 0, built.stderr)
        self.assertIn("paper: warning: paper.tex: these numbers", built.stderr)
        for name in ("paper.pdf", "supplement.pdf"):
            self.assertTrue(os.path.isfile(os.path.join(self.paper, "build", name)))

    def test_the_draft_lists_what_the_latex_log_would_stop_in_the_final(self):
        if shutil.which("latexmk") is None:
            self.skipTest("latexmk is not installed")
        self.start()
        self.results("See Table~\\ref{tab:nowhere}.")
        built = self.run_script("build")
        self.assertEqual(built.returncode, 0, built.stderr)
        self.assertIn("paper: warning (final refuses it): paper.tex (LaTeX log): undefined reference 'tab:nowhere'",
                      built.stderr)

    def test_overleaf_is_a_submodule_and_nothing_is_pushed(self):
        remote = os.path.join(os.path.dirname(self.project), "overleaf.git")
        seed = os.path.join(os.path.dirname(self.project), "seed")
        git(os.path.dirname(self.project), "init", "-q", "--bare", remote)
        git(os.path.dirname(self.project), "init", "-q", seed)
        write(os.path.join(seed, "main.tex"), "\\documentclass{article}\n")
        git(seed, "add", "-A")
        git(seed, "commit", "-q", "-m", "Overleaf")
        git(seed, "push", "-q", remote, "HEAD:refs/heads/master")
        environment = {"GIT_CONFIG_PARAMETERS": "'protocol.file.allow=always' 'user.name=t' 'user.email=t@t' "
                                                "'commit.gpgsign=false'"}
        made = self.run_script("start", "docking", "--experiments", NAME, "--overleaf", remote,
                               cwd=self.project, env=environment)
        self.assertEqual(made.returncode, 0, made.stderr)
        self.assertIn("path = papers/docking", read(os.path.join(self.project, ".gitmodules")))
        log = subprocess.check_output(["git", "-C", self.paper, "log", "--format=%s"], universal_newlines=True)
        self.assertEqual(log.split("\n")[:2], ["Start the paper docking", "Overleaf"])
        tracked = subprocess.check_output(["git", "-C", self.paper, "ls-files"], universal_newlines=True).split()
        self.assertIn("paper.tex", tracked)
        pushed = subprocess.check_output(["git", "-C", remote, "log", "--format=%s"], universal_newlines=True)
        self.assertEqual(pushed.strip(), "Overleaf")
        checked = self.run_script("check")
        self.assertEqual(checked.returncode, 0, checked.stderr)  # the experiments are found from the submodule

    def test_the_script_uses_only_syntax_that_python_3_6_has(self):
        ast.parse(read(SCRIPT), feature_version=(3, 6))


if __name__ == "__main__":
    unittest.main()
