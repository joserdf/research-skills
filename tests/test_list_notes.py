"""Tests for skills/harness/list_notes.py. Standard library only, so they also run on Python 3.6."""

import ast
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "harness")
PLACE = ".agents/skills/harness"
SCRIPT = os.path.join(TOOLS, "list_notes.py")
HEADINGS = "Reference; Takeaway; Method; Evidence; Limits; Use in this project; Open questions"


def template():
    with open(os.path.join(TOOLS, "literature-template", "NOTE.md")) as handle:
        return handle.read()


def bibtex(key, identifier="doi = {10.1000/xyz}"):
    return "```bibtex\n@article{%s,\n  title = {A paper},\n  %s,\n}\n```" % (key, identifier)


def note(title="A paper", takeaway="It works on small data. It fails on large data.", key=None):
    """The template with a title and some text under every heading, and a BibTeX entry when a key is given."""
    text = re.sub(r"(?m)^(## .+)$", r"\1\n\nSome text.", template().replace("TITLE", title))
    if key:
        text = text.replace("## Reference\n\nSome text.", "## Reference\n\nSome text.\n\n" + bibtex(key))
    return text.replace("## Takeaway\n\nSome text.", "## Takeaway\n\n" + takeaway)


class ListNotesTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.project = os.path.realpath(self.temporary.name)
        shutil.copytree(TOOLS, os.path.join(self.project, PLACE))
        self.notes = os.path.join(self.project, "literature", "notes")
        os.makedirs(self.notes)

    def tearDown(self):
        self.temporary.cleanup()

    def write(self, name, text):
        with open(os.path.join(self.notes, name), "w") as handle:
            handle.write(text)

    def list_notes(self, cwd=None):
        return subprocess.run(
            [sys.executable, os.path.join(self.project, PLACE, "list_notes.py")],
            cwd=cwd or self.project,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,
        )

    def assert_problem(self, text):
        result = self.list_notes()
        self.assertEqual(result.returncode, 1)
        self.assertIn(text, result.stderr)

    def test_the_template_has_the_agreed_headings(self):
        self.assertEqual("; ".join(re.findall(r"(?m)^## (.+)$", template())), HEADINGS)

    def test_it_prints_one_line_for_each_note_in_the_order_of_their_names(self):
        self.write("2024-silva-docking.md", note(takeaway="Docking improves\nwith more poses. But only up to 50.",
                                                 key="2024-silva-docking"))
        self.write("2021-souza-folding.md", note(takeaway="Is folding solved? Not for complexes.",
                                                 key="2021-souza-folding"))
        result = self.list_notes()
        self.assertEqual(result.returncode, 0, result.stderr)
        expected = "2021-souza-folding: Is folding solved?\n2024-silva-docking: Docking improves with more poses.\n"
        self.assertEqual(result.stdout, expected)
        self.assertEqual(result.stderr, "")

    def test_it_can_be_called_from_any_folder(self):
        self.write("2024-silva-docking.md", note())
        result = self.list_notes(cwd=self.notes)
        self.assertEqual(result.stdout, "2024-silva-docking: It works on small data.\n")

    def test_a_project_without_notes_gives_an_empty_list(self):
        shutil.rmtree(os.path.join(self.project, "literature"))
        result = self.list_notes()
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def test_a_note_as_the_template_comes_is_listed_with_its_problems(self):
        self.write("2024-silva-docking.md", template())
        result = self.list_notes()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "2024-silva-docking: \n")
        self.assertIn("the first line must read '# <title of the paper>'", result.stderr)
        self.assertIn("2024-silva-docking.md: the section 'Takeaway' is empty.", result.stderr)

    def test_a_note_with_other_headings_is_a_problem(self):
        self.write("2024-silva-docking.md", note().replace("## Limits", "## Limitations and unresolved issues"))
        self.assert_problem("the headings must be exactly these, in this order: " + HEADINGS)

    def test_a_note_with_a_name_of_another_form_is_a_problem(self):
        self.write("Silva2024.md", note())
        self.assert_problem("Silva2024.md: the name must read <year>-<first author>-<slug>.md")

    def test_every_problem_of_every_note_is_listed(self):
        self.write("2024-silva-docking.md", note().replace("## Method\n\nSome text.", "## Method\n"))
        self.write("2021-souza-folding.md", note().replace("# A paper", "# "))
        result = self.list_notes()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(len([line for line in result.stderr.splitlines() if line.startswith("  - ")]), 2)

    def test_a_note_without_bibtex_is_only_a_warning(self):
        self.write("2024-silva-docking.md", note())
        result = self.list_notes()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("warning: no ```bibtex block, so these cannot be cited yet: 2024-silva-docking.", result.stderr)

    def test_a_bibtex_key_other_than_the_name_is_a_problem(self):
        self.write("2024-silva-docking.md", note(key="silva2024"))
        self.assert_problem("the BibTeX key is 'silva2024'; it must be the name of the note, '2024-silva-docking'")

    def test_a_bibtex_entry_needs_an_identifier(self):
        text = note(key="2024-silva-docking").replace("doi = {10.1000/xyz}", "year = {2024}")
        self.write("2024-silva-docking.md", text)
        self.assert_problem("the BibTeX entry needs a doi field, or eprint or url")

    def test_an_arxiv_entry_without_doi_is_accepted(self):
        text = note(key="2024-silva-docking").replace("doi = {10.1000/xyz}", "eprint = {2401.00001}")
        self.write("2024-silva-docking.md", text)
        self.assertEqual(self.list_notes().returncode, 0)

    def test_the_scripts_use_only_syntax_that_python_3_6_has(self):
        for name in ("list_notes.py", "citations.py"):
            with open(os.path.join(TOOLS, name)) as handle:
                ast.parse(handle.read(), feature_version=(3, 6))


if __name__ == "__main__":
    unittest.main()
