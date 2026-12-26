#!/usr/bin/env python3
"""Plans, critic rounds and the gate for the figures of a report or a paper.

    python3 figcritic.py plan figures/<name> --kind KIND
    python3 figcritic.py pin figures/<name>.plan.md
    python3 figcritic.py round figures/<name>.<ext> (--profile FILE | --baseline) [--width-mm MM] [--more WORDS]
    python3 figcritic.py check figures/<name>.<ext> [...]
    python3 figcritic.py poster POSTER.pdf --critique FILE (--profile FILE | --baseline) [--more WORDS]
    python3 figcritic.py slides TALK.pdf --critique FILE (--profile FILE | --baseline) [--more WORDS]
    python3 figcritic.py ledger CRITIQUE

A plot is figures/<name>.py with its data figures/<name>.csv. Every other
figure (a diagram, a structure, a render, an image, a screenshot, a composite,
one drawn by an outside tool, one made by hand) carries figures/<name>.plan.md:
what it shows, how it is built, and the sha256 of each input. plan writes that
file, and for a diagram also figures/<name>.tex and figures/figstyle.sty when
they are missing. pin fills in the sha256 of the inputs the plan lists.

round measures the figure (measure_figure.py of the voice skill, through uv)
against a figure profile or the baseline, checks a 2D structure by reading the
molecule back from the drawing (structure_roundtrip.py, through uv), and adds
a round to figures/<name>.critique.md pinned to the figure's sha256. Each
failed measurement is an open finding. A fresh critic then reads the figure
and writes its findings under the round. After three rounds, round refuses a
fourth unless --more gives the words in which the user asked for it; they are
written as the round's **More:** line.

ledger prints the findings the user kept, from every round of a critique (a
figure's, a poster's poster.critique.md or a deck's talk.critique.md), with
their reasons. Each fresh
critic gets it, and raises a kept finding again only with new evidence, marked
inside the finding: `(recurs round <r> <id>: <what is new>)`.

check, and problems() for experiment_report.py and paper.py, pass a figure only when its
plan is approved with every input as pinned (a hand-made figure also signed
off by the user), and the last round of its critique is of the figure as it is
now, judged by a critic, with no open finding and no recurs mark that names
anything but a finding kept in an earlier round. It compares hashes only and
never rebuilds a figure.

poster adds a round to a whole poster's critique (the poster skill's
poster.critique.md): it measures the PDF with its layout, at print size when
the poster profile gives the page, and opens a finding for more than one page,
a page of another shape, text below the type floors (the smallest line, the
largest and the most common), text or images inside the printer's margin,
text no wider than a column that starts or ends in a gutter of the grid, text lines that overlap,
placed images below the resolution floor, and fonts not embedded. K-Dense's
review_poster.sh (MIT, the poster skill's vendor/latex-posters) checks the
page, the fonts and the image resolution with poppler; these are its checks,
measured with PyMuPDF.

slides adds a round to a whole deck's critique (the slides skill's
talk.critique.md): it measures every page of the PDF with its layout and
opens a finding for a page that is not the 160 x 90 mm of the slides
template, text below the smallest type floor, a page whose largest text is
below the title's floor, a deck whose most common text size is below the
body's, text past the template's margins (8 mm at the sides, 5 mm at the top,
the page's bottom edge, each less 1 mm of tolerance), text lines that overlap, placed images below the
resolution floor, fonts not embedded, text under 4.5:1 contrast on the page
(white, or the [colour] page of a figures-slides profile; WCAG's ratio, held
at its normal-text level at every size because projectors wash colours out),
with a profile text colours that are none of its colour roles or palette
colours (greys pass), and a frame with more than 7 bullets or 40 words of
body text (backup and reference frames are exempt from these two).
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
VOICE = os.path.join(HERE, "..", "voice", "scripts")
REPORT_ASSETS = os.path.join(HERE, "..", "experiment-report", "assets")
ROUNDTRIP = os.path.join(HERE, "structure_roundtrip.py")
KINDS = ["diagram", "structure", "render", "image", "screenshot", "composite", "external", "hand-made"]
AXES = ["faithfulness", "conciseness", "readability", "aesthetics"]
MAX_ROUNDS = 3
# The widest figure when no profile names venues: Elsevier's full page, the
# widest of the venues figure-baseline.md lists.
BASELINE_WIDTH_MM = 190.0
# How far a poster's text may stray past a margin or a gutter edge (mm), and
# how much of the smaller of two text lines may lie under the other.
POSTER_TOLERANCE_MM = 1.0
POSTER_OVERLAP = 0.3
# The slides template's page and its text margins (mm): text past them is cut
# by a projector or runs off the frame. The bottom margin is the page's edge,
# where an overfull frame spills.
SLIDES_PAGE_MM = (160.0, 90.0)
SLIDES_MARGIN_MM = {"left": 8.0, "right": 8.0, "top": 5.0, "bottom": 1.0}
# The most a main frame holds: bullets and words of body text (lines at body
# size or larger, below the title's size).
# 40 words is the top of the Beamer user guide's 20 to 40 for a usual frame.
SLIDES_BULLETS = 7
SLIDES_WORDS = 40
# The template's page colour, unless a profile's [colour] gives another.
# Text this close to the page (under 1.91:1, the contrast with white of half
# luminance: light text on a light page, near-black on a dark one) sits on a
# fill the measurement does not see; it is left to the critic, and so is text
# in the profile's banner text colour.
SLIDES_PAGE = "#FFFFFF"
SLIDES_LIGHT = 0.5
SLIDES_FILL = (1.0 + 0.05) / (SLIDES_LIGHT + 0.05)
SLIDES_EXEMPT = re.compile(r"^(?:Backup:|References|Referências)")
BULLET = re.compile(r"^[\u2022\u2013\u2014\u25B8\u25B6\u25AA\u25CF-]")
FIELD = re.compile(r"^\*\*([A-Za-z0-9 ]+):\*\* *(.*?)\s*$", flags=re.MULTILINE)
COMMENT = re.compile(r"<!--.*?-->", flags=re.DOTALL)
DATE = re.compile(r"\d{4}-\d{2}-\d{2}$")
ROUND = re.compile(r"^## Round (\d+)\s*$", flags=re.MULTILINE)
FINDING = re.compile(r"^- ([MF]\d+) \[([a-z-]+)\] (.+?)\s+(?:—|--)\s+(open|kept:.*|addressed.*)$")
RECURS = re.compile(r"\(recurs\b([^)]*)\)")
RECURS_MARK = re.compile(r"^ round (\d+) ([MF]\d+): *(.*?)\s*$")
INPUT = re.compile(r"^- (\S+)(?: sha256:([0-9a-f]{64}))?\s*$")

PLAN = """# Figure: {name}

