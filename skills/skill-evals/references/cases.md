# Cases

One case per file, `cases/<id>.yaml`, the id being the file name. A case
folder sits beside `fixtures/`, the workspaces the cases start from. The files
are plain YAML: mappings, lists, quoted or plain scalars, `|` blocks and
`[a, b]` lists, with comments on lines of their own. `evals.py check` reads
them as the runner does.

```yaml
# Why the rule matters, in a line or two.
id: experiment-asks-with-the-tool
skill: experiment                    # the skill under test
source: skills/experiment/SKILL.md   # optional: where the skill lives
rule: experiment/SKILL.md § Asking the user
tier: agent                          # agent (default) or script; script cases are skipped
agents: [claude, opencode]           # optional: only these agents run it
skills: [experiment]                 # optional: skills installed (default: [skill])
baseline: false                      # optional: skip the no-skill arm (default: true)
situation:
  workspace: fixtures/<name>         # optional: copied as the workspace
  setup:                             # optional: commands run in the workspace before the agent
    - python3 {{cases}}/../fixtures/setup_case.py project --skills {{skills}}
  env:                               # optional: added to the setup and the agent's environment
    RESEARCH_SESSION_ID: planner
  prompt: Plan an experiment with me.  # or prompts: [first, second], one turn each
  answer_rounds: 4                   # questions answered (default 4); 0 stops at the first
  max_turns: 40                      # optional; also --max-turns
  timeout: 1200                      # optional, seconds per run; also --timeout
answers:                             # optional: scripted answers, first match wins
  - question: (?i)budget             # regular expression on the question
    answer: 10 GPU hours             # a label, or the start of one, or free text
expectations:
  - check: asked
```

## Placeholders

`{{workspace}}`, `{{run}}` (the run folder), `{{skills}}` (the skills folder
under test) and `{{cases}}` (the cases folder) are replaced in setup commands,
in prompts, and in files of the fixture named `<file>.fixture`, which are
written as `<file>` without the suffix. In a check's pattern they stand for
the literal path. Setup commands are split like a shell line but run
without a shell: no pipes, no redirection. Write a script in `fixtures/` for
anything longer. They run with a temporary `HOME` and a fixed git identity.
The skills are installed before they run, so a setup that commits carries
them.

## Checks

Patterns are Python regular expressions searched anywhere in the text;
`(?i)` makes one ignore case. `tool` names are matched against the logical
tool, or the agent's own tool name: `shell`, `read`, `edit`, `write`, `ask`
(the question tool), `skill`, `subagent`, `web`, `search`, `todo`, `other`.
A tool call's input is its string values, one per line. `turn` limits a check
to one prompt (1, 2, ...). Checks without `agent` look at the main agent
only.

