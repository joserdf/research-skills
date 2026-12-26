---
name: experiment
description: Plan a new experiment in a research project that follows the research-skills conventions, by grilling the user on every decision and recording them as ADRs. Use when the user wants to start or plan an experiment.
---

# Planning an experiment

This skill takes the user's idea to an approved plan. It ends there and starts
no run: the runs are the work of the `execute` skill, on a separate request.

Every question to the user goes through the user-question tool (see Asking the
user). If the idea is missing, ask what the user wants to find out. When the
idea is to reproduce a paper's results, plan it with the `reproduce` skill,
which follows these steps and adds the ambiguity audit and the hiding of the
paper.

## Steps

1. **Gather the facts.** Look for the experiments that the idea builds on or
   resembles: the ones that are over, in `experiments/`, and the active ones,
   each in its worktree at `.worktrees/<name>/experiments/<name>/`. Read their
   `README.md` and `STATE.md`, and their `PLAN.md` and ADRs where you need the
   detail. Run `python3 .agents/skills/harness/list_notes.py` and read the
   literature notes and the searches in `literature/searches/` that bear on
   the idea, and the file in `directions/` that the idea belongs to, if there
   is one. List the active lessons with
   `python3 .agents/skills/harness/retro.py lessons` (the most confirmed
   first) and heed the ones that apply; name them to the user, with how many
   experiments confirmed each. When the project knows nothing of the literature the idea rests on,
   offer a search with the `literature` skill before the plan. Look for the project's ADR convention
   (a `docs/adr/`, `docs/decisions/` or `adr/` folder, or a rule in
   `AGENTS.md`). Finding facts is your job, never the user's.
2. **Settle the root.** In the first round, settle the question of the
   experiment and its slug (see Grilling), and which roadmap question it works
   on. Offer the open questions that are not blocked, listed with the
   `roadmap` skill, and "none".
3. **Create the experiment.** Run
   `python3 .agents/skills/harness/new_experiment.py <slug>` and work inside the
   worktree whose path it prints. Claim it with
   `python3 .agents/skills/harness/claim.py <name> --by "<agent> experiment <date>"`.
   Fill in the title of `STATE.md`, keep the phase `planning`, and add the
   first History line. When the experiment works on a roadmap question, set
   that question to `in experiment <slug>` with the `roadmap` skill.
4. **Grill the rest.** Continue the rounds. Each time a topic is settled, write
   its ADR and ask for its approval (see Decision records). Keep `STATE.md`
   current: the next step, and the questions still open under Pending
   decisions. Commit after each approved ADR. When a decision waits on what
   a person outside the session knows, offer a questionnaire with the
   `questionnaire` skill, and keep grilling the rest meanwhile.
5. **Write the plan.** When the frontier is empty, write `PLAN.md`, and the
   title and the question in `README.md`, under the headings they come with.
   Link every ADR from the section of `PLAN.md` it bears on. Run
   `python3 ../../.agents/skills/harness/check_experiment.py --plan` from the
   experiment folder, fix what it lists, and commit.
6. **Write the validators.** Settle with the user, as part of the grilling,
   how the experiment is checked from outside (see Validators), and have each
   validator written into the vault. Put the lines that `vault.py add` prints
   under Validators in `PLAN.md`, or `None: <why>` when the user agrees there
   is none, and commit.
7. **Review the plan.** Run the `review` skill on `PLAN.md` (kind `plan`),
   and recommend the formalisation fidelity role when Validators declares a
   lean validator. It asks the user for the roles, records every finding with the user's decision
   in `reviews/`, and applies the accepted ones. `check_experiment.py` refuses
   the phase `executing` without a complete review of the plan.
8. **Approve the plan.** First bring in what other sessions committed with
   `python3 ../../.agents/skills/harness/sync_worktree.py`, and read the new
   literature notes and finished experiments that bear on the plan. Tell the
   user where `PLAN.md` is, name the choices in it that no ADR covered, and
   ask for the approval of the plan. This approval
   is separate from the ADR approvals. Change the plan, and any ADR it touches
   (asking again for that ADR), and commit, until the user approves.
9. **Hand over.** Set the status in `README.md` to `active` and the phase in
   `STATE.md` to `executing`, with the next step "run the plan with the
   `execute` skill, in a new session" and a History line. Commit, and stop.
   Tell the user to execute in a new session: the `execute` skill refuses the
   session that wrote the validators.

