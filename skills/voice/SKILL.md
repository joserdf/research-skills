---
name: voice
description: Build or update the author's profiles from an interview and samples of their own work - the writing voice for one language (English or Portuguese), the slides voice (how they write decks and talk scripts), the poster voice, and the figure style for documents, slides or posters (plots, diagrams, structures, images; for a poster also its page, type, grid and colours) - so that the revise, experiment-report, paper, poster and slides skills write and draw that way. Use when the user wants to set up, update or check their writing voice, slides or poster voice, or figure, plot or poster style.
---

# The author's voice

A voice profile records how the author writes in one language: register,
sentences, words, how they hedge, punctuation, and what a revision must not
change. The `revise` and `experiment-report` skills ask, each time, whether to apply it.

The same skill builds two other kinds of profile, each from its own samples
and interview:

- the **slides voice** (`slides-en.md`, `slides-pt.md`): how the author writes
  slides and talks, applied by the `slides` skill and by `revise` to a
  Beamer deck or a talk script (see Slides voice);
- the **poster voice** (`poster-en.md`, `poster-pt.md`): how the author
  writes posters, applied by the `poster` skill (see Poster voice);
- the **figure style** (`figures.md` for reports and papers,
  `figures-slides.md` for slides, `figures-poster.md` for posters): how the
  author's figures look, applied by the `experiment-report`, `paper`, `poster` and
  `slides` skills and judged by their figure critic (see Figure style).

Paths that start with `scripts/`, `assets/` or `references/` are inside this
skill's folder.

Every question to the user goes through the user-question tool:
`AskUserQuestion` in Claude Code, the question tool of other agents, plain chat
only when no such tool works. Put your recommended answer first. Never assume
an answer the user did not give.

## Where profiles live

One file per profile: `en.md`, `pt.md`, `slides-en.md`, `slides-pt.md`,
`poster-en.md`, `poster-pt.md`, `figures.md`, `figures-slides.md`,
`figures-poster.md`:

- global, for every project: `~/.config/research-skills/voice/` (under
  `$XDG_CONFIG_HOME` when it is set);
- per project, overriding the global one of the same name:
  `.agents/voice/` at the project root, committed with the project.

`python3 scripts/voice.py find <name>` prints the profile in use and where it
comes from. `python3 scripts/voice.py check <file>` lists what a profile
lacks.

## Steps

1. **Scope.** Ask for the language, and whether the profile is global or for
   this project only (recommended: global, unless the project has its own
   venue or co-authors whose style it follows). If a profile already exists
   there, read it and ask whether to refine it or start again.
2. **Samples.** Ask for texts the author wrote alone, in that language: papers,
   theses, reports, proposals, long e-mails. Two to five texts and a few
   thousand words in all are enough; ask for more when the samples are short
   or all of one kind. Ask the author to mark texts edited heavily by others
   or written with an AI tool, and leave those out. Read every sample in full.
   Samples are private: read them locally, never send them to an outside
   service, and quote only short passages in the profile.
3. **Draft from the samples.** Run `python3 scripts/voice.py measure
   <sample>...` (`.txt`, `.md`, `.tex`, `.docx`, or `.pdf` with pdftotext):
   it counts sentence lengths, sentences per paragraph, punctuation, first
   person and hedges per 1000 words, and frequent words and sentence openers,
   for each sample and for all of them. Then note what the samples show for
   each section of `assets/profile.md`, each point with the sample and a
   short quote or a measured number it comes from. Note where the samples
   disagree with each other. The numbers describe; the interview settles what
   they mean.
4. **Interview.** Ask what the samples cannot settle, in rounds through the
   question tool, a few questions at a time, each with the answer the samples
   suggest as the recommendation:
   - variety (American or British English; Brazilian or European Portuguese);
   - "we", "I" or impersonal voice, and when each;
   - how strongly they state results, and the hedges they prefer and avoid;
   - words and constructions they dislike in others' writing;
   - habits they want kept even where an editor would flag them;
   - where the samples disagree, which one is the voice they want.
5. **Write the profile.** Copy `assets/profile.md` to the chosen place and fill
   every section from the samples and the answers, saying for each point where
   it comes from. Leave `**Approved:** never`.
6. **Approve.** Show the profile and ask the user to approve it section by
   section; change what they reject and ask again. When every section is
   approved, set `**Approved:**` to today's date and run `voice.py check` on
   the file until it passes.
7. **Tell the user** where the profile is, that the project one overrides the
   global one, and that `revise` and `experiment-report` will ask before using it.

## Applying a profile

When another skill applies a profile, it:

- writes or revises within the profile: its register, its person, its words,
  its punctuation and its hedges;