**Approved:** never
**Kind:** {kind}
**Build:** {build}
{signed}**Inputs:**
{inputs}

<!-- Approved: the date the user approved this plan, before the figure is
drawn. Build: the exact command that makes figures/{name} from its inputs,
with the tool and its version, e.g. `pymol -cq render.pml` (PyMOL 3.1.0);
"none" for a figure made by hand. Inputs: one line per file the figure is made
from, its path from the folder that holds figures/; `figcritic.py pin` fills
in each sha256. A hand-made figure also has Source (its editable file or link)
and Signed off (the date the user checked the exported file). -->

## What it shows

<!-- The one message of the figure, for the reader. -->

## Elements

<!-- Everything the figure holds, each with where it comes from: for a
diagram its boxes, arrows and labels and what each means; for a structure the
input file; for a render the structure, the view, the representation and the
colours; for an image the source and the crop. The critic checks the figure
against this list: nothing added, nothing dropped. -->

## Style

<!-- The tokens it uses: palette roles, font and sizes, line weights, from the
figure profile or the baseline. -->
"""

DIAGRAM = """% Standalone diagram: build it with latexmk -pdf {name}.tex, include {name}.pdf.
\\documentclass[border=1pt]{{standalone}}
\\ifdefined\\pdftrailerid \\pdftrailerid{{}}\\pdfinfoomitdate=1 \\fi
\\usepackage{{figstyle}}
\\begin{{document}}
\\begin{{tikzpicture}}[node distance=6mm and 10mm]
  \\node[fig node] (a) {{Input}};
  \\node[fig node, right=of a] (b) {{Output}};
  \\draw[fig arrow] (a) -- (b);
\\end{{tikzpicture}}
\\end{{document}}
"""

CRITIQUE = """# Critique: {name}