Only the user approves an ADR or a plan. If they cannot answer, stop: the
status stays `planned`, and `STATE.md` says what waits for them.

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

## Asking the user

- In Claude Code, put every question to the user with `AskUserQuestion`,
  including the approval of each ADR and of the plan. In other agents use
  their interactive user-question tool. While such a tool is available, never
  ask in plain chat.
- Only when no such tool is available, or it fails, ask in chat instead, in
  the same form: numbered questions, each with your recommended answer.
- Each question offers your recommended answer first, marked as recommended,
  and the real alternatives. Word it so that it stands on its own: the user may
  see only the question.
- Never assume an answer or an approval, and do not ask what the repository
  or the user has already answered.

## Grilling

Interview the user until you share an understanding of the experiment. Map it
as a design tree: every decision branches into the decisions that depend on it.

- Work in rounds. The frontier is every decision whose prerequisites are
  settled. Ask the whole frontier in each round, in as many calls of the tool
  as its limit needs, then wait for the answers.
- A question that depends on an answer still open this round belongs to a later
  round. Each round of answers moves the frontier: recompute it.
- Challenge the idea, not just its details: the assumptions it rests on, the
  alternatives, what could make the result misleading (confounders, leakage,
  too few samples, a baseline that is too weak), the cost of the runs, and what
  is left out.
- When a decision needs a fact, find it yourself (a subagent may look while you
  ask the rest of the frontier). Only the questions downstream of it wait.
- Stop when the frontier is empty: every branch visited, nothing silently
  assumed. Do not invent questions to prolong the interview.

These are always settled:

- **The question of the experiment.** Propose a wording from the user's
  description: one question, worded neutrally, as in "does X change Y?" and
  never "show that X improves Y". The user owns it, so take their wording when
  they change yours.
- **How the result will be judged.** Propose what will be compared and how it
  will be analysed. Do not propose a limit of your own that decides between yes
  and no. If the user sets one, use it. Where none can be set beforehand, the
  plan says what will be compared and how, and leaves the verdict to the
  analysis.
- **The statistics of the result**, once what is compared is settled:
  - how many runs or repeats each condition gets, and why that many;
  - the seeds, fixed and recorded, and what varies between repeats (seed,
    split, machine, data sample);
  - how the spread is reported (standard deviation, standard error, interval,
    every run shown) and over what;
  - whether that number of runs can show a difference of the size the user
    cares about, or what size it can show (a power estimate where the user can
    name the effect, a plain statement where not);
  - the unit of every measured quantity;
  - the evaluation type of every measurement: what it is measured against,
    which caps what may be claimed from it (the agents block lists the types:
    ground-truth, proxy, self-supervised, simulation, human, formal). Say the
    ceiling to the user, such as "a docking score is a proxy: the report may
    say the poses score better, not that they bind better". A `formal`
    measurement needs a `lean` validator (see Validators).
  Write the answers into Method (runs, seeds) and Measurements (spread, power,
  units, `(evaluation: <type>)` on each item) of `PLAN.md`, not into a section
  of their own. Where a question does
  not apply (one deterministic run), say why in one line instead of skipping
  it.
- **The citations**, once Inputs, Method and Measurements are settled: every
  baseline, dataset, metric and software the experiment uses, one line each
  under Citations in `PLAN.md` (the template gives the form). Each one names
  the literature note that cites it, with its BibTeX entry; ingest the missing
  papers with the `ingest` skill. An item that needs no citation (a tool
  written for this experiment) gets
  `none: <why> (approved by the user <date>)`, and only after the user agrees.
  Check Inputs, Method and Measurements against the list for omissions: this
  list is what the paper cites later. `check_experiment.py` refuses the phase
  `executing` while an entry does not resolve to a note with BibTeX.
- **The slug of the experiment**, before it is created.

The other decisions cover what you could not settle yourself, such as the data,
the baselines, the size of the runs, the machines, and what is left out.

## Validators

A validator checks the experiment with something its executor never sees, so
that the executor cannot fit the work to the check. The kinds:
- `script`: a script over the run outputs (a threshold, a sanity check);
- `held-out`: held-out data and a scorer that calls the experiment's code
  through an interface. Write that interface in `PLAN.md`, Validators or
  Method: what the code must offer, never the data;
