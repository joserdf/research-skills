#!/usr/bin/env python3
"""Lint a folder of skills: frontmatter, names, descriptions and the files each skill names.

    python3 skill_lint.py <skills folder>

Each subfolder holding a SKILL.md is a skill. Failures (exit 1):

- SKILL.md does not open with a frontmatter block between two `---` lines;
- `name` is missing, not kebab-case, longer than 64 characters, or not the
  folder's name;
- `description` is missing, longer than 1024 characters, or holds < or >;
- a Markdown file of the skill names a file of a skill that does not exist.

Warnings (printed, exit 0): SKILL.md over 500 lines, a description with no
"use when" trigger, an unknown frontmatter key, and an orphaned file (named
by no file in the skills folder, by its name, its folder, a pattern such as
`paper-<lang>.tex`, or a Python import).

A path in backticks or in a Markdown link is checked when it starts with
`references/`, `scripts/` or `assets/`, or with a folder the skill has, or
names a skill as in `.agents/skills/harness/vault.py`. It resolves in the
skill's own folder, or in the skill named just before it, as in "the `experiment-report`
skill's `references/writing.md`"; a path that starts with ../ may be relative
to the file or to the skill's folder. Paths with placeholders (<name>, *, {})
are not checked. vendor/ folders are skipped: their text stays as upstream wrote
it.
"""

import os
import re
import sys

KNOWN_KEYS = ("name", "description", "license", "allowed-tools", "metadata", "compatibility", "when_to_use",
              "argument-hint", "disable-model-invocation", "user-invocable", "model", "context", "agent", "hooks",
              "version")
RESOURCE_DIRS = ("references", "scripts", "assets")
SKIPPED_DIRS = ("vendor", "__pycache__", ".git", "node_modules")
NOT_ORPHANS = ("SKILL.md", "LICENSE", "LICENSE.txt", "NOTICE", "NOTICE.md", "README.md", "__init__.py", ".gitignore")
NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
TRIGGER = re.compile(r"\b(use (it |this |this skill )?(when|whenever|for|before|after)|trigger)", re.I)
TICKED = re.compile(r"`([^`\s]+)`")
LINKED = re.compile(r"\]\(([^)\s]+)\)")
NAMED_SKILL = re.compile(r"(?:`([a-z0-9-]+)`|\b([a-z0-9-]+))\s+skill's")
SKILL_AFTER = re.compile(r"^\s+(?:of|in) the (?:`([a-z0-9-]+)`|([a-z0-9-]+)) skill\b")
PLACEHOLDER = re.compile(r"[<>*{}$]|\.\.\.")
PATTERN = re.compile(r"[\w./-]*(?:<[\w-]+>|\{[^}\s]*\})[\w./<>{}-]*\.\w+")
LINES = 500
TEXT = (".md", ".py", ".sh", ".txt", ".yaml", ".yml", ".json", ".toml", ".tex", ".sty", ".cls", ".js", ".ini")


