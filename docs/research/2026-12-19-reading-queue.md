# Research-later list and reading queue

**Question**
Should research-skills get a way to capture a topic, link or paper in one line now, triage it later (priority, why it matters, which question it serves), and pass it on to `ingest`, `literature` or `investigate`?

**What it is**
The tools found split the job into capture, a triage pass and a set of states.
- Readwise's `triage` skill goes through the inbox one document at a time. Each document gets a short pitch with "Why read" and "Why skip", then one of four actions: Read, Later, Archive, Something else. Other skills read a `reader_persona.md` file to tune the pitches. It needs Readwise's MCP server or CLI.
- The Zotero Reading List plugin adds a read-status column: New, To Read, In Progress, Read, Not Reading. It can label new items automatically and change the status when the PDF is opened.
- Paper Radar (MIT, MCP server and Claude skill) scores each paper against interests written in plain English, one probability per interest. It says itself that Claude's scores are self-reported and not calibrated.
- zotero-mcp (MIT) can add items by DOI, URL or BibTeX and manage tags and collections.
- Keshav's first pass is a known triage rule: title, abstract, introduction, headings and conclusions, 5-10 minutes, then decide whether to read further.

**Licence**
- Paper Radar: MIT.
- zotero-mcp: MIT.
- Zotero Reading List: GPL-3.0. Do not bundle it.
- readwise-skills: GitHub's API returns no licence file. Take the pattern only, not its text.

**What research-skills already has**
- `investigate` has a "Papers to read" table (columns key, title, why, decision). Decisions are limited to `ingest` or `skip` (`skills/harness/investigate.py:63-64`).
- Paper keys use `doi|arxiv|pmid|url:` (`skills/harness/searches.py:57`). Search records have their own decisions (`searches.py:56`).
- `ingest` refuses to write a note from an abstract and checks for an existing note with `list_notes.py` (`skills/ingest/SKILL.md`).
- `roadmap` keeps the question items that a queue entry would point to.
- There is no capture inbox and no deferred state anywhere. A paper or topic seen mid-session has no place to go.

**What we could take**
1. **Shared `literature/later.md`, one line per entry.** Format: `<date> <key or topic:slug> — <phrase>`. Keys reuse `searches.KEY`, extended with `topic:`. It is committed with `shared.py`, so every worktree sees it. Effort S. Risk low: it can turn into a dumping ground unless triage is run.
2. **Triage pass, one entry at a time** (Readwise pattern, written fresh). For each entry, a first-pass reading in Keshav's style gives a pitch and "why skip". The user sets priority (high, normal, low), why, the question it serves (a roadmap question or `none`) and the next step: `ingest`, `investigate`, `literature` (seed a search), `brainstorm` or `drop`. Every decision goes through the question tool, as in `roadmap`. Effort M. Risk medium: first-pass text could be mistaken for a note. Keep it out of `literature/notes/`.
3. **A `later` decision in "Papers to read"** that appends the row to the queue. Effort S. Risk: changes what `investigate.py check` accepts; existing reports still pass.
4. **Check for duplicates at capture** against `list_notes.py` and the search records. Effort S. Risk low.
5. **Rank against open roadmap questions** when the queue is long (Paper Radar's one-score-per-interest idea). Effort M. Risk: the scores are uncalibrated. Show them as a hint, not a decision.
6. **Zotero backend through zotero-mcp,** like the roadmap backends. Effort L. Risk: an external dependency and the user's library state. Defer it.

**Verdict**
Borrow the pattern. Build items 1-4 as a small native `later` skill. It only sorts and routes entries; `ingest`, `literature` and `investigate` keep doing all the reading and writing. Items 5-6 can wait for a need. [verify] Whether `roadmap`'s files backend could hold the queue instead of a new file; not tested.

**Sources** (all accessed 2026-12-19)
- https://github.com/readwiseio/readwise-skills: README (skill list, `reader_persona.md`, installs for Claude Code, Codex and OpenCode) and `skills/triage/SKILL.md` (one at a time, Why read and Why skip, Read/Later/Archive/Something else). The licence endpoint returned 404.
- https://github.com/Eliot5566/paper-radar: README (MIT, MCP server and plugin, one score per interest, screening mode, self-reported Claude scores).
- https://github.com/Dominic-DallOsto/zotero-reading-list: README (five default statuses, auto-label, status change on opening the PDF; GPL-3.0).
- https://github.com/54yyyu/zotero-mcp: README (MIT; adds items by DOI, URL or BibTeX; tags and collections; writes need Zotero 10+ or the web API).
- https://web.stanford.edu/class/ee384m/Handouts/HowtoReadPaper.pdf: Keshav, "How to Read a Paper" (first pass of 5-10 minutes, the five Cs, decide whether to read further).
- https://docs.readwise.io/reader/docs/organizing-content: tags and filtered views. It does not describe the Inbox/Later locations; [verify] Reader's official description of them.
