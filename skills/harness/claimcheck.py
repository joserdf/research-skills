#!/usr/bin/env python3
"""Claim-source check: does each note a text cites support the sentence that cites it?

A sentence that cites a literature note claims that the note, and so the
paper read in full, says what the sentence says. Three kinds of text cite
notes: an experiment's report/report.tex and a paper's paper.tex and
supplement.tex (\\cite{<note name>}), and the Review of a literature search
(literature/searches/<name>.md, [<note name>]). A fourth kind cites sources
instead of notes: the report of an investigation
(literature/research/<name>/report.md, [s001]) cites the snapshots its
researchers saved in sources/<id>.txt (investigate.py), and only the fenced
passages of a snapshot count. What is said below of a note holds for such a
source.

    python3 .agents/skills/harness/claimcheck.py pairs TEXT [TEXT ...]
    python3 .agents/skills/harness/claimcheck.py check TEXT [TEXT ...]

pairs writes the claims file of each text beside it, <text without its
extension>.claims.md: one entry per sentence that cites a note, with the notes
it cites. The script judges what it can by itself: a number of the sentence
(a decimal, a percentage, or a whole number of two digits or more that is not
a year) must appear in one of the cited notes, and a cited note must exist.
A sentence that fails is unsupported at once. The script also says which
cited notes hold [uncertain: <why>] marks, in the note or in the note's row of
the search's evidence matrix. A fresh agent fills the Verdict and the Evidence
of every other entry (the review skill, Claim check):

    supported       the note says what the sentence says
    partial         the note says part of it, or says it with a limit the
                    sentence drops, or only an [uncertain] statement backs it
    unsupported     the note does not say it
    wrong-source    another note says it, not the cited one

Each entry's id is made from the sentence and the text of every note it
cites, so a change to either makes a new entry with no verdict. Run pairs
again after every edit: it keeps the verdicts of entries that did not change.

check lists what stops the text: no claims file, an entry missing or out of
date, a verdict missing, and every unsupported or wrong-source verdict. Fix the
sentence (say only what the note says, cite the note that says it, or drop
the claim), run pairs and have the new entries judged. Partial verdicts and
[uncertain] marks are listed but do not stop the text. A text that cites no
note needs no claims file.

check also lists, as notices that never stop the text, the sentences that
cite nothing and still state a fact (a pilot, in the style of FActScore): a
number by the rule above, or a cue of a finding from elsewhere (shown,
reported, studies, previous work; mostrou, relatado, estudos, trabalhos
anteriores). A sentence that points at the text's own work is not listed: a
\ref, a run id, a figure or table by number, or a cue such as we, our, this
experiment (nós, nosso, este experimento, obtivemos). Tables, figures,
displayed equations and code are not read for it. Texts that cite nothing are
read too. experiment_report.py final, paper.py final, searches.py check
and investigate.py check use this module.
"""

import argparse
import hashlib
import os
import re
import sys

sys.dont_write_bytecode = True  # no __pycache__ in the project's committed harness
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import citations  # noqa: E402
import fence  # noqa: E402

VERDICTS = ["supported", "partial", "unsupported", "wrong-source"]
OPEN = ["unsupported", "wrong-source"]
SCRIPT = "claimcheck.py"
UNCERTAIN = re.compile(r"\[uncertain(?::\s*([^\]]*))?\]", flags=re.IGNORECASE)
MD_CITE = re.compile(r"\[([0-9]{4}(?:-[a-z0-9]+){2,})\]")
SOURCE_CITE = re.compile(r"\[(s[0-9]{3,}(?:\s*,\s*s[0-9]{3,})*)\]")
TEX_CITE = citations.CITE
UNCHECKED = re.compile(r"^## +(?:Sources|Papers to read)\s*\n.*?(?=^## |\Z)", flags=re.MULTILINE | re.DOTALL)
TEX_COMMENT = re.compile(r"(?<!\\)%[^\n]*")
TEX_REFERENCE = re.compile(r"\\(?:label|ref|eqref|autoref|cref|Cref|pageref)\{[^}]*\}")
TEX_POINTER = re.compile(r"\\(?:ref|eqref|autoref|cref|Cref|pageref)\{[^}]*\}")
POINTER = "<ref>"  # what a \ref becomes in the text the uncited check reads: shorter than any \ref{}, so offsets keep
TEX_SET_APART = re.compile(r"\\begin\{(figure|table|tabular|tabularx|longtable|equation|align|gather|multline|"
                           r"verbatim|lstlisting|minted)(\*?)\}.*?\\end\{\1\2\}", flags=re.DOTALL)
