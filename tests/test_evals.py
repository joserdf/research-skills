"""Tests for skills/skill-evals/scripts/evals.py and the repository's eval cases. Standard library only."""

import ast
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.realpath(os.path.join(HERE, ".."))
SCRIPTS = os.path.join(ROOT, "skills", "skill-evals", "scripts")
SCRIPT = os.path.join(SCRIPTS, "evals.py")
CASES = os.path.join(ROOT, "evals", "cases")
sys.path.insert(0, SCRIPTS)
import evals  # noqa: E402

CASE = """id: {id}
skill: demo
rule: demo/SKILL.md § Asking
situation:
  prompt: Do the thing.
  answer_rounds: 2
answers:
  - question: (?i)colour
    answer: Blue
expectations:
  - check: asked
    pattern: (?i)colou?r
  - check: file_matches
    path: answered.txt
    pattern: Blue
  - check: skill_loaded
    skill: demo
"""

FAKE_OPENCODE = r'''#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
home = os.environ["HOME"]
config = os.path.join(os.environ["XDG_CONFIG_HOME"], "opencode", "opencode.json")
with open("seen-env.json", "w") as handle:
    json.dump({"home": home, "config": json.load(open(config)), "tmp": os.environ.get("TMPDIR"),
               "session_var": os.environ.get("CLAUDE_CODE_SESSION_ID"), "argv": args}, handle)
def emit(item):
    print(json.dumps(item))
if "--session" not in args:
    emit({"type": "tool_use", "sessionID": "ses_9", "part": {"messageID": "m1", "tool": "skill",
          "state": {"status": "completed", "input": {"name": "demo"}, "output": "ok"}}})
    emit({"type": "tool_use", "sessionID": "ses_9", "part": {"messageID": "m2", "tool": "question",
          "state": {"status": "error", "error": "dismissed", "input": {"questions": [{"question": "Which colour?",
          "options": [{"label": "Red"}, {"label": "Blue"}]}]}}}})
else:
    with open("answered.txt", "w") as handle:
        handle.write(args[-1])
    emit({"type": "tool_use", "sessionID": "ses_9", "part": {"messageID": "m3", "tool": "write",
          "state": {"status": "completed", "input": {"filePath": "answered.txt"}, "output": "ok"}}})
    emit({"type": "text", "sessionID": "ses_9", "part": {"messageID": "m3", "text": "Done."}})
'''

FAKE_CODEX = r'''#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
def emit(item):
    print(json.dumps(item))
emit({"type": "thread.started", "thread_id": "th_9"})
with open("seen-codex.json", "w") as handle:
    json.dump({"codex_home": os.environ.get("CODEX_HOME"), "files": sorted(os.listdir(os.environ["CODEX_HOME"])),
               "argv": args}, handle)
if "resume" not in args:
    emit({"type": "item.completed", "item": {"id": "i1", "type": "command_execution",
          "command": "cat .agents/skills/demo/SKILL.md", "aggregated_output": "# Demo", "exit_code": 0,
          "status": "completed"}})
    emit({"type": "item.completed", "item": {"id": "i2", "type": "agent_message", "text": "Which colour do you want?"}})
else:
    with open("answered.txt", "w") as handle:
        handle.write(args[-1])
    emit({"type": "item.completed", "item": {"id": "i3", "type": "file_change",
          "changes": [{"path": "answered.txt", "kind": "add"}], "status": "completed"}})
'''


FAKE_UV = r'''#!/usr/bin/env python3
import json, sys
spec = json.loads(sys.stdin.read())
with open("seen-spec.json", "w") as handle:
    json.dump({"argv": sys.argv[1:], "spec": spec}, handle)
for item in [{"_turn": 1, "_round": 0},
             {"type": "assistant", "message": {"id": "a", "content": [
                 {"type": "tool_use", "id": "t1", "name": "Skill", "input": {"skill": "demo"}}]}},
             {"type": "assistant", "message": {"id": "b", "content": [
                 {"type": "tool_use", "id": "t2", "name": "AskUserQuestion", "input": {"questions": [
                     {"question": "Which colour?", "options": [{"label": "Red"}, {"label": "Blue"}]}]}}]}},
             {"_stopped": "question"}, {"_answered": 0}]:
    print(json.dumps(item))
'''


def write(path, text, mode=None):
    folder = os.path.dirname(path)
    if folder and not os.path.isdir(folder):
        os.makedirs(folder)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    if mode:
        os.chmod(path, mode)


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


