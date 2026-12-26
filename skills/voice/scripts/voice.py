#!/usr/bin/env python3
"""Find and check the author's voice profiles, and apply the figure profile.

    python3 <skill folder>/scripts/voice.py find LANG|figures [--project DIR]
    python3 <skill folder>/scripts/voice.py check FILE
    python3 <skill folder>/scripts/voice.py figures OUT [--profile FILE | --slides | --poster] [--project DIR]
    python3 <skill folder>/scripts/voice.py extract FILE... [--target documents|slides|poster] [--against PROFILE]
    python3 <skill folder>/scripts/voice.py measure FILE... [--language en|pt]
    python3 <skill folder>/scripts/voice.py measure DRAFT... --against SAMPLE... [--words N]

A profile is a Markdown file: one per language for prose (`en`, `pt`), for
slides (`slides-en`, `slides-pt`) and for posters (`poster-en`, `poster-pt`),
`figures.md` for the author's figures in reports and papers,
`figures-slides.md` for figures on slides, and `figures-poster.md` for a
poster's page, type, grid and colours and its figures. The project's
`.agents/voice/<name>.md` overrides
the global `~/.config/research-skills/voice/<name>.md` (or
`$XDG_CONFIG_HOME/...`).

`find` prints the path of the profile in use and where it comes from, and
exits 1 when there is none. It looks for `.agents/` in DIR (default: the
current folder) and its parents, so that it works from inside an experiment's
worktree. `check` lists what is missing in a profile, and exits 1 when
something is; for a figure profile it also checks the Settings block.

`figures` writes OUT/profile.mplstyle (for matplotlib, stacked last by the
experiment-report skill's figure.py), OUT/figstyle.sty (colours and TikZ styles for
diagrams) and, when the profile has [structure], OUT/structure.json (RDKit
drawing options) from the Settings block of the figure profile in use, or of
FILE; for a poster profile, and for a slides profile with [colour], also
OUT/beamercolorthemeprofile.sty, the [colour] roles as the Beamer colours of
the poster skill's gemini theme or of the slides skill's talk.tex. It
refuses a profile that `check` does not pass. [panels], [render], [raster],
[page], [type] and [grid] write nothing: the critic judges against them.

`extract` drafts the Settings block of a figure profile from the author's
samples (PDF, PowerPoint, Beamer source), each value with the evidence for
it, or with --against lists what in the samples is off a profile and exits 1
when something is (style_extract.py). `measure` counts what a prose profile
quotes: sentence lengths, punctuation, first person, hedges and frequent
words (prose_stats.py). `measure --against` prints how far a draft drifts from
the author's samples, Burrows Delta and NCD calibrated on the samples' own
chunks; advisory, it always exits 0 (drift.py).

Standard library only, so it runs on Python 3.6.
"""

import argparse
import configparser
import json
import os
import re
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(os.path.dirname(HERE), "assets", "profile.md")
FIGURES_TEMPLATE = os.path.join(os.path.dirname(HERE), "assets", "figures.md")
SLIDES_TEMPLATE = os.path.join(os.path.dirname(HERE), "assets", "slides.md")
POSTER_TEMPLATE = os.path.join(os.path.dirname(HERE), "assets", "poster.md")
FIGURES_POSTER_TEMPLATE = os.path.join(os.path.dirname(HERE), "assets", "figures-poster.md")
LANGUAGES = ["en", "pt"]
FIGURES = "figures"
# The profiles a project or the user can have: prose voice, slides voice and
# poster voice per language, and the figure style for documents, slides and posters.
NAMES = (LANGUAGES + ["slides-" + language for language in LANGUAGES] + ["poster-" + language for language in LANGUAGES]
         + [FIGURES, "figures-slides", "figures-poster"])
