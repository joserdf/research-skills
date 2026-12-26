# Stylometry (faststylometry, Burrows' Delta) as a numeric voice check

**Question**
Can a stylometric distance show that text an agent revised or wrote still reads like the author? Which tool should we use, and where would the check run?

**What it is**
- faststylometry 1.0.15 (PyPI, uploaded 2025-07-21; repo last pushed 2026-11-16) computes classic Burrows' Delta. It picks the most frequent tokens of a training corpus (`vocab_size=50`), turns each author's token shares into z-scores *across authors*, and reports the mean absolute difference (`src/faststylometry/burrows_delta.py`, `calculate_burrows_delta`). `probability.py` fits a logistic regression on leave-one-out Delta values to output a probability.
- What it needs: Python `>=3.12,<=3.13.3`, plus numpy, pandas, scikit-learn and wget. The README admits a numpy pinning problem (issue #5). The training corpus must hold several authors, because the per-word standard deviation is taken across them.
- Language support: English only. The only tokenizer is `tokenise_remove_pronouns_en`. The default filter `^[a-z][a-z]+$` drops Portuguese function words. Tested against the regex: "a", "o", "e", "não", "é", "à" and "também" are all rejected. Portuguese would need our own tokenizer and pattern.
- How reliable on short texts:
  - Burrows (2002) calls Delta "comparatively accurate" above about 1,500 words. Below that, down to about 100 words, it only narrows the list of candidate authors. It "works least well" when the text's genre is not typical for the author.
  - Eder (2013/2015) puts the stable minimum at 2,500 words (Latin) to about 5,000 words (most languages, English included), whatever the method.
  - So a 500–2,000-word section is below the reliable range. No study of Delta on Portuguese was found [verify].
- Alternatives:
  - Cosine Delta: Evert et al. (2017) show that normalising the vectors (cosine) is what makes it better than classic Delta.
  - Function-word profiles.
  - Normalised compression distance (NCD; Cilibrasi & Vitányi 2005). It can be computed with stdlib zlib or lzma, but it is skewed by object size and compressor window (Cebrián et al. 2005).
  - PAN 2023 authorship-verification baselines: cosine on TF-IDF character 4-grams, and PPM cross-entropy with logistic regression, scored by AUC/c@1/Brier.
  - The Impostors method (Koppel & Winter 2014) tests the author against a background set of other writers.
- Caveats from LLM studies:
  - GPT detectors misclassify non-native English writing (Liang et al. 2023).
  - Matching an author's style and being detectable as LLM text are separate things (arXiv 2509.24930).
  - LLMs imitate structured genres better than informal ones (arXiv 2509.14543).
  - In short: a distance close to the author's does not mean the text is free of LLM traits, and a far one does not mean it reads as AI.

**Licence**
MIT (© 2023 Fast Data Science), confirmed on PyPI and GitHub. Compatible with ours.

**What research-skills already has**
- `skills/voice/scripts/prose_stats.py:195` (`measure`) produces descriptive rates with no distance or threshold. It already has stopword sets for en/pt (`:43`) and hedge lists (`:62`). The CLI entry is `voice.py:660`.
- `skills/revise/SKILL.md:78` already runs a fidelity check (`fidelity.py`). Patches are capped at 40 words (`:162`), so a revision barely moves function-word frequencies, and Delta would show almost nothing there.
- `skills/skill-evals` grades agent transcripts with assertions and a blind grader. It has no numeric style metric.

**What we could take**
1. **`voice.py measure --against <samples>`**: Cosine Delta written in stdlib only (about 80 lines), over the most frequent words or the existing STOPWORDS sets. Effort M. Risk medium: users may read the number as proof.
2. **Calibration against the author's own spread**: cut the samples into ~1,000-word chunks and compute leave-one-out distances. Report where the agent text falls in that distribution (for example above the 95th percentile), next to a generic baseline (a neutral agent rewrite as the impostor). Effort M. Risk medium: with only 2–5 samples the spread is noisy.
3. **Minimum length guard**: refuse or flag anything under about 2,500 words (Eder). Score whole documents, not sections. Effort S. Risk low.
4. **NCD (stdlib lzma) as a second signal**: keep each input under the compressor window. Effort S. Risk medium (size skew).
5. **Advisory check in report/paper**: compare the whole draft with the samples before and after writing. Show the number; never block on it. Effort S. Risk low if the wording is careful.
6. **skill-evals**: record the distance as a metric in `grades.json`, not as a pass/fail gate. Effort M. Risk high if used as a gate, because the runs are noisy.

Skip the faststylometry dependency itself and its `predict_proba`. Both need a multi-author reference corpus, which we cannot ship for pt [verify licensing of any corpus we would ship].

**Verdict**
Borrow the pattern; do not adopt the package. Write Cosine Delta (and optionally NCD) in stdlib inside `voice measure`. Calibrate it on the author's own chunks, use it only on long texts, and label it a drift signal. A low distance says function words match. It does not say the register, hedges or claims are the author's; the profile and `fidelity.py` keep owning those. Adding it to revise has little value.

**Sources** (all accessed 2026-12-19)
- https://pypi.org/pypi/faststylometry/json: version, MIT, Python `>=3.12,<=3.13.3`, dependencies.
- https://github.com/fastdatascience/faststylometry: README, `src/faststylometry/{burrows_delta,en,probability,corpus}.py`, read via the GitHub API.
- https://api.openalex.org/works/doi:10.1093/llc/17.3.267: Burrows 2002 abstract (1,500 words, genre caveat).
- https://api.openalex.org/works/doi:10.1093/llc/fqt066: Eder, "Does size matter?" abstract (2,500–5,000 words).
- https://api.openalex.org/works/doi:10.1093/llc/fqx023: Evert et al. 2017 abstract (vector normalisation).
- https://pan.webis.de/clef23/pan23-web/author-identification.html: PAN 2023 baselines and metrics.
- OpenAlex search for Koppel & Winter 2014 ("Determining if two documents are written by the same author"): abstract (Impostors).
- OpenAlex search for Cilibrasi & Vitányi 2005 ("Clustering by compression"): abstract; Cebrián et al. 2005 abstract (NCD pitfalls).
- https://export.arxiv.org/abs/2304.02819: Liang et al., detector bias.
- https://export.arxiv.org/api/query?id_list=2509.14543,2509.24930: LLM style-imitation abstracts.
- https://programminghistorian.org/en/lessons/introduction-to-stylometry-with-python: background on function words only.

Only the abstracts of the journal papers were read; the OUP full texts returned 403.

## Outcome (2026-12-25)

Built as Burrows Delta, not Cosine Delta (`voice/scripts/drift.py`). Cosine Delta's gain comes from normalising z-scores computed over a corpus of several authors. Calibrated on one author's chunks, the z-scores centre the author on zero, and a cosine to zero is undefined. NCD is printed beside it. Both use chunks of exactly 1000 words, because a smoke test with uneven chunks (about 1330 against 1000 words) put same-author drafts above the author's range.
