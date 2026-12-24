---
name: retro
description: Write the retro of an experiment before it is closed, finished or abandoned, in a project that follows the research-skills conventions - what worked, what went wrong, the surprises - and add the lessons the user approves to LESSONS.md and the changes to the skills or the harness to .agents/proposals.md. Use when an experiment is about to be closed, or when the user asks for a retro, the lessons of the project, or the open proposals.
---

# Retro

A retro looks back at one experiment before it is closed, so that the next
plans do not repeat its mistakes. It writes the experiment's `RETRO.md`, and
puts approved lessons and proposals in two shared files of the project
folder:
- `LESSONS.md`: one entry per lesson, each with when it applies. The
  `experiment` and `brainstorm` skills read the active ones.
- `.agents/proposals.md`: one entry per change to the research skills or the
  harness. The user decides where each goes; nothing is sent by itself.

`check_experiment.py`, and so `finish_experiment.py`, refuse the phase
`closed` without a `RETRO.md` that passes and both capture lists with this
experiment's entries resolved (see [Capture and routing](references/capture.md)).
An abandoned experiment needs a retro too: it often teaches the most.

The harness is `.agents/skills/harness/`; from inside the experiment folder it
is `../../.agents/skills/harness/`. Every question to the user goes through
the user-question tool (`AskUserQuestion` in Claude Code, the question tool of
other agents, plain chat only when no such tool works), with your recommended
answer first.

## Steps

1. **Gather the record.** Work in the worktree of the experiment. Read:
   - `STATE.md`: History, the blockers and how they were resolved;
   - the Amendments of `PLAN.md`, and the ADRs;
   - the runs: `python3 <harness>/list_runs.py`, the failed and dead ones,
     and the ones run again;
   - the reviews in `reviews/` and the decision on each finding;
   - `NOTES.md`, the questionnaires, and the report if there is one.
   Finding facts is your job, never the user's.
2. **Start the file.** From inside the experiment folder, run
   `python3 <harness>/retro.py new`. It writes `RETRO.md`, creates
   `LESSONS.md` and `.agents/proposals.md` in the project folder when they are
   missing, initializes `.agents/parked-ideas.md` and
   `.agents/candidate-lessons.md` without overwriting them, and prints the next
   lesson/proposal ids. Existing projects need both capture lists too.
3. **Write the draft.** Fill Outcome, What worked, What went wrong and
   Surprises from the record. Each point names the file it comes from. Say
   why things happened, not only what happened. Show the draft to the user,
   and ask what they would add or correct: they know what the files do not.
4. **Route discoveries and propose lessons.** Read both capture lists in the
   main checkout: `retro.py parked` and `retro.py candidates` (use `--all` for
   context). Resolve every open entry sourced from this experiment, asking the
   user: route parked ideas to a roadmap question, brainstorm, next experiment
   or approved plan amendment, or drop with a reason; promote candidate lessons
   only after user approval, or drop with a reason. Preserve all entries and
   their origin/evidence. Valid `project` and other-experiment entries do not
   need resolving to close this one. Follow the fields and checks in
   [Capture and routing](references/capture.md). `retro.py later` lists the
   reading-queue entries captured by this experiment, for information only:
   show them to the user, and triage them with the `later` skill if the user
   wants to.

   **Propose lessons.** A lesson is what a later plan should do differently,
   beyond this experiment. Each has an Applies when line, specific enough that
   a later plan can tell whether it applies, and its Evidence: a reference
   `<path>[#anchor] "<quote>"` to a file that supports it, or
   `unconfirmed: <why>`. Never invent evidence. Read the active lessons first
   (`python3 <harness>/retro.py lessons`) and the consolidation draft
   (`python3 <harness>/retro.py consolidate`); if either refuses an older
   `LESSONS.md`, audit it with the user first, as
   [Lesson evidence](references/evidence.md) says.
   - Where this experiment confirms an existing lesson, say so in the retro
     and propose a `**Confirmed:** <date> <this experiment>: <reference>` line
     on it. Only the first line from an experiment counts.
   - Where it contradicts one, or the draft shows duplicates, propose to retire
     or merge, each with a reference that shows why. A proposal whose
     reference does not verify is UNVERIFIED: say so, and do not write it.
   Ask the user which lessons to add, confirm or retire. Write each approved
   one in the project folder's `LESSONS.md` as the next `L<n>`, with From set
   to this experiment's name. Retiring sets
   `**Status:** retired: <why>, <date>` with `**Retirement:**` and
   `**Approval:**` lines; never delete an entry. The fields are in
   [Lesson evidence](references/evidence.md).
5. **Propose changes to the skills.** Where the trouble came from a skill or
   a harness script (a missing check, a step in the wrong order, a rule that
   misled), write what to change and the problem it fixes. Ask the user which
   to keep. Write each approved one in `.agents/proposals.md` as the next
   `P<n>`, status `open`. Show the open proposals at the end. The user sends
   them where they choose. Mark each later with `sent: <where>, <date>`,
   `done: <how>, <date>` or `dropped: <why>, <date>` when the user says so.
6. **Link and check.**
   - Under Lessons and Proposals of `RETRO.md`, list the new entries as
     `- L<n>: <title>` and `- P<n>: <title>`, or write None. Promoted candidates
     from this experiment count as lessons added; link their C<n> provenance too.
   - Run `python3 <harness>/retro.py check` and fix what it lists. It also
     checks that every reference this experiment wrote in `LESSONS.md` names
     a file that holds its quote.
   - Commit `RETRO.md` in the worktree. Commit the shared files in the project
     folder with `python3 <harness>/shared.py commit -m "Retro <name>" LESSONS.md .agents/proposals.md .agents/parked-ideas.md .agents/candidate-lessons.md`.
7. **Close.** When the user agrees that the experiment is over, set the status
   in its `README.md` to `finished` or `abandoned` and the phase in its
   `STATE.md` to `closed`, with a last History line, and commit. Then run
   `python3 .agents/skills/harness/finish_experiment.py <name>` from the
   project folder: it syncs, merges the branch and removes the worktree. Every
   entry this experiment put in `.agents/parked-ideas.md` and
   `.agents/candidate-lessons.md` must be routed, promoted or dropped with a
   reason first; open items from `project` or another experiment do not block
   it. Then update the experiment's question in the roadmap (the `roadmap`
   skill). A closed experiment that must change (a paper needs its Citations
   resolved) is reopened with
   `finish_experiment.py reopen <name> --words "<the user's words>"`: a new
   worktree at `verifying`, which needs a fresh direction checkpoint before it
   is reported and finished again.
