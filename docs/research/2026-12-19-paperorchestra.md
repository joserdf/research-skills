# PaperOrchestra

**Question.** What is PaperOrchestra? How does its pipeline work, what did its evaluation show, what licence does it carry, and what does it do that our `paper` skill does not?

**What it is.** It is a Google Cloud AI Research system (Song, Song, Pfister, Yoon; arXiv 2604.05018, April 2026). It turns "pre-writing materials" into a LaTeX paper and PDF without a human in the loop. The inputs are an idea summary, an experimental log, the venue's LaTeX template and guidelines, and optional figures. It runs five agents, and steps 2 and 3 run in parallel:
1. **Outline** writes a JSON outline. It holds a visualization plan, a search strategy (macro context for the Introduction, method clusters for Related Work), section bullets, and "citation hints" for every baseline, dataset and metric used.
2. **Plotting** uses PaperBanana: a VLM critic judges each rendered figure and it is redrawn until the critic is satisfied.
3. **Literature** finds candidates with search-grounded Gemini Flash (10 workers). Each candidate must match a Semantic Scholar record by fuzzy title (Levenshtein ratio 0.7, plus a bonus when the year matches). Candidates without an abstract or published after the venue's cutoff are dropped. The survivors are deduplicated, the BibTeX is generated, and the Introduction and Related Work are drafted. The prompt requires that at least 90% of the pool is cited.
4. **Section writing** drafts the rest, building tables from the log.
5. **Refinement** uses AgentReview scores. A revision is kept only if the score rises, or ties with no net loss on the sub-axes. Otherwise it is reverted and the loop stops, after at most 3 rounds. Reviewer requests for new experiments are ignored, so no results get invented.

**Evaluation.** The benchmark is PaperWritingBench: 200 CVPR/ICLR 2025 papers, with the inputs reverse-engineered from the published papers. Results reported by the authors:
- 11 human raters made 180 side-by-side judgments. PaperOrchestra beat the AI baselines by 50–68% on literature review and 14–38% overall, and tied or won 43% of literature-review comparisons against the real human papers.
- Simulated acceptance under ScholarPeer was 84%/81%, against 86%/94% for the human papers.
- It produced about 46–48 citations per paper. The baselines produced 9–14, and the human papers 59.
- One paper takes 60–70 LLM calls and about 40 minutes.

Weaknesses the authors report:
- LLM judges correlate poorly with humans on literature review: Pearson 0.09–0.28. They reward rigid structure.
- Refinement can water down technical detail.
- Foundational citations are sometimes missed.
- Only AI/ML venues were tested.

The dataset is not released yet [verify].

**Licence.**
- Code (google-research/paper-orchestra): Apache-2.0, which is compatible with MIT if we keep a NOTICE.
- Paper: CC BY 4.0.
- Ar9av/PaperOrchestra, a community port packaged as skills: MIT. Its skills were not read.

**What research-skills already has.** The `paper` skill covers most of this, with the user approving each step:
- 16 ordered steps.
- Numbers checked against the reports (`paper.py check`).
- Claim ceilings by evaluation type.
- Citations only from `ingest` notes, with BibTeX taken from doi.org.
- `figures` critic rounds, already credited to PaperBanana in the README.
- A sealed `review`, `revise` and the claim check.
- A venue checklist.
- `literature` searches at least two databases with recorded queries.

**What we could take.**
1. **Citation-hint check (S, low risk).** Add a step 0 outline that lists every baseline, dataset, metric and software the experiments' `PLAN.md` files name. `paper.py check` would flag each one with no `\cite`. This fixes the "missed foundational citations" failure.
2. **Search strategy per section (S, low risk).** Before steps 5–6, write macro queries (Introduction) and method-cluster queries (Discussion), then pass them to `literature`/`investigate`.
3. **Reviewer asks for new experiments → text only (S, low risk).** Add this as an explicit rule in `review` kind `paper`. Such findings become a limitation or future work, never a new claim.
4. **Revert on regression (M, medium risk).** After the patches of step 14, re-run the review panel. If scores drop, restore the pre-patch version. The risk is that it optimises for LLM graders, which the paper shows disagree with humans.
5. **Side-by-side evals for `skill-evals` (M, low risk).** Compare pairs of drafts in both orders, scoring win/tie/loss.
6. **Temporal cutoff on citations (S, low risk).** Only useful for reproduction or benchmark runs.

**Verdict: borrow the pattern.** Do not adopt the code. It is an autonomous Python pipeline tied to Gemini/OpenAI keys, and it writes from logs rather than from closed, reviewed experiments, which is the opposite of our design. Items 1–3 are cheap and fit the skill as it is. Skip the "cite 90% of the pool" rule: it encourages citation padding.

**Sources** (all accessed 2026-12-19)
- https://arxiv.org/abs/2604.05018: abstract, authors, CC BY 4.0, headline win margins.
- https://arxiv.org/html/2604.05018v2: §3–5 (task, pipeline, results, human evaluation, ablations), App. A–C (limitations, failure modes, cost), E.1, E.4–E.6 (models, cutoffs, citation check, anti-leakage prompt, rater agreement).
- https://github.com/google-research/paper-orchestra: README (CLI, agents, dataset not included) and LICENSE (Apache-2.0).
- https://github.com/Ar9av/PaperOrchestra: file list and LICENSE (MIT).
- This repository: `README.md`, `CHANGELOG.md`, `skills/paper/SKILL.md`.
