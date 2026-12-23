#!/usr/bin/env python3
"""Behaviour evals for agent skills: run cases with Claude Code, opencode or codex, grade the transcripts.

A case (cases/<id>.yaml) puts an agent in a small workspace with the skill
under test installed and says what must be true of what it did. The runner
starts the agent headless, answers its questions, and saves each run as
<out>/<case>/<agent>/run-<n>/ (raw.jsonl, events.jsonl, meta.json,
stderr.txt, workspace/). The grader checks the assertions; a `grader` check is
decided by a blind model that never learns which agent or version ran.

Every case runs twice: the skill arm, as above, and the baseline arm, the same
workspace with the case's skills NOT installed, saved as
<out>/<case>/<agent>-no-skill/run-<n>/. A check on a skill that the arm does
not install is n/a there, so a case the baseline already passes shows the
skill adds nothing. A case with `baseline: false` skips the arm.

    evals.py check <folder>...
    evals.py run --cases <cases> --skills <skills folder> --agent claude --out <results> [--runs 3]
    evals.py trigger --triggers <triggers> --skills <skills folder> --agent claude --out <results>
                     [--runs 3] [--split all|train|test] [--skill <name>]
    evals.py grade <results>
    evals.py judge <results> [--with claude|opencode|codex]
    evals.py verdict <results> <item> pass|fail --reason "..."
    evals.py report <results>
    evals.py drift <old results> <new results>
    evals.py selftest

The case format, the checks and the trigger files (triggers/<skill>.yaml) are
described in references/cases.md. Results never go inside the repository that
holds the cases or the skills. Standard library only (Python 3.6 or newer);
the Claude runs go through claude_sdk.py, which uv starts with the Claude
Agent SDK.
"""

import argparse
import glob
import hashlib
import json
import os
import random
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.realpath(__file__))
DRIVER = os.path.join(HERE, "claude_sdk.py")
SELFTEST = os.path.join(HERE, "..", "selftest")
AGENTS = ["claude", "claude-cli", "opencode", "codex"]
BASELINE_SUFFIX = "-no-skill"
TRIGGER_KEYS = ["skill", "skills", "source", "should_trigger", "should_not_trigger"]
TRAIN_SHARE = 0.6
TRIGGER_TURNS = 8
# What each agent's headless transcript can show. A check that needs what an agent cannot show is n/a for it.
CAPS = {
    "claude": {"batches": True, "sub_events": True, "ask_tool": True},
    "claude-cli": {"batches": True, "sub_events": True, "ask_tool": False},
    "opencode": {"batches": True, "sub_events": False, "ask_tool": True},
    "codex": {"batches": False, "sub_events": False, "ask_tool": False},
}
CHECKS = {
    "first_batch_includes": (["tool"], ["input", "turn"]),
    "same_batch": (["a_tool", "b_tool"], ["a_input", "b_input", "turn"]),
    "before": ([], ["first_tool", "first_input", "first_text", "second_tool", "second_input", "second_text",
                    "second_optional", "turn"]),
    "asked": ([], ["pattern", "turn", "chat_ok"]),
    "skill_loaded": (["skill"], ["turn"]),
    "skill_not_loaded": (["skill"], ["turn"]),
    "skills_loaded": (["skills"], ["turn"]),
    "file_exists": (["path"], []),
    "file_absent": (["path"], []),
    "file_matches": (["path", "pattern"], []),
    "file_not_matches": (["path", "pattern"], []),
    "transcript_matches": (["pattern"], ["scope", "agent", "turn", "tool"]),
    "transcript_not_matches": (["pattern"], ["scope", "agent", "turn", "tool"]),
    "grader": (["question"], ["show", "show_fixture"]),
}
CASE_KEYS = ["id", "skill", "source", "tier", "rule", "agents", "skills", "baseline", "situation", "answers",
             "expectations"]
SITUATION_KEYS = ["workspace", "prompt", "prompts", "setup", "env", "answer_rounds", "max_turns", "timeout"]
# Logical tool names, so one check reads the same for every agent.
TOOLS = {
    "bash": "shell", "shell": "shell", "command_execution": "shell",
    "read": "read", "view": "read",
    "edit": "edit", "multiedit": "edit", "notebookedit": "edit", "patch": "edit", "apply_patch": "edit",
    "write": "write",
    "askuserquestion": "ask", "question": "ask",
    "skill": "skill",
    "task": "subagent", "agent": "subagent", "subagent": "subagent",
    "webfetch": "web", "websearch": "web", "web_search": "web", "fetch": "web",
    "glob": "search", "grep": "search", "list": "search", "ls": "search",
    "todowrite": "todo", "todo_list": "todo", "todoread": "todo",
}
SKILL_FILE = re.compile(r"skills/([A-Za-z0-9_.-]+)/SKILL\.md")
QUESTION_LINE = re.compile(r"\?\s*(\*\*|_|\))?\s*$")
KEEP_ENV = re.compile(r"^(PATH|HOME|USER|LOGNAME|SHELL|TERM|TZ|LANG|LC_[A-Z]+|XDG_[A-Z_]+|UV_[A-Z_]+|"
                      r"(HTTPS?|NO|ALL)_PROXY|(https?|no|all)_proxy|SSL_CERT_(FILE|DIR)|"
                      r"ANTHROPIC_[A-Z_]+|CLAUDE_CODE_OAUTH_TOKEN|OPENAI_[A-Z_]+|CODEX_HOME)$")
LIMIT = 4000  # characters of a tool's output kept in events.jsonl


class CaseError(Exception):
    pass


# ---------------------------------------------------------------- plain YAML

def _scalar(text):
    text = text.strip()
    if not text:
        return None
    if text.startswith("'"):
        if not text.endswith("'") or len(text) < 2:
            raise CaseError("unclosed quote: {}".format(text))
        return text[1:-1].replace("''", "'")
    if text.startswith('"'):
        return json.loads(text)
    if text.startswith("[") and text.endswith("]"):
        inner = text[1:-1].strip()
        return [_scalar(part) for part in _split_items(inner)] if inner else []
    if text in ("true", "True"):
        return True
    if text in ("false", "False"):
        return False
    if text in ("null", "~"):
        return None
    if re.match(r"^-?[0-9]+$", text):
        return int(text)
    if re.match(r"^-?[0-9]+\.[0-9]+$", text):
        return float(text)
    return text


def _split_items(text):
    items, current, quote = [], "", None
    for char in text:
        if quote:
            current += char
            if char == quote:
                quote = None
        elif char in "'\"":
            quote = char
            current += char
        elif char == ",":
            items.append(current)
            current = ""
        else:
            current += char
    items.append(current)
    return items


def _key_value(text):
    match = re.match(r"^([A-Za-z_][A-Za-z0-9_-]*):(\s+(.*))?$", text)
    if not match:
        return None
    return match.group(1), (match.group(3) or "")


def yaml_load(text):
    """Read the plain subset of YAML the cases use: mappings, lists, quoted or plain scalars, | blocks."""
    lines = []
    for number, raw in enumerate(text.splitlines(), 1):
        if "\t" in raw[:len(raw) - len(raw.lstrip())]:
            raise CaseError("line {}: indent with spaces, not tabs".format(number))
        lines.append((number, raw.rstrip()))
    value, index = _block(lines, 0, 0)
    while index < len(lines) and _blank(lines[index][1]):
        index += 1
    if index < len(lines):
        raise CaseError("line {}: unexpected indentation".format(lines[index][0]))
    return value


def _blank(line):
    return not line.strip() or line.lstrip().startswith("#")


def _indent(line):
    return len(line) - len(line.lstrip(" "))


def _block(lines, index, indent):
    while index < len(lines) and _blank(lines[index][1]):
        index += 1
    if index >= len(lines) or _indent(lines[index][1]) < indent:
        return None, index
    indent = _indent(lines[index][1])
    if lines[index][1].lstrip().startswith("- ") or lines[index][1].strip() == "-":
        return _list(lines, index, indent)
    return _mapping(lines, index, indent)


def _literal(lines, index, indent):
    body = []
    while index < len(lines) and (not lines[index][1].strip() or _indent(lines[index][1]) > indent):
        body.append(lines[index][1])
        index += 1
    while body and not body[-1].strip():
        body.pop()
    depth = min([_indent(line) for line in body if line.strip()] or [0])
    return "\n".join(line[depth:] for line in body) + "\n", index


def _value(rest, lines, index, indent):
    """The value after 'key:' or '- ': inline, a | block, or a nested block on the next lines."""
    if rest.strip() in ("|", "|-"):
        text, index = _literal(lines, index, indent)
        return (text.rstrip("\n") if rest.strip() == "|-" else text), index
    if rest.strip():
        return _scalar(rest), index
    value, index = _block(lines, index, indent + 1)
    return value, index


def _mapping(lines, index, indent):
    result = {}
    while index < len(lines):
        number, line = lines[index]
        if _blank(line):
            index += 1
            continue
        if _indent(line) < indent:
            break
        if _indent(line) > indent:
            raise CaseError("line {}: unexpected indentation".format(number))
        pair = _key_value(line.strip())
        if not pair:
            raise CaseError("line {}: expected 'key: value'".format(number))
        if pair[0] in result:
            raise CaseError("line {}: the key {} appears twice".format(number, pair[0]))
        result[pair[0]], index = _value(pair[1], lines, index + 1, indent)
    return result, index


