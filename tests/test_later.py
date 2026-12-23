"""Tests for skills/harness/later.py, the reading queue. Standard library only, so they also run on Python 3.6."""

import ast
import datetime
import os
import subprocess
import sys
import tempfile
import unittest

TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "harness")
SCRIPT = os.path.join(TOOLS, "later.py")
TEMPLATE = os.path.join(TOOLS, "literature-template", "LATER.md")
STATUS = os.path.join(TOOLS, "status.py")
RETRO = os.path.join(TOOLS, "retro.py")
TODAY = datetime.date.today().isoformat()
NAME = "2026-12-01-toy"
KEY = "doi:10.1000/xyz"
NOTE = """# Docking with graphs

## Reference

Silva et al. 2024. https://doi.org/10.1000/xyz

```bibtex
@article{2024-silva-gnn,
  title = {Docking with graphs},
  doi = {10.1000/XYZ},
}
```
"""
QUESTION = """# Question: {title}

**Status:** {status}

## Question

{question}

## Hypothesis

{hypothesis}

## Prediction

Top-1 success rises.

## Refutation

No rise on the core set.

## Prior evidence

None.

## Cost

One experiment.

## Experiments

None.

## Answer

None.
"""
IDS = {
    "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.org",
    "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.org",
}


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def question(title, status, text, hypothesis):
    return QUESTION.format(title=title, status=status, question=text, hypothesis=hypothesis)


class LaterTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.project = os.path.realpath(self.temporary.name)
        subprocess.run(["git", "init", "-q", self.project], check=True)
        write(os.path.join(self.project, "experiments", NAME, "README.md"), "# Experiment: Toy\n")
        write(os.path.join(self.project, "roadmap", "rescoring-help.md"), question(
            "Does rescoring help?", "open",
            "Does rescoring Vina poses with a learned potential improve docking success?",
            "A learned potential ranks native poses better than Vina."))
        write(os.path.join(self.project, "roadmap", "other-topic.md"), question(
            "Answered question", "answered", "Does solvent matter?", "Water matters."))
        self.queue = os.path.join(self.project, "literature", "later.md")
        write(self.queue, read(TEMPLATE))

    def tearDown(self):
        self.temporary.cleanup()

    def call(self, script, *arguments, **options):
        return subprocess.run([sys.executable, "-I", "-B", script] + list(arguments),
                              cwd=options.get("cwd", self.project), env=dict(os.environ, **IDS),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)

    def later(self, *arguments, **options):
        return self.call(SCRIPT, *arguments, **options)

    def add(self, key=KEY, by="project", phrase="Seen in a review of rescoring."):
        added = self.later("add", key, "--by", by, "--phrase", phrase)
        self.assertEqual(added.returncode, 0, added.stderr)
        self.assertEqual(added.stdout.splitlines()[0], self.queue)
        self.assertIn("shared.py commit", added.stdout)
        return added

    def triage(self, key=KEY, next_step="ingest", question="rescoring-help", **overrides):
        return self.later("triage", key, "--why-read", overrides.get("why_read", "Why read it."),
                          "--why-skip", overrides.get("why_skip", "Why skip it."),
                          "--priority", overrides.get("priority", "normal"), "--why", "Serves the question.",
                          "--question", question, "--next", next_step)

    def test_capture_triage_route_and_drop_close_entries_that_are_never_deleted(self):
        self.add()
        text = read(self.queue)
        self.assertIn("## {key}\n**Captured:** {today} by project: Seen in a review of rescoring.\n"
                      "**Status:** new\n".format(key=KEY, today=TODAY), text)
        listed = self.later("list")
        self.assertEqual(listed.returncode, 0)
        self.assertIn(KEY + "  [new]", listed.stdout)
        self.assertIn("warning: 1 untriaged entry; the oldest was captured 0 days ago", listed.stdout)
        # Routing needs a triage first.
        refused = self.later("route", KEY, "--to", "note:2024-silva-gnn")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("Triage {} first".format(KEY), refused.stderr)
        triaged = self.triage()
        self.assertEqual(triaged.returncode, 0, triaged.stderr)
        text = read(self.queue)
        self.assertIn("**Status:** triaged\n", text)
        self.assertIn("**Why read:** Why read it.\n**Why skip:** Why skip it.\n**Priority:** normal\n"
                      "**Why:** Serves the question.\n**Question:** rescoring-help\n**Next:** ingest\n", text)
        # The target must exist and have the kind Next names.
        refused = self.later("route", KEY, "--to", "note:2024-silva-gnn")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("does not exist in the project folder", refused.stderr)
        write(os.path.join(self.project, "literature", "notes", "2024-silva-gnn.md"), NOTE)
        refused = self.later("route", KEY, "--to", "search:literature/searches/2024-12-01-x.md")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("The Next step of {} is ingest, so it is routed to a note, not a search.".format(KEY),
                      refused.stderr)
        refused = self.later("route", KEY, "--to", "note:Not A Note")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("must be a note name such as 2024-silva-docking", refused.stderr)
        routed = self.later("route", KEY, "--to", "note:2024-silva-gnn")
        self.assertEqual(routed.returncode, 0, routed.stderr)
        self.assertIn("**Status:** routed: note:2024-silva-gnn\n", read(self.queue))
        # Routed entries leave the list but stay in the file and in list --all.
        self.assertIn("The queue holds no open entries.", self.later("list").stdout)
        self.assertIn(KEY, self.later("list", "--all").stdout)
        self.assertIn(KEY, read(self.queue))
        self.assertEqual(self.later("route", KEY, "--to", "note:2024-silva-gnn").returncode, 2)
        os.remove(os.path.join(self.project, "literature", "notes", "2024-silva-gnn.md"))
        broken = self.later("check")
        self.assertEqual(broken.returncode, 1)
        self.assertIn("the note target literature/notes/2024-silva-gnn.md does not exist in the project folder",
                      broken.stdout)
        # A broken queue blocks the other commands until it is fixed.
        refused = self.later("add", "topic:blocked", "--by", "project", "--phrase", "x")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("fix them first", refused.stderr)
        write(os.path.join(self.project, "literature", "notes", "2024-silva-gnn.md"), NOTE)
        self.assertEqual(self.later("check").returncode, 0)
        # Drop needs the user's reason, records the approval date, and keeps the entry.
        self.add("topic:active-learning", phrase="Came up in the brainstorm.")
        refused = self.later("drop", "topic:active-learning", "--why", " ")
        self.assertEqual(refused.returncode, 2)
        dropped = self.later("drop", "topic:active-learning", "--why", "Out of scope for now.")
        self.assertEqual(dropped.returncode, 0, dropped.stderr)
        self.assertIn("**Status:** dropped: Out of scope for now. (approved by the user {})\n".format(TODAY),
                      read(self.queue))
        self.assertIn("## topic:active-learning\n", read(self.queue))
        self.assertIn("topic:active-learning", self.later("list", "--all").stdout)

    def test_add_refuses_duplicates_in_the_queue_notes_records_and_investigations(self):
        write(os.path.join(self.project, "literature", "notes", "2024-silva-gnn.md"), NOTE)
        for key in ("doi:10.1000/xyz", "doi:https://doi.org/10.1000/XYZ"):
            refused = self.later("add", key, "--by", "project", "--phrase", "Seen again.")
            self.assertEqual(refused.returncode, 2)
            self.assertIn("the literature note 2024-silva-gnn already holds it", refused.stderr)
        write(os.path.join(self.project, "literature", "searches", "2024-12-01-gnn.csv"),
              "key,title,year,found_in,decision,reason,note\n"
              "arxiv:2401.00001,A paper,2024,q1,included,,\n")
        refused = self.later("add", "arxiv:2401.00001", "--by", NAME, "--phrase", "Found again.")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("the search records literature/searches/2024-12-01-gnn.csv already hold it", refused.stderr)
        report = os.path.join(self.project, "literature", "research", "2026-12-01-tools", "report.md")
        write(report, "# Tools\n\n## Papers to read\n\n| key | title | why | decision |\n|---|---|---|---|\n"
                      "| url:https://example.org/a | A | why | ingest |\n"
                      "| url:https://example.org/b | B | why | skip |\n"
                      "| url:https://example.org/c | C | why | later |\n")
        for path, decision in (("a", "ingest"), ("b", "skip")):
            refused = self.later("add", "url:https://example.org/" + path, "--by", "project", "--phrase", "x")
            self.assertEqual(refused.returncode, 2)
            self.assertIn("the investigation literature/research/2026-12-01-tools/report.md already decided it: "
                          + decision, refused.stderr)
        self.add("url:https://example.org/c", phrase="The one the investigation deferred.")
        # An entry already in the queue is refused, whatever else says.
        refused = self.later("add", "url:https://example.org/c", "--by", "project", "--phrase", "Again.")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("it is already in the queue as url:https://example.org/c", refused.stderr)
        # A pmid only matches the queue and the records.
        self.add("pmid:12345", phrase="A clinical paper.")
        refused = self.later("add", "pmid:12345", "--by", "project", "--phrase", "Again.")
        self.assertIn("already in the queue", refused.stderr)
        refused = self.later("add", "topic:one", "--by", "nothing", "--phrase", "x")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("--by must be project or the name of an experiment", refused.stderr)
        refused = self.later("add", "10.1000/plain", "--by", "project", "--phrase", "x")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("is not a key", refused.stderr)
        refused = self.later("add", "topic:two", "--by", "project", "--phrase", " ")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("why it came up", refused.stderr)
        self.add("topic:two", by=NAME, phrase="Noticed in the experiment.")

    def test_check_reports_the_form_and_the_triage_fields(self):
        self.add()
        self.assertEqual(self.later("check").returncode, 0)
        text = read(self.queue)
        text = text.replace("**Status:** new", "**Status:** done").replace(
            "by project:", "by ghost:")
        write(self.queue, text + "\nUnknown text.\n\n## {}\n**Captured:** {} by project: again\n"
              "**Status:** new\n".format(KEY, TODAY))
        found = self.later("check")
        self.assertEqual(found.returncode, 1)
        self.assertIn("Status must be new, triaged, routed: <kind>:<target> or dropped:", found.stdout)
        self.assertIn("Captured names ghost, which is neither project nor an experiment", found.stdout)
        self.assertIn("expected an entry heading '## <key>' or a '**Field:** value' line", found.stdout)
        self.assertIn("{} is in the queue twice".format(KEY), found.stdout)
        write(self.queue, "# Reading queue\n\n## {key}\n**Captured:** {today} by project: x\n"
              "**Status:** new\n**Priority:** high\n\n## topic:other\n**Captured:** {today} by project: y\n"
              "**Status:** triaged\n**Why read:** a\n**Priority:** urgent\n**Next:** read\n".format(
                  key=KEY, today=TODAY))
        found = self.later("check").stdout
        self.assertIn("a new entry has triage fields (Priority)", found)
        self.assertIn("a triaged entry needs Why skip, Why, Question", found)
        self.assertIn("Priority must be high, normal or low", found)
        self.assertIn("Next must be one of ingest, investigate, literature, brainstorm, drop", found)
        # An unknown field.
        write(self.queue, "# Reading queue\n\n## topic:x\n**Captured:** {} by project: y\n"
              "**Status:** new\n**Notes:** hello\n".format(TODAY))
        self.assertIn("unknown field 'Notes'", self.later("check").stdout)

    def test_triage_checks_the_question_and_rank_writes_fit_hints(self):
        self.add()
        refused = self.triage(question="no-such-question")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("There is no open roadmap question no-such-question", refused.stderr)
        refused = self.triage(question="other-topic")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("There is no open roadmap question other-topic", refused.stderr)
        refused = self.triage(question="Not a slug")
        self.assertIn("must be a roadmap question's slug or none", refused.stderr)
        refused = self.triage(why_read=" ")
        self.assertIn("Give every field", refused.stderr)
        triaged = self.triage(next_step="drop")
        self.assertEqual(triaged.returncode, 0, triaged.stderr)
        ranked = self.later("rank")
        self.assertEqual(ranked.returncode, 0, ranked.stderr)
        self.assertIn("**Fit words:** rescoring-help ", read(self.queue))
        # A second open question, in an experiment, ranks too; the answered one never does.
        write(os.path.join(self.project, "roadmap", "learned-potentials.md"), question(
            "Learned potentials", "in experiment " + NAME,
            "Does a learned potential improve docking?", "A learned potential ranks poses."))
        self.add("topic:learned-potential", phrase="A learned potential ranks poses.")
        self.assertEqual(self.later("triage", "topic:learned-potential", "--why-read", "a", "--why-skip", "b",
                                    "--priority", "high", "--why", "c", "--question", "none",
                                    "--next", "literature").returncode, 0)
        self.assertEqual(self.later("rank").returncode, 0)
        text = read(self.queue)
        self.assertNotIn("other-topic", text)
        self.assertIn("**Fit words:** learned-potentials ", text)
        agent = self.later("rank", "--agent", KEY, "--fit", "rescoring-help=0.7",
                           "--fit", "learned-potentials=0.25")
        self.assertEqual(agent.returncode, 0, agent.stderr)
        self.assertIn("**Fit agent:** rescoring-help 0.70, learned-potentials 0.25 (uncalibrated estimate, {})"
                      .format(TODAY), read(self.queue))
        refused = self.later("rank", "--agent", KEY, "--fit", "rescoring-help=1.5")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("a score from 0 to 1", refused.stderr)
        refused = self.later("rank", "--agent", KEY, "--fit", "other-topic=0.5")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("a score from 0 to 1", refused.stderr)
        refused = self.later("rank", "--fit", "rescoring-help=0.5")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("--fit goes with --agent", refused.stderr)
        self.assertEqual(self.later("check").returncode, 0)
        # The untriaged entry lists first, then by priority.
        self.add("topic:untriaged", phrase="Just captured.")
        lines = [line for line in self.later("list").stdout.splitlines()
                 if line.startswith(("topic:", "doi:"))]
        self.assertEqual(lines[0], "topic:untriaged  [new]")
        self.assertEqual(lines[1], "topic:learned-potential  [triaged] high -> literature")
        self.assertTrue(lines[2].startswith(KEY + "  [triaged] normal -> drop"))
        # An entry captured by an experiment lists under --by.
        self.add("topic:from-experiment", by=NAME, phrase="Found in the experiment.")
        self.assertIn("topic:from-experiment", self.later("list", "--by", NAME).stdout)
        self.assertNotIn(KEY, self.later("list", "--by", NAME).stdout)
        # A non-files roadmap backend is skipped with a warning.
        write(os.path.join(self.project, ".agents", "research.json"),
              '{"roadmap": {"backend": "github", "repo": "x/y"}}\n')
        warned = self.later("rank")
        self.assertEqual(warned.returncode, 0)
        self.assertIn("the roadmap is not kept in files; nothing ranked", warned.stdout)
        written = self.triage("topic:untriaged", question="rescoring-help")
        self.assertEqual(written.returncode, 0, written.stderr)
        self.assertIn("the roadmap is not kept in files, so the question rescoring-help was not checked",
                      written.stdout)

    def test_status_reports_the_untriaged_queue_and_a_broken_one(self):
        self.add()
        shown = self.call(STATUS, cwd=self.project)
        self.assertEqual(shown.returncode, 0, shown.stderr)
        self.assertIn("reading queue: 1 untriaged, the oldest captured 0 days ago (the later skill)", shown.stdout)
        write(self.queue, read(self.queue).replace("**Status:** new", "**Status:** done"))
        shown = self.call(STATUS, cwd=self.project)
        self.assertIn("reading queue: literature/later.md has problems; run later.py check", shown.stdout)

    def test_retro_later_lists_the_entries_captured_by_the_experiment(self):
        self.add("topic:mine", by=NAME, phrase="Came up here.")
        self.add("topic:other", phrase="Came up in another session.")
        self.add("topic:gone", by=NAME, phrase="Dropped since.")
        head, tail = read(self.queue).split("## topic:gone")
        write(self.queue, head + "## topic:gone" + tail.replace(
            "**Status:** new", "**Status:** dropped: off topic (approved by the user 2026-12-20)", 1))
        listed = self.call(RETRO, "later", cwd=os.path.join(self.project, "experiments", NAME))
        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertIn("topic:mine", listed.stdout)
        self.assertIn("Came up here.", listed.stdout)
        self.assertIn("topic:gone", listed.stdout)  # every entry the experiment captured, settled ones too
        self.assertNotIn("topic:other", listed.stdout)
        self.assertNotIn("problem:", listed.stdout)

    def test_the_queue_is_written_in_the_project_folder_from_a_worktree(self):
        tree = os.path.join(self.project, ".worktrees", NAME)
        subprocess.run(["git", "-C", self.project, "config", "commit.gpgsign", "false"], check=True)
        subprocess.run(["git", "-C", self.project, "add", "."], check=True)
        subprocess.run(["git", "-C", self.project, "-c", "user.name=t", "-c", "user.email=t@e",
                        "commit", "-q", "-m", "init"], check=True)
        subprocess.run(["git", "-C", self.project, "worktree", "add", "-q", "-b", NAME, tree], check=True)
        added = self.add(phrase="Seen in the worktree.")
        self.assertTrue(added.stdout.startswith(self.queue + "\n"))
        self.assertIn(KEY, read(self.queue))
        self.assertNotIn(KEY, read(os.path.join(tree, "literature", "later.md")))

    def test_the_script_uses_only_syntax_that_python_3_6_has(self):
        ast.parse(read(SCRIPT), feature_version=(3, 6))


if __name__ == "__main__":
    unittest.main()