<!-- One round per critique of the figure. figcritic.py round adds a round
with the figure's sha256 and the failed measurements. The critic, a fresh
agent that has not seen the figure being made, writes its findings below the
round, one line each: `- F<n> [axis] what is wrong -- open`, with an axis of
faithfulness, conciseness, readability or aesthetics, and sets Critic to who
judged it. A finding the user decides to keep reads `-- kept: <their reason>`.
The critic gets the kept findings (figcritic.py ledger) and raises one again
only with new evidence, marked inside the finding: `(recurs round <r> <id>:
<what is new>)`. Only the last round counts for the gate. -->
"""


class Refusal(Exception):
    pass


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def write(path, text):
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fields(text):
    return dict(FIELD.findall(COMMENT.sub("", text)))


def stem_of(path):
    """figures/<name> for figures/<name>.<ext> and figures/<name>.plan.md."""
    path = path[: -len(".plan.md")] if path.endswith(".plan.md") else path
    return os.path.splitext(path)[0] if os.path.splitext(path)[1] in (".pdf", ".png", ".svg", ".jpg", ".jpeg",
                                                                      ".tif", ".tiff", ".eps", ".tex") else path


def root_of(stem):
    """The folder that holds figures/: the experiment or the paper."""
    return os.path.dirname(os.path.dirname(os.path.abspath(stem)))


def plan_inputs(text):
    """The Inputs list of a plan, as (path, pinned sha256 or None)."""
    body = COMMENT.sub("", text)
    match = re.search(r"^\*\*Inputs:\*\*[ \t]*\n((?:- .*\n?)*)", body, flags=re.MULTILINE)
    if not match:
        return []
    found = []
    for line in match.group(1).splitlines():
        entry = INPUT.match(line.strip())
        if entry:
            found.append((entry.group(1), entry.group(2)))
    return found


def is_plot(stem):
    return os.path.isfile(stem + ".py") and os.path.isfile(stem + ".csv")


def kind_of(stem):
    if is_plot(stem):
        return "plot"
    if os.path.isfile(stem + ".plan.md"):
        return fields(read(stem + ".plan.md")).get("Kind")
    return None


def plan(stem, kind):
    if kind not in KINDS:
        raise Refusal("The kind must be one of: {}.".format(", ".join(KINDS)))
    folder = os.path.dirname(os.path.abspath(stem))
    if os.path.basename(folder) != "figures":
        raise Refusal("A figure lives in a figures/ folder: give figures/<name>.")
    name = os.path.basename(stem)
    path = stem + ".plan.md"
    if os.path.exists(path):
        raise Refusal("{} already exists.".format(path))
    os.makedirs(folder, exist_ok=True)
    inputs = "- <path from the folder that holds figures/>"
    build = "<command> (<tool> <version>)"
    if kind == "diagram":
        tex = stem + ".tex"
        if not os.path.exists(tex):
            write(tex, DIAGRAM.format(name=name))
            print("figcritic: wrote {}".format(tex), file=sys.stderr)
        sty = os.path.join(folder, "figstyle.sty")
        if not os.path.exists(sty):
            shutil.copyfile(os.path.join(REPORT_ASSETS, "figstyle.sty"), sty)
            print("figcritic: wrote {} (the baseline; voice.py figures writes the profile's)".format(sty),
                  file=sys.stderr)
        inputs = "- figures/{0}.tex\n- figures/figstyle.sty".format(name)
        build = "cd figures && latexmk -pdf -interaction=nonstopmode {0}.tex && latexmk -c {0}.tex (<TeX Live year>)".format(name)
    signed = ""
    if kind == "hand-made":
        build = "none"
        signed = "**Source:** <the editable file, or the link to it>\n**Signed off:** never\n"
    write(path, PLAN.format(name=name, kind=kind, build=build, signed=signed, inputs=inputs))
    print("figcritic: wrote {}".format(path), file=sys.stderr)
    return 0


def pin(path):
    if not path.endswith(".plan.md") or not os.path.isfile(path):
        raise Refusal("Give an existing figures/<name>.plan.md.")
    root = root_of(stem_of(path))
    text = read(path)
    missing = []

    def pinned(match):
        entry = INPUT.match(match.group(0).strip())
        if not entry:
            return match.group(0)
        source = os.path.join(root, entry.group(1))
        if not os.path.isfile(source):
            missing.append(entry.group(1))
            return match.group(0)
        return "- {} sha256:{}".format(entry.group(1), sha256(source))

    head, tail = text.split("**Inputs:**", 1) if "**Inputs:**" in text else (text, "")
    block = re.match(r"[ \t]*\n((?:- .*\n?)*)", tail)
    if not block:
        raise Refusal("{} has no Inputs list.".format(path))
    lines = re.sub(r"^- .*$", pinned, block.group(1), flags=re.MULTILINE)
    write(path, head + "**Inputs:**\n" + lines + tail[block.end():])
    if missing:
        raise Refusal("These inputs do not exist, from {}: {}.".format(root, ", ".join(missing)))
    print("figcritic: pinned the inputs of {}".format(path), file=sys.stderr)
    return 0


def plan_problems(stem):
    """Why the plan of a non-plot figure does not hold, as it is now."""
    path = stem + ".plan.md"
    name = os.path.basename(path)
    if not os.path.isfile(path):
        return ["{}: a figure that is not a plot (figures/<name>.py and .csv) needs figures/{} "
                "(figcritic.py plan).".format(os.path.basename(stem), name)]
    text = read(path)
    found = fields(text)
    problems = []
    kind = found.get("Kind")
    if kind not in KINDS:
        problems.append("{}: Kind must be one of: {}.".format(name, ", ".join(KINDS)))
    if not DATE.match(found.get("Approved", "")):
        problems.append("{}: the plan is not approved (Approved: <date>, set when the user approves it).".format(name))
    build = found.get("Build", "")
    if not build or re.search(r"<[A-Za-z][^>]*>", build):
        problems.append("{}: Build must give the exact command and the tool's version.".format(name))
    inputs = plan_inputs(text)
    if kind == "hand-made":
        if not found.get("Source") or found["Source"].startswith("<"):
            problems.append("{}: a hand-made figure needs Source, its editable file or link.".format(name))
        if not DATE.match(found.get("Signed off", "")):
            problems.append("{}: a hand-made figure needs Signed off: <date>, set by the user.".format(name))
    elif not inputs:
        problems.append("{}: Inputs lists no file.".format(name))
    root = root_of(stem)
    for source, pinned in inputs:
        if source.startswith("<"):
            problems.append("{}: Inputs still holds the placeholder.".format(name))
        elif not pinned:
            problems.append("{}: the input {} has no sha256 (figcritic.py pin).".format(name, source))
        elif not os.path.isfile(os.path.join(root, source)):
            problems.append("{}: the input {} does not exist.".format(name, source))
        elif sha256(os.path.join(root, source)) != pinned:
            problems.append("{}: the input {} changed since it was pinned: rebuild the figure, pin again "
                            "and run a new critic round.".format(name, source))
    return problems


def rounds(text):
    """Each round of a critique as (number, its fields, its findings)."""
    found = list(ROUND.finditer(text))
    result = []
    for index, match in enumerate(found):
        end = found[index + 1].start() if index + 1 < len(found) else len(text)
        body = COMMENT.sub("", text[match.end():end])
        matches = [FINDING.match(line.strip()) for line in body.splitlines()]
        findings = [match.groups() for match in matches if match]
        result.append((int(match.group(1)), fields(body), findings))
    return result


def critique_problems(output, path=None):
    """Why the critique of a figure (figures/<name>.critique.md), or the one at path, does not pass it."""
    stem = stem_of(output)
    path = path or stem + ".critique.md"
    name = os.path.basename(path)
    if not os.path.isfile(path):
        return ["{}: there is no critique, {} (figcritic.py round).".format(os.path.basename(output), path)]
    found = rounds(read(path))
    if not found:
        return ["{}: it has no round.".format(name)]
    number, last, findings = found[-1]
    problems = []
    if last.get("Sha256") != sha256(output):
        problems.append("{}: round {} is not of {} as it is now: run a new round.".format(
            name, number, os.path.basename(output)))
    critic = last.get("Critic", "")
    if not critic or critic == "not yet":
        problems.append("{}: no critic has judged round {} (Critic: not yet).".format(name, number))
    if kind_of(stem) == "structure" and last.get("Round trip") != "pass":
        problems.append("{}: round {}: the molecule read back from the drawing is not its input.".format(name, number))
    odd = [identifier for identifier, axis, _, _ in findings if axis not in AXES + ["measured"]]
    if odd:
        problems.append("{}: the axis of {} must be one of: {}.".format(name, ", ".join(odd), ", ".join(AXES)))
    left = [identifier for identifier, _, _, status in findings if status == "open"]
    if left:
        problems.append("{}: round {} has open findings: {}. Fix them and run a new round, or ask the user "
                        "whether to keep each, with their reason.".format(name, number, ", ".join(left)))
    bare = [identifier for identifier, _, _, status in findings if status.startswith("kept") and not status[5:].strip()]
    if bare:
        problems.append("{}: kept findings need the user's reason: {}.".format(name, ", ".join(bare)))
    problems += recurs_problems(name, found)
    return problems


def kept(found):
    """The kept findings of a critique's rounds, keyed by (round, id), with their text and reason."""
    return {(number, identifier): (axis, text, status[5:].strip())
            for number, _fields, findings in found
            for identifier, axis, text, status in findings if status.startswith("kept") and status[5:].strip()}


