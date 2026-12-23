#!/usr/bin/env python3
"""List what a LaTeX log says is wrong with the PDF it made.

    python3 .agents/skills/harness/latexlog.py build/report.log [--min-overfull PT]

It reads the log, and the .blg of BibTeX or Biber beside it when there is one,
and prints one line per problem:

- stop: undefined references and citations, a rerun that is still pending,
  BibTeX and Biber errors, characters missing from a font (XeLaTeX and
  LuaLaTeX drop them and still exit 0), and a font family replaced by
  another one;
- warn: overfull boxes wider or higher than PT points (1 by default), a font
  shape replaced inside the same family, BibTeX and Biber warnings.

Each line gives the file and the input line when the log names them, and the
page being built. The exit status is 1 when a stop line or a LaTeX error is
listed, 0 otherwise, 2 when the log cannot be read. experiment_report.py and paper.py
refuse a final PDF on stop lines and print the warn lines.

Build with max_print_line=10000 in the environment (experiment_report.py and paper.py
do) so that TeX does not wrap the log lines at 79 characters; a wrapped log is
still read, but a file name split across lines is lost.

In a Beamer deck the input line of an overfull box is often the end of the
block, the columns or the frame, the size it gives can be smaller than what
shows on the slide, and content in a TikZ overlay, a \\makebox[0pt] or a frame
with [shrink] gives no warning at all: render the slides and look.

The script only reads. It never changes a source file.
"""

import argparse
import os
import re
import sys

OVERFULL = re.compile(
    r"^Overfull \\([hv])box \(([\d.]+)pt too (?:wide|high)\) "
    r"(?:in (?:paragraph|alignment) at lines (\d+)--(\d+)|detected at line (\d+)|has occurred while \\output is active)"
)
BOX = re.compile(r"^(?:Overfull|Underfull) \\[hv]box")
WARNING = re.compile(r"^(LaTeX|LaTeX Font|Package (\S+)|Class (\S+)) Warning: (.*)$")
UNDEFINED = re.compile(r"^(Reference|Citation) [`'](.+?)' on page (\d+) undefined(?: on input line (\d+))?")
SHAPE = re.compile(r"^Font shape [`'](.+?)' undefined\s+using [`'](.+?)' instead(?: on input line (\d+))?")
RERUN = re.compile(r"\(re\)run|[Rr]erun|may have changed")
MISSING = re.compile(r"^Missing character: There is no (.+?) in font (.+?)!$")
TOKEN = re.compile(r"\((?P<path>[~./\w-][^\s()]*\.\w+)?|\)|\[(?P<page>\d+)(?=[\]\s{<]|$)")
LINE_OF_ERROR = re.compile(r"^l\.(\d+)")
BEAMER = "Document Class: beamer"
BEAMER_NOTE = (
    "Beamer: an overfull box's input line is often the end of its block, columns or frame, its size can be smaller "
    "than what shows, and content in a TikZ overlay, a \\makebox[0pt] or a [shrink] frame gives no warning. Render "
    "the slides (pdftoppm -png -r 80 deck.pdf slide) and look at every one."
)


def item(kind, stop, message, file=None, line=None, page=None):
    return {"kind": kind, "stop": stop, "message": message, "file": file, "line": line, "page": page}