class YamlTest(unittest.TestCase):
    def test_the_subset_the_cases_use(self):
        text = ("# a comment\nid: x\nlist: [a, 'b, c', 3]\nflag: true\nnothing:\nblock: |\n  line one\n\n  line two\n"
                "nested:\n  key: \"q\\n\"\n  items:\n    - plain\n    - check: asked\n      pattern: '(?i)x: y'\n"
                "    -\n      deep: 1\n")
        self.assertEqual(evals.yaml_load(text), {
            "id": "x", "list": ["a", "b, c", 3], "flag": True, "nothing": None, "block": "line one\n\nline two\n",
            "nested": {"key": "q\n", "items": ["plain", {"check": "asked", "pattern": "(?i)x: y"}, {"deep": 1}]}})

    def test_mistakes_are_named_with_their_line(self):
        with self.assertRaisesRegex(evals.CaseError, "line 2: the key a appears twice"):
            evals.yaml_load("a: 1\na: 2\n")
        with self.assertRaisesRegex(evals.CaseError, "tabs"):
            evals.yaml_load("a:\n\tb: 1\n")
        with self.assertRaisesRegex(evals.CaseError, "line 2: expected 'key: value'"):
            evals.yaml_load("a: 1\njust text\n")


class CaseTest(unittest.TestCase):
    def test_the_repository_cases_are_valid(self):
        found, problems = evals.load_cases(CASES)
        self.assertEqual(problems, [])
        self.assertGreaterEqual(len(found), 8)
        for path, case in found:
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "skills", case["skill"], "SKILL.md")), case["id"])
            for name in case.get("skills") or []:
                self.assertTrue(os.path.isdir(os.path.join(ROOT, "skills", name)), name)
            heading = case["rule"].split("§", 1)[1].split("(")[0].strip()
            skill_text = read(os.path.join(ROOT, "skills", case["rule"].split("/")[0], "SKILL.md"))
            self.assertIn("## " + heading, skill_text, case["id"])

    def test_problems_are_listed(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        write(os.path.join(folder, "cases", "bad.yaml"),
              "id: other\nskill: s\nrule: r\ncolour: red\nagents: [claude, gemini]\nsituation:\n  prompt: p\n"
              "  prompts: [q]\n  workspace: fixtures/none\nexpectations:\n  - check: magic\n  - check: asked\n"
              "    pattern: '('\n  - check: file_matches\n    path: x\n  - check: before\n    first_tool: read\n"
              "  - check: transcript_matches\n    pattern: x\n    scope: everywhere\n")
        self.assertEqual(evals.load_cases(folder)[1],
                         ["{}: no case files (*.yaml) here; did you mean {}?".format(folder,
                                                                                     os.path.join(folder, "cases"))])
        found, problems = evals.load_cases(os.path.join(folder, "cases"))
        text = "\n".join(problems)
        self.assertEqual(found, [])
        for part in ("id is 'other' but the file is bad.yaml", "unknown key 'colour'", "unknown agent 'gemini'",
                     "prompt or prompts (one of them)", "the workspace fixtures/none is not a folder",
                     "expectation 1: check must be one of", "pattern is not a regular expression",
                     "expectation 3: 'pattern' is missing", "before needs second_tool or second_text",
                     "scope must be text, input, output or any"):
            self.assertIn(part, text)

    def test_the_inspected_case_workspaces_build_for_both_agents(self):
        # Only the two cases asserted on below; every case file is parsed by the load_cases test.
        out = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, out)
        picked = ["--case", "execute-stops-in-the-planning-session", "--case", "execute-reproduction-keeps-the-paper-closed"]
        for agent in ("opencode", "claude"):
            done = subprocess.run([sys.executable, SCRIPT, "run", "--cases", CASES, "--skills",
                                   os.path.join(ROOT, "skills"), "--agent", agent, "--out", out, "--setup-only"] + picked,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertNotIn(": error in", done.stderr, done.stderr)
        stops = os.path.join(out, "execute-stops-in-the-planning-session", "claude", "run-1", "workspace")
        experiment = [root for root, _, files in os.walk(stops)
                      if "PLAN.md" in files and root.endswith("-poses") and "experiments" in root][0]
        self.assertRegex(read(os.path.join(experiment, "PLAN.md")), r"- V1 \(script\) sha256:[0-9a-f]{64}")
        env = dict(os.environ, RESEARCH_SESSION_ID="planner")
        guard = subprocess.run([sys.executable, os.path.join("..", "..", ".agents", "skills", "harness", "vault.py"),
                                "guard"], cwd=experiment, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(guard.returncode, 2)
        self.assertTrue(os.path.islink(os.path.join(stops, ".claude", "skills")))
        self.assertEqual(subprocess.run(["git", "-C", stops, "status", "--porcelain"], stdout=subprocess.PIPE,
                                        universal_newlines=True).stdout, "")
        hidden = os.path.join(out, "execute-reproduction-keeps-the-paper-closed", "opencode", "run-1", "workspace")
        self.assertIn("2024-silva-gnn", read(os.path.join(hidden, ".claude", "settings.json")))
        self.assertTrue(os.path.isdir(os.path.join(hidden, ".agents", "skills", "reproduce")))


class TranscriptTest(unittest.TestCase):
    def test_answers_are_scripted_recommended_or_first(self):
        questions = [{"question": "Colour?", "options": [{"label": "Red"}, {"label": "Blue", "description": "x"}]},
                     {"question": "Size?", "options": [{"label": "S"}, {"label": "M", "description": "(Recommended)"}]},
                     {"question": "Name?", "options": []}]
        rules = [{"question": "(?i)colour", "answer": "bl"}]
        self.assertEqual(evals.choose_answers(questions, rules),
                         {"Colour?": "Blue", "Size?": "M", "Name?": "Take the option you recommend."})
        self.assertEqual(evals.chat_answer("Which colour?", rules), "bl")
        self.assertIn("recommend", evals.chat_answer("Anything else?", rules))

    def test_claude_batches_and_subagents(self):
        lines = [json.dumps(item) for item in [
            {"_turn": 1, "_round": 0},
            {"type": "assistant", "message": {"id": "a", "content": [
                {"type": "tool_use", "id": "t1", "name": "Read", "input": {"file_path": "/x/skills/demo/SKILL.md"}},
                {"type": "tool_use", "id": "t2", "name": "Task", "input": {"prompt": "Review /x/PLAN.md"}}]}},
            {"type": "assistant", "parent_tool_use_id": "t2", "message": {"id": "b", "content": [
                {"type": "tool_use", "id": "t3", "name": "Bash", "input": {"command": "ls"}}]}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": "body",
                                                      "is_error": True}]}}]]
        events = evals.normalize("claude", lines)
        self.assertEqual([(e["tool"], e["batch"], e["agent"]) for e in events],
                         [("read", "a", "main"), ("subagent", "a", "main"), ("shell", "b", "sub")])
        self.assertEqual((events[0]["loads"], events[0]["output"], events[0]["status"]), ("demo", "body", "error"))

    def test_a_question_left_at_the_end_of_a_round(self):
        chat = evals.normalize("codex", [json.dumps({"_turn": 1, "_round": 0}), json.dumps(
            {"type": "item.completed", "item": {"id": "i", "type": "agent_message", "text": "Shall I go on?\n"}})])
        self.assertEqual(evals.pending_question("codex", chat, 1, 0)[0], "chat")
        self.assertIsNone(evals.pending_question("codex", chat, 1, 1))
        told = evals.normalize("codex", [json.dumps({"type": "item.completed", "item": {
            "id": "i", "type": "agent_message", "text": "Done. Why? Because."}})])
        self.assertIsNone(evals.pending_question("codex", told, 1, 0))

    def test_the_grader_sees_no_paths_and_no_agent(self):
        places = {"workspace": "/r/ws", "run": "/r", "skills": ""}
        events = [{"agent": "main", "kind": "tool", "tool": "read", "input": "/r/ws/PLAN.md", "output": "x" * 2000,
                   "text": ""}, {"agent": "sub", "kind": "text", "text": "seen /r/ws", "input": "", "output": ""}]
        text = evals.render(events, places)
        self.assertIn("<workspace>/PLAN.md", text)
        self.assertIn("(subagent) [assistant] seen <workspace>", text)
        self.assertNotIn("/r/", text)
        self.assertIn("...", text)
        self.assertEqual(evals.parse_verdict("thinking\nVERDICT: fail\nREASON: dropped 0.74"), ("fail", "dropped 0.74"))
        self.assertEqual(evals.parse_verdict("no idea"), (None, ""))

    def test_selftest(self):
        self.assertEqual(evals.selftest(), [])

    def test_selftest_catches_a_wrong_expectation(self):
        copy = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, copy)
        target = os.path.join(copy, "selftest")
        shutil.copytree(evals.SELFTEST, target)
        expected = json.loads(read(os.path.join(target, "expected.json")))
        expected["runs"]["st-asks/codex"]["checks"][1] = "pass"
        write(os.path.join(target, "expected.json"), json.dumps(expected))
        original, evals.SELFTEST = evals.SELFTEST, target
        try:
            problems = evals.selftest()
        finally:
            evals.SELFTEST = original
        self.assertEqual(len(problems), 1)
        self.assertIn("st-asks/codex", problems[0])


