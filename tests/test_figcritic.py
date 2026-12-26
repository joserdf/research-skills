"""Tests for skills/harness/figcritic.py. Standard library only, so they also run on Python 3.6.

The measurement (PyMuPDF) and the structure round trip (RDKit) run through uv;
the tests that need them skip when uv or their packages are not available.
"""

import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, "..", "skills", "harness")
SCRIPT = os.path.join(TOOLS, "figcritic.py")
sys.dont_write_bytecode = True
sys.path.insert(0, TOOLS)
import figcritic  # noqa: E402

GOOD = {"kind": "vector", "width_mm": 89.0, "height_mm": 60.0, "fonts": [{"name": "Helvetica", "type": "TrueType",
        "embedded": True}], "text_pt": [7.0], "line_pt": [0.5], "colours": [{"colour": "#4477AA", "stroke": 2}]}


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


class FigcriticTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = os.path.join(os.path.realpath(self.temporary.name), "experiment")
        self.figures = os.path.join(self.root, "figures")
        os.makedirs(self.figures)
        self.cwd = os.getcwd()
        os.chdir(self.root)
        # the pictures for the critic go to a temporary folder; keep them, and what is printed, inside the test's
        self.tempdir, tempfile.tempdir = tempfile.tempdir, os.path.realpath(self.temporary.name)
        self.streams, sys.stdout, sys.stderr = (sys.stdout, sys.stderr), io.StringIO(), io.StringIO()
        self.measure, self.roundtrip = figcritic.measure, figcritic.roundtrip
        self.measured = dict(GOOD)
        figcritic.measure = lambda output, picture, width_mm=None: (self.measured, None)

    def tearDown(self):
        figcritic.measure, figcritic.roundtrip = self.measure, self.roundtrip
        sys.stdout, sys.stderr = self.streams
        tempfile.tempdir = self.tempdir
        os.chdir(self.cwd)
        self.temporary.cleanup()

    def plot(self, name="curve"):
        for extension in (".py", ".csv", ".pdf"):
            write(os.path.join("figures", name + extension), "x\n")
        return os.path.join("figures", name + ".pdf")

    def judge(self, output, finding=None):
        """Play the critic: name it on the last round and add one finding."""
        path = figcritic.stem_of(output) + ".critique.md"
        text = read(path).replace("**Critic:** not yet", "**Critic:** fresh subagent, a model")
        write(path, text + (finding + "\n" if finding else ""))
        return path

    def approve(self, stem):
        path = stem + ".plan.md"
        text = read(path).replace("**Approved:** never", "**Approved:** 2026-12-17")
        write(path, text.replace("(<TeX Live year>)", "(TeX Live 2023)"))

    def test_plan_writes_a_diagram_its_style_and_the_plan(self):
        figcritic.plan("figures/flow", "diagram")
        for name in ("flow.plan.md", "flow.tex", "figstyle.sty"):
            self.assertTrue(os.path.isfile(os.path.join("figures", name)), name)
        plan = read("figures/flow.plan.md")
        self.assertIn("**Kind:** diagram", plan)
        self.assertIn("- figures/flow.tex\n- figures/figstyle.sty\n", plan)
        self.assertIn("\\usepackage{figstyle}", read("figures/flow.tex"))
        with self.assertRaises(figcritic.Refusal):
            figcritic.plan("figures/flow", "diagram")
        with self.assertRaises(figcritic.Refusal):
            figcritic.plan("plots/flow", "diagram")

    def test_a_plan_holds_only_when_approved_and_pinned(self):
        figcritic.plan("figures/flow", "diagram")
        found = " ".join(figcritic.plan_problems("figures/flow"))
        for message in ("the plan is not approved", "Build must give", "figures/flow.tex has no sha256"):
            self.assertIn(message, found)
        self.approve("figures/flow")
        figcritic.pin("figures/flow.plan.md")
        self.assertEqual(figcritic.plan_problems("figures/flow"), [])
        write("figures/flow.tex", read("figures/flow.tex") + "% changed\n")
        self.assertIn("changed since it was pinned", " ".join(figcritic.plan_problems("figures/flow")))
        os.remove("figures/figstyle.sty")
        with self.assertRaises(figcritic.Refusal):
            figcritic.pin("figures/flow.plan.md")

    def test_a_hand_made_figure_needs_its_source_and_the_users_sign_off(self):
        figcritic.plan("figures/cell", "hand-made")
        self.approve("figures/cell")
        found = " ".join(figcritic.plan_problems("figures/cell"))
        self.assertIn("needs Source", found)
        self.assertIn("needs Signed off", found)
        self.assertNotIn("Build must give", found)
        plan = read("figures/cell.plan.md").replace("<the editable file, or the link to it>", "https://biorender.com/x")
        write("figures/cell.plan.md", plan.replace("**Signed off:** never", "**Signed off:** 2026-12-17"))
        self.assertEqual(figcritic.plan_problems("figures/cell"), [])

    def test_a_figure_that_is_neither_a_plot_nor_planned_is_refused(self):
        write("figures/photo.png", "x")
        self.assertIn("needs figures/photo.plan.md", " ".join(figcritic.problems(["figures/photo.png"])))
        with self.assertRaises(figcritic.Refusal):
            figcritic.critique_round("figures/photo.png", None)

    def test_a_round_pins_the_figure_and_records_failed_measurements(self):
        output = self.plot()
        self.measured = dict(GOOD, text_pt=[4.0, 7.0], fonts=[{"name": "DejaVuSans", "type": "Type3", "embedded": False}])
        figcritic.critique_round(output, None)
        text = read("figures/curve.critique.md")
        self.assertIn("## Round 1\n", text)
        self.assertIn("**Sha256:** " + figcritic.sha256(output), text)
        self.assertIn("**Profile:** baseline", text)
        self.assertIn("- M1 [measured] text of 4 pt, below 5 pt -- open", text)
        self.assertIn("- M2 [measured] fonts not embedded: DejaVuSans -- open", text)
        found = " ".join(figcritic.problems([output]))
        self.assertIn("no critic has judged round 1", found)
        self.assertIn("open findings: M1, M2", found)

    def test_the_gate_passes_a_judged_round_of_the_figure_as_it_is(self):
        output = self.plot()
        figcritic.critique_round(output, None)
        path = self.judge(output, "- F1 [readability] the labels overlap -- open")
        self.assertIn("open findings: F1", " ".join(figcritic.problems([output])))
        write(path, read(path).replace("-- open", "-- kept:"))
        self.assertIn("need the user's reason: F1", " ".join(figcritic.problems([output])))
        write(path, read(path).replace("-- kept:", "-- kept: the overlap is at an empty bin"))
        self.assertEqual(figcritic.problems([output]), [])
        write(path, read(path) + "- F2 [style] too blue -- kept: as the author likes\n")
        self.assertIn("the axis of F2 must be one of", " ".join(figcritic.problems([output])))
        write(path, read(path).replace("- F2 [style] too blue -- kept: as the author likes\n", ""))
        write(output, "redrawn\n")
        self.assertIn("round 1 is not of curve.pdf as it is now", " ".join(figcritic.problems([output])))

    def test_only_the_last_round_counts(self):
        output = self.plot()
        figcritic.critique_round(output, None)
        self.judge(output, "- F1 [faithfulness] a series is missing -- open")
        write(output, "fixed\n")
        figcritic.critique_round(output, None)
        self.judge(output)
        self.assertIn("## Round 2\n", read("figures/curve.critique.md"))
        self.assertEqual(figcritic.problems([output]), [])

    def test_a_fourth_round_needs_the_users_word(self):
        output = self.plot()
        for _ in range(3):
            figcritic.critique_round(output, None)
        with self.assertRaises(figcritic.Refusal) as refused:
            figcritic.critique_round(output, None)
        self.assertIn("already has 3 rounds", str(refused.exception))
        with self.assertRaises(figcritic.Refusal) as refused:
            figcritic.critique_round(output, None, more=True)
        self.assertIn("--more takes the words", str(refused.exception))
        figcritic.critique_round(output, None, more="user:  one more round,  please")
        text = read("figures/curve.critique.md")
        self.assertIn("## Round 4\n", text)
        self.assertIn("**More:** user: one more round, please\n", text)

    def test_the_ledger_lists_kept_findings_and_a_recurs_mark_must_name_one(self):
        output = self.plot()
        figcritic.critique_round(output, None)
        path = figcritic.stem_of(output) + ".critique.md"
        self.assertIn("Nothing kept yet.", figcritic.ledger(path))
        self.judge(output, "- F1 [aesthetics] the palette is loud -- kept: house style")
        ledger = figcritic.ledger(path)
        self.assertIn("- round 1 F1 [aesthetics] the palette is loud -- kept: house style", ledger)
        figcritic.critique_round(output, None)
        self.judge(output, "- F1 [aesthetics] loud palette (recurs round 1 F1: it now hides the error bars) -- kept: still house style")
        self.assertEqual(figcritic.problems([output]), [])
        figcritic.critique_round(output, None, more="user: go on")
        self.judge(output, "- F1 [readability] small ticks (recurs round 1 F2: they shrank) -- addressed")
        self.assertTrue(any("round 1 F2 is not a finding the user kept" in problem
                            for problem in figcritic.problems([output])))
        text = read(path).replace("(recurs round 1 F2: they shrank)", "(recurs round 2 F1:)")
        write(path, text)
        self.assertTrue(any("must say what is new" in problem for problem in figcritic.problems([output])))
        write(path, text.replace("(recurs round 2 F1:)", "(recurs F1)"))
        self.assertTrue(any("a recurs mark reads" in problem for problem in figcritic.problems([output])))

    def test_a_failed_measurement_is_an_open_finding(self):
        output = self.plot()
        figcritic.measure = lambda output, picture, width_mm=None: (None, "uv is not installed")
        figcritic.critique_round(output, None)
        self.assertIn("- M1 [measured] measurement failed: uv is not installed -- open", read("figures/curve.critique.md"))

    def test_a_structure_needs_a_passing_round_trip(self):
        write("data/mol.smi", "CCO ethanol\n")
        figcritic.plan("figures/mol", "structure")
        plan = read("figures/mol.plan.md").replace("- <path from the folder that holds figures/>", "- data/mol.smi")
        write("figures/mol.plan.md", plan.replace("<command> (<tool> <version>)", "uv run figures/mol.py (RDKit 2026.03.6)"))
        self.approve("figures/mol")
        figcritic.pin("figures/mol.plan.md")
        write("figures/mol.png", "png")
        self.measured = dict(GOOD, kind="raster", fonts=[], text_pt=[], line_pt=[], colours=[], dpi=300)
        figcritic.roundtrip = lambda stem, output: ({"drawn": "CC", "input": "CCO", "same": False}, None)
        figcritic.critique_round("figures/mol.png", None)
        self.judge("figures/mol.png")
        text = read("figures/mol.critique.md")
        self.assertIn("**Round trip:** failed", text)
        self.assertIn("the drawing reads back as CC, the input is CCO -- open", text)
        self.assertIn("the molecule read back from the drawing is not its input",
                      " ".join(figcritic.problems(["figures/mol.png"])))
        figcritic.roundtrip = lambda stem, output: ({"drawn": "CCO", "input": "CCO", "same": True}, None)
        figcritic.critique_round("figures/mol.png", None)
        self.judge("figures/mol.png")
        self.assertEqual(figcritic.problems(["figures/mol.png"]), [])

    def test_measurements_against_the_baseline_and_a_profile(self):
        limits = dict(figcritic.voice_module().BASELINE)
        self.assertEqual(figcritic.measured_findings(GOOD, limits, "plot"), [])
        wide = dict(GOOD, width_mm=200.0, line_pt=[0.1], colours=[{"colour": "#FF0000", "fill": 1},
                                                                  {"colour": "#808080", "fill": 1}])
        found = figcritic.measured_findings(wide, limits, "plot")
        self.assertIn("200 mm wide, wider than the widest venue width, 190 mm", found)
        self.assertIn("lines of 0.1 pt, below 0.25 pt", found)
        self.assertIn("colours outside the palette: #FF0000 (nearest #D55E00)", found)
        self.assertEqual([line for line in figcritic.measured_findings(wide, limits, "render") if "colours" in line], [])
        raster = {"kind": "raster", "width_mm": 80.0, "dpi": 150, "fonts": [], "text_pt": [], "line_pt": [], "colours": []}
        self.assertEqual(figcritic.measured_findings(raster, limits, "image"), ["150 dpi at its printed size, below 300"])
        unknown = dict(raster)
        del unknown["width_mm"]
        self.assertIn("the printed width is unknown", figcritic.measured_findings(unknown, limits, "image")[0])
        profile = dict(limits, venues={"thesis": {"width_mm": 150.0, "font_min_pt": 8.0}}, font_min_pt=8.0)
        found = figcritic.measured_findings(dict(GOOD, width_mm=160.0), profile, "plot")
        self.assertEqual(found, ["160 mm wide, wider than the widest venue width, 150 mm", "text of 7 pt, below 8 pt"])

    def test_a_round_says_what_it_could_not_check(self):
        limits = dict(figcritic.voice_module().BASELINE)
        self.assertEqual(figcritic.unmeasured(GOOD, limits, "plot"), [])
        bare = dict(GOOD, text_pt=[], line_pt=[], colours=[])
        self.assertEqual(figcritic.unmeasured(bare, limits, "diagram"), [
            "text sizes: no text was found", "line weights: no lines were found", "colours: none were found"])
        self.assertEqual(figcritic.unmeasured(GOOD, dict(limits, palette=[]), "plot"),
                         ["colours: the profile defines no palette"])
        raster = {"kind": "raster", "width_mm": 80.0, "fonts": [], "text_pt": [], "line_pt": [], "colours": []}
        self.assertEqual(figcritic.unmeasured(raster, limits, "image"), [
            "text sizes and line weights: a raster image carries none to measure", "resolution: no dpi was measured",
            "colours: a image is not held to the palette"])
        output = self.plot()
        self.measured = dict(GOOD, line_pt=[])
        figcritic.critique_round(output, None)
        text = read("figures/curve.critique.md")
        self.assertIn("**Measured:** pass\n**Not checked:** line weights: no lines were found\n", text)
        self.judge(output)
        self.assertEqual(figcritic.problems([output]), [])

    def test_the_command_line_checks_figures(self):
        output = self.plot()
        run = subprocess.run([sys.executable, SCRIPT, "check", output], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             universal_newlines=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        self.assertEqual(run.returncode, 1)
        self.assertIn("there is no critique, figures/curve.critique.md", run.stderr)

    @unittest.skipIf(shutil.which("uv") is None or shutil.which("latexmk") is None, "uv or latexmk is not installed")
    def test_a_built_diagram_is_measured_for_real(self):
        figcritic.measure = self.measure
        figcritic.plan("figures/flow", "diagram")
        built = subprocess.run(["latexmk", "-pdf", "-interaction=nonstopmode", "flow.tex"], cwd=self.figures,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.assertEqual(built.returncode, 0)
        first = figcritic.sha256("figures/flow.pdf")
        os.remove("figures/flow.pdf")
        subprocess.run(["latexmk", "-pdf", "-interaction=nonstopmode", "flow.tex"], cwd=self.figures,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.assertEqual(figcritic.sha256("figures/flow.pdf"), first, "a rebuilt diagram must have the same sha256")
        figcritic.critique_round("figures/flow.pdf", None)
        text = read("figures/flow.critique.md")
        if "measurement failed" in text:
            self.skipTest("measure_figure.py could not run (no PyMuPDF in the uv cache and no network)")
        self.assertIn("**Measured:** pass", text)


LIMITS = {"page": {"width_mm": 1189.0, "height_mm": 841.0, "margin_mm": 5.0},
          "type": {"title_pt": 72.0, "heading_pt": 48.0, "body_pt": 28.0, "caption_pt": 24.0, "footer_pt": 24.0},
          "grid": {"columns": 3.0, "gutter_mm": 29.7, "side_mm": 29.7}, "column_mm": 356.7, "raster_min_dpi": 300}


def line(text, size, x0, y0, x1, y1):
    return {"text": text, "size": size, "bbox_mm": [x0, y0, x1, y1]}


def poster(lines, images=(), width=1189.0, height=841.0, pages=1, embedded=True):
    return {"kind": "vector", "width_mm": width, "height_mm": height, "pages": pages,
            "fonts": [{"name": "Lato-Light", "type": "TrueType", "embedded": embedded}],
            "layout": {"lines": list(lines), "images": list(images)}}


GOOD_LINES = [line("A title", 74.0, 300, 20, 890, 50), line("Question", 51.4, 150, 120, 240, 140),
              line("Body text", 29.75, 30, 150, 380, 162), line("More body", 29.75, 30, 165, 380, 177),
              line("A caption", 24.8, 420, 400, 760, 410)]


class PosterFindingsTest(unittest.TestCase):
    def test_a_poster_within_every_limit_has_no_finding(self):
        self.assertEqual(figcritic.poster_findings(poster(GOOD_LINES), LIMITS), [])

    def test_a_poster_built_smaller_is_measured_at_print_size(self):
        half = [dict(item, size=item["size"] / 2, bbox_mm=[value / 2 for value in item["bbox_mm"]]) for item in GOOD_LINES]
        self.assertEqual(figcritic.poster_findings(poster(half, width=594.5, height=420.5), LIMITS), [])

    def test_type_below_the_floors(self):
        lines = [line("Title", 60.0, 300, 20, 890, 50), line("Body", 22.0, 30, 150, 380, 162),
                 line("Body", 22.0, 30, 165, 380, 177), line("Tiny", 12.0, 30, 180, 100, 185)]
        found = " | ".join(figcritic.poster_findings(poster(lines), LIMITS))
        self.assertIn("text of 12 pt at print size, below 24 pt: 'Tiny'; 'Body'; 'Body'", found)
        self.assertIn("the largest text is 60 pt at print size, below the title's 72 pt", found)
        self.assertIn("most text lines are 22 pt at print size, below the body's 28 pt", found)

    def test_page_margin_gutter_overlap_images_and_fonts(self):
        lines = GOOD_LINES + [line("At the edge", 29.75, 2, 300, 200, 312), line("In a gutter", 29.75, 395, 320, 500, 332),
                              line("Over it", 29.75, 30, 152, 380, 164)]
        images = [{"bbox_mm": [420, 200, 760, 380], "pixels": [800, 420]}]
        found = " | ".join(figcritic.poster_findings(poster(lines, images, embedded=False), LIMITS))
        self.assertIn("1 text lines or images inside the printer's 5 mm margin: 'At the edge'", found)
        self.assertIn("1 text lines start or end in a gutter of the 3-column grid: 'In a gutter'", found)
        self.assertIn("pairs of text lines overlap: 'Body text' over 'Over it'", found)
        self.assertIn("1 placed images below 300 ppi at print size: '800 x 420 px at 60 ppi'", found)
        self.assertIn("fonts not embedded: Lato-Light", found)
        found = " | ".join(figcritic.poster_findings(poster(GOOD_LINES, width=841.0, height=1189.0, pages=2), LIMITS))
        self.assertIn("2 pages: a poster is one page", found)
        self.assertIn("the page is 841 x 1189 mm, not the shape of the profile's 1189 x 841 mm page", found)
        self.assertNotIn("margin", found)

    def test_the_baseline_checks_type_resolution_pages_overlap_and_fonts_only(self):
        limits = {"type": {"title_pt": 72.0, "body_pt": 24.0, "caption_pt": 18.0}, "raster_min_dpi": 300}
        lines = GOOD_LINES + [line("At the edge", 29.75, 0, 300, 200, 312)]
        self.assertEqual(figcritic.poster_findings(poster(lines, width=500.0, height=500.0), limits), [])

    def test_a_poster_round_writes_its_critique_and_the_gate_reads_it(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        folder = os.path.realpath(temporary.name)
        pdf, critique = os.path.join(folder, "poster.pdf"), os.path.join(folder, "poster.critique.md")
        write(pdf, "x\n")
        saved, streams = figcritic.measure, (sys.stdout, sys.stderr)
        figcritic.measure = lambda output, picture, width_mm=None, layout=False: (poster(GOOD_LINES[1:]), None)
        sys.stdout, sys.stderr = io.StringIO(), io.StringIO()
        try:
            figcritic.poster_round(pdf, critique)
        finally:
            figcritic.measure = saved
            sys.stdout, sys.stderr = streams
        text = read(critique)
        self.assertIn("- M1 [measured] the largest text is 51.4 pt at print size, below the title's 72 pt -- open", text)
        found = " ".join(figcritic.critique_problems(pdf, critique))
        self.assertIn("no critic has judged round 1", found)
        self.assertIn("open findings: M1", found)
        write(critique, text.replace("**Critic:** not yet", "**Critic:** fresh subagent")
              .replace("-- open", "-- kept: the title is an image of the logo"))
        self.assertEqual(figcritic.critique_problems(pdf, critique), [])


SLIDES_LIMITS = {"type": {"title_pt": 24.0, "body_pt": 18.0, "caption_pt": 12.0}, "raster_min_dpi": 300}


def slide(text, size, x0, y0, x1, y1, colour=None):
    line = {"text": text, "size": size, "bbox_mm": [x0, y0, x1, y1], "words": len(text.split())}
    if colour:
        line["colour"] = colour
    return line


def page(lines, images=(), width=160.0, height=90.0, embedded=True, colours=()):
    return {"width_mm": width, "height_mm": height,
            "fonts": [{"name": "LMSans10-Regular", "type": "Type 1", "embedded": embedded}],
            "colours": [dict(colour=colour, text=1) for colour in colours],
            "layout": {"lines": list(lines), "images": list(images)}}


def deck(*pages):
    return {"kind": "vector", "width_mm": 160.0, "height_mm": 90.0, "pages": len(pages), "each_page": list(pages)}


FRAME = [slide("Docking finds the pose", 28.0, 8, 6, 120, 16), slide("• We docked every ligand", 20.0, 8, 20, 100, 27),
         slide("• The pose is found", 20.0, 8, 30, 90, 37)]


class SlidesFindingsTest(unittest.TestCase):
    def test_a_deck_within_every_limit_has_no_finding(self):
        images = [{"bbox_mm": [20, 40, 120, 85], "pixels": [1400, 630]}]
        self.assertEqual(figcritic.slides_findings(deck(page(FRAME), page(FRAME, images)), SLIDES_LIMITS), [])

    def test_type_below_the_floors(self):
        small = FRAME + [slide("n = 12", 10.0, 8, 60, 30, 64)]
        untitled = [slide("A topic", 20.0, 8, 6, 60, 13), slide("Some text", 20.0, 8, 20, 60, 27)]
        found = " | ".join(figcritic.slides_findings(deck(page(small), page(untitled)), SLIDES_LIMITS))
        self.assertIn("text of 10 pt, below 12 pt: 'page 1: n = 12'", found)
        self.assertIn("1 pages whose largest text is below the title's 24 pt: 'page 2: 20 pt'", found)
        self.assertNotIn("most text lines", found)
        crammed = [slide("Title", 28.0, 8, 6, 60, 16)] + [slide("Line {}".format(n), 14.0, 8, 20 + 5 * n, 60, 24 + 5 * n)
                                                        for n in range(5)]
        found = " | ".join(figcritic.slides_findings(deck(page(crammed)), SLIDES_LIMITS))
        self.assertIn("most text lines of the deck are 14 pt, below the body's 18 pt", found)

    def test_margins_overlap_images_fonts_and_page_shape(self):
        lines = FRAME + [slide("At the edge", 20.0, 2, 50, 40, 57), slide("Over it", 20.0, 8, 21, 100, 28),
                         slide("Off the page", 20.0, 8, 85, 60, 92)]
        images = [{"bbox_mm": [20, 40, 120, 85], "pixels": [400, 180]}]
        found = " | ".join(figcritic.slides_findings(deck(page(lines, images, embedded=False)), SLIDES_LIMITS))
        self.assertIn("2 text lines past the slides' margins: 'page 1: At the edge'; 'page 1: Off the page'", found)
        self.assertIn("pairs of text lines overlap: 'page 1: • We docked every ligand' over 'Over it'", found)
        self.assertIn("1 placed images below 300 ppi: 'page 1: 400 x 180 px at 102 ppi'", found)
        self.assertIn("fonts not embedded: LMSans10-Regular", found)
        found = " | ".join(figcritic.slides_findings(deck(page(FRAME, width=128.0, height=96.0)), SLIDES_LIMITS))
        self.assertIn("1 pages are not the 160 x 90 mm of the slides template: page 1 is 128 x 96 mm", found)
        self.assertEqual(figcritic.slides_findings(deck(), SLIDES_LIMITS), ["no page was measured"])

    def test_a_frame_over_the_budget_and_the_frames_exempt_from_it(self):
        bullets = [slide("• Point {}".format(n), 20.0, 8, 20 + 6 * n, 60, 25 + 6 * n) for n in range(8)]
        wordy = [slide(" ".join(["word"] * 12), 20.0, 8, 20 + 6 * n, 150, 25 + 6 * n) for n in range(4)]
        found = " | ".join(figcritic.slides_findings(deck(
            page([slide("Eight points", 28.0, 8, 6, 60, 16)] + bullets),
            page([slide("Many words", 28.0, 8, 6, 60, 16)] + wordy)), SLIDES_LIMITS))
        self.assertIn("2 frames hold more than 7 bullets or 40 words of body text: "
                      "'page 1 (Eight points): 8 bullets, 16 words'; 'page 2 (Many words): 0 bullets, 48 words'", found)
        exempt = deck(page([slide("Backup: Docking finds the pose", 28.0, 8, 6, 120, 16)] + bullets),
                      page([slide("References", 28.0, 8, 6, 60, 16)] + wordy))
        self.assertEqual(figcritic.slides_findings(exempt, SLIDES_LIMITS), [])

    def test_dark_text_under_the_contrast_floor_on_the_white_page(self):
        # Beamer's default alert red is 4.0:1 on white; its structure blue 9.27:1 and #BF0000 6.53:1 pass.
        # The pure red shares a line led by another colour: the page's colours still list it.
        lines = [slide("Docking finds the pose", 28.0, 8, 6, 120, 16, "#3333B3"),
                 slide("A dark red claim and a red one", 20.0, 8, 20, 60, 27, "#BF0000"),
                 slide("A red claim", 20.0, 8, 30, 60, 37, "#FF0000")]
        colours = ["#000000", "#3333B3", "#BF0000", "#FF0000", "#FFFFFF"]
        found = figcritic.slides_findings(deck(page(lines[:2], colours=colours), page(lines, colours=colours)),
                                          SLIDES_LIMITS)
        self.assertEqual(found, ["2 text colours below 4.5:1 contrast on the white page: "
                                 "'page 1: #FF0000, 4.0:1'; 'page 2: #FF0000, 4.0:1 (A red claim)'"])

    def test_a_dark_profile_page_mirrors_the_contrast_check_and_flags_colours_off_the_profile(self):
        roles = {"page": "#1E2A38", "text": "#F5F6FA", "heading": "#F2C14E", "accent": "#8FD3FF",
                 "alert": "#FF8A80", "example": "#A5E887", "banner": "#F2C14E", "bannertext": "#1E2A38"}
        limits = dict(SLIDES_LIMITS, colour=roles, palette=["#0072B2", "#D55E00"])
        # #0072B2 is 2.8:1 on the dark page; #1E2A38 is the banner's text, on the band; #77AADD reads at
        # 5.9:1 but is in no role or palette; #333333 is a grey, 1.2:1, taken to sit on a fill.
        lines = [slide("Docking finds the pose", 28.0, 8, 6, 120, 16, "#F2C14E")]
        colours = ["#F5F6FA", "#F2C14E", "#0072B2", "#1E2A38", "#77AADD", "#333333"]
        found = figcritic.slides_findings(deck(page(lines, colours=colours), page(lines, colours=["#77AADD"])), limits)
        self.assertEqual(found, [
            "1 text colours below 4.5:1 contrast on the page #1E2A38: 'page 1: #0072B2, 2.8:1'",
            "1 text colours are none of the profile's colour roles or palette colours: "
            "#77AADD on pages 1, 2 (nearest #8FD3FF)"])
        # Without a profile there is no palette: nothing is held to roles, and the page is white.
        self.assertEqual(figcritic.slides_findings(deck(page(lines, colours=["#77AADD"])), SLIDES_LIMITS),
                         ["1 text colours below 4.5:1 contrast on the white page: 'page 1: #77AADD, 2.4:1'"])

    def test_a_slides_round_writes_its_critique_and_the_gate_reads_it(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        folder = os.path.realpath(temporary.name)
        pdf, critique = os.path.join(folder, "talk.pdf"), os.path.join(folder, "talk.critique.md")
        write(pdf, "x\n")
        saved, streams = figcritic.measure, (sys.stdout, sys.stderr)
        figcritic.measure = lambda output, picture, width_mm=None, layout=False, pages=False: (
            deck(page(FRAME + [slide("n = 12", 10.0, 8, 60, 30, 64)])), None)
        sys.stdout, sys.stderr = io.StringIO(), io.StringIO()
        try:
            figcritic.slides_round(pdf, critique)
        finally:
            figcritic.measure = saved
            sys.stdout, sys.stderr = streams
        text = read(critique)
        self.assertIn("- M1 [measured] text of 10 pt, below 12 pt: 'page 1: n = 12' -- open", text)
        found = " ".join(figcritic.critique_problems(pdf, critique))
        self.assertIn("no critic has judged round 1", found)
        self.assertIn("open findings: M1", found)
        write(critique, text.replace("**Critic:** not yet", "**Critic:** fresh subagent")
              .replace("-- open", "-- kept: the sample size is read aloud"))
        self.assertEqual(figcritic.critique_problems(pdf, critique), [])

    def test_a_slides_round_refuses_a_profile_that_is_not_for_slides(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        folder = os.path.realpath(temporary.name)
        pdf, profile = os.path.join(folder, "talk.pdf"), os.path.join(folder, "figures-poster.md")
        write(pdf, "x\n")
        shutil.copyfile(os.path.join(HERE, "..", "skills", "voice", "assets", "figures-poster.md"), profile)
        with self.assertRaises(figcritic.Refusal) as refused:
            figcritic.slides_round(pdf, os.path.join(folder, "talk.critique.md"), profile)
        self.assertIn("is not a slides profile", str(refused.exception))


if __name__ == "__main__":
    unittest.main()
