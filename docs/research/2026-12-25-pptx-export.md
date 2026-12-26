# PPTX export for research-skills

**Question**
How should the `slides` skill (and possibly `poster`) hand the user a `.pptx` file? The deck stays a Beamer source, and the `.pptx` must keep the checked numbers, the look and the speaker notes. The 2026-12-19 slides note deferred PPTX because it meant a second toolchain (Anthropic's `pptx` skill, pptxgenjs) whose QA renders through LibreOffice.

**What changed since then**
The `slides` skill now exists. `slides.py final` writes a reproducible `talk.pdf` only after the review is sealed and the critic rounds have no open findings. Speaker notes come from `script.md`, one section per main frame, synced into each `\note{}`. So an export can start from two checked files, the final PDF and the script, instead of a second source.

**What it is** (each tried here on a two-frame 16:9 Beamer test deck: a title, two bullets, a display equation, a TikZ picture, a `\note{}`)
- **LibreOffice PDF import**: `soffice --headless --infilter=impress_pdf_import --convert-to pptx` (LibreOffice 7.3.7.2, about 1.5 s). The page size stayed 160 × 90 mm (`sldSz` 5759450 × 3240088 EMU). The text can be edited, but slide 1 became 22 separate shapes, the bullets became "▶" text boxes, and the equation was split into one box per symbol. The fonts are named "Computer Modern", "Euler" and "Times New Roman", so a PowerPoint machine without them substitutes. No notes slides were written.
- **pandoc** (2.18, `pandoc talk.tex -o talk.pptx`): the LaTeX reader does not read Beamer frames as slides. Both frames ran together on one slide, and the equation, the TikZ picture and the note were dropped. The manual says notes (`::: notes`) work for PowerPoint output, and that slides come from headings (`--slide-level`). So pandoc fits only a Markdown source, which the skill does not have.
- **Page images**: `pdftoppm -png -scale-to-x 1920 -scale-to-y 1080` gives exact 16:9 pages; `pdftocairo -svg` gives vector pages with the text drawn as glyphs (58 glyph/symbol elements on page 1). Either goes into a `.pptx` as one full-slide picture per page.
- **SVG in a .pptx**: Office stores an SVG picture in the `svgBlip` extension ([MS-ODRAWXML] 2.26.1.1) and, for backward compatibility, embeds a rasterised PNG that the main blip points to. A reader that ignores the extension shows the PNG.
- **python-pptx** (MIT, 1.0.2, August 2024, Requires-Python ≥ 3.8): adds pictures and speaker notes (`slide.notes_slide.notes_text_frame.text`); notes take the look of the notes master. It does not run on Python 3.6, so it would need `uv run --with python-pptx`, as the measurements already use uv for PyMuPDF.
- **A stdlib writer**: a `.pptx` is a zip of XML parts. One with picture slides and notes needs a fixed set of parts (content types, presentation, a slide master and layout, a theme, a notes master, one slide and one notes slide per page, their relationships). That is a template plus `zipfile`, on Python 3.6, with no new dependency [verify: open the result in PowerPoint once; here only LibreOffice is available].
- **An editable rebuild**: Anthropic's `pptx` skill (Apache-2.0) or python-pptx builds a second deck from the storyboard. Two decks then have to stay in step, the number check needs a PPTX text reader, and the critic would render through LibreOffice with substituted fonts.

**What research-skills already has**
- `slides.py final`: the checked, sealed, reproducible `talk.pdf`.
- `script.md`: the notes, already checked against the reports.
- `figcritic.py` and the page measurements (PyMuPDF through uv).
- The poster's `poster.pdf`, one page.

**What we could take**
1. **Picture slides with notes** (`slides.py export`, after `final`). One full-slide PNG per page of `talk.pdf`, and each main frame's `script.md` section as its speaker notes. The picture's alt text is the frame title, so the deck stays searchable and readable by screen readers. Faithful by construction: what the review sealed is what the slides show. Effort S–M; risk low. The text on the slides cannot be edited.
2. **Vector pages**: as item 1, but each page as an SVG with its PNG fallback. Sharp on a projector at any size, still not editable. Effort M; risk: older viewers and Google Slides show the PNG.
3. **Editable import**: item 1 plus a LibreOffice-imported copy marked as a draft for hand edits. Effort S; risk high: loose boxes, broken equations, substituted fonts, and no number check on what the user then changes.
4. **Editable rebuild** through the `pptx` skill. Effort L; risk high (the 2026-12-19 reasons stand).
5. **Poster**: the same export for `poster.pdf`, as one slide at the poster's size. PowerPoint's largest slide is 56 inches [verify], so A0 portrait (84.1 × 118.9 cm) would fit. Effort S once item 1 exists.

**How to check it** without PowerPoint: parse every XML part; count the slides and the notes slides against the PDF's pages and the main frames; reopen the file headless (`soffice --convert-to pdf`) and compare the page count; record the PDF's sha256 in the `.pptx` (`docProps`) so a stale export is detectable.

**Verdict**
Take item 1, with a stdlib writer so the scripts keep their Python 3.6, no-dependency rule. Offer item 2 if the user wants vector output. Leave out items 3 and 4: they bring back what deferred PPTX in December. Item 5 depends on whether any venue asks for a PPTX poster.

**Sources** (accessed 2026-12-25)
- https://pandoc.org/MANUAL.html (input and output formats, `--slide-level`, `--reference-doc`, speaker notes, PowerPoint layout choice)
- https://python-pptx.readthedocs.io/en/latest/user/notes.html
- https://github.com/scanny/python-pptx (licence)
- https://pypi.org/project/python-pptx/ (version, date, Requires-Python)
- https://learn.microsoft.com/en-us/openspecs/office_standards/ms-odrawxml/7e1f1524-1569-4aa2-a6c9-aab2d855bd48 ([MS-ODRAWXML] 1.3.3 Pictures: svgBlip and the PNG fallback)
- docs/research/2026-12-19-slides.md (the earlier deferral; the `pptx` skill's licence)
- Local runs on this machine: LibreOffice 7.3.7.2, pandoc 2.18, poppler `pdftoppm`/`pdftocairo`, pdflatex; the outputs were inspected by unzipping them.

## Decision (2026-12-25)

Dropped by the user's decision: no PPTX export. Decks and posters stay LaTeX. Google Slides and Google Docs tools are researched instead.
