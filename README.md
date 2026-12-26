# research-skills

> This is a fork of [mpds/research-skills](https://github.com/mpds/research-skills)
> (v0.2.0). It adds a grilling interview with decision records to planning,
> asks every question through the agent's question tool, keeps a `STATE.md`
> per experiment, runs plans in parallel waves with `execute`, and adds
> `revise` and `voice` for writing, with reports in English or Portuguese.
> See the [changelog](CHANGELOG.md) for what changed.

`research-skills` is a way of working for computational research that is done
together with a coding agent, such as Claude Code or Codex. It is meant for
researchers who let an agent write code, run experiments and read papers with
them, and who want to stay in the loop while it does: you choose the questions,
you approve the plans, and you judge the results.

The skills include a small harness of templates and Python scripts that
standardises the research workflow and automatically checks for completeness,
consistency and traceability throughout an experiment.

> [!TIP]
> [Wondering if this is a good fit for your work?](https://chatgpt.com/share/6b204b1b-a2a4-83e9-b237-493f0b0dabd3)

<p align="center">
  <img src="docs/workflow.svg" width="780" alt="The workflow. You describe an idea, approve the plan, ask for runs, judge the results, ask for the report and agree that the experiment is over. The agent writes the plan, records every run on your computer, on a workstation or on a Slurm cluster, writes the report as a PDF and merges the experiment. The plan, the run records and the report are kept in the project.">
</p>

## The problem it addresses

With an agent you can try many ideas in an afternoon, but in research projects,
especially open-ended ones, this speed often has a cost. The agent has run
experiments and analyses that you have a hard time following. You find a number
in your notes and can no longer tell which version of the code produced it. Two
experiments have grown into each other, and it is hard to say what each of them
was asking. These troubles come from the lack of an agreed way of organising
the work.

This repository gives the agent that agreed way. Once it is installed in a
project, the agent keeps four habits:

- **It plans an experiment with you before it runs anything.** It asks what you
  want to find out, proposes how to test it, and writes the plan down. Nothing
  runs until you have approved the plan.
- **It keeps a record of every run whose result you will use.** A run is one
  execution of your code. Beside its results the agent leaves a small file that
  says which version of the code ran, with which command, and which data files
  it read. Months later you can still trace a number back to what produced it.
- **It writes a report when you ask for one.** The report is a short PDF for a
  human reader, which says what the experiment asked, what was done and what
  was found.
- **It keeps what ran apart from what was judged.** A wave of runs that
  finished is done, read from the run records; it is accepted only when you or
  a fresh reviewer has looked at its outputs, never by the agent that ran it.
  Each measurement in the plan declares what it is measured against (ground
  truth, a proxy, a simulation...), and no claim in a report or paper goes
  further than that allows.
- **It keeps long executions going while nobody looks.** A wave too large to
  start at once runs as a queue, with a cap on parallel runs, GPU slots and
  retries after running out of memory, or as a Slurm job array. A watchdog on
  each machine writes down runs that died, went quiet or left their GPUs idle.
  In Claude Code, a stop hook reminds the agent of waves still open before it
  ends its turn.
- **It checks an experiment with validators its executor never sees.** While
  planning, a fresh agent writes each check (a script, held-out data, hidden
  tests, a checklist, or Lean theorems judged by `lake comparator`) into a
  vault outside the project, and the plan records
  its sha256. Another session executes the plan, a third runs the validators
  and learns only pass or fail, and the full results are revealed in the
  report.
- **It reads a paper in full before it summarises it.** The summary is a note
  with the same sections for every paper, and the agent goes back to these
  notes when it plans the next experiment.
- **It checks that each cited note says what the text says.** Before a final
  report, a paper or a literature search, a fresh agent gives every sentence
  that cites a note a verdict: supported, partial, unsupported or from the
  wrong source. A number missing from the cited notes is caught by a script.
  Doubts the reader marked as `[uncertain: <why>]` are listed, and text from
  outside the project reaches other agents fenced as data, never as
  instructions.
- **It researches a question on the web without making things up.** An
  investigation keeps the passages each researcher relied on, its report
  cites only those, and the same claim check holds every cited sentence to
  them.

## Optional Google copies

LaTeX and the final PDF stay the source of truth. After the final sources and
PDFs are committed, you can ask `experiment-report` or `paper` for a native
Google Doc, or `slides` for editable text slides with the spoken script in
speaker notes. The agent uses Google MCP connectors when available and asks
for approval for each transfer; nothing goes to Google by default. Without
the tools it skips this step, not the local PDF workflow.

Figures remain visible placeholders for manual insertion, equations remain
labelled literal LaTeX, and citations are static text. The agent reads back
content, inspects Slides thumbnails and records losses and unchecked items
beside the source in `<stem>.google.md`. This copy does not inherit the PDF's
sealed review. No DOCX/PPTX conversion, credential scripts or automatic merging
of co-authors' edits. See the [Google copy guide](skills/experiment-report/references/google.md).
This is an agent workflow; live connector verification is still pending.

## Scope, parked ideas and tentative lessons

When a side idea adds a capability rather than clarifying the current plan,
the agent asks **“park or amend?” every time**. Amendments need your approval;
parking keeps the idea without expanding the plan. The project-shared lists
`.agents/parked-ideas.md` and `.agents/candidate-lessons.md` record the source
experiment (or `project`), origin and evidence. Candidate lessons are only
proposals until you approve promotion into `LESSONS.md`.

At retro, route this experiment's parked ideas to a roadmap question,
brainstorm, next experiment or approved amendment, or drop them with a reason;
promote or drop its candidate lessons. Both lists are required to close,
finished **or abandoned**. Valid open entries from other experiments or from
`project` do not block unrelated closure. Malformed list structure fails closed.
`retro.py parked` and `retro.py candidates` list open entries (`--all` for all);
`retro.py check` checks them. See the [format and routing rules](skills/retro/references/capture.md).

**Upgrade:** re-run `research-setup` with the updated harness, or run
`python3 .agents/skills/harness/retro.py init` in the project. It initializes
missing lists without overwriting existing files or committing anything.
Commit both in the main checkout with `shared.py commit`, even for existing
projects. Setup, new experiment and `retro.py new` initialize missing lists;
there are **no new STATE.md headings**.

## Lesson evidence and consolidation

Each lesson in `LESSONS.md` records its **Evidence**, a reference of the form
`<path>[#anchor] "<quote>"` or `unconfirmed: <why>`, and one **Confirmed** line
per later confirmation. Its count is the number of distinct experiments that
confirmed it; `retro.py lessons` lists the most confirmed first. A retirement
needs a **Retirement** reference and your **Approval**; one whose reference
does not name a file holding the quote is UNVERIFIED and not applied: the
lesson stays active. `retro.py consolidate` prints a deterministic draft (an
evidence inventory, gaps, word-overlap duplicate hints) that the retro skill
reviews with you; it changes nothing. At closure, the references the closing
experiment wrote must verify. See [Lesson evidence](skills/retro/references/evidence.md).

**Upgrade:** existing lessons need an evidence audit. Until every lesson has
Evidence (and every retired one a Retirement), `retro.py check`, `lessons`,
`consolidate` and closing an experiment fail. Never invent evidence: write
`unconfirmed: <why>` where no file supports a lesson, and `legacy: <why>` for
an old retirement only under a dated `**Evidence audit:**` line in the header.

## Declined findings and round caps

What you decline stays declined. Every fresh reviewer or critic gets the
**ledger** of what you already turned down, with your reasons, read from the
files that hold your decisions (no new file to keep):

- `reviews.py ledger <folder>`: findings you rejected or deferred in that
  `reviews/` folder, in reviews of any kind, and patch log entries you dropped;
- `figcritic.py ledger <critique>`: the findings you kept in a figure's
  critique, a poster's `poster.critique.md` or a talk's `talk.critique.md`;
- `revisions.py start <file>`: what you declined in earlier revisions of a
  text, kept in `<file>.revise.md` beside it and committed.

A reviewer raises a declined finding again only with new evidence, and marks
it (`- **Recurs:** <file>#<n>: <what is new>`, or `(recurs round <r> <id>:
...)` for a critic, `recurs: run <r> #<n>: ...` for a revision); the checks
refuse a mark that names nothing declined. Reviews of one kind in a folder,
critic rounds of a figure, a poster or a deck, and revisions of a text stop at three:
a fourth needs `--more "<your words>"`, which is recorded with it.

**Upgrade:** `figcritic.py round|poster --more` and `poster.py round --more`
now take your words instead of a bare flag. A folder that already holds three
reviews of a kind needs `--more` for the next one.

## Direction before validation and reporting

After all waves are accepted, a fresh `direction` review compares the results
with the **original success criterion** and strongest credible visible
baseline. It distinguishes contrary evidence from protocol, implementation
and budget gaps, and names the one comparison most likely to change the
decision. You choose **proceed**, **change approach**, or **stop** (report the
results or abandon). Missing evidence is not a failed result; negative results
can still deserve a report. Stop/report follows the normal validators.

`direction.py start` pins PLAN.md, every run record and result, including linked
outputs, and named visible sources **before** the panel reads them. All must
be locally readable. New or changed evidence requires a new checkpoint;
`seal` cannot silently refresh it. Your decision and words are recorded in
DIRECTION.json, and decided reviews stay frozen. Hidden reproduction papers
and validator output never enter the panel. A validator reopening invalidates
the decision even when the evidence has not changed. Validator entrypoints,
final report PDFs and reporting/closure gates refuse a missing or stale decision.

One approach change is allowed by default, counted when you decide it. A
second needs `--more "<your words>"`; a new experiment is recommended instead.
An approach change returns to planning, then requires a dated amendment,
linked ADR and a new plan review sealed against the amended plan before
resuming execution. The three-review cap is independent of this allowance.
See the [checkpoint workflow and commands](skills/review/references/direction.md).

**Upgrade:** install the updated harness with `research-setup`. Existing
active experiments need this checkpoint, including reproductions. Already
finished/closed experiments can receive an explicit `direction.py grandfather
--words "<your confirmation>"` exemption, pinned to their plan/results; no
automatic migration or fabricated reviews. New experiments carry a required
marker and cannot be grandfathered. Reopening or changed evidence ends the
exemption. Abandoned experiments remain exempt.

## The reading queue

Papers and topics that come up when it is not their turn go to one shared
file, `literature/later.md`, and the session start (`status.py`) warns how
many wait and for how long. An entry is captured with where it came up and
why, never written by hand, and never deleted. The `later` skill triages one
entry at a time: a first pass from the title, abstract and introduction (what
reading it would give, what makes it skippable), then your priority, reason,
the roadmap question it serves and its next step. A triaged entry is routed to
a note, a search, an investigation or a brainstorm once that target exists, or
dropped with your approval. Adding a paper the project already has (a note's
BibTeX, a search's records, or an investigation's `ingest`/`skip` decision) is
refused with where it is. The `investigate` skill can defer a paper to the
queue with the decision `later`. Fit words and a fresh agent's labelled
estimates only order the list; the user sets priority.

**Upgrade:** re-run setup to create `literature/later.md`; existing entries
are preserved.

## Citations from plan to paper

Every plan lists, under **Citations**, each baseline, dataset, metric and
software the experiment uses, with the literature note that cites it, or
`none: <why>` that you approved. `check_experiment.py` refuses execution until
every entry resolves to a note with a BibTeX entry. A reproduction validates
its entries with `citations.py attest` before the paper is hidden; while it is
hidden, only that attestation is checked.

`bibtex.py fetch <DOI | arXiv id> --note <name>` writes a note's BibTeX entry
from doi.org: keyed by the note, trimmed of abstract, keywords, copyright and
url, one field per line. The server's answer is kept in `literature/bibtex/`,
one file per DOI committed with the project, and fetched again after 90 days;
when doi.org cannot be reached, the old answer is used with a warning. A note
that already holds another entry is never rewritten without `--replace`.

A paper must cite every entry of its experiments' plans, or exclude it in
`papers/<slug>/CITATIONS.md` with your approval. The same file holds the search
plans of the Introduction and the Discussion: the queries, then either a
search run with `literature` or `investigate`, or your approval that the notes
already cover it. `paper.py check` and `final` refuse what is missing. A closed
experiment whose plan lacks resolved Citations is reopened with
`finish_experiment.py reopen <name> --words "<your words>"`, amended, given a
fresh direction checkpoint, and finished again. A reviewer's request for a new
experiment becomes a limitation or future work in the paper.

**Upgrade:** re-run setup. Active experiments need a Citations section, added
as a dated amendment. Closed experiments are reopened only when a paper needs
them.

## The skills, and the rules for everyday work

A skill is a set of written instructions that an agent follows for one kind of
task. You call a skill by its name when you want that task done, by typing
`/experiment` in Claude Code or `$experiment` in Codex. The agent may also
start one by itself when your request plainly asks for it.

| Skill | When you use it | What the agent does |
| --- | --- | --- |
| `research-setup` | Once, when you start using `research-skills` in a project | It prepares the project. |
| `experiment` | When you have an idea that you want to test | It looks at what the project has already done, then interviews you in rounds through the question tool, each question with its recommended answer, records each settled decision as an ADR you approve, and writes the plan. It stops when you approve the plan. |
| `reproduce` | When you want to reproduce a paper's results | It plans the reproduction as an experiment: an ambiguity audit of the method with a quote or the alternatives for every choice, a look for the authors' code, the open choices settled as ADRs, the reported numbers sealed in validators, and the paper hidden from the session that implements it. |
| `execute` | When the plan is approved | It runs the whole plan in waves of parallel runs, checks for blockers before each wave, logs blockers in `STATE.md` and keeps independent work going, and verifies the result against the plan. |
| `experiment-report` | When you want an experiment written up | It draws the figures from the recorded results, writes the PDF in the project's language (English or Portuguese), optionally in your voice, and has it checked by a fresh reviewer. |
| `review` | Before a plan is approved, before a report's final PDF, or whenever you want a second opinion | A panel of fresh reviewer agents, one per role you pick (methods, statistician, domain expert, hostile reader, plan readiness, cold reader), reads the text with nothing from you but the ledger of what you already declined; you decide each finding, and the review is kept in `reviews/`. |
| `revise` | When a text needs editing | A fresh reviewer lists clarity problems and signs of generated prose; you choose the fixes; numbers, citations and hedges are checked unchanged. |
| `voice` | Once per language, and once for your figures | It builds your voice profile from samples of your writing and an interview, and in the same way your slides and poster voices and your figure styles for documents, slides and posters. |
| `figures` | For every figure of a report or a paper | It plans each figure that is not a plot with you before drawing it (diagrams, chemical structures, renders, images, composites, hand-made ones), builds it from pinned inputs, measures it against your figure style or the baseline, and has a fresh critic judge it in rounds until no finding is open. |
| `molrender` | When a figure shows a 3D structure drawn by PyMOL or ChimeraX | It builds the render from a script with a fixed view, at the printed size, and records the tool's version for the figure's plan. |
| `blender` | When a figure needs a Blender render of a structure | It renders with Molecular Nodes from a locked script, headless, so that a rebuild gives the same file. |
| `images` | When a figure is a micrograph, a gel, a photograph or a screenshot | It crops, draws scale bars and captures pages at a fixed size, and writes a provenance file that chains every step back to the original. |
| `latex` | When a LaTeX build fails or warns, before a final PDF, and for slides and posters | It reads the build log (undefined references and citations, pending reruns, bibliography errors, missing fonts and characters, overfull boxes) and says how to fix each; final reports and papers are refused while one that changes the PDF's content is open. Slides and posters are rendered and looked at, since their logs miss overflows. |
| `ingest` | When you want the project to know a paper | It reads the whole paper and writes the note. |
| `literature` | When you want to know what the literature says on a question | It runs recorded queries in at least two databases, screens the records against criteria you fix first, has the kept papers read in full by `ingest`, and writes a PRISMA flow counted from the records, an evidence matrix and a review that cites only the notes. |
| `investigate` | When you want a question answered from the web and the papers in hours, such as which tool, dataset or method to use | It plans the research with you, sends parallel researchers that save the passages they rely on, has one writer report only what those passages say, checks every cited sentence against them, and passes the papers you pick to `ingest` or starts a literature search from it. |
| `later` | When a paper or a topic comes up that you want to read later, or you want to triage, rank or clear the reading list | It queues the item in `literature/later.md` with where and why it came up, triages entries one at a time (a first-pass pitch of why read and why skip, then your priority, reason, roadmap question and next step), routes each entry to a note, search, investigation or brainstorm once that exists, drops only with your approval, and ranks open entries against the open roadmap questions. |
| `brainstorm` | When you have an idea to shape before any experiment | It turns the idea into research questions and competing hypotheses (prediction, refutation, prior evidence, cost), ranks each question's hypotheses by an Elo tournament of debates between fresh agents, and puts the ones you choose on the roadmap. |
| `questionnaire` | When a decision of an experiment waits on what someone outside knows | It writes a questionnaire that person can answer without the project, keeps the decision pending in `STATE.md` while you send it, and settles the decision from their answers, word for word, as an ADR. |
| `retro` | Before an experiment is closed, finished or abandoned | It goes through the experiment's history, blockers, amendments, failed runs and reviews with you, writes `RETRO.md`, adds the lessons you approve to `LESSONS.md` (read by later plans and brainstorms) and the changes to the skills you approve to `.agents/proposals.md`. Closing an experiment needs it. |
| `paper` | When closed experiments are ready to be published | It writes the paper in LaTeX with you in a fixed order (figures and tables, Results, Methods, Discussion, Introduction, Conclusion, Abstract, title, statements, supplement), checks every number of the Abstract and Results against the experiments' reports, reviews it before the final PDF, and formats it for the venue last. It can keep the paper on Overleaf as a git submodule. |
| `poster` | When closed experiments go to a conference as a poster | It makes the poster in LaTeX (the gemini theme) with you in a fixed order (venue and story, figures at column width, text block by block, title and authors), checks every number against the experiments' reports, measures the built poster (page, type sizes, margins, grid, overlaps, image resolution, fonts) and has a fresh critic judge it in rounds, then a sealed review and a print and peer checklist before the final PDF. |
| `slides` | When closed experiments go to a conference or a seminar as a talk | It makes a 16:9 Beamer deck with speaker notes with you in a fixed order (audience, slot and story; claim titles that a fresh critic must read back as the talk's three points; figures and frames one by one; a spoken script synced into the notes), checks every number on the frames and in the notes against the experiments' reports, times the frames against the slot with checkpoints, measures every page (type floors, margins, overlaps, words and bullets per frame, image resolution, fonts) with a fresh critic in rounds, and needs a timed rehearsal within the slot, a sealed review and a checklist before the final PDF. |
| `roadmap` | When you want to see, add or settle the project's research questions | It keeps one item per question (hypothesis, prediction, refutation, prior evidence, cost, status) in the backend chosen at setup: files in `roadmap/`, GitHub issues or Plane work items. It shows you every write first, and moving to another backend migrates the questions. |
| `skill-evals` | When you change a skill's text, or want to know whether agents follow your own skills | It runs behaviour cases (a small workspace, a prompt, what must be true afterwards) in Claude Code, opencode or codex, headless and several times each, once with the case's skills and once without them, answers the agent's questions, grades the transcripts with assertions and a blind model that never learns which agent or version ran, records tokens and cost, checks which prompts load a skill and which must not, and compares pass rates between versions. |

The rest of the work needs no skill. To start a run, to send it to a cluster
and follow it there, or to close an experiment, you ask in your own words, for
example "run the pilot on the GPU machine". The agent knows how to do each of
these because the setup writes the rules once for your user, in
`~/.config/research-skills/AGENTS.md`, and wires Claude Code, opencode and
Codex to read them at the start of every session. They apply only in a project
set up by research-skills.

## How one experiment goes

Suppose you wonder whether doubling the training set improves your model on a
benchmark.

1. You tell the agent the idea. It reads what the project already has on the
   subject and interviews you in rounds, each question with the answer it would
   suggest: how to word the question exactly, how the result will be judged,
   which data to use. Each settled decision becomes a short decision record
   that you approve.
2. It writes the plan to a file and tells you where it is. You agree on how
   the result will be checked from outside, and a fresh agent writes those
   validators into the project's vault, out of the executing agent's sight.
   You read the plan, ask for changes if you want any, and approve it.
3. You ask it to execute the plan. It groups the runs into waves that can run
   in parallel, shows you the waves and what could block them, and after your
   approval runs them, recording where it stands in `STATE.md`. If a run belongs on another machine, such as a
   workstation with a GPU or a Slurm cluster, the agent sends the committed
   code there, starts the run, and brings the record and the small result files
   back. Large output files stay on the machine that made them, unless you ask
   for a copy. When every wave is done, it checks the result against the plan.
4. When you want the experiment written up, you ask for the report. When you
   agree that the experiment is over, the agent merges it into the project.

While an experiment is active it has a folder and a git branch of its own, so
two experiments that are in progress do not disturb each other.

## What a project looks like afterwards

What `research-skills` adds lives inside your project, so a colleague who
clones the project gets the same scripts, at the same version, and the same
skills too when they were copied into the project rather than installed for
your user.

    my-project/
      AGENTS.md          your own rules for agents (the setup leaves them alone)
      AGENTS.local.md    ignored by git: says the project follows research-skills, and where the rules are
      CLAUDE.md          imports AGENTS.md and AGENTS.local.md
      README.md          what the project wants to find out
      .agents/skills/    the shared harness, and the skills when they are copied into the project
      .agents/research.json  the project's settings, such as the language of its reports
      .agents/voice/     your voice profiles for this project, if any
      .claude/skills     a link to .agents/skills, which is where Claude Code looks
      experiments/       one folder for each experiment: plan, runs, figures, report
      literature/        one note for each paper that was read, the reading queue (later.md)
      directions/        where each line of research stands, across experiments and papers
      outputs/           the large files of runs, which git does not track

The last four folders appear when they are first used.

## Installing it

### For your user, once

Install the skills where your agent looks for personal skills, for Claude Code
`~/.claude/skills/`:

    git clone --depth 1 --branch v0.4.0 https://github.com/joserdf/research-skills /tmp/research-skills
    mkdir -p ~/.claude/skills
    cp -R /tmp/research-skills/skills/* ~/.claude/skills/

Then, in each project, call `/research-setup`. It copies the `harness` folder
into the project's `.agents/skills/harness/`, so that the scripts a project
relies on are versioned with it, and asks in which language the reports are
written.

### Into one project

Alternatively, open a terminal in the folder of your project. The folder may
be empty, or it may already hold work. These four lines copy the skills into
it:

    git clone --depth 1 --branch v0.4.0 https://github.com/joserdf/research-skills /tmp/research-skills
    mkdir -p .agents/skills .claude
    cp -R /tmp/research-skills/skills/* .agents/skills/
    ln -s ../.agents/skills .claude/skills

Then start your agent in that folder and call the setup skill, with
`/research-setup` in Claude Code or `$research-setup` in Codex. If you prefer,
give the agent the address of this page and ask it to install `research-skills`
in your project, and it will run the four lines itself.

The setup skill does the rest. It turns the folder into a git repository if it
is not one yet, writes its rules for your user (after asking you once) and a
short `AGENTS.local.md` in the project, and asks you what the project wants to
find out, so that it can write a first `README.md`.

In a project that already holds work, the setup is careful with what is there.
Its rules stay out of `AGENTS.md`, which holds only your own rules; a marked
part that an earlier version wrote there is moved out. Where one of your rules contradicts the conventions, the
agent shows you both and asks which one holds. It does not rewrite a README
that exists, and it does not convert experiments or notes that were made
before.

### Updating a project

To update, replace `v0.4.0` in the following commands with the release tag
you want and copy the skills again, to `~/.claude/skills/` for an install for
your user, or to `.agents/skills/` as below for a project copy.

    git -C /tmp/research-skills fetch --depth 1 origin tag v0.4.0
    git -C /tmp/research-skills checkout --detach v0.4.0
    rm -rf .agents/skills/research-setup .agents/skills/experiment .agents/skills/reproduce .agents/skills/execute .agents/skills/report .agents/skills/experiment-report .agents/skills/review .agents/skills/revise .agents/skills/voice .agents/skills/figures .agents/skills/molrender .agents/skills/blender .agents/skills/images .agents/skills/latex .agents/skills/ingest .agents/skills/literature .agents/skills/investigate .agents/skills/later .agents/skills/roadmap .agents/skills/brainstorm .agents/skills/questionnaire .agents/skills/retro .agents/skills/paper .agents/skills/poster .agents/skills/slides .agents/skills/skill-evals .agents/skills/harness
    cp -R /tmp/research-skills/skills/* .agents/skills/

The `rm` line also removes `.agents/skills/report`, the folder the
`experiment-report` skill had before v0.4.0. For an install for your user,
delete `~/.claude/skills/report` by hand before copying.

Then call `research-setup` again in each project. It refreshes the rules for
your user and the project's `AGENTS.local.md`, and tells you what changed in
the rules. The rules for your user are those of the last project you set up:
update every project to the same version. A project that you do not update keeps
working with the version it has. If `/tmp/research-skills` is gone, as it is
after a restart, clone it again with the first line of the installation.

### Checking a project

The setup ends with an audit of what agents read in the project, and you can
run it alone at any time; it changes nothing:

    python3 ~/.claude/skills/harness/setup_project.py --audit --project .

It prints one line per check, `ok`, `finding`, or `not checked` with the
reason, and exits 1 when it finds something: instruction files of 200 lines or
more, an old research-skills block left in `AGENTS.md`, missing imports, an
`AGENTS.local.md` that is missing, stale or not ignored, rules for your user
that are stale or not wired to an installed agent, a harness older than the
installed skills, paths in backticks that do not exist, an `AGENTS.md`
committed once and left alone for more than 30 days, missing vault deny rules,
and settings that skip permission prompts. After it, `research-setup` has a
fresh agent look for conflicting rules, procedure that belongs in a skill and
rules a linter already enforces; it only reports, and you decide each finding.

### With opencode

opencode finds the skills in a project's `.agents/skills/`, in
`~/.config/opencode/skills/` and in `~/.claude/skills/`, so either install
above works for it too. The skill that writes an experiment's report is named
`experiment-report` because opencode ships a `report` skill of its own, its
bug reporter, and a skill of the same name would hide it (checked with
opencode 2.2.5).

## What you need installed

- git and Python 3.6 or later for the core scripts.
- For the automatic output checks, install [uv](https://docs.astral.sh/uv/)
  on the machine running the experiment. It supplies NumPy on demand and builds
  a local reference index on first use.
- For the `experiment-report` skill, a LaTeX installation with `latexmk` (and babel's
  Portuguese support for reports in Portuguese), and
  [uv](https://docs.astral.sh/uv/), which runs the figure scripts and fetches
  the plotting packages that they name.
- For the `figures` skill, only what each kind of figure uses: RDKit
  (fetched by uv) for chemical structures, PyMOL or ChimeraX for renders
  (Blender and Molecular Nodes are fetched by uv), Playwright's Chromium or
  Google Chrome for screenshots, and the draw.io desktop app or Inkscape for
  figures drawn in them. The skills never install them for you.
- For the `latex` skill, the same LaTeX installation; `pdftoppm` (poppler)
  to render slides and posters, and, optionally, `chktex` for style advice.
- For the `poster` skill, the same LaTeX installation with LuaLaTeX and
  beamerposter, the Raleway and Lato fonts (the gemini theme's), and uv,
  which fetches PyMuPDF to measure the poster.
- For the `slides` skill, the same LaTeX installation with pdflatex and
  Beamer, and uv, which fetches PyMuPDF to measure the deck. pdfpc, to
  rehearse with the notes and a timer, is optional; the skills never call it.
- An agent that is allowed to commit in your project, because the skills commit
  their work. For a run on another machine the agent also needs the network,
  since it reaches the machine over SSH. Codex blocks both in its default
  sandbox, and how much to allow is your choice.
- For the `skill-evals` skill, the agents you test with (`claude`, `opencode`,
  `codex`) logged in, and uv, which fetches the Claude Agent SDK for Claude
  runs.

## Running the tests

The scripts have tests, for those who want to change them:

    uv run --with 'numpy>=1.24,<3' python tests/run.py

`tests/run.py` runs each test module in its own process, in parallel, and
takes module names to run only some (`python tests/run.py claimcheck paper`).
Plain `python -m unittest discover -s tests` runs the same tests one after
another. `RESEARCH_SLOW=1` adds the long calibration (100,000 random controls
against the RNG index instead of 5,000, and 512 instead of 64 through the
trend, shuffle and pairing matchers, about 4 minutes), worth a run before a
release. The
full suite needs git and Python 3.9 or later.

It includes an [offline seeded-error benchmark](tests/seeded_errors/README.md):
clean synthetic projects must pass, independently planted errors must fail
with the intended diagnostic, and warning-only controls must still pass.
It covers experiment, claim, paper, LaTeX-log, citation and vault-permission
checks, without model calls, network access or TeX compilation. Run it alone:

    python3 -I -B tests/seeded_errors/benchmark.py

The skills' text has behaviour cases in `evals/cases/` and trigger prompts in
`evals/triggers/`, run with the `skill-evals` skill against the agents
themselves. They cost agent time, so they are not part of the suite. Each case
runs with its skills and again without them (the baseline arm), so a case the
baseline already passes shows the skill adds nothing. A run of every case with
Claude, and the trigger prompts:

    python3 skills/skill-evals/scripts/evals.py run --cases evals/cases --skills skills --agent claude --out ~/skill-evals/$(date +%F)
    python3 skills/skill-evals/scripts/evals.py trigger --triggers evals/triggers --skills skills --agent claude --out ~/skill-evals/$(date +%F)-triggers

## Licence

The project uses the MIT licence in `LICENSE`. The RNG checks include
[material adapted from rngdetect](skills/harness/rng/NOTICE) under the
[Apache 2.0 licence](skills/harness/rng/LICENSE). The catalogs of the `revise`
skill are adapted from humanizer and academic-humanizer, both under the MIT
licence; see [its NOTICE](skills/revise/NOTICE). The `review` skill adapts
ideas from ghost-writer (MIT) and the Elephant-Goldfish Model (Apache 2.0); see
[its NOTICE](skills/review/NOTICE).

Vendored copies, each with its licence and a NOTICE of the source commit and
the changes made:

- draw.io's diagram skill (Apache 2.0):
  [NOTICE](skills/figures/vendor/drawio/NOTICE);
- Anthropic's webapp-testing and theme-factory skills (Apache 2.0):
  [NOTICE](skills/figures/vendor/webapp-testing/NOTICE),
  [NOTICE](skills/figures/vendor/theme-factory/NOTICE);
- K-Dense's scientific-visualization scripts (MIT):
  [NOTICE](skills/figures/vendor/scientific-visualization/NOTICE);
- the gemini beamerposter theme by Anish Athalye (MIT):
  [NOTICE](skills/poster/vendor/gemini/NOTICE);
- K-Dense's poster checklist and review checks (MIT), adapted and
  re-implemented: [NOTICE](skills/poster/vendor/latex-posters/NOTICE).

Other skills follow the design of published work without copying its text or
code: ARIS (MIT) for gates, the watchdog and the queue; hyperresearch (MIT)
for the claim check, untrusted-source fences, the Stop hook and the patch
log; open_deep_research (MIT) for `investigate`; Zhu et al., PaperBanana
(arXiv:2601.23265, CC BY 4.0) for figure plans and critic rounds; paper2code
(MIT) for `reproduce`; dembrandt for `voice.py extract`; Noi1r's beamer skill
(MIT) for rendering slides and posters to look at them; task-observer by
rebelytics (CC BY 4.0) for `skill-evals`; and PaperOrchestra
(arXiv:2604.05018, CC BY 4.0; its code is Apache 2.0 and is not vendored) for
plan-sourced citations and the search plans before the Introduction and
Discussion. The reading queue's triage follows Readwise Reader (no licence to
copy from: the pattern only), Keshav's "How to Read a Paper" (first pass),
and Paper Radar (MIT) for per-interest fit. The `slides` skill follows Noi1r's
beamer skill (MIT) for the interview before any frame, seven bullets a frame
and backup frames that do not count toward the time; K-Dense's
scientific-slides (MIT) for the timing checkpoints and timed practice runs;
and minorun365's marp skill (Apache 2.0) for dividers counted at 8 s and the
measured pace; pdfpc (GPL-3.0) is suggested as an outside tool only.
