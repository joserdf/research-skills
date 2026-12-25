---
name: research-setup
description: Put the research-skills conventions in place in a project, new or existing, or bring them up to date after a newer version of the skills was copied in. Use when the user wants to set up or update research-skills in a project.
---

# Setting up a project

This skill puts the conventions in place in a project. The project may be an
empty folder or one with work in it. Calling the skill again after a newer
version of the skills was installed brings the project up to date.

The skills are installed in one of two ways. Installed for the user (in
`~/.claude/skills/` or the like), this skill copies the `harness` folder that
sits beside its own folder into the project's `.agents/skills/harness/`; the
other skills stay installed for the user. Copied into the project's
`.agents/skills/`, the skills are all there already.

Work in the project folder, which is the one that holds `.agents/`, or will.

Every question to the user goes through the user-question tool:
`AskUserQuestion` in Claude Code, the question tool of other agents, plain chat
only when no such tool works. Put your recommended answer first. Never assume
an answer the user did not give.

## Steps

1. **Language.** On a first setup, ask in which language the project's
   reports are written: English (recommended unless the user writes in
   Portuguese) or Portuguese. On an update, keep the language that
   `.agents/research.json` records unless the user asks to change it.
   **Roadmap.** Where `.agents/research.json` records no roadmap backend, ask
   where the research questions are kept: files in `roadmap/` (recommended:
   versioned with the project, no account needed), GitHub issues (needs `gh`
   and a GitHub remote), or Plane work items (needs the Plane tools). A
   recorded backend stays; to change it, use the `roadmap` skill, which moves
   the questions.
   **Home.** Where `~/.config/research-skills/AGENTS.md` does not exist yet,
   ask whether the setup may write the research-skills rules there once for
   the user and wire each installed agent to them: an import line in
   `~/.claude/CLAUDE.md`, an entry in OpenCode's global `opencode.json`, a
   marked block in `~/.codex/AGENTS.md` (recommended: yes; the rules then load
   in every session, and apply only in research-skills projects). If the user
   says no, pass `--no-global`.
2. Run the setup script, with `--language en` or `--language pt` when the
   user chose one, `--roadmap files`, `github` or `plane` when the user
   chose a backend, and `--no-global` when the user declined the home files:
   - where the skills are copied into the project:
     `python3 .agents/skills/harness/setup_project.py`;
   - where they are installed for the user, the script beside this skill's
     folder, with the project folder:
     `python3 <skills folder>/harness/setup_project.py --project .`, which first
     copies the harness into `.agents/skills/harness/` and then runs that copy.

   It makes the git repository if there is none, leaves `AGENTS.md` to the
   project's own rules (an old research-skills block is moved out of it),
   writes `AGENTS.local.md` (ignored by git: the project follows research-skills,
   its language, roadmap and vault, and where the rules are), makes
   `CLAUDE.md` import `@AGENTS.md` and `@AGENTS.local.md`, lists
   `AGENTS.local.md` in `opencode.json`, adds the lines that `.gitignore`
   lacks, makes `.claude/skills` a link to `.agents/skills`, records the
   language and the roadmap backend in `.agents/research.json`, adds the stop
   gate (a Claude Code Stop hook that reminds the agent of open waves) to
   `.claude/settings.json`, and writes the home files. It prints one line for
   each. If it refuses, tell the user what it said and stop. With
   GitHub or Plane, the Roadmap item is made later by the `roadmap` skill, the
   first time it is used.
   **Vault.** Where `.agents/research.json` records no vault, ask where the
   external validators are kept: `~/research-vaults/<project>/`
   (recommended), or another folder outside the project. Run
   `python3 .agents/skills/harness/vault.py init [--path <folder>]` in the
   project folder. It makes the vault a git repository of its own, records it,
   and denies the agents' file tools on it in `.claude/settings.json` and
   `opencode.json`. Tell the user that this is friction, not a lock: a script
   can still read it. To keep it elsewhere too, the user adds a private remote
   to it.
3. If it printed a change it did not make (a `CLAUDE.md` that is a link to
   `AGENTS.md`, an OpenCode `opencode.jsonc`, an `AGENTS.override.md` that
   Codex reads instead), show the line to the user and do what they decide.
   Then read the `audit:` lines it printed last (see Audit): show the user
   each `finding` and each `not checked`, and fix only what they decide.
