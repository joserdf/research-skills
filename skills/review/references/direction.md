# Direction checkpoint

Every active experiment, reproductions included, needs this checkpoint after
all waves are accepted, at the start of `verifying`, before any validator.
It asks whether the evidence warrants going on, not whether a PDF reads well.
The reviewer recommends; the user decides. Missing evidence is a gap, not a
failed result. Negative results can warrant a report.

## Capture the evidence before the panel

From inside the experiment, run:

```sh
python3 <harness>/direction.py start --evidence ../../literature/notes/<visible-baseline>.md
python3 <harness>/reviews.py ledger .
```

Repeat `--evidence PATH` for each additional visible baseline or literature
file the panel needs; omit it when none is available. Paths are relative to
the experiment. The helper inventories and hashes PLAN.md, every run.json,
and every file under the run folders, including standard shared `outputs/`
links. All recorded outputs must be locally readable: restore remote results
first. A running or incomplete record must be settled before review. Failed
and dead records remain evidence (including partial files); their waves must
still be accepted with unfinished work explicitly dropped.
Arbitrary output-directory links and nested directory links are refused.

The inventory is closed. New, missing or changed run evidence, a changed plan
or a changed named source requires a **new** checkpoint. Sealing does not
refresh the snapshot. Starting another checkpoint supersedes the prior authorization
and any older pending panel. A fourth direction review needs `start --more
"<the user's words>"`, separately from the approach-change allowance below.

Ask for reviewer roles as usual. Give fresh panel members only their roles,
the approved plan and its original criterion, the snapshotted visible sources
and results, the declined-findings ledger, and this assessment brief. Do not
give leading summaries or earlier accepted findings. The original criterion
is carried forward from the first checkpoint, not replaced by a weaker goal.

For reproductions, never unhide or send the source paper, its note, expected
numbers or hidden validator materials. Use only the approved plan, visible
notes and results. An unavailable baseline is an explicit comparability gap;
the user may still proceed. Do not read VALIDATION.md or private validator
output to write a checkpoint, including after reopening. If the experiment
was previously reported, use fresh reviewers with only the permitted inputs;
restore the reproduction's normal hiding rules before further execution.
The later report performs the unhidden source comparison.

## Required assessment

Each panel member returns the following assessment **in addition to** ordinary
findings. Consolidate agreements and preserve disagreements; do not erase a
reviewer's contrary evidence. Fill the matching sections of the new review:

- **Original criterion:** keep the captured quote unchanged.
- **Contribution:** compare results with that criterion; distinguish an
  approved revised goal, if any. Cite run files, not just impressions.
- **Baseline comparability:** identify the strongest credible visible
  baseline and whether data, protocol, measure and budget are comparable.
- **Gaps:** one `- contrary evidence: ...`, `- protocol: ...`,
  `- implementation: ...` and `- budget: ...` line, each with evidence or
  `None: <why>`. Missing evidence belongs in the appropriate gap category.
- **Deciding comparison:** the one comparison most likely to change the
  decision, or `None: <why>`.
- **Recommendation:** `proceed: <why>`, `change-approach: <why>` or
  `stop: <why>`.
- **Findings** and **Summary:** the normal review format and user decisions.

Resolve findings through the question tool as usual. If addressing a finding
changes the evidence, start a new review after the change. Do not use
`reviews.py seal` on a direction review. Once the assessment is complete:

```sh
python3 <harness>/direction.py seal reviews/<date>-direction.md
python3 <harness>/direction.py decide reviews/<date>-direction.md proceed --words "<user's words>"
python3 <harness>/direction.py check
```

Ask the user explicitly which outcome they choose. Record their words even
when they agree. If they disagree with the recommendation, also pass
`--reason "<their reason>"`. Accepted critical findings need settled patch logs,
as in other reviews. A decided review is frozen; commit it and DIRECTION.json
together. The final-report helper also checks freshness directly; draft PDF
builds remain available but do not authorize moving to reporting. This journal is workflow bookkeeping, not a
cryptographically protected audit or proof that a reviewer was independent.

## Routes

- **proceed:** remain in `verifying`, then follow the normal Validators
  workflow. Without validators, move to `reporting` after verification.
- **stop:** require `--route report` or `--route abandon`. Reporting still
  uses the normal validators and reports negative results plainly.
  Abandonment uses the existing retro/closure workflow; do not fabricate a
  negative report or silently continue running experiments.
- **change-approach:** the helper sets phase `planning` and status `planned`.
  Ask the user to approve a dated PLAN.md amendment and an ADR under the
  project's convention. Link the ADR from that amendment. Preserve the
  original criterion; describe any revised goal separately. Obtain a **new**
  plan review after this direction decision, resolve it, and seal it against
  the amended plan with `reviews.py seal <plan-review> PLAN.md`. Then:

  ```sh
  python3 <harness>/direction.py resume --amendment "YYYY-MM-DD <heading>" --adr <path> --plan-review reviews/<new-plan-review>.md
  ```

  Resume checks the links and hashes and sets `executing`/`active`. Commit
  the amended plan, ADR, reviews, journal, README.md and STATE.md. Execute and
  accept the new work, then obtain a new direction checkpoint before validators.
  The default allowance is **one** approach change, counted at decision time.
  Recommend a new experiment instead of a second. Only if the user explicitly
  requests another, pass `decide ... --more "<their words>"` and record it.

Journal events are saved before phase edits, so an interrupted write cannot
lose an approved change or its count. If a phase edit fails, inspect the journal
and repair README.md/STATE.md to its recorded route: a change decision without
resume means `planned`/`planning`; a completed resume means `active`/`executing`.
Do not delete events or repeat a decision to repair the files.

A validator decision `reopen-same` or `reopen-new` writes a content-free public
reopening event. It invalidates the old decision even when the evidence bytes
are unchanged. After new execution, another checkpoint must precede validator
run/checklist/record. Keep validator output private until reporting.

## Existing experiments

Re-run setup to install the new harness. Existing active experiments need the
checkpoint; abandoned experiments remain exempt. For an experiment already
finished and closed **before the upgrade**, ask the user before recording:

```sh
python3 <harness>/direction.py grandfather --words "<user's legacy-closure confirmation>"
```

This closed-only command refuses an existing DIRECTION.json. It pins the
legacy plan/results rather than inventing a retrospective review. New
experiments already carry a required marker and cannot use this exemption.
Reopening or changed plan/results ends it. Commit the explicit migration
record. Checks append a content-free `legacy-ended` event when they observe
changed evidence (including unavailable results) or a reopened closure status.
Restoring old bytes after that observation cannot revive the exemption. Changes
made and restored between helper invocations cannot be detected; the journal
is not a filesystem monitor. Report prose and figures outside the evidence
inventory do not change checkpoint freshness. As with other workflow files,
deleting or rewriting the journal is not an authorized way to bypass a gate.

## Credit

The assessment pattern and default one-change allowance were inspired by
ARIS PR #532, commit `b5929ac` (MIT), examined in the fork's upstream-peers
research brief. The implementation and workflow text here were written anew;
no ARIS code or prose is vendored.