# The first line of a figure profile, for each of its targets.
TARGETS = {"# Figures": "documents", "# Figures: slides": "slides", "# Figures: poster": "poster"}
OPTIONAL = ["Do not change", "Avoid", "Structures, renders and images"]
APPROVED = re.compile(r"^\*\*Approved:\*\* (\d{4}-\d{2}-\d{2})\s*$", flags=re.MULTILINE)
SECTION = re.compile(r"^## (.+?)\s*$", flags=re.MULTILINE)
COMMENT = re.compile(r"<!--.*?-->", flags=re.DOTALL)
INI = re.compile(r"^```ini[ \t]*\n(.*?)^```[ \t]*$", flags=re.MULTILINE | re.DOTALL)
HEX = re.compile(r"#[0-9A-Fa-f]{6}$")
ROLE = re.compile(r"[a-z]+$")
STYLES = ["-", "--", ":", "-."]
SPINES = ["left", "bottom", "right", "top"]
# Keys of the Settings block: required ones, and the kind of value of each.
VENUE_KEYS = {"width_mm": "number", "double_width_mm": "number", "font_min_pt": "number", "line_min_pt": "number"}
VENUE_REQUIRED = ["width_mm", "font_min_pt", "line_min_pt"]
KEYS = {
    "font": {"family": ("serif", "sans-serif"), "names": "list", "size_pt": "number", "usetex": ("yes", "no")},
    "lines": {"width_pt": "number", "marker_size_pt": "number", "styles": "styles"},
    "axes": {"spines": "spines", "ticks": ("in", "out"), "grid": ("yes", "no")},
    "diagram": {"line_pt": "number", "corner_pt": "number", "arrow": "word"},
    "panels": {"case": ("lower", "upper"), "bold": ("yes", "no"), "size_pt": "number",
               "position": ("top-left", "top-right"), "gutter_mm": "number"},
    # 2D chemical structures, in RDKit's own terms: its atom palettes and pixel sizes.
    "structure": {"palette": ("default", "bw", "cdk", "avalon"), "acs1996": ("yes", "no"),
                  "bond_length_px": "number", "line_px": "number", "font_min_px": "number"},
    "render": {"background": ("white", "transparent"), "ray": ("yes", "no"), "supersample": "number", "dpi": "number"},
    "raster": {"min_dpi": "number", "scale_bar": ("required", "optional"), "same_contrast": ("yes", "no")},
}
REQUIRED = {"font": ["family", "size_pt"], "palette": ["cycle"]}
# A poster profile's own sections: the page, the type sizes (in pt at print
# size), the column grid and the colour roles of the poster's theme.
POSTER_KEYS = {
    "page": {"width_mm": "number", "height_mm": "number", "margin_mm": "number", "bleed_mm": "number"},
    "type": {"title_pt": "number", "heading_pt": "number", "body_pt": "number", "caption_pt": "number",
             "footer_pt": "number"},
    "grid": {"columns": "count", "gutter_mm": "number", "side_mm": "number"},
}
POSTER_REQUIRED = {"page": ["width_mm", "height_mm", "margin_mm"],
                   "type": ["title_pt", "heading_pt", "body_pt", "caption_pt"],
                   "grid": ["columns", "gutter_mm", "side_mm"], "colour": ["page", "text", "banner", "bannertext",
                                                                          "heading", "accent"]}
# Type floors a poster profile may raise but never lower: the low ends of the
# sizes in K-Dense's poster checklist (vendor/latex-posters of the poster
# skill), for an A0 poster read from 1 to 2 m. The critic measures these three.
MIN_TYPE = {"title_pt": 72.0, "body_pt": 24.0, "caption_pt": 18.0}
# Type floors of a deck on the slides skill's 160 x 90 mm Beamer page: the
# frame title, the most common size of the deck, and the smallest text. A
# figures-slides profile may raise any of them in an optional [type] section
# (the smallest also through its first venue's font_min_pt), never lower them.
SLIDES_TYPE = {"title_pt": 24.0, "body_pt": 18.0, "caption_pt": 12.0}
SLIDES_KEYS = {"type": {key: "number" for key in SLIDES_TYPE}}
# WCAG 2.1 AA contrast for normal text, which the same checklist asks of a poster's body text.
MIN_CONTRAST = 4.5
# The [colour] roles, and the foreground/background pairs the theme draws text with.
COLOUR_ROLES = ["page", "text", "banner", "bannertext", "heading", "accent", "alert", "example"]
THEME_PAIRS = [("text", "page"), ("bannertext", "banner"), ("heading", "page"), ("accent", "page"),
               ("text", "alert"), ("heading", "alert"), ("text", "example"), ("heading", "example")]
# A slides profile's [colour] is optional and so is each role: a missing one
# keeps the look of the slides skill's talk.tex (Beamer's default theme: its
# structure blue, its green example text, \alert in dark red). banner, the
# title slide's band, follows heading and bannertext follows page. On a deck
# alert and example colour text on the page, not block fills as on a poster.
SLIDES_COLOURS = {"page": "#FFFFFF", "text": "#000000", "heading": "#3333B3", "accent": "#3333B3",
                  "alert": "#BF0000", "example": "#008000"}
SLIDES_PAIRS = [("text", "page"), ("heading", "page"), ("accent", "page"), ("alert", "page"), ("example", "page"),
                ("bannertext", "banner")]
# Resolutions a profile may raise but never lower (journal guidelines: 300 dpi at print size).
MIN_DPI = {("raster", "min_dpi"): 300, ("render", "dpi"): 300}
# structure.json keys: the [structure] key and the RDKit MolDrawOptions name it sets.
RDKIT = {"bond_length_px": "fixedBondLength", "line_px": "bondLineWidth", "font_min_px": "minFontSize"}
# What the critic measures against when no figure profile is applied: the
# smallest sizes the journal guidelines allow (Nature: 5 pt text, 0.25 pt
# lines) and the colour-blind-safe palettes of the experiment-report skill's
# figure.mplstyle (Paul Tol's bright) and Okabe and Ito's.
BASELINE = {
    "venues": {},
    "font_min_pt": 5.0,
    "line_min_pt": 0.25,
    "raster_min_dpi": 300.0,
    "palette": [
        "#4477AA", "#EE6677", "#228833", "#66CCEE", "#AA3377", "#CCBB44", "#BBBBBB",
        "#E69F00", "#56B4E9", "#009E73", "#F0E442", "#0072B2", "#D55E00", "#CC79A7",
    ],
}


