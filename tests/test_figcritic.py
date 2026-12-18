"""Tests for skills/harness/figcritic.py. Standard library only, so they also run on Python 3.6.

The measurement (PyMuPDF) and the structure round trip (RDKit) run through uv;
the tests that need them skip when uv or their packages are not available.
"""

import ast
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

    def test_the_scripts_are_python_3_6(self):
        for name in ("figcritic.py",):
            ast.parse(read(os.path.join(TOOLS, name)), feature_version=(3, 6))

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
        figcritic.critique_round(output, None, more=True)
        self.assertIn("## Round 4\n", read("figures/curve.critique.md"))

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
        self.assertIn("colours outside the palette: #FF0000", found)
        self.assertNotIn("colours outside the palette: #FF0000", figcritic.measured_findings(wide, limits, "render"))
        raster = {"kind": "raster", "width_mm": 80.0, "dpi": 150, "fonts": [], "text_pt": [], "line_pt": [], "colours": []}
        self.assertEqual(figcritic.measured_findings(raster, limits, "image"), ["150 dpi at its printed size, below 300"])
        unknown = dict(raster)
        del unknown["width_mm"]
        self.assertIn("the printed width is unknown", figcritic.measured_findings(unknown, limits, "image")[0])
        profile = dict(limits, venues={"thesis": {"width_mm": 150.0, "font_min_pt": 8.0}}, font_min_pt=8.0)
        found = figcritic.measured_findings(dict(GOOD, width_mm=160.0), profile, "plot")
        self.assertEqual(found, ["160 mm wide, wider than the widest venue width, 150 mm", "text of 7 pt, below 8 pt"])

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


if __name__ == "__main__":
    unittest.main()
