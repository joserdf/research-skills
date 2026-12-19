"""Tests for the figure tools: the figures skill's references and vendored copies,
and the molrender, blender and images skills. Standard library only, so they
also run on Python 3.6.

images.py and the RDKit structure template run through uv; those tests skip
when uv or their packages are not available.
"""

import ast
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.join(HERE, "..", "skills")
FIGURES = os.path.join(SKILLS, "figures")
VENDOR = os.path.join(FIGURES, "vendor")
IMAGES = os.path.join(SKILLS, "images", "scripts", "images.py")
STRUCTURE = os.path.join(FIGURES, "assets", "structure.py")
ROUNDTRIP = os.path.join(SKILLS, "harness", "structure_roundtrip.py")
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(SKILLS, "harness"))
import figcritic  # noqa: E402

UV_SCRIPTS = [IMAGES, os.path.join(SKILLS, "images", "scripts", "screenshot.py"), STRUCTURE,
              os.path.join(SKILLS, "blender", "assets", "render_mn.py")]


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def png(path, width, height):
    """A grey RGB PNG, written with the standard library."""
    rows = b"".join(b"\x00" + bytes([128, 128, 128]) * width for _ in range(height))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    with open(path, "wb") as handle:
        handle.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def frontmatter(path):
    text = read(path)
    match = re.match(r"---\n(.*?)\n---\n", text, flags=re.DOTALL)
    return dict(re.findall(r"^(\w+): (.*)$", match.group(1), flags=re.MULTILINE)) if match else {}


class LayoutTest(unittest.TestCase):
    def test_every_kind_has_a_reference_that_the_skill_names(self):
        skill = read(os.path.join(FIGURES, "SKILL.md"))
        for kind in figcritic.KINDS:
            path = os.path.join(FIGURES, "references", kind + ".md")
            self.assertTrue(os.path.isfile(path), path)
            self.assertTrue(read(path).startswith("# Kind: {}\n".format(kind)), path)
            self.assertIn("`references/{}.md`".format(kind), skill)

    def test_new_skills_have_their_name_and_a_description(self):
        for name in ("molrender", "blender", "images"):
            found = frontmatter(os.path.join(SKILLS, name, "SKILL.md"))
            self.assertEqual(found.get("name"), name)
            self.assertIn("Use when", found.get("description", ""))

    def test_the_readme_installs_and_lists_the_new_skills(self):
        readme = read(os.path.join(HERE, "..", "README.md"))
        removed = [line for line in readme.splitlines() if line.strip().startswith("rm -rf .agents/skills/")]
        self.assertEqual(len(removed), 1)
        for name in sorted(os.listdir(SKILLS)):
            if os.path.isdir(os.path.join(SKILLS, name)):
                self.assertIn(".agents/skills/{} ".format(name), removed[0] + " ")
        for name in ("molrender", "blender", "images"):
            self.assertIn("| `{}` |".format(name), readme)

    def test_relative_paths_in_the_references_exist(self):
        for kind in figcritic.KINDS:
            text = read(os.path.join(FIGURES, "references", kind + ".md"))
            for path in re.findall(r"`((?:\.\./|vendor/|assets/)[^`\s]+\.(?:md|py))`", text):
                self.assertTrue(os.path.isfile(os.path.join(FIGURES, path)), "{}: {}".format(kind, path))