def global_folder():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "research-skills", "voice")


def project_folder(start):
    folder = os.path.abspath(start)
    while True:
        if os.path.isdir(os.path.join(folder, ".agents")):
            return os.path.join(folder, ".agents", "voice")
        parent = os.path.dirname(folder)
        if parent == folder:
            return None
        folder = parent


def find(name, start):
    """The profile in use for a name (en, slides-pt, figures, ...), as (path, origin), or None."""
    project = project_folder(start)
    for folder, origin in ((project, "project"), (global_folder(), "global")):
        if folder and os.path.isfile(os.path.join(folder, name + ".md")):
            return os.path.join(folder, name + ".md"), origin
    return None


def sections(text):
    """Each section's name and its text without comments."""
    found = list(SECTION.finditer(text))
    result = []
    for index, match in enumerate(found):
        end = found[index + 1].start() if index + 1 < len(found) else len(text)
        result.append((match.group(1), COMMENT.sub("", text[match.end():end]).strip()))
    return result


def kind_of(text):
    """The kind of a profile from its first line: voice, slides, poster or figures."""
    if text.startswith("# Slides voice:"):
        return "slides"
    if text.startswith("# Poster voice:"):
        return "poster"
    if text.startswith("# Figures"):
        return "figures"
    return "voice"


def target_of(text):
    """What a figure profile serves, from its first line: documents, slides or poster (None when unknown)."""
    return TARGETS.get(text.split("\n", 1)[0].rstrip())


def problems(text):
    kind = kind_of(text)
    template = {"voice": TEMPLATE, "slides": SLIDES_TEMPLATE, "poster": POSTER_TEMPLATE,
                "figures": FIGURES_POSTER_TEMPLATE if target_of(text) == "poster" else FIGURES_TEMPLATE}[kind]
    with open(template, encoding="utf-8") as handle:
        wanted = [name for name, _ in sections(handle.read())]
    found = []
    first = text.split("\n", 1)[0].rstrip()
    if kind == "voice" and (not text.startswith("# Voice: ") or text.startswith("# Voice: LANGUAGE")):
        found.append("The first line must be '# Voice: <language>'.")
    if kind == "slides" and first == "# Slides voice: LANGUAGE":
        found.append("The first line must be '# Slides voice: <language>'.")
    if kind == "poster" and first == "# Poster voice: LANGUAGE":
        found.append("The first line must be '# Poster voice: <language>'.")
    if kind == "figures" and first not in TARGETS:
        found.append("The first line must be '# Figures' (reports and papers), '# Figures: slides' or "
                     "'# Figures: poster'.")
    if not APPROVED.search(text):
        found.append("The profile is not approved: the line '**Approved:** YYYY-MM-DD' is missing. "
                     "Show the profile to the author and set the date when they approve it.")
    present = dict(sections(text))
    for name in wanted:
        if name not in present:
            found.append("Section '## {}' is missing.".format(name))
        elif name not in OPTIONAL and not present[name]:
            found.append("Section '## {}' is empty.".format(name))
    if kind == "figures":
        found += settings_problems(text)
    return found


def settings(text):
    """The Settings block of a figure profile, parsed; ValueError when there is none or it does not parse."""
    blocks = INI.findall(COMMENT.sub("", text))
    if len(blocks) != 1:
        raise ValueError("The profile must hold exactly one ```ini block, under ## Settings.")
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read_string(blocks[0])
    except configparser.Error as error:
        raise ValueError("The Settings block does not parse: {}".format(str(error).splitlines()[0]))
    return parser


def listed(value):
    return [item.strip() for item in value.split(",") if item.strip()]


def value_problem(section, key, value, kind):
    """Why a value of the Settings block is wrong, or None."""
    where = "[{}] {}".format(section, key)
    if kind == "number":
        try:
            if float(value) <= 0:
                raise ValueError
        except ValueError:
            return "{} must be a positive number, not {!r}.".format(where, value)
    elif kind == "list":
        if not listed(value):
            return "{} must list at least one name.".format(where)
    elif kind == "styles":
        if not listed(value) or any(item not in STYLES for item in listed(value)):
            return "{} must list line styles among {}.".format(where, ", ".join(STYLES))
    elif kind == "spines":
        if any(item not in SPINES for item in listed(value)):
            return "{} must list spines among {}.".format(where, ", ".join(SPINES))
    elif kind == "count":
        if not re.match(r"[1-9][0-9]*$", value):
            return "{} must be a whole number of at least 1, not {!r}.".format(where, value)
    elif kind == "word":
        if not re.match(r"[A-Za-z][A-Za-z ]*$", value):
            return "{} must be a word, such as Stealth.".format(where)
    elif value not in kind:
        return "{} must be one of {}, not {!r}.".format(where, ", ".join(kind), value)
    return None


