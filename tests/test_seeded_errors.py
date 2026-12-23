"""Real-CLI seeded-error cases and negative tests of their oracle. Stdlib only."""

import ast
import contextlib
import importlib.util
import io
import os
import subprocess
import sys
import unittest
from unittest import mock

sys.dont_write_bytecode = True
SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "seeded_errors", "benchmark.py")
SPEC = importlib.util.spec_from_file_location("seeded_error_benchmark", SCRIPT)
if SPEC is None or SPEC.loader is None:
    raise ImportError("cannot load " + SCRIPT)
benchmark = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(benchmark)


class SeededErrorCases(unittest.TestCase):
    """One test per case, so a fixture failure cannot skip the remaining gates."""


def case_test(item):
    def test(self):
        result = benchmark.run_case(item)
        self.assertFalse(result.issues, "{}\nstdout:\n{}\nstderr:\n{}".format(
            "\n".join(result.issues), result.stdout, result.stderr))
    return test


for item in benchmark.CASES:
    setattr(SeededErrorCases, "test_" + item.id.replace("-", "_"), case_test(item))


class OracleTests(unittest.TestCase):
    def setUp(self):
        self.error = benchmark.case("oracle-error", "experiment", errors=["intended fault"])
        self.warning = benchmark.case("oracle-warning", "experiment", notices=["expected notice"])
        self.diagnostic = "check_experiment: these do not have the agreed form:\n  - intended fault\n"
        self.notice = "check_experiment: warning: expected notice\n"

    def test_accepts_only_the_expected_diagnostic(self):
        self.assertEqual(benchmark.assess(self.error, 1, "", self.diagnostic), [])

    def test_rejects_wrong_exit_even_with_expected_diagnostic(self):
        for code in (0, 2, -9):
            with self.subTest(code=code):
                self.assertTrue(benchmark.assess(self.error, code, "", self.diagnostic))

    def test_rejects_unrelated_or_missing_diagnostic(self):
        for stderr in ("", self.diagnostic.replace("intended fault", "unrelated fault")):
            with self.subTest(stderr=stderr):
                self.assertTrue(benchmark.assess(self.error, 1, "", stderr))

    def test_rejects_extra_hard_diagnostic(self):
        self.assertTrue(benchmark.assess(self.error, 1, "", self.diagnostic + "  - unrelated fault\n"))

    def test_rejects_extra_notice_or_unrecognized_output(self):
        for stdout, stderr in (("", self.diagnostic + self.notice),
                               ("unexpected output\n", self.diagnostic),
                               ("", self.diagnostic + "Traceback: synthetic crash\n")):
            with self.subTest(stdout=stdout, stderr=stderr):
                self.assertTrue(benchmark.assess(self.error, 1, stdout, stderr))

    def test_warning_is_required_and_must_not_block(self):
        self.assertEqual(benchmark.assess(self.warning, 0, "", self.notice), [])
        self.assertTrue(benchmark.assess(self.warning, 1, "", self.notice))
        self.assertTrue(benchmark.assess(self.warning, 0, "", ""))
        self.assertTrue(benchmark.assess(self.warning, 0, "", self.notice + "  - intended fault\n"))

    def test_clean_control_rejects_failures_and_notices(self):
        clean = benchmark.case("oracle-clean", "experiment")
        self.assertEqual(benchmark.assess(clean, 0, "", ""), [])
        self.assertTrue(benchmark.assess(clean, 1, "", ""))
        self.assertTrue(benchmark.assess(clean, 0, "", self.notice))
        self.assertTrue(benchmark.assess(clean, 0, "", self.diagnostic))

    def test_vault_uses_refusal_exit_two(self):
        for gate in ("vault-guard", "vault-run"):
            item = benchmark.case("oracle-vault", gate, errors=["intended fault"])
            self.assertEqual(benchmark.assess(item, 2, "", "vault: intended fault\n"), [])
            self.assertTrue(benchmark.assess(item, 1, "", "vault: intended fault\n"))

    def test_diagnostic_order_and_duplicates_are_checked(self):
        item = benchmark.case("oracle-order", "paper", errors=["first fault", "second fault"])
        self.assertEqual(benchmark.assess(item, 1, "", "first fault\nsecond fault\n"), [])
        self.assertTrue(benchmark.assess(item, 1, "", "second fault\nfirst fault\n"))
        self.assertTrue(benchmark.assess(item, 1, "", "first fault\nfirst fault\n"))

    def test_case_ids_are_unique_and_each_gate_has_a_clean_case(self):
        self.assertEqual(len(set(item.id for item in benchmark.CASES)), len(benchmark.CASES))
        for gate in benchmark.GATES:
            cases = [item for item in benchmark.CASES if item.gate == gate]
            self.assertEqual(sum(item.kind == "clean" for item in cases), 1)
            self.assertTrue(any(item.kind == "error" for item in cases))
            self.assertTrue(any(item.kind in ("warning", "control") for item in cases))

    def test_cli_runs_selected_gate_and_rejects_unknown_gate(self):
        done = subprocess.run([sys.executable, "-I", "-B", SCRIPT, "--gate", "latex"],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("8 cases: 1 clean, 5 seeded errors, 2 warning controls, 0 other controls; 0 failures", done.stdout)
        self.assertNotIn("PASS experiment/", done.stdout)
        done = subprocess.run([sys.executable, "-I", "-B", SCRIPT, "--gate", "unknown"],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=30)
        self.assertEqual(done.returncode, 2)
        self.assertIn("invalid choice", done.stderr)

    def test_cli_counts_mismatches_and_setup_errors_as_failures(self):
        selected = benchmark.case("oracle-cli", "paper")
        with mock.patch.object(benchmark, "CASES", [selected]):
            with mock.patch.object(benchmark, "run_case", return_value=benchmark.Result(["exit 1 instead of 0"], 1, "", "")):
                with contextlib.redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(benchmark.main([]), 1)
                self.assertIn("FAIL paper/oracle-cli", output.getvalue())
            with mock.patch.object(benchmark, "run_case", side_effect=RuntimeError("synthetic setup failure")):
                with contextlib.redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(benchmark.main([]), 1)
                self.assertIn("setup or execution error: synthetic setup failure", output.getvalue())

    def test_benchmark_and_tests_use_python_3_6_syntax(self):
        for path in (SCRIPT, os.path.abspath(__file__)):
            with open(path, encoding="utf-8") as handle:
                ast.parse(handle.read(), feature_version=(3, 6))


if __name__ == "__main__":
    unittest.main()
