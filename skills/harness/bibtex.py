#!/usr/bin/env python3
"""The BibTeX entry of a paper, from doi.org, kept in a cache the project commits.

    python3 .agents/skills/harness/bibtex.py fetch <DOI | arXiv id> [--note NAME] [--replace]

It asks https://doi.org/<DOI> for BibTeX (Accept: application/x-bibtex) and
keeps the server's answer as it came in literature/bibtex/<DOI>.bib of the
project folder, one file per DOI, with a first line '% fetched YYYY-MM-DD'.
The file name is the DOI in lower case, with '/' and every other character a
file name may not hold written as %XX. An arXiv id (2301.01234, arXiv:2301.01234v2,
hep-th/9901001) is asked as its DataCite DOI, 10.48550/arXiv.<id>, without the
version. A cached answer is used as it is for 90 days; after that it is fetched
again. When doi.org cannot be reached, the old answer is used and a warning
says so.

The entry it prints has one field per line. It leaves out abstract, keywords
and copyright, and url when there is a doi field. It refuses an entry without a
doi field, or with a doi other than the one asked (case does not count).

Without --note it prints the entry with the server's key. With --note NAME the
key is NAME, and the entry goes at the end of the Reference section of
literature/notes/NAME.md when the note has no ```bibtex block yet. When the
note holds the same entry, nothing changes. When it holds another one, both are
printed and nothing changes (exit 1): show them to the user, and pass --replace
only when the user approves the new one.

Commit what it writes with shared.py commit: the note and the cache file.
The exit code is 0 when the entry was printed or written, 1 when the note holds
another entry, and 2 when it refused. Standard library only, so it runs on
Python 3.6.
"""

import argparse
import datetime
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.dont_write_bytecode = True  # no __pycache__ in the project's committed harness
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import citations  # noqa: E402
import worktrees  # noqa: E402

RESOLVER = "https://doi.org/"
AGENT = "research-skills"
MAX_AGE_DAYS = 90
TIMEOUT = 30
MAX_BYTES = 1 << 20
CACHE = os.path.join("literature", "bibtex")
NOTES = os.path.join("literature", "notes")
DROPPED = ("abstract", "keywords", "copyright")
DOI = re.compile(r"^10\.\d{4,9}/\S+$")
DOI_PREFIX = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", flags=re.IGNORECASE)
ARXIV_PREFIX = re.compile(r"^(?:https?://arxiv\.org/(?:abs|pdf)/|arxiv:\s*)", flags=re.IGNORECASE)
ARXIV = re.compile(r"^(\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?/\d{7})(?:v\d+)?(?:\.pdf)?$")
FETCHED = re.compile(r"^% fetched (\d{4}-\d{2}-\d{2})[ \t]*\n")
REFERENCE = re.compile(r"(?ms)^## +Reference[ \t]*\n(.*?)(?=^## |\Z)")
NAME = re.compile(r"[A-Za-z][A-Za-z0-9_:+.-]*")


class Refusal(Exception):
    pass


class Unreachable(Exception):
    """doi.org did not give a BibTeX entry: no network, an HTTP error or another answer."""


def doi_of(identifier):
    """The DOI asked: a DOI as given, or the DataCite DOI of an arXiv id."""
    text = identifier.strip()
    bare = ARXIV_PREFIX.sub("", text)
    match = ARXIV.match(bare)
    if match:  # no DOI has this form: a DOI starts with "10." and a digit
        return "10.48550/arXiv." + match.group(1)
    text = DOI_PREFIX.sub("", text)
    if not DOI.match(text):
        raise Refusal("'{}' is neither a DOI (10.<registrant>/<suffix>) nor an arXiv id.".format(identifier))
    return text


def cache_path(project, doi):
    return os.path.join(project, CACHE, urllib.parse.quote(doi.lower(), safe="") + ".bib")