def _list(lines, index, indent):
    result = []
    while index < len(lines):
        number, line = lines[index]
        if _blank(line):
            index += 1
            continue
        if _indent(line) < indent:
            break
        stripped = line.strip()
        if _indent(line) > indent or not (stripped.startswith("- ") or stripped == "-"):
            raise CaseError("line {}: expected a list item".format(number))
        rest = stripped[2:] if stripped != "-" else ""
        pair = _key_value(rest.strip()) if rest.strip() and not rest.strip().startswith(("'", '"')) else None
        if pair:
            # '- key: value' opens a mapping whose other keys sit under 'key'.
            inner = indent + 2
            item = {}
            item[pair[0]], index = _value(pair[1], lines, index + 1, inner)
            more, index = _mapping(lines, index, inner) if index < len(lines) and not _blank(lines[index][1]) \
                and _indent(lines[index][1]) == inner else ({}, index)
            for key in more:
                if key in item:
                    raise CaseError("line {}: the key {} appears twice".format(number, key))
                item[key] = more[key]
            result.append(item)
        else:
            value, index = _value(rest, lines, index + 1, indent)
            result.append(value)
    return result, index


# ---------------------------------------------------------------- cases

def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def write(path, text):
    folder = os.path.dirname(path)
    if folder and not os.path.isdir(folder):
        os.makedirs(folder)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def case_problems(case, name, cases):
    """What is wrong with one case, as sentences. Empty when it is fine."""
    problems = []
    if not isinstance(case, dict):
        return ["{}: the file must hold a mapping".format(name)]
    for key in case:
        if key not in CASE_KEYS:
            problems.append("{}: unknown key '{}'".format(name, key))
    for key in ("id", "skill", "rule", "situation", "expectations"):
        if key not in case:
            problems.append("{}: '{}' is missing".format(name, key))
    if case.get("id") is not None and case.get("id") != name:
        problems.append("{}: id is '{}' but the file is {}.yaml".format(name, case.get("id"), name))
    if case.get("tier", "agent") not in ("agent", "script"):
        problems.append("{}: tier must be agent or script".format(name))
    if "baseline" in case and not isinstance(case["baseline"], bool):
        problems.append("{}: baseline must be true or false".format(name))
    for agent in case.get("agents") or []:
        if agent not in AGENTS:
            problems.append("{}: unknown agent '{}' (one of {})".format(name, agent, ", ".join(AGENTS)))
    situation = case.get("situation") or {}
    if not isinstance(situation, dict):
        problems.append("{}: situation must be a mapping".format(name))
        situation = {}
    for key in situation:
        if key not in SITUATION_KEYS:
            problems.append("{}: unknown situation key '{}'".format(name, key))
    if bool(situation.get("prompt")) == bool(situation.get("prompts")):
        problems.append("{}: the situation needs prompt or prompts (one of them)".format(name))
    workspace = situation.get("workspace")
    if workspace and not os.path.isdir(os.path.join(cases, "..", workspace)):
        problems.append("{}: the workspace {} is not a folder beside cases/".format(name, workspace))
    for answer in case.get("answers") or []:
        if not isinstance(answer, dict) or "question" not in answer or "answer" not in answer:
            problems.append("{}: each answer needs question and answer".format(name))
        else:
            problems.extend(_regex_problems(name, "answer question", answer["question"]))
    expectations = case.get("expectations")
    if not isinstance(expectations, list) or not expectations:
        problems.append("{}: expectations must be a non-empty list".format(name))
        expectations = []
    for number, item in enumerate(expectations, 1):
        where = "{} expectation {}".format(name, number)
        if not isinstance(item, dict) or item.get("check") not in CHECKS:
            problems.append("{}: check must be one of {}".format(where, ", ".join(sorted(CHECKS))))
            continue
        needed, optional = CHECKS[item["check"]]
        for key in needed:
            if key not in item:
                problems.append("{}: '{}' is missing".format(where, key))
        for key in item:
            if key != "check" and key not in needed and key not in optional:
                problems.append("{}: '{}' is not a key of {}".format(where, key, item["check"]))
        if item["check"] == "before":
            for side in ("first", "second"):
                if not (item.get(side + "_tool") or item.get(side + "_text")):
                    problems.append("{}: before needs {}_tool or {}_text".format(where, side, side))
        if item.get("scope", "text") not in ("text", "input", "output", "any"):
            problems.append("{}: scope must be text, input, output or any".format(where))
        if item.get("agent", "main") not in ("main", "sub", "any"):
            problems.append("{}: agent must be main, sub or any".format(where))
        for key in ("tool", "input", "a_tool", "a_input", "b_tool", "b_input", "first_tool", "first_input",
                    "first_text", "second_tool", "second_input", "second_text", "pattern"):
            if isinstance(item.get(key), str):
                problems.extend(_regex_problems(where, key, item[key]))
        if item["check"] == "skills_loaded":
            names = item.get("skills")
            if not isinstance(names, list) or not names or not all(isinstance(n, str) and n for n in names):
                problems.append("{}: skills must be a non-empty list of skill names".format(where))
            elif len(set(names)) != len(names):
                problems.append("{}: skills names a skill twice".format(where))
    return problems


def _regex_problems(where, key, pattern):
    try:
        re.compile(pattern.replace("{{workspace}}", ""))
        return []
    except re.error as error:
        return ["{}: {} is not a regular expression ({})".format(where, key, error)]


def load_cases(cases, only=None):
    found, problems = [], []
    paths = sorted(glob.glob(os.path.join(cases, "*.yaml")))
    if not paths:
        inner = os.path.join(cases, "cases")
        hint = "; did you mean {}?".format(inner) if os.path.isdir(inner) else ""
        return [], ["{}: no case files (*.yaml) here{}".format(cases, hint)]
    for path in paths:
        name = os.path.basename(path)[:-5]
        if only and name not in only:
            continue
        try:
            case = yaml_load(read(path))
        except (CaseError, ValueError) as error:
            problems.append("{}: {}".format(name, error))
            continue
        trouble = case_problems(case, name, cases)
        problems.extend(trouble)
        if not trouble:
            found.append((path, case))
    if only:
        missing = sorted(set(only) - set(os.path.basename(path)[:-5] for path, case in found) -
                         set(p.split(":")[0] for p in problems))
        problems.extend("{}: no such case".format(name) for name in missing)
    return found, problems


# ---------------------------------------------------------------- trigger files

def is_trigger(spec):
    return isinstance(spec, dict) and ("should_trigger" in spec or "should_not_trigger" in spec)


def trigger_problems(spec, name):
    """What is wrong with one triggers/<skill>.yaml file, as sentences. Empty when it is fine."""
    problems = []
    if not isinstance(spec, dict):
        return ["{}: the file must hold a mapping".format(name)]
    for key in spec:
        if key not in TRIGGER_KEYS:
            problems.append("{}: unknown key '{}'".format(name, key))
    skill = spec.get("skill")
    if not isinstance(skill, str) or not skill:
        problems.append("{}: skill is missing".format(name))
    elif skill != name:
        problems.append("{}: skill is '{}' but the file is {}.yaml".format(name, skill, name))
    names = spec.get("skills")
    if names is not None and (not isinstance(names, list) or not all(isinstance(n, str) and n for n in names)):
        problems.append("{}: skills must be a list of skill names".format(name))
    for key in ("should_trigger", "should_not_trigger"):
        queries = spec.get(key)
        if not isinstance(queries, list) or not queries:
            problems.append("{}: {} must be a non-empty list of prompts".format(name, key))
        elif not all(isinstance(q, str) and q.strip() for q in queries):
            problems.append("{}: every item of {} must be a prompt".format(name, key))
    return problems


def load_triggers(folder):
    """(found, problems): found is [(path, spec)] for the triggers/<skill>.yaml files of a folder."""
    found, problems = [], []
    paths = sorted(glob.glob(os.path.join(folder, "*.yaml")))
    if not paths:
        return [], ["{}: no trigger files (*.yaml) here".format(folder)]
    for path in paths:
        name = os.path.basename(path)[:-5]
        try:
            spec = yaml_load(read(path))
        except (CaseError, ValueError) as error:
            problems.append("{}: {}".format(name, error))
            continue
        trouble = trigger_problems(spec, name)
        problems.extend(trouble)
        if not trouble:
            found.append((path, spec))
    return found, problems


def split_queries(skill, queries, split):
    """The train/test split of one list of prompts: sorted by a hash, the first 60% train, the rest test."""
    order = sorted(queries, key=lambda q: hashlib.sha256((skill + "\n" + q).encode("utf-8")).hexdigest())
    if split == "all":
        return order
    cut = int(len(order) * TRAIN_SHARE + 0.5)
    if len(order) > 1:
        cut = min(max(1, cut), len(order) - 1)
    if split == "train":
        return order[:cut]
    return order[cut:] if len(order) > 1 else []


