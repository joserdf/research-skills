#!/usr/bin/env python3
"""Plans, critic rounds and the gate for the figures of a report or a paper.

    python3 figcritic.py plan figures/<name> --kind KIND
    python3 figcritic.py pin figures/<name>.plan.md
    python3 figcritic.py round figures/<name>.<ext> (--profile FILE | --baseline) [--width-mm MM] [--more]
    python3 figcritic.py check figures/<name>.<ext> [...]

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
fourth unless --more says the user asked for it.

check, and problems() for report.py and paper.py, pass a figure only when its
plan is approved with every input as pinned (a hand-made figure also signed
off by the user), and the last round of its critique is of the figure as it is
now, judged by a critic, with no open finding. It compares hashes only and
never rebuilds a figure.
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
REPORT_ASSETS = os.path.join(HERE, "..", "report", "assets")
ROUNDTRIP = os.path.join(HERE, "structure_roundtrip.py")
KINDS = ["diagram", "structure", "render", "image", "screenshot", "composite", "external", "hand-made"]
AXES = ["faithfulness", "conciseness", "readability", "aesthetics"]
MAX_ROUNDS = 3
# The widest figure when no profile names venues: Elsevier's full page, the
# widest of the venues figure-baseline.md lists.
BASELINE_WIDTH_MM = 190.0
FIELD = re.compile(r"^\*\*([A-Za-z0-9 ]+):\*\* *(.*?)\s*$", flags=re.MULTILINE)
COMMENT = re.compile(r"<!--.*?-->", flags=re.DOTALL)
DATE = re.compile(r"\d{4}-\d{2}-\d{2}$")
ROUND = re.compile(r"^## Round (\d+)\s*$", flags=re.MULTILINE)
FINDING = re.compile(r"^- ([MF]\d+) \[([a-z-]+)\] (.+?)\s+(?:—|--)\s+(open|kept:.*|addressed.*)$")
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
Only the last round counts for the gate. -->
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


def critique_problems(output):
    stem = stem_of(output)
    path = stem + ".critique.md"
    name = os.path.basename(path)
    if not os.path.isfile(path):
        return ["{}: there is no critique, figures/{} (figcritic.py round).".format(os.path.basename(output), name)]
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
    return problems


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


def measure(output, picture, width_mm=None):
    arguments = [os.path.abspath(output), "--png", picture]
    if width_mm:
        arguments += ["--width-mm", str(width_mm)]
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
            findings.append("colours outside the palette: {}".format(", ".join(off)))
    return findings


def critique_round(output, profile=None, width_mm=None, more=False):
    if not os.path.isfile(output):
        raise Refusal("{} does not exist.".format(output))
    stem = stem_of(output)
    if os.path.basename(os.path.dirname(os.path.abspath(output))) != "figures":
        raise Refusal("A figure lives in a figures/ folder.")
    kind = kind_of(stem)
    if kind is None:
        raise Refusal("{} is neither a plot (.py and .csv beside it) nor planned (.plan.md): run "
                      "figcritic.py plan first.".format(output))
    voice = voice_module()
    if profile:
        text = read(profile)
        wrong = voice.problems(text)
        if wrong:
            raise Refusal("The profile {} does not pass voice.py check: {}".format(profile, " ".join(wrong)))
        limits = voice.limits(text)
    else:
        limits = dict(voice.BASELINE)
    path = stem + ".critique.md"
    text = read(path) if os.path.isfile(path) else CRITIQUE.format(name=os.path.basename(stem))
    done = rounds(text)
    number = done[-1][0] + 1 if done else 1
    if number > MAX_ROUNDS and not more:
        raise Refusal("{} already has {} rounds. Ask the user, for each open finding, whether to keep it "
                      "(with their reason) or to run another round; pass --more only when they ask for one."
                      .format(path, number - 1))
    picture = os.path.join(tempfile.mkdtemp(prefix="figcritic-"), os.path.basename(stem) + ".png")
    measured, error = measure(output, picture, width_mm)
    found = ["measurement failed: {}".format(error)] if error else measured_findings(measured, limits, kind)
    lines = ["", "## Round {}".format(number), "",
             "**Date:** {}".format(datetime.date.today().isoformat()),
             "**Sha256:** {}".format(sha256(output)),
             "**Profile:** {}".format(os.path.abspath(profile) if profile else "baseline"),
             "**Measured:** {}".format("pass" if not found else "{} failed".format(len(found)))]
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
    lines += ["**Critic:** not yet", ""]
    lines += ["- M{} [measured] {} -- open".format(index, finding) for index, finding in enumerate(found, 1)]
    write(path, text.rstrip("\n") + "\n" + "\n".join(lines) + "\n")
    print("figcritic: round {} in {}, {} open findings from the measurements".format(number, path, len(found)),
          file=sys.stderr)
    if measured and not error:
        print("figcritic: the picture for the critic: {}".format(picture), file=sys.stderr)
        print(json.dumps(measured, indent=1))
    return 0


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
    command.add_argument("--more", action="store_true", help="a round past the third, when the user asks")
    command = commands.add_parser("check", help="list why figures are not ready")
    command.add_argument("outputs", nargs="+")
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
        parser.print_help()
        return 2
    except Refusal as refusal:
        print("figcritic: {}".format(refusal), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