def settings_problems(text):
    try:
        parser = settings(text)
    except ValueError as error:
        return [str(error)]
    found = []
    poster = target_of(text) == "poster"
    slides = target_of(text) == "slides"
    venues = [name for name in parser.sections() if name.startswith("venue.")]
    if not venues:
        found.append("The Settings block needs at least one [venue.NAME].")
    for section in parser.sections():
        if (poster or slides) and section == "colour":
            continue  # colour_problems checks the colour roles and their contrast
        if poster and section in POSTER_KEYS:
            keys = POSTER_KEYS[section]
            required = POSTER_REQUIRED[section]
        elif slides and section in SLIDES_KEYS:
            keys = SLIDES_KEYS[section]
            required = []
        elif section in venues:
            keys = VENUE_KEYS
            required = VENUE_REQUIRED
        elif section == "palette":
            keys = {}
            required = REQUIRED["palette"]
        elif section in KEYS:
            keys = KEYS[section]
            required = REQUIRED.get(section, [])
        else:
            found.append("The Settings block has an unknown section [{}].".format(section))
            continue
        for key in required:
            if key not in parser[section]:
                found.append("[{}] needs {}.".format(section, key))
        for key, value in parser[section].items():
            if section == "palette":
                if not ROLE.match(key):
                    found.append("[palette] {}: a colour role is a lowercase word.".format(key))
                colours = listed(value) if key == "cycle" else [value.strip()]
                if any(not HEX.match(colour) for colour in colours):
                    found.append("[palette] {} must be #RRGGBB{}.".format(key, " colours" if key == "cycle" else ""))
                elif key == "cycle" and len(colours) < 2:
                    found.append("[palette] cycle must list at least two colours.")
            elif key not in keys:
                found.append("[{}] has an unknown key {}.".format(section, key))
            else:
                problem = value_problem(section, key, value, keys[key])
                if problem:
                    found.append(problem)
                elif (section, key) in MIN_DPI and float(value) < MIN_DPI[section, key]:
                    found.append("[{}] {} must be at least {}: a profile may raise the baseline, never lower it.".format(
                        section, key, MIN_DPI[section, key]))
    for section in REQUIRED:
        if not parser.has_section(section):
            found.append("The Settings block needs [{}].".format(section))
    if poster:
        found += poster_problems(parser)
    if slides and parser.has_section("colour"):
        found += colour_problems(parser, [], SLIDES_PAIRS, slides_colour_roles(parser))
    if slides and parser.has_section("type"):
        for key, floor in sorted(SLIDES_TYPE.items()):
            value = number(parser, "type", key)
            if value is not None and value < floor:
                found.append("[type] {} must be at least {:g}: a profile may raise the deck floors, never lower "
                             "them.".format(key, floor))
    return found


