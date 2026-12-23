# Two repos to look at later: "openbot" and ponytail

**Question**
Which "openbot" did the maintainer mean, what is `DietrichGebert/ponytail`, and is either worth taking into research-skills?

**What it is**

- **openbot (name is ambiguous).** A GitHub search for "openbot" returns 25+ repos. Four matter:
  - `openbot-hub/openbot` (about 18k stars): a local desktop app (Electron) that runs "a team of AI agents on your computer". It drives Claude Code, Codex, OpenCode, Gemini and about ten other agents. Features include per-agent workspaces, crash-safe FIFO message queues, agent-to-agent messages, context monitoring with auto-compaction, and an MCP server. Its README warns that agents run with `danger-full-access` and `approvalPolicy: never`.
  - `CopilotKit/OpenBot` (about 16k stars): a self-hostable enterprise workspace for "AI coworkers", built on AG-UI and MCP. It has sign-in, tool permissions, approvals and audit.
  - `ob-f/OpenBot`: the Intel smartphone-robot project (README links "the Intel OpenBot"). It is robotics, not agents.
  - `meetopenbot/openbot`: a small personal-assistant project, last pushed 2026-07.
  - **Most likely meant: `openbot-hub/openbot`.** It drives the same three agents research-skills targets (Claude Code, opencode, codex), and its repo has `.agents/` and `skills-lock.json`. Runner-up: CopilotKit's. Neither repo is about research workflows. [verify with the maintainer]
- **ponytail.** A prompt-only skill that makes coding agents do "the smallest complete change". It is packaged for about 20 agents (Claude Code and Codex plugins, AGENTS.md, opencode). What it contains:
  - **Core prompt** (`skills/ponytail/SKILL.md`): a "ladder" of options in order (does it need to exist, already in the codebase, stdlib, installed dependency, one line, minimum code). It never cuts validation, security or accessibility, and it requires one small test for non-trivial logic. Every reply ends with "what you skipped or did not check, and any risk".
  - **Commands:** `/ponytail-review`, `/ponytail-audit`, and `/ponytail-task-to-pr`. task-to-pr works in a worktree and opens a PR. Then a fresh reviewer per round, up to 10 rounds, and rejected findings go to the next reviewer with the reason. After round 10 it asks the user.
  - **"Band":** a Claude Code status band with cost, tokens and time, plus a local dashboard.
  - **Benchmark:** headless Claude Code, the same agent with and without the skill, 39 tasks × 5 runs. It claims −53% code, −26% cost and 97% hidden checks passed. These are the vendor's own numbers. [verify independently]

**Licence**
- ponytail: MIT (repo metadata, README badge, SKILL.md front matter).
- `openbot-hub/openbot`: PolyForm Noncommercial 1.0.0 (LICENSE file opened). Its code cannot be copied into MIT research-skills; ideas only.
- `CopilotKit/OpenBot` and `ob-f/OpenBot`: MIT. CopilotKit's "Intelligence" part is licensed separately.

**What research-skills already has**
- Fresh blind reviewer panels (`review`, `revise`).
- Figure and poster critics that run in rounds "until no finding is open".
- `skill-evals`: headless behaviour cases in claude/opencode/codex with a blind grader, comparing pass rates between versions.
- Worktrees plus `claim.py` and `sync_worktree.py`.
- `wave_queue.py` (parallel cap, out-of-memory retries).
- A Stop hook, and blocker counts that escalate to the user after four attempts.

Sources: `README.md` lines 52-114 and `CHANGELOG.md` [0.3.0].

**What we could take**
1. **Ledger of rejected findings with reasons**, handed to the next fresh reviewer or critic so the same finding does not come back; plus a fixed round cap, then ask the user. Applies to `review`, `figures` and `poster`. Effort S. Risk low.
2. **No-skill baseline in `skill-evals`**, with cost, tokens and time recorded next to pass rate. Today it only compares versions of a skill. Effort M. Risk low (costs more agent time).
3. **Fixed end-of-reply footer** ("not checked / skipped / risks") for `execute` and `report` turns. Effort S. Risk low, though it may duplicate claim check.
4. **Session cost band.** Effort L. Risk medium: it needs Claude Code 2.1.290 or later, does not show in `claude -p`, and is Claude-only.
5. **From `openbot-hub/openbot`, the idea only (no code, licence):** a context monitor that compacts before long `execute` sessions run out of window. Effort M. Risk medium.

**Verdict**
- ponytail: borrow pattern (items 1–3). Do not adopt the skill itself: it targets coding, not research.
- `openbot-hub/openbot`: skip. It is a desktop multi-agent runtime under a noncommercial licence, at most an idea source.
- `CopilotKit/OpenBot`: skip. It is enterprise coworker infrastructure.
- `ob-f/OpenBot` (Intel robot): skip, not relevant.

**Sources** (all accessed 2026-12-19, through the GitHub API with `gh api` / `gh search repos`)
- https://github.com/DietrichGebert/ponytail: repo metadata (MIT; topics include agent-skills and claude-code-plugin), README (ladder, commands, task-to-pr, band, benchmark claims).
- https://github.com/DietrichGebert/ponytail/blob/main/skills/ponytail/SKILL.md: core prompt and end-of-reply rule.
- https://github.com/DietrichGebert/ponytail/blob/main/benchmarks/README.md: benchmark method and numbers.
- https://github.com/search?q=openbot&type=repositories: list of candidate repos.
- https://github.com/openbot-hub/openbot: README (agents supported, queues, full-access warning) and LICENSE (PolyForm Noncommercial 1.0.0).
- https://github.com/CopilotKit/OpenBot: README (AG-UI/MCP workspace, approvals and audit, MIT, Intelligence licensed separately).
- https://github.com/ob-f/OpenBot: metadata and README (smartphone robots, Intel link, MIT).
- https://github.com/meetopenbot/openbot: metadata only (personal assistant, MIT).
- This repository: `README.md`, `CHANGELOG.md`.