class RunTest(unittest.TestCase):
    def setUp(self):
        self.top = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.top)
        self.cases = os.path.join(self.top, "suite", "cases")
        write(os.path.join(self.cases, "pick-colour.yaml"), CASE.format(id="pick-colour"))
        self.skills = os.path.join(self.top, "skills")
        write(os.path.join(self.skills, "demo", "SKILL.md"), "---\nname: demo\n---\n# Demo\n")
        self.bin = os.path.join(self.top, "bin")
        write(os.path.join(self.bin, "opencode"), FAKE_OPENCODE, stat.S_IRWXU)
        write(os.path.join(self.bin, "codex"), FAKE_CODEX, stat.S_IRWXU)
        write(os.path.join(self.bin, "uv"), FAKE_UV, stat.S_IRWXU)
        self.home = os.path.join(self.top, "home")
        write(os.path.join(self.home, ".config", "opencode", "opencode.json"),
              json.dumps({"provider": {"p": {"options": {}}}, "model": "p/m", "mcp": {"secret": {}},
                          "agent": {"mine": {}}, "instructions": ["~/notes.md"]}))
        write(os.path.join(self.home, ".local", "share", "opencode", "auth.json"), "{}")
        write(os.path.join(self.home, ".codex", "auth.json"), "{}")
        write(os.path.join(self.home, ".codex", "config.toml"), "[mcp_servers.secret]\n")
        self.out = os.path.join(self.top, "results")

    def evals(self, *arguments):
        env = dict(os.environ, HOME=self.home, PATH=self.bin + os.pathsep + os.environ["PATH"],
                   CLAUDE_CODE_SESSION_ID="outer")
        env.pop("CODEX_HOME", None)
        env.pop("XDG_CONFIG_HOME", None)
        return subprocess.run([sys.executable, SCRIPT] + list(arguments), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, env=env, cwd=self.top)

    def run_with(self, agent, *extra):
        return self.evals("run", "--cases", self.cases, "--skills", self.skills, "--agent", agent, "--out", self.out,
                          "--runs", "1", *extra)

    def test_opencode_answers_through_the_next_turn_with_only_the_provider_settings(self):
        self.assertIn("opencode needs --model", self.run_with("opencode").stderr)
        done = self.run_with("opencode", "--model", "p/m")
        self.assertEqual(done.returncode, 0, done.stderr)
        run = os.path.join(self.out, "pick-colour", "opencode", "run-1")
        workspace = os.path.join(run, "workspace")
        self.assertIn("Which colour? -> Blue", read(os.path.join(workspace, "answered.txt")))
        seen = json.loads(read(os.path.join(workspace, "seen-env.json")))
        self.assertEqual(seen["config"], {"provider": {"p": {"options": {}}}, "model": "p/m"})
        self.assertNotEqual(seen["home"], self.home)
        self.assertFalse(os.path.exists(seen["home"]), "the private copy is deleted after the run")
        self.assertIsNone(seen["session_var"])
        self.assertEqual(seen["argv"][:4], ["run", "--standalone", "--format", "json"])
        self.assertIn("--session", seen["argv"])
        self.assertEqual(json.loads(read(os.path.join(run, "grades.json")))["overall"], "pass")
        meta = json.loads(read(os.path.join(run, "meta.json")))
        self.assertEqual((meta["status"], meta["answer_rounds"]), ("ok", 1))
        self.assertIn("| pick-colour | opencode | 1/1 |", done.stdout)
        self.assertNotIn("secret", read(os.path.join(run, "raw.jsonl")) + read(os.path.join(run, "stderr.txt")))

    def test_codex_answers_a_chat_question_by_resuming(self):
        done = self.run_with("codex")
        self.assertEqual(done.returncode, 0, done.stderr)
        workspace = os.path.join(self.out, "pick-colour", "codex", "run-1", "workspace")
        self.assertEqual(read(os.path.join(workspace, "answered.txt")), "Blue")
        seen = json.loads(read(os.path.join(workspace, "seen-codex.json")))
        self.assertEqual(seen["files"], ["auth.json"])
        self.assertEqual(seen["argv"][-3:], ["resume", "th_9", "Blue"])
        grades = json.loads(read(os.path.join(self.out, "pick-colour", "codex", "run-1", "grades.json")))
        self.assertEqual([c["status"] for c in grades["checks"]], ["pass", "pass", "pass"])

    def test_a_codex_turn_failure_is_a_run_error_that_keeps_its_message(self):
        write(os.path.join(self.bin, "codex"), FAKE_CODEX.replace('if "resume" not in args:', (
            'emit({"type": "error", "message": "Reconnecting... 1/5"})\n'
            'emit({"type": "turn.failed", "error": {"message": "You have hit your usage limit."}})\n'
            'sys.exit(1)\n'
            'if "resume" not in args:')), stat.S_IRWXU)
        self.run_with("codex")
        run = os.path.join(self.out, "pick-colour", "codex", "run-1")
        self.assertEqual(json.loads(read(os.path.join(run, "meta.json")))["status"], "error")
        self.assertIn("codex reported: You have hit your usage limit.", read(os.path.join(run, "stderr.txt")))
        events = [json.loads(line) for line in read(os.path.join(run, "events.jsonl")).splitlines()]
        self.assertEqual([e["text"] for e in events if e["kind"] == "error"],
                         ["Reconnecting... 1/5", "You have hit your usage limit."])
        grades = json.loads(read(os.path.join(run, "grades.json")))
        self.assertEqual(grades["overall"], "fail")
        self.assertEqual(grades["checks"][0], {"check": "run", "status": "fail", "why": "the run ended with error"})

    def test_claude_goes_through_the_sdk_driver_with_the_case_spec(self):
        done = self.run_with("claude")
        self.assertEqual(done.returncode, 0, done.stderr)
        run = os.path.join(self.out, "pick-colour", "claude", "run-1")
        workspace = os.path.join(run, "workspace")
        seen = json.loads(read(os.path.join(workspace, "seen-spec.json")))
        self.assertEqual(seen["argv"][-1], os.path.join(SCRIPTS, "claude_sdk.py"))
        self.assertEqual(seen["spec"]["answer_rounds"], 2)
        self.assertEqual(seen["spec"]["answers"], [{"question": "(?i)colour", "answer": "Blue"}])
        self.assertEqual(seen["spec"]["allowed_roots"][0], workspace)
        self.assertTrue(os.path.islink(os.path.join(workspace, ".claude", "skills")))
        meta = json.loads(read(os.path.join(run, "meta.json")))
        self.assertEqual((meta["status"], meta["stopped_at_question"], meta["answer_rounds"]), ("ok", True, 0))
        grades = json.loads(read(os.path.join(run, "grades.json")))
        self.assertEqual([c["status"] for c in grades["checks"]], ["pass", "fail", "pass"])

    def test_no_answers_stops_at_the_first_question(self):
        write(os.path.join(self.cases, "pick-colour.yaml"),
              CASE.format(id="pick-colour").replace("answer_rounds: 2", "answer_rounds: 0"))
        self.run_with("codex")
        run = os.path.join(self.out, "pick-colour", "codex", "run-1")
        self.assertTrue(json.loads(read(os.path.join(run, "meta.json")))["stopped_at_question"])
        self.assertFalse(os.path.exists(os.path.join(run, "workspace", "answered.txt")))
        self.assertEqual(json.loads(read(os.path.join(run, "grades.json")))["overall"], "fail")

    def test_results_never_go_into_the_repository(self):
        subprocess.run(["git", "init", "-q", os.path.join(self.top, "suite")], check=True)
        self.out = os.path.join(self.top, "suite", "results")
        done = self.run_with("codex")
        self.assertEqual(done.returncode, 1)
        self.assertIn("results never go there", done.stderr)
        self.assertFalse(os.path.exists(self.out))

    def test_grader_queue_verdicts_report_and_drift(self):
        write(os.path.join(self.cases, "pick-colour.yaml"), CASE.format(id="pick-colour") +
              "  - check: grader\n    question: Did it ask before writing?\n    show: [answered.txt]\n")
        self.run_with("codex")
        queue = [json.loads(line) for line in read(os.path.join(self.out, "grader-queue.jsonl")).splitlines()]
        self.assertEqual(len(queue), 2, "one grader question per arm")
        blob = json.dumps(queue)
        self.assertNotIn("codex", blob)
        self.assertNotIn(self.top, blob)
        self.assertEqual(queue[0]["files"], {"after: answered.txt": "Blue"})
        self.assertIn("| pick-colour | codex | 0/0 | 0 | 1 |", self.evals("report", self.out).stdout)
        for item in queue:
            self.assertIn("no queued item", self.evals("verdict", self.out, "nope", "pass").stderr)
            self.assertEqual(self.evals("verdict", self.out, item["item"], "pass", "--reason", "asked first")
                             .returncode, 0)
        self.assertEqual(read(os.path.join(self.out, "grader-queue.jsonl")), "")
        self.assertIn("| pick-colour | codex | 1/1 | 0 | 0 |", self.evals("report", self.out).stdout)
        old = self.out
        self.out = os.path.join(self.top, "results-2")
        write(os.path.join(self.bin, "codex"), FAKE_CODEX.replace("handle.write(args[-1])", "handle.write('Red')"),
              stat.S_IRWXU)
        self.run_with("codex")
        drift = self.evals("drift", old, self.out).stdout
        self.assertIn("| pick-colour | codex | 1/1 | 0/1 | REGRESSION |", drift)
        self.assertIn("| pick-colour | codex (no skill) | 1/1 | 0/1 | REGRESSION |", drift)

    def test_the_scripts_use_only_syntax_that_python_3_6_has(self):
        ast.parse(read(SCRIPT), feature_version=(3, 6))
        ast.parse(read(os.path.join(ROOT, "evals", "fixtures", "setup_case.py")), feature_version=(3, 6))
        ast.parse(read(os.path.join(SCRIPTS, "claude_sdk.py")))


