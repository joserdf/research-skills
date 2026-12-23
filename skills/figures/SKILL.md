---
name: figures
description: Plan, make and critique the figures of a report or a paper - plots, TikZ diagrams, 2D chemical structures, 3D renders, images and screenshots, composites, figures drawn by outside tools and hand-made ones - so that each is faithful to its source, measured against the author's figure style or the baseline, and judged by a fresh critic before it goes into a final PDF. Use when making, fixing or checking a figure, or when experiment_report.py or paper.py lists a figure problem.
---

# Figures

Every figure of a report or a paper is made from a record and judged before it
goes into a final PDF:

- a **plan** says what it shows and what it is made from, and the user
  approves it before anything is drawn;
- it is **built** by one command from pinned inputs, at the size it is
  printed;
- a script **measures** it, and a **fresh critic** judges it, in rounds pinned
  to the figure's sha256, until no finding is open.

`experiment_report.py final` and `paper.py final` refuse a figure that misses any of
this. They compare hashes only; they never rebuild a figure.

Paths that start with `references/`, `assets/` or `vendor/` are inside this
skill's folder. The
script is the harness's `figcritic.py`: `../harness/figcritic.py` beside this
skill, or `.agents/skills/harness/figcritic.py` in a project. Run it from the
folder that holds `figures/` (the experiment, or the paper).

Every question to the user goes through the user-question tool:
`AskUserQuestion` in Claude Code, the question tool of other agents, plain chat
only when no such tool works. Put your recommended answer first. Never assume
an answer the user did not give.

## Kinds

| Kind | Files in `figures/` | Inputs the plan pins | How to build it |
|---|---|---|---|
| plot | `<name>.py`, `<name>.csv`, `<name>.pdf` | none: the script and the CSV are the record | the `experiment-report` skill's Figures section |
| diagram | `<name>.tex` (standalone), `<name>.pdf`, `<name>.plan.md` | `<name>.tex`, `figstyle.sty` | `references/diagram.md` |
| structure | `<name>.png` or `.svg` drawn by RDKit, its script, `<name>.plan.md` | the `.smi`, `.mol` or `.sdf`, the script, `structure.json` | `references/structure.md` |
| render | `<name>.png`, `<name>.plan.md` | the structure file, the PyMOL, ChimeraX or Blender script | `references/render.md` |
| image | `<name>.png`/`.tif`, `<name>.plan.md` | the original image, the crop and annotation script | `references/image.md` |
| screenshot | `<name>.png`, `<name>.plan.md` | the capture script; the page or app version in Build | `references/screenshot.md` |
| composite | `<name>.pdf`, `<name>.plan.md` | each panel's file and the script that places them | `references/composite.md` |
| external | `<name>.pdf`/`.png`, `<name>.plan.md` | the tool's source file (`.drawio`, `.svg`) | `references/external.md` |
| hand-made | the exported file, `<name>.plan.md` | none; Source names the editable file or link | `references/hand-made.md` |

A plot follows the `experiment-report` skill's Figures section: one script that reads run
results, writes the CSV of exactly the plotted numbers and draws the PDF. Its
script's docstring and its CSV are its plan.

Read the reference of a figure's kind before you plan it. The references
send you to the tools below; each tool's own instructions say how to call it.

## Tools

- **Skills of this repository**: `molrender` (PyMOL, ChimeraX), `blender`
  (Blender with Molecular Nodes) and `images` (crop, scale bar, screenshot),
  beside this skill, and `assets/structure.py` here (RDKit drawings).
- **Copies of outside skills** in `vendor/`, each with its licence and a
  `NOTICE` that gives the source commit and every change:
  - `vendor/drawio/`: draw.io's diagram skill, for external figures;
  - `vendor/webapp-testing/`: Anthropic's webapp-testing skill, to explore
    an app before a screenshot;
  - `vendor/theme-factory/`: Anthropic's theme-factory skill, colour and
    font themes to propose for a slides or poster profile;
  - `vendor/scientific-visualization/`: two scripts of K-Dense's
    scientific-visualization skill, `image_metadata.py` (size, dpi at a
    width, fonts of a figure file) and `palette_audit.py` (contrast of a
    colour against a background, grey-scale separation).
- None of them uses the network, a browser URL or an MCP server in a build.
  Never install a tool without asking the user; when one is missing, say
  which and offer another kind that needs none.

## Steps

