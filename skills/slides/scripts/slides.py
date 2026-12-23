#!/usr/bin/env python3
"""Start, check, build, time and critique a talk made from closed experiments.

A talk is slides/<slug>/ in the project folder, a shared folder: write it
there and commit it with shared.py.

    python3 <skill folder>/scripts/slides.py start <slug> --experiments <a>,<b> [--language en|pt]
    python3 <skill folder>/scripts/slides.py check    (inside slides/<slug>/)
    python3 <skill folder>/scripts/slides.py sync     (script.md into the \\note{} of each frame)
    python3 <skill folder>/scripts/slides.py titles   (the frame titles, for a storyboard critic)
    python3 <skill folder>/scripts/slides.py timing   (the ## Timing section of STATE.md)
    python3 <skill folder>/scripts/slides.py build    (the draft build/talk.pdf)
    python3 <skill folder>/scripts/slides.py round (--profile FILE | --baseline) [--more WORDS]
    python3 <skill folder>/scripts/slides.py final    (talk.pdf)

start refuses an experiment that is not closed or has no report/report.tex. It
writes talk.tex from the template of the language (given, else the
project's), a 16:9 Beamer deck for pdflatex; script.md with one section per
main frame; STATE.md with the steps in their fixed order; CHECKLIST.md; and
the folders figures/ and reviews/.

The frames before \\appendix are the main frames: one with \\titlepage is the
title frame, one with nothing but its \\frametitle (and its note) a divider,
any other a content frame. The frames after \\appendix are backup frames, each
titled "Backup: <the title of the main frame it answers>".

check lists the problems: STATE.md (its experiments, its Duration in minutes,
the steps unchanged and ticked in order), figures without their script and
data (or their plan), TikZ drawn inline, citations that no literature note
holds, the number check (every decimal number and every percentage of the
title and the body of talk.tex, the notes included, after lengths and the
like are removed, must appear in the report.tex of one of the talk's
experiments; integers are not checked), backup frames that name no main
frame, script.md against the main frames (one section per frame, in order,
headed by the frame's title, its text in the frame's \\note{}), and the
timing: the frames must fit the Duration, and the ## Timing section, once
written, must be the one timing writes now.

sync writes each section of script.md, escaped for LaTeX, into the \\note{} of
its main frame; script.md is the source, the notes are never edited by hand.

titles prints the main frames' titles, in order, for a fresh critic who sees
nothing else and writes the three take-home points they give in
talk.titles.md. It writes that file afresh, pinned to the titles' sha256,
when it is missing or was for other titles.

timing writes the ## Timing section of STATE.md: the seconds of each main
frame (a content frame the pace of the slides voice when Voice is yes and the
voice gives one, as "N seconds per slide" or "N slides per minute", else 60;
a title frame 15, a divider 8, a backup frame 0), the total against the
Duration, and the frame due at each quarter of the slot. It prints the
script's length as an estimate only.

build writes references.bib from the notes and makes build/talk.pdf with
latexmk and pdflatex. It stops only on a citation without a note; it prints
the other problems as warnings, with what latexlog.py of the harness finds in
the log.

round measures every page of build/talk.pdf and adds a critic round to
talk.critique.md (figcritic.py slides of the harness), against the slides
profile or the baseline type floors.

final writes talk.pdf only when check passes, every step is ticked, no
placeholder is left, CHECKLIST.md is all ticked, reviews/ holds a complete
review of kind slides that covers talk.tex as it is now, talk.claims.md gives
every sentence that cites a note a verdict and none is unsupported
(claimcheck.py), every included figure is unscaled and passes its critique,
talk.titles.md is of the titles as they are now, judged by a critic, with
three take-home points and the verdict pass, the ## Timing section is
written, the last rehearsal in ## Rehearsals fits the slot, the LaTeX log
lists no undefined reference or citation, pending rerun, bibliography error or
missing font or character, and the last round of talk.critique.md is of
build/talk.pdf as built, judged by a critic, with no open finding. It then
prints the seconds a content frame took in the last rehearsal, for the user
to decide whether the slides voice's pace should change.
"""

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "..", "assets")
SOURCES = ["talk.tex"]
PLACEHOLDERS = ["TITLE", "AUTHORS", "INSTITUTE", "DATE", "QUESTION", "METHODS", "RESULTS", "MESSAGE",
                "PERGUNTA", "MÉTODOS", "RESULTADOS", "MENSAGEM", "SCRIPT"]
