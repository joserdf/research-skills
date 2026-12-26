"""Measure how far a draft drifts from the author's samples. Called by voice.py:

    python3 <skill folder>/scripts/voice.py measure DRAFT... --against SAMPLE... [--words N]

Two signals, each calibrated on the author's own samples:

- Delta (Burrows): the mean absolute z-score of a chunk's relative frequencies
  of the N most frequent words of the samples (default 150), z-scored over the
  author's chunks. Cosine Delta is not used: with one author, the z-scores
  centre the author on zero, and a cosine to zero is undefined.
- NCD: the normalised compression distance (lzma) of a chunk to the author's
  text.

Every text is cut into chunks of exactly 1000 words, the rest dropped, so that
the draft's and the author's chunks have the same size: a larger chunk is less
noisy and would look closer. Each author chunk is measured against
the other samples (leave one sample out). Each draft chunk is measured against
the same references and the results are averaged. With a single sample, each
chunk leaves out only itself, which makes the author's range too narrow. The
draft's median is printed beside the median and the 95th percentile of the
author's own chunks.

These are drift signals, advisory only: the command exits 0 whatever they
say. A low distance means the frequent words and the wording match the
samples. It does not mean the register, the hedges or the claims match. Below
2500 words of draft, or with fewer than 3 author chunks, the numbers are
unstable; a warning says so and they are still printed.

Standard library only, so it runs on Python 3.6.
"""

import collections
import lzma
import os
import statistics
import sys
import zipfile
from xml.etree import ElementTree

sys.dont_write_bytecode = True

from prose_stats import WORD, paragraphs_of, percentile, read_text  # noqa: E402

CHUNK = 1000
MIN_WORDS = 2500
MIN_CHUNKS = 3
NOTE = ("A low distance means the frequent words and the wording match the samples. "
        "It does not mean the register, the hedges or the claims match.")


def words_of(text):
    return [word.lower() for word in WORD.findall(" ".join(paragraphs_of(text)))]


def chunks_of(words):
    """Chunks of exactly CHUNK words, the rest dropped; a text shorter than CHUNK is one chunk."""
    if len(words) < CHUNK:
        return [words]
    return [words[start:start + CHUNK] for start in range(0, len(words) - CHUNK + 1, CHUNK)]


def frequent_words(samples, count):
    counts = collections.Counter(word for sample in samples for word in sample)
    return [word for word, _ in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:count]]


def frequencies(chunk, features):
    counts = collections.Counter(chunk)
    return [counts[word] / float(len(chunk)) for word in features]


def compressed(text):
    return len(lzma.compress(text.encode("utf-8")))


class Reference(object):
    """The author's chunks outside one held-out group: their means and spreads, and their text compressed."""

    def __init__(self, chunks, vectors):
        columns = list(zip(*vectors))
        self.means = [statistics.mean(column) for column in columns]
        self.spreads = [statistics.stdev(column) if len(column) > 1 else 0.0 for column in columns]
        self.text = " ".join(" ".join(chunk) for chunk in chunks)
        self.size = compressed(self.text)

    def delta(self, vector):
        terms = [abs(value - mean) / spread for value, mean, spread in zip(vector, self.means, self.spreads)
                 if spread > 0]
        return sum(terms) / len(terms) if terms else None

    def ncd(self, chunk):
        text = " ".join(chunk)
        size = compressed(text)
        return (compressed(self.text + " " + text) - min(size, self.size)) / float(max(size, self.size))


def measure(draft, samples, count):
    """Delta and NCD of the draft's chunks and of the author's own chunks, and the warnings that apply."""
    features = frequent_words(samples, count)
    groups = [chunks_of(sample) for sample in samples]
    if len(groups) == 1:
        groups = [[chunk] for chunk in groups[0]]
    vectors = [[frequencies(chunk, features) for chunk in group] for group in groups]
    references = []
    for held in range(len(groups)):
        kept = [chunk for index, group in enumerate(groups) if index != held for chunk in group]
        kept_vectors = [vector for index, group in enumerate(vectors) if index != held for vector in group]
        references.append(Reference(kept, kept_vectors) if kept else None)
    own = {"delta": [], "ncd": []}
    for reference, group, group_vectors in zip(references, groups, vectors):
        if reference is None:
            continue
        for chunk, vector in zip(group, group_vectors):
            value = reference.delta(vector)
            if value is not None:
                own["delta"].append(value)
            own["ncd"].append(reference.ncd(chunk))
    found = {"delta": [], "ncd": []}
    usable = [reference for reference in references if reference is not None]
    for chunk in chunks_of(draft):
        vector = frequencies(chunk, features)
        deltas = [value for value in (reference.delta(vector) for reference in usable) if value is not None]
        if deltas:
            found["delta"].append(statistics.mean(deltas))
        if usable:
            found["ncd"].append(statistics.mean(reference.ncd(chunk) for reference in usable))
    warnings = []
    if len(draft) < MIN_WORDS:
        warnings.append("the draft has {} words; below {} the numbers are unstable".format(len(draft), MIN_WORDS))
    author_chunks = sum(len(group) for group in groups)
    if author_chunks < MIN_CHUNKS:
        warnings.append("the samples make {} chunks of {} words; below {} the author's range is "
                        "unstable".format(author_chunks, CHUNK, MIN_CHUNKS))
    if len(samples) == 1:
        warnings.append("one sample: each of its chunks is measured against the others, so the author's range "
                        "may be too narrow")
    return {"features": len(features), "own": own, "draft": found, "warnings": warnings}


def signal_lines(title, own, draft, above, places):
    lines = ["- {} (drift signal, advisory)".format(title)]
    if not own or not draft:
        lines.append("  - not measured: it needs at least two author chunks outside each held-out sample")
        return lines
    middle, high = statistics.median(own), percentile(own, 0.95)
    number = "{:.%df}" % places
    lines.append("  - draft chunks against the author: median {} (n={})".format(
        number.format(statistics.median(draft)), len(draft)))
    lines.append("  - author's own chunks: median {}, 95th percentile {} (n={})".format(
        number.format(middle), number.format(high), len(own)))
    if statistics.median(draft) > high:
        lines.append("  - above the author's range: " + above)
    else:
        lines.append("  - within the author's range")
    return lines


def report(name, count, found):
    lines = ["## {} against {} sample{}".format(name, count, "" if count == 1 else "s"), ""]
    lines += signal_lines("Delta (Burrows, {} most frequent words)".format(found["features"]),
                          found["own"]["delta"], found["draft"]["delta"],
                          "the draft uses the author's frequent words at other rates", 2)
    lines += signal_lines("NCD (lzma)", found["own"]["ncd"], found["draft"]["ncd"],
                          "the draft's wording compresses less well against the author's text", 4)
    lines.append("- " + NOTE)
    lines += ["- warning: " + warning for warning in found["warnings"]]
    return "\n".join(lines) + "\n"


def read_words(path):
    try:
        words = words_of(read_text(path))
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, ElementTree.ParseError) as error:
        raise ValueError("cannot read {}: {}".format(path, error))
    if not words:
        raise ValueError("{}: no prose found".format(path))
    return words


def main(options):
    try:
        samples = [read_words(path) for path in options.against]
        drafts = [(path, read_words(path)) for path in options.files]
    except ValueError as error:
        print("voice: {}".format(error), file=sys.stderr)
        return 2
    output = [report(os.path.basename(path), len(samples), measure(words, samples, options.words))
              for path, words in drafts]
    print("\n".join(output), end="")
    return 0