def recurs_problems(name, found):
    """Why the recurs marks of the last round do not name a finding kept in an earlier round, with what is new."""
    number, _fields, findings = found[-1]
    earlier = kept(found[:-1])
    problems = []
    for identifier, _axis, text, _status in findings:
        for mark in RECURS.findall(text):
            parts = RECURS_MARK.match(mark)
            if not parts:
                problems.append("{}: round {} {}: a recurs mark reads '(recurs round <r> <id>: <what is new>)'."
                                .format(name, number, identifier))
            elif not parts.group(3):
                problems.append("{}: round {} {}: the recurs mark must say what is new since round {} {} was kept."
                                .format(name, number, identifier, parts.group(1), parts.group(2)))
            elif (int(parts.group(1)), parts.group(2)) not in earlier:
                problems.append("{}: round {} {}: round {} {} is not a finding the user kept (figcritic.py ledger)."
                                .format(name, number, identifier, parts.group(1), parts.group(2)))
    return problems


def ledger(path):
    """The kept findings of a critique as Markdown, for the next critic."""
    if not os.path.isfile(path):
        raise Refusal("there is no critique {}.".format(path))
    found = kept(rounds(read(path)))
    lines = ["# Kept findings: {}".format(os.path.basename(path)), ""]
    if not found:
        return "\n".join(lines + ["Nothing kept yet.", ""])
    lines += ["The user kept these as they are, for the reasons given. Do not raise one again unless you",
              "have new evidence; then mark your finding `(recurs round <r> <id>: <what is new>)`.", ""]
    for (number, identifier), (axis, text, reason) in sorted(found.items()):
        lines.append("- round {} {} [{}] {} -- kept: {}".format(number, identifier, axis, text, reason))
    return "\n".join(lines + [""])


def problems(outputs):
    """Why these figures are not ready for a final PDF. Each output is a path to figures/<name>.<ext>."""
    found = []
    for output in outputs:
        if not os.path.isfile(output):
            found.append("{} does not exist.".format(output))
            continue
        stem = stem_of(output)
        if not is_plot(stem):
            found += plan_problems(stem)
        found += critique_problems(output)
    return found


def voice_module():
    if not os.path.isfile(os.path.join(VOICE, "voice.py")):
        raise Refusal("voice.py of the voice skill was not found at {}.".format(os.path.normpath(VOICE)))
    sys.dont_write_bytecode = True
    sys.path.insert(0, os.path.abspath(VOICE))
    try:
        return __import__("voice")
    finally:
        sys.path.pop(0)


def uv_json(script, arguments):
    """Run a uv script, offline first, and parse its JSON, as (result, error)."""
    if shutil.which("uv") is None:
        return None, "uv is not installed"
    error = "it did not run"
    for offline in (["--offline"], []):
        command = ["uv", "run", "--quiet", "--no-config", "--no-project"] + offline + ["--script", script] + arguments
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


def measure(output, picture, width_mm=None, layout=False, pages=False):
    arguments = [os.path.abspath(output), "--png", picture]
    if width_mm:
        arguments += ["--width-mm", str(width_mm)]
    if layout:
        arguments.append("--layout")
    if pages:
        arguments.append("--pages")
    return uv_json(os.path.join(VOICE, "measure_figure.py"), arguments)


def roundtrip(stem, output):
    """Read the molecule back from a structure drawing and compare it with the plan's input."""
    drawn = [path for path in (output, stem + ".svg", stem + ".png") if path.endswith((".svg", ".png"))
             and os.path.isfile(path)]
    inputs = [os.path.join(root_of(stem), source) for source, _ in plan_inputs(read(stem + ".plan.md"))
              if source.endswith((".smi", ".mol", ".sdf"))]
    if not drawn:
        return None, "no SVG or PNG drawing with RDKit's metadata beside the figure"
    if not inputs:
        return None, "the plan lists no .smi, .mol or .sdf input"
    return uv_json(ROUNDTRIP, [drawn[0], inputs[0]])


def is_grey(colour):
    return colour[1:3] == colour[3:5] == colour[5:7]


def measured_findings(measured, limits, kind):
    findings = []
    widths = [value for venue in limits["venues"].values()
              for key, value in venue.items() if key in ("width_mm", "double_width_mm")]
    widest = max(widths) if widths else BASELINE_WIDTH_MM
    width = measured.get("width_mm")
    if width is None:
        findings.append("the printed width is unknown: give --width-mm for a raster figure")
    elif width > widest + 0.5:
        findings.append("{:g} mm wide, wider than the widest venue width, {:g} mm".format(width, widest))
    if measured.get("text_pt") and min(measured["text_pt"]) < limits["font_min_pt"] - 0.05:
        findings.append("text of {:g} pt, below {:g} pt".format(min(measured["text_pt"]), limits["font_min_pt"]))
    if measured.get("line_pt") and min(measured["line_pt"]) < limits["line_min_pt"] - 0.005:
        findings.append("lines of {:g} pt, below {:g} pt".format(min(measured["line_pt"]), limits["line_min_pt"]))
    loose = sorted(set(font["name"] for font in measured.get("fonts", []) if not font["embedded"]))
    if loose:
        findings.append("fonts not embedded: {}".format(", ".join(loose)))
    if measured.get("kind") == "raster" and measured.get("dpi") and measured["dpi"] < limits["raster_min_dpi"]:
        findings.append("{} dpi at its printed size, below {:g}".format(measured["dpi"], limits["raster_min_dpi"]))
    if kind in ("plot", "diagram") and limits["palette"]:
        palette = set(colour.upper() for colour in limits["palette"])
        off = [entry["colour"] for entry in measured.get("colours", [])
               if entry["colour"].upper() not in palette and not is_grey(entry["colour"].upper())]
        if off:
            findings.append("colours outside the palette: {}".format(", ".join(
                "{} (nearest {})".format(colour, voice_module().nearest_colour(colour.upper(), palette))
                for colour in off)))
    return findings


