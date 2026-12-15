#!/usr/bin/env python3
"""Compare a text before and after a revision for what a revision must not change.

    python3 <skill folder>/scripts/fidelity.py <before> <after>

It extracts from both files the numbers (with their units where they follow),
the LaTeX citation, reference and label keys, the inline math, the inline code,
the link targets and the direct quotations, and lists every one that the
revision dropped or added. The exit code is 1 when there is such a difference,
and 0 when there is none.

Hedges ("may", "suggests", "pode", "sugere", ...) are counted too. A change in
their number is printed as a warning and does not fail the check, because a
revision may merge two stacked hedges into one. Read each warning and make sure
the certainty of every claim stayed the same.

Standard library only, so it runs on Python 3.6.
"""

import argparse
import collections
import re
import sys

COMMENT = re.compile(r"(?<!\\)%.*")
CITATION = re.compile(r"\\(?:[a-zA-Z]*cite[a-zA-Z]*|ref|eqref|autoref|cref|Cref|label)\*?(?:\[[^\]]*\])*\{([^}]*)\}")
MATH = re.compile(r"\$\$.+?\$\$|\$[^$\n]+\$|\\\(.+?\\\)|\\\[.+?\\\]", flags=re.DOTALL)
CODE = re.compile(r"`[^`\n]+`")
LINK = re.compile(r"\]\(([^)\s]+)\)|\\(?:href|url)\{([^}]*)\}|https?://[^\s)}\]>]+")
QUOTE = re.compile(r"\u201c[^\u201d]+\u201d|``[^']+''|\"[^\"\n]+\"|\u00ab[^\u00bb]+\u00bb")
UNIT = r"(?:\s?(?:%|‰|°C|K|nm|µm|um|mm|cm|m|km|mg|g|kg|ms|s|min|h|ns|ps|fs|Hz|kHz|MHz|GHz|eV|kcal/mol|kJ/mol|Å|M|mM|µM|uM|nM|pM|GB|MB|TB|kB))?"
NUMBER = re.compile(r"(?<![\w.,])[-−+]?\d+(?:[.,]\d+)*(?:[eE][-+]?\d+)?" + UNIT + r"(?![\w])")
HEDGES = [
    # English
    "may", "might", "could", "suggest", "suggests", "suggested", "likely", "unlikely", "possibly",
    "perhaps", "appear", "appears", "seem", "seems", "indicate", "indicates", "consistent with",
    "approximately", "about", "roughly", "probably", "potentially", "tend to", "tends to",
    # Portuguese
    "pode", "podem", "poderia", "poderiam", "sugere", "sugerem", "sugerindo", "provavelmente",
    "possivelmente", "talvez", "parece", "parecem", "indica", "indicam", "compatível com",
    "consistente com", "aproximadamente", "cerca de", "em torno de", "tende a", "tendem a",
]


class Refusal(Exception):
    pass


def read(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read()
    except OSError as error:
        raise Refusal("cannot read {}: {}".format(path, error.strerror))


def protected(text):
    """Everything in the text that a revision must keep, by kind, as counters."""
    text = COMMENT.sub("", text)
    kinds = collections.OrderedDict()
    keys = []
    for group in CITATION.findall(text):
        keys += [key.strip() for key in group.split(",") if key.strip()]
    kinds["citation, reference or label key"] = collections.Counter(keys)
    kinds["inline math"] = collections.Counter(" ".join(found.split()) for found in MATH.findall(text))
    kinds["inline code"] = collections.Counter(CODE.findall(text))
    links = []
    for found in LINK.finditer(text):
        links.append(next(group for group in found.groups() if group) if any(found.groups()) else found.group(0))
    kinds["link target"] = collections.Counter(links)
    kinds["direct quotation"] = collections.Counter(" ".join(found.split()) for found in QUOTE.findall(text))
    # Numbers inside math, code, keys and links are already compared with them.
    rest = MATH.sub(" ", CODE.sub(" ", LINK.sub(" ", CITATION.sub(" ", text))))
    kinds["number"] = collections.Counter(found.replace("−", "-") for found in NUMBER.findall(rest))
    return kinds


def hedges(text):
    lowered = " " + " ".join(COMMENT.sub("", text).lower().split()) + " "
    counts = collections.Counter()
    for hedge in HEDGES:
        count = len(re.findall(r"(?<![\w])" + re.escape(hedge) + r"(?![\w])", lowered))
        if count:
            counts[hedge] = count
    return counts


def differences(before, after):
    lines = []
    old, new = protected(before), protected(after)
    for kind in old:
        dropped = old[kind] - new[kind]
        added = new[kind] - old[kind]
        for item, count in sorted(dropped.items()):
            lines.append("dropped {} {!r}{}".format(kind, item, " ({} times)".format(count) if count > 1 else ""))
        for item, count in sorted(added.items()):
            lines.append("added {} {!r}{}".format(kind, item, " ({} times)".format(count) if count > 1 else ""))
    return lines


def hedge_warnings(before, after):
    old, new = hedges(before), hedges(after)
    warnings = []
    for hedge in sorted(set(old) | set(new)):
        if old[hedge] != new[hedge]:
            warnings.append("hedge {!r}: {} before, {} after".format(hedge, old[hedge], new[hedge]))
    return warnings


def main():
    parser = argparse.ArgumentParser(description="Compare a text before and after a revision.")
    parser.add_argument("before")
    parser.add_argument("after")
    options = parser.parse_args()
    try:
        before, after = read(options.before), read(options.after)
    except Refusal as refusal:
        print("fidelity: {}".format(refusal), file=sys.stderr)
        return 2
    for warning in hedge_warnings(before, after):
        print("fidelity: warning: " + warning, file=sys.stderr)
    found = differences(before, after)
    if not found:
        print("fidelity: nothing protected changed", file=sys.stderr)
        return 0
    print("fidelity: the revision changed what it must keep:", file=sys.stderr)
    for line in found:
        print("  - " + line, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
