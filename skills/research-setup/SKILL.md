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
2. Run the setup script, with `--language en` or `--language pt` when the
   user chose one, and `--roadmap files`, `github` or `plane` when the user
   chose a backend:
   - where the skills are copied into the project:
     `python3 .agents/skills/harness/setup_project.py`;
   - where they are installed for the user, the script beside this skill's
     folder, with the project folder:
     `python3 <skills folder>/harness/setup_project.py --project .`, which first
     copies the harness into `.agents/skills/harness/` and then runs that copy.

   It makes the git repository if there is none, writes the rules for agents
   into `AGENTS.md` between two marker lines, adds the lines that `.gitignore`
   lacks, makes `.claude/skills` a link to `.agents/skills`, and records the
   language and the roadmap backend in `.agents/research.json`, and adds the
   stop gate (a Claude Code Stop hook that reminds the agent of open waves) to
   `.claude/settings.json`. It prints one line for each. If it refuses, tell the user what it said and stop. With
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
3. If it printed that `CLAUDE.md` does not bring `AGENTS.md` in, add the line
   `@AGENTS.md` at the end of `CLAUDE.md`. Without that line Claude Code does
   not read the rules.
4. Read `AGENTS.md` from the top, and work by it from here on. Where a rule
   outside the marker lines contradicts one between them, show the user both
   and ask which one holds (see Rules of the project).
5. See to the `README.md` of the project (see README).
6. Commit `.agents/`, `.claude/skills`, `.claude/settings.json`, `opencode.json`, `AGENTS.md`, `.gitignore`, and
   `README.md` and `CLAUDE.md` if you changed them. Commit nothing else that
   the project may hold uncommitted.
7. Tell the user in a few lines what was put in place. On an update, say what
   changed in the rules, from `git diff` of `AGENTS.md`.

Leave what the project already holds as it is. Experiments and literature
notes that were made before the setup are not converted.

## Rules of the project

The text between the two marker lines in `AGENTS.md` belongs to this skill. The
script replaces it on every update, so never edit it. The project's own rules
are the text outside the marker lines, and the script never changes them.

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
