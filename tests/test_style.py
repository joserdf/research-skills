"""Tests for voice.py extract and measure (style_extract.py, prose_stats.py, drift.py). Standard library only, so they
also run on Python 3.6; the PDF tests need uv and PyMuPDF (fetched by uv) and skip without them."""

import configparser
import itertools
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_voice import tiny_pdf  # noqa: E402

SCRIPTS = os.path.join(HERE, "..", "skills", "voice", "scripts")
SCRIPT = os.path.join(SCRIPTS, "voice.py")
DRAWING = "http://schemas.openxmlformats.org/drawingml/2006/main"

BEAMER = r"""\documentclass[final]{beamer}
\usepackage[size=custom,width=118.9,height=84.1,scale=1.2]{beamerposter}
\usepackage{lato}
\definecolor{navy}{HTML}{1F3A5F}
\definecolor{rust}{RGB}{200,80,40}
\colorlet{soft}{navy!20}
% \definecolor{ignored}{HTML}{00FF00}
\setbeamercolor{headline}{fg=white,bg=navy}
\setbeamercolor{block title}{fg=rust}
\setbeamercolor{block body alerted}{bg=soft}
\setbeamerfont{block title}{size=\large}
\begin{document}\end{document}
"""

THEME = """<?xml version="1.0" encoding="UTF-8"?>
<a:theme xmlns:a="{0}" name="Test"><a:themeElements>
<a:clrScheme name="Test">
<a:dk1><a:sysClr val="windowText" lastClr="000000"/></a:dk1><a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>
<a:dk2><a:srgbClr val="44546A"/></a:dk2><a:lt2><a:srgbClr val="E7E6E6"/></a:lt2>
<a:accent1><a:srgbClr val="4472C4"/></a:accent1><a:accent2><a:srgbClr val="ED7D31"/></a:accent2>
<a:accent3><a:srgbClr val="A5A5A5"/></a:accent3><a:accent4><a:srgbClr val="FFC000"/></a:accent4>
<a:accent5><a:srgbClr val="5B9BD5"/></a:accent5><a:accent6><a:srgbClr val="70AD47"/></a:accent6>
<a:hlink><a:srgbClr val="0563C1"/></a:hlink><a:folHlink><a:srgbClr val="954F72"/></a:folHlink>
</a:clrScheme>
<a:fontScheme name="Test"><a:majorFont><a:latin typeface="Calibri Light"/></a:majorFont>
<a:minorFont><a:latin typeface="Calibri"/></a:minorFont></a:fontScheme>
</a:themeElements></a:theme>""".format(DRAWING)

SLIDE = """<?xml version="1.0" encoding="UTF-8"?>
<p:sld xmlns:a="{0}" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:cSld><p:spTree>
<p:sp><p:txBody><a:p><a:r><a:rPr sz="2800"><a:latin typeface="+mj-lt"/></a:rPr><a:t>Title</a:t></a:r></a:p>
<a:p><a:r><a:rPr sz="1800"><a:solidFill><a:schemeClr val="accent2"/></a:solidFill></a:rPr><a:t>One</a:t></a:r>
<a:r><a:rPr sz="1800"/><a:t>Two</a:t></a:r></a:p></p:txBody></p:sp>
<p:sp><p:spPr><a:solidFill><a:srgbClr val="1F3A5F"/></a:solidFill></p:spPr></p:sp>
</p:spTree></p:cSld></p:sld>""".format(DRAWING)

PRESENTATION = """<?xml version="1.0" encoding="UTF-8"?>
<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">
<p:sldSz cx="12192000" cy="6858000"/></p:presentation>"""

PROFILE = """# Figures

## Settings

```ini
[venue.test]
width_mm = {width}
font_min_pt = {font_min}
line_min_pt = 0.25

[font]
family = sans-serif
names = {names}
size_pt = {size}

[palette]
cycle = {cycle}
```
"""

ENGLISH = """We measured the binding energy of each pose. It may suggest a trend; we think so, but the data are few.

The results appear in Fig. 2 and, e.g., in Table 1. Do they hold for every target? Perhaps not: the third
target (a kinase) behaves differently — its scores are lower.
"""

PORTUGUESE = """Nós medimos a energia de ligação de cada pose. Os resultados sugerem uma tendência,
talvez fraca, mas os dados são poucos.

Eu acho que o terceiro alvo é diferente; a pontuação dele é menor do que a dos outros.
"""

