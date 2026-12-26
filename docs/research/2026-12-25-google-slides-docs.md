# Google Slides and Google Docs for research-skills

**Question**
PPTX was dropped on 2026-12-25 ([pptx-export](2026-12-25-pptx-export.md)). LaTeX stays the source of every report, paper, poster and deck. How could the skills put their output into Google Docs and Google Slides, and maybe read co-authors' changes back? The answer should say what survives the trip (figures, equations, tables, citations, notes) and what leaves the machine.

**What it is**
- **The Google connectors in a Claude session**: Drive `create_file` uploads a file and, by default, converts it to the Google type. The Slides `update_presentation` and Docs `update_doc` tools pass `batchUpdate` requests through, and Slides `read_slide_page_thumbnail` returns a rendered PNG of a slide. Available file access depends on the connector's authorization; do not assume access to an arbitrary existing file. Other agents that use these skills (OpenCode, Codex) need their own Google MCP tools, so every Google step has to be optional.
- **Drive import**: an upload converts Word, ODT, HTML, RTF, plain text and **Markdown** to Google Docs, and PowerPoint and ODP to Google Slides. Images and PDFs become a Google Doc that holds the image, with OCR.
- **Images through the APIs**: Slides `createImage` and Docs `insertInlineImage` fetch the image from a URL that "must be publicly accessible". A Slides image must be under 50 MB and 25 megapixels, and PNG, JPEG or GIF. For the automated routes considered here, an imported file can carry a private figure without a public image URL; native copies can instead leave a placeholder for manual insertion. Putting a figure at a public URL, even for a minute, exposes it outside the private file.
- **Equations**: the Docs API has an `Equation` element but no request that creates one. A native text route must label literal LaTeX as unrendered, not promise editable equations. Import is another route to investigate, not a guarantee of fidelity.
- **Speaker notes**: Slides notes are the text of the shape named by `speakerNotesObjectId`. Text requests on that id write them, and the shape is created if it is missing. Notes masters are read-only.
- **pandoc, tried here** (2.18):
  - On a small LaTeX report with an equation, a PNG figure, a table and a `\cite`, `pandoc report.tex --citeproc --bibliography refs.bib -o report.docx` wrote Word equations (OMML, 3 `m:oMath`), the embedded image, the table, the caption and the reference list. The figure reference became "1". The equation reference became "[eq:g]" and its number was lost.
  - To Markdown, the equation became flat text and the image a relative path, which an upload loses.
  - pandoc reads the `experiment-report` and `paper` templates without errors.
  - The report's figures are PDFs, so a `.docx` needs a PNG of each (`pdftocairo -png`).
  - Whether Google Docs keeps OMML equations as equations on import is untested [verify: one upload of a test file, with the user's approval].
- **Slides from a Beamer deck**: the API URL route cannot safely insert private figures under the no-public-URL rule. The routes considered here are:
  - native text slides (titles, bullets and notes through `batchUpdate`; figures explicitly marked for manual insertion);
  - a `.pptx` used only as the carrier for Drive's conversion, never kept (the export the user dropped, as a means rather than a deliverable);
  - the PDF uploaded as is, for viewing only.

**What research-skills already has**
- The final PDFs (`report.pdf`, `paper.pdf`, `talk.pdf`, `poster.pdf`), each written only after a sealed review.
- The figures as PDFs, with their scripts and data.
- The citations as literature notes with BibTeX, and `script.md` for the slides' notes.
- No Google step, and a rule that samples and private material never go to an outside service.

**What we could take**
1. **Report or paper to a Google Doc**, for co-authors to read and comment on. pandoc writes a `.docx` (PNG figures, citeproc from the notes' BibTeX); the agent uploads it through Drive for conversion, with the user's approval each time, from the final PDF's sources only. Then it reads the Doc back (`read_doc`) and checks that every number of the PDF is there. Effort M; risk medium: equation numbers and cross-references to equations are lost, and the OMML import is untested.
2. **Co-authors' changes back into LaTeX.** The agent reads the Google Doc and lists what differs from the uploaded text. The user decides each change, and accepted changes are made in the `.tex`, followed by a new review, because the sealed review no longer covers the text. Effort M; `read_doc` exposes `commentsIncluded` and suggestion-view options, but the completeness and usefulness of that round trip remain untested [verify]. This does not establish a safe merge back to LaTeX.
3. **Deck to Google Slides as native text slides**: titles, bullets and `script.md` notes through `batchUpdate`, and each figure marked as a placeholder for the user to drop in. Effort M; risk high: the deck no longer matches the reviewed PDF, and nothing checks the hand-placed figures.
4. **Deck to Google Slides through a carrier `.pptx`**: picture slides plus notes, converted by Drive. Expected to retain page appearance and notes, but Google conversion fidelity is untested [verify] and the slide text would not be editable. Deleting the carrier needs approval. Effort M; it reverses the PPTX decision in part.
5. **Share the PDF**: upload the final PDF to a Drive folder the user names, with no conversion. Effort S; risk low.

**Privacy**
Every step above sends the project's text, figures and numbers to Google. It needs the user's approval at the moment of upload, never runs on samples or unpublished data the user has marked private, and shares nothing beyond the user's own Drive unless they ask. No public link is ever made to get an image in.

**Verdict**
Do 1 and 5 first: they keep LaTeX as the source and give co-authors a Doc to comment on. Add 2 after one real round trip shows what Google returns. For slides, choose between 3 (editable, unchecked) and 4 (faithful, a hidden PPTX), or leave slides as PDF plus 5. Every step stays optional, behind a tool check, so agents without Google tools skip it.

## Decision and implementation (2026-12-25)

The user chose **Google MCP tools** for Docs, **native text slides**, **edit
read-back later**, and **optional connectors**. This supersedes the import-first
verdict above: no DOCX/PPTX carrier, no REST/OAuth scripts, no automatic merging
of co-authors' edits. Reports and papers use native Docs text and tables; talks
use editable Slides text and tables with speaker notes from `script.md`.

The workflow is documented in
[the shared guide](../../skills/experiment-report/references/google.md), linked
from all three skills after their final outputs have been committed. Each
transfer needs consent before even creating a blank file. Figures are visible
manual-insertion placeholders, equations are labelled literal LaTeX, and
citations/cross-references are static text. The Google copy does not inherit the
LaTeX/PDF's sealed review. A local `<stem>.google.md` records provenance, remote
IDs, losses and actual verification, including partial failures and retry state.
Missing tools skip only this optional step.

**Licence/constraints**
No third-party implementation is vendored and no dependency is added. Google
account access, connector availability and Google service terms still apply.
The APIs' image restrictions and lack of equation-creation requests limit the
native copy. The connector's creation schema selects the Google type through
`contentMimeType`, without content; use the actual tool schema, not guessed
REST field names. Inherited folder access may share a new file even when no
sharing request is issued. Do not assume private access.

**How to check**
- Locally: skill lint, conventions and the affected report/paper/slides tests.
  These check integration and regressions, not Google API interoperability.
- With a separately approved live transfer [verify]: create a test Doc with
  headings, Unicode, a table, citations, a figure placeholder and an equation
  literal. Read every element back, using actual UTF-16 indices and tab IDs.
- For a separately approved deck [verify]: check all titles, text, table cells,
  notes and placeholder markers by read-back, then inspect every thumbnail.
  Read the actual page size; the API request list has no page-size update.
- Exercise a partial write and read-before-retry without duplicate slides or
  paragraphs [verify]. Confirm folder access and missing-tool behaviour.
- DOCX equation import remains a research gap, not a dependency of the
  chosen route.

**Live smoke test (2026-12-26)**
Synthetic content only (no project files, personal details or samples), one
new Doc and one new presentation in the connected account's default Drive
location, left for inspection. Each file lists only its owner's permission.
- Doc: one `insertText` at index 1 plus `insertTable` at `endOfSegmentLocation`,
  then a read. The table followed a new empty paragraph (333), started at 334,
  and its four cell paragraphs began at 337, 339, 342 and 344. Filling the
  cells in descending order and applying `HEADING_1` in one batch, with
  `requiredRevisionId`, worked. The read-back matched character for character:
  notice, heading, `–`, `α`, non-BMP `𝛽`, `ação`, figure placeholder, equation
  literal, caption, cells and citation. A paragraph that Python counts as 68
  characters spans 69 indices (UTF-16), as the guide says.
- Slides: a new presentation already holds one slide (`p`, TITLE layout, with
  placeholders `i0`/`i1` and notes `i3`) at 9144000×5143500 EMU (720×405 pt,
  16:9). We filled that slide rather than deleting it. `createSlide` BLANK
  with stable IDs, text boxes and a native table worked. Slides created the
  new slide's notes shape with an unpredictable ID (`SLIDES_API…_1`), so the
  notes ID has to be read. Targeted read-back matched every title, line,
  cell and note, Unicode included.
- Thumbnails: `read_slide_page_thumbnail` returned an 800×450 PNG URL that
  downloaded without authentication, so treat it as a bearer link. Viewed,
  the slides showed every element. The body text ran past its 150 pt box,
  unclipped, and unstyled text came out small. The structured read showed
  neither; only the inspected image did.
- A second synthetic deck (2026-12-26) calibrated type sizes and a fit
  budget from thumbnails; see the item 3 calibration in
  [slide-design](2026-12-26-slide-design.md).
- A third synthetic deck (2026-12-26) tested the profile colour theme on
  the master; see the master colour test in
  [slide-design](2026-12-26-slide-design.md).
- Not exercised [verify]: partial write and read-before-retry, a destination
  folder with inherited sharing, a missing-tool session, a real report or
  deck, comment/suggestion read-back.

**Sources** (accessed 2026-12-25)
- https://developers.google.com/workspace/drive/api/guides/manage-uploads (import conversions)
- https://developers.google.com/workspace/slides/api/reference/rest/v1/presentations/request (CreateImageRequest limits)
- https://developers.google.com/workspace/slides/api/guides/notes (speaker notes)
- https://developers.google.com/workspace/docs/api/reference/rest/v1/documents (the `Equation` element)
- https://developers.google.com/workspace/docs/api/reference/rest/v1/documents/request (native requests, UTF-16 indices, table insertion and public image URI constraints)
- The tool schemas of this session's Google Drive, Docs and Slides connectors (`create_file`, `update_doc`, `update_presentation`, `read_slide_page_thumbnail`, and the Drive connector's instructions)
- Local runs: pandoc 2.18 on a test report and on `skills/experiment-report/assets/report.tex` and `skills/paper/assets/paper.tex`; the `.docx` inspected by unzipping it
