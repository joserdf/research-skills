"""Conventions that hold for every script and skill in the repository. Standard library only."""

import ast
import glob
import os
import re
import sys
import unittest

sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


class ConventionsTest(unittest.TestCase):
    @unittest.skipIf(sys.version_info < (3, 8), "feature_version needs Python 3.8 or later")
    def test_every_script_and_test_uses_python_3_6_syntax(self):
        paths = sorted(glob.glob(os.path.join(ROOT, "skills", "**", "*.py"), recursive=True)
                       + glob.glob(os.path.join(ROOT, "tests", "**", "*.py"), recursive=True))
        self.assertTrue(paths)
        for path in paths:
            with self.subTest(path=os.path.relpath(path, ROOT)):
                ast.parse(read(path), filename=path, feature_version=(3, 6))

    def test_every_skill_description_says_when_to_use_it(self):
        skills = sorted(glob.glob(os.path.join(ROOT, "skills", "*", "SKILL.md")))
        self.assertTrue(skills)
        for path in skills:
            match = re.match(r"---\n(.*?)\n---\n", read(path), flags=re.DOTALL)
            found = re.search(r"^description: (.*)$", match.group(1), flags=re.MULTILINE) if match else None
            self.assertIn("Use when", found.group(1) if found else "", path)


if __name__ == "__main__":
    unittest.main()
