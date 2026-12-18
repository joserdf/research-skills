#!/usr/bin/env python3
"""Find and check the author's voice profiles, and apply the figure profile.

    python3 <skill folder>/scripts/voice.py find LANG|figures [--project DIR]
    python3 <skill folder>/scripts/voice.py check FILE
    python3 <skill folder>/scripts/voice.py figures OUT [--profile FILE] [--project DIR]

A profile is a Markdown file: one per language for prose (`en`, `pt`) and for
slides (`slides-en`, `slides-pt`), `figures.md` for the author's figures in
reports and papers, and `figures-slides.md` for figures on slides. The project's `.agents/voice/<name>.md` overrides
the global `~/.config/research-skills/voice/<name>.md` (or
`$XDG_CONFIG_HOME/...`).

`find` prints the path of the profile in use and where it comes from, and
exits 1 when there is none. It looks for `.agents/` in DIR (default: the
current folder) and its parents, so that it works from inside an experiment's
worktree. `check` lists what is missing in a profile, and exits 1 when
something is; for a figure profile it also checks the Settings block.

`figures` writes OUT/profile.mplstyle (for matplotlib, stacked last by the
report skill's figure.py), OUT/figstyle.sty (colours and TikZ styles for
diagrams) and, when the profile has [structure], OUT/structure.json (RDKit
drawing options) from the Settings block of the figure profile in use, or of
FILE. It refuses a profile that `check` does not pass. [panels], [render]
and [raster] write nothing: the critic judges against them.

Standard library only, so it runs on Python 3.6.
"""

import argparse
import configparser
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(os.path.dirname(HERE), "assets", "profile.md")
FIGURES_TEMPLATE = os.path.join(os.path.dirname(HERE), "assets", "figures.md")
SLIDES_TEMPLATE = os.path.join(os.path.dirname(HERE), "assets", "slides.md")
LANGUAGES = ["en", "pt"]
FIGURES = "figures"
# The profiles a project or the user can have: prose voice per language,
# slides voice per language, and the figure style for documents and for slides.
NAMES = LANGUAGES + ["slides-" + language for language in LANGUAGES] + [FIGURES, "figures-slides"]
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
# Resolutions a profile may raise but never lower (journal guidelines: 300 dpi at print size).
MIN_DPI = {("raster", "min_dpi"): 300, ("render", "dpi"): 300}
# structure.json keys: the [structure] key and the RDKit MolDrawOptions name it sets.
RDKIT = {"bond_length_px": "fixedBondLength", "line_px": "bondLineWidth", "font_min_px": "minFontSize"}
# What the critic measures against when no figure profile is applied: the
# smallest sizes the journal guidelines allow (Nature: 5 pt text, 0.25 pt
# lines) and the colour-blind-safe palettes of the report skill's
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
    """The kind of a profile from its first line: voice, slides or figures."""
    if text.startswith("# Slides voice:"):
        return "slides"
    if text.startswith("# Figures"):
        return "figures"
    return "voice"


def problems(text):
    kind = kind_of(text)
    template = {"voice": TEMPLATE, "slides": SLIDES_TEMPLATE, "figures": FIGURES_TEMPLATE}[kind]
    with open(template, encoding="utf-8") as handle:
        wanted = [name for name, _ in sections(handle.read())]
    found = []
    first = text.split("\n", 1)[0].rstrip()
    if kind == "voice" and (not text.startswith("# Voice: ") or text.startswith("# Voice: LANGUAGE")):
        found.append("The first line must be '# Voice: <language>'.")
    if kind == "slides" and first == "# Slides voice: LANGUAGE":
        found.append("The first line must be '# Slides voice: <language>'.")
    if kind == "figures" and first not in ("# Figures", "# Figures: slides"):
        found.append("The first line must be '# Figures' (reports and papers) or '# Figures: slides'.")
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
    venues = [name for name in parser.sections() if name.startswith("venue.")]
    if not venues:
        found.append("The Settings block needs at least one [venue.NAME].")
    for section in parser.sections():
        if section in venues:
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


def write_figures(out, path, venue=None):
    """Write OUT/profile.mplstyle, OUT/figstyle.sty and, with [structure], OUT/structure.json."""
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
    for name, content in outputs:
        target = os.path.join(out, name)
        with open(target, "w", encoding="utf-8") as handle:
            handle.write(content)
        written.append(target)
    return written


def main():
    parser = argparse.ArgumentParser(description="Find and check voice profiles, and apply the figure profile.")
    commands = parser.add_subparsers(dest="command")
    finding = commands.add_parser("find", help="print the profile in use for a language or for figures")
    finding.add_argument("language", choices=NAMES)
    finding.add_argument("--project", default=".", help="folder to look for .agents/ from")
    checking = commands.add_parser("check", help="list what is missing in a profile")
    checking.add_argument("file")
    applying = commands.add_parser("figures", help="write profile.mplstyle, figstyle.sty and structure.json into a folder")
    applying.add_argument("out")
    applying.add_argument("--profile", help="the figure profile (default: the figures profile in use)")
    applying.add_argument("--slides", action="store_true", help="use the figures-slides profile in use")
    applying.add_argument("--venue", help="the venue whose sizes the style sheet takes (default: the first)")
    applying.add_argument("--project", default=".", help="folder to look for .agents/ from")
    options = parser.parse_args()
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
        name = "figures-slides" if options.slides else FIGURES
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