4. Read the research-skills rules (`~/.config/research-skills/AGENTS.md`, or
   `.agents/skills/harness/setup/agents-block.md`) and the project's
   `AGENTS.md`, and work by them from here on. Then start one fresh agent with
   the brief in `references/instructions-review.md` and the project folder.
   It reports conflicting rules, skill leakage and lint leakage, and changes
   nothing. Show the user each finding with your recommendation, and ask what
   to do: keep the rule, change it, or move it out (see Rules of the
   project). Change only what they decide. Where you cannot start a fresh
   agent, do the review yourself from the same brief.
5. See to the `README.md` of the project (see README).
6. Commit `.agents/`, `.claude/skills`, `.claude/settings.json`,
   `opencode.json`, `AGENTS.md`, `CLAUDE.md`, `.gitignore`, and `README.md` if
   you changed it. Never commit `AGENTS.local.md`; commit nothing else that
   the project may hold uncommitted.
7. Tell the user in a few lines what was put in place, in the project and in
   the home folder. On an update, say what changed in the rules, from
   `git diff` of `.agents/skills/harness/setup/agents-block.md`.

Leave what the project already holds as it is. Experiments and literature
notes that were made before the setup are not converted.

## Audit

The setup ends with an audit, and the user can run one alone at any time; it
writes nothing and exits 1 when it finds something:

    python3 <skills folder>/harness/setup_project.py --audit --project .

From the installed skills, it also compares the project's harness with them;
the project's own copy (`python3 .agents/skills/harness/setup_project.py
--audit`) cannot, and says so. It prints one line per check, `ok`, `finding`
or `not checked` with the reason: the length of `AGENTS.md` and `CLAUDE.md`
(200 lines or more is too long), a research-skills block left in
`AGENTS.md`, the imports of `CLAUDE.md` and `opencode.json`, `AGENTS.local.md`
(up to date, ignored by git), the user's rules and each installed agent's
wiring, the harness, backticked paths that do not exist, an instruction file
committed once more than 30 days ago, the vault's deny rules, settings that
let agents skip their permission prompts, and, where a plan declares a lean
validator, whether this machine can run it (see Lean). A finding is for the
user to decide; the setup never fails on one.

## Lean (optional)

Only for a project with claims that are mathematics, checked by `lean`
validators (the `experiment` skill). Tell the user what the machine that
runs the validators needs; install nothing yourself:
- elan, which installs Lean and Lake (https://lean-lang.org/install/);
- a Lean release of 4.35.0 or later in the Lean project's `lean-toolchain`,
  the first with `lake comparator`;
- the sandbox comparator runs in: bubblewrap (`bwrap`) on Linux, or the one
  named by `COMPARATOR_BWRAP`; macOS has `sandbox-exec`.

`python3 .agents/skills/harness/lean.py check <lean project>` says whether the
machine can run them. For writing the proofs, the user may install, under
their MIT licences: lean-lsp-mcp (https://github.com/oOo0oOo/lean-lsp-mcp),
an MCP server over Lean's language server, and lean4-skills
(https://github.com/cameronfreer/lean4-skills), proving workflows. The setup
copies neither.

## Rules of the project

The research-skills rules belong to this skill: the user's
`~/.config/research-skills/AGENTS.md`, the marked block in `~/.codex/AGENTS.md`
and the project's `AGENTS.local.md`. The script replaces them on every update,
so never edit them. The project's own rules are its `AGENTS.md`, which the
script never changes, beyond moving out the block an earlier version wrote.

A rule of the project that only adds to the conventions stays as it is, such as
a folder that must not be written to. A rule that contradicts them cannot stay
beside them, such as another place for experiments or another way to record a
run. Change or remove it only as the user decides. If they are not there to
answer, leave it, and list the contradictions in your last message.

## README

The `README.md` of the project says what the project is about. The `ingest`
skill gives it to the reader of a paper, and a person who opens the repository
starts there.

- If there is none, write one with a title and one paragraph that says what the
  project wants to find out. Take that from what the user said when calling the
  skill, or ask them through the question tool. Do not make it up. If they are not there to answer, write
  no README and say so.
- If there is one, do not rewrite it. If it does not say what the project wants
  to find out, propose a paragraph for its top and add it when the user agrees.
