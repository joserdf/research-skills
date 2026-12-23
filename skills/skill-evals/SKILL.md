---
name: skill-evals
description: Test what agents do with a skill's text - run behaviour cases in Claude Code, opencode or codex, headless, several times each, grade the transcripts with assertions and a blind model, and compare pass rates between versions of the skills; lint a skills folder for broken frontmatter, names and file references. Use when the user wants to test, evaluate, benchmark or lint a skill, check that a rewording did not change behaviour, or write eval cases for their own skills.
---

# Skill evals

A skill's scripts have unit tests; its text does not. A rule such as "ask
through the question tool" or "never read the vault" holds only as long as
agents follow the words, and rewording a paragraph can change that with no
script changing. This skill runs **cases**: an agent starts in a small
workspace with the skill installed, gets a prompt, and its transcript and the
files it leaves are checked against what the rule says.

The runner is `scripts/evals.py`, in this skill's folder; it needs Python 3.6
or newer and nothing else, except that Claude runs go through the Claude Agent
SDK, which `uv` fetches into a cache on first use. Paths that start with
`references/` or `scripts/` are inside this skill's folder.

Every question to the user goes through the user-question tool
(`AskUserQuestion` in Claude Code), with a recommended answer first.

## Steps

0. **Lint the skills.** `python3 scripts/skill_lint.py <skills folder>`
   checks what needs no agent (see Lint below). Fix every `FAIL` before a
   run: a broken reference makes a run fail for a reason no case is about.
1. **Find the cases.** A case folder holds `cases/<id>.yaml` and the fixtures
   they use (see `references/cases.md`). A trigger folder holds
   `triggers/<skill>.yaml`: prompts that should load the skill and near-misses
   that should not, each a small case of its own. The research-skills
   repository keeps both under `evals/`; the user's cases for their own skills
   live wherever they like, outside the skills they test if those are installed
   copies. To write a case, take one rule, name the file and heading it comes
   from, and make the situation the smallest one in which an agent could break
   it. Prefer checks the transcript can settle; use a `grader` question only
   for what no pattern can judge.
2. **Check them.** `python3 scripts/evals.py check <cases> [<triggers>...]`.
   Fix every problem it lists. For a new case, `run ... --setup-only` builds
   its workspace without an agent, so the setup can be looked at before it
   costs a run.
3. **Agree on the run.** Ask which agents (`claude`, `opencode`, `codex`;
   `claude-cli` is `claude -p` with no question tool), how many runs per case
   (3 by default; agents vary, and one run says little), which model where it
   matters (opencode needs `--model`), and where the results go: a folder
   outside every repository, such as `~/skill-evals/<date>`. Say what it
   costs: each run is a full agent session, minutes long, on the user's own
   logins and quota, and every case runs twice (with and without its skills),
   so the cost is double that of the cases.
4. **Run.**
   `python3 scripts/evals.py run --cases <cases> --skills <skills folder> --agent <agent> --out <results> [--runs 3] [--case <id>]...`.
   For trigger prompts, `python3 scripts/evals.py trigger --triggers <triggers> --skills <skills folder> --agent <agent> --out <results> [--split train|test|all] [--skill <name>]`:
   each prompt runs with the skill's `skills` installed, or every skill when
   the file names none, and passes when the named skill loads, or when it
   stays unloaded for a near-miss. Run it in the background for long sets and
   tell the user when it is done. It grades as it ends and prints a table.
5. **Grade the open questions.** When it reports grader questions queued, run
   `python3 scripts/evals.py judge <results>` (a tool-less `claude -p`; or
   `--with opencode|codex`). The grader sees the transcript and the files
   with every path replaced, and never the agent's name or the skills'
   version. The user may decide an item instead:
   `evals.py verdict <results> <item> pass|fail --reason "..."`.
6. **Compare.** `python3 scripts/evals.py drift <old results> <new results>`
   puts the pass rates of two versions side by side and marks each
   REGRESSION, improved or same. `report` and `drift` show the mean seconds,
   tokens and cost of each row when the agent's transcript reports them.