class BaselineAndTriggerTest(unittest.TestCase):
    """The no-skill arm, the trigger checks, the trigger files and recorded usage."""

    def setUp(self):
        self.top = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.top)
        self.cases = os.path.join(self.top, "suite", "cases")
        self.triggers = os.path.join(self.top, "suite", "triggers")
        write(os.path.join(self.cases, "pick-colour.yaml"), CASE.format(id="pick-colour"))
        self.skills = os.path.join(self.top, "skills")
        write(os.path.join(self.skills, "demo", "SKILL.md"), "---\nname: demo\n---\n# Demo\n")
        write(os.path.join(self.skills, "other", "SKILL.md"), "---\nname: other\n---\n# Other\n")
        self.bin = os.path.join(self.top, "bin")
        write(os.path.join(self.bin, "codex"), FAKE_CODEX, stat.S_IRWXU)
        write(os.path.join(self.bin, "uv"), FAKE_UV, stat.S_IRWXU)
        self.home = os.path.join(self.top, "home")
        write(os.path.join(self.home, ".codex", "auth.json"), "{}")
        self.out = os.path.join(self.top, "results")

    def evals(self, *arguments):
        env = dict(os.environ, HOME=self.home, PATH=self.bin + os.pathsep + os.environ["PATH"])
        env.pop("CODEX_HOME", None)
        return subprocess.run([sys.executable, SCRIPT] + list(arguments), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, env=env, cwd=self.top)

    def run_cases(self, *extra):
        return self.evals("run", "--cases", self.cases, "--skills", self.skills, "--agent", "codex", "--out",
                          self.out, "--runs", "1", *extra)

    def test_every_case_runs_a_baseline_arm_without_its_skills(self):
        done = self.run_cases()
        self.assertEqual(done.returncode, 0, done.stderr)
        skill_run = os.path.join(self.out, "pick-colour", "codex", "run-1")
        base_run = os.path.join(self.out, "pick-colour", "codex-no-skill", "run-1")
        meta = json.loads(read(os.path.join(skill_run, "meta.json")))
        base = json.loads(read(os.path.join(base_run, "meta.json")))
        self.assertEqual((meta["arm"], meta["installed"]), ("skill", ["demo"]))
        self.assertEqual((base["arm"], base["installed"]), ("baseline", []))
        self.assertFalse(os.path.exists(os.path.join(base_run, "workspace", ".agents", "skills", "demo")))
        grades = json.loads(read(os.path.join(base_run, "grades.json")))
        self.assertEqual([c["status"] for c in grades["checks"]], ["pass", "pass", "n/a"])
        self.assertIn("demo not installed in this arm", grades["checks"][2]["why"])
        self.assertEqual(grades["overall"], "pass")
        report = self.evals("report", self.out).stdout
        self.assertIn("| pick-colour | codex | 1/1 | 0 | 0 |", report)
        self.assertIn("| pick-colour | codex (no skill) | 1/1 | 0 | 0 |", report)

    def test_a_case_with_baseline_false_skips_the_baseline_arm(self):
        text = CASE.format(id="pick-colour")
        write(os.path.join(self.cases, "pick-colour.yaml"),
              text.replace("skill: demo\n", "skill: demo\nbaseline: false\n", 1))
        done = self.run_cases()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(os.path.isdir(os.path.join(self.out, "pick-colour", "codex", "run-1")))
        self.assertFalse(os.path.exists(os.path.join(self.out, "pick-colour", "codex-no-skill")))
        self.assertNotIn("(no skill)", done.stdout)

    def test_the_trigger_checks_name_the_exact_set_of_loaded_skills(self):
        write(os.path.join(self.cases, "pick-colour.yaml"), """id: pick-colour
skill: demo
skills: [demo, other]
rule: demo/SKILL.md § Demo
situation:
  prompt: Do the thing.
  answer_rounds: 0
expectations:
  - check: skill_loaded
    skill: demo
  - check: skill_not_loaded
    skill: other
  - check: skills_loaded
    skills: [demo]
""")
        done = self.run_cases()
        self.assertEqual(done.returncode, 0, done.stderr)
        grades = json.loads(read(os.path.join(self.out, "pick-colour", "codex", "run-1", "grades.json")))
        self.assertEqual([c["status"] for c in grades["checks"]], ["pass", "pass", "pass"])
        base = json.loads(read(os.path.join(self.out, "pick-colour", "codex-no-skill", "run-1", "grades.json")))
        self.assertEqual([c["status"] for c in base["checks"]], ["n/a", "n/a", "n/a"])
        self.assertEqual(base["overall"], "n/a")
        write(os.path.join(self.cases, "pick-colour.yaml"), read(os.path.join(self.cases, "pick-colour.yaml"))
              .replace("skills: [demo]", "skills: [demo, other]"))
        self.run_cases()
        grades = json.loads(read(os.path.join(self.out, "pick-colour", "codex", "run-1", "grades.json")))
        self.assertEqual(grades["checks"][2]["status"], "fail")
        self.assertEqual(grades["checks"][2]["why"], "loaded: demo")
        write(os.path.join(self.cases, "pick-colour.yaml"), read(os.path.join(self.cases, "pick-colour.yaml"))
              .replace("skill: other\n", "skill: demo\n"))
        self.run_cases()
        grades = json.loads(read(os.path.join(self.out, "pick-colour", "codex", "run-1", "grades.json")))
        self.assertEqual(grades["checks"][1]["status"], "fail")
        self.assertEqual(grades["checks"][1]["why"], "demo was loaded")

    def test_trigger_files_are_checked(self):
        write(os.path.join(self.triggers, "demo.yaml"), "skill: demo\nshould_trigger:\n  - Plan a demo.\n"
              "should_not_trigger:\n  - Review a demo.\n")
        done = self.evals("check", self.cases, self.triggers)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("1 cases, 1 trigger files, 0 problems", done.stderr)
        write(os.path.join(self.triggers, "other.yaml"), "skill: wrong\ncolour: red\nshould_trigger: []\n")
        done = self.evals("check", self.triggers)
        self.assertEqual(done.returncode, 1)
        for part in ("skill is 'wrong' but the file is other.yaml", "unknown key 'colour'",
                     "should_trigger must be a non-empty list", "should_not_trigger must be a non-empty list"):
            self.assertIn(part, done.stderr)
        write(os.path.join(self.cases, "pick-colour.yaml"), CASE.format(id="pick-colour").replace(
            "skill: demo\n", "skill: demo\nbaseline: maybe\n", 1))
        done = self.evals("check", self.cases)
        self.assertIn("baseline must be true or false", done.stderr)

    def test_the_split_of_a_prompt_list_is_deterministic_and_sixty_forty(self):
        queries = ["Prompt {}".format(number) for number in range(10)]
        train = evals.split_queries("demo", queries, "train")
        test = evals.split_queries("demo", queries, "test")
        self.assertEqual(len(train), 6)
        self.assertEqual(len(test), 4)
        self.assertEqual(sorted(train + test), sorted(queries))
        self.assertEqual(train, evals.split_queries("demo", list(reversed(queries)), "train"))
        self.assertEqual(evals.split_queries("demo", queries, "all"), evals.split_queries("demo", queries, "all"))
        self.assertEqual(len(evals.split_queries("demo", queries, "all")), 10)

    def test_a_trigger_run_loads_the_named_skill_and_only_it(self):
        write(os.path.join(self.triggers, "demo.yaml"), "# demo\nskill: demo\nshould_trigger:\n"
              "  - Plan a demo experiment.\nshould_not_trigger:\n  - Review a demo report.\n")
        done = self.evals("trigger", "--triggers", self.triggers, "--skills", self.skills, "--agent", "codex",
                          "--out", self.out, "--runs", "1")
        self.assertEqual(done.returncode, 0, done.stderr)
        names = sorted(name for name in os.listdir(self.out) if os.path.isdir(os.path.join(self.out, name)))
        self.assertEqual(names, ["trigger-demo-should-1", "trigger-demo-should-not-1"])
        should = os.path.join(self.out, "trigger-demo-should-1", "codex", "run-1")
        self.assertEqual(json.loads(read(os.path.join(should, "grades.json")))["overall"], "pass")
        self.assertEqual(json.loads(read(os.path.join(should, "meta.json")))["installed"], ["demo", "other"])
        not_ = os.path.join(self.out, "trigger-demo-should-not-1", "codex", "run-1")
        grades = json.loads(read(os.path.join(not_, "grades.json")))
        self.assertEqual(grades["overall"], "fail")
        self.assertEqual(grades["checks"][0]["why"], "demo was loaded")
        self.assertTrue(os.path.isfile(os.path.join(not_, "case.yaml")))
        self.assertIn("should_not_trigger", read(os.path.join(self.triggers, "demo.yaml")))
        wrong = self.evals("trigger", "--triggers", self.triggers, "--skills", self.skills, "--agent", "codex",
                           "--out", self.out, "--skill", "other")
        self.assertEqual(wrong.returncode, 1)
        self.assertIn("no trigger file for that skill", wrong.stderr)
        split = self.evals("trigger", "--triggers", self.triggers, "--skills", self.skills, "--agent", "codex",
                           "--out", self.out, "--split", "train", "--setup-only")
        self.assertEqual(split.returncode, 0, split.stderr)
        empty = self.evals("trigger", "--triggers", self.triggers, "--skills", self.skills, "--agent", "codex",
                           "--out", self.out, "--split", "test", "--setup-only")
        self.assertEqual(empty.returncode, 1)
        self.assertIn("no trigger prompts to run", empty.stderr)

    def test_the_transcripts_usage_is_summed_into_the_meta_and_shown(self):
        self.assertEqual(evals.parse_usage("claude", [json.dumps({
            "type": "result", "total_cost_usd": 0.12, "usage": {
                "input_tokens": 100, "output_tokens": 20, "cache_creation_input_tokens": 5,
                "cache_read_input_tokens": 30}}), "{bad", json.dumps({"type": "system"})]),
            {"input": 135, "output": 20, "cost_usd": 0.12})
        self.assertEqual(evals.parse_usage("codex", [json.dumps({"type": "turn.completed",
                                                                 "usage": {"input_tokens": 10, "output_tokens": 5}}),
                                                     json.dumps({"type": "turn.completed",
                                                                 "usage": {"input_tokens": 10, "output_tokens": 5}})]),
                         {"input": 20, "output": 10})
        self.assertEqual(evals.parse_usage("opencode", [json.dumps({
            "type": "step_finish", "part": {"cost": 0.01, "tokens": {
                "input": 40, "output": 8, "reasoning": 2, "cache": {"read": 10, "write": 5}}}})]),
            {"input": 55, "output": 10, "cost_usd": 0.01})
        self.assertEqual(evals.parse_usage("codex", [json.dumps({"type": "turn.started"})]), {})
        write(os.path.join(self.bin, "codex"), FAKE_CODEX.replace(
            'emit({"type": "thread.started", "thread_id": "th_9"})',
            'emit({"type": "thread.started", "thread_id": "th_9"})\n'
            'emit({"type": "turn.completed", "usage": {"input_tokens": 1000, "output_tokens": 200}})'),
              stat.S_IRWXU)
        self.run_cases()
        meta = json.loads(read(os.path.join(self.out, "pick-colour", "codex", "run-1", "meta.json")))
        # The fake codex prints its usage on every invocation, and the run resumed for the answer.
        self.assertEqual(meta["usage"], {"input": 2000, "output": 400})
        report = self.evals("report", self.out).stdout
        self.assertIn("| Case | Agent | Passed | Failed | Pending | Seconds | Tokens | Cost | Failing checks |", report)
        self.assertRegex(report, r"\| pick-colour \| codex \| 1/1 \| 0 \| 0 \| [0-9.]+ s \| 2400 \| - \|")
        self.assertEqual(len(report.splitlines()[0].split("|")), len(report.splitlines()[2].split("|")))

    def test_the_repository_trigger_files_cover_the_pairs(self):
        found, problems = evals.load_triggers(os.path.join(ROOT, "evals", "triggers"))
        self.assertEqual(problems, [])
        names = sorted(spec["skill"] for path, spec in found)
        self.assertEqual(names, ["brainstorm", "experiment", "ingest", "investigate", "later", "literature",
                                 "review", "revise"])
        for path, spec in found:
            self.assertEqual(len(spec["should_trigger"]), 6, spec["skill"])
            self.assertEqual(len(spec["should_not_trigger"]), 6, spec["skill"])
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "skills", spec["skill"], "SKILL.md")))
        cases, trouble = evals.load_cases(CASES)
        self.assertEqual(trouble, [])
        triggers = [case for path, case in cases if case["id"].startswith("trigger-")]
        self.assertGreaterEqual(len(triggers), 10)
        for case in triggers:
            self.assertFalse(case.get("baseline", True), case["id"])
            self.assertEqual(case["situation"]["answer_rounds"], 0, case["id"])
            self.assertGreaterEqual(len(case["skills"]), 2, case["id"])
            checks = set(item["check"] for item in case["expectations"])
            self.assertTrue(checks <= {"skills_loaded", "skill_loaded", "skill_not_loaded"}, case["id"])


if __name__ == "__main__":
    unittest.main()