TEX_STRUCTURE = re.compile(r"\\(?:begin|end)\{[^}]*\}|\\(?:part|chapter|(?:sub)*section|(?:sub)?paragraph|caption)"
                           r"\*?(?:\[[^\]]*\])?\{[^}]*\}|\\(?:maketitle|tableofcontents|item)\b")
MD_SET_APART = re.compile(r"^[ \t]*```.*?^[ \t]*```[^\n]*|^[ \t]*\|[^\n]*", flags=re.MULTILINE | re.DOTALL)
RUN_ID = re.compile(r"\d{4}-\d{2}-\d{2}T\d{6}Z-[a-z0-9]+")
FINDING = re.compile(
    r"\b(?:shown|showed|demonstrated|reported|reports that|found that|is known|are known|well[- ]known|studies|"
    r"previous(?:ly| work)|prior work|the literature|according to|established|state[- ]of[- ]the[- ]art|"
    r"widely used|mostrou|mostraram|demonstrou|demonstraram|relatou|relataram|relatad[oa]s?|estudos|"
    r"trabalhos anteriores|anteriormente|na literatura|sabe-se|[ée] conhecid[oa]|s[ãa]o conhecid[oa]s|"
    r"bem conhecid[oa]s?|de acordo com|estado da arte|amplamente (?:usad|utilizad)[oa]s?)\b", flags=re.IGNORECASE)
OWN = re.compile(
    r"\b(?:we|our|ours|us|here|n[óo]s|noss[oa]s?|aqui|obtivemos|medimos|usamos|utilizamos|observamos|encontramos|"
    r"mostramos|executamos|rodamos|testamos|comparamos|propomos)\b|"
    r"\b(?:this|these|n?est[ea]s?) (?:experiments?|study|report|paper|work|runs?|waves?|search|investigation|review|"
    r"section|experimentos?|estudos?|relat[óo]rio|artigo|trabalho|execu[çc][ãa]o|execu[çc][õo]es|onda|busca|"
    r"investiga[çc][ãa]o|revis[ãa]o|se[çc][ãa]o)\b|"
    r"\b(?:figures?|figs?\.|tables?|equations?|eqs?\.|sections?|appendix|figuras?|tabelas?|equa[çc][ãa]o|"
    r"se[çc][ãa]o|ap[êe]ndice)\s*~?\s*\d", flags=re.IGNORECASE)
SHORTEST = 4  # words: a shorter piece is a label or a fragment, not a sentence
HTML_COMMENT = re.compile(r"<!--.*?-->", flags=re.DOTALL)
MD_HEADING = re.compile(r"^[ \t]*#{1,6}[ \t][^\n]*", flags=re.MULTILINE)
DOCUMENT = re.compile(r"\\begin\{document\}(.*)\\end\{document\}", flags=re.DOTALL)
REVIEW = re.compile(r"^## +Review\s*\n(.*?)(?=^## |\Z)", flags=re.MULTILINE | re.DOTALL)
MATRIX = re.compile(r"^## +Evidence matrix\s*\n(.*?)(?=^## |\Z)", flags=re.MULTILINE | re.DOTALL)
BLOCK = re.compile(r"(?:[^\n]|\n(?![ \t]*\n))+")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z\\])")
NUMBER = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)*)(\s*\\?%)?(?![\d])")
ENTRY = re.compile(r"^### +([0-9a-f]{12})\s*$", flags=re.MULTILINE)
ITEM = re.compile(r"^- \*\*([A-Za-z]+):\*\* *(.*?)\s*$", flags=re.MULTILINE)


class Refusal(Exception):
    pass


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def counted(number, one, many):
    return "{} {}".format(number, one if number == 1 else many)


def claims_path(text_path):
    return os.path.splitext(text_path)[0] + ".claims.md"


def is_research(text_path):
    """Whether the text is the report of an investigation, literature/research/<name>/report.md."""
    folder = os.path.dirname(os.path.dirname(os.path.abspath(text_path)))
    return (text_path.endswith(".md") and os.path.basename(folder) == "research"
            and os.path.basename(os.path.dirname(folder)) == "literature")


def noun(text_path):
    return "source" if is_research(text_path) else "note"


def blank(match):
    """The matched text with every character but the newlines turned into a space, so offsets keep their lines."""
    return re.sub(r"[^\n]", " ", match.group(0))


def keep_only(text, match):
    """The text with everything outside the match's first group blanked."""
    if not match:
        return re.sub(r"[^\n]", " ", text)
    start, end = match.span(1)
    outside = re.compile(r"[^\n]")
    return outside.sub(" ", text[:start]) + text[start:end] + outside.sub(" ", text[end:])