CRITIQUE = "talk.critique.md"
STORYBOARD = "talk.titles.md"
SCRIPT = "script.md"
PDF = os.path.join("build", "talk.pdf")
LARGE_MB = 50
# The seconds of each kind of main frame in the timing; a content frame's
# comes from the slides voice when it gives a pace. Backup frames are shown
# only to answer a question, after the talk.
SECONDS = {"title": 15, "divider": 8, "content": 60, "backup": 0}
# An estimate of how long the script takes to say, shown and never checked.
WORDS_PER_MINUTE = 130
# Lengths hold numbers that are not results: 12pt, 2.5 cm, 0.9\linewidth.
LENGTH = re.compile(r"\d*[.,]?\d+\s*(?:(?:pt|mm|cm|in|ex|em|bp|pc|dd|sp)\b|\\[A-Za-z]*(?:width|height|sep|size|skip)\b)")
TITLE = re.compile(r"\\title(?:\[[^\]]*\])?\s*\{")
FRAME = re.compile(r"\\begin\{frame\}")
FRAME_OPTIONS = re.compile(r"\s*(?:<[^>]*>)?\s*(?:\[[^\]]*\])?\s*")
FRAMETITLE = re.compile(r"\\frametitle(?:<[^>]*>)?(?:\[[^\]]*\])?\s*\{")
NOTE = re.compile(r"\\note(?:<[^>]*>)?(?:\[[^\]]*\])?\s*\{")
BACKUP = re.compile(r"^Backup:\s*(\S.*)$")
HEADING = re.compile(r"^## +(\d+)\. *(.*?)\s*$", flags=re.MULTILINE)
COMMENT = re.compile(r"<!--.*?-->", flags=re.DOTALL)
SECTION = re.compile(r"^## (.+?)\s*$", flags=re.MULTILINE)
DURATION = re.compile(r"\d+(?:\.\d+)?$")
REHEARSAL = re.compile(r"^- (\d{4}-\d{2}-\d{2}) (\d+):([0-5]\d): +\S", flags=re.MULTILINE)
PACE_SECONDS = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:s|secs?|seconds?|segundos?)\s+(?:per|a|each|por|cada)\s+"
                          r"(?:slide|frame|lâmina|transparência)", flags=re.IGNORECASE)
PACE_SLIDES = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:slides?|frames?|lâminas?|transparências?)\s+(?:per|a|each|por)\s+"
                         r"minut", flags=re.IGNORECASE)