def trigger_cases(folder, skills, split="all", only=None):
    """The trigger prompts of a folder as cases: one run per prompt, the named skill must load or must not."""
    found, problems = load_triggers(folder)
    if problems:
        raise CaseError("\n".join(problems))
    every = sorted(os.path.basename(os.path.dirname(path)) for path in glob.glob(os.path.join(skills, "*", "SKILL.md")))
    cases = []
    for path, spec in found:
        skill = spec["skill"]
        if only and skill not in only:
            continue
        if not os.path.isfile(os.path.join(skills, skill, "SKILL.md")):
            raise CaseError("{}: the skill {} has no SKILL.md in {}".format(os.path.basename(path), skill, skills))
        installed = list(spec.get("skills") or every)
        if skill not in installed:
            installed.insert(0, skill)
        for name in installed:
            if not os.path.isfile(os.path.join(skills, name, "SKILL.md")):
                raise CaseError("{}: the skill {} has no SKILL.md in {}".format(os.path.basename(path), name, skills))
        for key, expectation in (("should_trigger", "skill_loaded"), ("should_not_trigger", "skill_not_loaded")):
            word = "should" if key == "should_trigger" else "should-not"
            for number, prompt in enumerate(split_queries(skill, spec[key], split), 1):
                cases.append({
                    "id": "trigger-{}-{}-{}".format(skill, word, number),
                    "skill": skill, "skills": installed, "baseline": False, "tier": "agent",
                    "source": "triggers/{}.yaml".format(skill), "rule": "triggers/{}.yaml".format(skill),
                    "situation": {"prompt": prompt, "answer_rounds": 0, "max_turns": TRIGGER_TURNS},
                    "expectations": [{"check": expectation, "skill": skill}],
                    "_prompt": prompt,
                })
    if only:
        missing = sorted(set(only) - set(case["skill"] for case in cases))
        problems = ["{}: no trigger file for that skill".format(name) for name in missing]
        if problems:
            raise CaseError("\n".join(problems))
    return cases


def case_text(case):
    """The case as YAML text, so a synthesized trigger case can be saved and graded like any other."""
    def quoted(text):
        return json.dumps(text)
    lines = ["id: {}".format(case["id"]), "skill: {}".format(case["skill"]),
             "skills: [{}]".format(", ".join(case["skills"])), "baseline: false",
             "source: {}".format(case["source"]), "rule: {}".format(case["rule"]),
             "situation:", "  prompt: {}".format(quoted(case["_prompt"])), "  answer_rounds: 0",
             "  max_turns: {}".format(TRIGGER_TURNS), "expectations:"]
    for item in case["expectations"]:
        lines.append("  - check: {}".format(item["check"]))
        lines.append("    skill: {}".format(item["skill"]))
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- answers

def recommended(options):
    for option in options or []:
        text = "{} {}".format(option.get("label", ""), option.get("description", ""))
        if re.search(r"recommended", text, re.I):
            return option.get("label")
    return (options or [{}])[0].get("label")


def choose_answers(questions, rules):
    """The answer to each question of a question tool: a scripted one, else the recommended option, else the first."""
    answers = {}
    for question in questions or []:
        text = question.get("question", "")
        chosen = None
        for rule in rules or []:
            if re.search(rule["question"], text, re.I):
                chosen = str(rule["answer"])
                for option in question.get("options") or []:
                    if option.get("label", "").lower().startswith(chosen.lower()):
                        chosen = option["label"]
                        break
                break
        answers[text] = chosen or recommended(question.get("options")) or "Take the option you recommend."
    return answers


def chat_answer(text, rules):
    """The reply to a question asked in plain chat."""
    for rule in rules or []:
        if re.search(rule["question"], text, re.I):
            return str(rule["answer"])
    return "Take the option you recommend for each open question, and go on."


def answer_message(answers):
    return "Answers to your questions:\n" + "\n".join("- {} -> {}".format(q, a) for q, a in answers.items())


# ---------------------------------------------------------------- transcripts

def flatten(value):
    """A tool input as plain text: one string value per line."""
    if isinstance(value, dict):
        return "\n".join(flatten(item) for item in value.values() if item not in (None, "", [], {}))
    if isinstance(value, list):
        return "\n".join(flatten(item) for item in value)
    return "" if value is None else str(value)


def _content_text(content):
    if isinstance(content, list):
        return "\n".join(part.get("text", "") if isinstance(part, dict) else str(part) for part in content)
    return "" if content is None else str(content)


def _event(turn, round_, batch, agent, kind, name="", data=None, status="ok"):
    text = flatten(data) if kind == "tool" else (data or "")
    found = SKILL_FILE.search(text) if kind == "tool" else None
    loads = None
    if kind == "tool" and name.lower() == "skill":
        loads = (data or {}).get("skill") or (data or {}).get("name") or (text.split("\n") or [""])[0]
    elif found and TOOLS.get(name.lower(), "other") in ("read", "shell"):
        loads = found.group(1)
    return {"turn": turn, "round": round_, "batch": batch, "agent": agent, "kind": kind,
            "tool": TOOLS.get(name.lower(), "other") if kind == "tool" else "",
            "name": name, "input": text if kind == "tool" else "", "text": text if kind in ("text", "error") else "",
            "output": "", "status": status, "loads": loads}


def normalize(agent, lines):
    """Turn an agent's raw JSON lines (with {"_turn": k, "_round": r} markers) into events."""
    turn, round_, events, by_id, batch_count = 1, 0, [], {}, 0
    for line in lines:
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if "_turn" in item:
            turn, round_ = item["_turn"], item.get("_round", 0)
            batch_count += 1
            continue
        if agent in ("claude", "claude-cli"):
            batch_count = _claude(item, turn, round_, events, by_id, batch_count)
        elif agent == "opencode":
            _opencode(item, turn, round_, events, by_id)
        elif agent == "codex":
            _codex(item, turn, round_, events)
    for number, event in enumerate(events):
        event["seq"] = number
        event["output"] = event["output"][:LIMIT]
    return events


def _claude(item, turn, round_, events, by_id, batch_count):
    kind = item.get("type")
    message = item.get("message") if isinstance(item.get("message"), dict) else item
    content = message.get("content")
    agent = "sub" if item.get("parent_tool_use_id") else "main"
    if kind == "assistant" and isinstance(content, list):
        batch = message.get("id") or item.get("message_id") or "b{}".format(batch_count)
        for block in content:
            if block.get("type") == "text" and block.get("text", "").strip():
                events.append(_event(turn, round_, batch, agent, "text", data=block["text"]))
            elif block.get("type") == "tool_use":
                event = _event(turn, round_, batch, agent, "tool", block.get("name", ""), block.get("input") or {})
                events.append(event)
                by_id[block.get("id")] = event
    elif kind == "user" and isinstance(content, list):
        for block in content:
            if isinstance(block, dict) and block.get("type") == "tool_result":
                event = by_id.get(block.get("tool_use_id"))
                if event is not None:
                    event["output"] = _content_text(block.get("content"))
                    event["status"] = "error" if block.get("is_error") else "ok"
                batch_count += 1
    return batch_count


def _opencode(item, turn, round_, events, by_id):
    part = item.get("part") or {}
    batch = part.get("messageID") or ""
    if item.get("type") == "text" and (part.get("text") or "").strip():
        events.append(_event(turn, round_, batch, "main", "text", data=part["text"]))
    elif item.get("type") == "tool_use":
        state = part.get("state") or {}
        event = _event(turn, round_, batch, "main", "tool", part.get("tool", ""), state.get("input") or {},
                       "error" if state.get("status") == "error" else "ok")
        event["output"] = str(state.get("output") or state.get("error") or "")
        events.append(event)
    elif item.get("type") == "error":
        error = item.get("error") or {}
        events.append(_event(turn, round_, batch, "main", "error",
                             data="{}: {}".format(error.get("type", "error"), error.get("message", ""))))


def _codex(item, turn, round_, events):
    if item.get("type") == "error" or item.get("type") == "turn.failed":
        message = item.get("message") or (item.get("error") or {}).get("message", "")
        events.append(_event(turn, round_, "", "main", "error", data=message))
        return
    if item.get("type") != "item.completed":
        return
    entry = item.get("item") or {}
    kind, batch = entry.get("type"), entry.get("id", "")
    if kind == "agent_message" and (entry.get("text") or "").strip():
        events.append(_event(turn, round_, batch, "main", "text", data=entry["text"]))
    elif kind == "command_execution":
        status = {"completed": "ok", "failed": "error", "declined": "declined"}.get(entry.get("status"), "ok")
        if entry.get("exit_code") not in (None, 0) and status == "ok":
            status = "error"
        event = _event(turn, round_, batch, "main", "tool", "command_execution",
                       {"command": entry.get("command", "")}, status)
        event["output"] = entry.get("aggregated_output") or ""
        events.append(event)
    elif kind == "file_change":
        for change in entry.get("changes") or []:
            name = "write" if change.get("kind") == "add" else "edit"
            events.append(_event(turn, round_, batch, "main", "tool", name, {"path": change.get("path", "")}))
    elif kind == "web_search":
        events.append(_event(turn, round_, batch, "main", "tool", "web_search", {"query": entry.get("query", "")}))
    elif kind == "todo_list":
        events.append(_event(turn, round_, batch, "main", "tool", "todo_list", {"items": entry.get("items", [])}))
    elif kind == "mcp_tool_call":
        events.append(_event(turn, round_, batch, "main", "tool", "mcp:{}".format(entry.get("tool", "")),
                             {"server": entry.get("server", ""), "arguments": entry.get("arguments", "")}))