def unmeasured(measured, limits, kind):
    """What a figure round could not check, each with why: no input to measure, or nothing to hold it to."""
    found = []
    if measured.get("kind") == "raster":
        found.append("text sizes and line weights: a raster image carries none to measure")
        if not measured.get("dpi"):
            found.append("resolution: no dpi was measured")
    else:
        if not measured.get("text_pt"):
            found.append("text sizes: no text was found")
        if not measured.get("line_pt"):
            found.append("line weights: no lines were found")
    if kind not in ("plot", "diagram"):
        found.append("colours: a {} is not held to the palette".format(kind))
    elif not limits.get("palette"):
        found.append("colours: the profile defines no palette")
    elif not measured.get("colours"):
        found.append("colours: none were found")
    return found


def quoted(lines, most=3):
    shown = ["'{}'".format(line["text"]) for line in lines[:most]]
    return "; ".join(shown) + ("; and {} more".format(len(lines) - most) if len(lines) > most else "")


def overlap(first, second):
    """The share of the smaller of two boxes (x0, y0, x1, y1) that lies under the other."""
    width = min(first[2], second[2]) - max(first[0], second[0])
    height = min(first[3], second[3]) - max(first[1], second[1])
    if width <= 0 or height <= 0:
        return 0.0
    smaller = min((first[2] - first[0]) * (first[3] - first[1]), (second[2] - second[0]) * (second[3] - second[1]))
    return width * height / smaller if smaller > 0 else 0.0


def poster_findings(measured, limits):
    """The failed measurements of a whole poster (measure_figure.py --layout) against poster limits (voice.poster_limits)."""
    findings = []
    layout = measured.get("layout") or {}
    lines, images = layout.get("lines", []), layout.get("images", [])
    if measured.get("pages", 1) != 1:
        findings.append("{} pages: a poster is one page".format(measured["pages"]))
    page, scale, fitted = limits.get("page"), 1.0, False
    width, height = measured.get("width_mm"), measured.get("height_mm")
    if page and width and height:
        shape = page["width_mm"] / page["height_mm"]
        if abs(width / height - shape) > 0.01 * shape:
            findings.append("the page is {:g} x {:g} mm, not the shape of the profile's {:g} x {:g} mm page".format(
                width, height, page["width_mm"], page["height_mm"]))
        else:
            # A poster built smaller and printed scaled up is fine: measure it at print size.
            scale, fitted = page["width_mm"] / width, True
    kinds = limits["type"]
    floor = min(kinds["caption_pt"], kinds.get("footer_pt", kinds["caption_pt"]))
    small = sorted((line for line in lines if line["size"] * scale < floor - 0.05), key=lambda line: line["size"])
    if small:
        findings.append("text of {:g} pt at print size, below {:g} pt: {}".format(
            round(small[0]["size"] * scale, 1), floor, quoted(small)))
    if lines:
        largest = max(line["size"] for line in lines) * scale
        if largest < kinds["title_pt"] - 0.05:
            findings.append("the largest text is {:g} pt at print size, below the title's {:g} pt".format(
                round(largest, 1), kinds["title_pt"]))
        counts = {}
        for line in lines:
            counts[line["size"]] = counts.get(line["size"], 0) + 1
        body = sorted(counts, key=lambda size: (-counts[size], size))[0] * scale
        if body < kinds["body_pt"] - 0.05:
            findings.append("most text lines are {:g} pt at print size, below the body's {:g} pt".format(
                round(body, 1), kinds["body_pt"]))
    if fitted:
        boxes = [dict(line, bbox_mm=[value * scale for value in line["bbox_mm"]]) for line in lines]
        pictures = [dict(image, text="image of {} x {} px".format(*image["pixels"]),
                         bbox_mm=[value * scale for value in image["bbox_mm"]]) for image in images]
        margin = page["margin_mm"] - POSTER_TOLERANCE_MM
        outside = [item for item in boxes + pictures
                   if item["bbox_mm"][0] < margin or item["bbox_mm"][1] < margin
                   or item["bbox_mm"][2] > page["width_mm"] - margin or item["bbox_mm"][3] > page["height_mm"] - margin]
        if outside:
            findings.append("{} text lines or images inside the printer's {:g} mm margin: {}".format(
                len(outside), page["margin_mm"], quoted(outside)))
        column, grid = limits.get("column_mm"), limits.get("grid")
        if column and grid:
            gutters = []
            for index in range(1, int(grid["columns"])):
                start = grid["side_mm"] + index * column + (index - 1) * grid["gutter_mm"]
                gutters.append((start + POSTER_TOLERANCE_MM, start + grid["gutter_mm"] - POSTER_TOLERANCE_MM))
            # Only lines that fit in one column: a wider one (the title, the footer, a block over two
            # columns) spans the grid, and where its centred edges fall says nothing.
            narrow = [line for line in boxes if line["bbox_mm"][2] - line["bbox_mm"][0] <= column + POSTER_TOLERANCE_MM]
            astray = [line for line in narrow if any(low < edge < high for low, high in gutters
                                                     for edge in (line["bbox_mm"][0], line["bbox_mm"][2]))]
            if astray:
                findings.append("{} text lines start or end in a gutter of the {}-column grid: {}".format(
                    len(astray), int(grid["columns"]), quoted(astray)))
    crowded = []
    for index, line in enumerate(lines):
        for other in lines[index + 1:]:
            if overlap(line["bbox_mm"], other["bbox_mm"]) > POSTER_OVERLAP:
                crowded.append({"text": "{}' over '{}".format(line["text"], other["text"])})
    if crowded:
        findings.append("{} pairs of text lines overlap: {}".format(len(crowded), quoted(crowded)))
    coarse = []
    for image in images:
        printed = (image["bbox_mm"][2] - image["bbox_mm"][0]) * scale / 25.4
        if printed > 0 and image["pixels"][0] / printed < limits["raster_min_dpi"]:
            coarse.append(dict(image, text="{} x {} px at {:.0f} ppi".format(
                image["pixels"][0], image["pixels"][1], image["pixels"][0] / printed)))
    if coarse:
        findings.append("{} placed images below {:g} ppi at print size: {}".format(
            len(coarse), limits["raster_min_dpi"], quoted(coarse)))
    loose = sorted(set(font["name"] for font in measured.get("fonts", []) if not font["embedded"]))
    if loose:
        findings.append("fonts not embedded: {}".format(", ".join(loose)))
    return findings


