"""End-to-end checks on output formats, including fixed reference draws."""

import ast
import gzip
import json
import os
import random
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path
import zipfile

TOOLS = Path(__file__).resolve().parents[1] / "skills" / "harness"
sys.dont_write_bytecode = True
sys.path.insert(0, str(TOOLS))

try:
    import numpy as np
except ImportError:
    raise unittest.SkipTest("Run numerical tests with uv run --with numpy python -m unittest discover -s tests")
import output_checks
from rng import index, match


# Generated separately with numpy.random.RandomState(42), restarting for each distribution.
NORMAL = [
    .496714153011, -.138264301171, .647688538101, 1.523029856408, -.234153374723,
    -.234136956949, 1.579212815507, .767434729153, -.469474385935, .542560043586,
    -.463417692812, -.46572975357, .241962271566, -1.913280244658, -1.724917832513,
]
# The suite scores 5,000 independent controls, 64 of them also by trend, shuffle and pairing (~0.4 s each).
# RESEARCH_SLOW=1 runs the calibration before a tag: 100,000 controls, 512 of them by every matcher.
SLOW = bool(os.environ.get("RESEARCH_SLOW"))
CONTROLS, ADVANCED = (100_000, 512) if SLOW else (5_000, 64)
UNIFORM = [
    .374540118847, .950714306410, .731993941811, .598658484197, .156018640442,
    .155994520336, .058083612168, .866176145775, .601115011743, .708072577796,
    .020584494296, .969909852162, .832442640800, .212339110678, .181824967207,
]


class OutputChecksTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ref = index.Index()

    def setUp(self):
        self.search = output_checks.Search(["python", "experiment.py", "--seed=79"])
        self.search.index = self.ref
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "unlabelled.data"

    def scan(self, text=None):
        if text is not None:
            self.path.write_text(text, encoding="utf-8")
        scan = output_checks.read_file(self.search, self.path, self.path.stat().st_size)
        if scan.series:
            scan.advanced(list(self.search.index.bank(self.search.extended)))
        return scan.result()

    def test_scaled_legacy_draws_in_a_mixed_table(self):
        rows = ["id\tcontrol\tvalue"]
        rows += ["r{}\t{}\t{:.8f}".format(i, u, 3.58 + 0.25 * z)
                 for i, (u, z) in enumerate(zip(UNIFORM, NORMAL))]
        result = self.scan("\n".join(rows))
        self.assertEqual(result["match_count"], 2)
        uniform, normal = result["matches"]
        self.assertEqual(uniform["generator"], "numpy.RandomState.random")
        self.assertEqual(normal["generator"], "numpy.RandomState.standard_normal")
        self.assertEqual((normal["count"], normal["seed"], normal["skipped"]), (15, 42, 0))
        self.assertAlmostEqual(normal["scale"], .25)
        self.assertAlmostEqual(normal["shift"], 3.58)
        self.assertLessEqual(normal["max_error"], normal["tolerance"])

    def test_embedded_and_multiple_matches_after_a_nonzero_offset(self):
        rng = random.Random(79)
        draws = [rng.gauss(8, 0.3) for _ in range(1200)]
        values = [9, 3] + draws[1158:] + [18] + NORMAL
        result = self.scan(json.dumps({"results": [{"score": x, "id": i} for i, x in enumerate(values)]}))
        first, second = result["matches"]
        self.assertEqual(first["series"], "$.results[].score")
        self.assertEqual((first["skipped"], first["first_value"], first["count"]), (1158, 3, 42))
        self.assertEqual(second["first_value"], 46)
        self.assertEqual(second["count"], 15)

    def test_rows_json_lines_text_and_headerless_csv(self):
        for text in (
            ",".join(map(str, NORMAL)),
            "\n".join(json.dumps({"x": x, "id": i}) for i, x in enumerate(NORMAL)),
            "\n".join("step {} loss = {}".format(i, x) for i, x in enumerate(NORMAL)),
            "\n".join("[INFO] step {} loss = {}".format(i, x) for i, x in enumerate(NORMAL)),
            "\n".join("{},{}".format(i, x) for i, x in enumerate(NORMAL)),
            json.dumps([[i, x] for i, x in enumerate(NORMAL)]),
            json.dumps({"synthetic": [str(x) for x in NORMAL]}),
        ):
            with self.subTest(text=text):
                hit, = self.scan(text)["matches"]
                self.assertEqual(hit["count"], 15)

    def test_a_prefix_alone_a_constant_and_unrelated_values_do_not_match(self):
        rng = random.Random(883679)
        for values in (NORMAL[:11] + [99], [2] * 120, [rng.random() for _ in range(10000)]):
            self.assertEqual(self.scan(json.dumps(values))["status"], "no_match")

    def test_short_unreadable_and_empty_files_are_unchecked(self):
        for data in (b"", b"header\n4\n5\n", b"\0data", b"{bad json", b"\xff"):
            self.path.write_bytes(data)
            result = self.scan()
            self.assertEqual(result["status"], "unchecked")
            self.assertTrue(result["gaps"])

    def test_partial_coverage_and_empty_runs(self):
        self.path.write_text(json.dumps(list(range(50))))
        other = self.path.with_name("weights")
        other.write_bytes(b"\0some data")
        folder = str(self.path.parent)
        files = {p.name: {"bytes": p.stat().st_size} for p in (self.path, other)}
        self.assertEqual(output_checks.check_outputs(folder, files, [])["rng"]["status"], "partial")
        self.assertEqual(output_checks.check_outputs(folder, {}, [])["rng"]["status"], "unchecked")

    def test_numpy_arrays_and_archives(self):
        x = np.random.default_rng(1234).standard_normal(40)
        matrix = np.column_stack([np.arange(40), x])
        for save in (np.save, np.savez_compressed):
            with self.path.open("wb") as handle:
                save(handle, matrix)
            hit, = self.scan()["matches"]
            self.assertEqual((hit["generator"], hit["seed"], hit["count"]),
                             ("numpy.default_rng.standard_normal", 1234, 40))

    def test_object_arrays_stay_unchecked(self):
        with self.path.open("wb") as handle:
            np.save(handle, np.array([{}], dtype=object))
        self.assertEqual(self.scan()["status"], "unchecked")
    def test_index_shape_integrity_and_reuse(self):
        self.assertEqual((len(set(index.SEEDS)), len(set(index.COMMON))), (1107, 32))
        self.assertEqual((index.DRAWS, len(index.NAMES)), (16384, 7))
        self.assertTrue(set(index.COMMON).issubset(index.SEEDS))
        with mock.patch.dict(os.environ, {"XDG_CACHE_HOME": str(self.path.parent.resolve())}):
            small = (42,)
            ref = index.Index(seeds=small)
            self.assertIsInstance(ref.keys, np.memmap)
            self.assertFalse(ref.keys.flags.writeable)
            path = Path(ref.keys.filename)
            checksum = ref.checksum
            del ref
            with mock.patch.object(index, "build", side_effect=AssertionError("rebuilt")):
                self.assertEqual(index.cached(small), (path, checksum))
            with path.open("r+b") as f:
                f.write(b"corrupt")
            self.assertNotEqual(index.digest(path), checksum)
            index.cached(small)
            self.assertEqual(index.digest(path), checksum)
            with mock.patch.object(index, "VERSION", index.VERSION + 1):
                self.assertNotEqual(index.cached(small)[0], path)

    def test_late_offsets_signed_scale_and_extra_seed_in_all_six_streams(self):
        seed = 18927365
        ref = self.search.prepare()
        ref.add_seeds([seed])
        self.addCleanup(ref.extra.clear)
        for s in (2**32 - 1, seed):
            for kind, z in zip(index.NAMES, index.streams(s)):
                hits = list(match.ordered(42 - 2*z[-16:], ref))
                self.assertEqual([(h["generator"], h["skipped"], h["seed"]) for h in hits],
                                 [(kind, 16368, s)])

    def test_rounded_clipped_and_trend(self):
        z = np.random.RandomState(42).standard_normal(128)[37:]
        x = np.arange(len(z))
        for kind, y in (
            ("rounded", np.round(3.58 + .25*z, 2)),
            ("clipped", np.clip(z, -.6, 1.2)),
            ("trend", np.round(.005*x*x + .25*z, 3)),
        ):
            with self.subTest(kind=kind):
                report = self.scan(json.dumps(y.tolist()))
                hit = next(h for h in report["matches"] if h["kind"] == kind)
                self.assertEqual((hit["seed"], hit["skipped"], hit["count"]), (42, 37, len(z)))
                self.assertLessEqual(hit["max_error"], hit["tolerance"])
                self.assertGreaterEqual(hit["excess_bits"], match.MARGIN)
                if kind == "clipped":
                    self.assertEqual(hit["clipped"], int((z != y).sum()))
                if kind == "trend":
                    self.assertEqual(hit["degree"], 2)

    def test_cubic_trend_uses_the_other_field_and_rejects_a_pure_polynomial(self):
        x = np.random.default_rng(712563).uniform(-2, 4, 48)
        trend = x**3 - 3*x + 2
        noise = np.random.default_rng(123).standard_normal(78)[30:]
        result = self.scan(json.dumps({"x": x.tolist(), "y": (trend - .2*noise).tolist()}))
        hit, = result["matches"]
        self.assertEqual((hit["degree"], hit["covariate"], hit["skipped"]), (3, "$.x[]", 30))
        self.assertAlmostEqual(hit["scale"], -.2)
        self.assertIsNone(match.trend(trend, list(self.search.index.bank([123])), x))

    def test_sorted_shuffled_and_rounded(self):
        z = np.random.default_rng(1234).normal(5, .3, 350)[300:]
        for y in (np.sort(z), np.random.default_rng(38).permutation(z.round(4)), np.array(NORMAL[::-1])):
            hit, = self.scan(json.dumps(y.tolist()))["matches"]
            self.assertEqual(hit['kind'], "shuffled")
            self.assertEqual(hit['skipped'], 0 if len(y) == 15 else 300)

    def test_pairing_must_survive_a_shared_permutation(self):
        stream = np.random.RandomState(42).normal(size=150)[50:]
        perm = np.random.default_rng(378462).permutation(50)
        for layout, (x, y) in (("zip", stream.reshape(50, 2).T), ("yx", stream.reshape(2, 50)[::-1])):
            x, y = 2*x[perm] + 4, 8 - .5*y[perm]
            result = self.scan(json.dumps(np.column_stack([x, y]).tolist()))
            paired, = [h for h in result["matches"] if h["kind"] == "paired"]
            self.assertEqual((paired["layout"], paired["skipped"]), (layout, 50))
            bank = list(self.search.index.bank([42]))
            self.assertIsNone(match.paired(x, np.roll(y, 1), bank))

    def test_experiment_seed_and_later_evidence_expand_the_advanced_search(self):
        folder = self.path.parent / "runs" / "current"
        old = folder.parent / "old"
        folder.mkdir(parents=True)
        old.mkdir()
        (old / "run.json").write_text(json.dumps({"command": "train --seed=7634591"}))
        unknown = np.random.default_rng(589).normal(size=64)
        prior = np.random.default_rng(7634591).normal(size=64)
        files = {}
        for name, data in (("a", np.sort(unknown)), ("b", prior.round(2)), ("z", unknown)):
            p = folder / name
            p.write_text(json.dumps(data.tolist()))
            files[name] = {"bytes": p.stat().st_size}
        result = output_checks.check_outputs(str(folder), files, [])["rng"]
        for name, kind in zip(files, ("shuffled", "rounded", "ordered")):
            self.assertEqual(result["files"][name]["matches"][0]["kind"], kind)
        self.assertTrue({589, 7634591}.issubset(result["search"]["extended_seeds"]))

    def test_search_cost_and_precision_affect_acceptance(self):
        h = {"evidence_bits": 40.}
        self.assertTrue(match.score(h, 2**29))
        self.assertFalse(match.score(h, 2**31))
        self.assertAlmostEqual(h["excess_bits"], 9.)
        self.assertLess(match.bits(20, .25, .005), match.bits(20, .25, .0005))
        self.assertEqual(match.bits(20, 0, .005), 0.)
        search = output_checks.Search([])
        search.positions = 64
        cost = search.trials
        search.positions += 64
        self.assertEqual(search.trials, 2*cost)

    def test_no_false_matches_on_independent_rng_controls(self):
        # Philox is independent of the indexed generators. Score each sample
        # as its own run so adding controls cannot raise the acceptance bar.
        random = np.random.Generator(np.random.Philox(7306721))
        bank = list(self.ref.bank(index.COMMON))
        search = output_checks.Search([])
        for i in range(CONTROLS):
            n = (12, 15, 30, 64, 100)[i % 5]
            x = random.random(n)
            z = random.standard_normal(n)
            sample = (z, np.round(z, 2), np.clip(z, -.8, .8), np.sort(x),
                      z + .05 * np.arange(n), np.cumsum(z), np.exp(z), x)[i % 8]
            search.positions = n
            hits = list(match.ordered(sample, self.ref))
            if i < ADVANCED:
                hits.extend((match.trend(sample, bank), match.shuffled(sample, bank),
                             match.paired(random.random(n), sample, bank)))
            for hit in hits:
                if hit is not None and match.score(hit, search.trials):
                    self.fail("False match on control {} (n={}): {}".format(i, n, hit))

    def test_match_crossing_a_block_boundary_and_residual_coverage(self):
        data = [0.] * (index.DRAWS - 6) + NORMAL
        result = self.scan(json.dumps(data))
        hit, = result["matches"]
        self.assertEqual((hit["first_value"], hit["count"]), (index.DRAWS - 5, 15))
        self.assertTrue(result["gaps"])

    def test_no_index_needed_for_constant_or_short_series(self):
        with mock.patch.object(output_checks, "Index", side_effect=AssertionError("built an index")):
            for data in (NORMAL[:11], [4.] * 24):
                self.path.write_text(json.dumps(data))
                f = output_checks.read_file(output_checks.Search([]), self.path, self.path.stat().st_size)
                self.assertEqual(f.result()["match_count"], 0)

    def test_logs_and_text_with_commas_are_not_misclassified_as_csv(self):
        for text in (
            "\n".join("2026-12-14 12:00:00,123 INFO step {} loss = {}".format(i, x) for i, x in enumerate(NORMAL)),
            "INFO: seed=42, n=15\n" + "\n".join("step {} loss = {}".format(i, x) for i, x in enumerate(NORMAL)),
            "\n".join("step={}, loss={}".format(i, x) for i, x in enumerate(NORMAL)),
            "# Header: col1, col2\n" + "\n".join("{} {}".format(i, x) for i, x in enumerate(NORMAL)),
        ):
            with self.subTest(text=text[:40]):
                hit, = self.scan(text)["matches"]
                self.assertEqual((hit["seed"], hit["count"]), (42, 15))

    def test_paired_handles_duplicate_rounded_rows(self):
        stream = np.random.RandomState(4).normal(size=400)
        x, y = np.round(stream[:200], 2), np.round(stream[200:], 2)
        self.assertLess(len(set(zip(x, y))), 200)
        perm = np.random.default_rng(19).permutation(200)
        x, y = x[perm], y[perm]
        bank = list(self.ref.bank([4]))
        hit = match.paired(x, y, bank)
        self.assertIsNotNone(hit)
        self.assertEqual((hit["kind"], hit["seed"], hit["layout"], hit["skipped"]), ("paired", 4, "xy", 0))
        self.assertIsNone(match.paired(x, np.roll(y, 1), bank))

    def test_short_metadata_file_does_not_mark_clean_run_partial(self):
        summary = self.path.with_name("summary.json")
        summary.write_text(json.dumps({"loss": 0.12, "acc": 0.95}))
        clean = np.random.Generator(np.random.Philox(999)).standard_normal(50)
        self.path.write_text("val\n" + "\n".join(map(str, clean)))
        files = {p.name: {"bytes": p.stat().st_size} for p in (summary, self.path)}
        with mock.patch.object(output_checks, "Index", return_value=self.ref):
            report = output_checks.check_outputs(str(self.path.parent), files, [])["rng"]
        self.assertEqual(report["status"], "no_match")
        self.assertEqual(report["files"]["summary.json"]["status"], "unchecked")
        self.assertEqual(report["files"][self.path.name]["status"], "no_match")

    def test_empty_bank_caps_and_null_experiment_records(self):
        y = np.asarray(NORMAL, dtype=float)
        self.assertIsNone(match.trend(y, []))
        self.assertIsNone(match.shuffled(y, []))
        self.assertIsNone(match.paired(y, y, []))

        arr = np.column_stack([np.arange(30, dtype=float)] * 5 + [np.random.RandomState(42).standard_normal(30)])
        with self.path.open("wb") as handle:
            np.save(handle, arr)
        with mock.patch.object(output_checks, "MAX_ADVANCED_SERIES", 4):
            res = self.scan()
        self.assertEqual(res["match_count"], 1)
        self.assertTrue(any("extended checks" in g for g in res["gaps"]))

        big = np.random.RandomState(42).standard_normal(100)
        with self.path.open("wb") as handle:
            np.save(handle, big)
        with mock.patch.object(output_checks, "MAX_ARRAY_VALUES", 40):
            res = self.scan()
        self.assertEqual(res["values"], 40)
        self.assertEqual(res["matches"][0]["count"], 40)
        self.assertTrue(any("truncated" in g for g in res["gaps"]))

        runs = self.path.parent / "runs"
        (runs / "2026-01-01T000000Z-null").mkdir(parents=True)
        (runs / "2026-01-01T000000Z-null" / "run.json").write_text(json.dumps({"command": None, "extra": None}))
        for i in range(5):
            d = runs / "2026-01-0{}T000000Z-s{}".format(i + 2, i)
            d.mkdir()
            (d / "run.json").write_text(json.dumps({"command": "train --seed {}".format(50000 + i)}))
        with mock.patch.object(output_checks, "MAX_EXTRA_SEEDS", 3):
            seeds = list(output_checks.experiment_seeds(runs / "current"))
        self.assertEqual(seeds, [50004, 50003, 50002])

    def test_diff_log_float32_and_normalvariate_detection(self):
        z = np.random.RandomState(42).standard_normal(32)
        walk = np.cumsum(0.5 + 0.2 * z)
        hit, = self.scan(json.dumps(walk.tolist()))["matches"]
        self.assertEqual((hit["kind"], hit["seed"], hit["count"]), ("diff", 42, 31))

        lognorm = np.exp(2.0 + 0.3 * z)
        hit, = self.scan(json.dumps(lognorm.tolist()))["matches"]
        self.assertEqual((hit["kind"], hit["seed"], hit["count"]), ("log", 42, 32))

        f32 = (100.0 + 0.1 * z).astype(np.float32)
        with self.path.open("wb") as handle:
            np.save(handle, f32)
        hit, = self.scan()["matches"]
        self.assertEqual((hit["seed"], hit["count"]), (42, 32))

        rng = random.Random(42)
        nv = [rng.normalvariate(3.0, 0.5) for _ in range(20)]
        hit, = self.scan(json.dumps(nv))["matches"]
        self.assertEqual((hit["generator"], hit["seed"], hit["count"]), ("random.Random.normalvariate", 42, 20))

    def test_gzip_and_xlsx_formats(self):
        gz_path = self.path.with_name("results.csv.gz")
        with gzip.open(gz_path, "wt", encoding="utf-8") as handle:
            handle.write("id,val\n")
            for i, v in enumerate(NORMAL):
                handle.write("{},{}\n".format(i, v))
        scan = output_checks.read_file(self.search, gz_path, gz_path.stat().st_size)
        hit, = scan.result()["matches"]
        self.assertEqual((hit["seed"], hit["count"]), (42, 15))

        bin_gz = self.path.with_name("blob.gz")
        with gzip.open(bin_gz, "wb") as handle:
            handle.write(b"\0\x01binary")
        scan = output_checks.read_file(self.search, bin_gz, bin_gz.stat().st_size)
        self.assertEqual(scan.result()["status"], "unchecked")

        xlsx_path = self.path.with_name("table.xlsx")
        rows_xml = "".join(
            '<row r="{r}"><c r="A{r}" t="s"><v>{i}</v></c><c r="B{r}"><v>{v}</v></c></row>'.format(
                r=i + 2, i=i, v=v
            )
            for i, v in enumerate(NORMAL)
        )
        sheet_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<sheetData><row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
            + rows_xml + "</sheetData></worksheet>"
        )
        with zipfile.ZipFile(xlsx_path, "w") as zf:
            zf.writestr("xl/workbook.xml", "<workbook/>")
            zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)
        scan = output_checks.read_file(self.search, xlsx_path, xlsx_path.stat().st_size)
        hit, = scan.result()["matches"]
        self.assertEqual((hit["series"], hit["seed"], hit["count"]), ("sheet1.xml column B", 42, 15))

    def test_ast_script_seeds_recover_hardcoded_non_common_seeds(self):
        exp = self.path.parent / "exp"
        run_dir = exp / "runs" / "2026-01-01T000000Z-sim"
        run_dir.mkdir(parents=True)
        (exp / "sim.py").write_text(
            "SEED = 7654321\n"
            "import numpy as np\n"
            "rng = np.random.default_rng(8765432)\n"
            "def f(random_state=9876543): return helper(seed=6543210)\n"
        )
        scraped = list(output_checks.script_seeds(run_dir))
        self.assertEqual(set(scraped), {7654321, 8765432, 9876543, 6543210})
        y = np.round(np.random.default_rng(8765432).standard_normal(64), 2)
        out = run_dir / "data.json"
        out.write_text(json.dumps(y.tolist()))
        with mock.patch.object(output_checks, "Index", side_effect=lambda extra=(): index.Index(extra=extra, seeds=index.SEEDS)):
            report = output_checks.check_outputs(str(run_dir), {"data.json": {"bytes": out.stat().st_size}}, [])["rng"]
        self.assertEqual(report["status"], "match")
        hit, = report["files"]["data.json"]["matches"]
        self.assertEqual((hit["kind"], hit["seed"]), ("rounded", 8765432))

    def test_harness_syntax(self):
        for script in list((TOOLS / "rng").glob("*.py")) + [TOOLS / "output_checks.py"]:
            ast.parse(script.read_text(), feature_version=(3, 9))


if __name__ == "__main__":
    unittest.main()