1. **Style.** The `experiment-report`, `paper`, `poster` or `slides` skill has asked whether this
   text follows the author's figure profile (`figures.md`,
   `figures-slides.md` for slides, or `figures-poster.md` for a poster; the
   `voice` skill builds them). When it does, run
   `python3 <voice folder>/scripts/voice.py figures figures/` once (with
   `--slides` or `--poster` for those profiles): it writes
   `profile.mplstyle` (plots stack it last), `figstyle.sty` (diagrams) and,
   when the profile has `[structure]`, `structure.json` (RDKit drawing
   options). Without a profile, figures keep the baseline: the `voice`
   skill's `references/figure-baseline.md`, `figure.mplstyle` and the
   `experiment-report` skill's `assets/figstyle.sty`.
2. **Plan.** For any figure that is not a plot, run
   `python3 figcritic.py plan figures/<name> --kind <kind>`. Fill in What it
   shows, Elements, Style, Build and Inputs. For a diagram, sketch it in the
   plan first: boxes, arrows, labels, what each means, the flow direction and
   the palette roles, no TikZ yet. Show the plan to the user and ask for
   approval; change what they reject. When they approve, set `**Approved:**`
   to the date. Draw nothing before that.
3. **Build.** Make the figure with the command in Build, from the inputs the
   plan lists, at the width it is printed (a venue width of the profile, or
   of the baseline); a document includes it without `width`, `height` or
   `scale`. Use the tool's command line, never a GUI session that leaves no
   record, and no live connection to a running app. A diagram is a
   standalone `figures/<name>.tex` that loads `figstyle` (the template
   `figcritic.py plan` writes); the text never draws TikZ inline. A 2D
   structure is drawn by RDKit (`assets/structure.py`) with `structure.json`
   applied, as a PNG (its
   metadata are on by default) or an SVG with `AddMoleculeMetadata`, so that
   the molecule can be read back.
4. **Pin.** Run `python3 figcritic.py pin figures/<name>.plan.md`. Pin again
   after any input changes.
5. **Critic rounds.** Run `python3 figcritic.py round figures/<name>.<ext>`
   with `--profile <the figure profile>` or `--baseline`, and `--width-mm`
   for a raster figure. It measures the figure, adds a round to
   `figures/<name>.critique.md` with the figure's sha256, writes each failed
   measurement as an open finding, reads a 2D structure back and compares it
   with its input, and prints the path of a picture of the figure. Then give
   the figure to a fresh critic (see Critic) and let it write its findings
   under the round. Fix every open finding, rebuild, and run the next round
   with a new critic. After three rounds, ask the user about each finding
   still open: keep it, with their reason (`-- kept: <their reason>`), or run
   another round (`--more "<their words>"`, only when they ask; the words go
   into the round's `**More:**` line).
6. **Hand-made figures.** A figure drawn by hand (BioRender, a GUI edit) has
   Kind `hand-made`, Build `none`, and Source: its editable file or the link
   to it. The user exports it into `figures/`, checks it, and sets
   `**Signed off:**` to the date themselves. It still gets critic rounds.
7. **Check.** `python3 figcritic.py check figures/<name>.<ext>` lists what
   still stops the figure. The final builds run the same check on every
   figure the text includes.

## Critic

The critic is a fresh agent that has not seen the figure being made: a
subagent where you can start one, otherwise a new session. Start a new one for
every round. Give it:

- `references/critic.md`, its brief;
- the picture `figcritic.py round` printed, and the figure file itself;
- the record: for a plot its script and CSV; for any other figure its plan
  and the inputs it lists;
- the caption the text gives the figure;
- the figure profile applied, or the `voice` skill's
  `references/figure-baseline.md`;
- the critique file, to append its findings to the last round;
- the kept findings, as `python3 figcritic.py ledger figures/<name>.critique.md`
  prints them: what the user decided to keep, and why. The critic raises one
  again only with new evidence, marked `(recurs round <r> <id>: <what is
  new>)`; `figcritic.py check` refuses a mark that names no kept finding.

Its findings go under the last round, one line each, and it sets `**Critic:**`
to who it is (agent and model). It changes nothing else.

## Credits

Planning a figure's elements and style before drawing it, and critiquing it
from a render on faithfulness, conciseness, readability and aesthetics,
follows the pattern described by Zhu et al., "PaperBanana: Automating Academic
Illustration for AI Scientists", arXiv:2601.23265 (2026). Only the pattern is
followed; no text, prompt or code was copied.

The `vendor/` copies keep their licences: draw.io's skill
(jgraph/drawio-mcp, Apache-2.0), Anthropic's webapp-testing and theme-factory
skills (anthropics/skills, Apache-2.0), and K-Dense's scientific-visualization
scripts (K-Dense-AI/scientific-agent-skills, MIT, Copyright (c) 2025 K-Dense
Inc.).
