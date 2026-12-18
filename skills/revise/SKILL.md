---
name: revise
description: Revise a text in English or Portuguese for clarity and for the patterns of generated or padded prose, without changing what it claims. A fresh reviewer lists the problems first, the user picks what to fix, and every number, citation, unit and hedge stays as it was. Use when the user asks to revise, edit, polish or "humanize" a text, a report, a section, a slide deck or a talk script, or to remove signs of AI writing.
---

# Revising a text

This skill makes a text clearer and removes the patterns of prose that was
generated or padded rather than written for a reader. It changes how the text
says things, never what it says. It works on LaTeX, Markdown and plain text,
in English and in Portuguese.

Paths that start with `scripts/` or `references/` are inside this skill's
folder.

Every question to the user goes through the user-question tool:
`AskUserQuestion` in Claude Code, the question tool of other agents, plain chat
only when no such tool works. Put your recommended answer first. Never assume
an answer the user did not give.

Do not promise that the revised text will pass an AI detector, and do not aim
for one. The goal is a text that a reader follows and that says no more and no
less than the evidence.

## Fidelity

A revision keeps, exactly:

- every number, with its unit, its precision and its decimal separator;
- every citation, reference and label key, and which sentence each one
  supports;
- equations, inline math, code, file names, link targets and direct
  quotations;
- every hedge and its strength: "suggests" stays "suggests", "pode" stays
  "pode";
- every claim, its scope and its conditions; no claim is added, merged into a
  broader one, or dropped;
- technical terms, even when repeated.

A fix that would change any of these is not a fix but a question for the user:
quote the passage, say what you think is wrong (an over-claiming verb, a claim
without evidence, a hedge that seems too weak for the data), and ask. A wrong
number or citation is a correction for the author to make from the source; this
skill does not make it.

## Steps

1. **Settle the scope.** Find the text: the file and the part of it the user
   named. If it is unclear which file, which sections, or whether the text is
   in English or Portuguese, ask. Read the whole text before reviewing any of
   it.
2. **Voice profile.** Look for the author's voice profile for the text's
   language: `.agents/voice/<lang>.md` in the project first, then
   `~/.config/research-skills/voice/<lang>.md` (`<lang>` is `en` or `pt`). If
   one exists, ask whether to apply it to this revision. Without one, revise
   to plain, neutral prose; the `voice` skill makes a profile. For a slide
   deck (a Beamer `.tex`) or a talk script, look for the slides voice
   `slides-<lang>.md` instead (`python3 <voice skill>/scripts/voice.py find
   slides-<lang>`): it sets the words per slide, the titles and the spoken
   register. In a Beamer file, revise only the text the audience reads or
   hears (frame titles, items, notes), never the LaTeX around it.
3. **Keep the original.** Do not commit or stash anything; leave uncommitted
   changes in the file as they are. Copy the text as it is now to a temporary file outside the
   project. `scripts/fidelity.py` compares against it at the end.
4. **Review.** Have the text reviewed for problems, without rewriting it (see
   Review). Show the user the list.
5. **Choose.** Ask which problems to fix (see Choosing). Questions about
   meaning are asked one by one, never batched into "accept all".
6. **Apply.** Apply only the accepted fixes, with the voice profile when the
   user chose it. Touch nothing else, not even what you would phrase
   differently.
7. **Check fidelity.** Run `python3 scripts/fidelity.py <original copy>
   <file>`. Undo every change it lists, unless the user approved that very
   change in step 5. Read each hedge warning and restore any hedge whose
   strength changed. For a report, rebuild it with `report.py build`.
8. **Show the result.** Show the diff (`git diff --word-diff` for a tracked
   file, otherwise `diff -u` against the copy), the number of fixes applied,
   the problems left as they were, and the fidelity result. Delete the
   temporary copy.

## Review

The review lists problems; it changes nothing. Give it to a fresh subagent
where you can start one, so that it reads the text as a reader would, without
this conversation. Give it:

- the path of the text and the part to review;
- `references/catalog-en.md`, and `references/catalog-pt.md` as well for a
  Portuguese text;
- the Fidelity section of this file;
- the voice profile, when the user chose to apply it, as a list of choices not
  to flag;
- the format below for its answer.

Where no subagent can be started, do the review yourself as a separate pass,
before any edit.

The answer is a numbered list, ordered by the cost to the reader (clarity
first), one entry per problem:

```
N. [pattern id] location (line or section)
   "quoted passage"
   problem: what is wrong, in one sentence
   fix: the proposed wording, or "question" when a fix would touch fidelity
```

A pattern that recurs is one entry with every location. A pattern seen once is
listed only when it costs the reader something. Nothing goes in the list
because the text "sounds generated": each entry names its pattern and its cost.

## Choosing

Show the list grouped by the catalog's sections (clarity, staging, rhythm,
inflation, formatting, leftovers, academic, and for Portuguese the P entries).
Then ask, through the question tool:

- which groups to apply as proposed (multiple choice, recommended: every group
  without questions);
- each "question" entry on its own, quoting the passage, with the options the
  reviewer saw and "leave as it is".

The user may also pick or drop single entries by number in their answer.
Apply nothing that was not chosen.

## Used by the report skill

The `report` skill runs this review as part of its Check, with a reviewer that
also checks the writing rules and the numbers, and then applies the chosen
fixes through steps 5 to 8 above. The rules here hold there as well.
