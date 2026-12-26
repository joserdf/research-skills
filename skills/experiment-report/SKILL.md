---
name: experiment-report
description: Write the PDF report of one experiment in a research project that follows the research-skills conventions. Use when the user asks for a report of an experiment.
---

# Report of an experiment

A report is a PDF for a human reader. It covers one experiment, is written in
LaTeX from a fixed template, and lives in the experiment's `report/` folder.

Paths that start with `scripts/`, `references/` or `assets/` are inside this
skill's folder. Run every command from inside the experiment folder.

Every question to the user goes through the user-question tool:
`AskUserQuestion` in Claude Code, the question tool of other agents, plain chat
only when no such tool works. Put your recommended answer first. Never assume
an answer the user did not give.

## Steps

1. Read the experiment's `STATE.md`, `PLAN.md`, `README.md`, `NOTES.md` if it
   exists, and the result files of its runs. The phase in `STATE.md` should be
   `reporting`, or `closed` when the report of a finished experiment is being
   redone. Run `python3 ../../.agents/skills/harness/direction.py check`
   before reporting: a fresh proceed or stop/report decision is required,
   including for reproductions. If it is missing/stale or the phase is
   earlier, return to the `execute` and `review` skills; do not bypass the
   direction gate by writing the report anyway. Existing closed legacy
   experiments need an explicit user-approved exemption as described in the
   review skill's `references/direction.md`. Check `extra.checks.rng` in each `run.json` where present, and any figure
   CSV warnings printed by `experiment_report.py build`. Claim the worktree with
   `python3 ../../.agents/skills/harness/claim.py <name> --by "<agent> report <date>"`
   (tell the user if it warns), and bring in what other sessions committed
   with `python3 ../../.agents/skills/harness/sync_worktree.py`, so that
   the notes the report cites are there. Describe any matches and
   relevant gaps, including those in simulations. A match alone cannot
   establish how the data were produced. Then read `references/writing.md`,
   which applies to everything you write here, in either language.
   When `PLAN.md` declares validators, run
   `python3 ../../.agents/skills/harness/vault.py reveal` once the phase is
   `reporting`. It writes `VALIDATION.md` with each validator, its result and
   its output. Report each result in What was found, a failure as plainly as a
   success, and list `VALIDATION.md` under Runs and files.
2. **Voice.** Find the author's voice profile for the report's language with
   the `voice` skill's script, in the `voice` folder beside this skill's
   folder: `python3 <voice folder>/scripts/voice.py find <lang>`. If there is
   one, ask whether to write this report in that voice; ask each
   time, and follow the `voice` skill's "Applying a profile" when the answer
   is yes. If there is none, write plain, neutral prose. In the same way,
   look for the figure profile (`voice.py find figures`) and ask whether this
   report's figures follow it.
3. Make the figures the report needs (see Figures).
4. Run `python3 scripts/experiment_report.py start`. It creates `report/report.tex` in
   the project's language (`"language"` in `.agents/research.json`, English
   when unset; `--language en|pt` overrides it), with the project, the
   experiment and the date filled in. Fill in the title, and yourself and
   your model as the author.
5. Write the sections (see Sections), in the report's language. Leave the lines
   above `\title` as they are. When the report is in the author's voice, run
   the `voice` skill's Drift check on `report/report.tex` once every section
   is written.
6. Run `python3 scripts/experiment_report.py build` and fix what it lists, until it writes
   the draft `report/build/report.pdf`. After LaTeX it prints what the log
   says (`latexlog.py` of the harness); the `latex` skill, beside this one,
   says how to fix each item. Lines marked "final refuses it" must be gone
   before step 10.
7. Have the report checked and revised (see Check).
8. When the report cites notes, run the claim check of the `review` skill
   (Claim check) on `report/report.tex`: every citing sentence gets a verdict
   in `report/report.claims.md`, and no sentence may stay unsupported.
9. Run the `review` skill on the report (kind `report`). It records every
   finding with the user's decision in `reviews/`, applies the accepted ones,
   and seals the review on `report/report.tex` as it then is.
10. Run `python3 scripts/experiment_report.py final`. It writes `report/report.pdf` only
   when a complete, sealed review of kind `report` covers `report/report.tex`
   as it is, the claims file backs every citing sentence, and every figure
   passes the `figures` skill's check (an approved plan with its inputs as
   pinned, and a last critic round of the figure as it is, with no open
   finding), and the LaTeX log lists no undefined reference or citation, no
   pending rerun, no bibliography error and no missing font or character;
   after any later edit, check the claims and review again.