class VendorTest(unittest.TestCase):
    def test_each_copy_has_its_licence_and_a_notice_with_source_and_commit(self):
        folders = sorted(os.listdir(VENDOR))
        self.assertEqual(folders, ["drawio", "scientific-visualization", "theme-factory", "webapp-testing"])
        for folder in folders:
            files = os.listdir(os.path.join(VENDOR, folder))
            self.assertTrue([name for name in files if name.startswith("LICENSE")], folder)
            notice = read(os.path.join(VENDOR, folder, "NOTICE"))
            self.assertRegex(notice, r"Source: +https://github\.com/[\w.-]+/[\w.-]+")
            self.assertRegex(notice, r"Commit: +[0-9a-f]{40} ")

    def test_changed_skill_files_say_so(self):
        for folder in ("drawio", "theme-factory", "webapp-testing"):
            text = read(os.path.join(VENDOR, folder, "SKILL.md"))
            self.assertIn("**Changed copy.**", text, folder)
            self.assertIn("In research-skills", text, folder)

    def test_files_left_out_stay_out(self):
        for path in ("drawio/scripts", "theme-factory/theme-showcase.pdf", "scientific-visualization/SKILL.md"):
            self.assertFalse(os.path.exists(os.path.join(VENDOR, path)), path)

    def test_no_copied_skill_reaches_the_network_in_a_build(self):
        drawio = read(os.path.join(VENDOR, "drawio", "SKILL.md"))
        # the copy may name the scripts it left out, but never call them
        self.assertNotRegex(drawio, r"node \S*scripts/(find-shapes|mermaid-to-drawio)\.js")
        self.assertNotRegex(drawio, r"https://(?:raw\.githubusercontent\.com|github\.com)/\S+/(?:blob/)?main/")

    def test_palette_audit_runs_beside_its_helpers(self):
        script = os.path.join(VENDOR, "scientific-visualization", "scripts", "palette_audit.py")
        run = subprocess.run([sys.executable, script, "--palette", "tol_bright"], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, universal_newlines=True)
        if run.returncode != 0 and sys.version_info < (3, 7):
            self.skipTest("palette_audit.py needs Python 3.7")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("grayscale_screen", json.loads(run.stdout))


class TemplateTest(unittest.TestCase):
    def test_uv_scripts_pin_their_dependencies(self):
        for path in UV_SCRIPTS:
            text = read(path)
            block = re.search(r"^# /// script\n(.*?)^# ///$", text, flags=re.DOTALL | re.MULTILINE)
            if block is None:
                self.fail("{} has no PEP 723 block".format(path))
            self.assertIn("requires-python", block.group(1))
            dependencies = re.search(r"dependencies = \[(.*?)\]", block.group(1))
            if dependencies is None:
                self.fail("{} has no dependencies line".format(path))
            for dependency in re.findall(r'"([^"]+)"', dependencies.group(1)):
                self.assertRegex(dependency, r"^[\w.\[\]-]+==[\w.]+$", path)

    def test_pymol_template_fixes_view_size_and_rc(self):
        text = read(os.path.join(SKILLS, "molrender", "assets", "render.pml"))
        self.assertIn("pymol -cqk", text)
        self.assertRegex(text, r"(?m)^set_view \(")
        self.assertRegex(text, r"(?m)^png figures/NAME\.png, width=[\d.]+cm, dpi=\d+, ray=1$")
        self.assertNotRegex(text, r"(?m)^(orient|zoom|fetch)\b")

    def test_chimerax_template_fixes_view_and_size(self):
        text = read(os.path.join(SKILLS, "molrender", "assets", "render.cxc"))
        self.assertIn("--nogui --offscreen --exit --script", text)
        self.assertRegex(text, r"(?m)^view matrix camera [-\d.,]+$")
        self.assertRegex(text, r"(?m)^save figures/NAME\.png width \d+ height \d+ supersample \d+ transparentBackground ")
        self.assertNotRegex(text, r"(?m)^(open \d\w{3}\b|fetch)")

    def test_blender_template_is_local_seeded_and_keeps_colours(self):
        text = read(os.path.join(SKILLS, "blender", "assets", "render_mn.py"))
        tree = ast.parse(text)
        called = {node.func.attr for node in ast.walk(tree)
                  if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)}
        self.assertIn("load", called)
        self.assertNotIn("fetch", called)
        self.assertIn("scene.cycles.seed = SEED", text)
        self.assertIn('view_transform = "Standard"', text)
        self.assertIn("drop_png_text(OUTPUT)", text)
        self.assertIn("exclude-newer", text)


def uv_runs(script):
    if shutil.which("uv") is None:
        return False
    probe = subprocess.run(["uv", "run", "--quiet", "--script", script, "--help"], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)
    return probe.returncode == 0


