---
name: slides
description: Make a talk - a 16:9 Beamer deck for pdflatex with speaker notes - from one or more closed experiments of a project that follows the research-skills conventions, step by step with the user - audience, slot and story, a storyboard of claim titles judged by a fresh critic, figures and frames one by one, a spoken script synced into the notes, a timing budget with checkpoints, critic rounds that measure every page (type floors, margins, overlaps, words and bullets per frame, image resolution, fonts), timed rehearsals, a sealed review and a checklist before the final PDF. Every number, in the notes too, is checked against the experiments' reports. Use when the user wants to make, continue, time or check a talk, a presentation or a slide deck.
---

# Slides

A talk reports closed experiments, as a paper does. It lives in
`slides/<slug>/` of the project folder, a shared folder (the research-skills rules): write it
in the project folder, never in a worktree, and commit it with `shared.py`. It
holds:
- `talk.tex`, a 16:9 Beamer deck for pdflatex, from the template in English
  (`assets/talk.tex`) or Portuguese (`assets/talk-pt.tex`): a title frame,
  main frames, an optional References frame, then `\appendix` and the backup
  frames;
- `script.md`: the spoken text, one section per main frame, headed
  `## <n>. <the frame's title>`; `slides.py sync` writes each section into its
  frame's `\note{}`;
- `STATE.md` (`assets/STATE.md`): the experiments, the language, the
  Duration, the voice and figure style answers, the steps in their fixed
  order, the Timing section, the Rehearsals, the next step and the history;
- `CHECKLIST.md` (`assets/CHECKLIST.md`): what no script can check;
- `talk.titles.md`: the storyboard, the frame titles and the three points a
  fresh critic takes from them;
- `figures/` (as in a paper: `<name>.py`, `<name>.csv`, `<name>.pdf`, or a
  plan `<name>.plan.md`; each with its critique `<name>.critique.md`),
  `reviews/`, and `talk.critique.md`, the critic rounds on the whole deck.

It needs `latexmk` and pdflatex, and `uv` for the measurements. Paths that
start with `scripts/` or `assets/` are inside this skill's folder; the harness
is `.agents/skills/harness/` of the project; the `paper`, `figures`, `voice`,
`review`, `revise` and `latex` skills are beside this one. `slides.py` uses the
`paper` skill's script and the `voice` skill's, so all three must be
installed. Every question to the user goes through the user-question tool
(`AskUserQuestion` in Claude Code, the question tool of other agents, plain
chat only when no such tool works), with your recommended answer first. Never
assume an answer the user did not give.

## Rules

- **Closed experiments only.** A talk says nothing an experiment did not show.
  Each experiment must be closed and merged, with its report written.
- **Numbers come from the reports.** Every decimal number and every
  percentage in the title, on the frames and in the notes must appear, as
  written, in `report/report.tex` of one of the talk's experiments.
  `slides.py check` lists the others. Round in the report first, not on a
  slide or in the script.
- **Claims stay within their evaluation type.** Each measurement declares one
  in its `PLAN.md`, and a claim goes no further than its ceiling (the agents
  block lists them), in the titles and the script too.
