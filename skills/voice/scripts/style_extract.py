"""Draft the Settings block of a figure profile from the author's samples, and
check a sample against a profile. Called by voice.py:

    python3 <skill folder>/scripts/voice.py extract FILE... [--target documents|slides|poster] [--against PROFILE]

FILE is a PDF (or SVG, EPS, XPS), a PowerPoint file (.pptx, .potx, .ppsx) or
Beamer source (.tex, .sty; all of them are read as one source, so that a
colour defined in one file resolves where another uses it):

- a PDF is measured by measure_figure.py (uv fetches PyMuPDF): fonts, the
  size of every text line, line widths, colours by use, the page, and for a
  poster each line's place;
- a PowerPoint file is read as the zip of XML it is: the theme's twelve colour
  slots and its heading and body fonts, the slide size, and the size, font
  and colour of every run of text on the slides;
- Beamer source is read for \\definecolor, \\colorlet, \\setbeamercolor,
  \\setbeamerfont, font packages and \\setmainfont/\\setsansfont, the
  beamerposter page and the aspect ratio.

Without --against it prints a draft ```ini block for a figure profile of the
target (documents, slides or poster). Every value comes after a `; from:`
line that says what in the samples gave it. A value the samples do not settle
is left commented out with a question mark: the interview settles it. The
draft is a starting point for the interview, never a profile by itself.

With --against PROFILE it measures the files the same way and lists each
value that is off the profile: a font not among its names, a main text size
other than its size, text or lines below its minimums, a colour outside its
palette and colour roles (greys pass), a page that is none of its sizes. It
exits 1 when something is off. Draw a sample again with the profile applied,
then check the new file against the profile: what is off is a value the
profile missed or a script that does not apply it.

The two ideas, a value with the evidence for it and a check that fails on
drift from a committed baseline, come from dembrandt
(https://github.com/dembrandt/dembrandt), which extracts a website's design
tokens and compares them with a baseline in CI. No code is taken from it.

Standard library only, so it runs on Python 3.6.
"""

import collections
import difflib
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import zipfile
from xml.etree import ElementTree

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import voice  # noqa: E402

MEASURE = os.path.join(HERE, "measure_figure.py")
VECTOR = (".pdf", ".svg", ".eps", ".xps")
POWERPOINT = (".pptx", ".potx", ".ppsx")
TEX = (".tex", ".sty")
TARGETS = ["documents", "slides", "poster"]
# How far a measured value may sit from the profile's before it is off.
SIZE_TOLERANCE_PT = 0.5
PAGE_TOLERANCE_MM = 1.0

# Fonts that set symbols, not text: they say nothing about the author's type.
SYMBOL = re.compile(r"^(CMMI|CMSY|CMEX|MSAM|MSBM|Symbol|ZapfDingbats|Dingbats|LMMath|STIX.*Math|CambriaMath|Wingdings)",
                    flags=re.IGNORECASE)
# PDF base names of common fonts, after the style suffix is cut, and the name the author knows.
RENAMES = {
    "CMR": "Computer Modern", "CMBX": "Computer Modern", "CMTI": "Computer Modern", "CMSL": "Computer Modern",
    "CMSS": "Computer Modern Sans", "CMSSBX": "Computer Modern Sans", "CMSSI": "Computer Modern Sans",
    "LMRoman": "Latin Modern Roman", "LMSans": "Latin Modern Sans", "DejaVuSans": "DejaVu Sans",
    "DejaVuSerif": "DejaVu Serif", "TimesNewRoman": "Times New Roman", "NimbusRomNo9L": "Nimbus Roman",
    "NimbusRoman": "Nimbus Roman", "NimbusSanL": "Nimbus Sans", "NimbusSans": "Nimbus Sans",
    "TeXGyreHeros": "TeX Gyre Heros", "TeXGyreTermes": "TeX Gyre Termes", "SourceSansPro": "Source Sans Pro",
    "OpenSans": "Open Sans", "FiraSans": "Fira Sans", "CourierNew": "Courier New",
}
SERIF = ("times", "roman", "serif", "georgia", "garamond", "palatino", "charter", "cambria", "minion",
         "libertine", "libertinus", "termes", "computer modern", "baskerville", "caslon", "utopia", "bembo")
# LaTeX font packages and the family each sets.
FONT_PACKAGES = {
    "lato": "Lato", "raleway": "Raleway", "helvet": "Helvetica", "mathptmx": "Times", "times": "Times",
    "newtxtext": "Times", "libertine": "Linux Libertine", "libertinus": "Libertinus", "palatino": "Palatino",
    "mathpazo": "Palatino", "charter": "Charter", "sourcesanspro": "Source Sans Pro", "opensans": "Open Sans",
    "roboto": "Roboto", "FiraSans": "Fira Sans", "fira": "Fira Sans", "lmodern": "Latin Modern",
    "tgheros": "TeX Gyre Heros", "tgtermes": "TeX Gyre Termes", "noto": "Noto", "arev": "Arev Sans",
    "cmbright": "CM Bright", "avant": "Avant Garde", "bookman": "Bookman",
}

# PowerPoint: the DrawingML namespace, the theme's colour slots, and the
# slot names a slide uses for the first four.
DRAWING = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
PRESENTATION = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
SLOTS = ["dk1", "lt1", "dk2", "lt2", "accent1", "accent2", "accent3", "accent4", "accent5", "accent6",
         "hlink", "folHlink"]
SLOT_ALIASES = {"tx1": "dk1", "bg1": "lt1", "tx2": "dk2", "bg2": "lt2"}
EMU_PER_MM = 36000.0
# A poster's colour roles guessed from a PowerPoint theme's slots (a guess the interview confirms).
POWERPOINT_ROLES = [("text", "dk1"), ("page", "lt1"), ("banner", "accent1"), ("bannertext", "lt1"),
                    ("heading", "accent1"), ("accent", "accent2"), ("alert", "lt2"), ("example", "lt2")]
