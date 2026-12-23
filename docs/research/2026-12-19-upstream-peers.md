# Upstream and peers since 2026-12-14

**Question**

What changed between 2026-12-14 and 2026-12-19 upstream, in the projects research-skills 0.3.0 borrows from, and in new comparable skill sets? What is worth taking?

**What changed**

- **mpds/research-skills (upstream):** No change. The last commit is `aed43f9` (2026-12-14T20:13Z, "Add tip section to README"), and our fork already contains it. The last push was the same day, `main` is the only branch, and the only PR (#1) was closed on 2026-12-14. The last release is v0.2.0, so there is nothing to merge.
- **ARIS (wanshuiyin/Auto-claude-code-research-in-sleep):** 18 commits.
  - Notable: PR #532 / `b5929ac` (2026-12-14) adds a "research direction" checkpoint after experiments and before the automatic review. A reviewer compares the results against the strongest credible baseline and the original success criterion. It separates protocol, implementation or budget gaps from evidence that goes against the claim, and names the one comparison that would change the decision. The pipeline then chooses: go on to review, change approach a bounded number of times (MAX_PIVOTS, default 1), or stop.
  - Minor: `887cfeb` (2026-12-15) fixes DOI extraction in `tools/citation_source_precheck.py`. PR #530 (2026-12-15) adds an opt-in WebRouter web search. PR #536 adds a README link only.
- **hyperresearch:** No commits since 2026-12-14. Last push 2026-12-08, last release v0.13.3 (2026-11-16). Only the default branch was checked [verify].
- **paper2code:** No change (last push 2026-11-09).
- **open_deep_research:** No change (last push 2026-08-10).
- **PaperBanana (dwzhu-pku/PaperBanana):** No change. The last commit is `b6291c9` (2026-12-10).
- **task-observer (rebelytics/one-skill-to-rule-them-all):** Releases v3.15.0 (2026-12-14) through 3.15.4 (`bf58cb1`, 2026-12-18). `evals/` has not changed since 2026-12-04, so the base of our skill-evals design still holds. v3.15.0 adds one idea we might use: when a launcher sets a child role, the helper scripts become query-only, so a child run writes nothing.
- **K-Dense scientific-agent-skills:** No change. The only commit is `157fc7b`, the same commit we pinned.
- **dembrandt:** v0.48.0 and v0.49.0. Relevant: PR #354 (2026-12-15) adds `check_tokens`. It lists rendered values that match no token, gives the nearest token for each, and reports a kind with no tokens as "not checked" rather than as violations.
- **gemini beamerposter:** No change. Last push 2026-11-04 is our pinned commit `8a8d4d4`.

**New comparable projects**

GitHub only, repos created from 2026-12-01. No wider web search was run [verify].

- **muxuuu/paper-idea-arena** (MIT, last commit 2026-12-14): mixes the user's idea with 4 verified published papers and has 3 blind judges rank all 5. Preferably the judges come from 3 different model families: `judge_bridge.py` finds installed `codex`, `claude` and `gemini` CLIs and runs each in a fresh temporary folder. With only one host, it falls back to repeated rounds on one model and says so.
- **Felipsgami/Rigorous-Research** (MIT, 2026-12-13): a deep-research skill. Its benchmark starts from a small correct study, which must pass the gate with no false alarm. It then plants one known error at a time, and the gate must fail on the right check (21 of 21 caught, `bench/run_bench.py`). It also requires sources in the topic's language of origin.
- **HKUST-KnowComp/MLEvolver** (MIT, arXiv 2611.28244): a study of autoresearch harnesses. It deletes a lesson after 20 consecutive skips ("deletion"), and keeps a short digest of each attempt that the agent can reopen in full ("folding").
- **Hytam-Tech/orca-scribe** and **whiteMo0623/MethodDraw** (both MIT): writing and editable PowerPoint method figures. Both overlap with what we already have.

**Licence**

- MIT: ARIS, paper-idea-arena, Rigorous-Research, MLEvolver, dembrandt.
- CC BY 4.0: task-observer. Use the design only, with attribution, as we already do.

Each repo's licence comes from the GitHub API and its LICENSE file. Anything we take should be re-implemented or credited in a NOTICE, as we already do.

**What we could take**

1. **Direction checkpoint (from ARIS #532).** A review kind `direction`, required before the `reporting` phase. A fresh reviewer gets the plan's objective, the results and the strongest baseline. It reports contribution, comparability, which gaps are contrary evidence and which are protocol, implementation or budget gaps, and one deciding comparison. Changes of approach are capped at 1 and recorded as an ADR. Effort M. Risk low to medium: one more gate slows each experiment.
2. **Seeded-error benchmark (from Rigorous-Research).** Fixture projects for `check_experiment.py`, `claimcheck.py`, `paper.py check`, `latexlog.py` and `citations.py`. The clean fixture must pass; each planted error must fail on its named check. Effort M. Risk low: it touches tests only.
3. **Cross-model judge bridge (from paper-idea-arena).** For `brainstorm`'s tournament and `review`: detect installed CLIs, run each judge in an empty temporary folder, and record the isolation level each judge actually had. Effort M to L. Risk medium: it runs external CLIs with the user's credentials and costs money.
4. **"Not checked" instead of violations (from dembrandt #354).** In `voice.py extract --against` and `figcritic.py`, a kind the profile does not define is reported as not checked, and each mismatch shows the nearest profile value. Effort S. Risk low.
5. **Query-only child role (from task-observer v3.15.0).** An environment flag that makes harness scripts refuse to write when a fresh reviewer or grader runs them. Effort S. Risk low.
6. **Lesson pruning (from MLEvolver).** Count how often `experiment` and `brainstorm` read a `LESSONS.md` entry without applying it, and propose retiring it after N skips. Effort M. Risk medium: tracking whether a lesson was applied is unreliable.

**Verdict**

There is nothing upstream to merge. Most borrowed projects did not change; only ARIS's direction checkpoint is worth adopting. Do item 2 first (cheap, and it tests the gates we already have), then item 1, then items 4 and 5. Leave item 3 until we decide whether the skills may call other agents' CLIs. Leave item 6 as an idea.

**Sources** (all opened 2026-12-19, through the GitHub API)

- https://github.com/mpds/research-skills (commits, branches, pulls, releases)
- https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/commit/b5929ac, /pull/532, /pull/530, /pull/536, /commit/887cfeb, tools/citation_source_precheck.py
- https://github.com/jordan-gibbs/hyperresearch (commits, releases)
- https://github.com/PrathamLearnsToCode/paper2code
- https://github.com/langchain-ai/open_deep_research
- https://github.com/dwzhu-pku/PaperBanana (commits)
- https://github.com/rebelytics/one-skill-to-rule-them-all/releases/tag/v3.15.0, /commit/bf58cb1, /commit/ae1db81
- https://github.com/K-Dense-AI/scientific-agent-skills (commits)
- https://github.com/dembrandt/dembrandt/pull/354, /pull/359
- https://github.com/anishathalye/gemini
- https://github.com/muxuuu/paper-idea-arena (README, LICENSE)
- https://github.com/Felipsgami/Rigorous-Research (README, LICENSE)
- https://github.com/HKUST-KnowComp/MLEvolver (README, LICENSE)
- https://github.com/Hytam-Tech/orca-scribe, https://github.com/whiteMo0623/MethodDraw (README)
- This repository: `CHANGELOG.md`, `skills/*/NOTICE`, `skills/*/vendor/*/NOTICE`.
