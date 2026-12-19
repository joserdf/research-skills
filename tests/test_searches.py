"""Tests for skills/harness/searches.py. Standard library only, so they also run on Python 3.6."""

import ast
import datetime
import os
import re
import subprocess
import sys
import tempfile
import unittest

TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "harness")
SCRIPT = os.path.join(TOOLS, "searches.py")
CLAIMCHECK = os.path.join(TOOLS, "claimcheck.py")
HEADER = "key,title,year,found_in,decision,reason,note\n"
RECORDS = HEADER + (
    "doi:10.1/a,Docking A,2024,openalex;pubmed,included,,2024-silva-docking\n"
    "doi:10.1/b,Docking B,2023,openalex,excluded-screening,off-topic,\n"
    "arxiv:2401.1,Docking C,2024,pubmed,excluded-full-text,no-full-text,\n"
)
QUERIES = (
    "| id | database | query | date | reported | retrieved |\n|---|---|---|---|---|---|\n"
    "| openalex | OpenAlex | docking AND scoring | 2026-12-01 | 900 | 2 |\n"
    "| pubmed | PubMed | docking[tiab] | 2026-12-01 | 40 | 2 |\n"
)
MATRIX = (
    "| note | design | data | finding | limits |\n|---|---|---|---|---|\n"
    "| 2024-silva-docking | benchmark | PDBbind | Vina ranks poses well | one target class |\n"
)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as handle:
        handle.write(text)


def read(path):
    with open(path) as handle:
        return handle.read()


class SearchesTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.project = os.path.realpath(self.temporary.name)
        subprocess.run(["git", "init", "-q", self.project], check=True)
        write(os.path.join(self.project, "literature", "notes", "2024-silva-docking.md"), "# A note\n")
        made = self.run_script("new", "docking-scores")
        self.assertEqual(made.returncode, 0, made.stderr)
        self.search = made.stdout.strip()
        self.records = self.search[:-3] + ".csv"

    def tearDown(self):
        self.temporary.cleanup()

    def run_script(self, *arguments):
        return subprocess.run(
            [sys.executable, SCRIPT] + list(arguments), cwd=self.project,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
        )

    def fill(self):
        text = read(self.search).replace("TITLE", "Docking scores")
        text = re.sub(r"(## Question\n)", r"\1\nDo docking scores rank poses?\n", text)
        text = re.sub(r"(## Criteria\n)", r"\1\nIncluded: benchmarks. Excluded: `off-topic`, `no-benchmark`.\n", text)
        text = text.replace("| id | database | query | date | reported | retrieved |\n|---|---|---|---|---|---|\n", QUERIES)
        text = text.replace("| note | design | data | finding | limits |\n|---|---|---|---|---|\n", MATRIX)
        text = re.sub(r"(## Review\n)", r"\1\nVina ranks poses well [2024-silva-docking].\n", text)
        text = re.sub(r"(## Gaps\n)", r"\1\nNo study beyond kinases.\n", text)
        write(self.search, text)
        write(self.records, RECORDS)
        flowed = self.run_script("flow", self.search)
        self.assertEqual(flowed.returncode, 0, flowed.stderr)

    def problems(self):
        result = self.run_script("check", self.search)
        self.assertEqual(result.returncode, 1, result.stdout)
        return result.stderr

    def test_new_starts_both_files_in_the_project_folder(self):
        name = datetime.date.today().isoformat() + "-docking-scores"
        self.assertEqual(self.search, os.path.join(self.project, "literature", "searches", name + ".md"))
        self.assertEqual(read(self.records), HEADER)
        self.assertIn("**Date:** " + datetime.date.today().isoformat(), read(self.search))
        self.assertEqual(self.run_script("new", "docking-scores").returncode, 2)
        self.assertEqual(self.run_script("new", "Bad Slug").returncode, 2)

    def judge(self, verdict):
        """Pair the Review's sentences with their notes and give each the verdict, as a fresh agent would."""
        paired = subprocess.run([sys.executable, "-B", CLAIMCHECK, "pairs", self.search], cwd=self.project,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(paired.returncode, 0, paired.stderr)
        claims = self.search[:-3] + ".claims.md"
        write(claims, read(claims).replace("- **Verdict:** \n", "- **Verdict:** {}\n".format(verdict)))
        return claims

    def test_a_finished_search_is_complete(self):
        self.fill()
        self.assertIn("no claims file", self.problems())
        claims = self.judge("supported")
        result = self.run_script("check", self.search, claims)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.count("complete"), 1)

    def test_unsupported_review_claims_and_bare_uncertain_marks_are_problems(self):
        self.fill()
        claims = self.judge("unsupported: the note says nothing about ranking")
        self.assertIn("unsupported: the note says nothing about ranking", self.problems())
        write(self.search, read(self.search).replace("| PDBbind |", "| PDBbind [uncertain] |"))
        self.assertIn("marks data [uncertain] without saying why", self.problems())
        write(self.search, read(self.search).replace("[uncertain]", "[uncertain: a subset, not named]"))
        write(claims, read(claims).replace("unsupported: the note says nothing about ranking",
                                           "partial: one target class only"))
        result = self.run_script("check", self.search)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("partial: one target class only", result.stdout)
        self.assertIn("uncertain: 2024-silva-docking: matrix data", result.stdout)

    def test_the_flow_counts_come_from_the_records(self):
        self.fill()
        text = read(self.search)
        for line in ("| Identified | 4 |", "| Duplicates removed | 1 |", "| Screened | 3 |", "| Excluded at screening | 1 |",
                     "| Assessed in full text | 2 |", "| Excluded in full text | 1 |", "| Included | 1 |",
                     "Excluded at screening: off-topic 1.", "```mermaid", "OpenAlex 2<br/>PubMed 2"):
            self.assertIn(line, text)
        self.assertNotIn("Awaiting", text)

    def test_a_flow_edited_by_hand_or_left_stale_is_a_problem(self):
        self.fill()
        write(self.search, read(self.search).replace("| Included | 1 |", "| Included | 5 |"))
        self.assertIn("does not match the records; run searches.py flow", self.problems())

    def test_retrieved_must_match_the_records_that_name_the_query(self):
        self.fill()
        write(self.search, read(self.search).replace("| 900 | 2 |", "| 900 | 3 |"))
        self.assertIn("query openalex: retrieved is 3, but 2 records name it", self.problems())

    def test_each_kind_of_record_problem_is_reported(self):
        self.fill()
        write(self.records, HEADER + (
            "doi:10.1/a,A,2024,openalex;pubmed,included,,2024-nobody-here\n"
            "doi:10.1/a,A again,2024,openalex,,,\n"
            "isbn:123,B,2023,pubmed,excluded-screening,,\n"
            "doi:10.1/c,C,2023,ghost,excluded-full-text,too-old,\n"
            "doi:10.1/d,D,2023,pubmed,full-text,,\n"
            "doi:10.1/e,E,2023,pubmed,maybe,,\n"
        ))
        problems = self.problems()
        for message in ("the note 2024-nobody-here is not in literature/notes/", "doi:10.1/a is listed twice",
                        "the key must read doi:", "an excluded record needs a reason",
                        "the reason too-old is not named in the Criteria", "the Queries table lacks: ghost",
                        "1 record(s) await screening", "1 record(s) await the full-text decision",
                        "the decision must be one of"):
            self.assertIn(message, problems)

    def test_the_matrix_must_list_exactly_the_included_notes(self):
        self.fill()
        write(self.search, read(self.search).replace("| 2024-silva-docking | benchmark", "| 2023-other-paper | benchmark"))
        problems = self.problems()
        self.assertIn("lacks the included notes 2024-silva-docking", problems)
        self.assertIn("notes that are not included: 2023-other-paper", problems)

    def test_the_review_cites_only_existing_notes(self):
        self.fill()
        write(self.search, read(self.search).replace("[2024-silva-docking].", "[2024-silva-docking] [2022-made-up]."))
        self.assertIn("the Review cites [2022-made-up], which has no note", self.problems())
        write(self.search, read(self.search).replace(" [2024-silva-docking] [2022-made-up].", "."))
        self.assertIn("the Review cites no note", self.problems())

    def test_the_template_as_it_is_copied_does_not_pass(self):
        problems = self.problems()
        self.assertIn("the title line still reads TITLE", problems)
        self.assertIn("the section Question is empty", problems)

    def test_the_script_uses_only_syntax_that_python_3_6_has(self):
        ast.parse(read(SCRIPT), feature_version=(3, 6))


if __name__ == "__main__":
    unittest.main()