# A deck's roles from the same slots, where alert and example are text colours: the slots the experiment-report
# skill's google.md writes each role to in a Google copy's master, so that the two directions agree.
POWERPOINT_SLIDES_ROLES = [("text", "dk1"), ("page", "lt1"), ("heading", "dk2"), ("bannertext", "lt2"),
                           ("banner", "accent1"), ("accent", "accent2"), ("alert", "accent3"), ("example", "accent4")]

# Beamer: xcolor's base colours, the Beamer colour that gives each poster
# role (the first one found wins; the inverse of voice.py's beamer_colours),
# and the page of each aspect ratio and paper size, in mm.
XCOLOR = {
    "black": "#000000", "white": "#FFFFFF", "red": "#FF0000", "green": "#00FF00", "blue": "#0000FF",
    "cyan": "#00FFFF", "magenta": "#FF00FF", "yellow": "#FFFF00", "gray": "#808080", "darkgray": "#404040",
    "lightgray": "#BFBFBF", "orange": "#FF8000", "teal": "#008080", "violet": "#800080", "purple": "#BF0040",
    "brown": "#BF8040", "olive": "#808000", "lime": "#BFFF00", "pink": "#FFBFBF",
}
BEAMER_ROLES = [
    ("page", "background canvas", "bg"), ("page", "normal text", "bg"), ("text", "normal text", "fg"),
    ("banner", "headline", "bg"), ("banner", "frametitle", "bg"), ("bannertext", "headline", "fg"),
    ("heading", "block title", "fg"), ("heading", "frametitle", "fg"), ("accent", "structure", "fg"),
    ("accent", "item", "fg"), ("alert", "block body alerted", "bg"), ("example", "block body example", "bg"),
]
# A deck's roles from Beamer (the inverse of voice.py's slides_beamer_colours): \alert and example text are
# text colours, and the title's background is the title slide's band.
SLIDES_BEAMER_ROLES = [
    ("page", "background canvas", "bg"), ("page", "normal text", "bg"), ("text", "normal text", "fg"),
    ("heading", "frametitle", "fg"), ("heading", "title", "fg"), ("accent", "structure", "fg"), ("accent", "item", "fg"),
    ("alert", "alerted text", "fg"), ("example", "example text", "fg"), ("banner", "title", "bg"),
    ("bannertext", "title", "fg"),
]
ASPECT_MM = {"43": (128, 96), "169": (160, 90), "1610": (160, 100), "149": (140, 90), "141": (148.5, 105),
             "54": (125, 100), "32": (135, 90)}
PAPER_MM = {"a0": (841, 1189), "a1": (594, 841), "a2": (420, 594), "a3": (297, 420), "a4": (210, 297)}

DEFINECOLOR = re.compile(r"\\definecolor\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}\s*\{([^}]*)\}\s*\{([^}]*)\}")
COLORLET = re.compile(r"\\colorlet\s*\{([^}]*)\}\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}")
SETBEAMERCOLOR = re.compile(r"\\setbeamercolor\*?\s*\{([^}]*)\}\s*\{([^}]*)\}")
SETBEAMERFONT = re.compile(r"\\setbeamerfont\*?\s*\{([^}]*)\}\s*\{([^}]*)\}")
SETFONT = re.compile(r"\\(?:set(?:main|sans)font|newfontfamily\s*\\[A-Za-z]+)\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}")
# A colour lighter than this (WCAG relative luminance) is a background: no line or bar can be drawn in it.
LIGHT = 0.8
USEPACKAGE = re.compile(r"\\usepackage\s*(?:\[([^\]]*)\])?\s*\{([^}]*)\}")
DOCUMENTCLASS = re.compile(r"\\documentclass\s*(?:\[([^\]]*)\])?\s*\{([^}]*)\}")
FONTTHEME = re.compile(r"\\usefonttheme\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}")


def number_text(value):
    return "{:g}".format(round(value, 2))


def is_grey(colour):
    return colour[1:3] == colour[3:5] == colour[5:7]


def empty(path, kind):
    """What a sample gives, the same for every kind of file."""
    return {"path": path, "kind": kind, "page_mm": None, "fonts": collections.Counter(),
            "sizes": collections.Counter(), "lines": collections.Counter(), "text": collections.Counter(),
            "stroke": collections.Counter(), "fill": collections.Counter(), "roles": {}, "slides_roles": {}, "slots": {},
            "layout": None, "notes": []}


# --- fonts -------------------------------------------------------------------

def font_name(raw):
    """The family of a PDF or theme font name: 'ABCDEF+Helvetica-Bold' -> 'Helvetica', 'CMR10' -> 'Computer Modern'."""
    base = re.split(r"[-,]", raw.split("+")[-1].strip())[0]
    base = re.sub(r"(PSMT|MT|PS)$", "", base)
    base = re.sub(r"\d+$", "", base)
    return RENAMES.get(base, base)


