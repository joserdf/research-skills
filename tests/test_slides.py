"""Tests for skills/slides/scripts/slides.py. Standard library only, so they also run on Python 3.6; the
build test needs latexmk and pdflatex, and the critic round uv and PyMuPDF."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.join(HERE, "..", "skills", "slides")
SCRIPT = os.path.join(SKILL, "scripts", "slides.py")
REVIEWS = os.path.join(HERE, "..", "skills", "harness", "reviews.py")
NAME = "2026-12-01-poses"
REPORT = (
    "\\documentclass{article}\n\\begin{document}\n\\section{What was found}\n"
    "The top pose had an RMSD of 1.42 \\AA{} in 85\\% of the targets, and the score 0.85.\n\\end{document}\n"
)
NOTE = "# A paper\n\n## Reference\n\n```bibtex\n@article{{{0},\n  title = {{A}},\n  doi = {{10.1/x}}\n}}\n```\n"
FILLED = {"TITLE": "Docking finds the pose", "AUTHORS": "A. Author", "INSTITUTE": "A lab", "DATE": "December 2026",
          "QUESTION": "Does docking find the pose?", "METHODS": "We docked every ligand",
          "RESULTS": "The pose is found in 85\\% of the targets", "MESSAGE": "Docking finds the pose"}
SCRIPT_TEXT = """# Script

## 1. Docking finds the pose

Good morning. I will show that docking finds the pose.

## 2. Does docking find the pose?

The question is simple.

## 3. We docked every ligand

We docked every ligand against its own target.

## 4. The pose is found in 85% of the targets

In 85% of the targets the top pose had an RMSD of 1.42 Å.

## 5. Docking finds the pose