- keeps every item under "Do not change", even where a catalog would flag it;
- never lets the profile override fidelity: numbers, citations, claims and the
  strength of each hedge stay as the evidence sets them, whatever the author's
  habit;
- never imitates the samples' content, only their manner.

## Drift check

`python3 scripts/voice.py measure <draft> --against <sample>...` prints how
far a draft written in a voice drifts from the author's samples. It gives two
signals, each beside the median and 95th percentile of the author's own
1000-word chunks, measured against the other samples:

- Burrows Delta over the samples' 150 most frequent words (`--words N`);
- the lzma compression distance (NCD).

Give it the whole draft, not a section. Below 2500 words of draft or 3 author
chunks it warns that the numbers are unstable, and still prints them.

The check is advisory: it always exits 0 and gates nothing. Above the
author's range means the draft uses the author's frequent words, or their
wording, differently. Within it does not mean the register, the hedges or the
claims match.

Take the samples from the profile's Samples section: use the listed paths
that exist on this machine. If none does, ask the user once for the files, or
skip the check. Never copy samples into the project. Show the result to the
user. When a signal is above the range, offer one `revise` pass in the voice.
Record nothing.

## Slides voice

The steps above, with these differences:

- the template is `assets/slides.md`, and the file is `slides-<lang>.md`;
- the samples are decks (PDF, Beamer `.tex`, PowerPoint) and talk scripts or
  speaker notes the author made alone; ask how long each talk was;
- read each deck slide by slide: count the words per slide, note whether the
  titles are claims or topics, and how text and figures share a slide;
- the interview also asks how many slides a minute, whether a talk opens with
  the question, a picture or a result, and how it ends;
- write the pace in Pace and structure as "N seconds per slide" or "N
  slides per minute": `slides.py timing` of the `slides` skill times a talk
  from it, and its `final` reports the pace of the last timed rehearsal, to
  correct it here only with the author.

The `slides` skill writes a talk in it, and the `revise` skill applies it to
a Beamer deck or a talk script in place of the prose profile, following Applying a profile; a deck's numbers and
citations stay as the evidence sets them.

## Poster voice

The steps above, with these differences:

- the template is `assets/poster.md`, and the file is `poster-<lang>.md`;
- the samples are posters (PDF or LaTeX) the author made alone; ask for which
  venue each was made;
- read each poster block by block: count the words in all and per block, note
  whether the title is a claim or a topic, how many columns and blocks, where
  the question and the take-home message sit, and how much of the page the
  figures take;
- the interview also asks what a reader should get in 30 seconds and in 5
  minutes, and whether numbers go in the text or only in the figures.

The `poster` skill applies it to the text of a poster, following Applying a
profile; the poster's numbers and citations stay as the evidence sets them.

## Figure style

A figure profile records how the author's figures look: venues and sizes,
type, colour roles, lines and axes, labels and panels, uncertainty, diagrams,
what they avoid, and which rules are hard. Its Settings block holds the values
the scripts apply. `figures.md` serves reports and papers; `figures-slides.md`
is a separate profile for slides, with its own palette and sizes;
`figures-poster.md` is the poster's, from its own template (see the poster
profile below).

1. **Scope.** Ask which profile (documents, slides or poster), and whether global or
   for this project. If one exists, read it and ask whether to refine it or
   start again.
2. **Samples.** Ask for three to eight figures the author likes and one or two
   they dislike, of the kinds they make (plots, diagrams, chemical
   structures, renders, images, composites). Prefer, in this order, the
   script or style file that drew it, the vector PDF or SVG, then a PNG. Ask
   whether each was made for print or for slides.
3. **Measure.** For each PDF, SVG or image, run
   `uv run --script scripts/measure_figure.py <file> --png <file>.png`. It
   prints the size in mm, the fonts and whether they are embedded, the text
   sizes, the line widths and the colours; look at the PNG for what numbers do
   not catch. For a raster sample, pass `--width-mm` with its printed width.
   A screenshot gives a style, never data. Then run `python3
   scripts/voice.py extract <sample>... [--target slides|poster]` on the PDF,
   SVG, PowerPoint (`.pptx`) and Beamer (`.tex`, `.sty`) samples together: it
   prints a draft Settings block, each value after a `; from:` line with the
   evidence for it (a PowerPoint theme's colour slots and fonts, Beamer's
   `\definecolor` and `\setbeamercolor`, the measured sizes and colours), and
   leaves `?` where the samples settle nothing. Show the author the measured
   values and the draft, and ask whether they hold for all their figures.