def font_key(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def is_serif(name):
    lower = name.lower()
    return "sans" not in lower and any(word in lower for word in SERIF)


def same_font(name, names):
    key = font_key(name)
    return any(key == font_key(other) or key.startswith(font_key(other)) or font_key(other).startswith(key)
               for other in names if font_key(other))


# --- PDF ---------------------------------------------------------------------

def run_measure(path):
    """measure_figure.py's JSON for a file, with --layout, as (result, error); offline first."""
    if shutil.which("uv") is None:
        return None, "uv is not installed"
    error = "it did not run"
    for offline in (["--offline"], []):
        command = (["uv", "run", "--quiet", "--no-config", "--no-project"] + offline
                   + ["--script", MEASURE, os.path.abspath(path), "--layout"])
        try:
            result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        except OSError as failure:
            return None, str(failure)
        if result.returncode == 0:
            try:
                return json.loads(result.stdout), None
            except ValueError:
                return None, "its output is not JSON"
        error = (result.stderr.strip().splitlines() or ["exit {}".format(result.returncode)])[-1]
    return None, error


def from_measurement(path, measured):
    """A sample from measure_figure.py's JSON of one file."""
    sample = empty(path, "pdf")
    if measured.get("kind") != "vector":
        raise ValueError("{} is a raster image: it gives no fonts or sizes. Measure it with measure_figure.py "
                         "--width-mm and look at it.".format(path))
    sample["page_mm"] = (measured["width_mm"], measured["height_mm"])
    for name in set(font_name(font["name"]) for font in measured.get("fonts", [])):
        if not SYMBOL.match(name):
            sample["fonts"][name] += 1
    lines = (measured.get("layout") or {}).get("lines", [])
    for line in lines:
        sample["sizes"][line["size"]] += 1
    if not lines:
        for size in measured.get("text_pt", []):
            sample["sizes"][size] += 1
    for width in measured.get("line_pt", []):
        sample["lines"][width] += 1
    for entry in measured.get("colours", []):
        for use in ("text", "stroke", "fill"):
            if use in entry:
                sample[use][entry["colour"].upper()] += entry[use]
    sample["layout"] = measured.get("layout")
    return sample


def from_pdf(path):
    measured, error = run_measure(path)
    if error:
        raise ValueError("cannot measure {}: {}".format(path, error))
    return from_measurement(path, measured)


# --- PowerPoint ----------------------------------------------------------------

def slot_colour(element):
    """#RRGGBB of a DrawingML colour element's child (srgbClr, or sysClr with its last colour)."""
    if element is None:
        return None
    for child in element:
        if child.tag == DRAWING + "srgbClr" and re.match(r"[0-9A-Fa-f]{6}$", child.get("val", "")):
            return "#" + child.get("val").upper()
        if child.tag == DRAWING + "sysClr" and re.match(r"[0-9A-Fa-f]{6}$", child.get("lastClr", "")):
            return "#" + child.get("lastClr").upper()
    return None


def part_number(name):
    found = re.search(r"(\d+)\.xml$", name)
    return int(found.group(1)) if found else 0


def from_powerpoint(path):
    sample = empty(path, "pptx")
    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as error:
        raise ValueError("cannot read {}: {}".format(path, error))
    with archive:
        names = archive.namelist()
        themes = sorted((name for name in names if re.match(r"ppt/theme/theme\d+\.xml$", name)), key=part_number)
        if not themes:
            raise ValueError("{} has no theme (ppt/theme/theme1.xml).".format(path))
        theme = ElementTree.fromstring(archive.read(themes[0]))
        scheme = theme.find(".//" + DRAWING + "clrScheme")
        for slot in SLOTS:
            colour = slot_colour(scheme.find(DRAWING + slot)) if scheme is not None else None
            if colour:
                sample["slots"][slot] = colour
        faces = {}
        for which in ("majorFont", "minorFont"):
            latin = theme.find(".//" + DRAWING + "fontScheme/" + DRAWING + which + "/" + DRAWING + "latin")
            if latin is not None and latin.get("typeface"):
                faces[which] = latin.get("typeface")
        for face in faces.values():
            sample["fonts"][font_name(face)] = 1
        if "ppt/presentation.xml" in names:
            size = ElementTree.fromstring(archive.read("ppt/presentation.xml")).find(PRESENTATION + "sldSz")
            if size is not None:
                sample["page_mm"] = (round(int(size.get("cx")) / EMU_PER_MM, 2),
                                     round(int(size.get("cy")) / EMU_PER_MM, 2))
        slides = sorted((name for name in names if re.match(r"ppt/slides/slide\d+\.xml$", name)), key=part_number)
        for name in slides:
            root = ElementTree.fromstring(archive.read(name))
            text_fills = set()
            for run in root.iter(DRAWING + "rPr"):
                if run.get("sz"):
                    sample["sizes"][int(run.get("sz")) / 100.0] += 1
                latin = run.find(DRAWING + "latin")
                if latin is not None and latin.get("typeface"):
                    face = latin.get("typeface")
                    face = faces.get("majorFont" if face.startswith("+mj") else "minorFont", face) \
                        if face.startswith("+") else face
                    if not SYMBOL.match(font_name(face)):
                        sample["fonts"][font_name(face)] = 1
                fill = run.find(DRAWING + "solidFill")
                if fill is not None:
                    text_fills.update(id(child) for child in fill)
            for element in root.iter():
                colour = None
                if element.tag == DRAWING + "srgbClr":
                    colour = "#" + element.get("val", "").upper()
                elif element.tag == DRAWING + "schemeClr":
                    colour = sample["slots"].get(SLOT_ALIASES.get(element.get("val"), element.get("val")))
                if colour and re.match(r"#[0-9A-F]{6}$", colour):
                    sample["text" if id(element) in text_fills else "fill"][colour] += 1
        sample["notes"].append("{} slides, theme {}".format(len(slides), os.path.basename(themes[0])))
    for slot, colour in sample["slots"].items():
        if slot.startswith("accent"):
            sample["fill"][colour] += 0  # keeps the theme's accents listed even when no slide uses them
    return sample


# --- Beamer --------------------------------------------------------------------

def uncommented(text):
    return re.sub(r"(?<!\\)%.*", "", text)


def model_colour(model, spec):
    """#RRGGBB of an xcolor colour given by model and values, or None for a model this does not read."""
    model = model.strip()
    values = [part.strip() for part in spec.split(",")]
    try:
        if model == "HTML" and re.match(r"[0-9A-Fa-f]{6}$", spec.strip()):
            return "#" + spec.strip().upper()
        if model == "RGB" and len(values) == 3:
            rgb = [int(value) / 255.0 for value in values]
        elif model == "rgb" and len(values) == 3:
            rgb = [float(value) for value in values]
        elif model == "gray" and len(values) == 1:
            rgb = [float(values[0])] * 3
        elif model == "cmyk" and len(values) == 4:
            c, m, y, k = [float(value) for value in values]
            rgb = [(1 - c) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k)]
        else:
            return None
    except ValueError:
        return None
    return "#" + "".join("{:02X}".format(max(0, min(255, int(round(value * 255))))) for value in rgb)