def text_of(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        return handle.read()


def current_file(stack):
    for entry in reversed(stack):
        if entry:
            return entry[2:] if entry.startswith("./") else entry
    return None


def warning_message(lines, index, name):
    """The warning that starts at lines[index], with the continuation lines that LaTeX indents under it."""
    match = WARNING.match(lines[index])
    if not match:
        return lines[index]
    parts = [match.group(4).strip()]
    if match.group(1) == "LaTeX Font":
        name = "Font"
    if not name:
        return parts[0]
    prefix = "(" + name + ")"
    following = index + 1
    while following < len(lines) and lines[following].startswith(prefix):
        parts.append(lines[following][len(prefix):].strip())
        following += 1
    return " ".join(part for part in parts if part)


def from_log(text, min_overfull):
    """The items of a LaTeX log: (items, is_beamer)."""
    lines = text.splitlines()
    items = []
    stack = []
    page = 0
    skipping = False
    glyphs = {}
    for index, line in enumerate(lines):
        if skipping:
            # The lines after an over- or underfull box warning quote the box's content, document text whose
            # parentheses and brackets must not move the file stack or the page count. A blank line ends them.
            skipping = bool(line.strip())
            continue
        where = {"file": current_file(stack), "page": page + 1}
        overfull = OVERFULL.match(line)
        if overfull:
            size = float(overfull.group(2))
            start = overfull.group(3) or overfull.group(5)
            if size > min_overfull:
                box = "\\{}box".format(overfull.group(1))
                kind = "too wide" if overfull.group(1) == "h" else "too high"
                lines_part = ""
                if overfull.group(3) and overfull.group(4) != overfull.group(3):
                    lines_part = " (input lines {}--{})".format(overfull.group(3), overfull.group(4))
                items.append(item("overfull", False, "overfull {} {:.1f} pt {}{}".format(box, size, kind, lines_part),
                                  where["file"], int(start) if start else None, where["page"]))
            skipping = True
            continue
        if BOX.match(line):
            skipping = True
            continue
        warning = WARNING.match(line)
        if warning:
            name = warning.group(2) or warning.group(3)
            message = warning_message(lines, index, name)
            undefined = UNDEFINED.match(message)
            shape = SHAPE.match(message)
            if undefined:
                what = undefined.group(1).lower()
                items.append(item("undefined " + what, True, "undefined {} '{}'".format(what, undefined.group(2)),
                                  where["file"], int(undefined.group(4)) if undefined.group(4) else None,
                                  int(undefined.group(3))))
            elif shape:
                wanted, used = shape.group(1).split("/"), shape.group(2).split("/")
                family = len(wanted) > 1 and len(used) > 1 and wanted[1] != used[1]
                line_number = int(shape.group(3)) if shape.group(3) else None
                if family:
                    items.append(item("missing font", True, "font family '{}' is missing; LaTeX used '{}' instead".format(
                        shape.group(1), shape.group(2)), where["file"], line_number, where["page"]))
                else:
                    items.append(item("font shape", False, "font shape '{}' is missing; LaTeX used '{}' instead".format(
                        shape.group(1), shape.group(2)), where["file"], line_number, where["page"]))
            elif RERUN.search(message) and "There were undefined references" not in message:
                source = "LaTeX" if warning.group(1).startswith("LaTeX") else warning.group(1)
                items.append(item("rerun", True, "{} asks for another run: {}".format(source, message)))
        missing = MISSING.match(line)
        if missing:
            key = (missing.group(1), missing.group(2))
            if key in glyphs:
                glyphs[key]["count"] += 1
            else:
                glyphs[key] = item("missing character", True, "", where["file"], None, where["page"])
                glyphs[key]["count"] = 1
                items.append(glyphs[key])
        for token in TOKEN.finditer(line):
            if token.group(0) == ")":
                if stack:
                    stack.pop()
            elif token.group("page"):
                page = int(token.group("page"))
            else:
                stack.append(token.group("path"))
    for (character, font), entry in glyphs.items():
        times = " ({} times; the page is the first)".format(entry["count"]) if entry["count"] > 1 else ""
        entry["message"] = "the font {} has no {}; it is not in the PDF{}".format(font, character, times)
        del entry["count"]
    return items, BEAMER in text


def from_blg(text):
    """The errors and warnings of a BibTeX or Biber .blg file."""
    items = []
    if re.search(r"> (?:INFO|WARN|ERROR) - ", text):  # Biber's lines look like "[281] Utils.pm:410> ERROR - ..."
        for line in text.splitlines():
            error = re.search(r"> ERROR - (.*)$", line)
            warning = re.search(r"> WARN - (.*)$", line)
            if error:
                items.append(item("biber error", True, "Biber: " + error.group(1)))
            elif warning:
                items.append(item("biber warning", False, "Biber: " + warning.group(1)))
        return items
    for line in text.splitlines():
        located = re.match(r"^(.*)---line (\d+) of file (.+)$", line)
        if located:
            items.append(item("bibtex error", True, "BibTeX: " + located.group(1).strip(),
                              located.group(3).strip(), int(located.group(2))))
        elif line.startswith("Warning--"):
            items.append(item("bibtex warning", False, "BibTeX: " + line[len("Warning--"):].strip()))
    counted = re.search(r"\(There (?:was|were) (\d+) error messages?\)", text)
    if counted and not any(entry["kind"] == "bibtex error" for entry in items):
        items.append(item("bibtex error", True, "BibTeX reported {} error(s); see the .blg file".format(counted.group(1))))
    return items


def errors(log_path):
    """The LaTeX errors of a log: each '!' line with the lines up to its input line or a blank line, once each."""
    try:
        lines = text_of(log_path).splitlines()
    except OSError:
        return []
    found = []
    seen = set()
    for index, line in enumerate(lines):
        if not line.startswith("!"):
            continue
        block = [line]
        for following in lines[index + 1:index + 8]:
            if following.startswith("!") or not following.strip():
                break
            block.append(following)
            if LINE_OF_ERROR.match(following):
                break
        if tuple(block) not in seen:
            seen.add(tuple(block))
            found.extend(block)
    return found


def read(log_path, min_overfull=1.0):
    """(items, notes) of a log and of the .blg beside it. Raises OSError when the log cannot be read."""
    items, beamer = from_log(text_of(log_path), min_overfull)
    blg = os.path.splitext(log_path)[0] + ".blg"
    if os.path.isfile(blg):
        try:
            items += from_blg(text_of(blg))
        except OSError:
            pass
    notes = [BEAMER_NOTE] if beamer else []
    return items, notes


def describe(entry):
    place = []
    if entry["file"]:
        place.append(entry["file"] + (":{}".format(entry["line"]) if entry["line"] else ""))
    elif entry["line"]:
        place.append("input line {}".format(entry["line"]))
    if entry["page"]:
        place.append("page {}".format(entry["page"]))
    return "{} ({})".format(entry["message"], ", ".join(place)) if place else entry["message"]


def problems(log_path):
    """What stops a final PDF, one line each; an unreadable log is a problem too."""
    try:
        items = read(log_path)[0]
    except OSError:
        return ["{} could not be read".format(log_path)]
    return [describe(entry) for entry in items if entry["stop"]]


def warnings(log_path):
    """What a final PDF may keep but the author should see, one line each."""
    try:
        items = read(log_path)[0]
    except OSError:
        return []
    return [describe(entry) for entry in items if not entry["stop"]]


def main(arguments):
    parser = argparse.ArgumentParser(description="List what a LaTeX log says is wrong with the PDF it made.")
    parser.add_argument("log", help="the .log file of the build")
    parser.add_argument("--min-overfull", type=float, default=1.0, metavar="PT",
                        help="list overfull boxes larger than this, in points (default 1)")
    options = parser.parse_args(arguments)
    try:
        items, notes = read(options.log, options.min_overfull)
    except OSError as error:
        print("latexlog: cannot read {}: {}".format(options.log, error.strerror), file=sys.stderr)
        return 2
    failed = errors(options.log)
    for line in failed:
        print("error: " + line)
    for entry in items:
        print("{}: {}".format("stop" if entry["stop"] else "warn", describe(entry)))
    for note in notes:
        print("note: " + note)
    stops = sum(1 for entry in items if entry["stop"])
    print("latexlog: {} stop, {} warn{}".format(stops, len(items) - stops, ", LaTeX errors" if failed else ""),
          file=sys.stderr)
    return 1 if stops or failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
