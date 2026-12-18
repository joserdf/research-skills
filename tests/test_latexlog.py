"""Tests for skills/harness/latexlog.py. Standard library only; the builds need latexmk.

The log lines below are copied from TeX Live 2024 builds (pdfTeX, XeTeX, BibTeX, Biber 2.19).
"""

import ast
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "skills", "harness", "latexlog.py")
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(HERE, "..", "skills", "harness"))
import latexlog  # noqa: E402

sys.path.pop(0)

HEAD = "This is pdfTeX, Version 3.141592653-2.6-1.40.26 (TeX Live 2024) (preloaded format=pdflatex 2024.4.4)\n" \
       "**art.tex\n(./art.tex\nLaTeX2e <2023-11-01> patch level 1\n" \
       "(/usr/local/texlive/2024/texmf-dist/tex/latex/base/article.cls\nDocument Class: article 2023/05/17 v1.4n\n" \
       "(/usr/local/texlive/2024/texmf-dist/tex/latex/base/size10.clo))\n"
TAIL = "[1{/usr/local/texlive/2024/texmf-var/fonts/map/pdftex/updmap/pdftex.map}] (./art.aux) )\n"


def write(path, text):
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


class ParseTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.log = os.path.join(self.temporary.name, "art.log")

    def tearDown(self):
        self.temporary.cleanup()

    def items(self, body, blg=None, min_overfull=1.0):
        write(self.log, HEAD + body + TAIL)
        if blg is not None:
            write(os.path.join(self.temporary.name, "art.blg"), blg)
        return latexlog.read(self.log, min_overfull)

    def test_undefined_references_and_citations_stop_with_file_line_and_page(self):
        items, notes = self.items(
            "LaTeX Warning: Reference `nowhere' on page 1 undefined on input line 4.\n\n"
            "LaTeX Warning: Citation 'nobody' on page 1 undefined on input line 5.\n\n"
            "Package natbib Warning: Citation `other' on page 1 undefined on input line 6.\n\n")
        self.assertEqual([entry["kind"] for entry in items],
                         ["undefined reference", "undefined citation", "undefined citation"])
        self.assertTrue(all(entry["stop"] for entry in items))
        self.assertEqual(latexlog.describe(items[0]), "undefined reference 'nowhere' (art.tex:4, page 1)")
        self.assertEqual(notes, [])

    def test_the_summary_of_undefined_references_is_not_a_rerun(self):
        items, _ = self.items("LaTeX Warning: There were undefined references.\n\n")
        self.assertEqual(items, [])

    def test_a_pending_rerun_stops_and_its_continuation_lines_are_kept(self):
        items, _ = self.items(
            "Package biblatex Warning: Please (re)run Biber on the file:\n(biblatex)                art\n"
            "(biblatex)                and rerun LaTeX afterwards.\n\n"
            "LaTeX Warning: Label(s) may have changed. Rerun to get cross-references right.\n\n")
        self.assertEqual([entry["kind"] for entry in items], ["rerun", "rerun"])
        self.assertIn("Please (re)run Biber on the file: art and rerun LaTeX afterwards.", items[0]["message"])

    def test_a_missing_font_family_stops_and_a_missing_shape_warns(self):
        items, _ = self.items(
            "LaTeX Font Warning: Font shape `T1/zzz/m/n' undefined\n(Font)              using `T1/cmr/m/n' instead on input line 5.\n\n"
            "LaTeX Font Warning: Font shape `OT1/cmr/bx/sc' undefined\n(Font)              using `OT1/cmr/bx/n' instead on input line 6.\n\n"
            "LaTeX Font Warning: Font shape `OT1/cmss/m/n' in size <4> not available\n(Font)              size <5> substituted on input line 7.\n\n")
        self.assertEqual([(entry["kind"], entry["stop"], entry["line"]) for entry in items],
                         [("missing font", True, 5), ("font shape", False, 6)])

    def test_a_character_missing_from_a_font_stops_once_with_a_count(self):
        missing = "Missing character: There is no \u2265 (U+2265) in font [lmroman10-regular]:mapping=tex-text;!\n"
        items, _ = self.items(missing * 3 + "Missing character: There is no \u2713 (U+2713) in font [lmroman10-regular]:mapping=tex-text;!\n")
        self.assertEqual(len(items), 2)
        self.assertIn("has no \u2265 (U+2265); it is not in the PDF (3 times", items[0]["message"])
        self.assertNotIn("times", items[1]["message"])

    def test_overfull_boxes_warn_above_the_threshold_only(self):
        items, _ = self.items(
            "Overfull \\hbox (0.5pt too wide) in paragraph at lines 8--8\n[]\\OT1/cmr/m/n/10 tiny\n\n"
            "Overfull \\hbox (12.3pt too wide) in paragraph at lines 9--11\n[]\\OT1/cmr/m/n/10 wide\n\n"
            "Overfull \\vbox (115.54329pt too high) detected at line 15\n []\n\n")
        self.assertEqual([latexlog.describe(entry) for entry in items], [
            "overfull \\hbox 12.3 pt too wide (input lines 9--11) (art.tex:9, page 1)",
            "overfull \\vbox 115.5 pt too high (art.tex:15, page 1)",
        ])
        self.assertFalse(any(entry["stop"] for entry in items))
        self.assertEqual(len(self.items("Overfull \\hbox (0.5pt too wide) in paragraph at lines 8--8\n[]x\n\n",
                                        min_overfull=0.1)[0]), 1)

    def test_box_content_does_not_move_the_file_or_the_page(self):
        items, _ = self.items(
            "(./chapter.tex\nOverfull \\hbox (5.0pt too wide) in paragraph at lines 3--3\n[]\\OT1/cmr/m/n/10 text (with [2] an open paren\n\n"
            "LaTeX Warning: Reference `x' on page 1 undefined on input line 4.\n\n) [1] [2]\n"
            "LaTeX Warning: Reference `y' on page 3 undefined on input line 9.\n\n")
        self.assertEqual([(entry["file"], entry["page"]) for entry in items],
                         [("chapter.tex", 1), ("chapter.tex", 1), ("art.tex", 3)])

    def test_biber_errors_stop_and_warnings_warn(self):
        blg = ("[0] Config.pm:307> INFO - This is Biber 2.19\n"
               "[281] Utils.pm:410> ERROR - BibTeX subsystem: refs.bib, line 3, syntax error: found \"journal\"\n"
               "[282] Biber.pm:136> WARN - I didn't find a database entry for 'nobody'\n"
               "[283] Biber.pm:136> INFO - ERRORS: 1\n")
        items, _ = self.items("", blg=blg)
        self.assertEqual([(entry["kind"], entry["stop"]) for entry in items],
                         [("biber error", True), ("biber warning", False)])

    def test_bibtex_errors_stop_with_their_bib_line(self):
        blg = ("This is BibTeX, Version 0.99d (TeX Live 2024)\nDatabase file #1: refs.bib\n"
               "I was expecting a `,' or a `}'---line 3 of file refs.bib\n :  \n :  journal={J}}\n"
               "I'm skipping whatever remains of this entry\nWarning--I didn't find a database entry for \"nobody\"\n"
               "(There was 1 error message)\n")
        items, _ = self.items("", blg=blg)
        self.assertEqual(latexlog.describe(items[0]), "BibTeX: I was expecting a `,' or a `}' (refs.bib:3)")
        self.assertTrue(items[0]["stop"])
        self.assertEqual((items[1]["kind"], items[1]["stop"]), ("bibtex warning", False))

    def test_a_beamer_log_gets_the_render_note(self):
        _, notes = self.items("Document Class: beamer 2024/01/06 v3.71 A class for typesetting presentations\n")
        self.assertEqual(len(notes), 1)
        self.assertIn("Render the slides", notes[0])

    def test_errors_are_given_once_up_to_their_input_line(self):
        block = ("! Font \\TU/NoSuchFontXYZ(0)/m/n/10=name:NoSuchFontXYZ at 10pt not loadable: metric data not found.\n"
                 "<to be read again> \n                   relax \nl.4 \\begin\n            {document}\n")
        write(self.log, HEAD + block + block + "! Package fontspec Error: \n(fontspec) The font cannot be found\n\n"
              "For immediate help type H <return>.\n" + TAIL)
        found = latexlog.errors(self.log)
        self.assertEqual(found.count("l.4 \\begin"), 1)
        self.assertNotIn("For immediate help type H <return>.", found)
        self.assertIn("(fontspec) The font cannot be found", found)

    def test_problems_and_warnings_split_the_items(self):
        write(self.log, HEAD + "LaTeX Warning: Reference `x' on page 1 undefined on input line 4.\n\n"
              "Overfull \\hbox (5.0pt too wide) in paragraph at lines 3--3\n[]x\n\n" + TAIL)
        self.assertEqual(latexlog.problems(self.log), ["undefined reference 'x' (art.tex:4, page 1)"])
        self.assertEqual(len(latexlog.warnings(self.log)), 1)
        self.assertEqual(latexlog.problems(self.log + ".missing"), [self.log + ".missing could not be read"])