- **Titles are claims.** A main frame's title is a full sentence that says
  what the frame shows, not a topic ("Docking finds the pose in 85% of the
  targets", not "Results"). A listener who reads only the titles takes the
  talk's three points home.
- **Citations come from the notes.** Cite with `\cite{<note name>}` only
  papers with a literature note that holds a BibTeX entry. `slides.py build`
  writes `references.bib` from them.
- **script.md is the source of the notes.** Edit the script, then run
  `slides.py sync`; never edit a `\note{}` by hand. `check` lists a note that
  differs from its section.
- **Facts come from the user.** Authors, affiliations, the date and the event,
  logos, funding and acknowledgements: ask for each; never invent one. Only
  the user can time a rehearsal: write down their time and their words, never
  an estimate.
- **The steps go in order.** Tick a step in `STATE.md` only when the user
  approves it, and only after every step above it. A later session starts
  from Next step.
- **Writing.** Read the `experiment-report` skill's `references/writing.md`. A frame says
  less than a paragraph: one message, a figure or a few short lines, 20 to 40
  words at most (the Beamer user guide; in Garner and Alley's study the
  slides that were understood better averaged 21 words); a title of at most
  two lines. The details go in the script and the backup frames.
- **Colour.** Without a profile colour theme: black on the white page,
  `\alert` in the template's dark red. With one (the figures-slides profile's
  `[colour]`, written to `figures/beamercolorthemeprofile.sty` in step 3),
  its roles: page, text, heading, accent, alert, example, and the title
  slide's band (banner, bannertext). Any other coloured text must reach 4.5:1
  on the page (on white, Paul Tol's blue #4477AA, green #228833 or purple
  #AA3377 do; his red #EE6677 does not). No shaded backgrounds beyond the
  page and the title band, and never colour as the only cue. Never shrink text or
  use `shrink` to make a frame fit: cut, split the frame or move it to the
  script.

## Start

1. Ask which closed experiments the talk reports, its working title and slug,
   and its language (the project's by default).
2. From the project folder run
   `python3 scripts/slides.py start <slug> --experiments <a>,<b> [--language en|pt]`.
   It refuses an experiment that is not closed or has no report, and writes
   `talk.tex` with a `\note{SCRIPT}` in each main frame and `script.md` with a
   section per main frame.
3. **Voice.** `python3 <voice folder>/scripts/voice.py find slides-<lang>`.
   If there is a slides voice, ask whether to write in it and set the Voice
   line to `yes` or `no`; with none, set `no`. With `yes`, the voice's Pace
   and structure times the talk (`slides.py timing`). Then
   `voice.py find figures-slides` for the slides profile, and set the Figure
   style line the same way.
4. Read each experiment's `PLAN.md`, `STATE.md`, `report/report.tex`,
   `RETRO.md` and its figures, and the literature notes they cite. Then
   commit:
   `python3 <harness>/shared.py commit -m "Start the talk <slug>" slides/<slug>`.

## Steps

Work one step at a time. Show each piece to the user, apply their changes, and
tick the step when they approve it. Add a History line, set Next step, and
commit after each step.

1. **Audience, slot and story.** Ask who the audience is (specialists,
   neighbouring fields, the public), the kind of talk (a conference slot, a
   seminar, a defence, a lightning talk), and the slot in minutes, questions
   excluded: set the Duration line to that number. Then agree on the story:
   the question, the two or three results that answer it, and the take-home
   message. Plan about one content frame a minute, less at a fast pace, and
   say how many frames that gives.
2. **Storyboard: the frame titles.** Write the main frames with their titles
   only: the claims of the story, in order, a divider where the talk changes
   part. Run `slides.py titles`; it prints the titles and writes
   `talk.titles.md`. Give a fresh critic the printed titles and nothing else
   of the talk; it writes, in `talk.titles.md`, its name on the Critic line,
   the three take-home points it took from them, and under Findings anything
   that blurred them. Show the points to the user next to the story of step
   1: the Verdict is `pass` when they are the talk's points; else rewrite the
   titles and run `titles` again with a new critic.
3. **Figures, one by one.** Make each figure as the `paper` skill's step 1
   does, through the `figures` skill's plan, build and critic rounds, at the
   width it takes on its frame (the `width_mm` of the profile's first
   `[venue.NAME]`, else at most the text width of the template: 144 mm),
   never scaled in `talk.tex`. A slide figure carries larger type than a
   paper's: no text under the venue's `font_min_pt`, else under 12 pt at its
   placed size (`round` measures it on the page), and fewer elements: one
   point per figure. When the Figure style line is `yes`, run
   `python3 <voice folder>/scripts/voice.py figures figures/ --slides` from
   the talk's folder first: with a `[colour]` section it also writes
   `figures/beamercolorthemeprofile.sty`, which `talk.tex` loads (the deck's
   colours and the title band); without one the deck stays black on white.
4. **Frames, one by one.** In the order of the storyboard, each agreed with
   the user before the next: the figure or the few lines that back the title,
   in the slides voice when the Voice line is `yes`. Add a backup frame
   after `\appendix` for each question the user expects, titled
   `Backup: <the main frame's title>`. Then the title frame: ask for the
   authors, affiliations, the date or the event, and replace TITLE, AUTHORS,
   INSTITUTE and DATE.
5. **Script and notes.** Write `script.md`, one section per main frame, in
   what the user would say aloud: the transition into the frame, what to look
   at, what it shows. In the slides voice when the Voice line is `yes`. Run
   `slides.py sync`, and have the user read the script aloud once and change
   what does not sound like them.
6. **Build and look.** Run `slides.py build`, fix what it and the LaTeX log
   say (the `latex` skill), and look at every page rendered with the user
   (`latex` skill: render each Beamer page and look at it): crowded frames, a
   figure too small to read from the back, a title over two lines.
7. **Critic rounds on the whole deck.** Run `slides.py round` with
   `--profile <figures-slides.md>` or `--baseline`. It measures every page of
   `build/talk.pdf` (the page shape, the smallest text against the caption
   floor, each page's largest text against the title floor, the body size of
   the deck against the body floor, the margins, overlapping text, text
   under 4.5:1 contrast on the page (white, or the profile's page colour;
   text that close to the page that it must sit on a fill is left to the
   critic), with a profile the text colours that are none of its colour
   roles or palette colours, the bullets and words of body text
   on a frame, the resolution of each image at its placed size, fonts not
   embedded) and adds a round to `talk.critique.md`
   with the PDF's sha256 and each failure as an open finding. Then give the
   deck to a fresh critic (the `figures` skill's Critic, with its
   `references/critic.md`, which has a section for a whole deck; give it
   `talk.tex`, `script.md`, the reports and the profile or baseline in place
   of a plan, and the kept findings that
   `python3 <harness>/figcritic.py ledger talk.critique.md` prints). Fix
   every open finding, rebuild, and run the next round with a new critic.
   After three rounds, ask the user about each finding still open: keep it
   (`-- kept: <their reason>`) or another round (`--more "<their words>"`,
   only when they ask).
8. **Timing and rehearsal.** Run `slides.py timing`. It writes the Timing
   section of `STATE.md`: the seconds of each main frame, the total against
   the Duration and the frame due at each quarter of the slot; it prints the
   script's length in minutes at 130 words a minute, a rough estimate only.
   `check` refuses a total over the slot: cut a frame, never the pace. Then
   the user rehearses aloud, timed, as they will give it (`pdfpc -d
   <minutes>` shows the notes and the pace; it is GPL-3.0, not part of these
   skills, and need not be installed). Add one line per timed run to
   Rehearsals in their words: `- YYYY-MM-DD m:ss: what they said about it`.
   A run over the slot means cutting, then another run.
9. **Review, claim check and seal.** Run the `review` skill with kind
   `slides` from inside `slides/<slug>/`, then the `revise` skill on the
   frames and `script.md`, in the voice when the Voice line is `yes`, then
   `slides.py sync` and `slides.py check` again. Run the claim check of the
   `review` skill on `talk.tex` when it cites notes. Seal the review:
   `python3 <harness>/reviews.py seal reviews/<review>.md talk.tex`. Any
   later edit needs a new review, and a rebuild a new critic round.
10. **Checklist and final.** Go through `CHECKLIST.md` with the user, ticking
    each item only after checking it; the projector and colour checks need
    them. Then run `slides.py final`. It reports the content-frame pace of the
    last rehearsal: ask the user whether the slides voice's Pace and
    structure should say it (the `voice` skill), and never change it without
    them.

## Commands

All of them run from inside `slides/<slug>/`, except `start`.

- `python3 scripts/slides.py start <slug> --experiments <a>,<b> [--language en|pt]`:
  from the project folder; writes the talk's folder.
- `python3 scripts/slides.py check`: lists the problems of `STATE.md` (the
  Duration must be a number once step 1 is ticked), figures without their
  script or data (or their plan), TikZ drawn inline, citations without a
  note, numbers that are in no report (the notes included), backup frames
  that name no main frame, `script.md` against the main frames (one section
  per frame, in order, headed by its title, its text in the frame's note),
  and the timing: a total over the slot, or a Timing section that `timing`
  would now write differently.
- `python3 scripts/slides.py sync`: writes each section of `script.md`,
  escaped for LaTeX, into the `\note{}` of its main frame.
- `python3 scripts/slides.py titles`: prints the main frames' titles and
  writes `talk.titles.md` afresh, pinned to the titles' sha256, when it is
  missing or was for other titles.
- `python3 scripts/slides.py timing`: writes the Timing section of
  `STATE.md`. A content frame takes the slides voice's pace when the Voice
  line is `yes` and its Pace and structure says "N seconds per slide" or "N
  slides per minute", else 60 s; a title frame 15 s, a divider 8 s, a backup
  frame 0 s.
- `python3 scripts/slides.py build`: writes `references.bib` and the draft
  `build/talk.pdf`; the same source gives the same PDF, byte for byte. It
  stops only on a citation without a note; it prints the other problems as
  warnings, with what the LaTeX log says, and warns when the PDF is over 50
  MB.
- `python3 scripts/slides.py round (--profile FILE | --baseline) [--more WORDS]`:
  measures every page of `build/talk.pdf` and adds a critic round to
  `talk.critique.md` (`figcritic.py slides` of the harness).
- `python3 scripts/slides.py final`: writes `talk.pdf` only when check
  passes, every step is ticked, no placeholder is left, `CHECKLIST.md` is all
  ticked, a sealed review of kind `slides` covers `talk.tex` as it is, its
  claims file backs every sentence that cites a note, every figure it
  includes is unscaled and passes the `figures` skill's check,
  `talk.titles.md` is of the titles as they are, judged, with three points
  and the Verdict `pass`, the Timing section is written, the last rehearsal
  fits the slot, the LaTeX log is clean of undefined references, pending
  reruns, bibliography errors and missing fonts or characters, and the last
  round of `talk.critique.md` covers this PDF, with a critic and no open
  finding.

Tell the user where the PDF is. Commit it with the sources.

## Optional Google Slides

Only when the user asks, after `slides.py final` succeeds and the final sources
and PDF are committed, follow the `experiment-report` skill's
`references/google.md` to make native editable text slides through Google MCP
tools. Ask for consent for this transfer before creating a file. Keep frame
order and `script.md` notes; mark missing figures and unrendered equations.
Read back all text and notes and inspect every slide thumbnail. The Google
copy is not sealed and does not inherit the PDF's layout checks. Missing tools
skip only this optional step; no PPTX carrier or automatic edit read-back.

## Credits

Nothing is vendored; these shaped the steps and the numbers (see
`docs/research/2026-12-19-slides.md` of the research-skills repository):
- Noi1r's beamer skill (MIT): the interview on duration and audience before
  any frame, at most 7 bullets a frame, backup frames after `\appendix` that
  do not count toward the time.
- K-Dense's scientific-slides (MIT): the timing sheet with checkpoints and
  timed practice runs, the 18 pt floor.
- minorun365's marp skill (Apache-2.0): a divider counted at 8 s, and the real
  duration logged after each talk to correct the pace.
- pdfpc (GPL-3.0) is suggested for rehearsals as an outside tool only.

The design rules come from `docs/research/2026-12-26-slide-design.md`:
- The Beamer user guide: 20 to 40 words a frame, no smaller type or `shrink`
  to fit, black on white (the default when the profile has no `[colour]`).
- J. K. Garner and M. P. Alley (2013), on assertion-evidence slides: sentence
  titles of at most two lines and about 21 words a frame.
- WCAG 2.2's contrast ratio, and Paul Tol's colour-blind-safe schemes.
- Anthropic's pptx skill (Apache-2.0), rewritten in our words: the visual
  defects the deck critic looks for (overflow first, titles that drift, a
  number split from its unit, rules under titles, leftover placeholders).
