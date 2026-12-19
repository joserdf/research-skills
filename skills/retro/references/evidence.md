# Lesson evidence and consolidation

Every lesson in `LESSONS.md` says what supports it, how many experiments have
confirmed it since, and, once retired, what showed it no longer holds and who
approved that. `lessons.py` in the harness checks this; `retro.py` runs it.
Never invent evidence: a lesson that no file supports says so.

## References

A reference names a file of the project and quotes it:

    experiments/2026-12-01-poses/NOTES.md#receptor "the receptor file changed between runs"

The path is relative to the project folder (no `..`, no absolute path). The
quote is copied from the file, without double quotes inside it. A reference is
**verified** when the file exists, in the main checkout or, for a path under
`experiments/<name>/`, in that experiment's worktree, and holds the quote
(whitespace aside). The anchor is for readers; it is not checked. Quote the
sentence that carries the point, not a heading. In `LESSONS.md` itself the
evidence lines (Evidence, Confirmed, Retirement, Approval, Evidence audit) are
never quotable, so a reference cannot cite itself. A verified quote shows that
the file says it; it is recorded provenance, not proof that it is true.

## Fields

- **Evidence:** (required) a reference, or `unconfirmed: <why no file supports it yet>`.
  A promoted candidate copies a reference from its own evidence when one
  verifies; otherwise the lesson is `unconfirmed`, with the candidate named.
- **Confirmed:** (zero or more, repeatable)
  `YYYY-MM-DD <experiment or project>: <reference>`, added by the retro of a
  later experiment that confirms the lesson. The lesson's count is the number
  of **distinct experiments** with such lines, its own From excluded. More lines
  from the same experiment add evidence, not count; `project` lines are shown
  apart.
- **Retirement:** and **Approval:** (both required once the Status reads
  `retired: <why>, YYYY-MM-DD`): `YYYY-MM-DD <experiment or project>: <reference>`
  and `YYYY-MM-DD by user: <decision>`. A merge retires the duplicate with a
  reference to the lesson kept, for example `LESSONS.md "<its Lesson line>"`.

A retirement whose reference does not verify is **UNVERIFIED and not applied**:
`retro.py lessons` keeps showing the lesson as active, marked "retirement
UNVERIFIED, not applied". Do not write a retirement until its reference
verifies and the user has approved it.

## Checks

- `retro.py check`, inside an experiment or in the project folder, and so the
  closure check of `check_experiment.py` and `finish_experiment.py`, refuse a
  `LESSONS.md` whose fields are missing or malformed, anywhere in the file.
- At closure, every reference the closing experiment wrote must verify: the
  Evidence of its own lessons, its Confirmed lines and its Retirement lines.
  References from other experiments are not re-checked there, so a later edit
  to an old file never blocks an unrelated closure; `consolidate` reports them.
- `retro.py lessons [--all]` lists the active lessons, the most confirmed
  first, with the last confirmation date and the state of the origin evidence
  (verified, UNVERIFIED, or unconfirmed). It refuses a malformed file.

## Consolidation

`retro.py consolidate` prints a deterministic Markdown draft; it edits nothing.
It holds:

- an evidence inventory per lesson: origin evidence, each confirmation with
  whether it verifies and whether it counts, and the retirement;
- an Attention list: unconfirmed or UNVERIFIED evidence, UNVERIFIED
  retirements, active lessons never confirmed by another experiment;
- duplicate hints: pairs of active lessons whose words (title, Lesson, Applies
  when) overlap by 0.5 or more. These are mechanical; the overlap of words says
  nothing about meaning.

The retro skill reads the draft and the lessons themselves, and proposes
semantic merges, contradictions and retirements to the user, each with its
reference. A proposed retirement without a verifying reference is presented as
UNVERIFIED and is not written. Nothing is applied without the user's approval.

## Upgrading an existing LESSONS.md

The evidence fields are required, including for older projects: until every
lesson has them, `retro.py check`, `lessons`, `consolidate` and closure fail.
Audit the file with the user, lesson by lesson:

1. Look for a file that supports the lesson (the source experiment's RETRO.md,
   NOTES.md, STATE.md, a review). Where one does, write its reference as
   Evidence and check that it verifies. Where none does, write
   `unconfirmed: <why>`, such as "written before evidence fields; no file
   records it". Do not reconstruct confirmations from memory.
2. A lesson retired before the upgrade needs a Retirement too. Give it a
   verifying reference and the user's Approval when one exists. Otherwise, with
   the user's agreement, write `**Retirement:** legacy: <why>` and record the
   audit once in the header of the file, above the first lesson:
   `**Evidence audit:** YYYY-MM-DD by user: <decision>`. `legacy` is accepted
   only for retirements dated on or before that audit; a later retirement needs
   a verifying reference.
3. Run `retro.py check` until it passes, then commit `LESSONS.md` in main with
   `shared.py commit`.

The evidence rule follows the project's research briefs on agent memory and
consolidation (a retirement or stale claim needs a file check, else it is
UNVERIFIED and never applied). No upstream text or implementation is copied.