- `tests`: hidden tests against the code;
- `checklist`: points a person checks by hand;
- `lean`: Lean theorems the experiment must prove, judged by
  `lake comparator` (Lean 4.35.0 or later). Only for a claim that is
  mathematics: a derivation, a bound, an invariant of a small algorithm. The
  statements are public, in a challenge module of the experiment's Lean
  project with `sorry` proofs, and copied into Method; the validator seals a
  copy of them with the Lake configuration, so the executor cannot weaken
  them. The user signs off that they say what the plan claims (see below).

Ask the user which kinds fit, and what each validator checks and when it
passes; recommend at least one wherever a check from outside is possible. The
project needs a vault (`vault.py init`, run by the `research-setup` skill).

Have each validator written by a fresh agent, never by yourself: give it the
plan, the kind, what to check and when it passes, and tell it to:
1. write the folder outside the project (in its scratch folder): `VALIDATOR.md`
   with a `**Kind:** <kind>` line, what it checks and when it passes; and
   `run.py`, called as `python3 run.py <experiment folder>`, exiting 0 when the
   experiment passes (or `CHECKLIST.md` with `- [ ]` items for a checklist).
   For a `lean` validator, commit the experiment's Lean project with its
   challenge module first, then write the folder with
   `python3 ../../.agents/skills/harness/lean.py bundle <folder> --project <lean project> --theorem <name>`
   (one `--theorem` each; `--axiom` only for an axiom the user approved) and
   complete its `VALIDATOR.md`;
2. try `run.py` on a made-up experiment folder, never on this one. For a
   `tests` validator, audit its tests inside the folder
   (`../execute/references/test-audit.md`): `testaudit.py collect`, then a
   review by another fresh agent of this session, then `testaudit.py complete`.
   `vault.py add` refuses a `tests` folder without that `TEST_AUDIT.json`;
3. run `python3 ../../.agents/skills/harness/vault.py add V<n> --from <folder>`
   from the experiment folder, which moves it into the vault;
4. answer with the line that `add` printed and one sentence on what it checks,
   and nothing of the thresholds, data or tests.

For a `lean` validator, settle the fidelity of the statements before it is
written, by blind back-translation:
1. Commit the Lean project with its challenge module.
2. Start a fresh agent that has seen neither the plan nor this conversation,
   and give it only the challenge module. It writes in plain words what each
   theorem states: every hypothesis, the conclusion, the types, and the
   definitions the statement uses; nothing of what it is for.
3. Show the user its words beside the plan's claim, and ask whether they say
   the same. Fix a difference in the challenge (commit it, and translate it
   again with another fresh agent), never in the words.
4. Give the words, the user's answer with its date, and the reason for each
   axiom the user allows beyond the standard three, to the agent that writes
   the validator: it puts them in `VALIDATOR.md` under `## Statement in
   words`, `## Extra axioms` and `**Signed off:** YYYY-MM-DD by user: <their
   words>`. `vault.py add` refuses a lean validator without them.

Do not read the vault yourself; the project's settings deny it. A change to a
validator after the plan is approved is an amendment the user approves:
`vault.py add V<n> --from <folder> --replace`, and the new line in `PLAN.md`.

## Decision records

Every decision of the interview is recorded in an ADR. Group decisions that
belong together into one ADR per topic (for example "data and splits",
"baselines", "how the result is judged") rather than one file per parameter.

- **Where.** Follow the project's ADR convention, its folder, format and
  numbering, if it has one. Otherwise write them in the experiment, as
  `experiments/<name>/decisions/NNNN-<topic>.md`, numbered from `0001`.
- **What.** Each ADR gives its title, the date, the status (`proposed`, then
  `accepted`), the context and what drives the decision, the alternatives that
  were considered, the decision with its reasons, the consequences, and links
  to the notes, experiments and earlier ADRs it rests on. Say which choices the
  user made and which are your assumptions, and list what is still open.
- **Existing decisions.** A decision that an earlier ADR, the project's rules
  or an earlier experiment already settled is recorded with a link to its
  source, without asking the user again, unless this experiment changes it.
  Never change or supersede an existing ADR silently: say how the new one
  relates to it.
- **Approval.** When a topic is settled, write its ADR as `proposed`, show it,
  and ask for its approval. Set it to `accepted` when the user approves. When a
  later answer changes an accepted ADR, show what changes and ask again.