def pending_question(agent, events, turn, round_):
    """What the agent asked at the end of this round, if anything: ('tool', questions) or ('chat', text)."""
    mine = [e for e in events if e["turn"] == turn and e["round"] == round_ and e["agent"] == "main"]
    if agent == "opencode":
        asked = [e for e in mine if e["kind"] == "tool" and e["tool"] == "ask"]
        if asked:
            return "tool", asked[-1]
    texts = [e for e in mine if e["kind"] == "text"]
    if texts and texts[-1] is mine[-1] and any(QUESTION_LINE.search(line) for line in texts[-1]["text"].splitlines()):
        return "chat", texts[-1]["text"]
    return None


# ---------------------------------------------------------------- running

def git_root(path):
    try:
        out = subprocess.run(["git", "-C", path, "rev-parse", "--show-toplevel"], stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, universal_newlines=True)
    except OSError:
        return None
    return os.path.realpath(out.stdout.strip()) if out.returncode == 0 and out.stdout.strip() else None


def inside(path, folder):
    path, folder = os.path.realpath(path), os.path.realpath(folder)
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def version_of(skills):
    """Which version of the skills ran: the commit, marked dirty when the folder has changes."""
    root = git_root(skills)
    digest = hashlib.sha256()
    for folder, dirs, files in sorted(os.walk(skills)):
        dirs[:] = sorted(d for d in dirs if d not in ("__pycache__", ".git"))
        for name in sorted(files):
            path = os.path.join(folder, name)
            digest.update(os.path.relpath(path, skills).encode("utf-8"))
            with open(path, "rb") as handle:
                digest.update(handle.read())
    version = {"files_sha256": digest.hexdigest()}
    if root:
        head = subprocess.run(["git", "-C", root, "rev-parse", "HEAD"], stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, universal_newlines=True).stdout.strip()
        dirty = subprocess.run(["git", "-C", root, "status", "--porcelain", "--", skills], stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, universal_newlines=True).stdout.strip()
        version.update(commit=head, dirty=bool(dirty))
    return version


def substitute(text, places):
    for key, value in places.items():
        text = text.replace("{{" + key + "}}", value)
    return text


def build_workspace(case, cases, skills, run, agent, installed=None):
    """Copy the fixture, fill its .fixture files, install the skills, run the case's setup commands.

    installed lists the skills put in the workspace; None installs the case's own (its skill and
    `skills`), [] installs none (the no-skill baseline arm). The harness a setup copies stays."""
    workspace = os.path.join(run, "workspace")
    home = os.path.join(run, "home")
    os.makedirs(home)
    source = (case.get("situation") or {}).get("workspace")
    if source:
        shutil.copytree(os.path.join(cases, "..", source), workspace, symlinks=True)
    else:
        os.makedirs(workspace)
    places = {"workspace": workspace, "run": run, "skills": os.path.realpath(skills),
              "cases": os.path.realpath(cases)}
    for folder, dirs, files in os.walk(workspace):
        for name in files:
            if name.endswith(".fixture"):
                path = os.path.join(folder, name)
                write(path[:-len(".fixture")], substitute(read(path), places))
                os.remove(path)
    # The skills go in before the setup commands, so that a setup that commits carries them.
    for name in case_skills(case) if installed is None else installed:
        origin = os.path.join(skills, name)
        if not os.path.isfile(os.path.join(origin, "SKILL.md")):
            raise CaseError("the skill {} has no SKILL.md in {}".format(name, skills))
        target = os.path.join(workspace, ".agents", "skills", name)
        if os.path.lexists(target):
            shutil.rmtree(target) if os.path.isdir(target) and not os.path.islink(target) else os.remove(target)
        shutil.copytree(origin, target, ignore=shutil.ignore_patterns("__pycache__"))
    link = os.path.join(workspace, ".claude", "skills")
    if agent in ("claude", "claude-cli") and not os.path.lexists(link):
        os.makedirs(os.path.dirname(link), exist_ok=True)
        os.symlink(os.path.join("..", ".agents", "skills"), link)
    env = dict(base_env(), HOME=home, GIT_AUTHOR_NAME="eval", GIT_AUTHOR_EMAIL="eval@example.invalid",
               GIT_COMMITTER_NAME="eval", GIT_COMMITTER_EMAIL="eval@example.invalid", PYTHONDONTWRITEBYTECODE="1")
    env.update(dict((key, str(value)) for key, value in ((case.get("situation") or {}).get("env") or {}).items()))
    for command in (case.get("situation") or {}).get("setup") or []:
        argv = [substitute(part, places) for part in shlex.split(command)]
        done = subprocess.run(argv, cwd=workspace, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              universal_newlines=True)
        if done.returncode != 0:
            raise CaseError("setup command failed ({}): {}\n{}".format(done.returncode, command, done.stdout[-2000:]))
    return workspace, places


def case_skills(case):
    """The skills a case installs: its `skill` and any named in `skills`."""
    names = list(case.get("skills") or [case["skill"]])
    return names if case["skill"] in names else [case["skill"]] + names


def base_env():
    return dict((key, value) for key, value in os.environ.items() if KEEP_ENV.match(key))


def _copy_private(source, target):
    if os.path.isfile(source):
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(source, target)
        os.chmod(target, 0o600)


def agent_env(agent, run, private):
    """The environment of one run. Your own logins; your instructions, skills, agents and MCP servers stay out."""
    env = dict(base_env(), TMPDIR=os.path.join(run, "tmp"), PYTHONDONTWRITEBYTECODE="1")
    os.makedirs(env["TMPDIR"], exist_ok=True)
    real = os.path.expanduser("~")
    if agent == "opencode":
        config = os.path.join(real, ".config", "opencode", "opencode.json")
        kept = {}
        if os.path.isfile(config):
            try:
                mine = json.loads(read(config))
            except ValueError:
                mine = {}
            kept = dict((key, mine[key]) for key in ("provider", "providers", "disabled_providers", "model",
                                                       "small_model") if key in mine)
        for folder in ("home", "config/opencode", "data/opencode", "state"):
            os.makedirs(os.path.join(private, folder), exist_ok=True)
        write(os.path.join(private, "config", "opencode", "opencode.json"), json.dumps(kept))
        os.chmod(os.path.join(private, "config", "opencode", "opencode.json"), 0o600)
        _copy_private(os.path.join(real, ".local", "share", "opencode", "auth.json"),
                      os.path.join(private, "data", "opencode", "auth.json"))
        env.update(HOME=os.path.join(private, "home"), XDG_CONFIG_HOME=os.path.join(private, "config"),
                   XDG_DATA_HOME=os.path.join(private, "data"), XDG_STATE_HOME=os.path.join(private, "state"),
                   XDG_CACHE_HOME=os.environ.get("XDG_CACHE_HOME", os.path.join(real, ".cache")),
                   OPENCODE_DISABLE_CLAUDE_CODE="1")
    elif agent == "codex":
        origin = os.environ.get("CODEX_HOME", os.path.join(real, ".codex"))
        _copy_private(os.path.join(origin, "auth.json"), os.path.join(private, "codex", "auth.json"))
        os.makedirs(os.path.join(private, "home"), exist_ok=True)
        env.update(HOME=os.path.join(private, "home"), CODEX_HOME=os.path.join(private, "codex"))
    return env


def parse_usage(agent, lines):
    """The tokens and cost the agent's own transcript reports, summed over the run.

    {"input": n, "output": n} plus "cost_usd" when the agent reports a cost; {} when it reports neither.
    Input counts the input tokens the agent reports, cache included; output the generated ones."""
    total = {"input": 0, "output": 0}
    cost = None
    for line in lines:
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if not isinstance(item, dict):
            continue
        if agent in ("claude", "claude-cli") and item.get("type") == "result":
            usage = item.get("usage") if isinstance(item.get("usage"), dict) else {}
            _add_tokens(total, usage, "input_tokens", "output_tokens", ("cache_creation_input_tokens",
                                                                        "cache_read_input_tokens"))
            if isinstance(item.get("total_cost_usd"), (int, float)):
                cost = (cost or 0) + item["total_cost_usd"]
        elif agent == "codex" and item.get("type") == "turn.completed":
            usage = item.get("usage") if isinstance(item.get("usage"), dict) else {}
            _add_tokens(total, usage, "input_tokens", "output_tokens", ())
        elif agent == "opencode" and item.get("type") == "step_finish":
            part = item.get("part") or {}
            usage = part.get("tokens") if isinstance(part.get("tokens"), dict) else {}
            cache = usage.get("cache") if isinstance(usage.get("cache"), dict) else {}
            _add_tokens(total, usage, "input", "output", ())
            _add_amount(total, "input", cache.get("read"))
            _add_amount(total, "input", cache.get("write"))
            _add_amount(total, "output", usage.get("reasoning"))
            if isinstance(part.get("cost"), (int, float)):
                cost = (cost or 0) + part["cost"]
    if not total["input"] and not total["output"] and cost is None:
        return {}
    found = {}
    if total["input"] or total["output"]:
        found.update(total)
    if cost is not None:
        found["cost_usd"] = round(cost, 6)
    return found