def slides_findings(measured, limits):
    """The failed measurements of a whole deck (measure_figure.py --layout --pages) against voice.slides_limits."""
    findings = []
    pages = measured.get("each_page") or []
    kinds = limits["type"]
    width, height = SLIDES_PAGE_MM
    shapes, small, untitled, outside, crowded, coarse, full, loose = [], [], [], [], [], [], [], set()
    faint, counts, stray = [], {}, {}
    voice = voice_module() if any("text" in entry for page in pages for entry in page.get("colours", [])) else None
    roles = limits.get("colour") or {"page": SLIDES_PAGE, "bannertext": SLIDES_PAGE}
    paper = roles["page"].upper()
    allowed = set(colour.upper() for colour in list(roles.values()) + limits.get("palette", []))
    for number, page in enumerate(pages, 1):
        lines = (page.get("layout") or {}).get("lines", [])
        images = (page.get("layout") or {}).get("images", [])
        if abs(page.get("width_mm", 0) - width) > 0.5 or abs(page.get("height_mm", 0) - height) > 0.5:
            shapes.append("page {} is {:g} x {:g} mm".format(number, page.get("width_mm", 0), page.get("height_mm", 0)))
        for line in lines:
            counts[line["size"]] = counts.get(line["size"], 0) + 1
            if line["size"] < kinds["caption_pt"] - 0.05:
                small.append(dict(line, text="page {}: {}".format(number, line["text"])))
            box = line["bbox_mm"]
            if (box[0] < SLIDES_MARGIN_MM["left"] - POSTER_TOLERANCE_MM or box[1] < SLIDES_MARGIN_MM["top"] - POSTER_TOLERANCE_MM
                    or box[2] > width - SLIDES_MARGIN_MM["right"] + POSTER_TOLERANCE_MM
                    or box[3] > height - SLIDES_MARGIN_MM["bottom"] + POSTER_TOLERANCE_MM):
                outside.append(dict(line, text="page {}: {}".format(number, line["text"])))
        # Every text colour of the page: a line records only its largest span's colour.
        for entry in page.get("colours", []):
            colour = entry["colour"].upper()
            if "text" not in entry:
                continue
            if "palette" in limits and colour not in allowed and not is_grey(colour):
                stray.setdefault(colour, []).append(number)
            ratio = voice.contrast(colour, paper)
            if ratio < SLIDES_FILL or colour == roles["bannertext"].upper():
                continue
            if ratio < voice.MIN_CONTRAST:
                carrier = [line["text"] for line in lines if (line.get("colour") or "").upper() == colour]
                faint.append({"text": "page {}: {}, {:.1f}:1{}".format(
                    number, colour, ratio, " ({})".format(carrier[0]) if carrier else "")})
        for index, line in enumerate(lines):
            for other in lines[index + 1:]:
                if overlap(line["bbox_mm"], other["bbox_mm"]) > POSTER_OVERLAP:
                    crowded.append({"text": "page {}: {}' over '{}".format(number, line["text"], other["text"])})
        for image in images:
            printed = (image["bbox_mm"][2] - image["bbox_mm"][0]) / 25.4
            if printed > 0 and image["pixels"][0] / printed < limits["raster_min_dpi"]:
                coarse.append({"text": "page {}: {} x {} px at {:.0f} ppi".format(
                    number, image["pixels"][0], image["pixels"][1], image["pixels"][0] / printed)})
        loose.update(font["name"] for font in page.get("fonts", []) if not font["embedded"])
        if not lines:
            continue
        largest = max(line["size"] for line in lines)
        title = [line for line in lines if line["size"] == largest][0]
        if largest < kinds["title_pt"] - 0.05:
            untitled.append({"text": "page {}: {:g} pt".format(number, largest)})
        if SLIDES_EXEMPT.match(title["text"]):
            continue
        body = [line for line in lines if kinds["body_pt"] - 0.05 <= line["size"] < kinds["title_pt"] - 0.05]
        bullets = sum(1 for line in body if BULLET.match(line["text"]))
        # A bullet glyph set apart by a space is measured as a word; it is not one.
        words = sum(line.get("words", len(line["text"].split())) - (1 if BULLET.match(line["text"]) and
                    line["text"][1:2].isspace() else 0) for line in body)
        if bullets > SLIDES_BULLETS or words > SLIDES_WORDS:
            full.append({"text": "page {} ({}): {} bullets, {} words".format(number, title["text"], bullets, words)})
    if not pages:
        findings.append("no page was measured")
    if shapes:
        findings.append("{} pages are not the {:g} x {:g} mm of the slides template: {}".format(
            len(shapes), width, height, "; ".join(shapes[:3]) + ("; and {} more".format(len(shapes) - 3)
                                                                if len(shapes) > 3 else "")))
    if small:
        small.sort(key=lambda line: line["size"])
        findings.append("text of {:g} pt, below {:g} pt: {}".format(small[0]["size"], kinds["caption_pt"], quoted(small)))
    if untitled:
        findings.append("{} pages whose largest text is below the title's {:g} pt: {}".format(
            len(untitled), kinds["title_pt"], quoted(untitled)))
    if counts:
        body = sorted(counts, key=lambda size: (-counts[size], size))[0]
        if body < kinds["body_pt"] - 0.05:
            findings.append("most text lines of the deck are {:g} pt, below the body's {:g} pt".format(
                body, kinds["body_pt"]))
    if outside:
        findings.append("{} text lines past the slides' margins: {}".format(len(outside), quoted(outside)))
    if crowded:
        findings.append("{} pairs of text lines overlap: {}".format(len(crowded), quoted(crowded)))
    if faint:
        findings.append("{} text colours below {:g}:1 contrast on the {}: {}".format(
            len(faint), voice.MIN_CONTRAST, "white page" if paper == SLIDES_PAGE else "page " + paper, quoted(faint)))
    if stray:
        findings.append("{} text colours are none of the profile's colour roles or palette colours: {}".format(
            len(stray), "; ".join("{} on page{} {} (nearest {})".format(
                colour, "s" if len(numbers) > 1 else "", ", ".join(str(n) for n in sorted(set(numbers))),
                voice.nearest_colour(colour, allowed)) for colour, numbers in sorted(stray.items()))))
    if coarse:
        findings.append("{} placed images below {:g} ppi: {}".format(len(coarse), limits["raster_min_dpi"],
                                                                     quoted(coarse)))
    if full:
        findings.append("{} frames hold more than {} bullets or {} words of body text: {}".format(
            len(full), SLIDES_BULLETS, SLIDES_WORDS, quoted(full)))
    if loose:
        findings.append("fonts not embedded: {}".format(", ".join(sorted(loose))))
    return findings


