# Figure baseline

The rules every figure keeps, with or without a figure profile. A profile adds
to them and may make a number stricter, never looser. The figure critic treats
each rule marked **hard** as a failure and the others as findings to weigh.

They come from journal author guidelines and published advice:
Nature's figure specifications
(<https://research-figure-guide.nature.com/figures/preparing-figures-our-specifications/>),
PLOS's figure guidelines (<https://journals.plos.org/plosone/s/figures>),
Elsevier's artwork sizing
(<https://www.elsevier.com/about/policies-and-standards/author/artwork-and-media-instructions/artwork-sizing>),
Rougier, Droettboom and Bourne, "Ten simple rules for better figures", PLOS
Computational Biology 2014 (<https://doi.org/10.1371/journal.pcbi.1003833>),
and Wilke, *Fundamentals of Data Visualization*
(<https://clauswilke.com/dataviz/>). A venue's own guidelines win over these.

## Measured (`measure_figure.py`)

- **hard** Text at print size is at least 5 pt (Nature: 5 to 7 pt; Elsevier:
  7 pt, sub- and superscripts at least 6 pt).
- **hard** Lines are at least 0.25 pt at print size (Nature: 0.25 to 1 pt).
- **hard** Every font is embedded. Prefer Type 1 or TrueType (matplotlib
  `pdf.fonttype 42`) to Type 3.
- **hard** A figure is drawn at the width it is printed and included at its
  own size, without `width`, `height` or `scale` in `\includegraphics`, so the
  sizes above hold in print. It is no wider than the venue's widest figure
  (Nature 89 or 183 mm; Elsevier 90, 140 or 190 mm); a plot takes one of the
  venue's widths, a diagram cropped to its content may be narrower.
- **hard** A raster image is at least 300 dpi at its printed width (Nature
  and PLOS; Elsevier asks 500 dpi for images with text or lines, 1000 for
  line art).
- Colours come from a colour-blind-safe palette: Paul Tol's bright set (the
  experiment-report skill's `figure.mplstyle`) or Okabe and Ito's
  (<https://clauswilke.com/dataviz/color-pitfalls.html>).

## Judged by the critic

- **hard** Faithfulness: the figure shows exactly its source (a plot its CSV,
  a diagram its plan, a structure its input file, an image its source and
  recorded crop). Nothing is added, dropped or moved.
- **hard** Every axis has a label with units; a scale bar on an image or a
  render has its length.
- **hard** Bar axes start at zero; an axis that does not is marked as broken
  (Rougier, rule 7).
- **hard** No rainbow or jet colormap for continuous data: its lightness
  does not rise steadily (Rougier, rule 6; Wilke,
  <https://clauswilke.com/dataviz/color-pitfalls.html>).
- Colour alone never carries a category; shape, line style or a direct label
  doubles it (Wilke, <https://clauswilke.com/dataviz/redundant-coding.html>).
- Three to five categories told apart by colour work best; past eight the
  reader cannot match colours to categories (Wilke, colour pitfalls).
- Direct labels where they fit, legends where they do not, never over data
  (Wilke, redundant coding).
- No 3D effects, shadows, background patterns, coloured text or decoration
  that carries no data (Nature; Rougier, rule 8).
- No background gridlines (Nature), unless the profile asks for them.
- One message per figure; a caption that says it.
- Panel labels a, b, c in one style across all figures of the text.
- Text in the figure is not the caption: the caption goes in the document.