class LayoutTest(unittest.TestCase):
    def test_the_script_is_python_3_6_and_the_skill_names_what_exists(self):
        with open(SCRIPT, encoding="utf-8") as handle:
            ast.parse(handle.read(), feature_version=(3, 6))
        with open(os.path.join(HERE, "..", "skills", "latex", "SKILL.md"), encoding="utf-8") as handle:
            skill = handle.read()
        self.assertTrue(skill.startswith("---\nname: latex\ndescription: "))
        self.assertIn("Use when", skill.split("---")[1])
        self.assertIn("../harness/latexlog.py", skill)
        figures = os.path.join(HERE, "..", "skills", "figures")
        self.assertTrue(os.path.isfile(os.path.join(
            figures, "vendor", "scientific-visualization", "scripts", "image_metadata.py")))
        self.assertTrue(os.path.isfile(os.path.join(figures, "references", "external.md")))
        self.assertIn("Noi1r", skill)


class CommandTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.folder = self.temporary.name

    def tearDown(self):
        self.temporary.cleanup()

    def run_script(self, *arguments):
        return subprocess.run([sys.executable, "-B", SCRIPT] + list(arguments), cwd=self.folder,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)

    def test_exit_status_says_whether_anything_stops(self):
        write(os.path.join(self.folder, "clean.log"), HEAD + TAIL)
        write(os.path.join(self.folder, "bad.log"), HEAD + "LaTeX Warning: Citation `x' on page 1 undefined on input line 2.\n" + TAIL)
        self.assertEqual(self.run_script("clean.log").returncode, 0)
        bad = self.run_script("bad.log")
        self.assertEqual(bad.returncode, 1)
        self.assertIn("stop: undefined citation 'x' (art.tex:2, page 1)", bad.stdout)
        self.assertEqual(self.run_script("none.log").returncode, 2)

    def build(self, name, text):
        write(os.path.join(self.folder, name + ".tex"), text)
        environment = dict(os.environ, max_print_line="10000")
        subprocess.run(["latexmk", "-pdf", "-interaction=nonstopmode", name + ".tex"], cwd=self.folder,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=environment)
        return self.run_script(name + ".log")

    @unittest.skipIf(shutil.which("latexmk") is None, "latexmk is not installed")
    def test_a_beamer_block_overflow_is_listed_on_its_slide(self):
        result = self.build("deck", "\\documentclass{beamer}\n\\begin{document}\n\\begin{frame}{One}\nShort.\n\\end{frame}\n"
                                    "\\begin{frame}{Two}\n\\begin{block}{B}\n\\rule{14cm}{1cm}\n\\end{block}\n\\end{frame}\n"
                                    "\\end{document}\n")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r"warn: overfull \\hbox [\d.]+ pt too wide \(deck\.tex:\d+, page 2\)")
        self.assertIn("note: Beamer:", result.stdout)

    @unittest.skipIf(shutil.which("latexmk") is None, "latexmk is not installed")
    def test_an_undefined_reference_in_a_real_build_stops(self):
        result = self.build("art", "\\documentclass{article}\n\\begin{document}\nSee \\ref{nowhere}.\n\\end{document}\n")
        self.assertEqual(result.returncode, 1)
        self.assertIn("stop: undefined reference 'nowhere' (art.tex:3, page 1)", result.stdout)


if __name__ == "__main__":
    unittest.main()