def profile_limits(voice, profile, poster=False, slides=False):
    """The limits of a figure profile (refused when voice.py check fails), or the baseline's."""
    if not profile:
        return voice.poster_limits() if poster else voice.slides_limits() if slides else dict(voice.BASELINE)
    text = read(profile)
    if poster and voice.target_of(text) != "poster":
        raise Refusal("{} is not a poster profile (its first line is not '# Figures: poster').".format(profile))
    if slides and voice.target_of(text) != "slides":
        raise Refusal("{} is not a slides profile (its first line is not '# Figures: slides').".format(profile))
    wrong = voice.problems(text)
    if wrong:
        raise Refusal("The profile {} does not pass voice.py check: {}".format(profile, " ".join(wrong)))
    return voice.poster_limits(text) if poster else voice.slides_limits(text) if slides else voice.limits(text)


def next_round(path, title, more):
    """The critique's text so far and the number of its next round; refused past the third without --more words."""
    text = read(path) if os.path.isfile(path) else CRITIQUE.format(name=title)
    done = rounds(text)
    number = done[-1][0] + 1 if done else 1
    if number > MAX_ROUNDS and not more:
        raise Refusal("{} already has {} rounds. Ask the user, for each open finding, whether to keep it "
                      "(with their reason) or to run another round; pass --more only when they ask for one."
                      .format(path, number - 1))
    return text, number


def round_lines(number, output, profile, found, more=None):
    return ["", "## Round {}".format(number), "",
            "**Date:** {}".format(datetime.date.today().isoformat())] + (
            ["**More:** {}".format(more)] if more else []) + [
            "**Sha256:** {}".format(sha256(output)),
            "**Profile:** {}".format(os.path.abspath(profile) if profile else "baseline"),
            "**Measured:** {}".format("pass" if not found else "{} failed".format(len(found)))]


def not_checked_line(found):
    return ["**Not checked:** {}".format("; ".join(found))] if found else []


def finish_round(path, text, number, lines, found, measured, picture):
    lines += ["**Critic:** not yet", ""]
    lines += ["- M{} [measured] {} -- open".format(index, finding) for index, finding in enumerate(found, 1)]
    write(path, text.rstrip("\n") + "\n" + "\n".join(lines) + "\n")
    print("figcritic: round {} in {}, {} open findings from the measurements".format(number, path, len(found)),
          file=sys.stderr)
    if measured:
        print("figcritic: the picture for the critic: {}".format(picture), file=sys.stderr)
        print(json.dumps(measured, indent=1))
    return 0


def words_of(more):
    """The user's words for a round past the third, squeezed; a bare True is refused."""
    if more is None or more is False:
        return None
    if not isinstance(more, str) or not more.strip():
        raise Refusal("--more takes the words in which the user asked for another round.")
    return " ".join(more.split())


def poster_round(output, critique, profile=None, more=None):
    """Measure a whole poster and add a round to its critique."""
    more = words_of(more)
    if not os.path.isfile(output):
        raise Refusal("{} does not exist.".format(output))
    limits = profile_limits(voice_module(), profile, poster=True)
    text, number = next_round(critique, os.path.splitext(os.path.basename(critique))[0].replace(".critique", ""), more)
    picture = os.path.join(tempfile.mkdtemp(prefix="figcritic-"), "poster.png")
    measured, error = measure(output, picture, layout=True)
    found = ["measurement failed: {}".format(error)] if error else poster_findings(measured, limits)
    lines = round_lines(number, output, profile, found, more) + not_checked_line(
        [] if error else ["colours: not measured against the profile's [colour] roles; judge them on the picture"])
    return finish_round(critique, text, number, lines, found, None if error else measured, picture)


