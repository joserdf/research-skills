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
folder. `patchlog.py` and `revisions.py` are the harness's:
`../harness/` beside this skill, or `.agents/skills/harness/` in a project.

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
3. **Keep the original.** Do not commit or stash the text; leave uncommitted
   changes in the file as they are. Copy the text as it is now to a temporary
   folder outside the project. `scripts/fidelity.py` and `patchlog.py`
   compare against it at the end. Then open the run in the text's record:
   `python3 revisions.py start <file>`. The record, `<file>.revise.md` beside
   the text, keeps every run's entries and what the user declined; `start`
   prints the declined entries of the earlier runs; save them for the
   reviewer. A text gets three runs: when `start` refuses a fourth, show the
   user what the earlier runs fixed and declined and ask whether another is
   worth it. Only when they ask for one, run it with `--more "<their
   words>"`.
4. **Review.** Have the text reviewed for problems, without rewriting it (see
   Review). Save the list unchanged in the temporary folder, and show it to
   the user. Show an entry with a recurs line beside the declined entry it
   names and the reason the user gave then.
5. **Choose.** Ask which problems to fix (see Choosing). Questions about
   meaning are asked one by one, never batched into "accept all".
6. **Apply, as patches.** First write the patch log of the accepted fixes:
   `python3 patchlog.py new <file> <original copy> <temporary folder>/patches.md
   --findings <saved list> --only <the chosen numbers>` (for a question, put
   the wording the user chose in its Fix line). Then apply them as Patches
   says, with the voice profile when the user chose it. Touch nothing else,
   not even what you would phrase differently.
7. **Check.** Run `python3 scripts/fidelity.py <original copy> <file>`. Undo
   every change it lists, unless the user approved that very change in step
   5. Read each hedge warning and restore any hedge whose strength changed.
   Then run `python3 patchlog.py check <log>` and fix what it lists. For each
   entry it lists as escalated, show the user the passage, the fix and why it
   needs more than a patch, and ask: rewrite that passage (then
   `rewritten: <their words>`), they rewrite it themselves (`rewritten: by
   the author`), or leave it (`dropped: <their words>`). Run it again until
   it passes. For a report, rebuild it with `experiment_report.py build`.
8. **Record the run.** Run `python3 revisions.py record <file> <saved list>
   <log>` (without a log when no fix was chosen). It writes each entry as
   fixed, declined with the user's words when the log dropped it, or open.
   For each open entry (not chosen in step 5, or skipped in the log), write
   `declined: <the user's reason>`, from their answer in step 5 where it
   gives one (for a group left out, `declined: <group> left out by the
   user`); ask them about the rest. Run `python3 revisions.py check <file>`
   until it passes. When the text is in git, commit the record alone:
   `git add <record>` and `git commit -m "Record revision <n> of <file>" --
   <record>`, leaving the text's own changes uncommitted.
9. **Show the result.** Show the diff (`git diff --word-diff` for a tracked
   file, otherwise `diff -u` against the copy), the patch log's counts
   (applied, rewritten, skipped and why, dropped), the problems left as they
   were, and the fidelity result. Delete the temporary folder.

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
- the declined entries that `revisions.py start` printed: what the user
  already declined in earlier runs, and why;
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
   recurs: run <r> #<n>: what is new   (only to list again a declined entry)
```

The reviewer lists a declined entry again only with new evidence: the
passage changed, or the problem now costs the reader more than when it was
declined. `revisions.py check` refuses a recurs line that names nothing
declined or says nothing new.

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

## Patches

A revision patches the text; it never writes it again. The hyperresearch
project's patcher showed the pattern (see Credits).

- Each fix is one edit that replaces a passage of a sentence or two with its
  new wording. Never write the whole file anew, never run a script over it
  (`sed`, a formatter), and never reflow lines a fix does not touch.
- Apply critical entries first, then major, then minor, in the log's order.
  Two entries that make the same fix are applied once; the other is
  `skipped: same fix as <n>`.
- A fix that needs more than a patch (rewriting a paragraph or a section,
  moving material, a change of structure) is not applied: mark it
  `escalated: <why>`. The user decides it in step 7.
- When the user accepted a narrower claim, narrow the sentence that makes it;
  do not add a caveat somewhere else.
- Keep the structure: headings, environments, labels, lists and their
  markup stay as they are.
- Fill each Status as you go: `applied`, `escalated: <why>`, or `skipped:
  <why>` (never for a critical entry). Never leave one empty.

Where you can start a subagent whose tools you choose, give the fixes to a
fresh one that may only read files and edit them (in Claude Code, Read and
Edit; no Write, no shell), with the log, the file and this section. Otherwise
apply them yourself with the same limits. Either way, `patchlog.py check`
measures every change against the original copy: a change that spans more
words than the log's cap (40 by default) fails, unless an entry the user
approved as `rewritten` quotes a passage inside it. An entry marked applied
whose quoted passage is still in the file fails too.

## Used by the experiment-report skill

The `experiment-report` skill runs this review as part of its Check, with a reviewer that
also checks the writing rules and the numbers, and then applies the chosen
fixes through steps 5 to 7 and 9 above, with the patch log at
`report/review.patches.md`. The `review` skill applies the accepted findings
of a report, paper, poster or talk review the same way, with its log beside the
review, and keeps what the user declined in its own ledger. The rules here
hold there as well. The record of steps 3 and 8 (`revisions.py`) is for a
revision the user asks for.

## Credits

The patch rules follow the patcher of hyperresearch
(https://github.com/jordan-gibbs/hyperresearch, MIT): a reviser that may
only read and edit, revises surgically and never regenerates, caps the size
of each change, escalates what needs a rewrite, and fills a patch log in
which no critical finding is skipped silently. Only the pattern is followed;
no code was copied.