def read(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        return handle.read()


def frontmatter(text):
    """The frontmatter's keys and values, or None when SKILL.md has no frontmatter block."""
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        return None
    try:
        end = next(number for number in range(1, len(lines)) if lines[number].strip() == "---")
    except StopIteration:
        return None
    found, key = {}, None
    for line in lines[1:end]:
        match = re.match(r"^([A-Za-z][\w-]*):\s*(.*)$", line)
        if match:
            key = match.group(1)
            found[key] = match.group(2).strip()
        elif key and (line.startswith(" ") or line.startswith("\t")):
            found[key] = (found[key] + " " + line.strip()).strip()
    for key, value in found.items():
        if value[:1] in (">", "|"):
            value = value[1:].lstrip("-+").strip()
        if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        found[key] = value
    return found


def skills_in(root):
    return sorted(name for name in os.listdir(root)
                  if name not in SKIPPED_DIRS and os.path.isfile(os.path.join(root, name, "SKILL.md")))


def files_of(folder):
    for here, dirs, files in os.walk(folder):
        dirs[:] = sorted(name for name in dirs if name not in SKIPPED_DIRS)
        for name in sorted(files):
            yield os.path.join(here, name)


def clean(token):
    token = token.split("#")[0].rstrip(".,;:)")
    token = re.sub(r":\d+(-\d+)?$", "", token)
    return token[2:] if token.startswith("./") else token


def named_skill(before, folders, after=""):
    """The skill a path belongs to by the text around it, or None: "`x` of the `voice` skill" right after
    the path, else the skill named last ("the `experiment-report` skill's") in the sentence that leads to it."""
    following = SKILL_AFTER.match(after)
    if following and (following.group(1) or following.group(2)) in folders:
        return following.group(1) or following.group(2)
    sentence = re.split(r"[.!?]\s", before)[-1]
    names = [one or two for one, two in NAMED_SKILL.findall(sentence)]
    names = [name for name in names if name in folders]
    return names[-1] if names else None


def target(root, skill, folders, token, before, here, after=""):
    """Where a path named in a skill's text should be, or None when it is not a path of a skill."""
    if PLACEHOLDER.search(token) or "://" in token or token.startswith(("/", "~", "-")) or "/" not in token.rstrip("/"):
        return None
    if token.startswith("../"):
        bases = (here, os.path.join(root, skill))
        inside = [os.path.normpath(os.path.join(base, token)) for base in bases]
        inside = [path for path in inside if path.startswith(root + os.sep)]
        return next((path for path in inside if os.path.exists(path)), inside[0] if inside else None)
    marker = re.search(r"(?:^|/)skills/([a-z0-9-]+)/(.+)$", token)
    if marker:
        return os.path.join(root, marker.group(1), marker.group(2))
    owner = named_skill(before, folders, after) or skill
    first = token.split("/")[0]
    if first in RESOURCE_DIRS or (first and os.path.isdir(os.path.join(root, owner, first))):
        return os.path.join(root, owner, token)
    return None


def references(root, skill, folders, path):
    """(line number, token) for each path of a skill this file names that does not exist."""
    missing = []
    lines = read(path).split("\n")
    for number, line in enumerate(lines, 1):
        for pattern in (TICKED, LINKED):
            for match in pattern.finditer(line):
                if line.lstrip().startswith("|"):
                    before = line[:match.start()].split("|")[-1]
                else:
                    before = " ".join(lines[max(0, number - 4):number - 1] + [line[:match.start()]])
                token = clean(match.group(1))
                wanted = target(root, skill, folders, token, before, os.path.dirname(path), line[match.end():])
                if wanted and not os.path.exists(wanted):
                    missing.append((number, token))
    return missing


def mentioned(path, skill_folder, corpus, patterns, imports):
    name = os.path.basename(path)
    relative = os.path.relpath(path, skill_folder).replace(os.sep, "/")
    if name in corpus.get_others(path):
        return True
    folder = os.path.dirname(relative)
    while folder:
        if folder in corpus.get_others(path):
            return True
        folder = os.path.dirname(folder)
    if any(pattern.match(name) for pattern in patterns):
        return True
    stem = os.path.splitext(name)[0]
    return name.endswith(".py") and stem in imports


class Corpus(object):
    """Every text file of the skills folder, to ask whether a name appears outside a given file."""

    def __init__(self, root):
        self.texts = {}
        for skill in skills_in(root):
            for path in files_of(os.path.join(root, skill)):
                if path.endswith(TEXT):
                    self.texts[path] = read(path)
        self.whole = "\n".join(self.texts.values())

    def get_others(self, path):
        own = self.texts.get(path)
        return self.whole.replace(own, "", 1) if own else self.whole


def patterns_in(text):
    compiled = []
    for found in set(PATTERN.findall(text)):
        base = found.rsplit("/", 1)[-1]
        parts = re.split(r"<[\w-]+>|\{[^}\s]*\}", base)
        compiled.append(re.compile("^" + r"[\w.-]+".join(re.escape(part) for part in parts) + "$"))
    return compiled


def imports_in(texts):
    names = set()
    for path, text in texts.items():
        if path.endswith(".py"):
            for line in re.findall(r"^\s*(?:from\s+\S+\s+import\s+.+|import\s+.+|from\s+\S+)", text, re.M):
                names.update(re.findall(r"[A-Za-z_]\w*", line))
    return names


def lint(root):
    """(failures, warnings), each a list of "path: problem" strings."""
    root = os.path.realpath(root)
    failures, warnings = [], []
    skills = skills_in(root)
    folders = [name for name in os.listdir(root) if os.path.isdir(os.path.join(root, name))]
    corpus = Corpus(root)
    patterns = patterns_in(corpus.whole)
    imports = imports_in(corpus.texts)
    for skill in skills:
        folder = os.path.join(root, skill)
        where = os.path.join(skill, "SKILL.md")
        text = read(os.path.join(folder, "SKILL.md"))
        meta = frontmatter(text)
        if meta is None:
            failures.append("{}: no frontmatter block between two --- lines at the top".format(where))
            meta = {}
        else:
            name, description = meta.get("name", ""), meta.get("description", "")
            if not name:
                failures.append("{}: no name".format(where))
            elif not NAME.match(name) or len(name) > 64:
                failures.append("{}: name {!r} is not kebab-case of at most 64 characters".format(where, name))
            elif name != skill:
                failures.append("{}: name {!r} is not the folder's name {!r}".format(where, name, skill))
            if not description:
                failures.append("{}: no description".format(where))
            else:
                if len(description) > 1024:
                    failures.append("{}: description has {} characters (at most 1024)".format(where, len(description)))
                if "<" in description or ">" in description:
                    failures.append("{}: description holds < or >".format(where))
                if not TRIGGER.search(description):
                    warnings.append("{}: description says nothing of when to use the skill".format(where))
            for key in meta:
                if key not in KNOWN_KEYS:
                    warnings.append("{}: unknown frontmatter key {!r}".format(where, key))
        count = text.count("\n") + 1
        if count > LINES:
            warnings.append("{}: {} lines (keep it at most {}; move detail to references/)".format(where, count, LINES))
        for path in files_of(folder):
            relative = os.path.relpath(path, root)
            if path.endswith(".md"):
                for number, token in references(root, skill, folders, path):
                    failures.append("{}:{}: names {} which does not exist".format(relative, number, token))
            name = os.path.basename(path)
            if name in NOT_ORPHANS or name.startswith(("LICENSE", "NOTICE")):
                continue
            if not mentioned(path, folder, corpus, patterns, imports):
                warnings.append("{}: no file of the skills folder names it".format(relative))
    return failures, warnings


def main(arguments):
    if len(arguments) != 1 or arguments[0] in ("-h", "--help"):
        asked = arguments[:1] in (["-h"], ["--help"])
        print((__doc__ or "").strip(), file=sys.stdout if asked else sys.stderr)
        return 0 if asked else 2
    root = arguments[0]
    if not os.path.isdir(root) or not skills_in(root):
        print("{} holds no skill (a subfolder with a SKILL.md).".format(root), file=sys.stderr)
        return 2
    failures, warnings = lint(root)
    for line in failures:
        print("FAIL " + line)
    for line in warnings:
        print("warn " + line)
    print("{} skills, {} failures, {} warnings".format(len(skills_in(root)), len(failures), len(warnings)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
