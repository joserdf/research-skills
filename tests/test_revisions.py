"""Tests for skills/harness/revisions.py. Standard library only, so they also run on Python 3.6."""

import ast
import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr

TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "harness")
SCRIPT = os.path.join(TOOLS, "revisions.py")
sys.path.insert(0, TOOLS)
import revisions  # noqa: E402

LIST = """1. [A2] line 12
   "the method, which was fast, and the data"
   problem: two claims in one sentence
   fix: split it

2. [R1] line 30
   "short. short. short."
   problem: three sentences of one length
   fix: join two

3. [I4] line 40
   "a robust framework"
   problem: inflated noun
   fix: method
"""

LOG = """# Patch log

**File:** `a.tex`
**Original:** `/gone/a.tex`
**Cap:** 40 words

## Patches

### 1. [A2] two claims in one sentence
- **Severity:** major
- **Where:** line 12
- **Fix:** split it
- **Status:** {one}

### 3. [I4] inflated noun
- **Severity:** minor
- **Where:** line 40
- **Fix:** method
- **Status:** {three}
"""


def write(path, text):
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


class RevisionsTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.folder = os.path.realpath(self.temporary.name)
        self.text = os.path.join(self.folder, "a.tex")
        write(self.text, "The text.\n")
        self.list = os.path.join(self.folder, "list.md")
        self.log = os.path.join(self.folder, "patches.md")
        write(self.list, LIST)
        self.record = self.text + ".revise.md"

    def tearDown(self):
        self.temporary.cleanup()

    def quiet(self, function, *arguments, **options):
        with redirect_stderr(io.StringIO()):
            return function(*arguments, **options)

    def run_once(self, one="applied", three="dropped: the author likes it", reasons=True):
        ledger = self.quiet(revisions.start, self.text)
        write(self.log, LOG.format(one=one, three=three))
        self.quiet(revisions.record, self.text, self.list, self.log)
        if reasons:
            write(self.record, read(self.record).replace("-- open", "-- declined: rhythm left out"))
        return ledger

    def test_a_run_records_fixed_declined_and_open_entries(self):
        ledger = self.run_once(reasons=False)
        self.assertIn("Nothing declined yet.", ledger)
        text = read(self.record)
        self.assertTrue(text.startswith("# Revise: a.tex\n"))
        self.assertIn('- 1. [A2] line 12, "the method, which was fast, and the data": two claims in one sentence '
                      "-- fixed", text)
        self.assertIn('- 2. [R1] line 30, "short. short. short.": three sentences of one length -- open', text)
        self.assertIn("- 3. [I4] line 40, \"a robust framework\": inflated noun -- declined: the author likes it",
                      text)
        found = " ".join(revisions.problems(self.text))
        self.assertIn("run 1: entries 2 are open", found)
        write(self.record, text.replace("-- open", "-- declined: rhythm left out"))
        self.assertEqual(revisions.problems(self.text), [])

    def test_the_next_run_gets_the_ledger_and_a_fourth_needs_the_users_words(self):
        self.run_once()
        ledger = self.run_once()
        self.assertIn("- run 1 #2 [R1] line 30", ledger)
        self.assertIn("-- declined: rhythm left out", ledger)
        self.assertIn("- run 1 #3 [I4]", ledger)
        self.assertNotIn("#1 [A2]", ledger)
        self.run_once()
        with self.assertRaises(revisions.Refusal) as refused:
            self.quiet(revisions.start, self.text)
        self.assertIn("already has 3 runs", str(refused.exception))
        self.quiet(revisions.start, self.text, "user:  one more,  please")
        self.assertIn("## Run 4\n\n**Date:** ", read(self.record))
        self.assertIn("**More:** user: one more, please\n", read(self.record))
        write(self.record, read(self.record).replace("**More:** user: one more, please\n", ""))
        found = " ".join(revisions.problems(self.text))
        self.assertIn("run 4: a run past the third needs the user's words", found)
        self.assertIn("run 4 has no entries", found)

    def test_a_run_never_recorded_is_started_again(self):
        self.quiet(revisions.start, self.text)
        self.quiet(revisions.start, self.text)
        self.assertEqual(read(self.record).count("## Run"), 1)

    def test_record_refuses_an_unsettled_log_and_a_run_not_started(self):
        with self.assertRaises(revisions.Refusal):
            self.quiet(revisions.record, self.text, self.list, None)
        self.quiet(revisions.start, self.text)
        write(self.log, LOG.format(one="escalated: needs a paragraph", three=""))
        with self.assertRaises(revisions.Refusal) as refused:
            self.quiet(revisions.record, self.text, self.list, self.log)
        self.assertIn("escalated or without a status: 1, 3", str(refused.exception))
        write(self.log, LOG.format(one="skipped: the passage is gone", three="applied"))
        self.quiet(revisions.record, self.text, self.list, self.log)
        self.assertIn("-- open", read(self.record).split("- 1. [A2]")[1].split("\n")[0])
        with self.assertRaises(revisions.Refusal) as refused:
            self.quiet(revisions.record, self.text, self.list, self.log)
        self.assertIn("no open run", str(refused.exception))

    def test_a_recurs_mark_must_name_an_entry_declined_before(self):
        self.run_once()
        self.quiet(revisions.start, self.text)
        write(self.list, LIST.replace("   fix: join two\n",
                                      "   fix: join two\n   recurs: run 1 #2: now five sentences in a row\n"))
        self.quiet(revisions.record, self.text, self.list, None)
        text = read(self.record).replace("-- open", "-- declined: still fine")
        write(self.record, text)
        self.assertIn("(recurs run 1 #2: now five sentences in a row)", text)
        self.assertEqual(revisions.problems(self.text), [])
        cases = {"(recurs run 1 #1: again)": "is not an entry the user declined",
                 "(recurs run 1 #2:)": "must say what is new",
                 "(recurs #2)": "a recurs mark reads"}
        for mark, expected in cases.items():
            write(self.record, text.replace("(recurs run 1 #2: now five sentences in a row)", mark))
            self.assertIn(expected, " ".join(revisions.problems(self.text)), mark)

    def test_the_command_line_exits_with_the_agreed_codes(self):
        def run(*arguments):
            return subprocess.run([sys.executable, "-I", SCRIPT] + list(arguments), cwd=self.folder,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        started = run("start", "a.tex")
        self.assertEqual(started.returncode, 0, started.stderr)
        self.assertIn("Nothing declined yet.", started.stdout)
        self.assertEqual(run("check", "a.tex").returncode, 1)
        self.assertEqual(run("record", "a.tex", "list.md").returncode, 0)
        write(self.record, read(self.record).replace("-- open", "-- declined: not now"))
        checked = run("check", "a.tex")
        self.assertEqual(checked.returncode, 0, checked.stderr)
        self.assertEqual(run("start", "a.tex", "--more", " ").returncode, 2)
        self.assertEqual(run("start", "missing.tex").returncode, 2)
        os.remove(self.record)
        os.chmod(self.folder, 0o555)  # the record cannot be written: a refusal, not a traceback
        try:
            unwritable = run("start", "a.tex")
        finally:
            os.chmod(self.folder, 0o755)
        self.assertEqual(unwritable.returncode, 2, unwritable.stderr)
        self.assertIn("revisions: cannot write", unwritable.stderr)
        self.assertNotIn("Traceback", unwritable.stderr)

    def test_the_script_uses_only_syntax_that_python_3_6_has(self):
        ast.parse(read(SCRIPT), feature_version=(3, 6))


if __name__ == "__main__":
    unittest.main()
