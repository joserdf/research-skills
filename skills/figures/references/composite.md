# Kind: composite

A figure of several panels (a, b, c), each panel a figure of its own kind
with its own plan or plot record.

## Files

- Each panel: its own figure in `figures/` (`<name>-a.pdf`,
  `<name>-b.png`, ...), planned, pinned and critiqued like any figure.
- `figures/<name>.tex`: a standalone document that loads `figstyle` and
  places the panels with `\includegraphics` at their own size (no `width`,
  `height` or `scale`), with the panel letters.
- `figures/<name>.pdf` and `figures/<name>.plan.md`: Inputs every panel file,
  `figures/<name>.tex` and `figures/figstyle.sty`; Build as for a diagram,
  `cd figures && latexmk -pdf -interaction=nonstopmode <name>.tex && latexmk -c <name>.tex`
  with the TeX Live year.

## Layout

- Each panel is built at the size it takes in the composite, so the
  composite never scales it; the panels' widths and the gutters add up to
  the printed width.
- Panel letters follow `[panels]` of the profile (or the baseline): case,
  bold, size in pt, position (top left by default), gutter in mm. Put them
  as TikZ nodes over each panel's corner, or in a `tabular` above it; the
  same for every composite of the text.
- Panels that share an axis or a colour scale share its range and labels;
  say so in the plan.
- Start the file from the diagram template (`figcritic.py plan --kind
  diagram` on a scratch name shows it) and replace the picture with the
  panels.

## Rules

- A composite never redraws a panel: a change goes to the panel's own
  figure, which then needs a new round.
- The composite gets its own critic rounds: alignment, letters, shared
  scales, and the one message of the whole figure.
