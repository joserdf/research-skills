---
name: images
description: Prepare raster images (micrographs, gels, photographs, instrument output) and screenshots of web pages or apps as figures - crop, draw a scale bar, capture a page at a fixed size - with a provenance file that records every step back to the original, for the figures skill's image and screenshot kinds. Use when a figure of a report, a paper, slides or a poster is an image or a screenshot.
---

# Images and screenshots

An image or a screenshot is a figure of kind `image` or `screenshot` in the
`figures` skill. That skill owns the plan, the pin and the critic rounds;
this one says how to make the file so that every pixel can be traced back to
its source.

Paths that start with `scripts/` are inside this skill's folder. Both
scripts are uv scripts: `uv run --script scripts/<script>.py ...` installs
their pinned dependencies. Run them from the folder that holds `figures/`.

## Integrity rules

These follow the image-integrity policies of Nature Portfolio and PLOS; a
figure that breaks one is a faithfulness finding.

- The original stays as it came from the instrument or the source, in
  `figures/inputs/`, listed in the plan's Inputs. Every figure is made from
  it by recorded steps; nothing is edited by hand.
- Allowed: cropping, rotating by multiples of 90 degrees, a scale bar,
  arrows or labels drawn on top, and a contrast or brightness change applied
  to the whole image and in the same way to every image it is compared with
  (`same_contrast` in `[raster]`), never so far that data disappear. A
  nonlinear change (gamma), pseudo-colour or a change to one channel of a
  merged image is said in the caption.
- Never: moving, cloning, erasing or retouching a region; a change applied to
  part of an image; splicing lanes or fields without a visible gap and a word
  in the caption; resampling an image to raise its dpi.
- A micrograph has a scale bar, its length given in the caption. The pixel
  size comes from the instrument's metadata, never from a guess.

## Crop and scale bar

```
uv run --script scripts/images.py crop figures/inputs/cells.tif figures/cells.png --box 120,80,1320,980
uv run --script scripts/images.py scalebar figures/cells.png figures/cells-bar.png --um-per-px 0.325 --length-um 50
```

- `crop` keeps the box `LEFT,TOP,RIGHT,BOTTOM` in pixels (right and bottom
  excluded); `scalebar` draws a filled bar, white or black, in a bottom
  corner, and prints the length to give in the caption. Neither resamples or
  filters a pixel.
- Each writes `<output>.provenance.json`: the original's sha256, every step
  with its parameters and its input's sha256, the output's sha256, size and
  dpi, and the Pillow and Python versions. A step on an output that has a
  provenance file adds to its chain; a step refuses an input that changed
  after its record was written.
- `--dpi` stores the resolution in the output; it changes no pixel. Set it
  so that the width in pixels / dpi is the printed width; when the image has
  too few pixels for 300 dpi (the `[raster]` `min_dpi`) at that width, print
  it smaller or tell the user, never upsample.
- Plan: Kind `image`; Inputs the original and the chain's commands (write
  them in a `figures/<name>.sh` and list it); Build
  ``bash figures/<name>.sh`` with the Pillow version from the provenance
  file. Contrast changes are not done by this script: when one is needed,
  write a short Pillow or scikit-image script that applies it to the whole
  image, list it, and apply the same one to every image compared.

## Screenshots

```
uv run --script scripts/screenshot.py http://localhost:8501 figures/app.png --width 700 --height 450 --wait-for "[data-testid=stApp]"
```

- It opens the page in headless Chromium with a fixed viewport, light
  scheme, en-US, UTC and reduced motion, waits for the network to go idle
  (and for `--wait-for`), stops animations, hides the caret, and saves the
  PNG. `--element SELECTOR` captures one element; `--full-page` the whole
  page; `--scale 2` doubles the pixels per CSS pixel.
- `<output>.provenance.json` records the URL, the options, the browser and
  Playwright versions and the sha256 of the page's HTML. A page that shows a
  date, a random id or live data gives a new sha256 each time; say in the
  plan what changes between captures.
- Playwright needs a browser once:
  `uv run --with playwright==1.65.3 playwright install chromium` (a
  download), or `--channel chrome` to use the installed Google Chrome.
- A state that needs clicks or typing is not for this script. Use the
  `figures` skill's `vendor/webapp-testing` copy to explore the app, then
  write a Playwright script that reaches the state with the same fixed
  context and saves the PNG, list it in Inputs, and run it in Build.
- Text size at print: a screenshot printed at width W mm from a viewport of
  V CSS pixels shows a font of F CSS pixels at F x W / V x 72 / 25.4 pt.
  For the 5 pt floor, V must be at most F x W x 72 / (25.4 x 5): a 14 px
  font printed 89 mm wide needs a viewport of at most 706 px. Choose
  `--width` from this, not from the screen you have.
- Plan: Kind `screenshot`; Inputs the capture script (when there is one) and
  what the page is built from (the app's commit, a fixture file); Build the
  command, with the app's version and the browser version from the
  provenance file.
