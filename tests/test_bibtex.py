"""Tests for skills/harness/bibtex.py. Standard library only, so they also run on Python 3.6. No network."""

import ast
import datetime
import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "harness")
SCRIPT = os.path.join(TOOLS, "bibtex.py")
TEMPLATE = os.path.join(TOOLS, "literature-template", "NOTE.md")
sys.path.insert(0, TOOLS)
import bibtex  # noqa: E402
import citations  # noqa: E402

# The answers doi.org gave on 2026-12-23: Crossref (one line) and DataCite for an arXiv DOI.
CROSSREF = (" @article{Rougier_2014, title={Ten Simple Rules for Better Figures}, volume={10}, ISSN={1553-7358}, "
            "url={http://dx.doi.org/10.1371/journal.pcbi.1003833}, DOI={10.1371/journal.pcbi.1003833}, number={9}, "
            "journal={PLoS Computational Biology}, publisher={Public Library of Science (PLoS)}, "
            "author={Rougier, Nicolas P. and Droettboom, Michael and Bourne, Philip E.}, year={2014}, month=Sept, "
            "pages={e1003833} }\n")
DATACITE = ("@misc{https://doi.org/10.48550/arxiv.1706.03762,\n  doi = {10.48550/ARXIV.1706.03762},\n"
            "  url = {https://arxiv.org/abs/1706.03762},\n  author = {Vaswani, Ashish and Shazeer, Noam},\n"
            "  keywords = {Computation and Language (cs.CL), FOS: Computer and information sciences},\n"
            "  title = {Attention Is All You Need},\n  publisher = {arXiv},\n  year = {2017},\n"
            "  copyright = {arXiv.org perpetual, non-exclusive license}\n}\n")
CROSSREF_DOI = "10.1371/journal.pcbi.1003833"
TODAY = datetime.date(2026, 12, 23)
ROUGIER = """@article{2014-rougier-figures,
  title = {Ten Simple Rules for Better Figures},
  volume = {10},
  issn = {1553-7358},
  doi = {10.1371/journal.pcbi.1003833},
  number = {9},
  journal = {PLoS Computational Biology},
  publisher = {Public Library of Science (PLoS)},
  author = {Rougier, Nicolas P. and Droettboom, Michael and Bourne, Philip E.},
  year = {2014},
  month = Sept,
  pages = {e1003833}
}"""


def write(path, text):
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


class Server(object):
    """A stand-in for doi.org: the answers it gives and the DOIs it was asked."""

    def __init__(self, answers=None, down=False):
        self.answers, self.down, self.asked = answers or {}, down, []

    def __call__(self, doi):
        self.asked.append(doi)
        if self.down:
            raise bibtex.Unreachable("doi.org could not be reached: no network")
        if doi not in self.answers:
            raise bibtex.Unreachable("doi.org has no DOI {}".format(doi))
        return self.answers[doi]


class BibtexTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.project = os.path.realpath(self.temporary.name)
        subprocess.run(["git", "init", "--quiet", self.project], check=True)
        os.makedirs(os.path.join(self.project, "literature", "notes"))
        self.note = os.path.join(self.project, "literature", "notes", "2014-rougier-figures.md")
        self.server = Server({CROSSREF_DOI: CROSSREF, "10.48550/arXiv.1706.03762": DATACITE})

    def tearDown(self):
        self.temporary.cleanup()

    def fetch(self, identifier, today=TODAY, server=None, **options):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = bibtex.fetch(identifier, today=today, project=self.project,
                                download_with=server or self.server, **options)
        return code, out.getvalue(), err.getvalue()

    def cache(self, doi=CROSSREF_DOI):
        return bibtex.cache_path(self.project, doi)

    def test_identifiers_become_the_doi_asked(self):
        cases = {"10.1371/journal.pcbi.1003833": CROSSREF_DOI,
                 "https://doi.org/10.1371/journal.pcbi.1003833": CROSSREF_DOI,
                 "doi:10.1371/journal.pcbi.1003833": CROSSREF_DOI,
                 "1706.03762": "10.48550/arXiv.1706.03762",
                 "arXiv:1706.03762v5": "10.48550/arXiv.1706.03762",
                 "arxiv:1706.03762": "10.48550/arXiv.1706.03762",
                 "https://arxiv.org/abs/1706.03762v2": "10.48550/arXiv.1706.03762",
                 "hep-th/9901001": "10.48550/arXiv.hep-th/9901001"}
        for given, expected in cases.items():
            self.assertEqual(bibtex.doi_of(given), expected, given)
        for wrong in ("silva 2024", "10.1371", "11.1234/x"):
            with self.assertRaises(bibtex.Refusal):
                bibtex.doi_of(wrong)

    def test_the_cache_file_is_the_doi_in_lower_case_with_unsafe_characters_escaped(self):
        self.assertEqual(os.path.basename(bibtex.cache_path(self.project, "10.1002/(SICI)1097-0258")),
                         "10.1002%2F%28sici%291097-0258.bib")
        self.assertEqual(os.path.dirname(self.cache()), os.path.join(self.project, "literature", "bibtex"))

    def test_the_entry_is_trimmed_one_field_per_line_and_the_server_answer_is_cached(self):
        code, out, _ = self.fetch(CROSSREF_DOI)
        self.assertEqual(code, 0)
        self.assertEqual(out, ROUGIER.replace("2014-rougier-figures", "Rougier_2014") + "\n")
        self.assertEqual(read(self.cache()), "% fetched 2026-12-23\n" + CROSSREF)
        code, out, _ = self.fetch("arXiv:1706.03762v5")
        self.assertEqual(code, 0)
        for gone in ("url", "keywords", "copyright"):
            self.assertNotIn(gone + " =", out)
        self.assertIn("  doi = {10.48550/ARXIV.1706.03762},\n", out)
        self.assertTrue(out.startswith("@misc{https://doi.org/10.48550/arxiv.1706.03762,\n"))

    def test_a_cached_answer_is_used_for_90_days_then_fetched_again(self):
        self.fetch(CROSSREF_DOI)
        self.fetch(CROSSREF_DOI, today=TODAY + datetime.timedelta(days=90))
        self.assertEqual(len(self.server.asked), 1)
        self.fetch(CROSSREF_DOI, today=TODAY + datetime.timedelta(days=91))
        self.assertEqual(len(self.server.asked), 2)
        self.assertTrue(read(self.cache()).startswith("% fetched 2027-03-24\n"))

    def test_an_old_answer_is_used_with_a_warning_when_doi_org_cannot_be_reached(self):
        self.fetch(CROSSREF_DOI)
        code, out, err = self.fetch(CROSSREF_DOI, today=TODAY + datetime.timedelta(days=100), server=Server(down=True))
        self.assertEqual(code, 0)
        self.assertIn("title = {Ten Simple Rules for Better Figures}", out)
        self.assertIn("using the entry fetched on 2026-12-23, 100 days ago", err)
        self.assertTrue(read(self.cache()).startswith("% fetched 2026-12-23\n"))
        with self.assertRaises(bibtex.Refusal) as refused:
            self.fetch("10.1234/unknown")
        self.assertIn("doi.org has no DOI 10.1234/unknown", str(refused.exception))
        self.assertFalse(os.path.exists(self.cache("10.1234/unknown")))

    def test_an_entry_without_the_doi_asked_is_refused(self):
        wrong = Server({CROSSREF_DOI: CROSSREF.replace("DOI={10.1371/journal.pcbi.1003833}",
                                                       "DOI={10.1371/journal.pcbi.9999999}")})
        with self.assertRaises(bibtex.Refusal) as refused:
            self.fetch(CROSSREF_DOI, server=wrong)
        self.assertIn("has doi 10.1371/journal.pcbi.9999999, not the 10.1371/journal.pcbi.1003833 asked",
                      str(refused.exception))
        os.remove(self.cache())
        missing = Server({CROSSREF_DOI: CROSSREF.replace(" DOI={10.1371/journal.pcbi.1003833},", "")})
        with self.assertRaises(bibtex.Refusal) as refused:
            self.fetch(CROSSREF_DOI, server=missing)
        self.assertIn("has no doi field", str(refused.exception))

    def test_fields_in_quotes_concatenations_and_nested_braces_are_read(self):
        kind, key, fields = bibtex.parse('@Book{k, title = "A {B} c", note = {x {y} z} # " end",\n'
                                         '  year = 2001,\n  doi={10.1/x}}')
        self.assertEqual((kind, key), ("book", "k"))
        self.assertEqual(fields, [("title", '"A {B} c"'), ("note", '{x {y} z} # " end"'), ("year", "2001"),
                                  ("doi", "{10.1/x}")])
        for broken in ("@article{k, title = {open", "no entry here", "@article{k, = {x}}"):
            with self.assertRaises(bibtex.Refusal):
                bibtex.parse(broken)

    def test_a_note_without_a_block_gets_the_entry_at_the_end_of_its_reference_section(self):
        write(self.note, read(TEMPLATE).replace("# TITLE", "# Ten simple rules"))
        code, out, err = self.fetch(CROSSREF_DOI, note="2014-rougier-figures")
        self.assertEqual(code, 0, err)
        self.assertEqual(out, ROUGIER + "\n")
        text = read(self.note)
        self.assertIn("Reports and papers cite the note by that key. -->\n\n```bibtex\n" + ROUGIER
                      + "\n```\n\n## Takeaway\n", text)
        self.assertEqual(citations.entry_of("2014-rougier-figures", text), (ROUGIER, []))
        self.assertIn("literature/bibtex/10.1371%2Fjournal.pcbi.1003833.bib", err)
        code, _, err = self.fetch(CROSSREF_DOI, note="2014-rougier-figures")
        self.assertEqual(code, 0)
        self.assertIn("already holds this entry", err)
        self.assertEqual(read(self.note), text)

    def test_another_entry_in_the_note_is_shown_and_replaced_only_when_asked(self):
        old = ROUGIER.replace("  pages = {e1003833}\n", "  pages = {1--7}\n")
        write(self.note, "# Rules\n\n## Reference\n\nRougier et al.\n\n```bibtex\n" + old + "\n```\n\n## Takeaway\n\nX.\n")
        before = read(self.note)
        code, out, _ = self.fetch(CROSSREF_DOI, note="2014-rougier-figures")
        self.assertEqual(code, 1)
        self.assertIn("--- in the note\n" + old, out)
        self.assertIn("--- from doi.org\n" + ROUGIER, out)
        self.assertEqual(read(self.note), before)
        code, _, _ = self.fetch(CROSSREF_DOI, note="2014-rougier-figures", replace=True)
        self.assertEqual(code, 0)
        self.assertEqual(read(self.note), before.replace(old, ROUGIER))

    def test_refusals_for_notes(self):
        with self.assertRaises(bibtex.Refusal):
            self.fetch(CROSSREF_DOI, replace=True)
        with self.assertRaises(bibtex.Refusal):
            self.fetch(CROSSREF_DOI, note="../escape")
        with self.assertRaises(bibtex.Refusal) as refused:
            self.fetch(CROSSREF_DOI, note="2014-rougier-figures")
        self.assertIn("write the note first", str(refused.exception))
        write(self.note, "# Rules\n\n## Takeaway\n\nX.\n")
        with self.assertRaises(bibtex.Refusal) as refused:
            self.fetch(CROSSREF_DOI, note="2014-rougier-figures")
        self.assertIn("no '## Reference' section", str(refused.exception))

    def test_the_command_line_reads_a_fresh_cache_without_the_network_and_refuses_with_exit_2(self):
        os.makedirs(os.path.dirname(self.cache()))
        write(self.cache(), "% fetched {}\n{}".format(datetime.date.today().isoformat(), CROSSREF))
        os.makedirs(os.path.join(self.project, "sub"))

        def run(*arguments):
            return subprocess.run([sys.executable, "-I", SCRIPT] + list(arguments),
                                  cwd=os.path.join(self.project, "sub"), stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, universal_newlines=True)
        done = run("fetch", "https://doi.org/" + CROSSREF_DOI.upper())
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("@article{Rougier_2014,\n", done.stdout)
        refused = run("fetch", "not a doi")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("bibtex: 'not a doi' is neither a DOI", refused.stderr)
        self.assertNotIn("Traceback", refused.stderr)
        outside = tempfile.TemporaryDirectory()
        try:
            alone = subprocess.run([sys.executable, "-I", SCRIPT, "fetch", CROSSREF_DOI], cwd=outside.name,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        finally:
            outside.cleanup()
        self.assertEqual(alone.returncode, 2)
        self.assertIn("not inside a git repository", alone.stderr)

    def test_the_script_uses_only_syntax_that_python_3_6_has(self):
        ast.parse(read(SCRIPT), feature_version=(3, 6))


if __name__ == "__main__":
    unittest.main()
