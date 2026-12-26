# Google Slides and Google Docs for research-skills

**Question**
PPTX was dropped on 2026-12-25 ([pptx-export](2026-12-25-pptx-export.md)). LaTeX stays the source of every report, paper, poster and deck. How could the skills put their output into Google Docs and Google Slides, and maybe read co-authors' changes back? The answer should say what survives the trip (figures, equations, tables, citations, notes) and what leaves the machine.

**What it is**
- **The Google connectors in a Claude session**: Drive `create_file` uploads a file and, by default, converts it to the Google type. The Slides `update_presentation` and Docs `update_doc` tools pass `batchUpdate` requests through, and Slides `read_slide_page_thumbnail` returns a rendered PNG of a slide. The Drive connector can usually change only files it created. Other agents that use these skills (OpenCode, Codex) have no such tools unless the user adds a Google MCP server, so every Google step has to be optional.
- **Drive import**: an upload converts Word, ODT, HTML, RTF, plain text and **Markdown** to Google Docs, and PowerPoint and ODP to Google Slides. Images and PDFs become a Google Doc that holds the image, with OCR.
- **Images through the APIs**: Slides `createImage` and Docs `insertInlineImage` fetch the image from a URL that "must be publicly accessible". A Slides image must be under 50 MB and 25 megapixels, and PNG, JPEG or GIF. A private figure can go in only inside an uploaded file that Drive converts. Putting it at a public URL, even for a minute, publishes it.
- **Equations**: the Docs API has an `Equation` element but no request that creates one. Equations can reach a Google Doc only through an imported file.
- **Speaker notes**: Slides notes are the text of the shape named by `speakerNotesObjectId`. Text requests on that id write them, and the shape is created if it is missing. Notes masters are read-only.
- **pandoc, tried here** (2.18):
  - On a small LaTeX report with an equation, a PNG figure, a table and a `\cite`, `pandoc report.tex --citeproc --bibliography refs.bib -o report.docx` wrote Word equations (OMML, 3 `m:oMath`), the embedded image, the table, the caption and the reference list. The figure reference became "1". The equation reference became "[eq:g]" and its number was lost.
  - To Markdown, the equation became flat text and the image a relative path, which an upload loses.
  - pandoc reads the `experiment-report` and `paper` templates without errors.
  - The report's figures are PDFs, so a `.docx` needs a PNG of each (`pdftocairo -png`).
  - Whether Google Docs keeps OMML equations as equations on import is untested [verify: one upload of a test file, with the user's approval].
- **Slides from a Beamer deck**: there is no private route that keeps the figures except an imported Office file. The routes are:
  - native text slides (titles, bullets and notes through `batchUpdate`; figures left out or published);
  - a `.pptx` used only as the carrier for Drive's conversion, never kept (the export the user dropped, as a means rather than a deliverable);
  - the PDF uploaded as is, for viewing only.

**What research-skills already has**
- The final PDFs (`report.pdf`, `paper.pdf`, `talk.pdf`, `poster.pdf`), each written only after a sealed review.
- The figures as PDFs, with their scripts and data.
- The citations as literature notes with BibTeX, and `script.md` for the slides' notes.
- No Google step, and a rule that samples and private material never go to an outside service.

**What we could take**
1. **Report or paper to a Google Doc**, for co-authors to read and comment on. pandoc writes a `.docx` (PNG figures, citeproc from the notes' BibTeX); the agent uploads it through Drive for conversion, with the user's approval each time, from the final PDF's sources only. Then it reads the Doc back (`read_doc`) and checks that every number of the PDF is there. Effort M; risk medium: equation numbers and cross-references to equations are lost, and the OMML import is untested.
2. **Co-authors' changes back into LaTeX.** The agent reads the Google Doc and lists what differs from the uploaded text. The user decides each change, and accepted changes are made in the `.tex`, followed by a new review, because the sealed review no longer covers the text. Effort M; risk: reading comments needs a comments tool, which the Drive connector here does not have [verify].
3. **Deck to Google Slides as native text slides**: titles, bullets and `script.md` notes through `batchUpdate`, and each figure marked as a placeholder for the user to drop in. Effort M; risk high: the deck no longer matches the reviewed PDF, and nothing checks the hand-placed figures.
4. **Deck to Google Slides through a carrier `.pptx`**: picture slides plus notes, converted by Drive, and the `.pptx` deleted. It looks exactly like the PDF and the notes come along, but the text is not editable. Effort M; it reverses the PPTX decision in part.
5. **Share the PDF**: upload the final PDF to a Drive folder the user names, with no conversion. Effort S; risk low.

**Privacy**
Every step above sends the project's text, figures and numbers to Google. It needs the user's approval at the moment of upload, never runs on samples or unpublished data the user has marked private, and shares nothing beyond the user's own Drive unless they ask. No public link is ever made to get an image in.

**Verdict**
Do 1 and 5 first: they keep LaTeX as the source and give co-authors a Doc to comment on. Add 2 after one real round trip shows what Google returns. For slides, choose between 3 (editable, unchecked) and 4 (faithful, a hidden PPTX), or leave slides as PDF plus 5. Every step stays optional, behind a tool check, so agents without Google tools skip it.

**Sources** (accessed 2026-12-25)
- https://developers.google.com/workspace/drive/api/guides/manage-uploads (import conversions)
- https://developers.google.com/workspace/slides/api/reference/rest/v1/presentations/request (CreateImageRequest limits)
- https://developers.google.com/workspace/slides/api/guides/notes (speaker notes)
- https://developers.google.com/workspace/docs/api/reference/rest/v1/documents (the `Equation` element)
- The tool schemas of this session's Google Drive, Docs and Slides connectors (`create_file`, `update_doc`, `update_presentation`, `read_slide_page_thumbnail`, and the Drive connector's instructions)
- Local runs: pandoc 2.18 on a test report and on `skills/experiment-report/assets/report.tex` and `skills/paper/assets/paper.tex`; the `.docx` inspected by unzipping it
