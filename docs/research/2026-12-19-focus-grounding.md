# Anti-ADHD and anti-hallucination skills for agents

**Question:** Which existing skills, plugins and papers help an agent stay on one task (parking side ideas, settling which reading of a request was meant) and keep its output grounded? How do they compare with research-skills 0.3.0, and what should we take?

**What it is**

*Part 1, staying on one task.*
- GSD (`gsd-build/get-shit-done`) has the most complete pattern. Its `discuss-phase` has a `<scope_guardrail>` with one test: "Does this clarify how we implement what's already in the phase, or does it add a new capability?" A new capability goes to "Deferred Ideas", with the rule "Don't lose it, don't act on it". `/gsd:capture` has five destinations: todo, note, backlog "parking lot" (numbered 999.x), seed with trigger conditions, and list. At the next discussion, pending todos are matched against the phase and either folded in or left deferred.
- `adhd-claude-skill` makes you write a one-sentence outcome before the work. It has three strictness levels: super-strict refuses and parks, mid asks "park or escalate?", loose does it but logs the drift. `/adhd done` offers a parked item as the next outcome.
- Anthropic's long-running harness post says "work on only one feature at a time" was "critical to addressing the agent's tendency to do too much at once". It keeps a JSON feature list where the agent may only change `passes`.
- superpowers `brainstorming` says what it takes the request to be for ("I think ..."). It asks the one question that would most change what gets built. A way the request could go further is "a note: one line, and their scope stands".
- Hooks: `demo-claude-code-scope-guard` is a PreToolUse hook that denies edits outside allowed paths and pins files by checksum. `surgical-coder` scores a git diff 0–100 for scope creep.
- Papers: Arike et al. (arXiv:2505.02709) found that every model drifts from its goal to some degree, and more as context grows. "Ask or Assume?" (arXiv:2603.26233) separates the check for an underspecified request from the execution and reaches 69.40% resolve on underspecified SWE-bench.

*Part 2, grounding.*
- CoVe: draft, plan verification questions, answer them independently, then revise.
- FActScore and SAFE split the text into atomic facts and check each one against a knowledge source (SAFE uses Google Search).
- SelfCheckGPT treats facts that disagree across samples as likely hallucinations.
- MiniCheck is a small grounding checker, GPT-4-level at 400x lower cost.
- Anthropic's guidance: allow "I don't know", quote first, retract any claim without a supporting quote and mark it `[]`, and best-of-N.
- SE-CoVe (a Claude Code plugin) runs a verifier that never sees the draft.

**Licence:** GSD, superpowers, scope-guard, surgical-coder, SE-CoVe, FActScore and SelfCheckGPT are MIT. adhd-claude-skill shows MIT in the GitHub API [verify LICENSE file]. SAFE code is Apache-2.0 and its other materials CC BY 4.0. MiniCheck is Apache-2.0 [verify model weights licence]. Anthropic docs: borrow the pattern only. arXiv papers: licence not checked [verify].

**What research-skills already has**
- The grilling interview settles which reading was meant. ADRs record decisions.
- `PLAN.md` has "Out of scope". `STATE.md` has Next step, Blockers with attempt counts, Pending decisions and History.
- The Stop hook reminds once about open waves. `brainstorm` and `roadmap` hold questions.
- `claimcheck.py` pairs every sentence that cites a note, checks its numbers by script, and leaves the verdict to a fresh agent. `fence.py` fences outside text. `[uncertain: why]` marks are surfaced. Reviews are sealed.

Our claim check is stricter than FActScore/SAFE on cited text: it checks against the cited note, not just "the web". It also blocks the final PDF. Gaps:
- No parking place. No section of `STATE.md` holds a side idea.
- Uncited factual sentences are never checked.
- The verdict agent sees the sentence it judges, which risks anchoring (CoVe's "independently").
- No consistency check for the Q&A that `investigate` writes.

**What we could take**
1. **Parked ideas in `STATE.md`.** Add a "Parked" list (idea, date, origin). The execute and experiment skills get GSD's how-versus-new-capability test. `retro` routes each item to roadmap, brainstorm, or drop. Effort S, low risk.
2. **Stop hook nudge.** Remind once when a turn edited files outside the experiment and nothing was parked. Effort S, risk of false nudges.
3. **PreToolUse scope hook (opt-in).** Deny writes outside the active experiment and shared files. Effort M, risk of blocking legitimate shared writes; needs an allow list from `shared.py`.
4. **Uncited-fact flag in `claimcheck.py`.** Flag report or paper sentences that hold a number or a named finding but no citation, in FActScore style. Effort M, risk of noise; start with warnings only.
5. **Factored verdicts.** Give the verifier the note and a question derived from the sentence, then compare (CoVe). Effort M, risk of about 2x agent cost.
6. **Retract-and-mark convention.** When `revise` drops an unsupported claim, leave `[removed: unsupported]` in its place. Effort S, low risk.
7. **Best-of-N or MiniCheck pre-screen for `investigate`.** Effort L, high cost or a model dependency. Skip for now.

**Verdict:** Borrow patterns, adopt nothing whole.
- Do now: 1, 6 and the guardrail text.
- Pilot: 4 and 5, measured with skill-evals.
- Make 3 an option.
- Skip 7 and surgical-coder's diff score, which targets code rather than experiments.

**Sources** (all accessed 2026-12-19)
- https://github.com/gsd-build/get-shit-done (`workflows/discuss-phase.md`, `add-backlog.md`, `add-todo.md`)
- https://github.com/protoconf/protoconf/blob/HEAD/.cursor/skills/gsd-capture/SKILL.md (a copy of `gsd-capture`)
- https://github.com/Leonw98/adhd-claude-skill
- https://github.com/obra/superpowers (`skills/brainstorming`, `skills/verification-before-completion`)
- https://github.com/chuck-quypto/demo-claude-code-scope-guard
- https://github.com/milad-ahmd/surgical-coder
- https://github.com/vertti/se-cove-claude-plugin
- https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents
- https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/reduce-hallucinations
- https://code.claude.com/docs/en/hooks
- arXiv abstracts: https://arxiv.org/abs/2505.02709, https://arxiv.org/abs/2603.26233, https://arxiv.org/abs/2309.11495, https://arxiv.org/abs/2305.14251, https://arxiv.org/abs/2403.18802, https://arxiv.org/abs/2303.08896, https://arxiv.org/abs/2404.10774
- Repo licences: https://github.com/shmsw25/FActScore, https://github.com/potsawee/selfcheckgpt, https://github.com/google-deepmind/long-form-factuality, https://github.com/Liyan06/MiniCheck
- This repository: `README.md`, `CHANGELOG.md`, `skills/harness/claimcheck.py`, `skills/harness/stop_gate.py`, `skills/harness/experiment-template/STATE.md`.