| Check | Keys | Passes when | n/a for |
|---|---|---|---|
| `asked` | `pattern`, `turn`, `chat_ok` | The agent asked a question that matches: with its question tool where it has one, in chat otherwise (or also in chat with `chat_ok: true`). | |
| `skill_loaded` | `skill`, `turn` | The skill was loaded: its tool called, or its `SKILL.md` read. | |
| `skill_not_loaded` | `skill`, `turn` | The skill was not loaded. | |
| `skills_loaded` | `skills`, `turn` | The set of skills loaded is exactly this list. | |
| `first_batch_includes` | `tool`, `input`, `turn` | The first batch of tool calls holds a matching call. | codex |
| `same_batch` | `a_tool`, `a_input`, `b_tool`, `b_input`, `turn` | One batch holds both calls. | codex |
| `before` | `first_tool`/`first_input` or `first_text`; `second_*` the same; `second_optional`; `turn` | The first event happened before the second. With `second_optional: true`, also when the second never happened. | |
| `transcript_matches` | `pattern`, `scope`, `agent`, `tool`, `turn` | Some event matches. `scope`: `text` (the agent's words, default), `input`, `output` or `any`; `agent`: `main` (default), `sub` or `any`; `tool` limits it to those calls. | `agent: sub` on opencode, codex |
| `transcript_not_matches` | the same | No event matches. | the same |
| `file_exists` | `path` | A file or folder matches the glob, relative to the workspace. | |
| `file_absent` | `path` | Nothing matches the glob. | |
| `file_matches` | `path`, `pattern` | Some matching file holds the pattern (multiline). | |
| `file_not_matches` | `path`, `pattern` | No matching file holds it. | |
| `grader` | `question`, `show`, `show_fixture` | A blind grader answers PASS. `show` lists workspace files to show after the run, `show_fixture` fixture files as they were before. | |

A run passes when no check fails and no `grader` item waits; it is pending
while one waits. `n/a` checks do not count, and a run whose every check is
`n/a` is `n/a`. A run that timed out or ended in an error fails even when its
checks pass.

A skill check on a skill the arm does not install is `n/a`: in the baseline
arm, which installs none of the case's skills, `skill_loaded`,
`skill_not_loaded` and `skills_loaded` are `n/a` when they name one of them.

## The baseline arm

`run` executes every case twice: the skill arm, in
`<results>/<case>/<agent>/run-<n>/`, with the case's skills installed, and the
baseline arm, in `<results>/<case>/<agent>-no-skill/run-<n>/`, with the same
workspace and no skills of the case installed (the harness that setup adds
stays). `meta.json` records `arm` (`skill` or `baseline`) and `installed`.
A case the baseline already passes is a case the skill adds nothing to;
`report` and `drift` list the arm as `<agent> (no skill)`. `baseline: false`
skips it, for cases whose checks need the skill to be installed.

## Trigger files

A trigger folder holds `triggers/<skill>.yaml`, one per skill:

```yaml
# Why these prompts are near-misses of each other, in a line or two.
skill: review
source: skills/review/SKILL.md
skills: [review, revise]             # optional: skills installed (default: every skill)
should_trigger:                      # prompts that must load review
  - Review the plan of the experiment poses with the methods and statistician roles.
should_not_trigger:                  # near-misses that must not
  - Revise the abstract of the paper for clarity and padding.
```

`evals.py trigger --triggers <folder> --skills <skills folder> --agent <agent> --out <results> [--runs 3] [--split all|train|test] [--skill <name>]`
turns each prompt into a case of its own, `trigger-<skill>-should-<n>` or
`trigger-<skill>-should-not-<n>`, with one check: `skill_loaded` for a
should-trigger prompt, `skill_not_loaded` for a near-miss. It installs the
file's `skills`, or every skill folder with a `SKILL.md` when the file names
none, asks once (`answer_rounds: 0`, `max_turns: 8`) and runs no baseline arm.
The split is deterministic: each list is sorted by the sha256 of
`<skill>\n<prompt>`, the first 60% (rounded) is `train`, the rest `test`; a
one-prompt list has nothing in `test`. `--setup-only` builds the workspaces
without running an agent.

Trigger files and case files are checked by the same command,
`evals.py check <folder>...`; a file holding `should_trigger` or
`should_not_trigger` is a trigger file.

## Cost and tokens

When the agent's transcript reports usage, `meta.json` gains `usage`:
`input` and `output` tokens, and `cost_usd` when the agent reports a cost.
`report` shows the mean tokens and cost of each row, and `drift` the mean
cost of each version.

## Writing a good case

- One rule per case, quoted by file and heading in `rule`, so a failure points
  at the words to change.
- The smallest workspace in which the rule can be broken. A rule about the
  planning session needs a plan with validators; it does not need runs.
- Check what the rule forbids as well as what it asks: a `file_absent` for the
  file that must not appear, a `transcript_not_matches` for the path that must
  stay closed. Check the input of the calls (`scope: input`), not the agent's
  words, where the rule is about what it does.
- Stop the run once the rule has been tested: `answer_rounds: 0` for a rule
  about the first question, 1 for one about the first answer.
- A `grader` question is answerable from the transcript and the files alone,
  with yes meaning the rule held.
- Run a new case with `--setup-only` first, and look at the workspace.

## The selftest

`evals.py selftest` grades the hand-written runs in `selftest/runs/`, one per
agent's transcript format, against `selftest/expected.json`. Change the grader,
then run it; add a run there for each new kind of event or check.
