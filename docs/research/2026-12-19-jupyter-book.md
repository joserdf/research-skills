# Jupyter Book 2 / MyST Markdown

**Question**
Could Jupyter Book (now built on MyST) give research-skills executable reports, a project website or lab notebook, cross-references, citations and PDF export? How does that compare with our LaTeX-only reports?

**What it is**
- Jupyter Book 2 is "a distribution of the MyST Document Engine". It does what `myst` does; only the command changes (`jupyter book` instead of `myst`). The Sphinx-based v1 now lives on the `v1` branch. The latest release is v2.2.0 (2026-11-25), whose notes say "Update myst-cli to 2.x". On PyPI it is a Python wrapper (`jupyter-server`, `ipykernel`, `nodeenv`), so a Node runtime comes with it. The standalone `mystmd` is at 1.15.0. How myst-cli 2.x relates to mystmd 1.15 is unclear [verify].
- **Execution:** off by default. `--execute` runs `.ipynb` cells and `code-cell` blocks through a Jupyter Server. Outputs are cached in `_build/execute/` and re-run only when the code changes. Two cell tags control errors: `raises-exception` lets a cell fail without stopping the build, and `skip-execution` skips a cell.
- **Reuse of outputs:** label a cell with `#| label: x`, then embed its output in any page with `![](#x)` and cross-reference it.
- **Citations:** `@key` from `.bib` files (pandoc syntax). A bare DOI link fetches and caches the reference. `--doi-bib` writes those references to `myst.doi.bib` so builds can run offline.
- **PDF:** MyST renders to LaTeX (jtex templates, "over 400 journal templates") or to Typst. `format: tex` keeps the LaTeX source. Word and Beamer exports also exist. MyST can parse `.tex` input too, which gives a fast web preview of LaTeX.

**Licence**
Jupyter Book is BSD-3-Clause and mystmd is MIT (GitHub API). Both work with our MIT licence.

**What research-skills already has**
Version 0.3.0 has:
- reports in LaTeX through `report.py` (draft build, then a gated `final`);
- the `latex` skill, which checks the build log;
- figures as script plus CSV with critic rounds;
- papers and posters in LaTeX;
- literature notes in Markdown;
- experiments with `PLAN.md`, `STATE.md` and `README.md`.

It has no HTML or site output and no executable narrative. Numbers reach the text through claim checks, not through computed values.

**What we could take**
1. **Optional project website from the Markdown we already keep** (`PLAN.md`, `STATE.md`, `RETRO.md`, literature notes, `LESSONS.md`), built with `myst build --html` from a generated `myst.yml`. This would be a read-only lab notebook. Effort M. Risk: low to medium, since it adds Node as a dependency and needs a TOC kept in sync.
2. **Cell labels and embedding as a pattern for figures:** give each figure script's output a label and embed it by label rather than by file path. Effort S if we only copy the convention. Risk: low.
3. **`--doi-bib`-style DOI-to-BibTeX caching** for `literature`, `paper` and `report`, so builds never touch the network. Effort S. Risk: low.
4. **Executable appendix:** a `report/analysis.md` with `code-cell` blocks, run with `--execute` and its outputs cached, exported as a `tex` fragment that `report.py` includes. Effort L. Risk: high. It is a second build path. Executed cells get around our run, wave and validator gates, and we still need to check how much of the MyST-to-LaTeX output survives our `latex` log checks [verify].
5. **Full move to MyST for reports and papers:** effort L. Risk: high. We would lose the `latex` skill's log gates, the Overleaf submodule flow and the gemini posters, for little gain.

**Verdict**
Borrow the pattern; do not adopt it as the report engine.
- Our reports are already reproducible by construction: pinned scripts, CSVs, `run.json` and sealed reviews. MyST's main extra is executing code at build time, which works against the "only recorded results" rule.
- Worth taking: item 3 and the item 2 convention now. Item 1 could become an opt-in `site` export later.
- Do not take items 4 and 5.

**Sources** (all accessed 2026-12-19)
- https://github.com/jupyter-book/jupyter-book (README via the API): v2 targets web and PDF; v1 is on the `v1` branch; BSD-3-Clause.
- https://github.com/jupyter-book/jupyter-book/releases/tag/v2.2.0: released 2026-11-25; "Update myst-cli to 2.x".
- https://pypi.org/pypi/jupyter-book/json: 2.2.0; its dependencies include jupyter-server, ipykernel and nodeenv.
- https://pypi.org/pypi/mystmd/json: 1.15.0.
- https://jupyterbook.org/stable/: "a distribution of the MyST Document Engine"; the only difference from `myst` is the CLI verb.
- https://github.com/jupyter-book/mystmd: MIT.
- https://github.com/jupyter-book/mystmd/blob/main/docs/creating-pdf-documents.md: LaTeX or Typst; 400+ templates; `tex`, `tex+pdf` and `pdf` formats.
- https://github.com/jupyter-book/mystmd/blob/main/docs/execute-notebooks.md: `--execute`, the `_build/execute` cache, `raises-exception`, `skip-execution`, `--execute-parallel`.
- https://github.com/jupyter-book/mystmd/blob/main/docs/reuse-jupyter-outputs.md: `#| label:` and embedding outputs.
- https://github.com/jupyter-book/mystmd/blob/main/docs/citations.md: `@key`, the `bibliography:` field, DOI fetching, `--doi-bib`.
- https://github.com/jupyter-book/mystmd/blob/main/docs/cross-references.md: `numref`; embedding by `![](#label)`.
- https://github.com/jupyter-book/mystmd/blob/main/docs/writing-in-latex.md: MyST parses `.tex` and previews it live.
- This repository: `README.md`, `CHANGELOG.md` [0.3.0].

The mystmd.org guide pages would not load (connection error), so the MyST statements are cited from the same docs' source in the mystmd repo.