11. Add a line under History in `STATE.md` ("report written, checked, revised
   and reviewed"), set Next step to "the user reads the report; then finish
   the experiment", and commit. Tell the user where the PDF, the check and the
   review are.
   The phase becomes `closed` when the experiment is finished, as the `retro`
   skill's Close step describes.

## Optional Google Doc

Only when the user asks, after step 11 has committed the final sources and
PDF, follow `references/google.md` to make a native text copy through Google
MCP tools. Get approval for this transfer before creating a file. Figures
stay marked for manual insertion; equations stay labelled literal LaTeX.
The Google copy is not the sealed report and never replaces its PDF. Missing
tools skip only this optional step; no DOCX conversion or edit read-back.

## Sections

The section headings are fixed, in the template's language. Subsections are
optional. In Portuguese, the headings are, in the same order: Resumo,
Contexto e pergunta, O que foi executado, Como o resultado foi medido, O que
foi encontrado, Limitações, Mudanças no plano, Execuções e arquivos.

| Section | What it holds |
|---|---|
| Summary (the abstract) | The question, the answer and the main number, for a reader who reads nothing else |
| Background and question | What the reader needs in order to follow the rest, ending in the question |
| What was run | What the code did, to which data, in which runs |
| How the result was measured | The measurements, and the criteria that the plan fixed beforehand |
| What was found | The figures and tables, and how the result stands against the criteria |
| Limits | One short paragraph on the conditions the result holds under |
| Changes to the plan | The amendments and their reasons, or one sentence saying there were none |
| Runs and files | A table of every run, and where the files are |

Every number comes from a result file in a run folder, and the caption of each
figure and table names the run it comes from. Every claim stays within the
evaluation type of its measurement in `PLAN.md` (the agents block lists the
ceilings): a proxy result speaks of the proxy, a simulation result says "in
simulation", a formal result holds for the Lean model, and Limits names the
gap between that model and the code that ran. Include a figure at its own size,
without scaling, so that its text matches the page. Leave the layout to the
template: do not add spacing or page-break commands.

Cite a paper only when it has a literature note, by the note's name:
`\cite{2024-silva-docking}`. `experiment_report.py build` writes `report/references.bib`
from the notes' BibTeX entries and refuses a key with no note or no entry; the
`ingest` skill writes a missing note or adds a missing entry. Never write
`references.bib` by hand. Keep the template's `\IfFileExists{references.bib}`
line before `\appendix`.

Where a diagram or a small worked example explains something better than a
paragraph would, add one, but none for decoration. A diagram is a figure like
any other: a standalone `figures/<name>.tex` with an approved plan, made as
the `figures` skill says; never TikZ inline in `report.tex`.

## Figures

A plot is three files with the same name in the experiment's `figures/`
folder: the script, the PDF it draws, and a CSV file with exactly the plotted
numbers. Start the script from `assets/figure.py`, which sets the style
(stacking `figures/profile.mplstyle` last when the figure profile applies) and
saves both files, and run it with `uv run figures/<name>.py`. Keep the colours
and font sizes that the style sets. A figure script reads result files of the
runs it names and draws them. It computes no new result, so it is not a run.

Every other figure (a diagram, a structure, a render, an image, a screenshot,
a composite, one from an outside tool or one made by hand) has a plan,
`figures/<name>.plan.md`, that the user approves before it is drawn. Every
figure, plots included, then goes through the critic rounds of the `figures`
skill, in the `figures` folder beside this skill's folder; follow its steps.
`experiment_report.py build` refuses a figure with neither its script and CSV nor a plan,
a scaled `\includegraphics`, and TikZ drawn inline.

## Check

When the PDF is built, give the report to a fresh agent that has not seen your
work: a subagent if you can start one, otherwise a new unattended session. Give
it the paths of `report/report.tex`, `references/writing.md`, the `revise`
skill's `SKILL.md` and its catalog for the report's language
(`references/catalog-en.md`, plus `catalog-pt.md` for Portuguese), and the
voice profile when the user chose it. Ask it for three lists and nothing else,
their entries numbered in one sequence across the three:

1. **Writing rules:** each place where the text breaks a rule of
   `references/writing.md`, in the format of list 3 with the rule's name in
   place of the pattern id.
2. **Numbers:** each number that differs from the result file it is said to
   come from, with the file and the value there.
3. **Clarity and generated prose:** the problems that the `revise` skill's
   Review section describes, in its format.

It must not rewrite anything. Save its answer unchanged as `report/review.md`.

Then:

- Correct every number in list 2 from its result file; these are errors, not
  choices. Tell the user which ones you corrected.
- Treat lists 1 and 3 as the `revise` skill does, from its step 5 on: show them
  grouped, ask which to apply (each question that touches a claim, a hedge or
  a citation on its own), apply only those as patches with the patch log
  `report/review.patches.md` (`patchlog.py new report/report.tex <copy>
  report/review.patches.md --findings report/review.md --only <the chosen
  numbers>`), check with its `fidelity.py` against a copy of
  `report/report.tex` taken before the fixes (the number corrections of list
  2 are the only changes it may report) and with `patchlog.py check`, and
  show the diff.
- Build again, and tell the user which points were left as they were, and
  why.
