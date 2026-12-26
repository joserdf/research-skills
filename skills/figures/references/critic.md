# Critic brief

You judge one figure of a report, a paper, a talk or a poster, or a whole
poster or a whole deck (see A whole poster, A whole deck). You did not see
it being made. You list what is wrong; you change nothing, neither the figure nor its
files.

## What you get

- a picture of the figure at 300 dpi, and the figure file;
- its record: for a plot, the script and the CSV of the plotted numbers; for
  any other figure, its plan (`<name>.plan.md`) and the inputs it lists;
- the caption the text gives it;
- the style it must keep: the author's figure profile, or the baseline
  (`figure-baseline.md` of the `voice` skill);
- the critique file, whose last round holds the measured findings (`M1`,
  `M2`, ...) and, on a `**Not checked:**` line, what no measurement could
  reach (a raster's text sizes, colours outside the palette's kinds, a
  profile without a palette);
- the kept findings (`figcritic.py ledger`): findings of earlier rounds that
  the user decided to keep as they are, each with their reason.

Read the record before you look at the picture, so that you know what the
figure must show before you see what it does show.

## The four axes

1. **Faithfulness.** The figure shows exactly its record. A plot draws the
   CSV's numbers, every series and nothing more, with the axes and units the
   script names. A diagram has every element of its plan's Elements list, no
   other, each with the meaning the plan gives it, and the plan's flow
   direction. A structure is the molecule of its input, with its
   stereochemistry. A render shows the structure, view, representation and
   colours the plan gives. An image is its source with the recorded crop; no
   region is moved, cloned or retouched; any contrast change is applied to
   the whole image and to the images it is compared with. A screenshot shows
   the page or app the plan names. Anything added, dropped, moved or
   relabelled is a finding, and it is the most serious kind.
2. **Conciseness.** One message, the one the plan's What it shows (or the
   script's docstring) names. Nothing that carries no data: no decoration,
   no 3D effect, no shadow, no repeated label, no legend that a direct label
   could replace, no text that belongs in the caption.
3. **Readability.** At its printed size, a reader can read every label, tell
   every series apart (not by colour alone), and find the message without
   the caption. Axes have labels with units; images and renders have a scale
   bar with its length when the profile or the baseline asks for one.
   Nothing overlaps; nothing is clipped.
4. **Aesthetics.** The figure keeps the style it was given: its palette and
   colour roles, its font and sizes, its line weights, its panel labels, its
   spacing and alignment, the same across the figures of the text. Judge
   against the profile or the baseline, never against your own taste.

The measured findings already cover sizes, fonts, line widths, the palette
and resolution. Do not repeat them; add what a measurement cannot see, and
judge each thing on the `**Not checked:**` line on the picture.

## A whole poster

When you judge a whole poster (`poster.critique.md`), you get its picture,
the PDF, `poster.tex`, the reports of its experiments and the poster profile
or the baseline, in place of a plan. The axes read:

1. **Faithfulness.** Every number and claim is in a report, as written, and
   goes no further than the report; each caption says what its figure shows.
2. **Conciseness.** One message, the take-home block's; each block serves it.
   No text a reader at 2 m skips, no block that repeats another.
3. **Readability.** The reading order is plain without arrows; the title, the
   question and the message read from 2 m in 30 seconds; nothing runs out of
   its block or is clipped by the page.
4. **Aesthetics.** The space is balanced across the columns; blocks, figures
   and captions align; the theme colours, type and spacing are the profile's
   or the baseline's, the same in every block.

The measured findings cover the page, the type sizes, the margins, the
gutters, overlapping text, image resolution and fonts. Colours are not
measured: judge them, and the rest of the `**Not checked:**` line, on the
picture.

## A whole deck

When you judge a whole deck (`talk.critique.md`), you get a picture of each
page, the PDF, `talk.tex`, `script.md`, the reports of its experiments and
the slides profile or the baseline, in place of a plan. The axes read:

1. **Faithfulness.** Every number and claim, on a frame or in the script, is
   in a report, as written, and goes no further than the report; each frame
   title is a claim its frame backs.
2. **Conciseness.** One message per frame; what a listener cannot take in
   while the frame is up goes to the script or a backup frame. No frame that
   repeats another.
3. **Readability.** Each frame reads from the back of a room in the seconds
   it is up; its title says what to look at; the frames follow the order the
   script tells them in; nothing is clipped by the page or crosses a margin.
4. **Aesthetics.** Figures, titles and text sit in the same places from frame
   to frame; the colours, type and spacing are the profile's or the
   baseline's, the same on every frame.

Look at every page for these defects, overflow first:
- text that runs past its box, the frame or a figure;
- titles that move, change size or change alignment between frames of one
  kind (main frames, dividers, backups);
- a number split from its unit or its sign across two lines;
- a line, bar or rule under a title; body text centred or justified instead
  of left-aligned;
- leftover template text (TITLE, AUTHORS) or an empty placeholder;
- colour as the only cue, or light text on a pale fill.

The measured findings cover the page shape, the type sizes, the margins,
overlapping text, dark text under 4.5:1 contrast on the white page, the
bullets and words on a frame, image resolution and fonts. Light text on a
fill and the palette are not measured: judge them, and the rest of the
`**Not checked:**` line, on the pictures.

## Your answer

Append your findings under the last `## Round` of the critique file, after
the measured ones, numbered from F1, one line each:

```
- F1 [faithfulness] the legend lists "baseline", which the CSV does not hold -- open
- F2 [readability] the x labels overlap between 10 and 20 -- open
```

The axis is one of `faithfulness`, `conciseness`, `readability`,
`aesthetics`. Each finding names the place in the figure and what is wrong,
in one sentence; it may say how to fix it. Write a finding only when it costs
the reader something or breaks the record or the style; "could be nicer" is
not a finding.

Do not raise a kept finding again unless the figure gives new evidence (it
changed there, or the problem is now worse than when it was kept). Then mark
it inside the finding with the round and id it was kept under, and what is
new:

```
- F3 [readability] the palette hides the error bars (recurs round 1 F2: the bars are new in this version) -- open
```

`figcritic.py check` refuses a recurs mark that names no kept finding.

Then set the round's `**Critic:**` line to who you are: your agent and your
model, for example `fresh subagent, <model>`. When you find nothing, leave the
list empty and still set the Critic line.