def pointer(match):
    return POINTER + " " * (len(match.group(0)) - len(POINTER))


def masked(text_path, text, pointers=False):
    """The text to check, of the same length as the file: what is not checked is blanked. Also its citation pattern.
    With pointers, each \\ref becomes <ref> instead of blanks, for the uncited check."""
    if text_path.endswith(".tex"):
        text = TEX_COMMENT.sub(blank, text)
        if pointers:
            text = TEX_POINTER.sub(pointer, text)
        text = TEX_REFERENCE.sub(blank, text)
        if DOCUMENT.search(text):
            text = keep_only(text, DOCUMENT.search(text))
        return text, TEX_CITE
    text = HTML_COMMENT.sub(blank, text)
    if is_research(text_path):
        text, pattern = UNCHECKED.sub(blank, text), SOURCE_CITE
    else:
        if REVIEW.search(text):
            text = keep_only(text, REVIEW.search(text))
        pattern = MD_CITE
    return MD_HEADING.sub(blank, text), pattern


def cited_in(sentence, pattern):
    names = []
    for group in pattern.findall(sentence):
        for name in group.split(","):
            name = name.strip()
            if name and name not in names:
                names.append(name)
    return names


def numbers_in(text, years=False):
    """The numbers of a text that a claim rests on, with a dot for the decimal mark and no thousands mark kept apart."""
    found = []
    for value, percent in NUMBER.findall(text.replace("{,}", ",").replace("{.}", ".")):
        value = value.replace(",", ".")
        whole = value.isdigit()
        if whole and not percent and (len(value) < 2 or (not years and len(value) == 4 and 1900 <= int(value) <= 2099)):
            continue
        if value not in found:
            found.append(value)
    return found


def sentences(text_path, text):
    """(line, sentence, cited note names) of every sentence of the text that cites a note."""
    checked, pattern = masked(text_path, text)
    return [found for found in pieces_of(checked, pattern) if found[2]]


def pieces_of(checked, pattern):
    """(line, sentence, cited names) of every sentence of a masked text, cited or not."""
    found = []
    for block in BLOCK.finditer(checked):
        start = block.start()
        pieces = SENTENCE_END.split(block.group(0))
        offset = 0
        for piece in pieces:
            position = block.group(0).find(piece, offset)
            offset = position + len(piece)
            names = cited_in(piece, pattern)
            if piece.strip():
                line = checked.count("\n", 0, start + position + len(piece) - len(piece.lstrip())) + 1
                found.append((line, " ".join(piece.split()), names))
    return found


def uncited(text_path):
    """(line, sentence) of each sentence that cites nothing and states a fact: a number or a cue of a finding from
    elsewhere, and no cue of the text's own work. Warnings only (a pilot)."""
    checked, pattern = masked(text_path, read(text_path), pointers=True)
    if text_path.endswith(".tex"):
        checked = TEX_STRUCTURE.sub(blank, TEX_SET_APART.sub(blank, checked))
    else:
        checked = MD_SET_APART.sub(blank, checked)
    found = []
    for line, sentence, names in pieces_of(checked, pattern):
        if names or len(sentence.split()) < SHORTEST or POINTER in sentence or RUN_ID.search(sentence):
            continue
        if OWN.search(sentence):
            continue
        if numbers_in(sentence) or FINDING.search(sentence):
            found.append((line, sentence))
    return found


def uncited_notices(text_path):
    name = os.path.basename(text_path)
    return ["{} line {}: uncited: \"{}\"".format(name, line, short(sentence)) for line, sentence in uncited(text_path)]


def short(sentence):
    return sentence if len(sentence) <= 90 else sentence[:87] + "..."


def note_texts(text_path, names):
    """The text of each cited note, or None for a note that is missing. For an investigation, its sources' passages."""
    if is_research(text_path):
        folder = os.path.join(os.path.dirname(os.path.abspath(text_path)), "sources")
        return {name: fence.body(read(os.path.join(folder, name + ".txt")))
                if os.path.isfile(os.path.join(folder, name + ".txt")) else None for name in names}
    folders = citations.notes_folders(citations.checkout_roots(os.path.dirname(os.path.abspath(text_path))))
    found = {}
    for name in names:
        path = next((os.path.join(folder, name + ".md") for folder in folders
                     if os.path.isfile(os.path.join(folder, name + ".md"))), None)
        found[name] = read(path) if path else None
    return found


