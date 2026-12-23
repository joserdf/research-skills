---
name: latex
description: Build LaTeX documents with latexmk, read what their logs say is wrong (undefined references and citations, pending reruns, BibTeX and Biber errors, missing fonts and characters, overfull boxes), check Beamer decks and posters by rendering them, and bring figure files (PDF, EPS, TIFF, SVG, PNG, JPEG) into a document. Use when a LaTeX build fails or warns, when experiment_report.py or paper.py lists a LaTeX log problem, before a final PDF, when checking slides or a poster, or when a figure file will not go into a document.
---

# LaTeX

Reports, papers, slides and posters are LaTeX built by latexmk. This skill
says how to build them, how to read what the build says, and what the log
cannot tell you.

The log reader is the harness's `latexlog.py`: `../harness/latexlog.py`
beside this skill, or `.agents/skills/harness/latexlog.py` in a project.

## Rules

- **Read, then edit by hand.** The scripts only read. Every fix is an edit
  you make in the source and show to the user; nothing rewrites a `.tex` or
  `.bib` file on its own.
- **latexmk from TeX Live.** Call the installed `latexmk`; never copy it
  into a project or a skill (it is GPL). No class or style file (`.cls`,
  `.sty`, `.bst`, mostly under the LPPL) is bundled either: the report and
  paper templates use what TeX Live has, and a venue's class comes from the
  venue (the paper's `venue/` folder).
- **Never install anything without asking.** When a tool, a package or a
  font is missing, say which, and ask the user; offer a way around it when
  there is one.

## Build

```
max_print_line=10000 latexmk -pdf -interaction=nonstopmode -halt-on-error -outdir=build <name>.tex
```

- `-xelatex` or `-lualatex` in place of `-pdf` when the document loads
  `fontspec` (system fonts, Unicode text without `inputenc`).
- `max_print_line=10000` stops TeX from cutting log lines at 79 characters,
  which splits file names and messages. `experiment_report.py` and `paper.py` build this
  way and then read the log.
- latexmk runs LaTeX, BibTeX or Biber and LaTeX again until the references
  settle. A rerun that is still asked for after latexmk means something
  changes on every run (a label in a float that moves between pages, a page
  reference near a page break): find it, do not raise the run limit.

## Read the log

```
python3 latexlog.py build/<name>.log [--min-overfull PT]
```

It reads the log and the `.blg` of BibTeX or Biber beside it. Each line gives
the file and input line when the log names them, and the page being built.
Exit status 1 when a `stop` line or a LaTeX error is listed.

| Line | What | `experiment_report.py final`, `paper.py final` |
|---|---|---|
| stop | undefined reference or citation | refuse |
| stop | LaTeX, a package or Biber asks for another run | refuse |
| stop | BibTeX or Biber error (with the `.bib` line when BibTeX gives it) | refuse |
| stop | a character the font does not have (XeLaTeX and LuaLaTeX drop it and still exit 0) | refuse |
| stop | a font family replaced by another one (`T1/zzz/m/n` drawn in `T1/cmr/m/n`) | refuse |
| warn | overfull box larger than 1 pt (or `--min-overfull`) | print |
| warn | a font shape replaced inside its family (bold small caps drawn as bold) | print |
| warn | BibTeX or Biber warning | print |

Drafts (`experiment_report.py build`, `paper.py build`) print every line and refuse
nothing.

How to fix them:

- **Undefined reference.** The `\label` is missing or misspelled, or sits
  in a file that is not `\input`. Search the source for the key.
- **Undefined citation.** In a report or a paper the key is the name of a
  literature note and the `.bib` is written from the notes; `experiment_report.py` and
  `paper.py` name a key with no note before LaTeX runs. Elsewhere, the entry
  is missing from the `.bib` or the `.bib` has an error (see the `.blg`).
- **Missing character.** Choose a font that has it (with `fontspec`, a
  `\newfontfamily` for that text), or write it with a command the font has
  (`$\geq$`). Never let the PDF go out without it.
- **Missing font family.** The family named is not installed. Ask the user
  before installing it; otherwise choose one that is.
- **Overfull box.** Rewrite the sentence, give a long word or URL a break
  point (`\-`, `\url`), or shrink the table or the figure at its source. Do
  not hide it with `\sloppy` over the whole document or with
  `\hfuzz`. An overfull box under 1 pt is invisible and is not listed.

## Slides and posters: render and look

A clean log does not mean a clean slide. Built on TeX Live 2024 with Beamer
3.71 (2024/01/06):

- An overflow inside a `block`, `alertblock` or `exampleblock` is logged,
  but its input line is the end of the block, the `columns` or the frame,
  not the line that overflows.
- The size logged can be much smaller than what shows: a rule 6 cm wide in a
  column block of a Madrid deck was logged 16.7 pt too wide and crossed into
  the next block.
- Content in a TikZ `overlay`, in a `\makebox[0pt]` or on a frame with
  `[shrink]` overflows with no warning at all.

`latexlog.py` adds a note when the log is a Beamer deck's. A poster made
with beamerposter uses the same blocks. So, after every build of slides or a
poster, render each page and look at it:

```
pdftoppm -png -r 80 build/<name>.pdf build/page
```

Look at every page for text past a block's edge or the slide's, blocks that
overlap, a table merged into the title bar, and text too small to read.

Credit: the rule that Beamer's warnings cannot be trusted and every slide
must be rendered and looked at comes from Noi1r's beamer skill
(github.com/Noi1r/beamer-skill, MIT). Its claim that Beamer suppresses
overfull warnings inside blocks did not hold in the test above; the
findings listed here are what that test showed.

## chktex (optional)

When `chktex` is installed (TeX Live ships it), it gives style advice on the
source:

```
chktex -q -I0 -v0 <name>.tex
```

Each line is `file:line:column:number:message`; exit status 2 means it found
something. It is advice, not a check: no build refuses on it, and in
Portuguese text its advice on quotes and spacing often does not apply. Show
the user what is worth fixing. When it is not installed, say so and go on;
never install it.

## Figure files

A figure goes into a document at the size it is printed, without `width`,
`height` or `scale` (the `figures` skill makes it so).

| File | pdfLaTeX | What to do |
|---|---|---|
| PDF | included | The best form for plots, diagrams and drawings. Check that its fonts are embedded: `pdffonts <file>.pdf`, column `emb` all `yes`. |
| EPS | converted at each build by `epstopdf` into `<name>-eps-converted-to.pdf` | Convert once (`epstopdf <name>.eps`), keep the `.eps` as the input and include the PDF, so the build does not depend on the conversion. |
| TIFF | refused: `Unknown graphics extension: .tif` | Convert it without loss to PNG with the `images` skill (the TIFF stays the input, the conversion is in the plan). A venue that wants TIFF gets it as a separate export at submission, never in the build. |
| SVG | not read | Export to PDF with Inkscape, as an `external` figure (the `figures` skill's `references/external.md`). Do not use the `svg` package: it needs shell escape. |
| PNG | included | Raster: plots and drawings are better as PDF. Check the pixels at the printed width (below). |
| JPEG | included | Photographs only; its compression blurs lines and text. |

To check a raster at its printed width, use K-Dense's `image_metadata.py`,
kept in the `figures` skill:

```
uv run --with pillow==13.0.0 --with pypdf python3 <figures skill>/vendor/scientific-visualization/scripts/image_metadata.py <file> --target-width-mm 89 --min-dpi 300
```

It prints a JSON report (size, mode, dpi at that width, fonts of a PDF's
first page); a limit it misses is a `checks` entry with `"status": "fail"`,
and the exit status is then 1.
