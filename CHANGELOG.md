# Changelog

This file records notable changes to research-skills.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.5.0] - 2026-12-26

### Added

- Slide design: `figcritic.py slides` opens a finding for every dark text
  colour under 4.5:1 contrast on the white page (WCAG's ratio, at every size,
  because projectors wash colours out). The talk templates set `\alert` to
  a dark red (6.5:1; Beamer's pure red is 4.0:1). The deck critic gets a
  visual-defect list (overflow first, drifting titles, a number split from
  its unit, rules under titles, leftover placeholders), and the slides skill
  colour rules. The body-text cap drops from 45 to 40 words, the top of the
  Beamer user guide's range ([slide-design](docs/research/2026-12-26-slide-design.md)).
  The Google Slides guide gets a style table (Beamer sizes × 1.59 for the
  720×405 pt page), explicit style requests per box, a fit budget
  calibrated on a synthetic deck (greedy wrap at 0.5 em a character, line
  pitch 1.2, 7.2 pt insets), and the same defect list for its thumbnail
  review.

- Slides colour theme: a figures-slides profile may add `[colour]` (page,
  text, heading, accent, alert, example, banner, bannertext; every key
  optional, a missing one keeps the template's colour). `voice.py check`
  measures each text role on the page and bannertext on banner;
  `voice.py figures --slides` writes `beamercolorthemeprofile.sty`, which
  `talk.tex` loads, with a full-width band behind the title. The deck critic
  measures contrast on the profile's page and flags text colours off the
  profile; `voice.py extract --target slides` proposes the roles from sample
  decks; the Google copy uses them and, with a profile, sets the master's
  background and colour scheme (confirmed on a synthetic deck, 2026-12-26).

- Optional Google copies after the final LaTeX outputs are committed:
  `experiment-report` and `paper` use native Google Docs text/tables, `slides`
  uses native editable Google Slides text/tables and `script.md` speaker notes.
  Their shared guide (`experiment-report/references/google.md`) uses available
  MCP connectors only, asks for consent per transfer, never makes figures
  public, and visibly marks missing figures and literal, unrendered equations.
  It requires content read-back, Slides thumbnail inspection, and a local
  `<stem>.google.md` provenance/loss record. Missing tools skip only this
  optional step. No DOCX/PPTX conversion, OAuth scripts or co-author edit
  read-back; LaTeX/PDF remains authoritative. This is a skill workflow, not
  an automated exporter. One live smoke test with synthetic content
  (2026-12-26) passed the Doc and deck read-back and thumbnail checks;
  retries, shared folders and real reports remain untested.

- Drift check: `voice.py measure DRAFT... --against SAMPLE... [--words N]`
  (`voice/scripts/drift.py`) prints how far a draft drifts from the author's
  samples. It gives two signals: Burrows Delta over the samples' 150 most
  frequent words, and the lzma compression distance (NCD). Each is the median
  over the draft's 1000-word chunks, printed beside the median and 95th
  percentile of the author's own chunks. Those come from leaving one sample
  out, and every chunk has exactly 1000 words, so sizes match. The check is
  advisory: it always exits 0, and below 2500 words of draft or 3 author
  chunks it warns and still prints. Cosine Delta was planned, but with a
  single author its z-scores centre the author on zero, which leaves the
  cosine undefined. The `voice` skill documents the check.
  `experiment-report` (step 5) and `paper` (step 15) run it when the voice
  is used, show it to the user, and offer one `revise` pass when a signal is
  above the range. The samples come from the paths in the profile's Samples
  section; when none can be read, the user is asked once.

- Test audit (`harness/testaudit.py`, `execute/references/test-audit.md`).
  `collect` records the declared test files and runner configuration by
  hash, test functions with identical bodies, and one run of the project's
  test command: argv without a shell, total time, exit status and an output
  tail, with optional JUnit per-test times and a time budget. `complete` adds
  a fresh agent's review of four criteria: duplicate case, wording pin, same
  path with another input, and slow setup. Findings may stay open, and cuts
  need the user's words. The phase `reporting` needs a current audit of the
  project's tests in `reviews/test-audits/`. A change to the declared files
  makes the audit stale, and a project without tests records why with
  `--none`. A `tests` validator is sealed only with a reviewed
  `TEST_AUDIT.json` inside the bundle, so its audit stays in the vault.

- Harness `bibtex.py fetch <DOI | arXiv id> [--note <name>] [--replace]`:
  a note's BibTeX entry from doi.org (`Accept: application/x-bibtex`; an
  arXiv id is asked as `10.48550/arXiv.<id>`). The server's answer is kept as
  it came in `literature/bibtex/<doi>.bib` (the DOI in lower case, unsafe
  characters as `%XX`, a first line `% fetched YYYY-MM-DD`), committed with
  the project and fetched again after 90 days; when doi.org cannot be reached,
  the old answer is used with a warning. The entry is keyed by the note, has
  one field per line, and leaves out abstract, keywords, copyright and url; an
  entry without the doi asked is refused. `--note` writes it at the end of the
  Reference section when the note has no block, and prints both entries
  (exit 1) when the note holds another, which only `--replace` overwrites.
  The `ingest`, `later` and `investigate` skills, the NOTE template and the
  PLAN Citations hint point to it; `doi:`/`arxiv:` keys of the reading queue
  and of an investigation's Papers go to it as they are.
- **Upgrade:** re-run setup to copy the harness with `bibtex.py`.
- `setup_project.py --audit [--project <folder>]` checks what agents read in a
  project and writes nothing; it exits 1 on findings, and setup runs it at
  its end, where findings never fail it. One line per check, `ok`, `finding`
  or `not checked: <why>`: `AGENTS.md`/`CLAUDE.md` of 200 lines or more, a
  research-skills block left in `AGENTS.md`, missing imports in `CLAUDE.md`
  and `opencode.json`, `AGENTS.local.md` missing, out of date or not ignored,
  the user's rules out of date or an installed agent not wired (and a Codex
  `AGENTS.override.md`), the project's harness against the installed skills
  (only from them), backticked paths that do not exist, an instruction file
  committed once more than 30 days ago, the vault and hidden-paper deny rules,
  and settings that skip permission prompts. The `research-setup` skill then
  has a fresh agent (`references/instructions-review.md`) report conflicting
  rules, skill leakage and lint leakage; it changes nothing, and the user
  decides each finding.
