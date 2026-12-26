"""Tests for skills/voice/scripts/voice.py. Standard library only."""

import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.join(HERE, "..", "skills", "voice")
SCRIPT = os.path.join(SKILL, "scripts", "voice.py")


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def filled(template="profile.md"):
    """A template with every section filled in and approved."""
    with open(os.path.join(SKILL, "assets", template), encoding="utf-8") as handle:
        text = handle.read()
    text = text.replace("# Voice: LANGUAGE", "# Voice: English").replace(
        "# Slides voice: LANGUAGE", "# Slides voice: English").replace(
        "# Poster voice: LANGUAGE", "# Poster voice: English").replace(
        "**Approved:** never", "**Approved:** 2026-12-14")
    return text.replace("-->\n", "-->\nFilled from the interview.\n")


def tiny_pdf():
    """A 100 x 50 pt PDF: the word 'Hi' in Helvetica at 6 pt and a red line 0.5 pt wide."""
    stream = b"BT /F1 6 Tf 10 30 Td (Hi) Tj ET\n1 0 0 RG 0.5 w 10 10 m 90 10 l S\n"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 100 50] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"endstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    table = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, table)
    return out


class VoiceTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        root = os.path.realpath(self.temporary.name)
        self.config = os.path.join(root, "config")
        self.project = os.path.join(root, "project")
        self.worktree = os.path.join(self.project, ".worktrees", "2026-01-01-toy")
        os.makedirs(os.path.join(self.project, ".agents", "skills"))
        os.makedirs(self.worktree)
        self.environment = dict(os.environ, XDG_CONFIG_HOME=self.config)

    def tearDown(self):
        self.temporary.cleanup()

    def run_script(self, *arguments):
        return subprocess.run(
            [sys.executable, SCRIPT] + list(arguments), env=self.environment,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
        )

    def test_find_reports_none_without_a_profile(self):
        result = self.run_script("find", "en", "--project", self.worktree)
        self.assertEqual(result.returncode, 1)
        self.assertIn("no en profile", result.stderr)

    def test_find_falls_back_to_the_global_profile(self):
        path = os.path.join(self.config, "research-skills", "voice", "en.md")
        write(path, filled())
        result = self.run_script("find", "en", "--project", self.worktree)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), path + "\tglobal")

    def test_the_project_profile_overrides_the_global_one(self):
        write(os.path.join(self.config, "research-skills", "voice", "pt.md"), filled())
        path = os.path.join(self.project, ".agents", "voice", "pt.md")
        write(path, filled())
        result = self.run_script("find", "pt", "--project", self.worktree)
        self.assertEqual(result.stdout.strip(), path + "\tproject")

    def test_each_language_is_looked_up_on_its_own(self):
        write(os.path.join(self.project, ".agents", "voice", "pt.md"), filled())
        self.assertEqual(self.run_script("find", "en", "--project", self.worktree).returncode, 1)

    def test_a_filled_and_approved_profile_passes(self):
        path = os.path.join(self.project, "en.md")
        write(path, filled())
        result = self.run_script("check", path)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_the_raw_template_fails(self):
        result = self.run_script("check", os.path.join(SKILL, "assets", "profile.md"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("'# Voice: <language>'", result.stderr)
        self.assertIn("not approved", result.stderr)
        self.assertIn("Section '## Words' is empty", result.stderr)
        self.assertNotIn("'## Do not change' is empty", result.stderr)

    def test_a_missing_section_fails(self):
        path = os.path.join(self.project, "en.md")
        write(path, filled().replace("## Claims and hedging", "## Claims"))
        result = self.run_script("check", path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Section '## Claims and hedging' is missing", result.stderr)

    def test_slides_and_figure_profiles_are_found_by_name(self):
        write(os.path.join(self.config, "research-skills", "voice", "figures.md"), filled("figures.md"))
        path = os.path.join(self.project, ".agents", "voice", "slides-pt.md")
        write(path, filled("slides.md"))
        self.assertEqual(self.run_script("find", "slides-pt", "--project", self.worktree).stdout.strip(),
                         path + "\tproject")
        self.assertIn("\tglobal", self.run_script("find", "figures", "--project", self.worktree).stdout)
        self.assertEqual(self.run_script("find", "figures-slides", "--project", self.worktree).returncode, 1)

    def test_a_slides_profile_is_checked_against_its_own_template(self):
        path = os.path.join(self.project, "slides-en.md")
        write(path, filled("slides.md"))
        self.assertEqual(self.run_script("check", path).returncode, 0)
        write(path, filled("slides.md").replace("## Spoken register", "## Register"))
        result = self.run_script("check", path)
        self.assertIn("Section '## Spoken register' is missing", result.stderr)
        result = self.run_script("check", os.path.join(SKILL, "assets", "slides.md"))
        self.assertIn("'# Slides voice: <language>'", result.stderr)

    def test_a_figure_profile_checks_its_settings(self):
        path = os.path.join(self.project, "figures.md")
        write(path, filled("figures.md"))
        result = self.run_script("check", path)
        self.assertEqual(result.returncode, 0, result.stderr)
        broken = (filled("figures.md").replace("[venue.journal]", "[venue.journal]\nheight = 3")
                  .replace("main = #0072B2", "main = blue").replace("ticks = out", "ticks = sideways")
                  .replace("[axes]", "[axis]"))
        write(path, broken)
        result = self.run_script("check", path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("[venue.journal] has an unknown key height", result.stderr)
        self.assertIn("[palette] main must be #RRGGBB", result.stderr)
        self.assertIn("unknown section [axis]", result.stderr)
        write(path, filled("figures.md").replace("min_dpi = 300", "min_dpi = 150")
              .replace("position = top-left", "position = middle").replace("palette = bw", "palette = cpk"))
        result = self.run_script("check", path)
        self.assertIn("[raster] min_dpi must be at least 300", result.stderr)
        self.assertIn("[panels] position must be one of top-left, top-right", result.stderr)
        self.assertIn("[structure] palette must be one of default, bw, cdk, avalon", result.stderr)
        write(path, filled("figures.md").replace("[font]\nfamily = sans-serif\n", "[font]\n"))
        self.assertIn("[font] needs family", self.run_script("check", path).stderr)
        write(path, filled("figures.md").replace("```ini", "```"))
        self.assertIn("exactly one ```ini block", self.run_script("check", path).stderr)

    def test_figures_writes_the_style_files(self):
        path = os.path.join(self.project, ".agents", "voice", "figures.md")
        write(path, filled("figures.md").replace("[venue.journal]", "[venue.slides]\nwidth_mm = 160\n"
                                                 "font_min_pt = 9\nline_min_pt = 0.5\n\n[venue.journal]"))
        out = os.path.join(self.project, "figures")
        result = self.run_script("figures", out, "--project", self.worktree, "--venue", "journal")
        self.assertEqual(result.returncode, 0, result.stderr)
        with open(os.path.join(out, "profile.mplstyle"), encoding="utf-8") as handle:
            style = handle.read()
        self.assertIn("pdf.fonttype : 42", style)
        self.assertIn("figure.figsize : 3.504, 2.628", style)
        self.assertIn("cycler('color', ['0072B2', 'D55E00', '009E73', 'CC79A7', '56B4E9', 'E69F00']) "
                      "+ cycler('ls', ['-', '--', ':', '-.', '-', '--'])", style)
        self.assertIn("axes.spines.top : False", style)
        with open(os.path.join(out, "figstyle.sty"), encoding="utf-8") as handle:
            sty = handle.read()
        self.assertIn("\\definecolor{figmain}{HTML}{0072B2}", sty)
        self.assertIn("fig arrow/.style={-{Stealth}, line width=0.8pt}", sty)
        import json
        with open(os.path.join(out, "structure.json"), encoding="utf-8") as handle:
            structure = json.load(handle)
        self.assertEqual((structure["palette"], structure["acs1996"]), ("bw", True))
        self.assertEqual(result.stdout.count("\n"), 3)
        write(path, filled("figures.md").replace("[structure]\npalette = bw\nacs1996 = yes\n",
                                                 "[structure]\nbond_length_px = 25\n"))
        self.run_script("figures", out, "--project", self.worktree)
        with open(os.path.join(out, "structure.json"), encoding="utf-8") as handle:
            structure = json.load(handle)
        self.assertEqual((structure["palette"], structure["acs1996"], structure["fixedBondLength"]),
                         ("default", False, 25.0))
        write(path, filled("figures.md").replace("[venue.journal]", "[venue.slides]\nwidth_mm = 160\n"
                                                 "font_min_pt = 9\nline_min_pt = 0.5\n\n[venue.journal]"))
        self.assertEqual(self.run_script("figures", out, "--project", self.worktree).returncode, 0)
        with open(os.path.join(out, "profile.mplstyle"), encoding="utf-8") as handle:
            style = handle.read()
        self.assertIn("(venue slides)", style)
        self.assertIn("figure.figsize : 6.299, 4.724", style)

    def test_a_poster_voice_is_checked_against_its_own_template(self):
        path = os.path.join(self.project, ".agents", "voice", "poster-en.md")
        write(path, filled("poster.md"))
        self.assertEqual(self.run_script("check", path).returncode, 0)
        self.assertEqual(self.run_script("find", "poster-en", "--project", self.worktree).stdout.strip(),
                         path + "\tproject")
        write(path, filled("poster.md").replace("## Reading path", "## Path"))
        self.assertIn("Section '## Reading path' is missing", self.run_script("check", path).stderr)
        result = self.run_script("check", os.path.join(SKILL, "assets", "poster.md"))
        self.assertIn("'# Poster voice: <language>'", result.stderr)

    def test_a_poster_profile_keeps_the_floors_the_grid_and_the_contrast(self):
        path = os.path.join(self.project, "figures-poster.md")
        write(path, filled("figures-poster.md"))
        result = self.run_script("check", path)
        self.assertEqual(result.returncode, 0, result.stderr)
        write(path, filled("figures-poster.md").replace("title_pt = 72", "title_pt = 60")
              .replace("caption_pt = 24", "caption_pt = 30").replace("footer_pt = 24", "footer_pt = 40"))
        found = self.run_script("check", path).stderr
        self.assertIn("[type] title_pt must be at least 72: a profile may raise the baseline, never lower it.", found)
        self.assertIn("[type] sizes must not grow from title_pt", found)
        self.assertIn("[type] footer_pt must not be larger than body_pt.", found)
        write(path, filled("figures-poster.md").replace("width_mm = 356\n", "width_mm = 400\n")
              .replace("heading = #40739E", "heading = #9FB8CC").replace("min_contrast = 4.5", "min_contrast = 3"))
        found = self.run_script("check", path).stderr
        self.assertIn("[venue.column] width_mm is 400 mm, wider than one column of the grid (356.7 mm).", found)
        self.assertIn("[colour] heading on page has a contrast of 2.", found)
        self.assertIn("[colour] min_contrast must be at least 4.5", found)
        write(path, filled("figures-poster.md").replace("[grid]\ncolumns = 3\n", "[grid]\ncolumns = 40\n"))
        self.assertIn("[grid] leaves no room for the columns", self.run_script("check", path).stderr)
        write(path, filled("figures-poster.md").replace("accent = #273C75\n", "accent = #273C75\nshade = #000000\n"
                                                        "pairs = text/banner\n"))
        found = self.run_script("check", path).stderr
        self.assertIn("[colour] has an unknown key shade", found)
        self.assertIn("[colour] text on banner has a contrast of", found)
        write(path, filled("figures-poster.md").replace("[page]\n", "[paper]\n"))
        self.assertIn("A poster profile needs [page].", self.run_script("check", path).stderr)

    def test_figures_poster_writes_the_beamer_colour_theme(self):
        path = os.path.join(self.project, ".agents", "voice", "figures-poster.md")
        write(path, filled("figures-poster.md"))
        out = os.path.join(self.project, "posters", "docking", "figures")
        result = self.run_script("figures", out, "--poster", "--project", self.worktree)
        self.assertEqual(result.returncode, 0, result.stderr)
        with open(os.path.join(out, "beamercolorthemeprofile.sty"), encoding="utf-8") as handle:
            theme = handle.read()
        self.assertIn("\\definecolor{posterbanner}{HTML}{40739E}", theme)
        self.assertIn("\\definecolor{posteralert}{HTML}{E8F4FF}", theme)
        self.assertIn("\\setbeamercolor{headline}{fg=posterbannertext,bg=posterbanner}", theme)
        for name in ("profile.mplstyle", "figstyle.sty"):
            self.assertTrue(os.path.isfile(os.path.join(out, name)), name)
        self.assertNotIn("beamercolorthemeprofile", " ".join(os.listdir(os.path.join(self.project, ".agents"))))

    def test_figures_refuses_an_unapproved_profile(self):
        path = os.path.join(self.project, "figures.md")
        write(path, filled("figures.md").replace("**Approved:** 2026-12-14", "**Approved:** never"))
        result = self.run_script("figures", os.path.join(self.project, "out"), "--profile", path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("not approved", result.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.project, "out")))
        self.assertEqual(self.run_script("figures", "out", "--slides", "--project", self.worktree).returncode, 1)

    def test_measure_figure_reads_size_fonts_lines_and_colours(self):
        path = os.path.join(self.project, "tiny.pdf")
        with open(path, "wb") as handle:
            handle.write(tiny_pdf())
        command = ["uv", "run", "--offline", "--no-config", "--quiet", "--script",
                   os.path.join(SKILL, "scripts", "measure_figure.py"), path]
        try:
            result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        except OSError:
            self.skipTest("uv is not installed")
        if result.returncode != 0 and "network" in result.stderr:
            self.skipTest("PyMuPDF is not in uv's cache and the network is off")
        self.assertEqual(result.returncode, 0, result.stderr)
        import json
        measured = json.loads(result.stdout)
        self.assertEqual((measured["width_mm"], measured["height_mm"]), (35.28, 17.64))
        self.assertEqual(measured["text_pt"], [6.0])
        self.assertEqual(measured["line_pt"], [0.5])
        self.assertEqual(measured["fonts"], [{"name": "Helvetica", "type": "Type1", "embedded": False}])
        self.assertIn({"colour": "#FF0000", "stroke": 1}, measured["colours"])
        self.assertNotIn("layout", measured)
        result = subprocess.run(command + ["--layout"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                universal_newlines=True)
        layout = json.loads(result.stdout)["layout"]
        self.assertEqual([(item["text"], item["size"], item["colour"]) for item in layout["lines"]],
                         [("Hi", 6.0, "#000000")])
        self.assertAlmostEqual(layout["lines"][0]["bbox_mm"][0], 3.53, places=1)
        self.assertEqual(layout["images"], [])
        self.assertEqual(layout["lines"][0]["words"], 1)
        self.assertNotIn("each_page", json.loads(result.stdout))
        result = subprocess.run(command + ["--layout", "--pages"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                universal_newlines=True)
        pages = json.loads(result.stdout)["each_page"]
        self.assertEqual(len(pages), 1)
        self.assertEqual((pages[0]["width_mm"], pages[0]["height_mm"]), (35.28, 17.64))
        self.assertEqual([(item["text"], item["words"]) for item in pages[0]["layout"]["lines"]], [("Hi", 1)])

    def test_a_slides_profile_raises_the_deck_floors_and_never_lowers_them(self):
        sys.path.insert(0, os.path.join(SKILL, "scripts"))
        sys.dont_write_bytecode = True
        try:
            import voice
        finally:
            sys.path.pop(0)
        talk = {"page": "#FFFFFF", "text": "#000000", "heading": "#3333B3", "accent": "#3333B3", "alert": "#BF0000",
                "example": "#008000", "banner": "#3333B3", "bannertext": "#FFFFFF"}
        self.assertEqual(voice.slides_limits(), {"type": {"title_pt": 24.0, "body_pt": 18.0, "caption_pt": 12.0},
                                                 "raster_min_dpi": 300.0, "colour": talk})
        profile = filled("figures.md").replace("# Figures\n", "# Figures: slides\n", 1)
        self.assertEqual(voice.slides_limits(profile)["type"]["caption_pt"], 12.0)
        raised = profile.replace("font_min_pt = 5\n", "font_min_pt = 14\n", 1).replace("min_dpi = 300", "min_dpi = 450")
        limits = voice.slides_limits(raised)
        self.assertEqual((limits["type"]["caption_pt"], limits["raster_min_dpi"]), (14.0, 450.0))
        self.assertEqual((limits["type"]["title_pt"], limits["type"]["body_pt"]), (24.0, 18.0))
        typed = raised.replace("```ini\n", "```ini\n[type]\ntitle_pt = 28\nbody_pt = 20\ncaption_pt = 13\n\n", 1)
        self.assertEqual(voice.problems(typed), [])
        self.assertEqual(voice.slides_limits(typed)["type"], {"title_pt": 28.0, "body_pt": 20.0, "caption_pt": 14.0})
        lowered = typed.replace("body_pt = 20", "body_pt = 16", 1)
        self.assertIn("[type] body_pt must be at least 18: a profile may raise the deck floors, never lower them.",
                      voice.problems(lowered))
        self.assertEqual(voice.slides_limits(lowered)["type"]["body_pt"], 18.0)
        documents = typed.replace("# Figures: slides\n", "# Figures\n", 1)
        self.assertIn("The Settings block has an unknown section [type].", voice.problems(documents))
        self.assertEqual((voice.slides_limits(profile)["colour"], voice.slides_limits(profile)["palette"][0]),
                         (talk, "#0072B2"))

    def test_a_slides_profile_colour_section_is_optional_and_checked_for_contrast(self):
        sys.path.insert(0, os.path.join(SKILL, "scripts"))
        sys.dont_write_bytecode = True
        try:
            import voice
        finally:
            sys.path.pop(0)
        profile = filled("figures.md").replace("# Figures\n", "# Figures: slides\n", 1)

        def coloured(lines):
            return profile.replace("```ini\n", "```ini\n[colour]\n" + lines + "\n", 1)

        dark = coloured("page = #1E2A38\ntext = #F5F6FA\nheading = #F2C14E\naccent = #8FD3FF\nalert = #FF8A80\n"
                        "example = #A5E887\nbannertext = #1E2A38\n")
        self.assertEqual(voice.problems(dark), [])
        self.assertEqual(voice.slides_limits(dark)["colour"]["banner"], "#F2C14E")
        # A dark page alone leaves the black text, blue headings and red alert of talk.tex on it.
        found = voice.problems(coloured("page = #1E2A38\n"))
        self.assertIn("[colour] text on page has a contrast of 1.", " ".join(found))
        self.assertIn("[colour] alert on page has a contrast of", " ".join(found))
        found = voice.problems(coloured("heading = #9FB8CC\nshade = #000000\ntext = black\nmin_contrast = 3\n"))
        self.assertIn("[colour] heading on page has a contrast of 2.06:1, below 4.5:1.", found)
        self.assertIn("[colour] has an unknown key shade", " ".join(found))
        self.assertIn("[colour] text must be #RRGGBB.", found)
        self.assertIn("[colour] min_contrast must be at least 4.5", " ".join(found))
        # bannertext follows the page and banner the heading: a pale heading leaves a band that cannot be read.
        self.assertIn("[colour] bannertext on banner has a contrast of",
                      " ".join(voice.problems(coloured("heading = #F2C14E\n"))))

    def test_figures_slides_writes_a_beamer_colour_theme_only_with_a_colour_section(self):
        path = os.path.join(self.project, ".agents", "voice", "figures-slides.md")
        profile = filled("figures.md").replace("# Figures\n", "# Figures: slides\n", 1)
        write(path, profile)
        out = os.path.join(self.project, "slides", "docking", "figures")
        result = self.run_script("figures", out, "--slides", "--project", self.worktree)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(os.path.exists(os.path.join(out, "beamercolorthemeprofile.sty")))
        write(path, profile.replace("```ini\n", "```ini\n[colour]\npage = #1E2A38\ntext = #F5F6FA\n"
                                    "heading = #F2C14E\naccent = #8FD3FF\nalert = #FF8A80\nexample = #A5E887\n"
                                    "bannertext = #1E2A38\n\n", 1))
        result = self.run_script("figures", out, "--slides", "--project", self.worktree)
        self.assertEqual(result.returncode, 0, result.stderr)
        with open(os.path.join(out, "beamercolorthemeprofile.sty"), encoding="utf-8") as handle:
            theme = handle.read()
        self.assertIn("\\definecolor{slidespage}{HTML}{1E2A38}", theme)
        self.assertIn("\\definecolor{slidesbanner}{HTML}{F2C14E}", theme)
        self.assertIn("\\setbeamercolor{title}{fg=slidesbannertext,bg=slidesbanner}", theme)
        self.assertIn("\\setbeamercolor{alerted text}{fg=slidesalert}", theme)
        self.assertNotIn("headline", theme)


if __name__ == "__main__":
    unittest.main()
