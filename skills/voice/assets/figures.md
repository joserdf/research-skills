# Figures

**Approved:** never

<!-- The author's figure style, for plots, diagrams, chemical structures, 3D
renders, images and composites. Each statement says
where it comes from: a sample (file name and what was measured or seen) or
the interview. The Settings block at the end is what the scripts apply; the
sections above it are what the critic judges against. -->

## Venues

<!-- Where the figures go (journals, report, slides) and each venue's widths
in mm, font range and minimum line weight, from its author guidelines. Which
venue rules win when they conflict with the author's taste: venue first. -->

## Typography

<!-- Font family and names, sizes at print size, mathematics font, case of
axis labels ("Time (s)" or "time [s]"), units in parentheses or brackets. -->

## Colour

<!-- The role of each colour (main series, comparison, reference or control
grey, highlight), the colormaps for continuous data, the most categories
shown by colour alone, and how colour is doubled by shape or line style. -->

## Lines, markers and axes

<!-- Line widths, marker shapes and sizes, which spines are drawn, tick
direction, grid or none, axis ranges (does a bar axis start at zero). -->

## Legends, labels and panels

<!-- Legend or direct labels, and where. Panel labels: a or A or (a), bold or
not, where they sit. Annotations and significance marks. -->

## Uncertainty

<!-- What error bars or bands show (SD, SEM, a confidence interval), and
whether n is given in the figure or the caption. -->

## Diagrams

<!-- Node shapes and what each means, arrow styles and what each means (solid
for data, dashed for control), the direction of flow, colours by role, icons
or none, how much text a node holds. -->

## Structures, renders and images

<!-- Optional: leave it empty when the author makes none of these. 2D
structures: atom palette (RDKit default or black and white), ACS 1996 style
or a fixed bond length, the same scale across panels. 3D renders: program,
background (white or transparent), ray tracing, representation and colour by
role. Images and screenshots: smallest resolution, scale bars and their
place, the same contrast across compared panels, what is masked. Composites:
gutters, alignment, panel label place. -->

## Avoid

<!-- What the author does not want: 3D, rainbow colormaps, shadows, coloured
text, chartjunk, legends over data. -->

## Hard rules

<!-- The rules the critic must treat as failures, not preferences. Every venue
rule with a number is hard. -->

## Samples

<!-- The figures this profile was built from: path, kind (plot, diagram,
structure, render, image, composite), liked or disliked, and what was
measured from each. -->

## Settings

<!-- The values the scripts apply. voice.py figures turns this block into
profile.mplstyle for matplotlib, figstyle.sty for TikZ and, when [structure]
is there, structure.json for RDKit drawings. Every [venue.NAME] needs
width_mm, font_min_pt and line_min_pt; the first venue sets the default
figure size. Colours are #RRGGBB. [panels], [structure], [render] and
[raster] are optional; drop the ones the author does not use. A slides
profile may add [type] with title_pt, body_pt and caption_pt, at least 24,
18 and 12 (the deck floors the critic measures), and [colour] with any of
page, text, heading, accent, alert, example, banner and bannertext (the
deck's colour roles; a key left out keeps talk.tex's colour; each text
role at a contrast of at least 4.5:1 on page, bannertext on banner). [structure]
sizes are RDKit pixels; [raster] min_dpi and [render] dpi are at least 300. -->

```ini
[venue.journal]
width_mm = 89
double_width_mm = 183
font_min_pt = 5
line_min_pt = 0.25

[font]
family = sans-serif
names = Arial, Helvetica, DejaVu Sans
size_pt = 7
usetex = no

[palette]
cycle = #0072B2, #D55E00, #009E73, #CC79A7, #56B4E9, #E69F00
main = #0072B2
comparison = #D55E00
reference = #999999

[lines]
width_pt = 1.0
marker_size_pt = 3
styles = -, --, :, -.

[axes]
spines = left, bottom
ticks = out
grid = no

[diagram]
line_pt = 0.8
corner_pt = 2
arrow = Stealth

[panels]
case = lower
bold = yes
size_pt = 8
position = top-left
gutter_mm = 2

[structure]
palette = bw
acs1996 = yes

[render]
background = white
ray = yes
supersample = 3
dpi = 300

[raster]
min_dpi = 300
scale_bar = required
same_contrast = yes
```
