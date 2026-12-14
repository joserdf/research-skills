# Changelog

This file records notable changes to research-skills.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- The run recorder saves the command, code revision, input and output hashes,
  and checks every recorded output for matches to seeded random numbers.
- Run tables and remote fetches show matches. Each run's `run.json` includes
  the evidence, search limits and any gaps in coverage.

### Changed

- Shared scripts and templates moved from `skills/research-setup/tools/` to
  `skills/harness/`. Copy the full skills folder and run `research-setup`
  again to update the project instructions. Update paths in existing job scripts.

## [0.1.0] - 2026-12-14

### Added

- `research-setup` sets up a new or existing project for Claude Code and Codex.
- `experiment` creates a Git branch and worktree for each experiment and
  writes a plan for your approval.
- `report` turns experiment results into a PDF with figures and tables.
- `ingest` reads a paper in full and saves a structured literature note.

[Unreleased]: https://github.com/mpds/research-skills/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/mpds/research-skills/releases/tag/v0.1.0
