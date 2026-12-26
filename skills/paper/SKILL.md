---
name: paper
description: Write a scientific paper in LaTeX from one or more closed experiments of a project that follows the research-skills conventions, step by step with the user - figures and tables first, then Results, Methods, Discussion, Introduction, Conclusion, Abstract, the statements and the supplement - with every number checked against the experiments' reports, a review before the final PDF, and the venue's formatting last. Optionally kept on Overleaf as a git submodule. Use when the user wants to write, continue or format a paper or manuscript.
---

# Paper

A paper reports closed experiments. It lives in `papers/<slug>/` of the
project folder, a shared folder (the research-skills rules): write it in the project folder,
never in a worktree, and commit it with `shared.py`. It holds:
- `paper.tex` and `supplement.tex`, from a generic article template in
  English or Portuguese;
- `CITATIONS.md`: the experiments' plan citations this paper leaves out, with
  the user's approval, and the search plans of the Introduction and the
  Discussion;
- `STATE.md`: the experiments, the language, the venue, the voice and
  figure style answers, the steps in their fixed order, the next step and the
  history;
- `figures/` (a plot as `<name>.py`, `<name>.csv`, `<name>.pdf`; any other
  figure with its plan `<name>.plan.md`; each with its critique
  `<name>.critique.md`), `reviews/` and `venue/`.

Paths that start with `scripts/` or `references/` are inside this skill's
folder; the harness is `.agents/skills/harness/` of the project. Every
question to the user goes through the user-question tool (`AskUserQuestion`
in Claude Code, the question tool of other agents, plain chat only when no
such tool works), with your recommended answer first. Never assume an answer
the user did not give.

## Rules

- **Closed experiments only.** A paper says nothing an experiment did not
  show. Each experiment must be closed and merged, with its report written.
- **Numbers come from the reports.** Every decimal number and every
  percentage in the Abstract and the Results must appear, as written, in
  `report/report.tex` of one of the paper's experiments. `paper.py check`
  lists the others. Round in the report first, not in the paper.
- **Claims stay within their evaluation type.** Each measurement of the
  experiments declares one in its `PLAN.md` (ground-truth, proxy,
  self-supervised, simulation, human, formal), and a claim goes no further than its
  ceiling (the agents block lists them), in the Abstract and the title too.
- **Citations come from the notes.** Cite with `\cite{<note name>}` only papers
  with a literature note that holds a BibTeX entry (the `ingest` skill).
  `paper.py build` writes `references.bib` from them.
- **The plans' citations are cited.** Every entry with a note key in the
  Citations of the experiments' `PLAN.md` is cited in `paper.tex` or
  `supplement.tex`, or excluded under Exclusions in `CITATIONS.md` as
  `- <experiment> <type> <name>: <why> (approved by the user <date>)`, only
  after the user agrees. An experiment whose plan has unresolved Citations is
  reopened (`finish_experiment.py reopen`, see the agents block), amended,
  checked again and finished before the paper goes on.
- **The steps go in order.** Tick a step in `STATE.md` only when the user
  approves it, and only after every step above it. A later session starts
  from Next step.
- **Writing.** Read the `experiment-report` skill's `references/writing.md` before
  writing. It applies to both languages.

## Start

