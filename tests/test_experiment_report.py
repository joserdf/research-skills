"""Tests for skills/experiment-report/scripts/experiment_report.py. Standard library only."""

import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest

from direction_fixture import checkpoint, direction

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "skills", "experiment-report", "scripts", "experiment_report.py")
REVIEWS = os.path.join(HERE, "..", "skills", "harness", "reviews.py")
RUN = "2026-01-01T000000Z-full"
SECTIONS = [
    "Background and question", "What was run", "How the result was measured",
    "What was found", "Limits", "Changes to the plan", "Runs and files",
]
SECTIONS_PT = [
    "Contexto e pergunta", "O que foi executado", "Como o resultado foi medido",
    "O que foi encontrado", "Limitações", "Mudanças no plano", "Execuções e arquivos",
]
FIGURE = (
    "\\begin{figure}[ht]\n\\includegraphics{../figures/curve.pdf}\n"
    "\\caption{The curve, from run \\texttt{%s}.}\n\\end{figure}\n" % RUN
)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as handle:
        handle.write(text)


class ReportTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        root = os.path.join(os.path.realpath(self.temporary.name), "my_project")
        self.experiment = os.path.join(root, "experiments", "2026-01-01-toy")
        write(os.path.join(self.experiment, "runs", RUN, "run.json"), '{"status":"completed","outputs":{}}\n')
        write(os.path.join(self.experiment, "PLAN.md"), "## Expected result\n\nSynthetic criterion.\n")
        write(os.path.join(self.experiment, "README.md"), "**Status:** `active`\n")
        write(os.path.join(self.experiment, "STATE.md"), "**Phase:** `reporting`\n\n## Waves\n\n"
              "### W1: toy\n- toy: dropped\n**Accepted:** 2026-12-20 by user: synthetic fixture.\n")
        checkpoint(self.experiment)
        for extension in ("py", "pdf", "csv"):
            write(os.path.join(self.experiment, "figures", "curve." + extension), "x\n")
        self.tex = os.path.join(self.experiment, "report", "report.tex")

    def tearDown(self):
        self.temporary.cleanup()

    def report(self, action, cwd=None, *options):
        return subprocess.run(
            [sys.executable, SCRIPT, action] + list(options),
            cwd=cwd or self.experiment,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,
        )

    def read_tex(self):
        with open(self.tex) as handle:
            return handle.read()

    def write_complete_report(self, figure="", language="en"):
        self.assertEqual(self.report("start", None, "--language", language).returncode, 0)
        text = self.read_tex()
        text = text.replace("\\title{TITLE}", "\\title{A toy}")
        text = text.replace("Author: AGENT $\\cdot$ Model: MODEL", "Author: Tester $\\cdot$ Model: None")
        text = text.replace("Autor: AGENT $\\cdot$ Modelo: MODEL", "Autor: Tester $\\cdot$ Modelo: None")
        text = text.replace("\\begin{abstract}\n", "\\begin{abstract}\nIt worked.\n")
        for name in SECTIONS if language == "en" else SECTIONS_PT:
            content = "Some text about run \\texttt{%s}.\n" % RUN
            if name == "What was found":
                content += figure
            text = text.replace("\\section{%s}\n" % name, "\\section{%s}\n\n%s" % (name, content))
        write(self.tex, text)
        return text

    def assert_not_built(self, message):
        result = self.report("build")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(message, result.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.experiment, "report", "report.pdf")))

    def test_start_fills_in_the_project_the_experiment_and_the_date(self):
        result = self.report("start")
        self.assertEqual(result.returncode, 0, result.stderr)
        text = self.read_tex()
        self.assertIn("Project \\texttt{my\\_project}", text)
        self.assertIn("Experiment \\texttt{2026-01-01-toy}", text)
        self.assertRegex(text, r"\\date\{\d{1,2} [A-Z][a-z]+ \d{4}\}")
        self.assertIn("\\title{TITLE}", text)
        self.assertIn("Author: AGENT $\\cdot$ Model: MODEL", text)

    def test_in_a_worktree_start_names_the_project_and_not_the_worktree(self):
        project = os.path.dirname(os.path.dirname(self.experiment))
        identity = ("-c", "user.name=Test", "-c", "user.email=test@example.org", "-c", "commit.gpgsign=false")
        worktree = os.path.join(project, ".worktrees", "other")
        for arguments in (
            ("init", "-q"), ("add", "-A"), ("commit", "-q", "-m", "Start"),
            ("worktree", "add", "-q", "-b", "other", worktree),
        ):
            subprocess.check_call(("git", "-C", project) + identity + arguments, stderr=subprocess.DEVNULL)
        experiment = os.path.join(worktree, "experiments", "2026-01-01-toy")
        self.assertEqual(self.report("start", cwd=experiment).returncode, 0)
        with open(os.path.join(experiment, "report", "report.tex")) as handle:
            self.assertIn("Project \\texttt{my\\_project}", handle.read())

    def set_language(self, value):
        project = os.path.dirname(os.path.dirname(self.experiment))
        write(os.path.join(project, ".agents", "research.json"), json.dumps({"language": value}) + "\n")

    def test_start_takes_the_language_of_the_project(self):
        self.set_language("pt")
        result = self.report("start")
        self.assertEqual(result.returncode, 0, result.stderr)
        text = self.read_tex()
        self.assertIn("\\usepackage[brazilian]{babel}", text)
        self.assertIn("Projeto \\texttt{my\\_project}", text)
        self.assertIn("\\section{Contexto e pergunta}", text)
        self.assertRegex(text, r"\\date\{\d{1,2} de [a-zç]+ de \d{4}\}")

    def test_the_language_option_overrides_the_project(self):
        self.set_language("pt")
        self.assertEqual(self.report("start", None, "--language", "en").returncode, 0)
        self.assertIn("\\section{Background and question}", self.read_tex())

    def test_an_unknown_project_language_is_refused(self):
        self.set_language("de")
        result = self.report("start")
        self.assertEqual(result.returncode, 2)
        self.assertIn("'de'", result.stderr)

    def test_a_portuguese_report_is_checked_against_its_own_template(self):
        text = self.write_complete_report(language="pt")
        write(self.tex, text.replace("Autor: Tester $\\cdot$ Modelo: None", "Author: Tester $\\cdot$ Model: None"))
        self.assert_not_built("Autor: <agent> $\\cdot$ Modelo: <model>")
        write(self.tex, text.replace("\\section{Limitações}", "\\section{Limits}"))
        self.assert_not_built("exactly these")

    def test_start_refuses_to_replace_a_report(self):
        self.report("start")
        result = self.report("start")
        self.assertEqual(result.returncode, 2)
        self.assertIn("already exists", result.stderr)

    def test_both_actions_refuse_outside_an_experiment_folder(self):
        outside = os.path.dirname(self.experiment)
        self.assertEqual(self.report("start", cwd=outside).returncode, 2)
        self.assertEqual(self.report("build", cwd=outside).returncode, 2)

    def test_build_refuses_without_a_report(self):
        result = self.report("build")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Run start first", result.stderr)

    def test_a_fresh_report_is_not_built(self):
        self.report("start")
        self.assert_not_built("TITLE, AGENT, MODEL")

    def test_each_kind_of_problem_stops_the_build(self):
        cases = [
            ("a changed preamble", "\\usepackage{tikz}", "\\usepackage{tikz}\n\\usepackage{fancyhdr}", "preamble differs"),
            ("a placeholder", "Author: Tester", "Author: AGENT", "still holds: AGENT"),
            ("a changed author line", "Author: Tester $\\cdot$ Model: None", "Tester (None)", "author line must read"),
            ("a renamed section", "\\section{What was found}", "\\section{Results}", "exactly these"),
            ("an extra section", "\\section{Limits}", "\\section{Discussion}\n\nText.\n\n\\section{Limits}", "exactly these"),
            ("an empty summary", "It worked.\n", "", "summary"),
            ("a figure without a caption", "\\caption{The curve, from run \\texttt{%s}.}\n" % RUN, "", "Figure 1 has no"),
            ("a figure from elsewhere", "../figures/curve.pdf", "../plots/curve.pdf", "not in the figures/ folder"),
            ("a figure that does not exist", "../figures/curve.pdf", "../figures/other.pdf", "does not exist"),
            ("a scaled figure", "\\includegraphics{", "\\includegraphics[width=\\linewidth]{", "is scaled (width=\\linewidth)"),
            ("an inline diagram", "\\end{figure}\n", "\\end{figure}\n\\begin{tikzpicture}\\draw (0,0) -- (1,0);\\end{tikzpicture}\n",
             "draws a diagram inline"),
            ("an unknown run", "\\section{Limits}\n\n", "\\section{Limits}\n\nSee 2026-01-02T000000Z-other. ", "which does not exist"),
        ]
        for name, old, new, message in cases:
            with self.subTest(name):
                shutil.rmtree(os.path.dirname(self.tex), ignore_errors=True)
                text = self.write_complete_report(figure=FIGURE)
                self.assertIn(old, text)
                write(self.tex, text.replace(old, new))
                self.assert_not_built(message)

    def test_an_empty_section_stops_the_build(self):
        text = self.write_complete_report()
        write(self.tex, text.replace("\\section{Limits}\n\nSome text about run \\texttt{%s}.\n" % RUN, "\\section{Limits}\n\n"))
        self.assert_not_built("The section 'Limits' is empty")

    def test_a_figure_without_its_data_file_stops_the_build(self):
        self.write_complete_report(figure=FIGURE)
        os.remove(os.path.join(self.experiment, "figures", "curve.csv"))
        self.assert_not_built("lacks curve.csv")

    def test_a_planned_figure_needs_no_script_or_data_file(self):
        self.write_complete_report(figure=FIGURE)
        for extension in ("py", "csv"):
            os.remove(os.path.join(self.experiment, "figures", "curve." + extension))
        write(os.path.join(self.experiment, "figures", "curve.plan.md"), "# Figure plan: curve\n")
        self.assertNotIn("lacks", self.report("build").stderr)

    def test_final_needs_a_critique_of_each_figure(self):
        self.write_complete_report(figure=FIGURE)
        self.seal(self.write_review())
        self.assert_not_final("curve.pdf: there is no critique, figures/curve.critique.md")

    def test_a_run_that_is_not_named_stops_the_build(self):
        self.write_complete_report()
        write(os.path.join(self.experiment, "runs", "2026-01-02T000000Z-pilot", "run.json"), "{}\n")
        self.assert_not_built("2026-01-02T000000Z-pilot is not named")

    @unittest.skipIf(shutil.which("latexmk") is None, "latexmk is not installed")
    def test_a_complete_report_is_built(self):
        self.write_complete_report()
        result = self.report("build")
        self.assertEqual(result.returncode, 0, result.stderr)
        with open(os.path.join(self.experiment, "report", "build", "report.pdf"), "rb") as handle:
            self.assertEqual(handle.read(5), b"%PDF-")
        self.assertFalse(os.path.exists(os.path.join(self.experiment, "report", "report.pdf")))

    @unittest.skipIf(shutil.which("latexmk") is None, "latexmk is not installed")
    def test_a_complete_portuguese_report_is_built(self):
        self.write_complete_report(language="pt")
        result = self.report("build")
        self.assertEqual(result.returncode, 0, result.stderr)
        with open(os.path.join(self.experiment, "report", "build", "report.pdf"), "rb") as handle:
            self.assertEqual(handle.read(5), b"%PDF-")
        self.assertFalse(os.path.exists(os.path.join(self.experiment, "report", "report.pdf")))

    @unittest.skipIf(shutil.which("latexmk") is None, "latexmk is not installed")
    def test_build_warns_on_figure_csv_rng_match(self):
        rng = random.Random(42)
        values = [rng.random() for _ in range(20)]
        write(
            os.path.join(self.experiment, "figures", "curve.csv"),
            "i,y\n" + "".join("{},{}\n".format(i, v) for i, v in enumerate(values)),
        )
        self.write_complete_report()
        result = self.report("build")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("warning: RNG match in figures/curve.csv", result.stderr)
        self.assertTrue(os.path.isfile(os.path.join(self.experiment, "report", "build", "report.pdf")))

    def write_review(self, kind="report", decision="accepted: fixed the caption"):
        findings = (
            "### 1. Caption names no run\n- **Severity:** minor\n- **Role:** cold reader\n"
            "- **Where:** What was found\n- **Finding:** The caption is vague.\n- **Decision:** %s\n" % decision
        )
        path = os.path.join(self.experiment, "reviews", "2026-01-02-%s.md" % kind)
        write(path, "# Review: %s\n\n**Date:** 2026-01-02\n**Roles:** cold reader\n\n## Findings\n\n%s\n"
                    "## Summary\n\nOne small point.\n" % (kind, findings))
        return path

    def seal(self, review):
        sealed = subprocess.run(
            [sys.executable, REVIEWS, "seal", review, "report/report.tex"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
        )
        self.assertEqual(sealed.returncode, 0, sealed.stderr)

    def assert_not_final(self, message):
        result = self.report("final")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(message, result.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.experiment, "report", "report.pdf")))

    def test_final_requires_direction_even_with_a_current_report_review(self):
        self.write_complete_report()
        self.seal(self.write_review())
        os.unlink(os.path.join(self.experiment, direction.JOURNAL))
        self.assert_not_final("fresh direction checkpoint")

    def test_final_refuses_changed_run_evidence_without_rebuilding(self):
        self.write_complete_report()
        self.seal(self.write_review())
        write(os.path.join(self.experiment, "runs", RUN, "new-result.csv"), "new evidence\n")
        self.assert_not_final("Direction evidence changed")
        self.assertFalse(os.path.exists(os.path.join(self.experiment, "report", "build")))

    def test_final_needs_a_report_review(self):
        self.write_complete_report()
        self.assert_not_final("no complete review of kind report")

    def test_final_needs_a_sealed_review(self):
        self.write_complete_report()
        self.write_review()
        self.assert_not_final("no complete review of kind report")

    def test_final_needs_every_finding_decided(self):
        self.write_complete_report()
        review = self.write_review(decision="")
        self.seal(review)
        self.assert_not_final("no complete review of kind report")

    def test_a_plan_review_does_not_make_a_report_final(self):
        self.write_complete_report()
        self.seal(self.write_review(kind="plan"))
        self.assert_not_final("no complete review of kind report")

    def test_an_edit_after_the_seal_needs_a_new_review(self):
        self.write_complete_report()
        self.seal(self.write_review())
        write(self.tex, self.read_tex().replace("It worked.", "It worked well."))
        self.assert_not_final("Any later edit needs a new review")

    @unittest.skipIf(shutil.which("latexmk") is None, "latexmk is not installed")
    def test_a_sealed_review_makes_the_final_pdf(self):
        self.write_complete_report()
        self.seal(self.write_review())
        result = self.report("final")
        self.assertEqual(result.returncode, 0, result.stderr)
        with open(os.path.join(self.experiment, "report", "report.pdf"), "rb") as handle:
            self.assertEqual(handle.read(5), b"%PDF-")

    @unittest.skipIf(shutil.which("latexmk") is None, "latexmk is not installed")
    def test_an_undefined_reference_is_a_warning_in_the_draft_and_stops_the_final(self):
        text = self.write_complete_report()
        write(self.tex, text.replace("It worked.", "It worked (Figure~\\ref{fig:nowhere})."))
        draft = self.report("build")
        self.assertEqual(draft.returncode, 0, draft.stderr)
        self.assertIn("report: warning (final refuses it): undefined reference 'fig:nowhere' (report.tex:", draft.stderr)
        self.seal(self.write_review())
        self.assert_not_final("undefined reference 'fig:nowhere'")
        self.assertTrue(os.path.isfile(os.path.join(self.experiment, "report", "build", "report.pdf")))

    def test_final_needs_a_verdict_for_each_citing_sentence(self):
        self.write_note("2024-silva-docking")
        self.cite("2024-silva-docking")
        self.seal(self.write_review())
        self.assert_not_final("1 sentence cites a note and there is no claims file")

    def write_note(self, name, bibtex=True):
        project = os.path.dirname(os.path.dirname(self.experiment))
        entry = "\n\n```bibtex\n@article{%s,\n  title = {A paper},\n  author = {Silva, Ana},\n" \
                "  year = {2024},\n  doi = {10.1000/xyz},\n}\n```" % name if bibtex else ""
        write(os.path.join(project, "literature", "notes", name + ".md"), "# A paper\n\n## Reference\n\nSilva." + entry)

    def cite(self, key):
        text = self.write_complete_report()
        write(self.tex, text.replace("It worked.", "It worked, as before \\cite{%s}." % key))

    def test_a_citation_without_a_note_stops_the_build(self):
        self.cite("2024-silva-docking")
        self.assert_not_built("there is no note literature/notes/2024-silva-docking.md")

    def test_a_citation_of_a_note_without_bibtex_stops_the_build(self):
        self.write_note("2024-silva-docking", bibtex=False)
        self.cite("2024-silva-docking")
        self.assert_not_built("the note has no ```bibtex block")

    def test_a_report_from_before_citations_needs_the_bibliography_line(self):
        self.write_note("2024-silva-docking")
        self.cite("2024-silva-docking")
        write(self.tex, self.read_tex().replace(
            "\\IfFileExists{references.bib}{\\bibliographystyle{unsrturl}\\bibliography{references}}{}", ""))
        self.assert_not_built("has no bibliography")

    def test_a_commented_citation_is_ignored(self):
        text = self.write_complete_report()
        write(self.tex, text.replace("It worked.", "It worked. % \\cite{2024-nobody-nothing}"))
        result = self.report("build")
        self.assertNotIn("2024-nobody-nothing", result.stderr)

    @unittest.skipIf(shutil.which("latexmk") is None, "latexmk is not installed")
    def test_a_cited_note_goes_into_the_bibliography(self):
        self.write_note("2024-silva-docking")
        self.write_note("2023-souza-unused")
        self.cite("2024-silva-docking")
        result = self.report("build")
        self.assertEqual(result.returncode, 0, result.stderr)
        with open(os.path.join(self.experiment, "report", "references.bib")) as handle:
            bib = handle.read()
        self.assertIn("@article{2024-silva-docking,", bib)
        self.assertNotIn("souza", bib)
        with open(os.path.join(self.experiment, "report", "build", "report.bbl")) as handle:
            self.assertIn("Silva", handle.read())

    @unittest.skipIf(shutil.which("latexmk") is None, "latexmk is not installed")
    def test_a_report_without_citations_has_no_bibliography_file(self):
        self.write_complete_report()
        write(os.path.join(self.experiment, "report", "references.bib"), "stale\n")
        self.assertEqual(self.report("build").returncode, 0)
        self.assertFalse(os.path.exists(os.path.join(self.experiment, "report", "references.bib")))

    @unittest.skipIf(shutil.which("latexmk") is None, "latexmk is not installed")
    def test_a_latex_error_is_reported(self):
        text = self.write_complete_report()
        write(self.tex, text.replace("It worked.", "It \\undefinedcommand worked."))
        result = self.report("build")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Undefined control sequence", result.stderr)


if __name__ == "__main__":
    unittest.main()