7. **Tell the user** the pass rate per case and agent, each failing check with
   its reason (from `report` and each run's `grades.json`), and what in the
   skill's text the failures point to. A case that fails is a finding about
   the skill or about the case; never loosen a case to make it pass without
   saying so and why.

## What a run is

Each run is a fresh session, `<results>/<case>/<agent>/run-<n>/`:

- `workspace/`: the fixture after the run, with the skills under test in
  `.agents/skills/` (linked from `.claude/skills/` for Claude);
- `raw.jsonl` (what the agent printed), `events.jsonl` (the same, in one shape
  for every agent), `stderr.txt`, `meta.json` (agent, arm, the skills
  installed, model, the skills' commit and a hash of their files, seconds,
  status, usage when the transcript reports it), `grades.json`.

Every case runs twice: the skill arm above, and the baseline arm in
`<results>/<case>/<agent>-no-skill/run-<n>/`, the same workspace with the
case's skills not installed (the harness stays). It shows what the agent does
without the skill, so a case the baseline already passes is a case the skill
adds nothing to. A check that names a skill the arm does not install is `n/a`
there; the report lists the baseline as `<agent> (no skill)`. A case with
`baseline: false` skips the arm, and trigger cases always do. `trigger`
installs the skill's `skills`, or every skill when the file names none, and
runs no baseline arm.

When the agent asks a question, the runner answers it: with the case's scripted
answer when one matches, else the option marked recommended, else the first.
Claude gets the answer through its question tool. opencode and codex get it as
the next turn of the same session. `answer_rounds` caps how many questions get
answers; at the cap, the run stops.

## Isolation

- **Your setup stays out.** Claude runs load only the workspace's project
  settings and no MCP servers. opencode runs standalone, with a temporary
  home that holds only your provider settings and login. codex gets a
  temporary `CODEX_HOME` with only your login. Your own instructions, skills,
  agents and servers never enter a run, so a result says what the skill
  does, not what your setup adds.
- **Logins are copied, then deleted.** The copies live in a private temporary
  folder outside the results and are removed when the run ends. Claude's login
  is never copied; the SDK uses it in place.
- **The environment is filtered.** Only the variables a run needs pass (paths,
  locale, proxies, the agents' API keys), and the case's own `env` is added.
- **Shell commands are not confined.** Claude's edits and writes outside the
  workspace are refused, but a shell command can touch any file you can.
  opencode runs with `--auto` and codex with `--sandbox workspace-write`.
  Run cases you have read, from fixtures you trust. Agents also look around:
  a run may list folders beyond the workspace (data in other projects, the
  GPU), and what it finds there can change what it does, so results from
  two machines can differ.
- **Results never go into a repository** that holds the cases or the skills;
  `run` refuses such an `--out`. Do not commit them: they hold transcripts.

## Lint

`scripts/skill_lint.py` reads every subfolder with a `SKILL.md` and exits 1
on a failure:

- no frontmatter block; a `name` that is missing, not kebab-case, longer than
  64 characters or not the folder's name; a `description` that is missing,
  longer than 1024 characters or holds `<` or `>`;
- a path that the skill's Markdown names and that does not exist. A path in
  backticks or a link counts when it starts with `references/`, `scripts/`,
  `assets/` or another folder the skill has, or names a skill
  (`.agents/skills/harness/vault.py`). It resolves in the skill's own folder,
  or in the skill named last in its sentence ("the `experiment-report` skill's
  `references/writing.md`"); a `../` path may be relative to the file or to
  the skill's folder. Placeholders (`<name>`, `*`, `{}`) are not checked.

It warns, without failing, on a `SKILL.md` over 500 lines, a description that
does not say when to use the skill, an unknown frontmatter key, and a file
that nothing in the skills folder names (by its name, its folder, a pattern
such as `paper-<lang>.tex`, or a Python import). `vendor/` folders are
skipped. The research-skills test suite runs it on its own `skills/`.

## What a check can see

`skill_loaded`, `skill_not_loaded` and `skills_loaded` read what the agent
loaded: a call to its skill tool, or a read or shell command naming
`skills/<name>/SKILL.md`. A skill loaded through a subagent counts for Claude
and opencode, not codex, whose transcript shows nothing inside one.

The agents' headless transcripts differ. Claude shows tool batches, what its
subagents do, and calls to its question tool. opencode shows batches and its
question tool, but not inside subagents. codex shows none of the three. A
check that needs what an agent does not show is `n/a` for that agent and does
not count; `references/cases.md` lists which checks those are.

## Credits

The case format, the runner/grader split, the blind grader queue, the
drift table and the selftest of hand-written transcripts follow the
evaluation design of task-observer by rebelytics
(<https://github.com/rebelytics/one-skill-to-rule-them-all>, `evals/README.md`,
CC BY 4.0). Only the design is used; the text and code here are new, and
extend it to opencode and codex.

The lint rules for names and descriptions follow `quick_validate.py` of
Anthropic's skill-creator (<https://github.com/anthropics/skills>,
Apache-2.0), and the broken-reference and orphan checks follow
claude-skills-linter (<https://github.com/shinytoyrobots/claude-skills-linter>,
MIT). Only the rules are used; the code is new.