4. **Interview**, in rounds, each with the answer the samples suggest as the
   recommendation: venues (widths, fonts and line weights from each venue's
   author guidelines; venue rules win over taste); colour roles and
   colormaps; type and sizes; line, marker and axis conventions; legends or
   direct labels; panel labels; uncertainty; diagrams (shapes, arrows and
   what each means, flow direction); what they avoid; which rules are hard.
   `references/figure-baseline.md` holds the rules every figure keeps, with
   or without a profile; the profile adds to them and never relaxes them.
5. **Write the profile.** Copy `assets/figures.md` to the chosen place (for
   slides, name it `figures-slides.md` and make its first line
   `# Figures: slides`; its Settings block may add a `[type]` section with
   `title_pt`, `body_pt` and `caption_pt`, which raise the deck floors of 24,
   18 and 12 pt and never lower them), and fill every section and the
   Settings block from the samples and the answers. Leave
   `**Approved:** never`.
6. **Approve** section by section, as for a voice profile, then run
   `voice.py check` until it passes.
7. **Try it.** Run `python3 scripts/voice.py figures <folder> --profile
   <file>`, draw one of the samples again with the result, and run
   `python3 scripts/voice.py extract <redrawn PDF> --against <file>`: it
   lists each font, size, line width, colour or page that is off the profile,
   with the nearest value the profile has, and exits 1 when anything is. A
   `voice: not checked:` line names what the profile leaves undefined (no
   `[font] names`, no palette, no venue widths): nothing is measured against
   it, so fill it in or accept that. What is off is a value the profile
   missed or a script that does not apply it; fix that and draw again until
   it passes.
   Then show the author both figures, and adjust the profile until they
   accept it.

The `experiment-report` and `paper` skills ask once per text whether to apply it. When
they do, `voice.py figures <figures folder>` writes `profile.mplstyle`
(stacked last by the figure scripts), `figstyle.sty` (colours and TikZ
styles for diagrams) and, when the profile has `[structure]`,
`structure.json` (RDKit drawing options for 2D structures). `[panels]`,
`[render]` and `[raster]` write nothing; the figure critic judges against
them and against the rest of the profile.

The `slides` skill asks the same about `figures-slides.md`. Besides the
figures, `figcritic.py slides` measures each page of the built deck (measure a
deck with `measure_figure.py <file> --layout --pages`) against fixed floors,
title 24, body 18 and the smallest text 12 pt: the profile's first venue's
`font_min_pt` can raise the smallest, and its `[raster]` `min_dpi` the image
floor of 300 ppi; neither can lower them. A slides profile may add
`[colour]`, every key optional: `page`, `text`, `heading` (frame titles and
the title), `accent` (bullets and structure), `alert` (`\alert` text),
`example`, and `banner`/`bannertext` (the band behind the title slide's
title), with `min_contrast` and `pairs` as for a poster. A key left out keeps
`talk.tex`'s colour (page #FFFFFF, text #000000, heading and accent #3333B3,
alert #BF0000, example #008000; banner the heading, bannertext the page).
`voice.py check` measures text, heading, accent, alert and example on the
page, and bannertext on banner. With `[colour]`, `voice.py figures <folder>
--slides` also writes `beamercolorthemeprofile.sty`, which `talk.tex` loads;
without it, nothing changes. `voice.py extract --target slides` proposes the
roles from sample decks (a PowerPoint theme's slots, a Beamer deck's
`\setbeamercolor`, or a PDF's measured colours).

**The poster profile** starts from `assets/figures-poster.md` (first line
`# Figures: poster`), not from `assets/figures.md`. Its samples are whole
posters as well as their figures; measure a poster PDF with
`measure_figure.py <file> --layout`, which adds each text line with its size
and position and each image with its placed size and pixels. Besides the
figure sections it has `[page]` (size and the printer's margin), `[type]`
(title, headings, body, captions and footer in pt at print size), `[grid]`
(columns, gutter and side margins) and `[colour]` (the theme's colour roles,
each text colour at a contrast of at least 4.5:1). `voice.py check` refuses
type sizes below the floors (title 72, body 24, captions 18 pt), a grid that
does not fit the page, and low contrast. `voice.py figures <folder> --poster`
also writes `beamercolorthemeprofile.sty`, the `[colour]` roles as the
poster theme's colours; `[page]`, `[type]` and `[grid]` write nothing, and
`figcritic.py poster` measures the built poster against them.

## Credits

`voice.py extract` follows two ideas of dembrandt
(https://github.com/dembrandt/dembrandt), which extracts a website's design
tokens: each value shown with the evidence behind it, and a check that fails
when a new build drifts from a committed baseline. Only the ideas are
followed; no code was copied.