- `voice.py extract --against` and the figure critic's rounds say what they
  could not check: `voice: not checked: <kind>: <why>` lines for what the
  profile leaves undefined (fonts without `[font] names`, sizes without
  `size_pt`, colours without a palette or roles, widths without venues, a
  poster's page and type keys), which are no longer flagged as off; and a
  `**Not checked:**` line in `figcritic.py` rounds (no text or lines found, a
  raster, a kind not held to the palette, a poster's or deck's colours). Each
  value off the profile names the nearest one it has: a font, a colour
  (`#FF0101 (nearest #FF0000)`, by RGB distance) or a venue width.
- Validator kind `lean`: Lean theorems an experiment must prove, judged by
  `lake comparator` (Lean core since 4.35.0): each named theorem of the
  solution module states exactly what the challenge module states, the
  kernel accepts its proof, and it uses only the permitted axioms (propext,
  Classical.choice, Quot.sound, plus any the user approves; never sorryAx or
  native evaluation). Harness `lean.py bundle` writes the validator from the
  experiment's Lean project: comparator trusts the challenge, the Lake
  configuration, the manifest and the toolchain, so the validator seals its
  own copies of them, and its `run.py` (from `lean-template/`) puts them over
  a clean copy of the project before it runs `lake comparator --json`.
  `lean.py check` tells whether a machine can run it (lake on the PATH, a
  release toolchain of 4.35.0 or later, bubblewrap on Linux or sandbox-exec
  on macOS); `vault.py run` refuses a lean validator on a machine that
  cannot, and records nothing.
- Evaluation type `formal`: a Lean theorem judged by a lean validator; claims
  stop at "holds for the Lean model under its stated hypotheses", and the
  report's Limits names the gap between that model and the code that ran.
  `check_experiment.py` reports a formal measurement in a plan that declares
  no lean validator.
- Fidelity gate for lean validators: by blind back-translation, a fresh agent
  that never saw the plan writes what the challenge states, and the user
  compares it with the plan's claim. `vault.py add` refuses a lean validator
  whose `VALIDATOR.md` lacks `## Statement in words`, the user's
  `**Signed off:**` line, or a reason for each axiom beyond the standard
  three. New review role: formalisation fidelity, recommended for a plan with
  a lean validator. The execute skill treats an unprovable statement as a
  blocker, never a change to the challenge.
- Lean setup pointer: the `research-setup` skill lists what lean validators
  need (elan, Lean 4.35.0 or later, bubblewrap) and points to lean-lsp-mcp
  and lean4-skills as optional MIT installs, copied into nothing. The execute
  pre-flight runs `lean.py check` when the plan has a lean validator.
- `setup_project.py --audit` prints a `lean` line where a plan declares a lean
  validator: whether this machine can run it, from each Lean project in the
  experiment (`lean.py check`). It reads only `PLAN.md`, never the vault, and
  skips finished and abandoned experiments.
- Uncited-sentence notices (a pilot, in the style of FActScore): `claimcheck.py
  check` lists `<file> line N: uncited: "..."` for each sentence that cites
  nothing and still states a fact, by a number (the claims rule) or a cue of
  a finding from elsewhere in English or Portuguese ("shown", "studies",
  "well known"; "mostraram", "estudos"). A sentence that points at the
  text's own work is left out: a `\ref`, a run id, a figure or table by
  number, or "we", "our", "this experiment" ("nós", "obtivemos", "neste
  experimento"). Tables, figures, displayed equations and code are not read,
  and texts that cite nothing are read too. The notices never refuse;
  `experiment_report.py final` and `paper.py final` print them (with the
  partial and uncertain notices), as the search and investigation checks
  already did. Seeded benchmark: four new claims cases (60 in all).
- **Upgrade:** re-run setup to copy the harness with the new `claimcheck.py`.

### Fixed

- The talk and poster templates tell latexmk to rebuild once
  `figures/beamercolorthemeprofile.sty` appears; before, a build after
  `voice.py figures` could report "All targets up-to-date" and keep the
  old colours.

### Changed

- Tests: `tests/run.py` runs the modules in parallel processes (the suite
  went from about 7 minutes to about 75 seconds on 12 cores) and takes module
  names to run only some. The RNG false-match test scores 5,000 controls (64
  of them through trend, shuffle and pairing); `RESEARCH_SLOW=1` restores the
  100,000 (512) calibration. The check_experiment tests share the user's RNG
  index cache instead of rebuilding it, and the evals workspace test builds
  only the two cases it inspects. `tests/test_conventions.py` replaces 39
  per-module Python 3.6 syntax tests with one parse of every script and test,
  and checks that every skill description says "Use when"; tests that only
  repeated a linter check (name, description, relative paths) are gone.
- The research-skills rules (`harness/setup/agents-block.md`) shrink from 449
  to under 200 lines, the bloat line of the instruction-file study
  (`docs/research/2026-12-19-auditing.md`); a test holds them there. They keep
  what binds every session (questions, the experiment layout, parallel work,
  runs, literature, text from outside, lessons and scope, gates, evaluation
  types, stalls, validators, papers, roadmap) and point to the skill for
  procedure. New `execute/references/runs.md` holds earlier runs' outputs,
  `remote.py`, the watchdog, wave queues and the stop gate; the `retro` skill
  gains a Close step (status, `finish_experiment.py`, routed lists, roadmap,
  reopening).
- The rules leave the project's `AGENTS.md`, which now holds only the
  project's own rules. Setup writes them once for the user, in
  `~/.config/research-skills/AGENTS.md` (`$XDG_CONFIG_HOME` when set), guarded
  to apply only where `.agents/research.json` exists, and wires each installed
  agent to them: an `@~/...` import in `~/.claude/CLAUDE.md`, an entry in the
  instructions of OpenCode's global `opencode.json` (a `.jsonc` is not edited;
  the line to add is printed), and a marked block in `~/.codex/AGENTS.md`
  (Codex has no imports; an `AGENTS.override.md` there is warned about). In
  the project it writes `AGENTS.local.md`, ignored by git (the project follows
  research-skills, its language, roadmap and vault, and where the rules are),
  makes `CLAUDE.md` import `@AGENTS.md` and `@AGENTS.local.md`, and lists
  `AGENTS.local.md` in `opencode.json`. `new_experiment.py` and
  `sync_worktree.py` copy `AGENTS.local.md` into the worktree. `--no-global`
  writes nothing in the home folder.
- **Upgrade:** re-run setup in each project. It moves the old marked block out
  of `AGENTS.md` and says so; commit `AGENTS.md`, `CLAUDE.md`, `opencode.json`
  and `.gitignore`. The user's rules are those of the last project set up, so
  bring every project to the same version.

## [0.4.0] - 2026-12-23

### Added

- `skill-evals`: every case also runs a baseline arm, the same workspace with
  the case's skills not installed (the harness stays), saved as
  `<case>/<agent>-no-skill/`; a skill check on a skill the arm does not
  install is `n/a`, and `baseline: false` skips the arm. New checks
  `skills_loaded` (the exact set of loaded skills) and `skill_not_loaded`.
  Trigger files `evals/triggers/<skill>.yaml` (`should_trigger` and
  `should_not_trigger`, 6 + 6 per skill for review/revise, investigate/
  literature, later/ingest/literature and experiment/brainstorm) run through
  `evals.py trigger` with a deterministic 60/40 train/test split,
  `--split` and `--skill`, and 10 `evals/cases/trigger-*.yaml` pair cases
  check that a prompt loads its skill and only it. `check` takes several
  folders. `meta.json` records `usage` (input/output tokens and cost) from the
  agent's transcript when it reports it; `report` gains Tokens and Cost
  columns and `drift` a Cost column.
- **Upgrade:** reinstall the `skill-evals` skill (or keep its `scripts/`
  folder with the new `evals.py` and `claude_sdk.py`). Runs made with the old
  script have no `-no-skill` arm; rerun them to get baselines, and expect a
  set of cases to cost about twice as much as before.

- Direction checkpoint before validators and reporting, including reproductions:
  a fresh review compares the original criterion and visible baseline, classifies
  gaps and recommends proceed/change-approach/stop; the user decides explicitly.
  `direction.py start|seal|decide|resume|check|grandfather` keeps snapshotted
  evidence in direction reviews and public bookkeeping in DIRECTION.json.
  All run records/results and named visible sources are hashed before review;
  changed/new evidence needs a new checkpoint. Decided reviews stay frozen.
  Validator run/checklist/record, final report PDFs and reporting/closure enforce
  freshness; reopening records an output-free public event and invalidates the
  decision.
  One approach change by default, then recorded `--more` words; resuming needs
  a dated amendment, ADR and new sealed plan review. The review cap is separate.
  The assessment pattern is inspired by ARIS #532 (`b5929ac`, MIT), implemented
  independently without vendored code or prose.
- **Upgrade:** re-run setup. Active experiments need the checkpoint; already
  finished/closed, unmarked experiments can be explicitly grandfathered with
  the user's words and an evidence snapshot. New experiments carry a required
  marker. No automatic exemptions; reopening/changed evidence ends a legacy
  exemption. Abandoned experiments remain exempt. Remote outputs must be
  restored locally before the checkpoint; hidden papers/validator output are
  never checkpoint evidence. See `skills/review/references/direction.md`.

- Declined-findings ledger: fresh reviewers and critics get what the user
  already declined, with the reasons, derived from the decision files:
  `reviews.py ledger <folder>` (findings rejected or deferred in that
  `reviews/` folder, any kind, plus patch log entries dropped),
  `figcritic.py ledger <critique>` (kept findings of every round, figures and
  posters) and the new harness `revisions.py` (`start`, `record`, `check`),
  which keeps each revise run in `<file>.revise.md` beside the text. A
  declined finding comes back only with new evidence and a mark (`Recurs:`,
  `(recurs round <r> <id>: ...)`, `recurs: run <r> #<n>: ...`) that the
  checks validate.
- Caps: a fourth review of a kind in one `reviews/` folder, a fourth critic
  round, and a fourth revise run of a text each need `--more "<the user's
  words>"`, recorded as a `**More:**` line.
- **Upgrade:** `figcritic.py round|poster --more` and `poster.py round --more`
  take words instead of a bare flag. The review skill's reviewers now get the
  ledger (the blindness rule otherwise stands).

- Lesson evidence: every lesson records Evidence (`<path>[#anchor] "<quote>"`
  or `unconfirmed: <why>`) and repeatable `Confirmed` lines; the count is
  distinct experiments, and `retro.py lessons` lists the most confirmed first.
  A retirement needs a `Retirement` reference and the user's `Approval`; one
  that does not verify (file holding the quote) is UNVERIFIED and not applied.
  `retro.py consolidate` prints a deterministic draft (evidence inventory,
  gaps, word-overlap duplicate hints) for the retro skill to review with the
  user; nothing is applied automatically. At closure, the references the
  closing experiment wrote must verify.
- **Upgrade:** existing `LESSONS.md` files need an evidence audit: until every
  lesson has Evidence and every retired one a Retirement, `retro.py check`,
  `lessons`, `consolidate` and closure fail. Never invent evidence; old
  retirements may read `legacy: <why>` under a dated `**Evidence audit:**`
  header line. See `skills/retro/references/evidence.md`.

- Shared parked-ideas and candidate-lessons lists, with source experiment or
  `project`, origin and evidence; strict parsing, open/all listings and scoped
  closure checks in `retro.py`. Planning/execution ask “park or amend?” for each
  side idea; only user-approved candidates become lessons. Retros route or drop
  entries without deleting their provenance. No automatic promotions or tracker writes.
- **Upgrade:** both `.agents/parked-ideas.md` and `.agents/candidate-lessons.md`
  are required before closing finished or abandoned experiments, including old
  projects. Re-run setup or use `retro.py init`, then commit the new shared
  files in main. Valid open items only block their source experiment; malformed
  structure fails closed. Empty titled lists pass; no new STATE headings.

- Offline seeded-error benchmark under `tests/seeded_errors/`: 56 isolated
  real-CLI cases for experiment, claim, paper, LaTeX-log, citation and vault
  permission checks. Clean fixtures and warning controls must pass; each
  independently planted error must fail with its intended diagnostic and no
  unrelated failures. Included in unittest discovery, with tests of the oracle;
  no model calls, network or TeX compilation.
- `skill-evals`: a stdlib-only `scripts/skill_lint.py` checks a skills folder
  for frontmatter, names and broken local file references; hard failures exit
  1, while long skills, weak triggers, unknown keys and orphan resources warn.
  Vendored trees are skipped. The test suite lints this repository's skills.
- `vault.py guard` and `run` refuse missing vault or hidden-paper deny rules
  in project and worktree settings, including later effective opencode allows
  over protected paths. `check_experiment.py` lists the same problems.
  Claude `defaultMode: bypassPermissions` in shared or local settings or in
  the user's `~/.claude/settings.json`, and opencode `"permission": "allow"`
  in `opencode.json`, warn only; whether denies hold in those modes has not
  been verified. The check is
  local configuration validation, not a sandbox or a runtime permission proof.
- Citations from plan to paper. `PLAN.md` gains a `## Citations` section: one
  line per baseline, dataset, metric and software, with a literature note key
  (BibTeX required) or `none: <why> (approved by the user <date>)`.
  `check_experiment.py` checks the form at every phase and refuses execution,
  verification, reporting and closure while an entry does not resolve.
  `citations.py attest` writes `CITATIONS.attest.json` (keys and hashes, no
  text); `reproduction.py hide` requires it, and while the paper is hidden the
  plan is checked against the attestation alone.
  `finish_experiment.py reopen <name> --words` reopens a closed experiment in a
  new worktree at `verifying`, with a `reopen` direction event, so it needs a
  fresh checkpoint before it is reported again. Papers get `CITATIONS.md`:
  approved exclusions, and the Introduction and Discussion search plans
  (queries, then a search folder or approved existing notes). `paper.py start`
  refuses experiments with unresolved Citations; `check` and `final` refuse
  plan citations neither cited nor excluded and incomplete search plans of
  ticked steps; `build` warns. A reviewer's request for a new experiment
  becomes a limitation or future work. The design follows PaperOrchestra
  (arXiv:2604.05018, CC BY 4.0); no code or text is vendored.
- **Upgrade:** re-run setup. Active experiments need a Citations section,
  added as a dated amendment. Closed experiments are reopened only when a
  paper reports them.
- Reading queue. New shared file `literature/later.md` (initialized by setup,
  preserved on re-run) and harness `later.py` (`add|list|triage|route|drop|rank|check`):
  papers (`doi:`, `arxiv:`, `pmid:`, `url:`) and `topic:<slug>` items captured
  with `--by` and a phrase, triaged one at a time (a first-pass Why read / Why
  skip pitch, the user's Priority, Why, Question and Next), routed to an
  existing note, search, investigation or brainstorm, or dropped with the
  user's approval and its date. Entries are never deleted. `add` refuses a key
  already in the queue, in a literature note's BibTeX, in a search's records,
  or decided `ingest`/`skip` in an investigation's Papers to read (a `pmid` is
  matched only against the queue and the records).
- `rank` writes Fit words (word overlap with each open roadmap question, files
  backend) and `rank --agent --fit` a fresh agent's 0-1 estimates as Fit
  agent, labelled uncalibrated; both only order `list`.
- `investigate.py check` requires a paper decided `later` in Papers to read to
  be in the reading queue. `status.py` warns how many entries wait and for how
  long; `retro.py later` lists the entries an experiment captured. Nothing
  refuses other work because of the queue. New `later` skill, which captures,
  triages, routes and ranks the entries.
- **Upgrade:** re-run setup to create `literature/later.md`; existing
  projects need it too. The triage flow follows Readwise Reader (no licence to
  copy from: the pattern only), Keshav's "How to Read a Paper" (first pass),
  and Paper Radar (MIT) for per-interest fit.
- `slides` skill: a talk of closed experiments in `slides/<slug>/` (a new
  shared folder), a 16:9 Beamer deck for pdflatex from an English or a
  Portuguese template, reproducible byte for byte. `slides.py`
  `start|check|sync|titles|timing|build|round|final`: `script.md` is the
  source of each main frame's `\note{}` (`sync`; `check` lists drift); the
  number check covers the notes; backup frames after `\appendix` must name a
  main frame; `titles` writes `talk.titles.md`, pinned to the titles' sha256,
  for a fresh critic who sees only the titles and writes the three take-home
  points; `timing` writes the Timing section of `STATE.md` (content frames at
  the slides voice's pace, else 60 s; title 15 s, divider 8 s, backup 0 s;
  checkpoints at each quarter of the slot), and `check` refuses a total over
  the Duration; `final` needs a timed rehearsal within the slot in the user's
  words and reports the pace it measured, for the user to write into the
  voice. Harness `figcritic.py slides` measures every page against the
  slides floors (title 24, body 18, smallest 12 pt; 300 ppi; margins; words
  and bullets per frame, References and Backup frames exempt), which a
  figures-slides profile can only raise: its optional `[type]` section
  (`title_pt`, `body_pt`, `caption_pt`) and its first venue's `font_min_pt`
  raise the type floors, `[raster] min_dpi` the resolution. `measure_figure.py --pages` measures
  every page and counts the words of each line. The design follows Noi1r's
  beamer skill (MIT), K-Dense's scientific-slides (MIT) and minorun365's marp
  skill (Apache 2.0); nothing is vendored.
- **Upgrade:** install the `slides` skill beside `paper` and `voice`, and
  re-run setup: it recopies the harness, whose `worktrees.py` now lists
  `slides/` among the folders every session shares. A slides voice should
  write its pace as "N seconds per slide" or "N slides per minute".

### Changed

- The `report` skill is now `experiment-report` (`/experiment-report`,
  `$experiment-report`), and its script `scripts/report.py` is
  `scripts/experiment_report.py`. opencode ships a `report` skill of its own,
  its bug reporter, which ours hid (checked with opencode 2.2.5). What the
  skill writes keeps its names: an experiment's `report/report.tex`,
  `report.claims.md` and `report.pdf`, the review kind `report` and the
  direction route `report`, so existing projects stay valid. `setup_project.py`
  warns, deleting nothing, when a folder named `report` still holds the old
  skill in the project's `.agents/skills/` or in `~/.claude/skills/`. The
  README gains a "With opencode" section.
- **Upgrade:** delete the old `report` folder: the README's update `rm` line
  removes `.agents/skills/report`; for an install for your user, delete
  `~/.claude/skills/report` by hand. Call the skill by its new name, and
  re-run setup.

## [0.3.1] - 2026-12-19

### Fixed

- `skill-evals`: a codex turn that ends with `turn.failed` (a usage limit, for
  example) is now a run `error` with the agent's message in `stderr.txt`,
  not a run graded as if the skill had failed. Error events keep their text
  in `events.jsonl`, and every run that did not end `ok` gets a failing `run`
  check first in its grades. Codex's plain `error` events, printed while it
  retries a dropped stream, do not end the run.

## [0.3.0] - 2026-12-19

Fork of mpds/research-skills, maintained at joserdf/research-skills.

Projects set up with 0.2.0, or with the first `v0.3.0` tag (which held only
the execution, revision and voice items below): re-run `research-setup`
after updating. It adds the Stop hook, the deny rules and the gitignore line
`experiments/*/queues/state/`, and several checks now refuse what 0.2.0
allowed: a plan without a Validators section, a Measurements item without
its `(evaluation: <type>)`, the phase executing without a complete plan
review, the phases reporting and closed without a `### W<n>` wave in
`STATE.md`, and the phase closed without `RETRO.md`. `report.py build` now
writes only the draft, `report/build/report.pdf`; `report.py final` writes
`report/report.pdf` once the report review is sealed, the claim check has
no open entry, every figure has a passing critique and the LaTeX log is
clean.

### Added

Planning and running:

- `experiment` settles runs, seeds, spread, power and units in the
  interview; the answers go into Method and Measurements of `PLAN.md`.
- External validators: `PLAN.md` has a required Validators section, one line
  per validator (script, held-out, tests or checklist) with the sha256 of its
  bundle, or `None: <why>`. `vault.py` keeps the bundles in a git repository
  outside the project, denied to the agents' file tools in
  `.claude/settings.json` and `opencode.json`. A fresh subagent writes each
  validator while the plan is made; `execute` refuses the planning session;
  a third session runs them and sees only pass or fail; the full output is
  revealed in `VALIDATION.md` at the phase reporting.
- Gates: a run is done only when its `run.json` says completed, and a wave is
  accepted only with the user's own words recorded (`by user: <their
  words>`) or a complete review of kind `wave-w<n>`
  (`waves.py` checks the Waves form of `STATE.md`). Each `PLAN.md`
  measurement declares its evaluation type (ground-truth, proxy,
  self-supervised, simulation, human), which caps what reports, papers and
  reviewers may claim from it. The agents block separates fact gates from
  judgment gates. Adapted from ARIS (MIT).
- A Claude Code Stop hook (`stop_gate.py`, in the committed
  `.claude/settings.json`) reminds the agent once of an active experiment's
  open waves when it ends a turn; `RESEARCH_STOP_GATE=off` turns it off.
  Blockers count their attempts: after two the approach changes, after four
  the user is asked. Ideas from hyperresearch (MIT) and ARIS (MIT).
- `watchdog.py`, a daemon per machine, marks each running run DEAD, STALE,
  IDLE or OK and writes alerts; it never kills or marks a run.
  `record_run.py` records `pid` and `environment.gpus` in `run.json` for it.
  Adapted from ARIS's watchdog (MIT).
- `wave_queue.py` runs a large wave as a queue (`queues/<wave>.json`: jobs or
  a grid, a parallel cap, GPU slots, out-of-memory retries), or as one Slurm
  job array. Design after ARIS's experiment queue (MIT).
- Parallel work in worktrees: shared files (literature, directions, lessons,
  roadmap, papers, posters) are committed in the project folder
  (`shared.py`), `status.py` shows one block per worktree, `claim.py` warns
  when two sessions take the same experiment, `sync_worktree.py` merges main
  into the experiment's branch. `finish_experiment.py` makes that merge
  first and stops on a conflict, leaving the merge in the worktree.
- `questionnaire` writes questions for someone outside the session that a
  decision waits on; the decision stays pending in `STATE.md` until the
  answers are copied in and settled as an ADR.
- `retro`: `RETRO.md` is required to close an experiment; lessons
  (`LESSONS.md`) and skill proposals (`.agents/proposals.md`) are numbered
  shared entries, read first by `experiment` and `brainstorm`.
- `reproduce` plans a paper's reproduction as an experiment: `AMBIGUITY.md`
  lists every choice the paper specifies, leaves partly open or leaves out,
  with one ADR per group; the paper's numbers become script validators with
  agreed tolerances; `reproduction.py hide` denies the paper, its text and
  its note to the agents while the reproduction runs. Pattern from
  paper2code (MIT).

Questions and literature:

- `brainstorm` turns an idea into research questions and competing
  hypotheses, ranked by an Elo tournament of debates judged by a fresh blind
  agent (`tournament.py`).
- `roadmap` keeps one item per research question in a backend chosen at
  setup (files, GitHub or Plane; `setup_project.py --roadmap`); every write
  is shown and approved, and no labels are added.
- `literature` runs searches with recorded queries, criteria fixed before
  screening, at least two databases, a PRISMA flow counted from the records,
  an evidence matrix and a review that cites only literature notes
  (`searches.py`).
- `investigate` answers one question from the web and papers: the user
  approves a plan of researchers, each saves the passages it relies on
  (`investigate.py source`, fenced, ids `s001`, ...), and one writer reports
  only what those passages say. The pattern follows open_deep_research
  (MIT).
- Citations by note name: each literature note ends with one BibTeX entry
  keyed by its name; `citations.py` builds the `.bib` from the cited keys
  and refuses a key with no note or entry.
- Claim check: every sentence that cites a note gets a verdict (supported,
  partial, unsupported, wrong source) in `<text>.claims.md`
  (`claimcheck.py`); `report.py final`, `paper.py final` and
  `searches.py check` refuse while an entry is open. `fence.py` wraps text
  from outside the project as data and neutralises forged closing tags.
  Notes may mark a doubtful reading `[uncertain: <why>]`. Adapted from
  hyperresearch (MIT).

Review and writing:

- `review` runs a panel of blind reviewers, one fresh agent per role, given
  only the role, objective, paths and reply format: a plan review before
  executing and a sealed report review before the final PDF
  (`reviews.py`). `report.py build` writes a draft; `report.py final` writes
  `report/report.pdf` only with a sealed review of `report.tex` as it is.
- `paper` writes a paper from closed experiments in `papers/<slug>/` in 16
  ordered steps; `paper.py check` refuses numbers of the Abstract and Results
  that no report holds, figures without their script or data, and citations
  without a note. `--overleaf` adds the paper as a submodule and pushes
  nothing.
- `poster` makes a poster of closed experiments in `posters/<slug>/`
  (shared) in eight ordered steps, on the gemini beamerposter theme
  (vendored), with critic rounds on the whole poster (`figcritic.py
  poster`: page, type floors, margins, gutters, overlaps, image resolution,
  fonts), a checklist and a sealed review of kind poster before the final
  PDF. The user's logos (`\logoleft`, `\logoright`) are not checked as
  figures.
- Edit-only revision: a revision and a review's accepted fixes only patch the
  text, each a sentence or two; a larger rewrite goes to the user.
  `patchlog.py` writes the log before the first fix and checks it;
  `reviews.py seal` refuses while it fails. Pattern from hyperresearch's
  patcher (MIT).
- `latex` skill and a LaTeX log gate: `latexlog.py` lists undefined
  references and citations, pending reruns, bibliography errors, missing
  fonts and characters (stop), and overfull boxes and font substitutions
  (warn); the final builds of reports and papers refuse any stop item. The
  render-and-look rule for slides and posters is credited to Noi1r's beamer
  skill (MIT).
- `voice` builds more profiles: slides (`slides-<lang>.md`), poster
  (`poster-<lang>.md`) and figure style (`figures.md`, `figures-slides.md`,
  `figures-poster.md`), from which `voice.py figures` writes
  `profile.mplstyle`, `figstyle.sty`, `structure.json` and, with `--poster`,
  a Beamer colour theme. `voice.py extract` drafts a figure profile from
  PDF, PowerPoint and Beamer samples, each value with its evidence, and
  `--against` lists a redrawn sample's drift from the profile (ideas from
  dembrandt); `voice.py measure` counts sentence lengths, punctuation, first
  person and hedges of prose samples.
  `measure_figure.py` measures a figure's size, fonts, line widths, colours
  and raster dpi; `--layout` lists its text lines (size, colour, box) and
  placed images (box, pixels). It reads PDFs with PyMuPDF (AGPL), which uv
  fetches at run time; it is not vendored.

Figures:

- `figures`: every figure that is not a plot has an approved plan
  (`figures/<name>.plan.md`), and every figure, plots included, passes
  critic rounds (`figcritic.py`):
  measurements against the figure profile, then a fresh critic on
  faithfulness, conciseness, readability and aesthetics. `report.py` and
  `paper.py` refuse inline TikZ diagrams and scaled `\includegraphics`, and
  their final builds a figure without a passing critique. The plan-then-critique pattern follows Zhu et
  al., "PaperBanana: Automating Academic Illustration for AI Scientists",
  arXiv:2601.23265 (2026, CC BY 4.0); only the pattern is used.
- Recipes per figure kind (diagram, structure, render, image, screenshot,
  composite, external, hand-made), an RDKit structure script and
  `structure_roundtrip.py`, which reads a drawn structure back and compares
  it with its input.
- New skills: `molrender` (PyMOL and ChimeraX templates with the view as
  numbers), `blender` (Molecular Nodes, deterministic renders), `images`
  (crops and scale bars with provenance, fixed-context screenshots).

Testing the skills:

- `skill-evals` runs behaviour cases against Claude Code (through the Agent
  SDK), opencode and codex, headless, several runs each, with the user's own
  setup kept out; transcripts are graded by assertions and a blind grader,
  and `drift` compares pass rates between versions. The fork's own cases
  for its high-risk rules are in `evals/`. The case format, blind grader
  queue, drift table and selftest follow task-observer by rebelytics
  (its `evals/README.md`, CC BY 4.0); only the design is used.

Vendored, each with its licence and a NOTICE of source commit and changes:

- draw.io's diagram skill (Apache-2.0), Anthropic's webapp-testing and
  theme-factory skills (Apache-2.0) and two K-Dense scientific-visualization
  scripts (MIT), in `skills/figures/vendor/`;
- the gemini beamerposter theme by Anish Athalye (MIT, unchanged) and
  K-Dense's poster checklist and review checks (MIT, adapted and
  re-implemented), in `skills/poster/vendor/`.

Execution, revision and voice:

- `execute` runs an approved plan in dependency waves of parallel runs,
  checks for blockers before each wave, keeps independent work going while
  something is blocked, and verifies the experiment against the plan; a gap
  leads to a correction plan through a new interview.
- `STATE.md` in every experiment: phase, next step, waves, blockers, pending
  decisions and an append-only history. `check_experiment.py` requires it
  and checks that the phase fits the status.
- `revise` reviews a text in English or Portuguese for clarity and for
  patterns of generated prose, through a fresh reviewer and a catalog adapted
  from humanizer and academic-humanizer (MIT); `fidelity.py` checks that
  numbers, units, citation keys, math, code, links and quotations are
  unchanged and warns when hedges change.
- `voice` builds a voice profile per language from writing samples and an
  interview, global in `~/.config/research-skills/voice/` or per project in
  `.agents/voice/`.
- Reports in Portuguese: `report.py start --language pt`, or the project's
  language in `.agents/research.json`, which `setup_project.py --language`
  records.
- `setup_project.py --project <folder>` installs the harness from a copy of
  the skills installed for the user.

### Changed

- `experiment` interviews the user in rounds through the question tool and
  records each settled decision as an ADR that the user approves.
- Every skill asks its questions through the agent's question tool
  (`AskUserQuestion` in Claude Code), with a recommended answer, and never
  assumes one.
- The `report` check returns three lists (writing rules, numbers, clarity and
  generated prose), and its fixes go through `revise`. The report asks each
  time whether to apply the voice profile.
- The AGENTS block and the setup gitignore moved from
  `skills/research-setup/assets/` to `skills/harness/setup/`. Re-run
  `research-setup` after updating.
- `check_experiment.py` refuses the phases executing, verifying and
  reporting without a complete plan review, the phase reporting until every
  wave is accepted, and the phase closed without a `RETRO.md` that names the
  lessons and proposals it added; it checks the validators' hashes,
  `VALIDATION.md` and questionnaires.
- `setup_project.py --roadmap` refuses a backend other than the recorded
  one; the `roadmap` skill moves the questions when it changes.
- `report.py` and `paper.py` build with `max_print_line=10000` and print
  what the LaTeX log lists.
- Reviewers may be offered another model family when the user has one.

### Fixed

- Harness imports no longer write `__pycache__` into the project's committed
  harness, which made `record_run.py` refuse to start.

## [0.2.0] - 2026-12-14

### Added

- Built-in run recording with code, input and output provenance, plus
  automatic integrity and seeded-RNG checks on recorded outputs and figures.

### Changed

- Shared scripts and templates moved from `skills/research-setup/tools/` to
  `skills/harness/`. Re-run `research-setup` after updating a project, and
  update paths in existing job scripts.

## [0.1.0] - 2026-12-14

### Added

- `research-setup` sets up a new or existing project for Claude Code and Codex.
- `experiment` creates a Git branch and worktree for each experiment and
  writes a plan for your approval.
- `report` turns experiment results into a PDF with figures and tables.
- `ingest` reads a paper in full and saves a structured literature note.

[Unreleased]: https://github.com/joserdf/research-skills/compare/v0.5.0...HEAD
[0.5.0]: https://github.com/joserdf/research-skills/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/joserdf/research-skills/compare/v0.3.1...v0.4.0
[0.3.1]: https://github.com/joserdf/research-skills/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/joserdf/research-skills/releases/tag/v0.3.0
[0.2.0]: https://github.com/mpds/research-skills/releases/tag/v0.2.0
[0.1.0]: https://github.com/mpds/research-skills/releases/tag/v0.1.0