def rgb_of(colour):
    return [int(colour[index:index + 2], 16) for index in (1, 3, 5)]


def mixed(expression, named):
    """#RRGGBB of an xcolor expression: a name, 'a!p' (p% of a with white) or 'a!p!b', chained."""
    parts = [part.strip() for part in expression.split("!")]
    current = named.get(parts[0])
    if current is None:
        return None
    rest = parts[1:]
    while rest:
        try:
            share = float(rest[0]) / 100.0
        except ValueError:
            return None
        other = named.get(rest[1]) if len(rest) > 1 else "#FFFFFF"
        if other is None:
            return None
        current = "#" + "".join("{:02X}".format(int(round(share * a + (1 - share) * b)))
                                for a, b in zip(rgb_of(current), rgb_of(other)))
        rest = rest[2:]
    return current


def from_beamer(paths):
    """One sample from every .tex and .sty file given: colours defined in one resolve where another uses them."""
    sample = empty(", ".join(paths), "beamer")
    text = ""
    for path in paths:
        with open(path, encoding="utf-8") as handle:
            text += uncommented(handle.read()) + "\n"
    named = dict(XCOLOR)
    for match in re.finditer(r"{}|{}".format(DEFINECOLOR.pattern, COLORLET.pattern), text):
        if match.group(1) is not None:
            colour = model_colour(match.group(2), match.group(3))
            name = match.group(1).strip()
        else:
            colour = mixed(match.group(5), named)
            name = match.group(4).strip()
        if colour:
            named[name] = colour
    used = {}
    for element, options in SETBEAMERCOLOR.findall(text):
        for option in options.split(","):
            key, _, value = option.partition("=")
            if key.strip() in ("fg", "bg") and value.strip():
                colour = mixed(value.strip(), named)
                if colour:
                    used[(element.strip(), key.strip())] = colour
                    # The page and the block bodies are backgrounds, not colours a figure draws in.
                    if not (key.strip() == "bg" and re.search(r"body|background|normal text", element)):
                        sample["fill"][colour] += 1
    for role, element, side in BEAMER_ROLES:
        if role not in sample["roles"] and (element, side) in used:
            sample["roles"][role] = (used[(element, side)], "\\setbeamercolor{{{}}}{{{}=...}}".format(element, side))
    for role, element, side in SLIDES_BEAMER_ROLES:
        if role == "bannertext" and ("title", "bg") not in used:
            continue  # without a band the title's colour is the heading's, not text on a banner
        if role not in sample["slides_roles"] and (element, side) in used:
            sample["slides_roles"][role] = (used[(element, side)], "\\setbeamercolor{{{}}}{{{}=...}}".format(
                element, side))
    for role, colour in (("page", "#FFFFFF"), ("text", "#000000")):
        for roles in (sample["roles"], sample["slides_roles"]):
            if role not in roles:
                roles[role] = (colour, "Beamer's default normal text, not set")
    for element, options in SETBEAMERFONT.findall(text):
        sample["notes"].append("\\setbeamerfont{{{}}}{{{}}}".format(element.strip(), options.strip()))
    for face in SETFONT.findall(text):
        sample["fonts"][font_name(face.strip())] = 1
    for options, packages in USEPACKAGE.findall(text):
        for package in packages.split(","):
            package = package.strip()
            if package in FONT_PACKAGES:
                sample["fonts"][FONT_PACKAGES[package]] = 1
            if package == "beamerposter":
                sample["page_mm"] = poster_page(options or "")
                sample["notes"].append("beamerposter [{}]".format(options or ""))
    for theme in FONTTHEME.findall(text):
        sample["notes"].append("\\usefonttheme{{{}}}".format(theme.strip()))
    if not sample["fonts"]:
        sample["fonts"]["Computer Modern Sans"] = 1
        sample["notes"].append("no font package: Beamer's default, Computer Modern Sans")
    for options, document_class in DOCUMENTCLASS.findall(text):
        if document_class.strip() == "beamer" and sample["page_mm"] is None:
            ratio = re.search(r"aspectratio\s*=\s*(\d+)", options or "")
            sample["page_mm"] = ASPECT_MM.get(ratio.group(1) if ratio else "43")
    return sample


def poster_page(options):
    """The page in mm from beamerposter's options: width and height in cm, or a paper size and orientation."""
    found = dict((key.strip(), value.strip()) for key, _, value in
                 (option.partition("=") for option in options.split(",")))
    try:
        if "width" in found and "height" in found:
            return (float(found["width"]) * 10, float(found["height"]) * 10)
    except ValueError:
        return None
    paper = PAPER_MM.get(found.get("size", "a0").lower())
    if paper and found.get("orientation") == "landscape":
        paper = (paper[1], paper[0])
    return paper


