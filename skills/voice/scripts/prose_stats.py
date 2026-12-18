"""Measure the author's prose, for the numbers a voice profile quotes. Called by voice.py:

    python3 <skill folder>/scripts/voice.py measure FILE... [--language en|pt]

FILE is plain text (.txt), Markdown (.md), LaTeX (.tex), Word (.docx) or a
PDF (.pdf, read with pdftotext when it is installed). Markdown loses its code,
headings, tables and link targets; LaTeX keeps only the body's prose: no
comments, preamble, maths, figures, tables, citations, section titles or
footnotes, and a \\ref reads as a number. The language is guessed from
common words unless --language gives it.

It prints, for each file and for all of them together:

- words, sentences and paragraphs;
- sentence length in words: mean, median, 10th and 90th percentiles, and the
  median number of sentences per paragraph;
- per 1000 words: commas, semicolons, colons, dashes, parentheses, questions
  and exclamations;
- per 1000 words: first person plural and singular pronouns, and hedges;
- the most frequent content words, and the most frequent first words of a
  sentence.

These are counts, not judgements: the profile quotes them where they say
something (long sentences, many semicolons, "we" and not "I"), and the
interview settles what they mean. Portuguese verbs in -mos are a first person
plural that this does not count; say so when the profile quotes the number.

Standard library only, so it runs on Python 3.6.
"""

import collections
import os
import re
import shutil
import statistics
import subprocess
import sys
import zipfile
from xml.etree import ElementTree

sys.dont_write_bytecode = True

STOPWORDS = {
    "en": set("""a an the and or but if then than so as of in on at to for from by with without into onto over under
        about after before between through during against among is are was were be been being am do does did have
        has had having it its this that these those there here which who whom whose what when where why how not no
        nor all any both each few more most other some such only own same too very can will just should would could
        may might must shall also we our us i my me you your he she him her his they them their one two also however
        thus i.e e.g""".split()),
    "pt": set("""a o as os um uma uns umas e ou mas se de do da dos das em no na nos nas ao aos à às por pelo pela
        pelos pelas para com sem sobre entre até após antes durante contra que quem qual quais cujo cuja onde quando
        como porque porquê não nem é são foi foram ser sido sendo está estão estava estar ter tem têm tinha havia há
        isso isto esse essa esses essas este esta estes estas aquele aquela aqueles aquelas ele ela eles elas lhe
        lhes seu sua seus suas nosso nossa nossos nossas nós eu meu minha meus minhas me mim você vocês mais menos
        muito muitos muita muitas também já ainda só apenas pode podem deve devem foi será seria assim então""".split()),
}
FIRST_PERSON = {
    "en": ({"we", "our", "ours", "us", "ourselves"}, {"i", "my", "mine", "me", "myself"}),
    "pt": ({"nós", "nosso", "nossa", "nossos", "nossas", "conosco"}, {"eu", "meu", "minha", "meus", "minhas", "mim",
                                                                         "comigo"}),
}
HEDGES = {
    "en": ["may", "might", "could", "suggest", "suggests", "suggested", "likely", "unlikely", "possibly", "perhaps",
           "appear", "appears", "appeared", "seem", "seems", "seemed", "probably", "approximately", "roughly",
           "indicate", "indicates", "tend", "tends", "potentially", "presumably", "somewhat"],
    "pt": ["pode", "podem", "poderia", "poderiam", "sugere", "sugerem", "sugerindo", "provavelmente",
           "possivelmente", "talvez", "parece", "parecem", "aparentemente", "aproximadamente", "indica", "indicam",
           "tende", "tendem", "potencialmente", "presumivelmente", "cerca"],
}
ABBREVIATIONS = ["e.g.", "i.e.", "et al.", "etc.", "cf.", "vs.", "Fig.", "Figs.", "Eq.", "Eqs.", "Ref.", "Refs.",
                 "Sec.", "Tab.", "No.", "approx.", "Dr.", "Prof.", "p.", "pp.", "ex.", "Sr.", "Sra.", "aprox.",
                 "fig.", "eq.", "ref.", "sec.", "tab."]
PUNCTUATION = [("commas", ","), ("semicolons", ";"), ("colons", ":"), ("dashes", "—–"), ("parentheses", "("),
               ("questions", "?"), ("exclamations", "!")]