def download(doi):
    """The BibTeX text doi.org gives for a DOI."""
    request = urllib.request.Request(RESOLVER + urllib.parse.quote(doi, safe="/"),
                                     headers={"Accept": "application/x-bibtex", "User-Agent": AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            body = response.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise Unreachable("doi.org has no DOI {}".format(doi))
        raise Unreachable("doi.org answered HTTP {}".format(error.code))
    except (urllib.error.URLError, OSError) as error:
        raise Unreachable("doi.org could not be reached: {}".format(getattr(error, "reason", None) or error))
    if len(body) > MAX_BYTES:
        raise Unreachable("doi.org answered with more than {} bytes".format(MAX_BYTES))
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        raise Unreachable("doi.org answered with text that is not UTF-8")
    if not text.strip().startswith("@"):
        raise Unreachable("doi.org did not answer with a BibTeX entry")
    return text


def read_cache(path):
    """(the date fetched or None, the server's answer) of a cache file, or None when there is none."""
    if not os.path.isfile(path):
        return None
    text = citations.read(path)
    match = FETCHED.match(text)
    if not match:
        return None, text
    try:
        fetched = datetime.datetime.strptime(match.group(1), "%Y-%m-%d").date()
    except ValueError:
        fetched = None
    return fetched, text[match.end():]


def write_text(path, text):
    try:
        folder = os.path.dirname(path)
        if not os.path.isdir(folder):
            os.makedirs(folder)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
    except OSError as error:
        raise Refusal("cannot write {}: {}".format(path, error.strerror or error))


def answer(project, doi, today, fetch=download):
    """The server's answer for a DOI: from the cache while it is younger than MAX_AGE_DAYS, else fetched."""
    path = cache_path(project, doi)
    cached = read_cache(path)
    if cached and cached[0] is not None and (today - cached[0]).days <= MAX_AGE_DAYS:
        return cached[1]
    try:
        text = fetch(doi)
    except Unreachable as error:
        if not cached:
            raise Refusal("{}.".format(error))
        when = "on {}, {} days ago".format(cached[0], (today - cached[0]).days) if cached[0] else "on an unknown date"
        print("bibtex: {}; using the entry fetched {} ({}).".format(error, when, os.path.relpath(path, project)),
              file=sys.stderr)
        return cached[1]
    write_text(path, "% fetched {}\n{}".format(today.isoformat(), text))
    return text


def value_end(text, start):
    """Where the value that starts at text[start] ends: braces, quotes or a bare word, joined by #."""
    position = start
    while True:
        if position >= len(text):
            raise Refusal("the BibTeX entry from doi.org ends inside a field.")
        if text[position] == "{":
            depth = 0
            while position < len(text):
                depth += {"{": 1, "}": -1}.get(text[position], 0)
                position += 1
                if depth == 0:
                    break
            if depth:
                raise Refusal("the BibTeX entry from doi.org has unbalanced braces.")
        elif text[position] == '"':
            position += 1
            depth = 0
            while position < len(text) and not (text[position] == '"' and depth == 0):
                depth += {"{": 1, "}": -1}.get(text[position], 0)
                position += 1
            position += 1
        else:
            match = re.compile(r"[^\s,}#]+").match(text, position)
            if not match:
                raise Refusal("the BibTeX entry from doi.org has a field without a value.")
            position = match.end()
        after = re.compile(r"\s*#\s*").match(text, position)
        if not after:
            return position
        position = after.end()


def parse(text):
    """(type, key, [(field, value as written)]) of the first entry in a BibTeX text."""
    match = re.search(r"@\s*([A-Za-z]+)\s*\{\s*([^,\s]+)\s*,", text)
    if not match:
        raise Refusal("the answer from doi.org holds no BibTeX entry.")
    fields, position = [], match.end()
    while True:
        position = re.compile(r"[\s,]*").match(text, position).end()
        if position >= len(text):
            raise Refusal("the BibTeX entry from doi.org is not closed.")
        if text[position] == "}":
            return match.group(1).lower(), match.group(2), fields
        name = NAME.match(text, position)
        equals = name and re.compile(r"\s*=\s*").match(text, name.end())
        if not equals:
            raise Refusal("the BibTeX entry from doi.org has a field it cannot read near '{}'.".format(
                text[position:position + 30]))
        end = value_end(text, equals.end())
        value = re.sub(r"\s*\n\s*", " ", text[equals.end():end].strip())
        fields.append((name.group(0).lower(), value))
        position = end


def bare(value):
    """A field's value without its outer braces or quotes and without spaces around it."""
    value = value.strip()
    while len(value) > 1 and (value[0], value[-1]) in (("{", "}"), ('"', '"')):
        value = value[1:-1].strip()
    return value


def entry(text, doi, key=None):
    """The entry to cite: one field per line, the agreed fields left out, keyed by key (else the server's key)."""
    kind, server_key, fields = parse(text)
    names = [name for name, _ in fields]
    if "doi" not in names:
        raise Refusal("the entry from doi.org for {} has no doi field.".format(doi))
    given = bare(dict(fields)["doi"])
    if given.lower() != doi.lower():
        raise Refusal("the entry from doi.org has doi {}, not the {} asked.".format(given, doi))
    kept = [(name, value) for name, value in fields if name not in DROPPED and name != "url"]  # url: a doi is there
    lines = ["@{}{{{},".format(kind, key or server_key)]
    lines += ["  {} = {},".format(name, value) for name, value in kept]
    lines[-1] = lines[-1].rstrip(",")
    return "\n".join(lines + ["}"])


def same(first, second):
    return " ".join(first.split()) == " ".join(second.split())


def into_note(path, new, replace):
    """Write the entry into the note. Return 0 when the note now holds it, 1 when it holds another."""
    if not os.path.isfile(path):
        raise Refusal("there is no note {}; write the note first (the ingest skill).".format(path))
    text = citations.read(path)
    blocks = list(citations.BLOCK.finditer(text))
    if len(blocks) > 1:
        raise Refusal("{} has {} ```bibtex blocks; leave one and run this again.".format(path, len(blocks)))
    if blocks:
        old = blocks[0].group(1).strip()
        if same(old, new):
            print("bibtex: {} already holds this entry.".format(path), file=sys.stderr)
            return 0
        if not replace:
            print("bibtex: {} holds another entry. Show both to the user; pass --replace only when they approve "
                  "the new one.\n\n--- in the note\n{}\n\n--- from doi.org\n{}".format(path, old, new))
            return 1
        start, end = blocks[0].span(1)
        write_text(path, text[:start] + new + text[end:])
        print("bibtex: replaced the entry in {}.".format(path), file=sys.stderr)
        return 0
    section = REFERENCE.search(text)
    if not section:
        raise Refusal("{} has no '## Reference' section to hold the entry.".format(path))
    body = section.group(1).rstrip()
    filled = (body + "\n\n" if body else "") + "```bibtex\n{}\n```\n".format(new)
    after = text[section.end(1):]
    write_text(path, text[:section.start(1)] + filled + ("\n" + after if after else ""))
    print("bibtex: wrote the entry into {}.".format(path), file=sys.stderr)
    return 0


def fetch(identifier, note=None, replace=False, today=None, project=None, download_with=download):
    """Print the entry for a DOI or an arXiv id and, with a note, write it there. Return the exit code."""
    if replace and not note:
        raise Refusal("--replace needs --note: it replaces the entry in that note.")
    if note and not citations.KEY.match(note):
        raise Refusal("'{}' is not a note name (letters, digits, '.', '_' and '-').".format(note))
    doi = doi_of(identifier)
    project = project or worktrees.project_folder()
    new = entry(answer(project, doi, today or datetime.date.today(), download_with), doi, note)
    if not note:
        print(new)
        return 0
    found = into_note(os.path.join(project, NOTES, note + ".md"), new, replace)
    if found == 0:
        print(new)
        print("bibtex: commit {} and {} with shared.py commit.".format(
            os.path.join(NOTES, note + ".md"), os.path.relpath(cache_path(project, doi), project)), file=sys.stderr)
    return found


def main(arguments=None):
    parser = argparse.ArgumentParser(description="The BibTeX entry of a paper from doi.org, cached in the project.")
    commands = parser.add_subparsers(dest="command")
    command = commands.add_parser("fetch", help="print the entry for a DOI or an arXiv id")
    command.add_argument("identifier", help="a DOI or an arXiv id")
    command.add_argument("--note", metavar="NAME", help="write the entry into literature/notes/NAME.md, keyed NAME")
    command.add_argument("--replace", action="store_true",
                         help="replace another entry the note holds (only when the user approves)")
    options = parser.parse_args(arguments)
    try:
        if options.command == "fetch":
            return fetch(options.identifier, options.note, options.replace)
        parser.print_help()
        return 2
    except (Refusal, worktrees.Refusal) as refusal:
        print("bibtex: {}".format(refusal), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