# --- reading the samples ---------------------------------------------------------

def read_samples(paths):
    tex = [path for path in paths if path.lower().endswith(TEX)]
    samples = []
    for path in paths:
        if not os.path.isfile(path):
            raise ValueError("{} does not exist.".format(path))
        lower = path.lower()
        if lower.endswith(VECTOR):
            samples.append(from_pdf(path))
        elif lower.endswith(POWERPOINT):
            samples.append(from_powerpoint(path))
        elif not lower.endswith(TEX):
            raise ValueError("{}: extract reads PDF, SVG, EPS, XPS, PowerPoint (.pptx) and Beamer (.tex, .sty) "
                             "files. Save a Keynote or Google deck as .pptx or PDF.".format(path))
    if tex:
        samples.append(from_beamer(tex))
    return samples


def total(samples, field):
    found = collections.Counter()
    for sample in samples:
        found.update(sample[field])
    return found


def most_common(counter, smaller=True):
    """The most common key; a tie goes to the smaller key (or the larger)."""
    if not counter:
        return None
    top = max(counter.values())
    tied = [key for key, count in counter.items() if count == top]
    return min(tied) if smaller else max(tied)


def listed_counts(counter, unit="", most=6):
    shown = ["{}{} ({})".format(number_text(key) if isinstance(key, float) else key, unit, count)
             for key, count in counter.most_common(most)]
    more = len(counter) - most
    return ", ".join(shown) + (", and {} more".format(more) if more > 0 else "")


def base_name(sample):
    return ", ".join(os.path.basename(path) for path in sample["path"].split(", "))


# --- the draft -----------------------------------------------------------------

class Draft(object):
    def __init__(self):
        self.lines = []

    def section(self, name):
        if self.lines:
            self.lines.append("")
        self.lines.append("[{}]".format(name))

    def value(self, key, value, evidence):
        self.lines.append("; from: {}".format(evidence))
        if value is None or value == "":
            self.lines.append("; {} = ?".format(key))
        else:
            self.lines.append("{} = {}".format(key, value))

    def text(self):
        return "\n".join(self.lines) + "\n"


def drawable(colour):
    """A colour a series can be drawn in: not grey, not as light as a background."""
    return not is_grey(colour) and voice.luminance(colour) <= LIGHT


def palette(samples):
    """The colour cycle: a PowerPoint theme's accents in order, then the most used colours, drawable ones only."""
    cycle = []
    for sample in samples:
        for slot in SLOTS[4:10]:
            colour = sample["slots"].get(slot)
            if colour and colour not in cycle and drawable(colour):
                cycle.append(colour)
    used = total(samples, "stroke") + total(samples, "fill") + total(samples, "text")
    for colour, _ in used.most_common():
        if len(cycle) >= 8:
            break
        if colour not in cycle and drawable(colour):
            cycle.append(colour)
    greys = collections.Counter({colour: count for colour, count in used.items()
                                 if is_grey(colour) and colour not in ("#000000", "#FFFFFF")})
    return cycle, greys, used


def font_part(draft, samples):
    fonts = total(samples, "fonts")
    draft.section("font")
    names = [name for name, _ in fonts.most_common()]
    family = None if not names else ("serif" if is_serif(names[0]) else "sans-serif")
    draft.value("family", family, "the most used font, {}".format(names[0]) if names else "no font in the samples")
    draft.value("names", ", ".join(names[:4]),
                "fonts by the number of samples that use them: {}".format(listed_counts(fonts)) if names
                else "no font in the samples")
    sizes = total(samples, "sizes")
    size = most_common(sizes)
    draft.value("size_pt", number_text(size) if size else None,
                "the most common text size, of {} lines or runs: {}".format(sum(sizes.values()), listed_counts(sizes, " pt"))
                if sizes else "no text sizes in the samples")


def palette_part(draft, samples):
    cycle, greys, used = palette(samples)
    draft.section("palette")
    slots = [sample for sample in samples if sample["slots"]]
    evidence = ("the theme's accents of {}, then the most used colours, greys and backgrounds left out".format(
        base_name(slots[0])) if slots else "the most used colours, greys and backgrounds left out: {}".format(
                    listed_counts(collections.Counter({colour: used[colour] for colour in cycle}))))
    draft.value("cycle", ", ".join(cycle), evidence if cycle else "no colour but greys in the samples")
    draft.value("main", cycle[0] if cycle else None, "the first colour of the cycle")
    draft.value("comparison", cycle[1] if len(cycle) > 1 else None, "the second colour of the cycle")
    reference = most_common(greys)
    draft.value("reference", reference, "the most used grey: {}".format(listed_counts(greys)) if greys
                else "no grey in the samples")


def lines_part(draft, samples):
    lines = total(samples, "lines")
    if not lines:
        return
    draft.section("lines")
    draft.value("width_pt", number_text(most_common(lines, smaller=False)),
                "the most common line width, a tie to the thicker: {}".format(listed_counts(lines, " pt")))