TEX = r"""\documentclass{article}
\usepackage{amsmath}
\begin{document}
\section{Introduction}
We show that docking works \cite{silva2024}. See Figure~\ref{fig:one} for the poses.% a hidden comment
The energy $E = mc^2$ is small.\footnote{A note that is not prose.}
\begin{equation} y = 1 \end{equation}
\begin{table}\begin{tabular}{l}Tabled words\end{tabular}\end{table}
It drops by \SI{2}{kcal} --- a \emph{large} change.
\end{document}
"""


def write(path, data):
    with open(path, "wb" if isinstance(data, bytes) else "w") as handle:
        handle.write(data)


def zipped(path, parts):
    with zipfile.ZipFile(path, "w") as archive:
        for name, text in parts.items():
            archive.writestr(name, text)


def prose(seed, words, count):
    """Sentences of 12 words drawn from words with Zipf weights, five sentences a paragraph."""
    chooser = random.Random(seed)
    weights = [1.0 / (rank + 1) for rank in range(len(words))]
    drawn = chooser.choices(words, weights, k=count)
    sentences = [" ".join(drawn[start:start + 12]).capitalize() + "." for start in range(0, count, 12)]
    return "\n\n".join(" ".join(sentences[start:start + 5]) for start in range(0, len(sentences), 5))


AUTHOR = ["the", "of", "and", "to", "in", "we", "a", "is", "that", "for", "binding", "pose", "energy", "with",
          "as", "on", "this", "by", "was", "are"] + ["".join(pair) + "a" for pair in
                                                     itertools.product("bcdfghjklmnp", repeat=2)][:200]
OTHER = ["thus", "hence", "whereby", "notably", "indeed", "moreover", "furthermore", "utilize", "leverage",
         "robust"] + AUTHOR[10:]


class StyleTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.temporary.name)

    def tearDown(self):
        self.temporary.cleanup()

    def run_voice(self, *arguments):
        environment = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        return subprocess.run([sys.executable, SCRIPT] + list(arguments), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, env=environment, cwd=self.root)

    def draft(self, *arguments):
        result = self.run_voice("extract", *arguments)
        self.assertEqual(result.returncode, 0, result.stderr)
        block = re.search(r"```ini\n(.*)```", result.stdout, flags=re.DOTALL)
        self.assertIsNotNone(block, result.stdout)
        parser = configparser.ConfigParser(interpolation=None)
        parser.read_string(block.group(1))
        return parser, result.stdout

    def path(self, name, data):
        path = os.path.join(self.root, name)
        write(path, data)
        return path

    def test_a_beamer_poster_gives_its_page_fonts_and_colour_roles(self):
        tex = self.path("poster.tex", BEAMER)
        parser, text = self.draft(tex, "--target", "poster")
        self.assertEqual((parser["page"]["width_mm"], parser["page"]["height_mm"]), ("1189", "841"))
        self.assertEqual(parser["font"]["names"], "Lato")
        self.assertEqual(parser["font"]["family"], "sans-serif")
        colour = parser["colour"]
        self.assertEqual((colour["banner"], colour["bannertext"], colour["heading"]), ("#1F3A5F", "#FFFFFF", "#C85028"))
        self.assertEqual(colour["alert"], "#D2D8DF")
        self.assertEqual((colour["page"], colour["text"]), ("#FFFFFF", "#000000"))
        self.assertNotIn("#00FF00", text)
        self.assertNotIn("#D2D8DF", parser["palette"]["cycle"])
        self.assertIn("; from: \\setbeamercolor{headline}{bg=...} in poster.tex", text)
        self.assertIn("; title_pt = ?", text)
        self.assertIn("\\setbeamerfont{block title}{size=\\large}", text)

    def test_a_beamer_deck_gives_the_slides_colour_roles_talk_tex_draws_with(self):
        tex = self.path("talk.tex", "\\documentclass[aspectratio=169]{beamer}\n\\definecolor{night}{HTML}{1E2A38}\n"
                        "\\setbeamercolor{background canvas}{bg=night}\n\\setbeamercolor{normal text}{fg=white}\n"
                        "\\setbeamercolor{frametitle}{fg=orange}\n\\setbeamercolor{alerted text}{fg=pink}\n"
                        "\\setbeamercolor{title}{fg=yellow}\n\\begin{document}\\end{document}\n")
        parser, text = self.draft(tex, "--target", "slides")
        colour = parser["colour"]
        self.assertEqual([colour[role] for role in ("page", "text", "heading", "alert")],
                         ["#1E2A38", "#FFFFFF", "#FF8000", "#FFBFBF"])
        # The title has no background: no band, so its colour gives no banner text.
        for role in ("accent", "example", "banner", "bannertext"):
            self.assertNotIn(role, colour)
        self.assertIn("; from: optional: talk.tex's #008000 when left out\n; example = ?", text)
        self.assertIn("; from: optional: heading when left out\n; banner = ?", text)
        self.assertIn("; from: \\setbeamercolor{alerted text}{fg=...} in talk.tex", text)
        self.assertEqual(colour["min_contrast"], "4.5")
        poster, _ = self.draft(tex, "--target", "poster")
        self.assertNotIn("alert", poster["colour"])

    def test_a_powerpoint_file_gives_its_theme_slide_and_sizes(self):
        deck = os.path.join(self.root, "talk.pptx")
        zipped(deck, {"ppt/presentation.xml": PRESENTATION, "ppt/theme/theme1.xml": THEME,
                      "ppt/slides/slide1.xml": SLIDE})
        parser, text = self.draft(deck, "--target", "slides")
        cycle = [colour.strip() for colour in parser["palette"]["cycle"].split(",")]
        self.assertEqual(cycle[:3], ["#4472C4", "#ED7D31", "#FFC000"])
        self.assertNotIn("#A5A5A5", cycle)
        self.assertEqual(parser["font"]["names"], "Calibri Light, Calibri")
        self.assertEqual(parser["font"]["size_pt"], "18")
        self.assertEqual(parser["venue.samples"]["font_min_pt"], "18")
        self.assertIn("the slide of talk.pptx is 338.67 x 190.5 mm", text)
        colour = parser["colour"]
        self.assertEqual([colour[role] for role in ("text", "page", "heading", "accent", "alert", "example")],
                         ["#000000", "#FFFFFF", "#44546A", "#ED7D31", "#A5A5A5", "#FFC000"])
        self.assertIn("; from: the theme slot accent3 of talk.pptx, a guess to confirm\nalert = #A5A5A5", text)
        poster, _ = self.draft(deck, "--target", "poster")
        self.assertEqual((poster["colour"]["text"], poster["colour"]["banner"]), ("#000000", "#4472C4"))
        broken = self.path("broken.pptx", "not a zip")
        self.assertEqual(self.run_voice("extract", broken).returncode, 2)
        refused = self.run_voice("extract", self.path("shot.png", b"\x89PNG"))
        self.assertEqual(refused.returncode, 2)
        self.assertIn("Save a Keynote or Google deck as .pptx or PDF", refused.stderr)

    @unittest.skipIf(shutil.which("uv") is None, "uv is not installed")
    def test_a_pdf_is_drafted_and_checked_against_a_profile(self):
        pdf = self.path("figure.pdf", tiny_pdf())
        result = self.run_voice("extract", pdf)
        if result.returncode != 0 and "cannot measure" in result.stderr:
            self.skipTest("measure_figure.py could not run (no PyMuPDF in the uv cache and no network)")
        parser, text = self.draft(pdf)
        self.assertEqual(parser["font"]["names"], "Helvetica")
        self.assertEqual(parser["font"]["size_pt"], "6")
        self.assertEqual(parser["palette"]["cycle"], "#FF0000")
        self.assertEqual(parser["lines"]["width_pt"], "0.5")
        self.assertEqual(parser["venue.samples"]["width_mm"], "35.5")
        keeps = self.path("keeps.md", PROFILE.format(width=35.28, font_min=5, names="Helvetica, Arial", size=6,
                                                     cycle="#FF0000"))
        kept = self.run_voice("extract", pdf, "--against", keeps)
        self.assertEqual(kept.returncode, 0, kept.stdout + kept.stderr)
        self.assertIn("keep the profile", kept.stdout)
        drifts = self.path("drifts.md", PROFILE.format(width=85, font_min=7, names="Times", size=8, cycle="#0000FF"))
        off = self.run_voice("extract", pdf, "--against", drifts)
        self.assertEqual(off.returncode, 1, off.stderr)
        for message in ("the font Helvetica is not one of the profile's (Times)",
                        "the main text size is 6 pt, the profile's 8 pt", "text of 6 pt, below the profile's 7 pt",
                        "colours outside the profile's palette and roles: #FF0000",
                        "35.28 mm wide, none of the profile's widths (85 mm)"):
            self.assertIn(message, off.stdout)

    def test_drift_says_what_the_profile_does_not_define_and_the_nearest_value(self):
        sys.path.insert(0, SCRIPTS)
        import style_extract
        sample = style_extract.empty("figure.pdf", "pdf")
        sample["page_mm"] = (100.0, 60.0)
        sample["fonts"].update(["Helvetica"])
        sample["sizes"].update([7.0, 7.0])
        sample["fill"].update(["#FF0101", "#808080"])
        bare = "# Figures\n\n## Settings\n\n```ini\n[font]\nfamily = sans-serif\n```\n"
        found, unchecked = style_extract.drift([sample], bare)
        self.assertEqual(found, [])
        self.assertEqual(unchecked, [
            "fonts: the profile lists no [font] names", "the main text size: the profile has no [font] size_pt",
            "colours: the profile defines no palette and no colour roles",
            "the page width: the profile has no [venue.*] width_mm or double_width_mm"])
        full = PROFILE.format(width=85, font_min=5, names="Times, Helvetics", size=7, cycle="#FF0000, #0000FF")
        full = full.replace("line_min_pt = 0.25\n", "line_min_pt = 0.25\n\n[venue.wide]\nwidth_mm = 170\n")
        found, unchecked = style_extract.drift([sample], full)
        self.assertEqual(unchecked, [])
        self.assertEqual(found, [
            "figure.pdf: the font Helvetica is not one of the profile's (Times, Helvetics); nearest Helvetics",
            "figure.pdf: colours outside the profile's palette and roles: #FF0101 (nearest #FF0000)",
            "figure.pdf: 100 mm wide, none of the profile's widths (85, 170 mm); nearest 85 mm"])

    def test_a_measured_poster_gives_its_type_grid_and_colours(self):
        sys.path.insert(0, SCRIPTS)
        import style_extract
        lines = [{"text": "Title", "size": 96.0, "colour": "#FFFFFF", "bbox_mm": [300, 20, 890, 60]}]
        for left in (30, 422, 814):
            lines.append({"text": "Heading", "size": 48.0, "colour": "#1F3A5F",
                          "bbox_mm": [left, 120, left + 200, 135]})
            for row in range(6):
                lines.append({"text": "Body", "size": 32.0, "colour": "#222222",
                              "bbox_mm": [left, 150 + 20 * row, left + 345, 160 + 20 * row]})
            lines.append({"text": "Caption", "size": 24.0, "colour": "#222222",
                          "bbox_mm": [left, 400, left + 300, 410]})
        lines.append({"text": "a@b.org", "size": 20.0, "colour": "#222222", "bbox_mm": [30, 820, 200, 828]})
        measured = {"kind": "vector", "width_mm": 1189, "height_mm": 841, "fonts": [{"name": "ABCDEF+Lato-Bold"}],
                    "line_pt": [1.0], "colours": [{"colour": "#1F3A5F", "fill": 3}, {"colour": "#C85028", "stroke": 2}],
                    "layout": {"lines": lines, "images": [{"bbox_mm": [30, 450, 375, 700], "pixels": [4000, 2900]}]}}
        sample = style_extract.from_measurement("poster.pdf", measured)
        parser = configparser.ConfigParser(interpolation=None)
        parser.read_string(style_extract.draft([sample], "poster"))
        self.assertEqual([parser["type"][key] for key in ("title_pt", "heading_pt", "body_pt", "caption_pt",
                                                          "footer_pt")], ["96", "48", "32", "24", "20"])
        self.assertEqual([parser["grid"][key] for key in ("columns", "gutter_mm", "side_mm")], ["3", "47", "30"])
        self.assertEqual(parser["page"]["margin_mm"], "13")
        self.assertEqual((parser["colour"]["bannertext"], parser["colour"]["heading"], parser["colour"]["text"]),
                         ("#FFFFFF", "#1F3A5F", "#222222"))
        self.assertEqual((parser["colour"]["banner"], parser["colour"]["accent"]), ("#1F3A5F", "#C85028"))
        self.assertEqual(parser["font"]["names"], "Lato")
        self.assertEqual(parser["venue.column"]["width_mm"], "345")
        with self.assertRaises(ValueError):
            style_extract.from_measurement("photo.png", {"kind": "raster"})

    def test_measure_counts_sentences_punctuation_and_person(self):
        english = self.path("a.txt", ENGLISH)
        result = self.run_voice("measure", english)
        self.assertEqual(result.returncode, 0, result.stderr)
        out = result.stdout
        self.assertIn("- language: en; 50 words, 5 sentences, 2 paragraphs", out)
        self.assertIn("semicolons 20.0", out)
        self.assertIn("questions 20.0", out)
        self.assertIn("dashes 20.0", out)
        self.assertIn("first person plural 40.0, singular 0.0", out)
        self.assertIn("may (1)", out)
        portuguese = self.path("b.md", "# Title\n\n" + PORTUGUESE + "\n```\ncode block words\n```\n")
        both = self.run_voice("measure", english, portuguese)
        self.assertEqual(both.returncode, 0, both.stderr)
        self.assertIn("## b.md\n\n- language: pt;", both.stdout)
        self.assertIn("(verbs in -mos not counted)", both.stdout)
        self.assertIn("## All 2 files", both.stdout)
        self.assertNotIn("code (", both.stdout)
        self.assertNotIn("title (", both.stdout)

    def test_measure_reads_only_the_prose_of_latex_and_word(self):
        tex = self.path("paper.tex", TEX)
        out = self.run_voice("measure", tex, "--language", "en").stdout
        for absent in ("introduction", "comment", "silva", "tabled", "note", "amsmath"):
            self.assertNotIn(absent + " (", out)
        self.assertIn("4 sentences, 1 paragraphs", out)
        self.assertIn("dashes", out)
        document = """<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>
            <w:p><w:r><w:t>We docked every ligand </w:t></w:r><w:r><w:t>twice.</w:t></w:r></w:p>
            <w:p><w:r><w:t>It worked well for all targets.</w:t></w:r></w:p></w:body></w:document>"""
        docx = os.path.join(self.root, "notes.docx")
        zipped(docx, {"word/document.xml": document})
        word = self.run_voice("measure", docx).stdout
        self.assertIn("11 words, 2 sentences, 2 paragraphs", word)
        refused = self.run_voice("measure", self.path("data.csv", "a,b\n"))
        self.assertEqual(refused.returncode, 2)

    def test_measure_against_places_a_draft_beside_the_authors_own_chunks(self):
        samples = [self.path("s{}.txt".format(index), prose(index, AUTHOR, 4000)) for index in range(4)]
        same = self.path("same.txt", prose(10, AUTHOR, 3000))
        other = self.path("other.txt", prose(11, OTHER, 3000))
        result = self.run_voice("measure", same, other, "--against", *samples)
        self.assertEqual(result.returncode, 0, result.stderr)
        same_part, other_part = result.stdout.split("## other.txt")
        self.assertIn("## same.txt against 4 samples", same_part)
        self.assertIn("author's own chunks: median", same_part)
        self.assertIn("(n=16)", same_part)
        self.assertEqual(same_part.count("within the author's range"), 2, same_part)
        self.assertEqual(other_part.count("above the author's range"), 2, other_part)
        self.assertNotIn("warning", result.stdout)

    def test_measure_against_warns_on_short_texts_and_refuses_an_unreadable_sample(self):
        sample = self.path("one.txt", prose(1, AUTHOR, 2500))
        short = self.path("short.txt", prose(2, AUTHOR, 800))
        result = self.run_voice("measure", short, "--against", sample, "--words", "40")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Delta (Burrows, 40 most frequent words)", result.stdout)
        self.assertIn("the draft has 800 words", result.stdout)
        self.assertIn("the samples make 2 chunks", result.stdout)
        self.assertIn("one sample", result.stdout)
        self.assertIn("not measured", result.stdout)
        refused = self.run_voice("measure", short, "--against", os.path.join(self.root, "missing.txt"))
        self.assertEqual(refused.returncode, 2)
        self.assertEqual(len(refused.stderr.strip().splitlines()), 1, refused.stderr)


if __name__ == "__main__":
    unittest.main()
