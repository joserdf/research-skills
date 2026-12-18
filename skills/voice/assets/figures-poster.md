# Figures: poster

**Approved:** never

<!-- The author's poster style: the page, the type, the grid and the colours
of the poster, and the figures on it (plots, diagrams, chemical structures,
3D renders, images and composites). Each statement says where it comes from:
a sample (file name and what was measured or seen) or the interview. The
Settings block at the end is what the scripts apply; the sections above it
are what the critic judges against. -->

## Venues

<!-- The conference or the printer: page size and orientation, the bleed and
the safe margin the printer asks for, and any rule of the venue (logo, a
fixed header, a QR code). Venue rules win over the author's taste. -->

## Page, grid and type

<!-- Columns and gutters, the side margins, how the header and the footer
sit; the type sizes at print size for the title, the block headings, the body,
the captions and the footer. The low ends of K-Dense's checklist (title 72 pt,
body 24 pt, captions 18 pt, at A0) are floors a profile never lowers. -->

## Theme colours

<!-- The colour of each part of the poster: page, body text, banner and its
text, block headings, accent (bullets, rules), alert and example boxes. Every
text colour has a contrast of at least 4.5:1 on its background. -->

## Typography

<!-- Font family and names in the figures, sizes at print size, mathematics
font, case of axis labels ("Time (s)" or "time [s]"), units in parentheses or
brackets. -->

## Colour

<!-- The role of each colour in the figures (main series, comparison,
reference or control grey, highlight), the colormaps for continuous data, the
most categories shown by colour alone, and how colour is doubled by shape or
line style. -->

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

<!-- Node shapes and what each means, arrow styles and what each means, the
direction of flow, colours by role, icons or none, how much text a node
holds. -->

## Structures, renders and images

<!-- Optional: leave it empty when the author makes none of these. 2D
structures: atom palette, ACS 1996 style or a fixed bond length, the same
scale across panels. 3D renders: program, background, ray tracing,
representation and colour by role. Images: smallest resolution, scale bars,
the same contrast across compared panels. Logos and QR codes: where they sit
and how large. -->

## Avoid

<!-- What the author does not want: walls of text, 3D charts, rainbow
colormaps, shadows, gradients behind text, logos larger than the title. -->

## Hard rules

<!-- The rules the critic must treat as failures, not preferences. Every venue
rule with a number is hard. -->

## Samples

<!-- The posters and figures this profile was built from: path, kind, liked
or disliked, and what was measured from each. -->

## Settings

<!-- The values the scripts apply. voice.py figures --poster writes
profile.mplstyle, figstyle.sty, structure.json (with [structure]) and
beamercolorthemeprofile.sty (the [colour] roles for the gemini theme of the
poster skill). [page] is the printed page in mm, margin_mm the printer's safe
margin around every text and image; [type] sizes are in pt at print size
(title_pt, body_pt and caption_pt are at least 72, 24 and 18); [grid] sets
the columns, the gutter between them and the side margin of the column area;
[venue.column] is one column wide (double_width_mm two columns and a gutter),
for the figures. [colour] roles: page, text, banner, bannertext, heading,
accent, and optional alert and example (default: page); pairs adds
foreground/background pairs to the ones the theme uses; min_contrast is at
least 4.5. The values below are the gemini theme's colours on an A0
landscape page. -->

```ini
[page]
width_mm = 1189
height_mm = 841
margin_mm = 5

[type]
title_pt = 72
heading_pt = 48
body_pt = 28
caption_pt = 24
footer_pt = 24

[grid]
columns = 3
gutter_mm = 29.7
side_mm = 29.7

[colour]
page = #FFFFFF
text = #000000
banner = #40739E
bannertext = #F5F6FA
heading = #40739E
accent = #273C75
alert = #E8F4FF
example = #F5F6FA
min_contrast = 4.5

[venue.column]
width_mm = 356
double_width_mm = 742
font_min_pt = 18
line_min_pt = 1

[font]
family = sans-serif
names = Lato, Arial, DejaVu Sans
size_pt = 24
usetex = no

[palette]
cycle = #0072B2, #D55E00, #009E73, #CC79A7, #56B4E9, #E69F00
main = #0072B2
comparison = #D55E00
reference = #999999

[lines]
width_pt = 3
marker_size_pt = 10
styles = -, --, :, -.

[axes]
spines = left, bottom
ticks = out
grid = no

[diagram]
line_pt = 3
corner_pt = 6
arrow = Stealth

[raster]
min_dpi = 300
scale_bar = required
same_contrast = yes
```