WORD = re.compile(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*", flags=re.UNICODE)
# LaTeX environments whose content is not prose.
DROPPED = ("equation", "align", "gather", "multline", "eqnarray", "displaymath", "math", "figure", "table",
           "tabular", "tikzpicture", "lstlisting", "verbatim", "minted", "algorithm", "thebibliography")
DOCX = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


# --- reading --------------------------------------------------------------------

def markdown_text(text):
    text = re.sub(r"^(```|~~~).*?^\1[ \t]*$", "", text, flags=re.MULTILINE | re.DOTALL)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    text = re.sub(r"^\s*#.*$", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*\|.*$", "", text, flags=re.MULTILINE)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"`[^`]*`", "x", text)  # one word in its sentence, too short to be a frequent word
    text = re.sub(r"^\s*(?:[-*+]|\d+\.)\s+", "", text, flags=re.MULTILINE)
    return re.sub(r"[*_]{1,3}([^*_]+)[*_]{1,3}", r"\1", text)


def tex_text(text):
    text = re.sub(r"(?<!\\)%.*", "", text)
    body = re.search(r"\\begin\{document\}(.*?)\\end\{document\}", text, flags=re.DOTALL)
    text = body.group(1) if body else text
    # A display or float sits inside a paragraph: it goes with its line break, so no empty line is left behind.
    for name in DROPPED:
        text = re.sub(r"\\begin\{" + name + r"\*?\}.*?\\end\{" + name + r"\*?\}[ \t]*\n?", "", text, flags=re.DOTALL)
    text = re.sub(r"(?:\$\$.*?\$\$|\\\[.*?\\\])[ \t]*\n?", "", text, flags=re.DOTALL)
    text = re.sub(r"\$[^$]*\$|\\\(.*?\\\)", "x", text)
    text = re.sub(r"~?\\(?:cite[tp]?|citeauthor|citeyear|parencite|textcite|autocite)\*?(?:\[[^\]]*\])*\{[^}]*\}", "", text)
    text = re.sub(r"\\(?:eq|auto|c|C|page)?ref\*?\{[^}]*\}", "1", text)
    text = re.sub(r"\\(?:label|footnote|footnotetext|thanks|url|includegraphics|input|include|bibliography"
                  r"|bibliographystyle|vspace|hspace)\*?(?:\[[^\]]*\])*\{[^}]*\}", "", text)
    text = re.sub(r"\\(?:part|chapter|section|subsection|subsubsection|paragraph|caption|title|author|date)\*?"
                  r"(?:\[[^\]]*\])?\{[^}]*\}", "\n\n", text)
    text = re.sub(r"\\(?:begin|end)\{[^}]*\}(?:\[[^\]]*\])?", "\n\n", text)
    text = text.replace("---", "—").replace("--", "–").replace("``", "\"").replace("''", "\"")
    text = text.replace("\\%", "%").replace("\\&", "&").replace("~", " ").replace("\\\\", "\n")
    for _ in range(3):
        text = re.sub(r"\\[a-zA-Z@]+\*?(?:\[[^\]]*\])?\{([^{}]*)\}", r"\1", text)
    text = re.sub(r"\\[a-zA-Z@]+\*?", "", text)
    return re.sub(r"[{}]", "", text)


def docx_text(path):
    with zipfile.ZipFile(path) as archive:
        root = ElementTree.fromstring(archive.read("word/document.xml"))
    paragraphs = []
    for paragraph in root.iter(DOCX + "p"):
        paragraphs.append("".join(node.text or "" for node in paragraph.iter(DOCX + "t")))
    return "\n\n".join(paragraphs)


def pdf_text(path):
    if shutil.which("pdftotext") is None:
        raise ValueError("{}: reading a PDF needs pdftotext (poppler-utils). Give the source (.tex, .docx, .md) "
                         "or a .txt instead.".format(path))
    result = subprocess.run(["pdftotext", "-enc", "UTF-8", path, "-"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode != 0:
        raise ValueError("{}: pdftotext failed: {}".format(path, result.stderr.decode("utf-8", "replace").strip()))
    text = result.stdout.decode("utf-8", "replace")
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
    return re.sub(r"(?<!\n)\n(?!\n)", " ", text)


def read_text(path):
    lower = path.lower()
    if lower.endswith(".docx"):
        return docx_text(path)
    if lower.endswith(".pdf"):
        return pdf_text(path)
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    if lower.endswith((".md", ".markdown")):
        return markdown_text(text)
    if lower.endswith(".tex"):
        return tex_text(text)
    if lower.endswith(".txt"):
        return text
    raise ValueError("{}: measure reads .txt, .md, .tex, .docx and .pdf files.".format(path))


# --- counting -------------------------------------------------------------------

def paragraphs_of(text):
    return [re.sub(r"\s+", " ", part).strip() for part in re.split(r"\n\s*\n", text)
            if len(WORD.findall(part)) >= 3]


def sentences_of(paragraph):
    """The sentences of a paragraph: split after . ? ! followed by a space and a capital, an abbreviation kept whole."""
    guarded = paragraph
    for index, abbreviation in enumerate(ABBREVIATIONS):
        guarded = re.sub(r"(?<![\w.])" + re.escape(abbreviation), "\x00{}\x00".format(index), guarded)
    guarded = re.sub(r"\b([A-Z])\.(?=\s)", "\\1\x01", guarded)
    guarded = re.sub(r"(\d)\.(\d)", "\\1\x02\\2", guarded)
    parts = re.split(r"(?<=[.?!…])[\"'”’)\]]*\s+(?=[\"'“‘(\[]?[A-ZÀ-Ý0-9])", guarded)
    found = []
    for part in parts:
        part = re.sub(r"\x00(\d+)\x00", lambda match: ABBREVIATIONS[int(match.group(1))], part)
        part = part.replace("\x01", ".").replace("\x02", ".").strip()
        if WORD.search(part):
            found.append(part)
    return found


def guess_language(words):
    scores = {language: sum(1 for word in words if word in stopwords) for language, stopwords in STOPWORDS.items()}
    return max(sorted(scores), key=lambda language: scores[language])


def percentile(values, share):
    ordered = sorted(values)
    position = (len(ordered) - 1) * share
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def measure(text, language=None):
    paragraphs = paragraphs_of(text)
    sentences = []
    per_paragraph = []
    for paragraph in paragraphs:
        found = sentences_of(paragraph)
        sentences += found
        per_paragraph.append(len(found))
    words = [word.lower() for word in WORD.findall(" ".join(paragraphs))]
    if not words:
        raise ValueError("no prose found")
    language = language or guess_language(words)
    lengths = [len(WORD.findall(sentence)) for sentence in sentences]
    prose = " ".join(paragraphs)
    thousand = 1000.0 / len(words)
    rates = collections.OrderedDict()
    for name, marks in PUNCTUATION:
        rates[name] = sum(prose.count(mark) for mark in marks) * thousand
    plural, singular = FIRST_PERSON[language]
    counts = collections.Counter(words)
    rates["we"] = sum(counts[word] for word in plural) * thousand
    rates["I"] = sum(counts[word] for word in singular) * thousand
    rates["hedges"] = sum(counts[word] for word in HEDGES[language]) * thousand
    content = collections.Counter({word: count for word, count in counts.items()
                                   if word not in STOPWORDS[language] and len(word) > 2})
    openers = collections.Counter(WORD.findall(sentence)[0].lower() for sentence in sentences if WORD.search(sentence))
    return {
        "language": language, "words": len(words), "sentences": len(sentences), "paragraphs": len(paragraphs),
        "lengths": lengths, "per_paragraph": per_paragraph, "rates": rates,
        "hedges": collections.Counter({word: counts[word] for word in HEDGES[language] if counts[word]}),
        "content": content, "openers": openers,
    }


def number_text(value):
    return "{:.1f}".format(value)


def report(name, found):
    lengths = found["lengths"]
    lines = ["## {}".format(name), "",
             "- language: {}; {} words, {} sentences, {} paragraphs".format(
                 found["language"], found["words"], found["sentences"], found["paragraphs"])]
    if lengths:
        lines.append("- sentence length in words: mean {}, median {}, 10th percentile {}, 90th percentile {}; "
                     "longest {}".format(number_text(statistics.mean(lengths)), number_text(statistics.median(lengths)),
                                         number_text(percentile(lengths, 0.1)), number_text(percentile(lengths, 0.9)),
                                         max(lengths)))
    if found["per_paragraph"]:
        lines.append("- sentences per paragraph: median {}".format(number_text(statistics.median(found["per_paragraph"]))))
    rates = found["rates"]
    lines.append("- per 1000 words: " + ", ".join("{} {}".format(name, number_text(rates[name]))
                                                   for name, _ in PUNCTUATION))
    note = " (verbs in -mos not counted)" if found["language"] == "pt" else ""
    lines.append("- per 1000 words: first person plural {}, singular {}{}; hedges {}".format(
        number_text(rates["we"]), number_text(rates["I"]), note, number_text(rates["hedges"])))
    if found["hedges"]:
        lines.append("- hedges used: " + ", ".join("{} ({})".format(word, count)
                                                    for word, count in found["hedges"].most_common(8)))
    lines.append("- frequent content words: " + ", ".join("{} ({})".format(word, count)
                                                          for word, count in found["content"].most_common(15)))
    lines.append("- frequent sentence openers: " + ", ".join("{} ({})".format(word, count)
                                                             for word, count in found["openers"].most_common(10)))
    return "\n".join(lines) + "\n"


def main(options):
    texts = []
    for path in options.files:
        try:
            texts.append((path, read_text(path)))
        except (OSError, ValueError, KeyError, zipfile.BadZipFile, ElementTree.ParseError) as error:
            print("voice: cannot read {}: {}".format(path, error), file=sys.stderr)
            return 2
    output = []
    for path, text in texts:
        try:
            output.append(report(os.path.basename(path), measure(text, options.language)))
        except ValueError as error:
            print("voice: {}: {}".format(path, error), file=sys.stderr)
            return 2
    if len(texts) > 1:
        output.append(report("All {} files".format(len(texts)),
                             measure("\n\n".join(text for _, text in texts), options.language)))
    print("\n".join(output), end="")
    return 0
