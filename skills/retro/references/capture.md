# Parked ideas and candidate lessons

Both lists are project-shared files, written and committed in the **main
checkout**, never in an experiment worktree. Find the paths with
`shared.py where .agents/parked-ideas.md` and
`shared.py where .agents/candidate-lessons.md`.

Use these outside experiments too: `From: project`. Inside an experiment use
its full directory name, not its short slug. Capture promptly, rather than
reconstructing provenance at the retro. Entries are never deleted or renumbered.

## Format

The files start with `# Parked ideas` or `# Candidate lessons`. No entries is
valid. Each entry uses the next sequential ID, `## I1: <title>` or
`## C1: <title>`, then one `**Field:** value` per line. Comments are allowed;
free-form text, duplicate fields, unknown fields, malformed entries and
placeholder values fail validation. The templates live in the harness's
`retro-template/` directory and include commented examples.

Every entry needs:

- **Date:** a real date, `YYYY-MM-DD`.
- **From:** an existing experiment directory name, or `project`.
- **Origin:** where the idea arose, such as a run, review, file/section or
  discussion with its date.
- **Evidence:** concrete supporting file/section, run, opened source, or a
  dated user observation. If evidence is tentative, describe that limit;
  do not invent a source. Provenance is recorded text, not a scientific proof.
- **Idea:** future work (parked ideas only).
- **Lesson:** the tentative recommendation, and **Applies when:** the
  circumstances where it might apply (candidates only).
- **Status:** initially `open`.

## Resolve parked ideas

Ask the user where each should go. Keep the original provenance, then either:

- Set **Status:** `routed`, **Route:** `roadmap`, `brainstorm`, `experiment`
  or `amendment`, and **Target:** its durable destination.
  Local targets are main-checkout-relative paths (optional `#anchor`) under
  `roadmap/`, `brainstorms/` or `experiments/`, matching the route. The target
  must exist; experiment paths may exist in their conventional worktree instead.
  A roadmap target may also be an existing tracker URL (`https://...`). Ask
  before any tracker write; the helper never contacts it or verifies the URL.
  A route to the next experiment names its actual plan/directory; if it is not
  created yet, route to a roadmap question or brainstorm recording that intent.
- For an approved amendment, the target must be
  `experiments/<source>/PLAN.md#<amendment-anchor>`. Also record
  **Approval:** `YYYY-MM-DD by user: <decision>`. Make the dated amendment and
  get approval **before** doing the added work. Routing does not approve it.
- Or set **Status:** `dropped` and **Reason:** a meaningful explanation.

## Resolve candidate lessons

A candidate never acts as an active lesson by itself. Ask the user to promote
or drop it. For promotion, first add the approved lesson to `LESSONS.md` as
`L<n>`, preserving the source (`project` is allowed for project-level lessons).
Then set the candidate's **Status:** `promoted`, **Target:** `L<n>`, and
**Approval:** `YYYY-MM-DD by user: <decision>`. The target must exist exactly
once with the same From. A later retirement does not undo that historical
promotion. Keep the evidence in the candidate; the lesson can link back to it.
The lesson needs its own Evidence field, a verifying reference or
`unconfirmed: <why>` (see [Lesson evidence](evidence.md)).
For rejection, use **Status:** `dropped` and **Reason:** why it should not
become policy. Do not fabricate approval; recorded text is not authentication.
Remove resolution fields that do not belong to the chosen status.

## Commands and closure

- `retro.py init`: initialize missing lists in the main checkout. Preserve
  existing content; commit nothing. Setup, new experiment and `retro.py new`
  initialize missing lists too. Commit the new shared files in main before
  continuing; initialization does not commit unrelated changes for you.
- `retro.py parked` / `retro.py candidates`: list open entries, including
  their origin and evidence. Add `--all` to include routed/promoted/dropped ones.
- `retro.py check`: check structure globally and, inside an experiment, its
  retro and routing. `check_experiment.py` requires routing in phase `closed`,
  for finished **and abandoned** experiments, and finish uses the same check.

Both shared files are required, **including for older projects**. Re-run
`research-setup` or run `retro.py init` with the updated harness, then commit
the lists in main with `shared.py commit`. No new STATE headings are needed.
Only open entries whose From is the closing experiment block its closure;
valid project-level or other-experiment entries do not. Malformed structure
fails closed globally because ownership cannot be safely inferred. No helper
captures entries, promotes lessons, changes plans, creates tracker records or
records user approval automatically.

The clarify-versus-new-capability guardrail is inspired by GSD; candidate
capture follows the project's agent-memory research brief. No upstream text
or implementation is copied.
