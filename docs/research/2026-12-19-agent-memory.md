# Agent memory across sessions: Hindsight and alternatives

**Question.** How do Hindsight and the main alternatives store, recall and forget memory? What would research-skills gain over plain-file `STATE.md`/`LESSONS.md`, and what is the smallest useful addition?

**What it is.**
- **Hindsight.** The repo is hindsightai/hindsight; vectorize-io/hindsight redirects to it. `retain` uses an LLM to pull facts, entities and time out of the input. `recall` runs four searches at once (vector, BM25, graph, time range) and reranks the results. `reflect` reasons over the stored memory. In the background it merges facts into "observations", each with quoted evidence and a proof count; these are refined, not overwritten. Memory is append-only. To forget, you edit or invalidate a fact; an invalidated fact stays for audit and can be restored. It needs PostgreSQL+pgvector (an embedded pg0 option exists) and an LLM key. It also ships a coding-agents package that builds a per-repo bank from git history and past sessions. Evidence: the paper reports LongMemEval 91.4% and LoCoMo 89.61%. These are conversational benchmarks, not research workflows. The README says the results were reproduced by Virginia Tech [verify].
- **Mem0.** A vector store with entity linking and hybrid search. Its v3 extraction only adds memories, never updates or deletes them. Runs as a library, a Docker server or a cloud service. Its LoCoMo 92.5 comes from the managed platform, which has "proprietary optimizations" not in the open-source code.
- **Zep/Graphiti.** A temporal knowledge graph. Facts carry validity windows and are invalidated, not deleted. Needs Neo4j, FalkorDB, Neptune or embedded Relate. DMR 94.8% vs MemGPT's 93.4%.
- **Letta (MemGPT).** The agent rewrites its own memory blocks. Letta Code tracks memory in git ("MemFS"). Runs as `letta server` or on Letta Cloud.
- **Claude Code auto memory.** A `MEMORY.md` index (first 200 lines/25 KB loaded at start) plus topic files read on demand, with a `modified` timestamp. Stored under `~/.claude/projects`, not in the repo. Entries are dropped only by edits.
- **Anthropic memory tool.** A client-side `/memories` file directory; your app supplies the storage.

**Licence.** Hindsight MIT; Mem0, Letta, Letta Code and Graphiti Apache-2.0. All are compatible with an MIT project. Claude Code and the memory tool are products, not code we could reuse.

**What research-skills already has.**
- Git-tracked `STATE.md` with append-only history.
- ADRs.
- Numbered `LESSONS.md` entries, each with an "Applies when" line. A lesson is retired with its reason and never deleted (`skills/retro/SKILL.md:45-56`, `skills/harness/setup/agents-block.md:258-266`). Hindsight's "invalidate" and Graphiti's validity windows do the same thing.
- `experiment` and `brainstorm` read the active lessons through `retro.py lessons`.

Gaps:
1. Lessons are captured only at a retro, so corrections made mid-experiment wait until the end.
2. A retro that confirms a lesson "adds nothing", so there is no count of how often a lesson held.
3. There is no search across closed experiments' `STATE.md`/`NOTES.md`.

**What we could take.**
1. **Evidence on lessons** (S, low risk). Add `Confirmed by: E3, E7` and `Last checked: <date>`, written by the retro, following Hindsight's proof count and Claude Code's `modified`. `retro.py lessons` sorts by count.
2. **Mid-experiment lesson candidates** (S, low risk). A `Candidate lessons` list in `STATE.md` that the retro promotes or drops, so the user still approves every lesson.
3. **Searching past experiments** (M, medium risk). `retro.py recall <terms>` does BM25/grep over closed experiments' STATE, RETRO and ADRs. Plain files, no new dependency; ranking quality is the risk.
4. **Stale-lesson check** (S, low risk). Flag lessons not checked in N experiments for review at the next retro.
5. **Optional Hindsight integration via MCP** (L, high risk). Adds a server, an LLM key and memory outside git. The automatic merging conflicts with the rule that the user approves each lesson.
6. **Claude Code auto memory side by side** (S, low risk). It already skips anything CLAUDE.md says, but it may duplicate `LESSONS.md` [verify]. Document that project knowledge goes to `LESSONS.md` and personal preferences go to auto memory.

**Verdict: borrow the pattern; do not adopt a memory server.** The vendor systems target chat personalisation at scale. Their benchmarks don't measure research workflows, and they add servers, LLM costs and memory outside git. The smallest useful addition is item 1 plus item 2: evidence counts on lessons and candidate lessons in `STATE.md`. Add item 3 once a project has more than about 10 closed experiments.

**Sources** (all opened 2026-12-19):
- https://github.com/hindsightai/hindsight — README: retain/recall/reflect, storage, MIT. GitHub API: 74,942 stars.
- `hindsight-docs/docs/developer/observations.mdx`, `api/memories.mdx`, `pages.mdx` in that repo — merging, invalidate/restore, pages written out as markdown.
- https://arxiv.org/abs/2512.12818 — Hindsight paper abstract.
- https://github.com/mem0ai/mem0 — README: v3 add-only extraction, benchmark caveat, Apache-2.0.
- https://arxiv.org/abs/2504.19413 — Mem0 paper abstract.
- https://github.com/getzep/graphiti — README: validity windows, supported graph databases.
- https://arxiv.org/abs/2501.13956 — Zep paper abstract (DMR 94.8%).
- https://github.com/letta-ai/letta and https://github.com/letta-ai/letta-code — READMEs: MemFS in git, server.
- https://arxiv.org/abs/2310.08560 — MemGPT paper abstract.
- https://code.claude.com/docs/en/memory — Claude Code auto memory.
- https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool — memory tool, client-side.