1. Ask which closed experiments the paper reports, its working title and
   slug, its language (the project's by default), and whether it is kept on
   Overleaf. For Overleaf, read `references/overleaf.md` first.
2. From the project folder run
   `python3 scripts/paper.py start <slug> --experiments <a>,<b> [--language en|pt] [--overleaf <git url>]`.
   It refuses an experiment that is not closed, has no report, or has
   Citations in its `PLAN.md` that do not resolve to notes with BibTeX, and it
   writes `CITATIONS.md`.
3. **Voice.** Find the author's voice profile for the paper's language:
   `python3 <voice folder>/scripts/voice.py find <lang>`, with the `voice`
   folder beside this skill's folder. If there is one, ask whether to write in
   it, and set the Voice line to `yes` or `no`. With no profile, set `no`.
   Do the same for the figure profile (`voice.py find figures`) and the
   Figure style line.
4. Read each experiment's `PLAN.md`, `STATE.md`, `report/report.tex`,
   `RETRO.md` and its figures, and the literature notes they cite. Then commit:
   `python3 <harness>/shared.py commit -m "Start the paper <slug>" papers/<slug>`
   (add `.gitmodules` for Overleaf).

## Steps

Work one step at a time. Show each piece to the user, apply their changes, and
tick the step when they approve it. Add a History line, set Next step, and
commit after each step.

1. **Figures and tables, one by one.** Agree with the user on the story the
   figures tell, then make each one. A figure starts from the `experiment-report`
   skill's `assets/figure.py`, copied to `figures/<name>.py`; it reads the
   runs from `../../experiments/<name>/runs/<run>` and writes its CSV and its
   PDF. Any other figure (a diagram, a structure, a render, an image, a
   composite) gets a plan the user approves before it is drawn. Every figure
   then goes through the critic rounds of the `figures` skill (in the
   `figures` folder beside this skill's folder); follow its steps. Draw no
   TikZ inline in `paper.tex`. Tables are `booktabs` tables in `paper.tex`.
   Show each figure or table and its caption before the next.
2. **Results (draft).** One paragraph per figure or table, in their order:
   what it shows, with the numbers from the reports. No interpretation yet.
3. **Equations.** The equations Methods and Results need, numbered, each
   symbol defined where it first appears.
4. **Methods (draft).** Enough to reproduce each experiment: data, code
   versions, parameters, statistics, from the plans and the run records.
5. **Discussion, paragraph by paragraph.** First the search plan, under
   Discussion search plan in `CITATIONS.md`: the clusters of methods the
   results are compared against, one `- Query: <query> (<databases>)` line
   per query, and one outcome. Either run the search with the `literature` or
   `investigate` skill and write `**Outcome:** searched: <its folder>`, or,
   when the user agrees the notes already cover it,
   `**Outcome:** existing notes: <why> (approved by the user <date>)`. Then
   what the results mean, against the literature, and their limits. Propose
   the point of each paragraph, agree on it with the user, then write it. A
   reviewer's request for a new experiment becomes a limitation or future
   work here.
6. **Introduction, paragraph by paragraph.** First its search plan, under
   Introduction search plan, the same way: the context it must cover, the
   queries and one outcome. Then the problem, what is known, the gap, and the
   question this paper answers. Same way as the Discussion.
7. **Conclusion, paragraph by paragraph.** The answer, and nothing the Results
   did not show.
8. **Abstract.** Context, question, methods, the main numbers, and the
   conclusion, within the length the venue allows, when it is known.
9. **Title and keywords.** Offer three titles; the user picks or writes one.
   Replace TITLE, AUTHORS and KEYWORDS in both files.
10. **Highlights and cover letter.** Write them in `venue/` when the venue asks
    for them; otherwise ask whether to skip and say so in History.
11. **Statements.** Data and code availability, funding, conflicts of
    interest, and author contributions, as sections or as the venue asks.
    Ask the user for every fact; never invent one.
12. **Graphical abstract.** When the venue asks for one: plan it with the
    user, then draw it as a figure in `figures/`. Otherwise skip, as in 10.
13. **Supplement.** Fill `supplement.tex` with the figures, tables and
    methods details that the main text points to (Figure S1, Table S1).
14. **Review.** Run the `review` skill with kind `paper` from inside
    `papers/<slug>/`: first section by section, then the whole. It records
    each finding and the user's decision in `reviews/`, and applies the
    accepted ones as patches, with a patch log beside the review: a fix that
    needs a section rewritten comes back to the user instead.
15. **Revision of the whole.** Run the `revise` skill on each section, in the
    voice when the Voice line is `yes`, then one pass over the whole for
    consistent terms, symbols, tense and numbers. When the Voice line is
    `yes`, run the `voice` skill's Drift check on `paper.tex`. Run
    `paper.py check` again.
    Run the claim check of the `review` skill (Claim check) on `paper.tex`
    and `supplement.tex`, each that cites notes. Then seal the review: from inside the paper folder,
    `python3 <harness>/reviews.py seal reviews/<review>.md paper.tex supplement.tex`.
    Any later edit needs a new review.
16. **Venue formatting and its checklist.** Ask for the venue now, not before.
    Put its LaTeX class and author guidelines in `venue/`, set the Venue
    line, and move the text into the venue's class. Write `venue/CHECKLIST.md`
    from the guidelines, one `- [ ]` item per requirement (length, sections,
    figure formats, reference style, statements, files to upload). Tick each
    item only after checking it. A change of text here needs the review of
    step 14 again. A figure redrawn at the venue's widths needs a new critic
    round.

## Commands

- `python3 scripts/paper.py check`: from inside the paper folder. Lists the
  problems of `STATE.md`, figures without their script or data (or their
  plan), TikZ drawn inline, citations without a note, numbers that are in no
  report, experiments whose plan Citations do not resolve, plan citations
  neither cited nor excluded in `CITATIONS.md`, and the search plan of a
  ticked Discussion or Introduction step without queries or with no single
  outcome.
- `python3 scripts/paper.py build`: writes `references.bib` and the drafts
  `build/paper.pdf` and `build/supplement.pdf`. It stops only on a citation
  without a note; it prints the other problems as warnings, with what the
  LaTeX log of each file says (`latexlog.py` of the harness; the `latex`
  skill, beside this one, says how to fix each item).
- `python3 scripts/paper.py final`: writes `paper.pdf` and `supplement.pdf`
  only when check passes (the citation checks included), every step is ticked, no placeholder is left,
  `venue/CHECKLIST.md` is all ticked, a sealed review of kind `paper`
  covers both files as they are, their claims files back every sentence
  that cites a note, every figure they include is unscaled and passes the
  `figures` skill's check, and neither LaTeX log lists an undefined
  reference or citation, a pending rerun, a bibliography error or a missing
  font or character.

Tell the user where the PDFs are. Commit them with the sources. For Overleaf,
ask before every push (`references/overleaf.md`).

## Optional Google Doc

Only when the user asks, after `paper.py final` succeeds and the final sources
and PDFs are committed, follow the `experiment-report` skill's
`references/google.md`. Make a native text copy with the available Google MCP
tools, including the supplement only when approved. Ask for consent for this
transfer before creating a file; mark missing figures and unrendered equations.
The Google copy is not sealed and never replaces LaTeX or its PDF. Missing
tools skip only this optional step; no DOCX conversion or edit read-back.
