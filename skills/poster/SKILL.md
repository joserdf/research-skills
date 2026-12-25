---
name: poster
description: Make a conference poster in LaTeX (beamerposter with the gemini theme, LuaLaTeX) from one or more closed experiments of a project that follows the research-skills conventions, step by step with the user - venue and story, figures at column width, text block by block, then build, critic rounds on the whole poster that measure the page, type sizes, margins, grid, overlaps, image resolution and fonts, a sealed review and a checklist before the final PDF. Every number is checked against the experiments' reports. Use when the user wants to make, continue or check a poster.
---

# Poster

A poster reports closed experiments, as a paper does. It lives in
`posters/<slug>/` of the project folder, a shared folder (the research-skills rules): write
it in the project folder, never in a worktree, and commit it with
`shared.py`. It holds:
- `poster.tex`, from a three-column template in English or Portuguese whose
  layout follows the gemini theme's sample;
- `theme/`: the gemini theme (`beamerthemegemini.sty`,
  `beamercolorthemegemini.sty`) and its licence, copied by `start`;
- `STATE.md`: the experiments, the language, the venue, the voice and
  figure style answers, the steps in their fixed order, the next step and the
  history;
- `CHECKLIST.md`: what no script can check (names, the print test, colour
  blindness, a peer test, the printer);
- `figures/` (as in a paper: `<name>.py`, `<name>.csv`, `<name>.pdf`, or a
  plan `<name>.plan.md`; each with its critique `<name>.critique.md`),
  `reviews/`, and `poster.critique.md`, the critic rounds on the whole poster.

