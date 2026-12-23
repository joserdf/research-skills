# Kind: diagram

A diagram drawn in TikZ: a workflow, a method's steps, a model's parts, a
timeline. For a diagram drawn in draw.io, see `external.md`.

## Files

- `figures/<name>.tex`, a standalone document that loads `figstyle`;
  `figcritic.py plan --kind diagram` writes it, with `figures/figstyle.sty`
  (the baseline; `voice.py figures` writes the profile's).
- `figures/<name>.pdf`, the build; the text includes it at its own size.
- `figures/<name>.plan.md`; Inputs `figures/<name>.tex` and
  `figures/figstyle.sty`.

## Plan before TikZ

The plan's Elements list every box, arrow and label, what each means, the
flow direction (left to right or top to bottom, one only) and the colour
role of each group. The user approves this sketch; only then write TikZ.
The critic checks the PDF against this list, element by element.

## Build

`cd figures && latexmk -pdf -interaction=nonstopmode <name>.tex && latexmk -c <name>.tex`,
with the TeX Live year from `pdflatex --version` in Build. The template
switches off the PDF's date and trailer id, so a rebuild gives the same file.

## Style

- Use `figstyle`'s styles: `fig node`, `fig arrow`, `fig font`, and the
  colours `figc1` to `figc7` (the palette, in order) and `figmain`. Never set
  a font size, line width or colour by hand: a profile change then reaches
  every diagram.
- Text at the printed size is at least the profile's (or the baseline's)
  smallest size; the standalone page is the printed size, so the PDF is
  never scaled.
- Placement with the `positioning` library (`right=of a`), not coordinates,
  so that a change of one label does not break the layout.
- Colour carries a role named in the plan, never decoration; a reader must
  be able to tell groups apart without it (shape, label or position).
- A chart with data is a plot (the `experiment-report` skill's Figures section), not a
  TikZ diagram; pgfplots with hand-typed numbers breaks the record.
