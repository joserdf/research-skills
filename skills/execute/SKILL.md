---
name: execute
description: Run the whole approved plan of an experiment in a research project that follows the research-skills conventions, in parallel waves of runs, watching for blockers, and verify it against the plan. Use when the user asks to run, execute or carry out an experiment's plan.
---

# Executing a plan

This skill carries out every run that an approved `PLAN.md` describes and
checks the result against the plan. It follows the rules for runs in
the research-skills rules (`record_run.py`, `list_runs.py`) and their detail in
[runs](references/runs.md) (outputs, `remote.py`, the watchdog, wave queues,
the stop gate), and adds to them
three habits: plan the runs as waves, keep looking for what can run in
parallel and what blocks, and verify before calling the work done.

Work inside the experiment's worktree. Every question to the user goes through
the user-question tool, as the `experiment` skill describes under Asking the
user: `AskUserQuestion` in Claude Code, plain chat only when no such tool
works, a recommended answer first, never an assumed answer.

## Steps

1. **Read the state.** Read `README.md`, `STATE.md`, `PLAN.md` with its
   Amendments, and the ADRs it links. The status must be `active` and the phase
   `executing` or `verifying`. Otherwise tell the user what the state is and
   stop. If `STATE.md` shows work in progress, resume it from Next step and
   Waves rather than starting again: run `waves.py show` and go to the first
   wave that is not accepted. Claim the worktree with
   `python3 ../../.agents/skills/harness/claim.py <name> --by "<agent> execute <date>"`;
   if it warns that another session claimed it, tell the user and ask whether
   to go on. Then run `python3 ../../.agents/skills/harness/vault.py guard`.
   Exit 2: stop and read the refusal. If this session wrote the validators,
   tell the user to execute in a new session. If vault or hidden-paper deny
   rules are missing or overridden, restore them with the command it names
   and sync the worktree before trying again; never continue around the check.
   A warning about skipped prompts (Claude `bypassPermissions`, also in the
   user's settings, or opencode `"permission": "allow"`) does not fail the check: show it to the user
   and let them decide whether to continue; denies in that mode are not verified.
   Exit 3: the agent gives no session id; ask the user
   whether this is a new session, not the one that planned, and record the
   answer under History in `STATE.md`. Never read the vault. When the
   experiment folder holds `AMBIGUITY.md`, it reproduces a paper: follow
   Reproductions as well. If `check_experiment.py` lists Citations entries
   that do not resolve, stop: the plan needs an amendment approved by the
   user (the `experiment` skill), not an entry you fill in yourself.
2. **Pre-flight.** Build the waves and look for blockers (see Pre-flight).
   Write them under Waves and Blockers in `STATE.md`, commit, and ask the user
   to approve the waves, once. Within the approved waves and the plan, go on
   without asking again.
3. **Run the waves.** Run them in order, every run of a wave in parallel (see
   Running). After each wave, bring the run folders back where they ran
   elsewhere, update the table of runs with `list_runs.py`, set each run's
   state in Waves from what `waves.py show` reads in its `run.json`, add a
   History line, and commit. Then have the wave accepted (see Acceptance)
   before a wave that depends on it starts.
4. **Direction and verification.** When every wave is accepted, set the phase
   to `verifying`. Before any validator, invoke the `review` skill, kind
   `direction`, following `../review/references/direction.md`: a fresh panel judges
   the original criterion, visible baseline, results and classified gaps;
   the user chooses proceed, change approach, or stop (report or abandon).
   The snapshot precedes the panel. Do not show hidden paper or validator
   material to the panel. A change of approach returns to planning and needs
   a dated amendment, ADR and fresh sealed plan review before resuming;
   one change by default, more only with the user's recorded words. Stop/report
   still uses normal validators; stop/abandon uses the existing closure path.
   When the decision allows reporting, check the experiment against the plan
   (see Verification) and run `python3 <harness>/direction.py check`.
5. **Hand over.** When the direction decision and verification allow it and the plan declares
   validators, keep the phase `verifying`, with the next step "run the
   validators in a new session with the `review` skill (Validators)". Without
   validators, set the phase to `reporting`, with the next step "write the
   report with the `experiment-report` skill". Add a History line, commit, and tell the
   user what ran, what it found in a sentence or two, and what was left open.
   Stop there.

## Scope and discoveries

Whenever a side idea appears, distinguish **does this clarify the current
plan, or add a new capability?** For added scope, ask the user **“park or
amend?” every time** through the question tool; never silently park it or
start the extra work. If parked, append an open I<n> entry to the project's
shared `.agents/parked-ideas.md`, with From, Origin and Evidence. If amending,
record the dated plan/ADR change and obtain user approval before doing it.
A clarification stays within the agreed question; do not disguise new work
as a clarification.

Capture a tentative reusable lesson as an open C<n> in the shared
`.agents/candidate-lessons.md`, with origin/evidence and when it applies.
It is a proposal, not an active lesson; only the user can approve promotion
to `LESSONS.md`. Use `From: project` outside an experiment, otherwise the full
experiment name. Read the `retro` skill's [capture format](../retro/references/capture.md).
Write and commit both lists in the main checkout through `shared.py`, never
in the worktree. Route this experiment's entries with `retro` before closing.
No new STATE headings are needed. Creating an experiment initializes missing
lists in main without committing: commit those shared files there first.

## Pre-flight

Read the table of planned runs in Method, and build a dependency graph:

- A run depends on another when it reads that run's outputs, when its settings
  come from that run's result, or when the plan orders them.
- A wave is a set of runs whose dependencies are all in earlier waves. Put
  every run in the earliest wave it can go into, so that waves are as wide as
  the resources allow.
- Look for more parallelism than the plan states: preparation steps (an
  environment, a data download, a job script) that can go ahead of the runs,
  and independent analyses that can run while later waves compute.

Then look for what could block each wave before it starts, by checking it
rather than assuming it:

- the machines (`git remote -v`, whether each answers, its scheduler and
  queue), and the environment each run needs there;
- the inputs: each file the runs read exists, and has the hash an earlier run
  recorded, where one did;
- credentials, licences, quotas and disk space;
- with a `V<n> (lean)` entry under Validators, the machine that runs the
  validators: `python3 ../../.agents/skills/harness/lean.py check <lean project>`.
  A refusal is a blocker: `vault.py run` refuses the same machine later;
- the time and the cost of the waves, from the plan and from earlier runs;
- runs the plan does not describe. Those need an amendment before they start,
  which the user approves.

Show the user the waves, the order, what runs where, the blockers you found and
the time you expect, and ask for approval of the waves.

## Running

- Commit before a wave: `record_run.py` refuses uncommitted changes outside
  run folders. Runs of one wave may run at the same time.
- Start each long run in the background (a background command, `remote.py run
  --detach`, or a cluster submission) and follow it with `remote.py wait`
  started as a background command. Go on with other work meanwhile.
- Before the first long run on a machine, start its watchdog
  (`watchdog.py add . --start`, see [runs](references/runs.md)). Read its
  status and alerts at every check: a DEAD or STALE run is a blocker.
- Run a wave with more runs than the machine can take at once as a queue
  (`wave_queue.py`, see [runs](references/runs.md)): write and commit its
  manifest, run `wave_queue.py check`, then start `wave_queue.py run` in the
  background, or `wave_queue.py slurm --submit` on a cluster. Read
  `wave_queue.py show` at every check: a stuck or blocked job is a blocker.
- Give self-contained work that would fill this conversation (writing a job
  script, inspecting a large log, analysing the outputs of one run) to a fresh
  subagent where you can start one. Give it the paths, the rules it needs from
  the research-skills rules and the exact result to return. Keep this conversation for
  coordination, so that it stays clear over a long execution.
- After every finished run, read `extra.checks.rng` in its `run.json` and tell
  the user about matches and gaps that affect a result
  ([runs](references/runs.md)).
- With a lean validator, write the proofs in the solution module only. Its
  check uses a sealed copy of the challenge module and the Lake files, so an
  edit to them changes nothing. A statement you cannot prove, or one you find
  false, is a blocker for the user: an amendment of the plan, never a change
  to the challenge.

## Acceptance

A wave that ran is done; it is not yet accepted. Done is a fact that a script
can read: the runs' `run.json` say completed. Accepted is a judgment: the
outputs answer what the plan asked of the wave, with nothing wrong in them
(empty files, a value out of range, a run that measured the wrong thing). You
ran the wave, so you never accept it. Ask the user, with your recommendation:

- **the user accepts**: show them what the wave produced (the result files, and
  the numbers against the plan) and record their words:
  `**Accepted:** YYYY-MM-DD by user: <their words>`;
- **a fresh reviewer accepts**: run the `review` skill on the wave, kind
  `wave-w<n>`. When the user has decided every finding, record
  `**Accepted:** YYYY-MM-DD by review: reviews/<file>.md`.

When the wave is not accepted, treat what is wrong as a blocker. Write the
acceptance under the wave in `STATE.md`, commit, and go on.
`python3 ../../.agents/skills/harness/waves.py show` prints what `STATE.md`
says and what each `run.json` says.

## Blockers

When something blocks (a failed run, a missing input, a machine that does not
answer, a result that departs from what the plan assumed):

1. Write it under Blockers in `STATE.md`: what, since when, which runs it
   blocks, and what goes on meanwhile, with an `Attempts:` line that counts
   each try to unblock it and what it changed. After two tries without
   progress, change the approach, not a setting; after four, ask before
   another. Commit.
2. Ask the user how to go on, with your recommended answer: retry, change
   something within the plan, amend the plan, or drop the run. A change to how
   the question is answered is an amendment, dated in `PLAN.md`, and the user
   approves it before the run. When the way on depends on what a person
   outside the session knows, offer a questionnaire with the `questionnaire`
   skill.
3. Do not wait idle. Go on with every run and every wave that does not depend on
   what is blocked.
4. When it is resolved, remove it from Blockers and record how under History.

A run that failed stays recorded. Never delete a run folder or rewrite a
`run.json` to hide a failure.

## Reproductions

An experiment with `AMBIGUITY.md` reproduces a paper, planned by the
`reproduce` skill. Its results are judged against the paper's reported
numbers, held in the validators, so:

- Never open the paper, its text or its note: `literature/sources/<name>*`
  and `literature/notes/<name>.md`, where `<name>` is on the `**Paper:**`
  line of `AMBIGUITY.md`. The deny rules stop the file tools; do not reach
  them through the shell, a subagent or a search either. Do not look up the
  paper's results anywhere else.
- Build from `AMBIGUITY.md`, the ADRs and `PLAN.md`. Cite each entry the code
  follows as `[A<n>]`, with where it stands in the paper when it has a quote:
  `# [A3] §4.1 Eq. 2`, or `# [A7] unspecified, ADR 0003`. Mark a choice no
  code makes with `- **Code:** not in code: <why>` under its entry.
- A choice the audit lacks is a blocker: ask the user, add it as a new
  `unspecified` entry with their choice and an amendment, and go on.
- Write `REPRODUCTION_NOTES.md` with `reproduction.py notes` once the code
  stands, and fill every section except Verified against and Expected results,
  which wait for the reporting.
- Run `reproduction.py check` (add `--code <folder>` for code kept outside the
  experiment folder) and fix what it lists before Verification.

## Verification

Before calling the work done, check it against the plan:

- every planned run, and every amendment's run, has a run folder with a
  `run.json` whose status is completed, or the user agreed to drop it;
- every wave in `STATE.md` is accepted;
- each measurement in the plan's Measurements section has the result files it
  needs;
- the project's tests have a current audit, with a fresh review, in
  `reviews/test-audits/` ([test audit](references/test-audit.md)). Cuts are
  made only with the user's approval; open findings do not block.
  `check_experiment.py` refuses the phase `reporting` without that audit;
- `python3 ../../.agents/skills/harness/check_experiment.py` passes;
- in a reproduction, `python3 ../../.agents/skills/harness/reproduction.py check --notes`
  passes;
- the `README.md` Result section states what was found so far, each number with
  the result file it comes from.

If something is missing, do not paper over it. Write the gaps under Blockers,
and make a plan to correct them by grilling the user again, as the `experiment`
skill describes under Grilling: one round per frontier, through the question
tool, until every gap has an agreed fix. Record the decisions in ADRs and,
where the fix changes how the question is answered, as a dated amendment the
user approves. Then run the fix as new waves, with a short pre-flight, and
verify again.