def venue_part(draft, samples, target):
    pages = [(sample, sample["page_mm"]) for sample in samples if sample["page_mm"]]
    widths = sorted(set(round(page[0] * 2) / 2.0 for sample, page in pages if sample["kind"] == "pdf"))
    draft.section("venue.samples")
    draft.lines.append("; rename it to the venue (journal, slides) and add one per venue the author uses")
    deck = [(sample, page) for sample, page in pages if sample["kind"] != "pdf"]
    if widths:
        draft.value("width_mm", number_text(widths[0]),
                    "the PDF widths: {}".format(", ".join("{} mm".format(number_text(width)) for width in widths)))
        if len(widths) > 1 and widths[-1] > 1.5 * widths[0]:
            draft.value("double_width_mm", number_text(widths[-1]), "the widest PDF")
    else:
        evidence = ("the slide of {} is {} x {} mm; a figure takes part of it".format(
            base_name(deck[0][0]), number_text(deck[0][1][0]), number_text(deck[0][1][1])) if deck
                    else "no PDF sample gives a figure width")
        draft.value("width_mm", None, evidence)
    sizes = total(samples, "sizes")
    draft.value("font_min_pt", number_text(min(sizes)) if sizes else None,
                "the smallest text in the samples" if sizes else "no text sizes in the samples")
    lines = total(samples, "lines")
    draft.value("line_min_pt", number_text(min(lines)) if lines else None,
                "the thinnest line in the samples" if lines else "no line widths in the samples")


def type_sizes(sizes):
    """title, heading, body, caption and footer sizes from the sizes of a poster's lines or runs."""
    if not sizes:
        return {}
    body = most_common(sizes)
    title = max(sizes)
    between = collections.Counter({size: count for size, count in sizes.items() if body < size < title})
    below = collections.Counter({size: count for size, count in sizes.items() if size < body})
    return {"title_pt": title, "heading_pt": most_common(between, smaller=False) or title, "body_pt": body,
            "caption_pt": most_common(below, smaller=False) or body, "footer_pt": min(sizes)}


def columns_of(layout, width):
    """(columns, side, gutter) in mm from the left edges of the narrow text lines of a poster, or None."""
    narrow = sorted((line["bbox_mm"] for line in layout.get("lines", []) if line["bbox_mm"][2] - line["bbox_mm"][0]
                     <= 0.45 * width), key=lambda bbox: bbox[0])
    clusters = []
    for bbox in narrow:
        if clusters and bbox[0] - clusters[-1]["left"] <= 0.05 * width:
            clusters[-1]["right"] = max(clusters[-1]["right"], bbox[2])
            clusters[-1]["count"] += 1
        else:
            clusters.append({"left": bbox[0], "right": bbox[2], "count": 1})
    clusters = [cluster for cluster in clusters if cluster["count"] >= 3]
    if not clusters:
        return None
    side = min(clusters[0]["left"], width - clusters[-1]["right"])
    gaps = [after["left"] - before["right"] for before, after in zip(clusters, clusters[1:])]
    return len(clusters), side, (statistics.mean(gaps) if gaps else None)


def poster_parts(draft, samples):
    first = ([sample for sample in samples if sample["kind"] == "pdf" and sample["layout"]]
             + [sample for sample in samples if sample["kind"] == "pptx"]
             + [sample for sample in samples if sample["page_mm"]])
    poster = first[0] if first else None
    page = poster["page_mm"] if poster else None
    layout = poster["layout"] if poster and poster["kind"] == "pdf" else None
    name = base_name(poster) if poster else ""
    draft.section("page")
    draft.value("width_mm", number_text(page[0]) if page else None,
                "the page of {}".format(name) if page else "no sample gives a page")
    draft.value("height_mm", number_text(page[1]) if page else None,
                "the page of {}".format(name) if page else "no sample gives a page")
    margin = None
    if layout and page:
        boxes = [line["bbox_mm"] for line in layout["lines"]] + [image["bbox_mm"] for image in layout["images"]]
        if boxes:
            margin = min(min(box[0], box[1], page[0] - box[2], page[1] - box[3]) for box in boxes)
    draft.value("margin_mm", number_text(max(0.0, margin)) if margin is not None else None,
                "the closest text or image to an edge of {}".format(name) if margin is not None
                else "the printer's safe margin: ask")
    sizes = poster["sizes"] if poster else collections.Counter()
    found = type_sizes(sizes)
    draft.section("type")
    evidence = "the sizes of {} ({} lines or runs): {}".format(name, sum(sizes.values()), listed_counts(sizes, " pt"))
    how = {"title_pt": "the largest", "heading_pt": "the most common between the body and the title",
           "body_pt": "the most common", "caption_pt": "the most common below the body", "footer_pt": "the smallest"}
    for key in ("title_pt", "heading_pt", "body_pt", "caption_pt", "footer_pt"):
        draft.value(key, number_text(found[key]) if found else None,
                    "{} of {}".format(how[key], evidence) if found else "no text sizes in the samples")
    draft.section("grid")
    grid = columns_of(layout, page[0]) if layout and page else None
    grid_evidence = ("the left edges of the narrow text lines of {}, a guess to confirm".format(name) if grid
                     else "no PDF poster to read the columns from")
    draft.value("columns", grid[0] if grid else None, grid_evidence)
    draft.value("gutter_mm", number_text(grid[2]) if grid and grid[2] is not None else None, grid_evidence)
    draft.value("side_mm", number_text(grid[1]) if grid else None, grid_evidence)
    draft.section("colour")
    for role, (colour, evidence) in poster_roles(samples, found).items():
        draft.value(role, colour, evidence)
    draft.value("min_contrast", "4.5", "WCAG 2.1 AA for normal text, the floor voice.py check keeps")
    draft.section("venue.column")
    column = None
    if grid and grid[2] is not None and page:
        column = (page[0] - 2 * grid[1] - (grid[0] - 1) * grid[2]) / grid[0]
    draft.value("width_mm", number_text(column) if column else None,
                "one column of the grid above" if column else "one column of the grid: ask")
    draft.value("font_min_pt", number_text(found["footer_pt"]) if found else None, "the smallest text of the poster")
    lines = total(samples, "lines")
    draft.value("line_min_pt", number_text(min(lines)) if lines else None,
                "the thinnest line in the samples" if lines else "no line widths in the samples")


