# Changelog

This file records notable changes to research-skills.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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

[Unreleased]: https://github.com/mpds/research-skills/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/mpds/research-skills/releases/tag/v0.2.0
[0.1.0]: https://github.com/mpds/research-skills/releases/tag/v0.1.0