def matrix_marks(text_path, text):
    """For a search file, the columns of each note's evidence-matrix row that hold an [uncertain] mark."""
    marks = {}
    if text_path.endswith(".tex"):
        return marks
    section = MATRIX.search(HTML_COMMENT.sub("", text))
    rows = [line for line in (section.group(1) if section else "").splitlines() if line.strip().startswith("|")]
    if len(rows) < 3:
        return marks
    header = [cell.strip() for cell in rows[0].strip().strip("|").split("|")]
    for row in rows[2:]:
        cells = [cell.strip() for cell in row.strip().strip("|").split("|")]
        if len(cells) != len(header):
            continue
        note = cells[0].strip("` ")
        columns = [header[index] for index, cell in enumerate(cells) if UNCERTAIN.search(cell)]
        if columns:
            marks[note] = columns
    return marks


def entry_id(sentence, names, notes):
    digest = hashlib.sha256(sentence.encode("utf-8"))
    for name in sorted(names):
        digest.update(b"\0" + name.encode("utf-8") + b"\0" + (notes[name] or "").encode("utf-8"))
    return digest.hexdigest()[:12]


def pairs_of(text_path):
    """The entries the text needs now, in order: dicts with id, line, sentence, cites, numbers, uncertain, mechanical."""
    text = read(text_path)
    found = sentences(text_path, text)
    notes = note_texts(text_path, sorted({name for _, _, names in found for name in names}))
    marks = matrix_marks(text_path, text)
    kind = noun(text_path)
    research = is_research(text_path)
    entries, seen = [], set()
    for line, sentence, names in found:
        identifier = entry_id(sentence, names, notes)
        if identifier in seen:
            continue
        seen.add(identifier)
        missing = [name for name in names if notes[name] is None]
        numbers = numbers_in(TEX_CITE.sub(" ", MD_CITE.sub(" ", SOURCE_CITE.sub(" ", sentence))))
        in_notes = set()
        for name in names:
            if notes[name] is not None:
                in_notes.update(numbers_in(notes[name], years=True))
        absent = [number for number in numbers if number not in in_notes]
        shown = {number: number + ("%" if re.search(re.escape(number.replace(".", ",")) + r"\s*\\?%|"
                                                    + re.escape(number) + r"\s*\\?%", sentence) else "")
                 for number in numbers}
        mechanical = None
        if missing:
            mechanical = "unsupported: cites {}, which has no {}".format(", ".join(missing), kind)
        elif absent:
            mechanical = "unsupported: {} in no cited {}".format(", ".join(shown[number] for number in absent), kind)
        uncertain = []
        for name in names:
            if research:
                break  # a source is text from outside; [uncertain] marks belong to the project's own readers
            count = len(UNCERTAIN.findall(notes[name] or ""))
            if count:
                uncertain.append("{}: {} mark{} in the note".format(name, count, "" if count == 1 else "s"))
            if name in marks:
                uncertain.append("{}: matrix {}".format(name, ", ".join(marks[name])))
        if not numbers:
            said = "none"
        elif absent:
            said = "{} in no cited {}".format(", ".join(shown[number] for number in absent), kind)
        else:
            said = "{} in the cited {}s".format(", ".join(shown[number] for number in numbers), kind)
        entries.append({"id": identifier, "line": line, "sentence": sentence, "cites": names, "numbers": said,
                        "uncertain": "; ".join(uncertain) or "none", "mechanical": mechanical})
    return entries


def parse(claims_file):
    """The entries of a claims file: id -> {item: value}."""
    text = read(claims_file)
    marks = list(ENTRY.finditer(text))
    entries = {}
    for index, mark in enumerate(marks):
        end = marks[index + 1].start() if index + 1 < len(marks) else len(text)
        entries[mark.group(1)] = {name: value for name, value in ITEM.findall(text[mark.end():end])}
    return entries


def verdict_word(verdict):
    return verdict.split(":", 1)[0].strip().lower()