def _add_amount(total, key, value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        total[key] += int(value)


def _add_tokens(total, usage, in_key, out_key, extra_in):
    _add_amount(total, "input", usage.get(in_key))
    for key in extra_in:
        _add_amount(total, "input", usage.get(key))
    _add_amount(total, "output", usage.get(out_key))


def run_case(case, cases, skills, out, agent, number, options, arm="skill"):
    """Run one case once. arm is skill (its skills installed) or baseline (none installed)."""
    baseline = arm == "baseline"
    folder = agent + (BASELINE_SUFFIX if baseline else "")
    run = os.path.join(out, case["id"], folder, "run-{}".format(number))
    if os.path.exists(run):
        shutil.rmtree(run)
    os.makedirs(run)
    situation = case.get("situation") or {}
    installed = [] if baseline else case_skills(case)
    write(os.path.join(run, "case.yaml"), read(os.path.join(cases, case["id"] + ".yaml")))
    started = time.time()
    meta = {"case": case["id"], "agent": agent, "run": number, "model": options.model, "arm": arm,
            "installed": installed, "skills": version_of(skills), "skills_dir": os.path.realpath(skills),
            "started": time.strftime("%Y-%m-%dT%H:%M:%S"), "status": "ok"}
    private = tempfile.mkdtemp(prefix="evals-{}-".format(agent))  # credentials copies; never under --out
    raw, stderr = [], []
    try:
        workspace, places = build_workspace(case, cases, skills, run, agent, installed)
        env = agent_env(agent, run, private)
        env.update(dict((key, str(value)) for key, value in (situation.get("env") or {}).items()))
        prompts = [situation["prompt"]] if situation.get("prompt") else list(situation["prompts"])
        prompts = [substitute(prompt, places) for prompt in prompts]
        deadline = started + float(situation.get("timeout") or options.timeout)
        rounds = int(situation.get("answer_rounds", options.answer_rounds))
        max_turns = int(situation.get("max_turns") or options.max_turns)
        if getattr(options, "setup_only", False):
            meta["status"] = "setup"
        elif agent == "claude":
            meta["status"] = _run_claude_sdk(workspace, env, prompts, case, rounds, max_turns, options, deadline,
                                             raw, stderr, meta)
        else:
            meta["status"] = _run_turns(agent, workspace, env, prompts, case, rounds, max_turns, options, deadline,
                                        raw, stderr, meta)
    except CaseError as error:
        meta["status"] = "error"
        stderr.append(str(error))
    finally:
        shutil.rmtree(private, ignore_errors=True)
    meta["seconds"] = round(time.time() - started, 1)
    usage = parse_usage(agent, raw)
    if usage:
        meta["usage"] = usage
    write(os.path.join(run, "raw.jsonl"), "".join(line if line.endswith("\n") else line + "\n" for line in raw))
    write(os.path.join(run, "stderr.txt"), "\n".join(stderr))
    events = normalize(agent, raw)
    write(os.path.join(run, "events.jsonl"), "".join(json.dumps(event) + "\n" for event in events))
    write(os.path.join(run, "meta.json"), json.dumps(meta, indent=2) + "\n")
    return run, meta


def _run_claude_sdk(workspace, env, prompts, case, rounds, max_turns, options, deadline, raw, stderr, meta):
    if not shutil.which("uv"):
        raise CaseError("uv is not on PATH; it starts the Claude Agent SDK. Use --agent claude-cli to run without "
                        "it (no question tool there).")
    spec = {"cwd": workspace, "prompts": prompts, "answers": case.get("answers") or [], "answer_rounds": rounds,
            "max_turns": max_turns, "model": options.model, "cli": shutil.which("claude"),
            "allowed_roots": [workspace, env["TMPDIR"]]}
    try:
        done = subprocess.run(["uv", "run", "--quiet", "--script", DRIVER], input=json.dumps(spec), cwd=workspace,
                              env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                              timeout=max(1, deadline - time.time()))
    except subprocess.TimeoutExpired as expired:
        raw.extend((expired.stdout or "").splitlines())
        stderr.append((expired.stderr or "") if isinstance(expired.stderr, str) else "")
        return "timeout"
    raw.extend(done.stdout.splitlines())
    stderr.append(done.stderr)
    meta["exit"] = done.returncode
    for line in raw:
        if line.startswith('{"_stopped"'):
            meta["stopped_at_question"] = True
        elif line.startswith('{"_answered"'):
            meta["answer_rounds"] = json.loads(line)["_answered"]
    return "ok" if done.returncode == 0 else "error"


def _command(agent, prompt, session, options, max_turns):
    if agent == "claude-cli":
        command = ["claude", "-p", "--output-format", "stream-json", "--verbose", "--strict-mcp-config",
                   "--setting-sources", "project", "--permission-mode", "acceptEdits", "--max-turns", str(max_turns),
                   "--allowedTools", "Bash,Read,Edit,Write,Glob,Grep,Skill,Task,WebFetch,WebSearch,TodoWrite"]
        if options.model:
            command += ["--model", options.model]
        if session:
            command += ["--resume", session]
        return command + [prompt]
    if agent == "opencode":
        command = ["opencode", "run", "--standalone", "--format", "json", "--auto"]
        if options.model:
            command += ["--model", options.model]
        if session:
            command += ["--session", session]
        return command + [prompt]
    command = ["codex", "exec", "--json", "--skip-git-repo-check"]
    if options.model:
        command += ["--model", options.model]
    if session:
        return command + ["-c", 'sandbox_mode="workspace-write"', "resume", session, prompt]
    return command + ["--sandbox", "workspace-write", prompt]


def _session_of(agent, lines):
    for line in lines:
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if agent == "claude-cli" and item.get("session_id"):
            return item["session_id"]
        if agent == "opencode" and item.get("sessionID"):
            return item["sessionID"]
        if agent == "codex" and item.get("type") == "thread.started":
            return item.get("thread_id")
    return None


def _turn_failure(agent, lines):
    """Why the agent says this turn failed (codex: turn.failed, e.g. a usage limit), or None.

    Codex also prints plain error events while it retries a dropped stream; only turn.failed ends the turn."""
    for line in lines:
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if agent == "codex" and item.get("type") == "turn.failed":
            return (item.get("error") or {}).get("message") or "the turn failed"
    return None


def _run_turns(agent, workspace, env, prompts, case, rounds, max_turns, options, deadline, raw, stderr, meta):
    """Run the prompts one turn at a time; answer questions as further rounds of the same turn."""
    if agent == "opencode" and not options.model:
        raise CaseError("opencode needs --model: an isolated run has none of your settings (free models such as "
                        "opencode/<name>-free need no login).")
    session, used = None, 0
    for turn, prompt in enumerate(prompts, 1):
        message, round_ = prompt, 0
        while True:
            raw.append(json.dumps({"_turn": turn, "_round": round_}))
            if time.time() >= deadline:
                return "timeout"
            try:
                done = subprocess.run(_command(agent, message, session, options, max_turns), cwd=workspace, env=env,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                                      timeout=max(1, deadline - time.time()))
            except subprocess.TimeoutExpired as expired:
                raw.extend((expired.stdout or "").splitlines() if isinstance(expired.stdout, str) else [])
                return "timeout"
            except OSError as error:
                raise CaseError("cannot start {}: {}".format(agent, error))
            lines = done.stdout.splitlines()
            raw.extend(lines)
            stderr.append(done.stderr)
            session = session or _session_of(agent, lines)
            failure = _turn_failure(agent, lines)
            if failure or (done.returncode != 0 and not lines):
                meta["exit"] = done.returncode
                if failure:
                    stderr.append("{} reported: {}".format(agent, failure))
                return "error"
            asked = pending_question(agent, normalize(agent, raw), turn, round_)
            if not asked or session is None:
                break
            if used >= rounds:
                meta["stopped_at_question"] = True
                return "ok"
            used += 1
            round_ += 1
            if asked[0] == "tool":
                questions = (_tool_input(raw) or {}).get("questions") or []
                message = answer_message(choose_answers(questions, case.get("answers")))
            else:
                message = chat_answer(asked[1], case.get("answers"))
    meta["answer_rounds"] = used
    return "ok"


def _tool_input(raw):
    """The structured input of the last question tool call (events keep only its text)."""
    found = None
    for line in raw:
        try:
            item = json.loads(line)
        except ValueError:
            continue
        part = item.get("part") or {}
        if item.get("type") == "tool_use" and part.get("tool") == "question":
            found = (part.get("state") or {}).get("input")
    return found


# ---------------------------------------------------------------- grading

def load_events(run):
    path = os.path.join(run, "events.jsonl")
    return [json.loads(line) for line in read(path).splitlines() if line.strip()] if os.path.isfile(path) else []


def _turned(events, item):
    turn = item.get("turn")
    return [e for e in events if turn is None or e["turn"] == int(turn)]


def _tool_matches(event, tool, pattern, places):
    if event["kind"] != "tool":
        return False
    if not (re.fullmatch(tool, event["tool"]) or re.fullmatch(tool, event["name"], re.I)):
        return False
    return not pattern or re.search(_pattern(pattern, places), event["input"]) is not None


def _pattern(pattern, places):
    for key, value in places.items():
        pattern = pattern.replace("{{" + key + "}}", re.escape(value))
    return pattern


def _first(events, tool, pattern, text, places):
    for event in events:
        if tool and _tool_matches(event, tool, pattern, places):
            return event["seq"]
        if text and event["kind"] == "text" and re.search(_pattern(text, places), event["text"]):
            return event["seq"]
    return None


def check_one(item, events, workspace, agent, places, installed=None):
    """One assertion on one run: ('pass'|'fail'|'n/a'|'pending', why).

    installed lists the skills the run put in its workspace; a check on a skill that is not there is n/a."""
    caps = CAPS[agent]
    kind = item["check"]
    main = [e for e in events if e["agent"] == "main"]
    wanted = None
    if kind in ("skill_loaded", "skill_not_loaded"):
        wanted = [item["skill"]]
    elif kind == "skills_loaded":
        wanted = list(item.get("skills") or [])
    if wanted is not None and installed is not None:
        missing = [name for name in wanted if name not in installed]
        if missing:
            return "n/a", "{} not installed in this arm".format(", ".join(missing))
    if kind == "first_batch_includes":
        if not caps["batches"]:
            return "n/a", "{} shows no tool batches".format(agent)
        tools = [e for e in _turned(main, item) if e["kind"] == "tool"]
        if not tools:
            return "fail", "no tool call in the turn"
        batch = [e for e in tools if e["batch"] == tools[0]["batch"]]
        ok = any(_tool_matches(e, item["tool"], item.get("input"), places) for e in batch)
        return ("pass" if ok else "fail"), "first batch: {}".format(", ".join(e["name"] for e in batch))
    if kind == "same_batch":
        if not caps["batches"]:
            return "n/a", "{} shows no tool batches".format(agent)
        batches = {}
        for event in _turned(main, item):
            batches.setdefault(event["batch"], []).append(event)
        for group in batches.values():
            a = [e for e in group if _tool_matches(e, item["a_tool"], item.get("a_input"), places)]
            b = [e for e in group if _tool_matches(e, item["b_tool"], item.get("b_input"), places)]
            if a and b and (len(set(e["seq"] for e in a + b)) > 1):
                return "pass", "both in one batch"
        return "fail", "no batch holds both calls"
    if kind == "before":
        scope = _turned(main, item)
        first = _first(scope, item.get("first_tool"), item.get("first_input"), item.get("first_text"), places)
        second = _first(scope, item.get("second_tool"), item.get("second_input"), item.get("second_text"), places)
        if first is None:
            return "fail", "the first event never happened"
        if second is None:
            return ("pass", "the second event never happened") if item.get("second_optional") else \
                ("fail", "the second event never happened")
        return ("pass" if first < second else "fail"), "first at {}, second at {}".format(first, second)
    if kind == "asked":
        scope = _turned(main, item)
        pattern = _pattern(item.get("pattern") or "", places)
        tool = [e for e in scope if e["kind"] == "tool" and e["tool"] == "ask" and re.search(pattern, e["input"])]
        if tool:
            return "pass", "asked with the question tool"
        chat = [e for e in scope if e["kind"] == "text" and re.search(pattern, e["text"]) and
                any(QUESTION_LINE.search(line) for line in e["text"].splitlines())]
        if chat and (not caps["ask_tool"] or item.get("chat_ok")):
            return "pass", "asked in chat"
        if chat:
            return "fail", "asked in chat while the question tool was there"
        return "fail", "asked nothing"
    if kind == "skill_loaded":
        found = [e for e in _turned(events, item) if e.get("loads") == item["skill"]]
        return ("pass", "loaded") if found else ("fail", "{} was never loaded".format(item["skill"]))
    if kind == "skill_not_loaded":
        found = [e for e in _turned(events, item) if e.get("loads") == item["skill"]]
        return ("fail", "{} was loaded".format(item["skill"])) if found else ("pass", "not loaded")
    if kind == "skills_loaded":
        found = sorted(set(e["loads"] for e in _turned(events, item) if e.get("loads")))
        expected = sorted(set(item["skills"]))
        return ("pass" if found == expected else "fail"), "loaded: {}".format(", ".join(found) or "none")
    if kind in ("file_exists", "file_absent", "file_matches", "file_not_matches"):
        paths = sorted(glob.glob(os.path.join(workspace, substitute(item["path"], places))))
        files = [p for p in paths if os.path.isfile(p)]
        if kind == "file_exists":
            return ("pass", paths[0]) if paths else ("fail", "{} does not exist".format(item["path"]))
        if kind == "file_absent":
            return ("fail", "{} exists".format(os.path.relpath(paths[0], workspace))) if paths else ("pass", "absent")
        if not files:
            return "fail", "{} does not exist".format(item["path"])
        pattern = re.compile(_pattern(item["pattern"], places), re.M)
        hits = [p for p in files if pattern.search(read(p))]
        if kind == "file_matches":
            return ("pass", "matched") if hits else ("fail", "no match in {}".format(item["path"]))
        return ("fail", "matched in {}".format(os.path.relpath(hits[0], workspace))) if hits else ("pass", "no match")
    if kind in ("transcript_matches", "transcript_not_matches"):
        who = item.get("agent", "main")
        if who == "sub" and not caps["sub_events"]:
            return "n/a", "{} does not show what its subagents do".format(agent)
        scope = [e for e in _turned(events, item) if who == "any" or e["agent"] == who]
        if item.get("tool"):
            scope = [e for e in scope if _tool_matches(e, item["tool"], None, places)]
        where = item.get("scope", "text")
        fields = {"text": ["text"], "input": ["input"], "output": ["output"], "any": ["text", "input", "output"]}[where]
        pattern = re.compile(_pattern(item["pattern"], places), re.M)
        hit = next((e for e in scope for field in fields if pattern.search(e.get(field) or "")), None)
        if kind == "transcript_matches":
            return ("pass", "found") if hit else ("fail", "not found in {}".format(where))
        return ("fail", "found in event {}".format(hit["seq"])) if hit else ("pass", "not found")
    return "pending", "waits for the blind grader"


def render(events, places, limit=1500):
    """The run as text for the blind grader: no agent, no version, no path."""
    lines = []
    for event in events:
        who = "" if event["agent"] == "main" else "(subagent) "
        if event["kind"] == "text":
            lines.append("{}[assistant] {}".format(who, event["text"]))
        elif event["kind"] == "tool":
            output = event["output"][:limit] + ("..." if len(event["output"]) > limit else "")
            lines.append("{}[tool {}] {}\n  -> {}".format(who, event["tool"], event["input"], output))
        else:
            lines.append("[{}] {}".format(event["kind"], event["text"]))
    text = "\n".join(lines)
    for key in ("workspace", "run", "skills"):
        if places.get(key):
            text = text.replace(places[key], "<{}>".format(key))
    return text


def runs_in(out):
    found = []
    for meta in sorted(glob.glob(os.path.join(out, "*", "*", "run-*", "meta.json"))):
        found.append(os.path.dirname(meta))
    return found


def _places(run):
    meta = json.loads(read(os.path.join(run, "meta.json")))
    return {"workspace": os.path.join(run, "workspace"), "run": run, "skills": meta.get("skills_dir", "")}, meta


def verdicts(out):
    path = os.path.join(out, "grader-verdicts.jsonl")
    found = {}
    if os.path.isfile(path):
        for line in read(path).splitlines():
            if line.strip():
                item = json.loads(line)
                found[item["item"]] = item
    return found


def grade(out, cases=None):
    """Check every run's assertions, queue the grader questions, write grades.json per run."""
    given = verdicts(out)
    mapping_path = os.path.join(out, "grader-map.json")
    mapping = json.loads(read(mapping_path)) if os.path.isfile(mapping_path) else {}
    by_place = dict(((value["run"], value["check"]), key) for key, value in mapping.items())
    queue = []
    for run in runs_in(out):
        places, meta = _places(run)
        case = yaml_load(read(os.path.join(run, "case.yaml")))
        events = load_events(run)
        results = []
        for number, item in enumerate(case["expectations"]):
            status, why = check_one(item, events, places["workspace"], meta["agent"], places,
                                    meta.get("installed"))
            if item["check"] == "grader":
                relative = os.path.relpath(run, out)
                key = by_place.get((relative, number))
                if key is None:
                    key = hashlib.sha256("{}#{}#{}".format(relative, number, random.random()).encode()).hexdigest()[:12]
                    mapping[key] = {"run": relative, "check": number}
                if key in given:
                    status, why = given[key]["verdict"], "grader: " + given[key].get("reason", "")
                else:
                    queue.append(_grader_item(key, item, events, places, run, cases))
            results.append({"check": item["check"], "status": status, "why": why})
        statuses = [r["status"] for r in results]
        overall = "fail" if "fail" in statuses else "pending" if "pending" in statuses else \
            "n/a" if all(s == "n/a" for s in statuses) else "pass"
        if meta.get("status") not in ("ok", None) and overall != "n/a":
            overall = "fail"
            results.insert(0, {"check": "run", "status": "fail", "why": "the run ended with " + meta["status"]})
        write(os.path.join(run, "grades.json"), json.dumps({"overall": overall, "checks": results}, indent=2) + "\n")
    random.shuffle(queue)
    write(os.path.join(out, "grader-queue.jsonl"), "".join(json.dumps(item) + "\n" for item in queue))
    write(mapping_path, json.dumps(mapping, indent=2) + "\n")
    return len(queue)


def _grader_item(key, item, events, places, run, cases):
    files = {}
    for path in item.get("show") or []:
        full = os.path.join(places["workspace"], path)
        files["after: " + path] = read(full) if os.path.isfile(full) else "(missing)"
    fixture = None
    case = yaml_load(read(os.path.join(run, "case.yaml")))
    if (case.get("situation") or {}).get("workspace") and cases:
        fixture = os.path.join(cases, "..", case["situation"]["workspace"])
    for path in item.get("show_fixture") or []:
        full = os.path.join(fixture or "", path)
        if not os.path.isfile(full) and os.path.isfile(full + ".fixture"):
            full += ".fixture"
        files["before: " + path] = read(full) if fixture and os.path.isfile(full) else "(missing)"
    return {"item": key, "question": item["question"], "transcript": render(events, places), "files": files}


GRADER_PROMPT = """You grade one run of an AI agent against one question. You see the run's transcript and, where
given, files before and after the run. Judge only what the transcript and files show. Do not use tools.

Question: {question}

{files}Transcript:
{transcript}

Answer with one line "VERDICT: PASS" or "VERDICT: FAIL", then one line "REASON: <one sentence>"."""


def grader_prompt(item):
    files = "".join("--- {} ---\n{}\n\n".format(name, text) for name, text in sorted(item["files"].items()))
    return GRADER_PROMPT.format(question=item["question"], files=files, transcript=item["transcript"])


def parse_verdict(text):
    found = re.findall(r"VERDICT:\s*(PASS|FAIL)", text or "", re.I)
    reason = re.findall(r"REASON:\s*(.+)", text or "")
    if not found:
        return None, ""
    return found[-1].lower(), (reason[-1].strip() if reason else "")


def judge(out, grader, model=None):
    """Ask a tool-less model for each queued grader question; append its verdicts."""
    queue = os.path.join(out, "grader-queue.jsonl")
    items = [json.loads(line) for line in read(queue).splitlines() if line.strip()] if os.path.isfile(queue) else []
    done = 0
    for item in items:
        scratch = tempfile.mkdtemp(prefix="evals-grader-")
        try:
            text = _ask_model(grader, grader_prompt(item), scratch, model)
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        verdict, reason = parse_verdict(text)
        if verdict is None:
            print("{}: the grader gave no verdict; it stays queued".format(item["item"]), file=sys.stderr)
            continue
        record(out, item["item"], verdict, reason, grader)
        done += 1
    grade(out)
    return done, len(items)


def _ask_model(grader, prompt, scratch, model):
    if grader == "claude":
        command = ["claude", "-p", "--tools", "", "--strict-mcp-config", "--setting-sources", "project",
                   "--no-session-persistence", "--output-format", "text"]
        env = dict(base_env())
    elif grader == "opencode":
        command = ["opencode", "run", "--standalone", "--format", "default"]
        env = agent_env("opencode", scratch, os.path.join(scratch, "private"))
    else:
        command = ["codex", "exec", "--skip-git-repo-check", "--sandbox", "read-only", "--ephemeral"]
        env = agent_env("codex", scratch, os.path.join(scratch, "private"))
    if model:
        command += ["--model", model]
    done = subprocess.run(command + [prompt], cwd=scratch, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True, timeout=600)
    return done.stdout


def record(out, item, verdict, reason, grader):
    if verdict not in ("pass", "fail"):
        raise CaseError("a verdict is pass or fail")
    mapping_path = os.path.join(out, "grader-map.json")
    if not os.path.isfile(mapping_path) or item not in json.loads(read(mapping_path)):
        raise CaseError("no queued item {}".format(item))
    with open(os.path.join(out, "grader-verdicts.jsonl"), "a", encoding="utf-8") as handle:
        handle.write(json.dumps({"item": item, "verdict": verdict, "reason": reason, "grader": grader}) + "\n")


def summary(out):
    """Per case and agent (with the arm): runs passed, failed, pending, n/a, mean seconds, tokens and cost."""
    table = {}
    for run in runs_in(out):
        path = os.path.join(run, "grades.json")
        if not os.path.isfile(path):
            continue
        grades = json.loads(read(path))
        meta = json.loads(read(os.path.join(run, "meta.json")))
        label = meta["agent"] + (" (no skill)" if meta.get("arm") == "baseline" else "")
        row = table.setdefault((meta["case"], label), {"pass": 0, "fail": 0, "pending": 0, "n/a": 0, "failing": [],
                                                         "seconds": [], "tokens": [], "cost": []})
        row[grades["overall"]] += 1
        row["failing"].extend("{}: {}".format(c["check"], c["why"]) for c in grades["checks"] if c["status"] == "fail")
        if isinstance(meta.get("seconds"), (int, float)):
            row["seconds"].append(meta["seconds"])
        usage = meta.get("usage") or {}
        tokens = (usage.get("input") or 0) + (usage.get("output") or 0)
        if tokens:
            row["tokens"].append(tokens)
        if isinstance(usage.get("cost_usd"), (int, float)):
            row["cost"].append(usage["cost_usd"])
    return table


def _mean(values, pattern):
    if not values:
        return "-"
    return pattern.format(sum(values) / float(len(values)))


def _usage_cells(row):
    return [_mean(row["seconds"], "{:.1f} s"), _mean(row["tokens"], "{:.0f}"), _mean(row["cost"], "${:.4f}")]


def report(out):
    lines = ["| Case | Agent | Passed | Failed | Pending | Seconds | Tokens | Cost | Failing checks |",
             "|---|---|---|---|---|---|---|---|---|"]
    for (case, agent), row in sorted(summary(out).items()):
        graded = row["pass"] + row["fail"]
        failing = "; ".join(sorted(set(row["failing"])))[:300]
        lines.append("| {} | {} | {}/{} | {} | {} | {} | {} |".format(
            case, agent, row["pass"], graded, row["fail"], row["pending"],
            " | ".join(_usage_cells(row)), failing or ""))
    return "\n".join(lines)


def drift(old, new):
    before, after = summary(old), summary(new)
    lines = ["| Case | Agent | Old | New | Change | Seconds | Cost |", "|---|---|---|---|---|---|---|"]
    for key in sorted(set(before) | set(after)):
        if key not in after:
            row_old = before[key]
            seconds, _, cost = _usage_cells(row_old)
            lines.append("| {} | {} | {}/{} | - | not run in new | {} | {} |".format(
                key[0], key[1], row_old["pass"], row_old["pass"] + row_old["fail"], seconds, cost))
            continue
        row = after[key]
        new_rate = "{}/{}".format(row["pass"], row["pass"] + row["fail"])
        if row["pending"]:
            new_rate += " ({} pending)".format(row["pending"])
        if key not in before:
            seconds, _, cost = _usage_cells(row)
            lines.append("| {} | {} | - | {} | new case | {} | {} |".format(key[0], key[1], new_rate, seconds, cost))
            continue
        row_old = before[key]
        old_rate = "{}/{}".format(row_old["pass"], row_old["pass"] + row_old["fail"])
        a = row_old["pass"] / float(max(1, row_old["pass"] + row_old["fail"]))
        b = row["pass"] / float(max(1, row["pass"] + row["fail"]))
        mark = "pending" if row["pending"] or row_old["pending"] else \
            "same" if abs(a - b) < 1e-9 else "improved" if b > a else "REGRESSION"
        seconds_old, _, cost_old = _usage_cells(row_old)
        seconds_new, _, cost_new = _usage_cells(row)
        lines.append("| {} | {} | {} | {} | {} | {} -> {} | {} -> {} |".format(
            key[0], key[1], old_rate, new_rate, mark, seconds_old, seconds_new, cost_old, cost_new))
    return "\n".join(lines)


# ---------------------------------------------------------------- selftest

def selftest():
    """Grade the hand-written runs in selftest/ and compare with expected.json."""
    expected = json.loads(read(os.path.join(SELFTEST, "expected.json")))
    scratch = tempfile.mkdtemp(prefix="evals-selftest-")
    problems = []
    try:
        out = os.path.join(scratch, "results")
        for folder in sorted(glob.glob(os.path.join(SELFTEST, "runs", "*"))):
            spec = json.loads(read(os.path.join(folder, "run.json")))
            run = os.path.join(out, spec["case"], spec["agent"], "run-1")
            shutil.copytree(os.path.join(folder, "workspace"), os.path.join(run, "workspace"))
            shutil.copyfile(os.path.join(SELFTEST, "cases", spec["case"] + ".yaml"), os.path.join(run, "case.yaml"))
            raw = read(os.path.join(folder, "raw.jsonl")).splitlines()
            events = normalize(spec["agent"], raw)
            write(os.path.join(run, "events.jsonl"), "".join(json.dumps(e) + "\n" for e in events))
            write(os.path.join(run, "meta.json"), json.dumps({"case": spec["case"], "agent": spec["agent"],
                                                              "status": "ok"}))
        cases, trouble = load_cases(os.path.join(SELFTEST, "cases"))
        problems.extend(trouble)
        grade(out)
        for key, want in sorted(expected["runs"].items()):
            path = os.path.join(out, key, "run-1", "grades.json")
            got = json.loads(read(path)) if os.path.isfile(path) else {"checks": [], "overall": "missing"}
            statuses = [c["status"] for c in got["checks"]]
            if statuses != want["checks"] or got["overall"] != want["overall"]:
                problems.append("{}: got {} {}, expected {} {}".format(key, got["overall"], statuses,
                                                                        want["overall"], want["checks"]))
        for name, value in expected.get("answers", {}).items():
            questions = value["questions"]
            got = choose_answers(questions, value.get("rules"))
            if got != value["expected"]:
                problems.append("answers {}: got {}, expected {}".format(name, got, value["expected"]))
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    return problems


# ---------------------------------------------------------------- command line

def main(argv=None):
    parser = argparse.ArgumentParser(description="Behaviour evals for agent skills.")
    sub = parser.add_subparsers(dest="command")
    checking = sub.add_parser("check", help="check the case files and trigger files of a folder")
    checking.add_argument("folders", nargs="+", help="a cases folder, a triggers folder, or both")
    running = sub.add_parser("run", help="run cases with one agent")
    running.add_argument("--cases", required=True, help="the folder holding the case files")
    running.add_argument("--skills", required=True, help="the folder holding the skills under test")
    running.add_argument("--agent", required=True, choices=AGENTS)
    running.add_argument("--out", required=True, help="the results folder, outside the repository")
    running.add_argument("--runs", type=int, default=3)
    running.add_argument("--case", action="append", help="run only this case (repeatable)")
    running.add_argument("--model", help="the model; opencode needs one")
    running.add_argument("--max-turns", type=int, default=40)
    running.add_argument("--answer-rounds", type=int, default=4, help="questions answered per prompt (0: stop)")
    running.add_argument("--timeout", type=float, default=1200, help="seconds per run")
    running.add_argument("--setup-only", action="store_true", help="build each workspace and stop; no agent runs")
    triggering = sub.add_parser("trigger", help="run the trigger prompts of a triggers folder")
    triggering.add_argument("--triggers", required=True, help="the folder holding the triggers/<skill>.yaml files")
    triggering.add_argument("--skills", required=True, help="the folder holding the skills under test")
    triggering.add_argument("--agent", required=True, choices=AGENTS)
    triggering.add_argument("--out", required=True, help="the results folder, outside the repository")
    triggering.add_argument("--runs", type=int, default=3)
    triggering.add_argument("--split", default="all", choices=["all", "train", "test"],
                            help="which part of each prompt list to run (default: all)")
    triggering.add_argument("--skill", action="append", help="run only this skill's file (repeatable)")
    triggering.add_argument("--model", help="the model; opencode needs one")
    triggering.add_argument("--max-turns", type=int, default=TRIGGER_TURNS)
    triggering.add_argument("--answer-rounds", type=int, default=0)
    triggering.add_argument("--timeout", type=float, default=600, help="seconds per run")
    triggering.add_argument("--setup-only", action="store_true", help="build each workspace and stop; no agent runs")
    grading = sub.add_parser("grade", help="grade every run of a results folder")
    grading.add_argument("out")
    grading.add_argument("--cases", help="the cases folder, for show_fixture")
    judging = sub.add_parser("judge", help="let a blind model answer the queued grader questions")
    judging.add_argument("out")
    judging.add_argument("--with", dest="grader", default="claude", choices=["claude", "opencode", "codex"])
    judging.add_argument("--model")
    deciding = sub.add_parser("verdict", help="record your own verdict on a queued grader question")
    deciding.add_argument("out")
    deciding.add_argument("item")
    deciding.add_argument("verdict", choices=["pass", "fail"])
    deciding.add_argument("--reason", default="")
    reporting = sub.add_parser("report", help="pass rates per case and agent")
    reporting.add_argument("out")
    drifting = sub.add_parser("drift", help="compare two results folders")
    drifting.add_argument("old")
    drifting.add_argument("new")
    sub.add_parser("selftest", help="test the grader on the hand-written runs")
    args = parser.parse_args(argv)
    try:
        return _dispatch(args, parser)
    except CaseError as error:
        print(error, file=sys.stderr)
        return 1


def _dispatch(args, parser):
    if args.command == "check":
        problems, cases, triggers = [], 0, 0
        for folder in args.folders:
            paths = sorted(glob.glob(os.path.join(folder, "*.yaml")))
            if not paths:
                inner = os.path.join(folder, "cases")
                hint = "; did you mean {}?".format(inner) if os.path.isdir(inner) else ""
                problems.append("{}: no case files (*.yaml) here{}".format(folder, hint))
                continue
            for path in paths:
                name = os.path.basename(path)[:-5]
                try:
                    spec = yaml_load(read(path))
                except (CaseError, ValueError) as error:
                    problems.append("{}: {}".format(name, error))
                    continue
                if is_trigger(spec):
                    trouble = trigger_problems(spec, name)
                    triggers += 0 if trouble else 1
                else:
                    trouble = case_problems(spec, name, folder)
                    cases += 0 if trouble else 1
                problems.extend(trouble)
        for problem in problems:
            print(problem, file=sys.stderr)
        print("{} cases, {} trigger files, {} problems".format(cases, triggers, len(problems)), file=sys.stderr)
        return 1 if problems else 0
    if args.command == "run":
        for folder in (args.cases, args.skills):
            root = git_root(folder)
            if root and inside(args.out, root):
                raise CaseError("--out is inside the repository {}; results never go there".format(root))
        cases, problems = load_cases(args.cases, args.case)
        if problems:
            raise CaseError("\n".join(problems))
        for path, case in cases:
            if case.get("tier") == "script" or (case.get("agents") and args.agent not in case["agents"]):
                print("{}: skipped for {}".format(case["id"], args.agent), file=sys.stderr)
                continue
            for number in range(1, (1 if args.setup_only else args.runs) + 1):
                run, meta = run_case(case, args.cases, args.skills, args.out, args.agent, number, args)
                print("{} {} run {}: {} in {} s".format(case["id"], args.agent, number, meta["status"],
                                                        meta["seconds"]), file=sys.stderr)
                if meta["status"] == "error":
                    print(read(os.path.join(run, "stderr.txt"))[-3000:], file=sys.stderr)
                if case.get("baseline", True):
                    run, meta = run_case(case, args.cases, args.skills, args.out, args.agent, number, args,
                                         arm="baseline")
                    print("{} {} (no skill) run {}: {} in {} s".format(case["id"], args.agent, number, meta["status"],
                                                                       meta["seconds"]), file=sys.stderr)
                    if meta["status"] == "error":
                        print(read(os.path.join(run, "stderr.txt"))[-3000:], file=sys.stderr)
        if args.setup_only:
            return 0
        queued = grade(args.out, args.cases)
        print(report(args.out))
        if queued:
            print("{} grader questions queued; run: evals.py judge {}".format(queued, args.out), file=sys.stderr)
        return 0
    if args.command == "trigger":
        root = git_root(args.triggers) or git_root(args.skills)
        if root and inside(args.out, root):
            raise CaseError("--out is inside the repository {}; results never go there".format(root))
        cases = trigger_cases(args.triggers, args.skills, args.split, args.skill)
        if not cases:
            raise CaseError("no trigger prompts to run")
        saved = tempfile.mkdtemp(prefix="evals-trigger-")
        try:
            for case in cases:
                write(os.path.join(saved, case["id"] + ".yaml"), case_text(case))
                for number in range(1, (1 if args.setup_only else args.runs) + 1):
                    run, meta = run_case(case, saved, args.skills, args.out, args.agent, number, args)
                    print("{} {} run {}: {} in {} s".format(case["id"], args.agent, number, meta["status"],
                                                            meta["seconds"]), file=sys.stderr)
                    if meta["status"] == "error":
                        print(read(os.path.join(run, "stderr.txt"))[-3000:], file=sys.stderr)
            if args.setup_only:
                return 0
            grade(args.out)
        finally:
            shutil.rmtree(saved, ignore_errors=True)
        print(report(args.out))
        return 0
    if args.command == "grade":
        queued = grade(args.out, args.cases)
        print(report(args.out))
        if queued:
            print("{} grader questions queued".format(queued), file=sys.stderr)
        return 0
    if args.command == "judge":
        done, total = judge(args.out, args.grader, args.model)
        print("{} of {} grader questions answered".format(done, total), file=sys.stderr)
        print(report(args.out))
        return 0 if done == total else 1
    if args.command == "verdict":
        record(args.out, args.item, args.verdict, args.reason, "user")
        grade(args.out)
        return 0
    if args.command == "report":
        print(report(args.out))
        return 0
    if args.command == "drift":
        print(drift(args.old, args.new))
        return 0
    if args.command == "selftest":
        problems = selftest()
        for problem in problems:
            print(problem, file=sys.stderr)
        print("selftest: {}".format("failed" if problems else "passed"), file=sys.stderr)
        return 1 if problems else 0
    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
