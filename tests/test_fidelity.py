"""Tests for skills/revise/scripts/fidelity.py. Standard library only."""

import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "skills", "revise", "scripts", "fidelity.py")
BEFORE = (
    "We measured an accuracy of 0.93 on 1,200 images, 4.5 ms per image \\cite{smith2020,lee2021}.\n"
    "The model may generalise to other sets (see Figure~\\ref{fig:curve}).\n"
    "The loss is $L = -\\sum_i y_i \\log p_i$, computed by `train.py`.\n"
    "As the authors put it, \u201cno free lunch\u201d holds here [data](https://example.org/data).\n"
    "% a comment with 42 in it is ignored\n"
)


class FidelityTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.before = os.path.join(self.temporary.name, "before.tex")
        self.after = os.path.join(self.temporary.name, "after.tex")
        with open(self.before, "w", encoding="utf-8") as handle:
            handle.write(BEFORE)

    def tearDown(self):
        self.temporary.cleanup()

    def check(self, after):
        with open(self.after, "w", encoding="utf-8") as handle:
            handle.write(after)
        return subprocess.run(
            [sys.executable, SCRIPT, self.before, self.after],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
        )

    def test_a_reworded_text_that_keeps_everything_passes(self):
        after = BEFORE.replace("We measured an accuracy of", "Accuracy was").replace(
            "holds here", "applies")
        result = self.check(after)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("nothing protected changed", result.stderr)

    def test_a_changed_number_fails(self):
        result = self.check(BEFORE.replace("0.93", "0.95"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("dropped number '0.93'", result.stderr)
        self.assertIn("added number '0.95'", result.stderr)

    def test_a_number_keeps_its_unit(self):
        result = self.check(BEFORE.replace("4.5 ms", "4.5 s"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("dropped number '4.5 ms'", result.stderr)

    def test_a_dropped_citation_key_fails(self):
        result = self.check(BEFORE.replace("\\cite{smith2020,lee2021}", "\\cite{smith2020}"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("dropped citation, reference or label key 'lee2021'", result.stderr)

    def test_changed_math_code_link_and_quotation_fail(self):
        after = (BEFORE.replace("\\log p_i", "\\log q_i").replace("`train.py`", "`fit.py`")
                 .replace("https://example.org/data", "https://example.org/other")
                 .replace("\u201cno free lunch\u201d", "\u201cno lunch\u201d"))
        result = self.check(after)
        self.assertEqual(result.returncode, 1)
        for kind in ("inline math", "inline code", "link target", "direct quotation"):
            self.assertIn("dropped " + kind, result.stderr)

    def test_comments_are_ignored(self):
        result = self.check(BEFORE.replace("with 42 in it", "with 7 in it"))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_dropped_hedge_warns_without_failing(self):
        result = self.check(BEFORE.replace("may generalise", "generalises"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("warning: hedge 'may': 1 before, 0 after", result.stderr)

    def test_portuguese_hedges_and_decimal_commas(self):
        with open(self.before, "w", encoding="utf-8") as handle:
            handle.write("O modelo pode atingir 0,93 de acurácia, o que sugere robustez.\n")
        result = self.check("O modelo atinge 0,93 de acurácia, o que mostra robustez.\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("hedge 'pode': 1 before, 0 after", result.stderr)
        self.assertIn("hedge 'sugere': 1 before, 0 after", result.stderr)
        result = self.check("O modelo pode atingir 0,95 de acurácia, o que sugere robustez.\n")
        self.assertEqual(result.returncode, 1)
        self.assertIn("dropped number '0,93'", result.stderr)

    def test_a_missing_file_is_refused(self):
        result = subprocess.run(
            [sys.executable, SCRIPT, self.before, os.path.join(self.temporary.name, "none.tex")],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("cannot read", result.stderr)


if __name__ == "__main__":
    unittest.main()