So: docking finds the pose. Thank you.
"""


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def git(folder, *arguments):
    subprocess.run(["git", "-C", folder, "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
                   + list(arguments), check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def experiment(project, name, status="finished", phase="closed", report=REPORT):
    folder = os.path.join(project, "experiments", name)
    write(os.path.join(folder, "README.md"), "# Experiment: Poses\n\n**Status:** `{}`\n".format(status))
    write(os.path.join(folder, "STATE.md"), "# State: Poses\n\n**Phase:** `{}`\n".format(phase))
    if report:
        write(os.path.join(folder, "report", "report.tex"), report)


def module():
    sys.dont_write_bytecode = True
    sys.path.insert(0, os.path.dirname(SCRIPT))
    try:
        return __import__("slides")
    finally:
        sys.path.pop(0)


slides = module()


class FramesTest(unittest.TestCase):
    TALK = ("\\title{A \\emph{short} talk}\n\\begin{document}\n"
            "\\begin{frame}[t]\n  \\titlepage\n\\end{frame}\n"
            "\\begin{frame}[t]{Part one}\n  \\note{old}\n\\end{frame}\n"
            "% \\begin{frame}{A commented frame}\\end{frame}\n"
            "\\begin{frame}<1->[t]\n  \\frametitle{Error falls by 30\\%}\n  Body {with braces}.\n\\end{frame}\n"
            "\\appendix\n\\begin{frame}\\frametitle{Backup: Error falls by 30\\%}x\\end{frame}\n"
            "\\end{document}\n")

    def test_frames_have_their_kind_and_title(self):
        found = [(frame["kind"], slides.plain(frame["title"])) for frame in slides.frames(self.TALK)]
        self.assertEqual(found, [("title", "A short talk"), ("divider", "Part one"),
                                 ("content", "Error falls by 30%"), ("backup", "Backup: Error falls by 30%")])
        self.assertEqual(slides.backup_problems(self.TALK), [])
        wrong = self.TALK.replace("Backup: Error falls by 30\\%", "Backup: Error falls")
        self.assertIn("names no main frame", " ".join(slides.backup_problems(wrong)))
        wrong = self.TALK.replace("Backup: Error falls by 30\\%", "Spare")
        self.assertIn("is not titled 'Backup: <the main frame's title>'", " ".join(slides.backup_problems(wrong)))

    def test_sync_escapes_the_script_and_keeps_one_note_per_frame(self):
        script = ("## 1. A short talk\n\nHello & welcome: 50% of $5, #1, a_b, {x}, ~, ^, <a>, | and \\ too.\n\n"
                  "A second paragraph.\n\n## 2. Part one\n\nOne.\n\n## 3. Error falls by 30%\n\nThree.\n")
        talk = slides.synced(self.TALK, script)
        self.assertIn("\\note{Hello \\& welcome: 50\\% of \\$5, \\#1, a\\_b, \\{x\\}, \\textasciitilde{}, "
                      "\\textasciicircum{}, \\textless{}a\\textgreater{}, \\textbar{} and \\textbackslash{} too.\n\n"
                      "A second paragraph.}", talk)
        self.assertIn("\\note{One.}", talk)
        self.assertNotIn("old", talk)
        self.assertEqual(talk.count("\\note{"), 3)
        self.assertEqual(slides.note_problems(talk, script), [])
        self.assertEqual(slides.synced(talk, script), talk)
        drifted = script.replace("One.", "One, changed.")
        self.assertIn("is not section 2 of script.md: run slides.py sync",
                      " ".join(slides.note_problems(talk, drifted)))
        reordered = script.replace("## 2. Part one", "## 2. Part two")
        self.assertIn("section 2 is headed 'Part two', but main frame 2 is 'Part one'",
                      " ".join(slides.script_problems(talk, reordered)))
        with self.assertRaises(slides.Refusal):
            slides.synced(talk, reordered)
        self.assertIn("script.md has 2 sections and talk.tex 3 main frames",
                      " ".join(slides.script_problems(talk, script.split("## 3.")[0])))


class SlidesTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.project = os.path.join(os.path.realpath(self.temporary.name), "project")
        os.makedirs(self.project)
        git(self.project, "init", "-q")
        experiment(self.project, NAME)
        experiment(self.project, "2026-12-02-open", status="running", phase="executing")
        git(self.project, "add", "-A")
        git(self.project, "commit", "-q", "-m", "start")
        self.talk = os.path.join(self.project, "slides", "docking")
        self.config = os.path.join(os.path.realpath(self.temporary.name), "config")

    def tearDown(self):
        self.temporary.cleanup()

    def run_script(self, *arguments, **options):
        environment = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", XDG_CONFIG_HOME=self.config)
        return subprocess.run(
            [sys.executable, SCRIPT] + list(arguments), cwd=options.get("cwd", self.talk),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=environment,
        )

    def start(self, *extra):
        made = self.run_script("start", "docking", "--experiments", NAME, *extra, cwd=self.project)
        self.assertEqual(made.returncode, 0, made.stderr)
        return made

    def path(self, name):
        return os.path.join(self.talk, name)

    def edit(self, old, new, name="talk.tex"):
        text = read(self.path(name))
        self.assertIn(old, text)
        write(self.path(name), text.replace(old, new, 1))

    def fill(self):
        text = read(self.path("talk.tex"))
        for word, value in FILLED.items():
            text = text.replace(word, value)
        write(self.path("talk.tex"), text)
        write(self.path("script.md"), SCRIPT_TEXT)
        self.assertEqual(self.run_script("sync").returncode, 0)

    def test_start_takes_closed_experiments_and_writes_the_talk(self):
        refused = self.run_script("start", "docking", "--experiments", NAME + ",2026-12-02-open", cwd=self.project)
        self.assertEqual(refused.returncode, 2)
        self.assertIn("The experiment 2026-12-02-open is not closed.", refused.stderr)
        self.assertEqual(self.run_script("start", "Bad_Slug", "--experiments", NAME, cwd=self.project).returncode, 2)
        made = self.start("--language", "pt")
        self.assertEqual(made.stdout.strip(), self.talk)
        for name in ("talk.tex", "script.md", "STATE.md", "CHECKLIST.md", "figures", "reviews"):
            self.assertTrue(os.path.exists(self.path(name)), name)
        talk = read(self.path("talk.tex"))
        self.assertIn("\\usepackage[brazilian]{babel}", talk)
        self.assertIn("\\frametitle{RESULTADOS}", talk)
        self.assertEqual(talk.count("\\note{SCRIPT}"), 5)
        self.assertIn("## 4. RESULTADOS\n\nSCRIPT\n", read(self.path("script.md")))
        self.assertIn("**Experiments:** " + NAME + "\n**Language:** pt\n", read(self.path("STATE.md")))
        self.assertEqual(self.run_script("check").stderr, "")
        self.assertEqual(self.run_script("start", "docking", "--experiments", NAME, cwd=self.project).returncode, 2)

    def test_check_keeps_the_steps_in_order_and_needs_a_duration(self):
        self.start()
        state = read(self.path("STATE.md"))
        write(self.path("STATE.md"), state.replace("- [ ] 3. Figures, one by one", "- [x] 3. Figures, one by one"))
        self.assertIn("STATE.md: '1. Audience, slot and story' is not done, but a later step is ticked.",
                      self.run_script("check").stderr)
        write(self.path("STATE.md"), state.replace("- [ ] 1.", "- [x] 1."))
        self.assertIn("step 1 is ticked, but the Duration is not chosen", self.run_script("check").stderr)
        write(self.path("STATE.md"), state.replace("**Duration:** not chosen", "**Duration:** five"))
        self.assertIn("the Duration line must give the slot in minutes", self.run_script("check").stderr)
        write(self.path("STATE.md"), state.replace("- [ ] 6. Build and look\n", ""))
        self.assertIn("the steps must be exactly those of the template", self.run_script("check").stderr)
        self.assertIn("Call this from inside a talk folder", self.run_script("check", cwd=self.project).stderr)

    def test_numbers_of_the_slides_and_the_notes_must_be_in_a_report(self):
        self.start()
        self.edit("\\title{TITLE}", "\\title{Docking finds 85\\% of poses, 9.5 times faster}")
        self.edit("  RESULTS\n", "  An RMSD of 1.42 and a score of 0.91 \\vspace{2.5cm} 0.45\\linewidth\n"
                                 "% left out: 3.33\n")
        self.edit("## 1. TITLE", "## 1. Docking finds 85% of poses, 9.5 times faster", name="script.md")
        self.edit("## 5. MESSAGE\n\nSCRIPT", "## 5. MESSAGE\n\nIt took 7.25 hours.", name="script.md")
        self.assertEqual(self.run_script("sync").returncode, 0)
        problems = self.run_script("check").stderr
        self.assertIn("talk.tex: these numbers are in no report of the talk's experiments: 9.5, 0.91, 7.25.", problems)
        listed = problems.split("experiments:")[-1]
        for number in ("1.42", "85", "2.5", "3.33", "0.45"):
            self.assertNotIn(number, listed)

    def test_a_portuguese_talk_reads_the_decimal_comma(self):
        self.start("--language", "pt")
        self.edit("  RESULTADOS\n", "  Um RMSD de 1{,}42 em 85\\% dos alvos; o outro 0,7.\n")
        self.assertIn("experiments: 0.7.", self.run_script("check").stderr)

    def test_figures_citations_notes_and_backups_are_checked(self):
        self.start()
        write(self.path("figures/curve.py"), "")
        self.edit("    \\item METHODS", "    \\item As before \\cite{2024-silva-docking,2025-lee-poses}. "
                                       "\\begin{tikzpicture}\\draw (0,0) -- (1,0);\\end{tikzpicture}")
        self.edit("\\appendix\n% Backup frames", "\\appendix\n\\begin{frame}[t]\\frametitle{Backup: Nothing}x\\end{frame}\n% Backup frames")
        self.edit("## 3. METHODS\n\nSCRIPT", "## 3. METHODS\n\nWe docked.", name="script.md")
        write(os.path.join(self.project, "literature", "notes", "2024-silva-docking.md"), NOTE.format("2024-silva-docking"))
        problems = self.run_script("check").stderr
        self.assertIn("figures/: the figure 'curve' lacks curve.pdf and curve.csv.", problems)
        self.assertIn("\\cite{2025-lee-poses}: there is no note literature/notes/2025-lee-poses.md", problems)
        self.assertIn("talk.tex: a diagram is drawn inline.", problems)
        self.assertIn("the backup frame 'Backup: Nothing' names no main frame", problems)
        self.assertIn("the \\note{} of main frame 3 ('METHODS') is not section 3 of script.md", problems)
        refused = self.run_script("build")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("2025-lee-poses", refused.stderr)

    def test_timing_from_the_baseline_or_the_slides_voice(self):
        self.start()
        self.assertIn("the Duration line must give the slot in minutes", self.run_script("timing").stderr)
        self.edit("**Duration:** not chosen", "**Duration:** 4", name="STATE.md")
        timed = self.run_script("timing")
        self.assertEqual(timed.returncode, 0, timed.stderr)
        self.assertIn("script.md holds 5 words", timed.stderr)
        state = read(self.path("STATE.md"))
        self.assertIn("**Pace:** 60 s a content frame (baseline)", state)
        self.assertIn("| 1. TITLE | title | 15 | 0:15 |", state)
        self.assertIn("| 5. MESSAGE | content | 60 | 4:15 |", state)
        self.assertIn("**Total:** 4:15 of the 4:00 slot", state)
        self.assertIn("**Checkpoints:** 25% (1:00): frame 2; 50% (2:00): frame 3; 75% (3:00): frame 4; "
                      "100% (4:00): frame 5", state)
        self.assertIn("<!-- Written by slides.py timing", state)
        problems = self.run_script("check").stderr
        self.assertIn("the main frames take 4:15 at the pace of the timing, over the 4:00 slot", problems)
        self.edit("**Duration:** 4", "**Duration:** 5", name="STATE.md")
        self.assertIn("the ## Timing section is not that of the frames as they are now", self.run_script("check").stderr)
        self.assertEqual(self.run_script("timing").returncode, 0)
        self.assertEqual(self.run_script("check").stderr, "")
        self.assertEqual(read(self.path("STATE.md")).count("## Timing"), 1)
        voice = os.path.join(self.config, "research-skills", "voice", "slides-en.md")
        write(voice, "# Slides voice: en\n\n## Pace and structure\n\nAbout 2 slides per minute.\n")
        self.edit("**Voice:** not asked", "**Voice:** yes", name="STATE.md")
        self.assertEqual(self.run_script("timing").returncode, 0)
        self.assertIn("**Pace:** 30 s a content frame (slides voice)", read(self.path("STATE.md")))
        write(voice, "# Slides voice: en\n\n## Pace and structure\n\nOne message a slide.\n")
        timed = self.run_script("timing")
        self.assertIn("the slides voice gives no pace", timed.stderr)
        self.assertIn("**Pace:** 60 s a content frame (baseline)", read(self.path("STATE.md")))

    def test_titles_pin_the_storyboard(self):
        self.start()
        printed = self.run_script("titles")
        self.assertEqual(printed.stdout, "1. TITLE\n2. QUESTION\n3. METHODS\n4. RESULTS\n5. MESSAGE\n")
        board = read(self.path("talk.titles.md"))
        self.assertIn("**Critic:** not yet", board)
        talk = read(self.path("talk.tex"))
        problems = slides.storyboard_problems
        os.chdir(self.talk)
        self.addCleanup(os.chdir, HERE)
        self.assertIn("no critic has judged the titles", " ".join(problems(talk)))
        write(self.path("talk.titles.md"), board.replace("**Critic:** not yet", "**Critic:** fresh subagent")
              .replace("**Verdict:** not yet", "**Verdict:** pass")
              .replace("1.\n2.\n3.\n", "1. Docking works.\n2. It is fast.\n3. It is simple.\n"))
        self.assertEqual(problems(talk), [])
        self.assertEqual(self.run_script("titles").stderr, "")
        self.edit("\\frametitle{MESSAGE}", "\\frametitle{A new message}")
        self.assertIn("is for other titles", " ".join(problems(read(self.path("talk.tex")))))
        self.assertIn("was for other titles; it is written afresh", self.run_script("titles").stderr)

    def test_final_needs_every_gate(self):
        self.start()
        for extension in (".py", ".csv", ".pdf"):
            write(self.path("figures/curve" + extension), "x\n")
        self.edit("  RESULTS\n", "  RESULTS \\includegraphics[width=0.8\\linewidth]{curve}\n")
        refused = self.run_script("final")
        self.assertEqual(refused.returncode, 2)
        for message in ("STATE.md: not every step is ticked.",
                        "talk.tex still holds: TITLE, AUTHORS, INSTITUTE, DATE, QUESTION, METHODS, RESULTS, MESSAGE, "
                        "SCRIPT.", "CHECKLIST.md: 17 of 17 items are not ticked.",
                        "There is no complete review of kind slides",
                        "talk.tex: the figure curve is scaled (width=0.8\\linewidth).",
                        "curve.pdf: there is no critique, figures/curve.critique.md",
                        "There is no talk.titles.md", "the ## Timing section is empty",
                        "## Rehearsals holds no timed rehearsal"):
            self.assertIn(message, refused.stderr)

    def test_round_needs_a_draft(self):
        self.start()
        refused = self.run_script("round", "--baseline")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("There is no build/talk.pdf", refused.stderr)

    @unittest.skipIf(shutil.which("latexmk") is None or shutil.which("pdflatex") is None, "no latexmk or pdflatex")
    def test_a_talk_is_built_measured_timed_judged_and_made_final(self):
        self.start()
        self.fill()
        self.edit("\\appendix\n% Backup frames", "\\appendix\n\\begin{frame}[t]\n  \\frametitle{Backup: Docking finds the pose}\n"
                                   "  One more detail.\n\\end{frame}\n% Backup frames")
        built = self.run_script("build")
        self.assertEqual(built.returncode, 0, built.stderr)
        self.assertIn("slides: wrote build/talk.pdf (draft).", built.stderr)
        with open(self.path("build/talk.pdf"), "rb") as handle:
            first = handle.read()
        shutil.rmtree(self.path("build"))
        self.assertEqual(self.run_script("build").returncode, 0)
        with open(self.path("build/talk.pdf"), "rb") as handle:
            self.assertEqual(handle.read(), first, "the build is not reproducible")
        if shutil.which("uv") is None:
            self.skipTest("uv is not installed")
        measured = self.run_script("round", "--baseline")
        critique = self.path("talk.critique.md")
        if measured.returncode == 0 and "measurement failed" in read(critique):
            self.skipTest("measure_figure.py could not run (no PyMuPDF in the uv cache and no network)")
        self.assertEqual(measured.returncode, 0, measured.stderr)
        self.assertIn("**Measured:** pass", read(critique), read(critique))
        write(critique, read(critique).replace("**Critic:** not yet", "**Critic:** fresh subagent, a model"))
        self.run_script("titles")
        write(self.path("talk.titles.md"), read(self.path("talk.titles.md"))
              .replace("**Critic:** not yet", "**Critic:** fresh subagent").replace("**Verdict:** not yet", "**Verdict:** pass")
              .replace("1.\n2.\n3.\n", "1. Docking finds the pose.\n2. It was tested.\n3. In most targets.\n"))
        self.edit("**Duration:** not chosen", "**Duration:** 5", name="STATE.md")
        self.assertEqual(self.run_script("timing").returncode, 0)
        state = read(self.path("STATE.md")).replace("- [ ] ", "- [x] ")
        write(self.path("STATE.md"), state.replace("`- YYYY-MM-DD m:ss: what the user said about it`. -->",
                                                   "`- YYYY-MM-DD m:ss: what the user said about it`. -->\n\n"
                                                   "- 2026-12-20 4:40: \"a bit fast on frame 4\""))
        write(self.path("CHECKLIST.md"), read(self.path("CHECKLIST.md")).replace("- [ ] ", "- [x] "))
        review = self.path("reviews/2026-12-20-slides.md")
        write(review, "# Review: slides\n\n**Date:** 2026-12-20\n**Roles:** cold reader\n\n## Findings\n\nNone.\n\n"
                      "## Summary\n\nNothing to change.\n")
        sealed = subprocess.run([sys.executable, REVIEWS, "seal", review, "talk.tex"], cwd=self.talk,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(sealed.returncode, 0, sealed.stderr)
        final = self.run_script("final")
        self.assertEqual(final.returncode, 0, final.stderr)
        self.assertTrue(os.path.isfile(self.path("talk.pdf")))
        self.assertIn("the last rehearsal took 4:40: about 66 s a content frame; the timing used 60 s (baseline)",
                      final.stderr)

    @unittest.skipIf(shutil.which("latexmk") is None or shutil.which("pdflatex") is None, "no latexmk or pdflatex")
    def test_a_profile_colour_theme_is_loaded_by_the_template(self):
        self.start()
        self.fill()
        self.assertEqual(self.run_script("build").returncode, 0)
        with open(self.path("build/talk.pdf"), "rb") as handle:
            plain = handle.read()
        voice_scripts = os.path.join(HERE, "..", "skills", "voice", "scripts")
        sys.path.insert(0, voice_scripts)
        sys.dont_write_bytecode = True
        try:
            import voice
        finally:
            sys.path.pop(0)
        profile = ("# Figures: slides\n\n## Settings\n\n```ini\n[colour]\npage = #1E2A38\ntext = #F5F6FA\n"
                   "heading = #F2C14E\nbannertext = #1E2A38\naccent = #8FD3FF\nalert = #FF8A80\nexample = #A5E887\n```\n")
        write(self.path("figures/beamercolorthemeprofile.sty"), voice.slides_beamer_colours(profile, "test"))
        built = self.run_script("build")
        self.assertEqual(built.returncode, 0, built.stderr)
        with open(self.path("build/talk.pdf"), "rb") as handle:
            self.assertNotEqual(handle.read(), plain, "the profile's colours did not reach the PDF")
        self.assertNotIn("Overfull", read(self.path("build/talk.log")))

    def test_the_skill_names_every_command(self):
        skill = read(os.path.join(SKILL, "SKILL.md"))
        for command in ("start", "check", "sync", "titles", "timing", "build", "round", "final"):
            self.assertIn("scripts/slides.py " + command, skill)

    def test_the_talks_folder_is_shared_by_every_session(self):
        harness = os.path.join(HERE, "..", "skills", "harness")
        sys.path.insert(0, harness)
        sys.dont_write_bytecode = True
        try:
            import worktrees
        finally:
            sys.path.pop(0)
        self.assertTrue(worktrees.is_shared("slides/2026-12-01-poses/talk.tex"))
        self.assertFalse(worktrees.is_shared("slidesx/talk.tex"))
        self.assertIn("`posters/`, `slides/` and", read(os.path.join(harness, "setup", "agents-block.md")))

    def test_without_the_paper_skill_beside_it_it_refuses_with_exit_2(self):
        alone = tempfile.mkdtemp()
        try:
            shutil.copytree(SKILL, os.path.join(alone, "skills", "slides"), ignore=shutil.ignore_patterns("__pycache__"))
            done = subprocess.run([sys.executable, "-B", os.path.join(alone, "skills", "slides", "scripts", "slides.py"), "--help"],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        finally:
            shutil.rmtree(alone)
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("slides: the paper skill was not found beside this skill", done.stderr)


if __name__ == "__main__":
    unittest.main()
