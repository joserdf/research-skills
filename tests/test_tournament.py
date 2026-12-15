"""Tests for skills/harness/tournament.py. Standard library only, so they also run on Python 3.6."""

import ast
import datetime
import os
import re
import subprocess
import sys
import tempfile
import unittest

TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "harness")
SCRIPT = os.path.join(TOOLS, "tournament.py")
MATCH_HEADER = "| match | first | second | winner | reason |\n|---|---|---|---|---|\n"


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as handle:
        handle.write(text)


def read(path):
    with open(path) as handle:
        return handle.read()


def hypothesis(name, title="A title"):
    return (
        "### {}: {}\n\n**Question:** {}\n**Hypothesis:** It holds.\n**Prediction:** We see it.\n"
        "**Refutation:** We do not.\n**Prior evidence:** none found\n**Cost:** One day.\n\n"
    ).format(name, title, name.split("-")[0])


class TournamentTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.project = os.path.realpath(self.temporary.name)
        subprocess.run(["git", "init", "-q", self.project], check=True)
        made = self.run_script("new", "docking-ideas")
        self.assertEqual(made.returncode, 0, made.stderr)
        self.path = made.stdout.strip()

    def tearDown(self):
        self.temporary.cleanup()

    def run_script(self, *arguments):
        return subprocess.run(
            [sys.executable, SCRIPT] + list(arguments), cwd=self.project,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
        )

    def fill(self, questions, names, matches=""):
        text = read(self.path).replace("TITLE", "Docking ideas")
        text = re.sub(r"(## Idea\n)", r"\1\nScores might not rank poses.\n", text)
        rows = "".join("| {} | Question {}? |\n".format(q, q) for q in questions)
        text = text.replace("| id | question |\n|---|---|\n", "| id | question |\n|---|---|\n" + rows)
        text = re.sub(r"(## Matches\n)", lambda m: "".join(hypothesis(n) for n in names) + m.group(1), text)
        text = text.replace(MATCH_HEADER, MATCH_HEADER + matches)
        write(self.path, text)

    def play(self, pairs, start, winner=0):
        """Append one row per pair to the Matches table; the first or second of each pair wins."""
        rows = ""
        for number, (first, second) in enumerate(pairs, start):
            rows += "| {} | {} | {} | {} | Sharper prediction. |\n".format(number, first, second, (first, second)[winner])
        text = read(self.path)
        end = text.index("## Ratings")
        write(self.path, text[:end].rstrip("\n") + "\n" + rows + "\n" + text[end:])

    def pairs(self):
        out = self.run_script("pairs", self.path).stdout.split("\n")
        return [tuple(line.split()) for line in out if line and line != "no matches left to play"]

    def test_new_starts_a_brainstorm_that_does_not_pass_until_filled(self):
        name = datetime.date.today().isoformat() + "-docking-ideas.md"
        self.assertEqual(self.path, os.path.join(self.project, "brainstorms", name))
        result = self.run_script("check", self.path)
        self.assertEqual(result.returncode, 1)
        for message in ("the title line still reads TITLE", "the section Idea is empty", "there are no questions"):
            self.assertIn(message, result.stderr)
        self.assertEqual(self.run_script("new", "docking-ideas").returncode, 2)

    def test_three_hypotheses_play_every_pair_and_the_ratings_are_elo(self):
        self.fill(["q1"], ["q1-h1", "q1-h2", "q1-h3"])
        self.assertEqual(self.pairs(), [("q1-h1", "q1-h2"), ("q1-h1", "q1-h3"), ("q1-h2", "q1-h3")])
        unfinished = self.run_script("check", self.path)
        self.assertIn("the tournament of q1 is not finished", unfinished.stderr)
        self.play(self.pairs(), 1)
        self.assertEqual(self.pairs(), [])
        self.assertIn("does not match the matches; run tournament.py rate", self.run_script("check", self.path).stderr)
        self.assertEqual(self.run_script("rate", self.path).returncode, 0)
        text = read(self.path)
        self.assertIn("| 1 | q1-h1 | A title | 1031 | 2 | 0 | 0 |", text)
        self.assertIn("| 2 | q1-h2 | A title | 1000 | 1 | 1 | 0 |", text)
        self.assertIn("| 3 | q1-h3 | A title | 969 | 0 | 2 | 0 |", text)
        result = self.run_script("check", self.path)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_single_hypothesis_plays_nothing(self):
        self.fill(["q1"], ["q1-h1"])
        self.assertEqual(self.pairs(), [])
        self.run_script("rate", self.path)
        self.assertIn("nothing was played", read(self.path))
        self.assertEqual(self.run_script("check", self.path).returncode, 0)

    def test_many_hypotheses_play_swiss_rounds_without_repeats(self):
        names = ["q1-h{}".format(n) for n in range(1, 8)]
        self.fill(["q1"], names)
        played, rounds = [], 0
        while True:
            pairs = self.pairs()
            if not pairs:
                break
            flat = [name for pair in pairs for name in pair]
            self.assertEqual(len(flat), len(set(flat)), "one hypothesis twice in a round")
            self.play(pairs, len(played) + 1, winner=rounds % 2)
            played += pairs
            rounds += 1
            self.assertLess(rounds, 20)
        self.assertEqual(len(set(frozenset(pair) for pair in played)), len(played))
        self.assertLess(len(played), 21)  # fewer than the 21 of a round robin
        for name in names:
            self.assertGreaterEqual(sum(name in pair for pair in played), 4)  # ceil(log2 7) + 1
        self.run_script("rate", self.path)
        result = self.run_script("check", self.path)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_bad_hypotheses_matches_and_roadmap_rows_are_reported(self):
        bad = hypothesis("q1-h2").replace("**Cost:** One day.\n", "")
        self.fill(["q1", "q2"], ["q1-h1", "q9-h1"], matches=(
            "| 1 | q1-h1 | q1-h2 | q1-h3 | |\n"
            "| 3 | q1-h1 | q9-h1 | draw | Even. |\n"
        ))
        write(self.path, read(self.path).replace("## Matches", bad + "## Matches").replace(
            "| hypothesis | roadmap item |\n|---|---|\n", "| hypothesis | roadmap item |\n|---|---|\n| q5-h1 | |\n"))
        problems = self.run_script("check", self.path).stderr
        for message in ("q9-h1 belongs to no question", "q1-h2 lacks Cost", "the question q2 has no hypothesis",
                        "match 1: the winner must be", "match 1: the judge's reason is missing",
                        "match 3: matches are numbered", "match 3: a match is between two hypotheses of one question",
                        "the Roadmap names q5-h1, which is not a hypothesis", "the Roadmap row of q5-h1 names no item"):
            self.assertIn(message, problems)

    def test_the_script_uses_only_syntax_that_python_3_6_has(self):
        ast.parse(read(SCRIPT), feature_version=(3, 6))


if __name__ == "__main__":
    unittest.main()