def slides_round(output, critique, profile=None, more=None):
    """Measure every page of a whole deck and add a round to its critique."""
    more = words_of(more)
    if not os.path.isfile(output):
        raise Refusal("{} does not exist.".format(output))
    limits = profile_limits(voice_module(), profile, slides=True)
    text, number = next_round(critique, os.path.splitext(os.path.basename(critique))[0].replace(".critique", ""), more)
    picture = os.path.join(tempfile.mkdtemp(prefix="figcritic-"), "page.png")
    measured, error = measure(output, picture, layout=True, pages=True)
    found = ["measurement failed: {}".format(error)] if error else slides_findings(measured, limits)
    pictures = os.path.join(os.path.dirname(picture), "page-<n>.png, one per page")
    lines = round_lines(number, output, profile, found, more) + not_checked_line(
        [] if error else ["colours: text under {:.2f}:1 on the page (light on a light page, near-black on a "
                          "dark one) is taken to sit on a fill and is not measured, nor is the banner's text; "
                          .format(SLIDES_FILL) +
                          "judge them on the pictures" + ("" if profile else "; with no profile, no colour is "
                                                          "checked against roles or a palette")])
    return finish_round(critique, text, number, lines, found, None if error else measured, pictures)


def critique_round(output, profile=None, width_mm=None, more=None):
    more = words_of(more)
    if not os.path.isfile(output):
        raise Refusal("{} does not exist.".format(output))
    stem = stem_of(output)
    if os.path.basename(os.path.dirname(os.path.abspath(output))) != "figures":
        raise Refusal("A figure lives in a figures/ folder.")
    kind = kind_of(stem)
    if kind is None:
        raise Refusal("{} is neither a plot (.py and .csv beside it) nor planned (.plan.md): run "
                      "figcritic.py plan first.".format(output))
    limits = profile_limits(voice_module(), profile)
    path = stem + ".critique.md"
    text, number = next_round(path, os.path.basename(stem), more)
    picture = os.path.join(tempfile.mkdtemp(prefix="figcritic-"), os.path.basename(stem) + ".png")
    measured, error = measure(output, picture, width_mm)
    found = ["measurement failed: {}".format(error)] if error else measured_findings(measured, limits, kind)
    lines = round_lines(number, output, profile, found, more) + not_checked_line(
        [] if error else unmeasured(measured, limits, kind))
    if kind == "structure":
        checked, problem = roundtrip(stem, output)
        if problem or checked is None:
            lines.append("**Round trip:** failed")
            found.append("round trip failed: {}".format(problem))
        elif checked.get("same"):
            lines.append("**Round trip:** pass")
        else:
            lines.append("**Round trip:** failed")
            found.append("the drawing reads back as {}, the input is {}".format(checked["drawn"], checked["input"]))
    return finish_round(path, text, number, lines, found, None if error else measured, picture)


def check(outputs):
    found = problems(outputs)
    for problem in found:
        print("  - " + problem, file=sys.stderr)
    if not found:
        print("figcritic: every figure passes.", file=sys.stderr)
    return 1 if found else 0


def main():
    parser = argparse.ArgumentParser(description="Plans, critic rounds and the gate for figures.")
    commands = parser.add_subparsers(dest="command")
    command = commands.add_parser("plan", help="write figures/<name>.plan.md")
    command.add_argument("stem", help="figures/<name>")
    command.add_argument("--kind", required=True, choices=KINDS)
    command = commands.add_parser("pin", help="fill in the sha256 of the plan's inputs")
    command.add_argument("plan")
    command = commands.add_parser("round", help="measure the figure and add a critic round")
    command.add_argument("output")
    group = command.add_mutually_exclusive_group(required=True)
    group.add_argument("--profile", help="the figure profile applied to this text")
    group.add_argument("--baseline", action="store_true", help="no profile: measure against the baseline")
    command.add_argument("--width-mm", type=float, help="for a raster figure: its printed width")
    command.add_argument("--more", metavar="WORDS", help="a round past the third: the user's words asking for it")
    command = commands.add_parser("check", help="list why figures are not ready")
    command.add_argument("outputs", nargs="+")
    command = commands.add_parser("poster", help="measure a whole poster and add a critic round")
    command.add_argument("output", help="the poster's PDF")
    command.add_argument("--critique", required=True, help="the poster's critique file")
    group = command.add_mutually_exclusive_group(required=True)
    group.add_argument("--profile", help="the poster profile (figures-poster.md)")
    group.add_argument("--baseline", action="store_true", help="no profile: measure against the type floors")
    command.add_argument("--more", metavar="WORDS", help="a round past the third: the user's words asking for it")
    command = commands.add_parser("slides", help="measure every page of a whole deck and add a critic round")
    command.add_argument("output", help="the deck's PDF")
    command.add_argument("--critique", required=True, help="the deck's critique file")
    group = command.add_mutually_exclusive_group(required=True)
    group.add_argument("--profile", help="the slides profile (figures-slides.md)")
    group.add_argument("--baseline", action="store_true", help="no profile: measure against the type floors")
    command.add_argument("--more", metavar="WORDS", help="a round past the third: the user's words asking for it")
    command = commands.add_parser("ledger", help="print the findings the user kept, for the next critic")
    command.add_argument("critique", help="a figure's, a poster's or a deck's critique file")
    options = parser.parse_args()
    try:
        if options.command == "plan":
            return plan(options.stem, options.kind)
        if options.command == "pin":
            return pin(options.plan)
        if options.command == "round":
            return critique_round(options.output, options.profile, options.width_mm, options.more)
        if options.command == "check":
            return check(options.outputs)
        if options.command == "poster":
            return poster_round(options.output, options.critique, options.profile, options.more)
        if options.command == "slides":
            return slides_round(options.output, options.critique, options.profile, options.more)
        if options.command == "ledger":
            print(ledger(options.critique), end="")
            return 0
        parser.print_help()
        return 2
    except Refusal as refusal:
        print("figcritic: {}".format(refusal), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
