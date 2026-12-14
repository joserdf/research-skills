#!/usr/bin/env python3
"""Find and check the author's voice profiles.

    python3 <skill folder>/scripts/voice.py find LANG [--project DIR]
    python3 <skill folder>/scripts/voice.py check FILE

A profile is a Markdown file per language (`en`, `pt`). The project's
`.agents/voice/LANG.md` overrides the global
`~/.config/research-skills/voice/LANG.md` (or `$XDG_CONFIG_HOME/...`).

`find` prints the path of the profile in use and where it comes from, and
exits 1 when there is none. It looks for `.agents/` in DIR (default: the
current folder) and its parents, so that it works from inside an experiment's
worktree. `check` lists what is missing in a profile, and exits 1 when
something is.

Standard library only, so it runs on Python 3.6.
"""

import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(os.path.dirname(HERE), "assets", "profile.md")
LANGUAGES = ["en", "pt"]
APPROVED = re.compile(r"^\*\*Approved:\*\* (\d{4}-\d{2}-\d{2})\s*$", flags=re.MULTILINE)
SECTION = re.compile(r"^## (.+?)\s*$", flags=re.MULTILINE)
COMMENT = re.compile(r"<!--.*?-->", flags=re.DOTALL)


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


def find(language, start):
    """The profile in use for a language, as (path, origin), or None."""
    project = project_folder(start)
    for folder, origin in ((project, "project"), (global_folder(), "global")):
        if folder and os.path.isfile(os.path.join(folder, language + ".md")):
            return os.path.join(folder, language + ".md"), origin
    return None


def sections(text):
    """Each section's name and its text without comments."""
    found = list(SECTION.finditer(text))
    result = []
    for index, match in enumerate(found):
        end = found[index + 1].start() if index + 1 < len(found) else len(text)
        result.append((match.group(1), COMMENT.sub("", text[match.end():end]).strip()))
    return result


def problems(text):
    with open(TEMPLATE, encoding="utf-8") as handle:
        wanted = [name for name, _ in sections(handle.read())]
    found = []
    if not text.startswith("# Voice: ") or text.startswith("# Voice: LANGUAGE"):
        found.append("The first line must be '# Voice: <language>'.")
    if not APPROVED.search(text):
        found.append("The profile is not approved: the line '**Approved:** YYYY-MM-DD' is missing. "
                     "Show the profile to the author and set the date when they approve it.")
    present = dict(sections(text))
    for name in wanted:
        if name not in present:
            found.append("Section '## {}' is missing.".format(name))
        elif name != "Do not change" and not present[name]:
            found.append("Section '## {}' is empty.".format(name))
    return found


def main():
    parser = argparse.ArgumentParser(description="Find and check voice profiles.")
    commands = parser.add_subparsers(dest="command")
    finding = commands.add_parser("find", help="print the profile in use for a language")
    finding.add_argument("language", choices=LANGUAGES)
    finding.add_argument("--project", default=".", help="folder to look for .agents/ from")
    checking = commands.add_parser("check", help="list what is missing in a profile")
    checking.add_argument("file")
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
    parser.print_help(sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
