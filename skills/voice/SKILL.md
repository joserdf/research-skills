---
name: voice
description: Build or update the author's voice profile for one language (English or Portuguese) from an interview and samples of their own writing, so that the revise and report skills can write in that voice. Use when the user wants to set up, update or check their writing voice or style profile.
---

# The author's voice

A voice profile records how the author writes in one language: register,
sentences, words, how they hedge, punctuation, and what a revision must not
change. The `revise` and `report` skills ask, each time, whether to apply it.

Paths that start with `scripts/` or `assets/` are inside this skill's folder.

Every question to the user goes through the user-question tool:
`AskUserQuestion` in Claude Code, the question tool of other agents, plain chat
only when no such tool works. Put your recommended answer first. Never assume
an answer the user did not give.

## Where profiles live

One file per language, `en.md` or `pt.md`:

- global, for every project: `~/.config/research-skills/voice/` (under
  `$XDG_CONFIG_HOME` when it is set);
- per project, overriding the global one for that language:
  `.agents/voice/` at the project root, committed with the project.

`python3 scripts/voice.py find <lang>` prints the profile in use and where it
comes from. `python3 scripts/voice.py check <file>` lists what a profile
lacks.

## Steps

1. **Scope.** Ask for the language, and whether the profile is global or for
   this project only (recommended: global, unless the project has its own
   venue or co-authors whose style it follows). If a profile already exists
   there, read it and ask whether to refine it or start again.
2. **Samples.** Ask for texts the author wrote alone, in that language: papers,
   theses, reports, proposals, long e-mails. Two to five texts and a few
   thousand words in all are enough; ask for more when the samples are short
   or all of one kind. Ask the author to mark texts edited heavily by others
   or written with an AI tool, and leave those out. Read every sample in full.
   Samples are private: read them locally, never send them to an outside
   service, and quote only short passages in the profile.
3. **Draft from the samples.** Note what the samples show for each section of
   `assets/profile.md`, each point with the sample and a short quote it comes
   from. Note where the samples disagree with each other.
4. **Interview.** Ask what the samples cannot settle, in rounds through the
   question tool, a few questions at a time, each with the answer the samples
   suggest as the recommendation:
   - variety (American or British English; Brazilian or European Portuguese);
   - "we", "I" or impersonal voice, and when each;
   - how strongly they state results, and the hedges they prefer and avoid;
   - words and constructions they dislike in others' writing;
   - habits they want kept even where an editor would flag them;
   - where the samples disagree, which one is the voice they want.
5. **Write the profile.** Copy `assets/profile.md` to the chosen place and fill
   every section from the samples and the answers, saying for each point where
   it comes from. Leave `**Approved:** never`.
6. **Approve.** Show the profile and ask the user to approve it section by
   section; change what they reject and ask again. When every section is
   approved, set `**Approved:**` to today's date and run `voice.py check` on
   the file until it passes.
7. **Tell the user** where the profile is, that the project one overrides the
   global one, and that `revise` and `report` will ask before using it.

## Applying a profile

When another skill applies a profile, it:

- writes or revises within the profile: its register, its person, its words,
  its punctuation and its hedges;
- keeps every item under "Do not change", even where a catalog would flag it;
- never lets the profile override fidelity: numbers, citations, claims and the
  strength of each hedge stay as the evidence sets them, whatever the author's
  habit;
- never imitates the samples' content, only their manner.