def write_pairs(text_path):
    """Write or refresh the claims file of a text. Returns (path, entries) or (None, []) when it cites no note."""
    entries = pairs_of(text_path)
    target = claims_path(text_path)
    if not entries:
        if os.path.isfile(target):
            os.remove(target)  # the text no longer cites a note
        return None, []
    before = parse(target) if os.path.isfile(target) else {}
    lines = ["# Claims: {}".format(os.path.basename(text_path)), "",
             "<!-- Written by {} pairs; run it again after every edit of the text or of a cited note.".format(SCRIPT),
             "A fresh agent fills each empty Verdict (supported | partial | unsupported | wrong-source,",
             "then a colon and why) and Evidence (where the note says it, quoted). See claimcheck.py. -->", "",
             "## Pairs", ""]
    for entry in entries:
        verdict, evidence = "", ""
        if entry["mechanical"]:
            verdict, evidence = entry["mechanical"], "({} numbers check)".format(SCRIPT)
        elif entry["id"] in before and not before[entry["id"]].get("Evidence", "").startswith("(" + SCRIPT):
            verdict = before[entry["id"]].get("Verdict", "")
            evidence = before[entry["id"]].get("Evidence", "")
        entry["verdict"] = verdict
        lines += ["### {}".format(entry["id"]),
                  "- **Cites:** {}".format(", ".join(entry["cites"])),
                  "- **Where:** line {}".format(entry["line"]),
                  "- **Sentence:** {}".format(entry["sentence"]),
                  "- **Numbers:** {}".format(entry["numbers"]),
                  "- **Uncertain:** {}".format(entry["uncertain"]),
                  "- **Verdict:** {}".format(verdict),
                  "- **Evidence:** {}".format(evidence), ""]
    with open(target, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return target, entries


def review(text_path):
    """(problems, notices) of one text: what stops it, and what to know (the uncited sentences last)."""
    name = os.path.basename(text_path)
    try:
        entries = pairs_of(text_path)
    except OSError:
        return ["{}: there is no such file".format(name)], []
    problems, notices = checked(text_path, entries)
    return problems, notices + uncited_notices(text_path)


def checked(text_path, entries):
    """(problems, notices) of the entries a text needs, against its claims file."""
    name = os.path.basename(text_path)
    if not entries:
        return [], []
    target = claims_path(text_path)
    rerun = "run claimcheck.py pairs {} and have the new entries judged (the review skill, Claim check)".format(text_path)
    if not os.path.isfile(target):
        return ["{}: {} a {} and there is no claims file; {}".format(
            name, counted(len(entries), "sentence cites", "sentences cite"), noun(text_path), rerun)], []
    written = parse(target)
    problems, notices = [], []
    current = {entry["id"] for entry in entries}
    if current - set(written) or set(written) - current:
        problems.append("{}: the claims file is out of date (the text or a cited {} changed); {}".format(
            name, noun(text_path), rerun))
    waiting = 0
    for entry in entries:
        verdict = written.get(entry["id"], {}).get("Verdict", "")
        word = verdict_word(verdict)
        brief = short(entry["sentence"])
        if entry["id"] not in written:
            continue
        if not verdict:
            waiting += 1
        elif word not in VERDICTS:
            problems.append("{}: entry {} has the verdict '{}'; use one of {}".format(
                name, entry["id"], verdict, ", ".join(VERDICTS)))
        elif word in OPEN:
            problems.append("{} line {}: {}: \"{}\" ({})".format(name, entry["line"], verdict, brief, entry["id"]))
        elif word == "partial":
            notices.append("{} line {}: {}: \"{}\"".format(name, entry["line"], verdict, brief))
        if entry["uncertain"] != "none":
            notices.append("{} line {}: uncertain: {}".format(name, entry["line"], entry["uncertain"]))
    if waiting:
        problems.append("{}: {} of {} {} a verdict (the review skill, Claim check)".format(
            name, waiting, len(entries), "entry awaits" if waiting == 1 else "entries await"))
    return problems, notices


def problems(text_path):
    return review(text_path)[0]


def main(arguments):
    parser = argparse.ArgumentParser(description="Check that each cited note supports the sentence that cites it.")
    parser.add_argument("action", choices=["pairs", "check"])
    parser.add_argument("texts", nargs="+", metavar="TEXT")
    options = parser.parse_args(arguments)
    failed = False
    for text_path in options.texts:
        if not os.path.isfile(text_path):
            print("claims: {}: there is no such file".format(text_path), file=sys.stderr)
            failed = True
            continue
        if options.action == "pairs":
            target, entries = write_pairs(text_path)
            if target is None:
                print("{}: cites no {}; nothing to check".format(text_path, noun(text_path)))
                continue
            waiting = sum(1 for entry in entries if not entry["verdict"])
            stopped = sum(1 for entry in entries if verdict_word(entry["verdict"]) in OPEN)
            print("{}: {}, {} a verdict, {} unsupported or from the wrong source".format(
                target, counted(len(entries), "entry", "entries"), "1 awaits" if waiting == 1 else
                "{} await".format(waiting), stopped))
            continue
        found, notices = review(text_path)
        for notice in notices:
            print(notice)
        if found:
            failed = True
            for problem in found:
                print("  - " + problem, file=sys.stderr)
        else:
            print("{}: every claim is backed by its {}s".format(text_path, noun(text_path)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