def luminance(colour):
    """WCAG 2.1 relative luminance of #RRGGBB."""
    channels = []
    for start in (1, 3, 5):
        value = int(colour[start:start + 2], 16) / 255.0
        channels.append(value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast(first, second):
    """WCAG 2.1 contrast ratio of two #RRGGBB colours, from 1 to 21."""
    light, dark = sorted((luminance(first), luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def colour_roles(parser):
    """The [colour] roles of a poster profile; alert and example default to page."""
    roles = {key: value.strip() for key, value in parser["colour"].items() if key in COLOUR_ROLES}
    for role in ("alert", "example"):
        if role not in roles and "page" in roles:
            roles[role] = roles["page"]
    return roles


def slides_colour_roles(parser):
    """Every [colour] role of a slides profile, the missing ones from talk.tex's look (SLIDES_COLOURS)."""
    roles = dict(SLIDES_COLOURS)
    if parser is not None and parser.has_section("colour"):
        roles.update((key, value.strip()) for key, value in parser["colour"].items() if key in COLOUR_ROLES)
    roles.setdefault("banner", roles["heading"])
    roles.setdefault("bannertext", roles["page"])
    return roles


def number(parser, section, key):
    try:
        return float(parser.get(section, key))
    except (configparser.Error, ValueError):
        return None


def column_mm(parser):
    """The width of one column of a poster's grid, or None when the grid does not give it."""
    width, side, gutter = (number(parser, "page", "width_mm"), number(parser, "grid", "side_mm"),
                           number(parser, "grid", "gutter_mm"))
    columns = number(parser, "grid", "columns")
    if None in (width, side, gutter, columns) or columns < 1:
        return None
    return (width - 2 * side - (columns - 1) * gutter) / columns


def poster_problems(parser):
    """What a poster profile's own sections lack: page, type, grid, colours and their contrast."""
    found = []
    for section in ("page", "type", "grid", "colour"):
        if not parser.has_section(section):
            found.append("A poster profile needs [{}].".format(section))
    if parser.has_section("type"):
        for key, floor in sorted(MIN_TYPE.items()):
            value = number(parser, "type", key)
            if value is not None and value < floor:
                found.append("[type] {} must be at least {:g}: a profile may raise the baseline, never lower it.".format(
                    key, floor))
        sizes = [number(parser, "type", key) for key in ("title_pt", "heading_pt", "body_pt", "caption_pt")]
        if None not in sizes and sizes != sorted(sizes, reverse=True):
            found.append("[type] sizes must not grow from title_pt to heading_pt, body_pt and caption_pt.")
        footer, body = number(parser, "type", "footer_pt"), number(parser, "type", "body_pt")
        if footer is not None and body is not None and footer > body:
            found.append("[type] footer_pt must not be larger than body_pt.")
    if parser.has_section("page") and parser.has_section("grid"):
        column = column_mm(parser)
        if column is not None and column <= 0:
            found.append("[grid] leaves no room for the columns: page width_mm minus 2 side_mm and the gutters is not positive.")
        elif column is not None:
            for section in parser.sections():
                if not section.startswith("venue."):
                    continue
                for key, span in (("width_mm", 1), ("double_width_mm", 2)):
                    allowed = span * column + (span - 1) * number(parser, "grid", "gutter_mm")
                    value = number(parser, section, key)
                    if value is not None and value > allowed + 0.5:
                        found.append("[{}] {} is {:g} mm, wider than {} of the grid ({:.1f} mm).".format(
                            section, key, value, "one column" if span == 1 else "two columns and a gutter", allowed))
    if parser.has_section("colour"):
        found += colour_problems(parser, POSTER_REQUIRED["colour"], THEME_PAIRS, colour_roles(parser))
    return found


def colour_problems(parser, required, theme_pairs, roles):
    """What is wrong in [colour]: missing or unknown keys, values that are not #RRGGBB, and each text pair
    (the theme's, then the profile's own pairs) under the contrast floor, measured on roles."""
    found = []
    colour = parser["colour"]
    for key in required:
        if key not in colour:
            found.append("[colour] needs {}.".format(key))
    for key, value in colour.items():
        if key in COLOUR_ROLES:
            if not HEX.match(value.strip()):
                found.append("[colour] {} must be #RRGGBB.".format(key))
        elif key not in ("pairs", "min_contrast"):
            found.append("[colour] has an unknown key {}; the roles are {}.".format(key, ", ".join(COLOUR_ROLES)))
    least = MIN_CONTRAST
    if "min_contrast" in colour:
        problem = value_problem("colour", "min_contrast", colour["min_contrast"], "number")
        if problem:
            return found + [problem]
        least = float(colour["min_contrast"])
        if least < MIN_CONTRAST:
            found.append("[colour] min_contrast must be at least {:g}: a profile may raise the baseline, never "
                         "lower it.".format(MIN_CONTRAST))
            least = MIN_CONTRAST
    pairs = list(theme_pairs)
    for pair in listed(colour.get("pairs", "")):
        parts = [part.strip() for part in pair.split("/")]
        if len(parts) != 2 or any(part not in COLOUR_ROLES for part in parts):
            found.append("[colour] pairs: {!r} must be foreground/background, two roles among {}.".format(
                pair, ", ".join(COLOUR_ROLES)))
        else:
            pairs.append(tuple(parts))
    for foreground, background in pairs:
        if all(role in roles and HEX.match(roles[role]) for role in (foreground, background)):
            ratio = contrast(roles[foreground], roles[background])
            if ratio < least - 0.005:
                found.append("[colour] {} on {} has a contrast of {:.2f}:1, below {:g}:1.".format(
                    foreground, background, ratio, least))
    return found


def limits(text):
    """What the critic measures against: venues with their widths and minimums, and the palette."""
    parser = settings(text)
    venues = {}
    for section in parser.sections():
        if section.startswith("venue."):
            venues[section[len("venue."):]] = {key: float(value) for key, value in parser[section].items()}
    palette = listed(parser.get("palette", "cycle", fallback=""))
    palette += [value.strip() for key, value in parser["palette"].items() if key != "cycle"] if parser.has_section("palette") else []
    first = venues[sorted(venues, key=lambda name: parser.sections().index("venue." + name))[0]] if venues else {}
    result = {
        "venues": venues,
        "font_min_pt": first.get("font_min_pt", BASELINE["font_min_pt"]),
        "line_min_pt": first.get("line_min_pt", BASELINE["line_min_pt"]),
        "raster_min_dpi": max(BASELINE["raster_min_dpi"], float(parser.get("raster", "min_dpi", fallback=0))),
        "palette": sorted(set(colour.upper() for colour in palette)),
    }
    for section in ("panels", "structure", "render", "raster"):
        if parser.has_section(section):
            result[section] = dict(parser[section].items())
    if target_of(text) == "poster":
        result["page"] = {key: float(value) for key, value in parser["page"].items()}
        result["type"] = {key: float(value) for key, value in parser["type"].items()}
        result["grid"] = {key: float(value) for key, value in parser["grid"].items()}
        result["column_mm"] = column_mm(parser)
    return result


def nearest_colour(colour, palette):
    """The colour of the palette closest to colour (#RRGGBB), by distance in RGB, or None for an empty palette."""
    def rgb(value):
        return [int(value[index:index + 2], 16) for index in (1, 3, 5)]
    if not palette:
        return None
    wanted = rgb(colour)
    return min(sorted(palette), key=lambda other: sum((a - b) ** 2 for a, b in zip(rgb(other), wanted)))


def poster_limits(text=None):
    """What the poster critic measures against: the poster profile's, or the type floors alone."""
    if text is None:
        return {"type": dict(MIN_TYPE), "raster_min_dpi": BASELINE["raster_min_dpi"]}
    return limits(text)


def slides_limits(text=None):
    """What the deck critic measures against: the slides type floors, raised by a figures-slides profile, and
    the colour roles (talk.tex's without a profile); with a profile also its palette, for off-profile text."""
    result = {"type": dict(SLIDES_TYPE), "raster_min_dpi": BASELINE["raster_min_dpi"],
              "colour": slides_colour_roles(None)}
    if text is not None:
        found = limits(text)
        parser = settings(text)
        result["colour"] = slides_colour_roles(parser)
        result["palette"] = found["palette"]
        for key in SLIDES_TYPE:
            result["type"][key] = max(SLIDES_TYPE[key], number(parser, "type", key) or 0.0)
        result["type"]["caption_pt"] = max(result["type"]["caption_pt"], found["font_min_pt"])
        result["raster_min_dpi"] = found["raster_min_dpi"]
    return result


def venue_of(parser, venue=None):
    names = [name[len("venue."):] for name in parser.sections() if name.startswith("venue.")]
    if venue is None:
        return names[0]
    if venue not in names:
        raise ValueError("The profile has no [venue.{}]; it has: {}.".format(venue, ", ".join(names)))
    return venue


def mplstyle(text, source, venue=None):
    """The matplotlib style sheet of a figure profile, at the size of one venue (default: the first)."""
    parser = settings(text)
    venue = venue_of(parser, venue)
    width = float(parser["venue." + venue]["width_mm"]) / 25.4
    font = parser["font"]
    size = font["size_pt"]
    lines = [
        "# Generated by voice.py figures from {} (venue {}). Change the profile, not this file.".format(source, venue),
        "font.family : " + font["family"],
    ]
    if "names" in font:
        lines.append("font.{} : {}".format(font["family"], ", ".join(listed(font["names"]))))
    for key in ("font.size", "axes.labelsize", "axes.titlesize", "xtick.labelsize", "ytick.labelsize",
                "legend.fontsize", "figure.titlesize"):
        lines.append("{} : {}".format(key, size))
    lines += [
        "text.usetex : {}".format(font.get("usetex", "no") == "yes"),
        "pdf.fonttype : 42",
        "ps.fonttype : 42",
        "savefig.bbox : standard",
        "figure.constrained_layout.use : True",
        "figure.figsize : {:.3f}, {:.3f}".format(width, width * 0.75),
    ]
    colours = [colour[1:] for colour in listed(parser["palette"]["cycle"])]
    cycle = "cycler('color', {!r})".format(colours)
    if parser.has_section("lines"):
        styles = listed(parser["lines"].get("styles", ""))
        if styles:
            repeated = (styles * len(colours))[: len(colours)]
            cycle += " + cycler('ls', {!r})".format(repeated)
        if "width_pt" in parser["lines"]:
            lines.append("lines.linewidth : " + parser["lines"]["width_pt"])
        if "marker_size_pt" in parser["lines"]:
            lines.append("lines.markersize : " + parser["lines"]["marker_size_pt"])
    lines.append("axes.prop_cycle : " + cycle)
    if parser.has_section("axes"):
        axes = parser["axes"]
        if "spines" in axes:
            drawn = listed(axes["spines"])
            for spine in SPINES:
                lines.append("axes.spines.{} : {}".format(spine, spine in drawn))
            lines.append("xtick.top : {}".format("top" in drawn))
            lines.append("ytick.right : {}".format("right" in drawn))
        if "ticks" in axes:
            lines += ["xtick.direction : " + axes["ticks"], "ytick.direction : " + axes["ticks"]]
        if "grid" in axes:
            lines.append("axes.grid : {}".format(axes["grid"] == "yes"))
    return "\n".join(lines) + "\n"


def texstyle(text, source):
    """figstyle.sty: the profile's colours and TikZ styles for diagrams."""
    parser = settings(text)
    font = parser["font"]
    diagram = parser["diagram"] if parser.has_section("diagram") else {}
    size = float(font["size_pt"])
    roles = [(key, value.strip()[1:]) for key, value in parser["palette"].items() if key != "cycle"]
    cycle = [colour[1:] for colour in listed(parser["palette"]["cycle"])]
    lines = [
        "% Generated by voice.py figures from {}. Change the profile, not this file.".format(source),
        "\\NeedsTeXFormat{LaTeX2e}",
        "\\ProvidesPackage{figstyle}",
        "\\RequirePackage{xcolor}",
        "\\RequirePackage{tikz}",
        "\\usetikzlibrary{arrows.meta,positioning}",
    ]
    lines += ["\\definecolor{{fig{}}}{{HTML}}{{{}}}".format(role, colour.upper()) for role, colour in roles]
    lines += ["\\definecolor{{figc{}}}{{HTML}}{{{}}}".format(index, colour.upper()) for index, colour in enumerate(cycle, 1)]
    if font["family"] == "sans-serif":
        lines.append("\\renewcommand{\\familydefault}{\\sfdefault}")
    draw = "figmain" if "main" in dict(roles) else "black"
    lines += [
        "\\tikzset{",
        "  fig font/.style={{font=\\fontsize{{{:g}}}{{{:g}}}\\selectfont}},".format(size, round(size * 1.2, 1)),
        "  fig node/.style={{fig font, draw={}, line width={}pt, rounded corners={}pt, align=center, inner sep=3pt}},".format(
            draw, diagram.get("line_pt", "0.8"), diagram.get("corner_pt", "2")),
        "  fig arrow/.style={{-{{{}}}, line width={}pt}},".format(diagram.get("arrow", "Stealth"), diagram.get("line_pt", "0.8")),
        "}",
        "\\AtBeginDocument{\\@ifpackageloaded{pgfplots}{\\pgfplotscreateplotcyclelist{fig}{"
        + ",".join("{{figc{}}}".format(index) for index in range(1, len(cycle) + 1)) + "}}{}}",
        "\\endinput",
    ]
    return "\n".join(lines) + "\n"


def structure_options(text, source):
    """structure.json for RDKit drawings, or None when the profile has no [structure].

    It names an atom palette ("default", "bw", "cdk", "avalon": the figures
    skill calls MolDrawOptions.use<Palette>AtomPalette), whether to call
    rdMolDraw2D.SetACS1996Mode, and MolDrawOptions values in pixels."""
    parser = settings(text)
    if not parser.has_section("structure"):
        return None
    structure = parser["structure"]
    options = {"generated_from": source, "palette": structure.get("palette", "default"),
               "acs1996": structure.get("acs1996", "no") == "yes"}
    for key, name in sorted(RDKIT.items()):
        if key in structure:
            options[name] = float(structure[key])
    return json.dumps(options, indent=1, sort_keys=True) + "\n"


def beamer_colours(text, source):
    """beamercolorthemeprofile.sty: the [colour] roles as the Beamer colours the gemini theme draws with."""
    roles = colour_roles(settings(text))
    lines = [
        "% Generated by voice.py figures from {}. Change the profile, not this file.".format(source),
        "% Load it with \\usecolortheme{profile} after \\usetheme{gemini}.",
    ]
    lines += ["\\definecolor{{poster{}}}{{HTML}}{{{}}}".format(role, roles[role][1:].upper()) for role in COLOUR_ROLES]
    lines += [
        "\\setbeamercolor{palette primary}{fg=postertext,bg=posterpage}",
        "\\setbeamercolor{palette secondary}{fg=postertext,bg=posterpage}",
        "\\setbeamercolor{palette tertiary}{fg=posterpage,bg=postertext}",
        "\\setbeamercolor{palette quaternary}{fg=postertext,bg=posterpage}",
        "\\setbeamercolor{structure}{fg=posteraccent}",
        "\\setbeamercolor{background canvas}{bg=posterpage}",
        "\\setbeamercolor{normal text}{fg=postertext,bg=posterpage}",
        "\\setbeamercolor{headline}{fg=posterbannertext,bg=posterbanner}",
        "\\setbeamercolor{headline rule}{bg=posteraccent}",
        "\\setbeamercolor{block title}{fg=posterheading,bg=posterpage}",
        "\\setbeamercolor{block separator}{bg=postertext}",
        "\\setbeamercolor{block body}{fg=postertext,bg=posterpage}",
        "\\setbeamercolor{block title alerted}{fg=posterheading,bg=posteralert}",
        "\\setbeamercolor{block separator alerted}{bg=postertext}",
        "\\setbeamercolor{block body alerted}{fg=postertext,bg=posteralert}",
        "\\setbeamercolor{block title example}{fg=posterheading,bg=posterexample}",
        "\\setbeamercolor{block separator example}{bg=postertext}",
        "\\setbeamercolor{block body example}{fg=postertext,bg=posterexample}",
        "\\setbeamercolor{heading}{fg=postertext}",
        "\\setbeamercolor{item}{fg=posteraccent}",
    ]
    lines += ["\\setbeamercolor{{bibliography {}}}{{fg=postertext}}".format(part)
              for part in ("item", "entry author", "entry title", "entry location", "entry note")]
    return "\n".join(lines) + "\n"


def slides_beamer_colours(text, source):
    """beamercolorthemeprofile.sty for a deck: the [colour] roles as the Beamer colours talk.tex draws with."""
    roles = slides_colour_roles(settings(text))
    lines = [
        "% Generated by voice.py figures from {}. Change the profile, not this file.".format(source),
        "% talk.tex loads it with \\usecolortheme{profile} after its own colours.",
    ]
    lines += ["\\definecolor{{slides{}}}{{HTML}}{{{}}}".format(role, roles[role][1:].upper()) for role in COLOUR_ROLES]
    lines += [
        "\\setbeamercolor{background canvas}{bg=slidespage}",
        "\\setbeamercolor{normal text}{fg=slidestext,bg=slidespage}",
        "\\setbeamercolor{structure}{fg=slidesaccent}",
        "\\setbeamercolor{item}{fg=slidesaccent}",
        "\\setbeamercolor{frametitle}{fg=slidesheading}",
        "% The title slide draws a band behind the title when title has a background.",
        "\\setbeamercolor{title}{fg=slidesbannertext,bg=slidesbanner}",
        "\\setbeamercolor{alerted text}{fg=slidesalert}",
        "\\setbeamercolor{example text}{fg=slidesexample}",
    ]
    lines += ["\\setbeamercolor{{bibliography {}}}{{fg=slidestext}}".format(part)
              for part in ("item", "entry author", "entry title", "entry location", "entry note")]
    return "\n".join(lines) + "\n"


def write_figures(out, path, venue=None):
    """Write OUT/profile.mplstyle, OUT/figstyle.sty, with [structure] OUT/structure.json and, for a
    poster profile or a slides profile with [colour], OUT/beamercolorthemeprofile.sty."""
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    found = problems(text) if kind_of(text) == "figures" else ["{} is not a figure profile.".format(path)]
    if found:
        raise ValueError("\n".join(found))
    os.makedirs(out, exist_ok=True)
    written = []
    outputs = [("profile.mplstyle", mplstyle(text, path, venue)), ("figstyle.sty", texstyle(text, path))]
    structure = structure_options(text, path)
    if structure:
        outputs.append(("structure.json", structure))
    if target_of(text) == "poster":
        outputs.append(("beamercolorthemeprofile.sty", beamer_colours(text, path)))
    elif target_of(text) == "slides" and settings(text).has_section("colour"):
        outputs.append(("beamercolorthemeprofile.sty", slides_beamer_colours(text, path)))
    for name, content in outputs:
        target = os.path.join(out, name)
        with open(target, "w", encoding="utf-8") as handle:
            handle.write(content)
        written.append(target)
    return written


def positive(text):
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def main():
    parser = argparse.ArgumentParser(description="Find and check voice profiles, and apply the figure profile.")
    commands = parser.add_subparsers(dest="command")
    finding = commands.add_parser("find", help="print the profile in use for a language or for figures")
    finding.add_argument("language", choices=NAMES)
    finding.add_argument("--project", default=".", help="folder to look for .agents/ from")
    checking = commands.add_parser("check", help="list what is missing in a profile")
    checking.add_argument("file")
    applying = commands.add_parser("figures", help="write the style files of a figure profile into a folder")
    applying.add_argument("out")
    which = applying.add_mutually_exclusive_group()
    which.add_argument("--profile", help="the figure profile (default: the figures profile in use)")
    which.add_argument("--slides", action="store_true", help="use the figures-slides profile in use")
    which.add_argument("--poster", action="store_true", help="use the figures-poster profile in use")
    applying.add_argument("--venue", help="the venue whose sizes the style sheet takes (default: the first)")
    applying.add_argument("--project", default=".", help="folder to look for .agents/ from")
    extracting = commands.add_parser("extract", help="draft a figure profile's Settings from samples, or check them")
    extracting.add_argument("files", nargs="+", help="PDF, SVG, EPS, PowerPoint or Beamer (.tex, .sty) samples")
    extracting.add_argument("--target", choices=["documents", "slides", "poster"], default="documents",
                            help="the profile to draft (default: documents)")
    extracting.add_argument("--against", help="list what in the samples is off this figure profile instead")
    measuring = commands.add_parser("measure", help="count sentence lengths, punctuation and words of prose samples")
    measuring.add_argument("files", nargs="+", help=".txt, .md, .tex, .docx or .pdf samples")
    measuring.add_argument("--language", choices=LANGUAGES, help="default: guessed from common words")
    measuring.add_argument("--against", nargs="+", metavar="SAMPLE",
                           help="the author's samples: print how far each FILE drifts from them instead")
    measuring.add_argument("--words", type=positive, default=150,
                           help="with --against: how many of the samples' most frequent words Delta counts "
                                "(default: 150)")
    options = parser.parse_args()
    if options.command in ("extract", "measure"):
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        if options.command == "extract":
            import style_extract
            return style_extract.main(options)
        if options.against:
            import drift
            return drift.main(options)
        import prose_stats
        return prose_stats.main(options)
    if options.command == "find":
        found = find(options.language, options.project)
        if not found:
            print("voice: no {} profile; the voice skill makes one".format(options.language), file=sys.stderr)
            return 1
        print("{}\t{}".format(*found))
        return 0
    if options.command == "check":
        try:
            with open(options.file, encoding="utf-8") as handle:
                text = handle.read()
        except OSError as error:
            print("voice: cannot read {}: {}".format(options.file, error.strerror), file=sys.stderr)
            return 2
        found = problems(text)
        for problem in found:
            print("voice: " + problem, file=sys.stderr)
        return 1 if found else 0
    if options.command == "figures":
        name = "figures-slides" if options.slides else "figures-poster" if options.poster else FIGURES
        path = options.profile or (find(name, options.project) or (None,))[0]
        if not path:
            print("voice: no {} profile; the voice skill makes one".format(name), file=sys.stderr)
            return 1
        try:
            written = write_figures(options.out, path, options.venue)
        except (OSError, ValueError) as error:
            print("voice: not written. {}".format(error), file=sys.stderr)
            return 1
        for target in written:
            print(target)
        return 0
    parser.print_help(sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