FIELD = re.compile(r"^\*\*([A-Za-z0-9 ]+):\*\* *(.*?)\s*$", flags=re.MULTILINE)
# Plain text to LaTeX, for the notes: the ten special characters and the
# three that T1 sets oddly.
ESCAPES = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_", "{": r"\{",
           "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}", "<": r"\textless{}",
           ">": r"\textgreater{}", "|": r"\textbar{}"}
SCRIPT_HEAD = """# Script

<!-- The spoken text of the talk: one section per main frame of talk.tex, in
their order, headed `## <n>. <the frame's title as talk.tex gives it>` (the
title frame's is the talk's title), then what the speaker says on that frame,
as plain text, not LaTeX; a blank line starts a paragraph. slides.py sync
writes each section into its frame's \\note{}: edit the script here, never the
notes. -->
"""


def sibling(skill, name):
    """A script of another skill beside this one (paper.py, voice.py)."""
    folder = os.path.join(HERE, "..", "..", skill, "scripts")
    if not os.path.isfile(os.path.join(folder, name + ".py")):
        print("slides: the {} skill was not found beside this skill ({}).".format(skill, os.path.abspath(folder)),
              file=sys.stderr)
        sys.exit(2)
    sys.path.insert(0, os.path.abspath(folder))
    try:
        return __import__(name)
    finally:
        sys.path.pop(0)


paper = sibling("paper", "paper")
Refusal = paper.Refusal
read, write, uncommented = paper.read, paper.write, paper.uncommented


def masked(text):
    """The text with each LaTeX comment blanked out, so that offsets stay those of the text."""
    return re.sub(r"(?<!\\)%.*", lambda match: " " * len(match.group(0)), text)


def closing(text, start):
    """The index just after the brace that closes the one at text[start]."""
    depth, index = 0, start
    while index < len(text):
        character = text[index]
        if character == "\\":
            index += 2
            continue
        if character == "{":
            depth += 1
        elif character == "}":
            depth -= 1
            if depth == 0:
                return index + 1
        index += 1
    raise Refusal("talk.tex: a brace opened at character {} is never closed.".format(start))


def squeezed(text):
    return " ".join(text.split())


def plain(latex):
    """A title as a reader sees it: escapes undone, commands and braces dropped."""
    kept = {}
    for name, character in (("textbackslash", "\\"), ("textasciitilde", "~"), ("textasciicircum", "^"),
                            ("textless", "<"), ("textgreater", ">"), ("textbar", "|")):
        kept["\x00{}\x00".format(len(kept))] = character
        latex = latex.replace("\\" + name + "{}", "\x00{}\x00".format(len(kept) - 1))
    for character in "&%$#_{}":
        kept["\x00{}\x00".format(len(kept))] = character
        latex = latex.replace("\\" + character, "\x00{}\x00".format(len(kept) - 1))
    latex = re.sub(r"\\\\", " ", latex)
    latex = re.sub(r"\\[A-Za-z]+\*?(?:\[[^\]]*\])?", "", latex)
    latex = latex.replace("{", "").replace("}", "").replace("~", " ")
    for mark, character in kept.items():
        latex = latex.replace(mark, character)
    return squeezed(latex)


def talk_title(text):
    """The inside of the talk's \\title{}, as written, or None."""
    hidden = masked(text)
    match = TITLE.search(hidden)
    return text[match.end():closing(hidden, match.end() - 1) - 1] if match else None


def frames(text):
    """Each frame of a talk: its kind, title (as written), notes (spans of their insides) and end."""
    hidden = masked(text)
    appendix = hidden.find("\\appendix")
    found = []
    for match in FRAME.finditer(hidden):
        end = hidden.find("\\end{frame}", match.end())
        if end < 0:
            raise Refusal("talk.tex: a frame is never closed with \\end{frame}.")
        options = FRAME_OPTIONS.match(hidden, match.end())  # every part is optional: it always matches
        position = options.end() if options else match.end()
        title, spans = None, []
        if hidden.startswith("{", position):
            after = closing(hidden, position)
            title, spans = text[position + 1:after - 1], [(match.start(), after)]
            position = after
        heading = FRAMETITLE.search(hidden, position, end)
        if heading:
            after = closing(hidden, heading.end() - 1)
            title = text[heading.end():after - 1]
            spans.append((heading.start(), after))
        notes = []
        for note in NOTE.finditer(hidden, position, end):
            after = closing(hidden, note.end() - 1)
            notes.append((note.end(), after - 1))
            spans.append((note.start(), after))
        rest = hidden[position:end]
        for start, stop in sorted(spans, reverse=True):
            if start >= position:
                rest = rest[:start - position] + rest[stop - position:]
        if 0 <= appendix < match.start():
            kind = "backup"
        elif "\\titlepage" in hidden[position:end]:
            kind = "title"
            title = talk_title(text) or title
        elif not rest.strip():
            kind = "divider"
        else:
            kind = "content"
        found.append({"kind": kind, "title": squeezed(title or ""), "notes": notes, "end": end})
    return found


def main_frames(text):
    return [frame for frame in frames(text) if frame["kind"] != "backup"]


def escaped(spoken):
    """Plain spoken text as the inside of a \\note{}: paragraphs kept, whitespace squeezed, LaTeX escaped."""
    paragraphs = [squeezed(part) for part in re.split(r"\n\s*\n", spoken.strip()) if part.strip()]
    return "\n\n".join("".join(ESCAPES.get(character, character) for character in part) for part in paragraphs)


def as_noted(inside):
    """The inside of a \\note{} with its whitespace squeezed per paragraph, to compare with escaped()."""
    return "\n\n".join(squeezed(part) for part in re.split(r"\n\s*\n", inside.strip()) if part.strip())


def script_sections(text):
    """Each section of script.md as (number, title, spoken text)."""
    text = COMMENT.sub("", text)
    found = list(HEADING.finditer(text))
    sections = []
    for index, match in enumerate(found):
        stop = found[index + 1].start() if index + 1 < len(found) else len(text)
        sections.append((int(match.group(1)), match.group(2), text[match.end():stop].strip()))
    return sections


def skeleton(talk):
    """A script.md for a talk: one section per main frame, each with the SCRIPT placeholder."""
    parts = [SCRIPT_HEAD]
    for number, frame in enumerate(main_frames(talk), 1):
        parts.append("## {}. {}\n\nSCRIPT\n".format(number, plain(frame["title"])))
    return "\n".join(parts)


def script_problems(talk, script):
    """Where script.md and the main frames of talk.tex disagree."""
    shown = main_frames(talk)
    sections = script_sections(script)
    if len(sections) != len(shown):
        return ["script.md has {} sections and talk.tex {} main frames: one section per main frame, in order."
                .format(len(sections), len(shown))]
    problems = []
    for index, ((number, title, spoken), frame) in enumerate(zip(sections, shown), 1):
        if number != index:
            problems.append("script.md: section {} is numbered {}; number the sections 1, 2, 3, ... in order."
                            .format(index, number))
        if plain(title) != plain(frame["title"]):
            problems.append("script.md: section {} is headed '{}', but main frame {} is '{}'. Keep the sections "
                            "in the order of the frames.".format(index, title, index, plain(frame["title"])))
        if not spoken:
            problems.append("script.md: section {} has no spoken text.".format(index))
    return problems


def synced(talk, script):
    """talk.tex with each main frame's \\note{} set to its section of script.md."""
    problems = script_problems(talk, script)
    if problems:
        raise Refusal("not synced. Fix script.md first:\n  - " + "\n  - ".join(problems))
    sections = script_sections(script)
    shown = main_frames(talk)
    for index, frame in enumerate(shown, 1):
        if len(frame["notes"]) > 1:
            raise Refusal("talk.tex: main frame {} ('{}') has {} \\note{{}}: keep one, sync writes it."
                          .format(index, plain(frame["title"]), len(frame["notes"])))
    for (_, _, spoken), frame in reversed(list(zip(sections, shown))):
        inside = escaped(spoken)
        if frame["notes"]:
            start, stop = frame["notes"][0]
            talk = talk[:start] + inside + talk[stop:]
            continue
        end = frame["end"]
        line = talk.rfind("\n", 0, end) + 1
        if talk[line:end].strip():
            talk = talk[:end] + "\n  \\note{" + inside + "}\n" + talk[end:]
        else:
            talk = talk[:line] + "  \\note{" + inside + "}\n" + talk[line:]
    return talk


def note_problems(talk, script):
    problems = []
    if script_problems(talk, script):
        return problems
    for index, ((_, _, spoken), frame) in enumerate(zip(script_sections(script), main_frames(talk)), 1):
        notes = frame["notes"]
        if len(notes) != 1 or as_noted(talk[notes[0][0]:notes[0][1]]) != escaped(spoken):
            problems.append("talk.tex: the \\note{{}} of main frame {} ('{}') is not section {} of script.md: run "
                            "slides.py sync.".format(index, plain(frame["title"]), index))
    return problems


def backup_problems(talk):
    every = frames(talk)
    titles = set(plain(frame["title"]) for frame in every if frame["kind"] != "backup")
    problems = []
    for frame in every:
        if frame["kind"] != "backup":
            continue
        named = BACKUP.match(plain(frame["title"]))
        if not named:
            problems.append("talk.tex: the backup frame '{}' is not titled 'Backup: <the main frame's title>'."
                            .format(plain(frame["title"])))
        elif named.group(1) not in titles:
            problems.append("talk.tex: the backup frame '{}' names no main frame; its title must end with the "
                            "title of the main frame it answers.".format(plain(frame["title"])))
    return problems


def start(slug, experiments, language=None):
    if not paper.SLUG.match(slug):
        raise Refusal("The slug may hold lowercase letters, digits and single hyphens only.")
    project = paper.project_folder()
    names = [name.strip() for name in experiments.split(",") if name.strip()]
    if not names:
        raise Refusal("Name at least one experiment with --experiments.")
    problems = paper.experiment_problems(project, names)
    if problems:
        raise Refusal(" ".join(problems))
    folder = os.path.join(project, "slides", slug)
    if os.path.exists(folder):
        raise Refusal("slides/{} exists already.".format(slug))
    language = language or paper.project_language(project)
    talk = read(os.path.join(ASSETS, "talk-pt.tex" if language == "pt" else "talk.tex"))
    script = skeleton(talk)
    for name in ("figures", "reviews"):
        os.makedirs(os.path.join(folder, name), exist_ok=True)
    write(os.path.join(folder, "talk.tex"), synced(talk, script))
    write(os.path.join(folder, SCRIPT), script)
    write(os.path.join(folder, "CHECKLIST.md"), read(os.path.join(ASSETS, "CHECKLIST.md")))
    state = read(os.path.join(ASSETS, "STATE.md")).replace("EXPERIMENTS", ", ".join(names), 1)
    write(os.path.join(folder, "STATE.md"), state.replace("LANGUAGE", language, 1))
    return folder


def locate():
    folder = os.path.realpath(os.getcwd())
    if os.path.basename(os.path.dirname(folder)) != "slides" or not os.path.isfile("STATE.md"):
        raise Refusal("Call this from inside a talk folder, slides/<slug>/.")
    return os.path.dirname(os.path.dirname(folder))


def checked_text(talk):
    """The title and the body of the talk, notes included, without comments and lengths."""
    text = uncommented(talk)
    body = re.search(r"\\begin\{document\}(.*?)(?:\\end\{document\}|$)", text, flags=re.DOTALL)
    parts = [uncommented(talk_title(talk) or ""), body.group(1) if body else ""]
    return LENGTH.sub(" ", "\n".join(parts))


def number_problems(talk, project, names, language):
    known = set()
    for name in names:
        path = os.path.join(project, "experiments", name, "report", "report.tex")
        if os.path.isfile(path):
            report = read(path)
            known.update(paper.numbers_in(report, paper.language_of(report)))
    unmatched = []
    for number in paper.numbers_in(checked_text(talk), language):
        if number not in known and number not in unmatched:
            unmatched.append(number)
    if unmatched:
        return ["talk.tex: these numbers are in no report of the talk's experiments: {}. Quote each as its "
                "report gives it, or add it to the report first.".format(", ".join(unmatched))]
    return []


def section_of(state, name):
    """The (start, end) of the text under a ## heading of STATE.md, or None."""
    found = list(SECTION.finditer(state))
    for index, match in enumerate(found):
        if match.group(1) == name:
            return match.end(), found[index + 1].start() if index + 1 < len(found) else len(state)
    return None


def section_text(state, name):
    span = section_of(state, name)
    return COMMENT.sub("", state[span[0]:span[1]]).strip() if span else ""


def slot_minutes(state):
    value = paper.state_fields(state).get("Duration", "")
    return float(value) if DURATION.match(value) and float(value) > 0 else None


def clock(seconds):
    seconds = int(round(seconds))
    return "{}:{:02d}".format(seconds // 60, seconds % 60)


def pace_of(text):
    """The seconds of a content frame that a slides voice's Pace and structure section gives, or None."""
    voice = sibling("voice", "voice")
    pace = dict(voice.sections(text)).get("Pace and structure", "")
    seconds = PACE_SECONDS.search(pace)
    if seconds:
        return float(seconds.group(1).replace(",", "."))
    slides = PACE_SLIDES.search(pace)
    if slides and float(slides.group(1).replace(",", ".")) > 0:
        return 60.0 / float(slides.group(1).replace(",", "."))
    return None


def pace(state):
    """(seconds of a content frame, where that comes from, a warning or None)."""
    fields = paper.state_fields(state)
    if fields.get("Voice") != "yes":
        return float(SECONDS["content"]), "baseline", None
    language = fields.get("Language", "en")
    found = sibling("voice", "voice").find("slides-" + language, os.getcwd())
    if not found:
        return float(SECONDS["content"]), "baseline", "Voice is yes, but there is no slides-{} profile.".format(language)
    seconds = pace_of(read(found[0]))
    if seconds is None:
        return (float(SECONDS["content"]), "baseline", "the slides voice gives no pace ('N seconds per slide' or "
                "'N slides per minute' in its Pace and structure section).")
    return seconds, "slides voice", None


def timing_lines(talk, state):
    """The ## Timing section for this talk and its STATE.md, as lines, its total and the slot, in seconds."""
    minutes = slot_minutes(state)
    if minutes is None:
        raise Refusal("STATE.md: the Duration line must give the slot in minutes (step 1).")
    content, source, _ = pace(state)
    lines = ["**Pace:** {:g} s a content frame ({}); a title frame {} s, a divider {} s, a backup frame {} s".format(
        content, source, SECONDS["title"], SECONDS["divider"], SECONDS["backup"]), "",
        "| Frame | Kind | Seconds | Ends at |", "|---|---|---|---|"]
    ends, total = [], 0.0
    for number, frame in enumerate(main_frames(talk), 1):
        seconds = content if frame["kind"] == "content" else float(SECONDS[frame["kind"]])
        total += seconds
        ends.append((number, total))
        lines.append("| {}. {} | {} | {:g} | {} |".format(number, plain(frame["title"]).replace("|", "/"),
                                                          frame["kind"], seconds, clock(total)))
    slot = minutes * 60
    marks = []
    for quarter in (25, 50, 75, 100):
        moment = slot * quarter / 100
        due = [number for number, end in ends if end > moment]
        marks.append("{}% ({}): {}".format(quarter, clock(moment), "frame {}".format(due[0]) if due else
                                            "after the last frame"))
    lines += ["", "**Total:** {} of the {} slot".format(clock(total), clock(slot)), "",
              "**Checkpoints:** " + "; ".join(marks)]
    return lines, total, slot


def timing_problems(talk, state):
    if slot_minutes(state) is None or not main_frames(talk):
        return []
    lines, total, slot = timing_lines(talk, state)
    problems = []
    if total > slot:
        problems.append("talk.tex: the main frames take {} at the pace of the timing, over the {} slot; cut "
                        "frames or move them to the backup.".format(clock(total), clock(slot)))
    written = section_text(state, "Timing")
    if written and written != "\n".join(lines):
        problems.append("STATE.md: the ## Timing section is not that of the frames as they are now: run "
                        "slides.py timing.")
    return problems


def timing():
    locate()
    state, talk = read("STATE.md"), read("talk.tex")
    lines, total, slot = timing_lines(talk, state)
    warning = pace(state)[2]
    if warning:
        print("slides: warning: {} The baseline pace is used.".format(warning), file=sys.stderr)
    span = section_of(state, "Timing")
    if span is None:
        raise Refusal("STATE.md has no ## Timing section; it is the template's.")
    kept = COMMENT.findall(state[span[0]:span[1]])
    block = "\n\n" + ("\n".join(kept) + "\n\n" if kept else "") + "\n".join(lines) + "\n\n"
    write("STATE.md", state[:span[0]] + block + state[span[1]:])
    print("slides: wrote ## Timing in STATE.md: {} of the {} slot.".format(
        clock(total), clock(slot)), file=sys.stderr)
    if os.path.isfile(SCRIPT):
        words = sum(len(spoken.split()) for _, _, spoken in script_sections(read(SCRIPT)))
        print("slides: script.md holds {} words, about {} at {} words a minute; an estimate only, a rehearsal "
              "tells.".format(words, clock(words * 60.0 / WORDS_PER_MINUTE), WORDS_PER_MINUTE), file=sys.stderr)
    return 0


def titles_text(talk):
    return "\n".join("{}. {}".format(number, plain(frame["title"]))
                     for number, frame in enumerate(main_frames(talk), 1)) + "\n"


def storyboard(listed):
    return """# Storyboard

**Titles sha256:** {sha}
**Critic:** not yet
**Verdict:** not yet

<!-- A fresh critic gets only the titles below, nothing else of the talk, and
writes the three points a listener takes home from them under Take-home
points, and anything that blurs them under Findings; Critic says who judged
them. The user then compares the points with the story of step 1: Verdict
reads `pass` when they are the talk's points, else `fail`, and the titles
change. slides.py titles writes this file afresh when the titles change. -->

## Titles

{titles}
## Take-home points

1.
2.
3.

## Findings
""".format(sha=hashlib.sha256(listed.encode("utf-8")).hexdigest(), titles=listed)


def titles():
    locate()
    listed = titles_text(read("talk.tex"))
    print(listed, end="")
    sha = hashlib.sha256(listed.encode("utf-8")).hexdigest()
    fields = dict(FIELD.findall(read(STORYBOARD))) if os.path.isfile(STORYBOARD) else {}
    if fields.get("Titles sha256") != sha:
        if fields:
            print("slides: {} was for other titles; it is written afresh.".format(STORYBOARD), file=sys.stderr)
        write(STORYBOARD, storyboard(listed))
        print("slides: wrote {}: give a fresh critic only the titles above.".format(STORYBOARD), file=sys.stderr)
    return 0


def storyboard_problems(talk):
    if not os.path.isfile(STORYBOARD):
        return ["There is no {}: run slides.py titles and give the titles to a fresh critic.".format(STORYBOARD)]
    text = read(STORYBOARD)
    fields = dict(FIELD.findall(text))
    sha = hashlib.sha256(titles_text(talk).encode("utf-8")).hexdigest()
    if fields.get("Titles sha256") != sha:
        return ["{} is for other titles than talk.tex has now: run slides.py titles and a fresh critic again."
                .format(STORYBOARD)]
    problems = []
    if fields.get("Critic", "not yet") in ("", "not yet"):
        problems.append("{}: no critic has judged the titles.".format(STORYBOARD))
    points = re.findall(r"^\d+\. +\S.*$", COMMENT.sub("", text.split("## Take-home points", 1)[-1].split(
        "## Findings", 1)[0]), flags=re.MULTILINE)
    if len(points) != 3:
        problems.append("{}: the critic must write three take-home points.".format(STORYBOARD))
    if fields.get("Verdict") != "pass":
        problems.append("{}: the Verdict is not pass.".format(STORYBOARD))
    return problems


def check():
    project = locate()
    state = read("STATE.md")
    problems, names = paper.state_problems(state, project, os.path.join(ASSETS, "STATE.md"))
    duration = paper.state_fields(state).get("Duration", "")
    steps = paper.steps_of(state)
    if duration == "not chosen":
        if steps and steps[0][0] != " ":
            problems.append("STATE.md: step 1 is ticked, but the Duration is not chosen.")
    elif slot_minutes(state) is None:
        problems.append("STATE.md: the Duration line must give the slot in minutes, or read not chosen.")
    problems += paper.figure_problems(SOURCES)
    problems += paper.bibliography(project, SOURCES)[1]
    if not os.path.isfile("talk.tex"):
        return problems + ["talk.tex is missing."]
    talk = read("talk.tex")
    language = paper.state_fields(state).get("Language", "en")
    problems += number_problems(talk, project, names, language)
    if not main_frames(talk):
        return problems + ["talk.tex has no main frame."]
    problems += backup_problems(talk)
    if os.path.isfile(SCRIPT):
        script = read(SCRIPT)
        problems += script_problems(talk, script) + note_problems(talk, script)
    else:
        problems.append("script.md is missing.")
    problems += timing_problems(talk, state)
    return problems


def rehearsal_problems(state):
    times = [int(minutes) * 60 + int(seconds) for _, minutes, seconds in REHEARSAL.findall(section_text(state,
                                                                                                        "Rehearsals"))]
    if not times:
        return ["STATE.md: ## Rehearsals holds no timed rehearsal (`- YYYY-MM-DD m:ss: the user's words`)."]
    slot = slot_minutes(state)
    if slot is not None and times[-1] > slot * 60:
        return ["STATE.md: the last rehearsal took {}, over the {} slot.".format(clock(times[-1]), clock(slot * 60))]
    return []


def final_problems():
    problems = []
    state = read("STATE.md")
    if any(step[0] == " " for step in paper.steps_of(state)):
        problems.append("STATE.md: not every step is ticked.")
    talk = read("talk.tex") if os.path.isfile("talk.tex") else ""
    text = uncommented(talk)
    left = [word for word in PLACEHOLDERS if re.search(r"(?<!\w)" + word + r"(?!\w)", text)]
    if left:
        problems.append("talk.tex still holds: {}.".format(", ".join(left)))
    items = paper.CHECK_ITEM.findall(read("CHECKLIST.md")) if os.path.isfile("CHECKLIST.md") else []
    if not items:
        problems.append("CHECKLIST.md is missing or has no '- [ ]' items.")
    elif " " in items:
        problems.append("CHECKLIST.md: {} of {} items are not ticked.".format(items.count(" "), len(items)))
    if not paper.harness_module("reviews").covering(".", "slides", SOURCES):
        problems.append("There is no complete review of kind slides in reviews/ that covers talk.tex as it is now. "
                        "Review with the review skill and seal it: reviews.py seal reviews/<review>.md talk.tex.")
    problems += paper.harness_module("claimcheck").problems("talk.tex")
    paths, scaled = paper.included(SOURCES)
    problems += scaled + paper.harness_module("figcritic").problems(paths)
    problems += storyboard_problems(talk)
    if not section_text(state, "Timing"):
        problems.append("STATE.md: the ## Timing section is empty: run slides.py timing.")
    problems += rehearsal_problems(state)
    return problems


def latex(latexlog):
    """(errors, log problems) of the latexmk run; errors stop every build, log problems only the final one."""
    command = ["latexmk", "-pdf", "-interaction=nonstopmode", "-halt-on-error", "-outdir=build", "talk.tex"]
    environment = dict(os.environ, max_print_line="10000")  # unwrapped log lines, for latexlog
    result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=environment)
    log = os.path.join("build", "talk.log")
    if result.returncode != 0:
        return ["LaTeX stopped on talk.tex:"] + ["  " + line for line in latexlog.errors(log)], []
    for line in latexlog.warnings(log):
        print("slides: warning: talk.tex: {}".format(line), file=sys.stderr)
    return [], ["talk.tex (LaTeX log): {}".format(line) for line in latexlog.problems(log)]


def rehearsed_pace(state, talk):
    """What the last rehearsal says a content frame takes, as a line for the user, or None."""
    times = [int(minutes) * 60 + int(seconds) for _, minutes, seconds in REHEARSAL.findall(section_text(state,
                                                                                                        "Rehearsals"))]
    shown = main_frames(talk)
    content = [frame for frame in shown if frame["kind"] == "content"]
    if not times or not content:
        return None
    fixed = sum(SECONDS[frame["kind"]] for frame in shown if frame["kind"] != "content")
    measured = max(0.0, times[-1] - fixed) / len(content)
    used, source, _ = pace(state)
    return ("the last rehearsal took {}: about {:.0f} s a content frame; the timing used {:g} s ({}). Ask the "
            "user whether the slides voice's Pace and structure should say {:.0f} seconds per slide (voice "
            "skill); never change it without them.".format(clock(times[-1]), measured, used, source, measured))


def build(final=False):
    project = locate()
    references, missing = paper.bibliography(project, SOURCES)
    problems = check() + (final_problems() if final else [])
    # A draft stops only where LaTeX would: on citations without an entry. The rest is told.
    stopping = problems if final else missing
    if stopping:
        raise Refusal("not built. Fix these first:\n  - " + "\n  - ".join(stopping))
    for problem in problems:
        print("slides: warning: " + problem, file=sys.stderr)
    if references:
        write("references.bib", references)
    elif os.path.exists("references.bib"):
        os.remove("references.bib")
    if shutil.which("latexmk") is None:
        raise Refusal("latexmk is not installed.")
    errors, logged = latex(paper.harness_module("latexlog"))
    if errors:
        raise Refusal("\n".join(errors))
    if os.path.getsize(PDF) > LARGE_MB * 1024 * 1024:
        print("slides: warning: build/talk.pdf is over {} MB: too large to send by email; check the venue's "
              "upload limit.".format(LARGE_MB), file=sys.stderr)
    if final:
        logged += paper.harness_module("figcritic").critique_problems(PDF, CRITIQUE)
        if logged:
            raise Refusal("not final. Fix these first:\n  - " + "\n  - ".join(logged))
        shutil.copyfile(PDF, "talk.pdf")
        print("slides: wrote talk.pdf", file=sys.stderr)
        line = rehearsed_pace(read("STATE.md"), read("talk.tex"))
        if line:
            print("slides: " + line, file=sys.stderr)
        return 0
    for line in logged:
        print("slides: warning (final refuses it): " + line, file=sys.stderr)
    print("slides: wrote build/talk.pdf (draft).", file=sys.stderr)
    return 0


def critic_round(profile=None, more=None):
    locate()
    if not os.path.isfile(PDF):
        raise Refusal("There is no build/talk.pdf: run slides.py build first.")
    figcritic = paper.harness_module("figcritic")
    try:
        return figcritic.slides_round(PDF, CRITIQUE, profile, more)
    except figcritic.Refusal as refusal:
        raise Refusal(str(refusal))


def sync():
    locate()
    if not os.path.isfile(SCRIPT):
        raise Refusal("script.md is missing.")
    talk = read("talk.tex")
    new = synced(talk, read(SCRIPT))
    if new != talk:
        write("talk.tex", new)
        print("slides: wrote the notes of talk.tex from script.md.", file=sys.stderr)
    else:
        print("slides: the notes of talk.tex are those of script.md already.", file=sys.stderr)
    return 0


def main():
    parser = argparse.ArgumentParser(description="Start, check, build, time and critique a talk made from closed "
                                                 "experiments.")
    commands = parser.add_subparsers(dest="command")
    starting = commands.add_parser("start", help="start slides/<slug>/ in the project folder")
    starting.add_argument("slug")
    starting.add_argument("--experiments", required=True, help="the closed experiments, comma-separated")
    starting.add_argument("--language", choices=paper.LANGUAGES)
    for name in ("check", "sync", "titles", "timing", "build", "final"):
        commands.add_parser(name)
    rounding = commands.add_parser("round", help="measure build/talk.pdf and add a critic round")
    group = rounding.add_mutually_exclusive_group(required=True)
    group.add_argument("--profile", help="the slides profile (figures-slides.md)")
    group.add_argument("--baseline", action="store_true", help="no profile: measure against the type floors")
    rounding.add_argument("--more", metavar="WORDS", help="a round past the third: the user's words asking for it")
    options = parser.parse_args()
    if not options.command:
        parser.error("choose a command: start, check, sync, titles, timing, build, round or final")
    try:
        if options.command == "start":
            print(start(options.slug, options.experiments, options.language))
            return 0
        if options.command == "check":
            problems = check()
            for problem in problems:
                print(problem, file=sys.stderr)
            return 1 if problems else 0
        if options.command == "round":
            return critic_round(options.profile, options.more)
        if options.command in ("sync", "titles", "timing"):
            return {"sync": sync, "titles": titles, "timing": timing}[options.command]()
        return build(final=options.command == "final")
    except Refusal as refusal:
        print("slides: {}".format(refusal), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