It needs `latexmk`, LuaLaTeX and the Raleway and Lato fonts (the theme's),
and `uv` for the measurements. Paths that start with `scripts/`, `assets/` or
`vendor/` are inside this skill's folder; the harness is
`.agents/skills/harness/` of the project; the `paper`, `figures`, `voice`,
`review`, `revise` and `latex` skills are beside this one. `poster.py` uses
the `paper` skill's script, so both must be installed. Every question to the
user goes through the user-question tool (`AskUserQuestion` in Claude Code,
the question tool of other agents, plain chat only when no such tool works),
with your recommended answer first. Never assume an answer the user did not
give.

## Rules

- **Closed experiments only.** A poster says nothing an experiment did not
  show. Each experiment must be closed and merged, with its report written.
- **Numbers come from the reports.** Every decimal number and every
  percentage in the title and on the poster must appear, as written, in
  `report/report.tex` of one of the poster's experiments. `poster.py check`
  lists the others; lengths (`12cm`, `0.3\paperwidth`) are not numbers. Round
  in the report first, not on the poster.
- **Claims stay within their evaluation type.** Each measurement declares one
  in its `PLAN.md`, and a claim goes no further than its ceiling (the agents
  block lists them), in the title and the take-home message too.
- **Citations come from the notes.** Cite with `\cite{<note name>}` only papers
  with a literature note that holds a BibTeX entry. `poster.py build` writes
  `references.bib` from them.
- **Facts come from the user.** Authors, affiliations, logos, contact, QR
  codes, funding and acknowledgements: ask for each; never invent one.
- **The steps go in order.** Tick a step in `STATE.md` only when the user
  approves it, and only after every step above it. A later session starts
  from Next step.
- **Writing.** Read the `experiment-report` skill's `references/writing.md`. A poster
  says less than a paper: short sentences, one message per block.

## Start

1. Ask which closed experiments the poster reports, its working title and
   slug, and its language (the project's by default).
2. From the project folder run
   `python3 scripts/poster.py start <slug> --experiments <a>,<b> [--language en|pt]`.
   It refuses an experiment that is not closed or has no report.
3. **Voice.** `python3 <voice folder>/scripts/voice.py find poster-<lang>`.
   If there is a poster voice, ask whether to write in it and set the Voice
   line to `yes` or `no`; with none, set `no`. Then
   `voice.py find figures-poster` for the poster profile, and set the Figure
   style line the same way. When it is `yes`, run
   `python3 <voice folder>/scripts/voice.py figures figures/ --poster` from
   the poster folder: besides the figure styles it writes
   `figures/beamercolorthemeprofile.sty`, which `poster.tex` loads in place
   of gemini's colours.
4. Read each experiment's `PLAN.md`, `STATE.md`, `report/report.tex`,
   `RETRO.md` and its figures, and the literature notes they cite. Then commit:
   `python3 <harness>/shared.py commit -m "Start the poster <slug>" posters/<slug>`.

## Steps

Work one step at a time. Show each piece to the user, apply their changes, and
tick the step when they approve it. Add a History line, set Next step, and
commit after each step.

1. **Venue, page and story.** Ask for the venue and its poster rules: page
   size and orientation, logos, a fixed header, the printer's bleed and file
   limits. Set the Venue line, and the page in `poster.tex` (`width` and
   `height` of `beamerposter`, in cm) to the profile's `[page]` when there
   is one. Then agree on the story: the question, the two or three results
   that answer it, and the take-home message, and which block holds each.
2. **Figures, one by one.** Make each figure as the `paper` skill's step 1
   does, through the `figures` skill's plan, build and critic rounds, at the
   width of one poster column (the profile's `[venue.column]`, else
   `\colwidth` of the template: 356 mm on A0), never scaled in `poster.tex`.
   A poster figure carries larger type than a paper's: the profile's
   `[font]`, else the poster floors (captions 18 pt at print size).
3. **Text, block by block.** Question, Methods, Results, Take-home message,
   in that order, each agreed with the user before the next. Results cite
   the figures and the numbers of the reports; the message says what the
   results showed and no more. In the poster voice when the Voice line is
   `yes`.
4. **Title, authors, logos and footer.** Offer three titles; the user picks
   or writes one. Ask for the authors, their affiliations, the logo files
   (into `figures/`), the contact or QR code, funding and acknowledgements.
   Replace TITLE, AUTHORS, INSTITUTE and FOOTER.
5. **Build and look.** Run `poster.py build`, fix what it and the LaTeX log
   say (the `latex` skill), and look at the whole page rendered at 100% and
   at a quarter size with the user: balance, reading order, empty or crowded
   blocks. The log misses text that runs out of a block; the eye does not.
6. **Critic rounds on the whole poster.** Run `poster.py round` with
   `--profile <figures-poster.md>` or `--baseline`. It measures
   `build/poster.pdf` (one page, the page shape, the smallest text against
   the caption floor, the title and the body against theirs, the side
   margins, text in a gutter, overlapping text, the resolution of each image
   at its placed size, fonts not embedded) and adds a round to
   `poster.critique.md` with the PDF's sha256 and each failure as an open
   finding. Then give the poster to a fresh critic (the `figures` skill's
   Critic, with its `references/critic.md`, which has a section for a whole
   poster; give it `poster.tex`, the reports and the profile or baseline in
   place of a plan, and the kept findings that
   `python3 <harness>/figcritic.py ledger poster.critique.md` prints). Fix
   every open finding, rebuild, and run the next round with a new critic.
   After three rounds, ask the user about each finding still open: keep it
   (`-- kept: <their reason>`) or another round (`--more "<their words>"`,
   only when they ask).
7. **Review, claim check and seal.** Run the `review` skill with kind
   `poster` from inside `posters/<slug>/`, then the `revise` skill on the
   text, in the voice when the Voice line is `yes`, and `poster.py check`
   again. Run the claim check of the `review` skill on `poster.tex` when it
   cites notes. Seal the review:
   `python3 <harness>/reviews.py seal reviews/<review>.md poster.tex`. Any
   later edit needs a new review, and a rebuild a new critic round.
8. **Checklist and final.** Go through `CHECKLIST.md` with the user, ticking
   each item only after checking it; the print test and the peer test need
   them. Then run `poster.py final`.

## Commands

- `python3 scripts/poster.py check`: from inside the poster folder. Lists the
  problems of `STATE.md`, figures without their script or data (or their
  plan), TikZ drawn inline, citations without a note, and numbers that are in
  no report.
- `python3 scripts/poster.py build`: writes `references.bib` and the draft
  `build/poster.pdf`. It stops only on a citation without a note; it prints
  the other problems as warnings, with what the LaTeX log says, and warns
  when the PDF is over 50 MB.
- `python3 scripts/poster.py round (--profile FILE | --baseline) [--more WORDS]`:
  measures `build/poster.pdf` and adds a critic round to
  `poster.critique.md`.
- `python3 scripts/poster.py final`: writes `poster.pdf` only when check
  passes, every step is ticked, no placeholder is left, `CHECKLIST.md` is all
  ticked, a sealed review of kind `poster` covers `poster.tex` as it is, its
  claims file backs every sentence that cites a note, every figure it
  includes is unscaled and passes the `figures` skill's check, the LaTeX log
  is clean of undefined references, pending reruns, bibliography errors and
  missing fonts or characters, and the last round of `poster.critique.md`
  covers this PDF, with a critic and no open finding.

Tell the user where the PDF is. Commit it with the sources.

## Credits

- The theme is gemini by Anish Athalye (MIT), in `vendor/gemini/`, unchanged;
  `assets/poster.tex` follows its sample's layout. See its `NOTICE`.
- `assets/CHECKLIST.md` is adapted from K-Dense's latex-posters checklist
  (MIT), whose low ends give the type floors; the checks of its
  `review_poster.sh` are re-implemented in `figcritic.py poster`. See
  `vendor/latex-posters/NOTICE`.