class ImagesTest(unittest.TestCase):
    def setUp(self):
        if not uv_runs(IMAGES):
            self.skipTest("uv or Pillow is not available")
        self.temporary = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.temporary.name)
        os.makedirs(os.path.join(self.root, "figures", "inputs"))
        png(os.path.join(self.root, "figures", "inputs", "cells.png"), 200, 100)

    def tearDown(self):
        self.temporary.cleanup()

    def images(self, *arguments):
        return subprocess.run(["uv", "run", "--quiet", "--script", IMAGES] + list(arguments), cwd=self.root,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)

    def record(self, name):
        return json.loads(read(os.path.join(self.root, "figures", name + ".provenance.json")))

    def test_a_chain_of_steps_is_recorded_back_to_the_original(self):
        crop = self.images("crop", "figures/inputs/cells.png", "figures/cells.png", "--box", "10,10,170,90")
        self.assertEqual(crop.returncode, 0, crop.stderr)
        bar = self.images("scalebar", "figures/cells.png", "figures/cells-bar.png", "--um-per-px", "0.5",
                          "--length-um", "20", "--dpi", "300")
        self.assertEqual(bar.returncode, 0, bar.stderr)
        self.assertIn("20 um", bar.stderr)
        record = self.record("cells-bar.png")
        self.assertEqual(record["size_px"], [160, 80])
        self.assertEqual(record["dpi"], [300.0, 300.0])
        self.assertEqual([step.get("op", "original") for step in record["steps"]], ["original", "crop", "scalebar"])
        self.assertEqual(record["steps"][2]["length_px"], 40)
        first = record["sha256"]
        again = self.images("scalebar", "figures/cells.png", "figures/cells-bar.png", "--um-per-px", "0.5",
                            "--length-um", "20", "--dpi", "300")
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertEqual(self.record("cells-bar.png")["sha256"], first, "the same steps must give the same file")

    def test_refusals(self):
        outside = self.images("crop", "figures/inputs/cells.png", "figures/cells.png", "--box", "0,0,300,50")
        self.assertEqual(outside.returncode, 2)
        self.assertIn("not inside", outside.stderr)
        jpeg = self.images("crop", "figures/inputs/cells.png", "figures/cells.jpg", "--box", "0,0,50,50")
        self.assertEqual(jpeg.returncode, 2)
        short = self.images("scalebar", "figures/inputs/cells.png", "figures/bar.png", "--um-per-px", "1",
                            "--length-um", "5")
        self.assertEqual(short.returncode, 2)
        self.assertEqual(self.images("crop", "figures/inputs/cells.png", "figures/cells.png", "--box",
                                     "0,0,50,50").returncode, 0)
        with open(os.path.join(self.root, "figures", "cells.png"), "ab") as handle:
            handle.write(b"changed")
        changed = self.images("crop", "figures/cells.png", "figures/again.png", "--box", "0,0,10,10")
        self.assertEqual(changed.returncode, 2)
        self.assertIn("changed after", changed.stderr)


class StructureTest(unittest.TestCase):
    def setUp(self):
        if shutil.which("uv") is None:
            self.skipTest("uv is not installed")
        self.temporary = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.temporary.name)
        os.makedirs(os.path.join(self.root, "figures", "inputs"))
        with open(os.path.join(self.root, "figures", "inputs", "ala.smi"), "w", encoding="utf-8") as handle:
            handle.write("C[C@H](N)C(=O)O alanine\n")

    def tearDown(self):
        self.temporary.cleanup()

    def test_both_formats_read_back_as_the_input(self):
        options = {"acs1996": True, "palette": "bw", "fixedBondLength": 30, "bondLineWidth": 2, "minFontSize": 14}
        with open(os.path.join(self.root, "figures", "structure.json"), "w", encoding="utf-8") as handle:
            json.dump(options, handle)
        for extension in ("png", "svg"):
            script = os.path.join(self.root, "figures", "ala.structure.py")
            with open(script, "w", encoding="utf-8") as handle:
                handle.write(read(STRUCTURE).replace("figures/NAME.png", "figures/ala." + extension)
                             .replace("MOLECULE.smi", "ala.smi"))
            drawn = subprocess.run(["uv", "run", "--quiet", "--script", script], cwd=self.root,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
            if drawn.returncode != 0 and "rdkit" in drawn.stderr.lower() and "download" in drawn.stderr.lower():
                self.skipTest("RDKit is not in the uv cache and there is no network")
            self.assertEqual(drawn.returncode, 0, drawn.stderr)
            self.assertIn("Build: RDKit ", drawn.stdout)
            back = subprocess.run(["uv", "run", "--quiet", "--script", ROUNDTRIP, "figures/ala." + extension,
                                   "figures/inputs/ala.smi"], cwd=self.root, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, universal_newlines=True)
            self.assertEqual(back.returncode, 0, back.stderr)
            self.assertTrue(json.loads(back.stdout)["same"], back.stdout)


if __name__ == "__main__":
    unittest.main()