def poster_roles(samples, sizes):
    """Each colour role with the evidence for it, from Beamer, a PowerPoint theme or a PDF's text, in that order."""
    roles = collections.OrderedDict((role, (None, "no sample gives it: ask")) for role in voice.COLOUR_ROLES)
    for sample in samples:
        for role, (colour, evidence) in sample["roles"].items():
            if roles[role][0] is None:
                roles[role] = (colour, "{} in {}".format(evidence, base_name(sample)))
    for sample in samples:
        for role, slot in POWERPOINT_ROLES:
            if roles[role][0] is None and slot in sample["slots"]:
                roles[role] = (sample["slots"][slot], "the theme slot {} of {}, a guess to confirm".format(
                    slot, base_name(sample)))
    for sample in samples:
        layout = sample["layout"]
        if not layout or not sizes:
            continue
        by_size = {"text": sizes["body_pt"], "heading": sizes["heading_pt"], "bannertext": sizes["title_pt"]}
        for role, size in by_size.items():
            colours = collections.Counter(line.get("colour") for line in layout["lines"]
                                          if line.get("colour") and abs(line["size"] - size) < 0.05)
            if roles[role][0] is None and colours:
                roles[role] = (most_common(colours), "the colour of the {:g} pt lines of {}".format(size, base_name(sample)))
        fills = collections.Counter({colour: count for colour, count in sample["fill"].items() if not is_grey(colour)})
        strokes = collections.Counter({colour: count for colour, count in sample["stroke"].items() if not is_grey(colour)})
        if roles["banner"][0] is None and fills:
            roles["banner"] = (fills.most_common(1)[0][0], "the most used fill of {}, a guess to confirm".format(
                base_name(sample)))
        if roles["accent"][0] is None and (strokes or len(fills) > 1):
            accent = strokes.most_common(1)[0][0] if strokes else fills.most_common(2)[1][0]
            roles["accent"] = (accent, "the most used stroke (else the second fill) of {}, a guess".format(base_name(sample)))
        if roles["page"][0] is None:
            roles["page"] = ("#FFFFFF", "assumed white: a PDF does not say its page colour; ask")
    for role in ("alert", "example"):
        if roles[role][0] is None:
            roles[role] = (None, "optional: the page colour when left out")
    return roles


def slides_roles(samples):
    """A deck's colour roles with the evidence for each, from Beamer, a PowerPoint theme or a PDF's text colours,
    in that order; a role no sample gives is left to talk.tex's default."""
    roles = collections.OrderedDict((role, (None, None)) for role in voice.COLOUR_ROLES)
    for sample in samples:
        for role, (colour, evidence) in sample["slides_roles"].items():
            if roles[role][0] is None:
                roles[role] = (colour, "{} in {}".format(evidence, base_name(sample)))
    for sample in samples:
        for role, slot in POWERPOINT_SLIDES_ROLES:
            if roles[role][0] is None and slot in sample["slots"]:
                roles[role] = (sample["slots"][slot], "the theme slot {} of {}, a guess to confirm".format(
                    slot, base_name(sample)))
    for sample in samples:
        layout = sample["layout"]
        if sample["kind"] != "pdf" or not layout or not layout["lines"]:
            continue
        name = base_name(sample)
        largest = max(line["size"] for line in layout["lines"])
        coloured = [line for line in layout["lines"] if line.get("colour")]
        titles = collections.Counter(line["colour"].upper() for line in coloured if line["size"] == largest)
        body = collections.Counter(line["colour"].upper() for line in coloured if line["size"] < largest)
        if roles["text"][0] is None and body:
            roles["text"] = (most_common(body), "the most common colour of the text below the titles of {}".format(name))
        if roles["heading"][0] is None and titles:
            roles["heading"] = (most_common(titles), "the colour of the largest lines of {}".format(name))
        others = collections.Counter({colour: count for colour, count in sample["text"].items()
                                      if not is_grey(colour) and colour not in (roles["text"][0], roles["heading"][0])})
        if roles["accent"][0] is None and others:
            roles["accent"] = (most_common(others), "the most used other text colour of {}, a guess to confirm".format(
                name))
        if roles["page"][0] is None:
            roles["page"] = ("#FFFFFF", "assumed white: a PDF does not say its page colour; ask")
    for role, (colour, evidence) in roles.items():
        if colour is None:
            default = voice.SLIDES_COLOURS.get(role)
            roles[role] = (None, "optional: talk.tex's {} when left out".format(default) if default else
                           "optional: {} when left out".format("heading" if role == "banner" else "page"))
    return roles


def slides_colour_part(draft, samples):
    draft.section("colour")
    for role, (colour, evidence) in slides_roles(samples).items():
        draft.value(role, colour, evidence)
    draft.value("min_contrast", "4.5", "WCAG 2.1 AA for normal text, the floor voice.py check keeps")


def draft(samples, target):
    out = Draft()
    out.lines.append("; Draft by voice.py extract from: {}.".format(", ".join(base_name(sample) for sample in samples)))
    out.lines.append("; Each value follows the evidence for it; '?' marks one the interview settles.")
    for sample in samples:
        if sample["notes"]:
            out.lines.append("; {}:".format(base_name(sample)))
            out.lines += [";   {}".format(note) for note in sample["notes"]]
    if target == "poster":
        poster_parts(out, samples)
    else:
        venue_part(out, samples, target)
        if target == "slides":
            slides_colour_part(out, samples)
    font_part(out, samples)
    palette_part(out, samples)
    lines_part(out, samples)
    return out.text()


# --- the check against a profile ------------------------------------------------------

def nearest_name(font, names):
    """The profile font whose name is most like font."""
    return max(names, key=lambda other: difflib.SequenceMatcher(None, font_key(font), font_key(other)).ratio())


