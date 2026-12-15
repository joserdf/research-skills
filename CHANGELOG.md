# Changelog

This file records notable changes to research-skills.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.3.0] - 2026-12-14

Fork of mpds/research-skills, maintained at joserdf/research-skills.

### Added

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

[Unreleased]: https://github.com/joserdf/research-skills/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/joserdf/research-skills/releases/tag/v0.3.0
[0.2.0]: https://github.com/mpds/research-skills/releases/tag/v0.2.0
[0.1.0]: https://github.com/mpds/research-skills/releases/tag/v0.1.0