def drift(samples, text):
    """What in the samples is off the profile, one line each, and what the profile does not define, so that it
    could not be checked: (found, unchecked)."""
    parser = voice.settings(text)
    limits = voice.limits(text)
    poster = voice.target_of(text) == "poster"
    names = voice.listed(parser.get("font", "names", fallback=""))
    allowed = set(limits["palette"])
    if parser.has_section("colour"):
        roles = voice.slides_colour_roles(parser) if voice.target_of(text) == "slides" else voice.colour_roles(parser)
        allowed |= set(colour.upper() for colour in roles.values())
    size_pt = voice.number(parser, "font", "size_pt")
    found, unchecked = [], []

    def skip(kind, why):
        line = "{}: {}".format(kind, why)
        if line not in unchecked:
            unchecked.append(line)

    for sample in samples:
        name = base_name(sample)
        if sample["fonts"] and not names:
            skip("fonts", "the profile lists no [font] names")
        for font in sorted(sample["fonts"]):
            if names and not same_font(font, names):
                found.append("{}: the font {} is not one of the profile's ({}){}".format(
                    name, font, ", ".join(names), "; nearest {}".format(nearest_name(font, names))
                    if len(names) > 1 else ""))
        sizes = sample["sizes"]
        if sizes and poster:
            measured = type_sizes(sizes)
            for key in ("title_pt", "body_pt"):
                wanted = limits["type"].get(key)
                if not wanted:
                    skip("{} size".format(key[:-3]), "the profile has no [type] {}".format(key))
                elif abs(measured[key] - wanted) > SIZE_TOLERANCE_PT:
                    found.append("{}: {} is {} pt, the profile's {} pt".format(
                        name, key[:-3], number_text(measured[key]), number_text(wanted)))
            floors = [limits["type"][key] for key in ("caption_pt", "footer_pt") if limits["type"].get(key)]
            if not floors:
                skip("the smallest text", "the profile has no [type] caption_pt or footer_pt")
            elif min(sizes) < min(floors) - SIZE_TOLERANCE_PT:
                found.append("{}: text of {} pt, below the profile's {} pt".format(
                    name, number_text(min(sizes)), number_text(min(floors))))
        elif sizes:
            main = most_common(sizes)
            if not size_pt:
                skip("the main text size", "the profile has no [font] size_pt")
            elif abs(main - size_pt) > SIZE_TOLERANCE_PT:
                found.append("{}: the main text size is {} pt, the profile's {} pt".format(
                    name, number_text(main), number_text(size_pt)))
            if min(sizes) < limits["font_min_pt"] - 0.05:
                found.append("{}: text of {} pt, below the profile's {} pt".format(
                    name, number_text(min(sizes)), number_text(limits["font_min_pt"])))
        if sample["lines"] and min(sample["lines"]) < limits["line_min_pt"] - 0.005:
            found.append("{}: lines of {} pt, below the profile's {} pt".format(
                name, number_text(min(sample["lines"])), number_text(limits["line_min_pt"])))
        used = sample["text"] + sample["stroke"] + sample["fill"]
        colours = sorted(colour for colour in used if not is_grey(colour))
        if colours and not allowed:
            skip("colours", "the profile defines no palette and no colour roles")
        off = [colour for colour in colours if allowed and colour not in allowed]
        if off:
            found.append("{}: colours outside the profile's palette and roles: {}".format(name, ", ".join(
                "{} (nearest {})".format(colour, voice.nearest_colour(colour, allowed)) for colour in off)))
        page = sample["page_mm"]
        if page and poster:
            wanted = (limits["page"].get("width_mm"), limits["page"].get("height_mm"))
            if not any(wanted):
                skip("the page size", "the profile has no [page] width_mm or height_mm")
            elif any(abs(have - want) > PAGE_TOLERANCE_MM for have, want in zip(page, wanted) if want):
                found.append("{}: the page is {} x {} mm, the profile's {} x {} mm".format(
                    name, number_text(page[0]), number_text(page[1]), number_text(wanted[0]), number_text(wanted[1])))
        elif page and sample["kind"] == "pdf":
            widths = [value for venue in limits["venues"].values() for key, value in venue.items()
                      if key in ("width_mm", "double_width_mm")]
            if not widths:
                skip("the page width", "the profile has no [venue.*] width_mm or double_width_mm")
            elif not any(abs(page[0] - width) <= PAGE_TOLERANCE_MM for width in widths):
                nearest = min(widths, key=lambda width: abs(width - page[0]))
                found.append("{}: {} mm wide, none of the profile's widths ({} mm){}".format(
                    name, number_text(page[0]), ", ".join(number_text(width) for width in sorted(widths)),
                    "; nearest {} mm".format(number_text(nearest)) if len(set(widths)) > 1 else ""))
    return found, unchecked


def main(options):
    try:
        samples = read_samples(options.files)
    except (OSError, ValueError, TypeError, KeyError, ElementTree.ParseError) as error:
        print("voice: {}".format(error), file=sys.stderr)
        return 2
    if not options.against:
        print("```ini\n" + draft(samples, options.target) + "```")
        return 0
    try:
        with open(options.against, encoding="utf-8") as handle:
            text = handle.read()
        found, unchecked = drift(samples, text)
    except (OSError, ValueError, KeyError) as error:
        print("voice: cannot check against {}: {}".format(options.against, error), file=sys.stderr)
        return 2
    for line in found:
        print("voice: off the profile: " + line)
    for line in unchecked:
        print("voice: not checked: " + line)
    if not found:
        print("voice: {} keep the profile {}.".format(", ".join(base_name(sample) for sample in samples),
                                                      options.against))
    return 1 if found else 0
