# Slide design: Beamer decks and native Google Slides

**Question**
Which references, agent skills, tools and design rules could improve how the
slides of the `slides` skill look and read? Two targets: (a) the Beamer deck,
the authoritative output, built with latexmk and checked by rendering;
(b) native, editable Google Slides built through `batchUpdate` requests
(text boxes, native tables, speaker notes; no images by URL, no PPTX carrier).
This brief adds design and presentation quality to the earlier
[slides brief](2026-12-19-slides.md) (structure, timing, measurements) and
the [Google brief](2026-12-25-google-slides-docs.md) (transfer workflow,
smoke test). It does not repeat them.

**What it is**

*Beamer.*
- The Beamer user guide (v3.78) has a design chapter. Main rules:
  - At most one frame per minute. Titles explain and tell a story.
  - "A usual frame should have between 20 and 40 words. The maximum should
    be at about 80 words." Think in lines: "between 10 and 20 lines should
    fit on each slide". No more than two levels of subitems. No footnotes.
  - "Never use a smaller font size to 'fit more on a frame.' Never ever use
    the evil option shrink." Break lines by hand; do not hyphenate.
  - Graphics use the same fonts and sizes as the text. The default
    128×96 mm frame lets "a graphic with 11pt labels" keep readable labels.
    `aspectratio=169` gives a 160×90 mm frame.
  - Use colours sparsely. "Maximize contrast. Normal text should be black on
    white". Background shadings decrease legibility; inverse video is a
    problem in bright rooms.
  - Sans serif is generally easier to read on projectors. Latin Modern is
    preferred to Computer Modern. At most two font families per page.
  (Beamer user guide §5.1, §5.2, §5.5, §5.6, §8.3.)
- Beamer's default `alerted text` is pure red. Its WCAG contrast on white is
  4.0:1, below the 4.5:1 that normal-size text needs (own calculation with
  the WCAG 2.2 formula). The default structure blue (#3333B3) gives 9.27:1.
- Themes:
  - **moloch** (CTAN v2.3.1, CC BY-SA 4.0, maintained; last push 2026-12-13)
    is a fork of metropolis. It drops metropolis's automatic Fira font
    choice, so fonts are the user's and pdfLaTeX works. It has a
    `highcontrast` colour theme and `\molochset` options (moloch README;
    Larsson, TUGboat 47(1), 2026). Its default alert orange #EB811B is
    2.73:1 on white; the highcontrast alert #C66526 is 3.97:1 (own
    calculation from the theme's `.dtx`). Neither passes 4.5:1 for small
    text. The local TeX Live 2024 holds the old v0.3.0.
  - **metropolis** (CTAN v1.2, 2017; CC BY-SA 4.0) is unmaintained, which is
    why moloch exists (TUGboat article).
  - **focus** (CTAN v3.4.0, 2024) is GPL-3.0.
  - **ltx-talk** (CTAN v0.6.17, 2026-12-16, LPPL 1.3c) is a new class aimed at
    tagged, accessible PDF. It is experimental and needs a LaTeX kernel from
    2025-11-01 or later.
- Tagged PDF: the LaTeX tagging-status page says "beamer is not a supported
  class" (entries for appendixnumberbeamer and beamerposter). So a Beamer
  deck cannot be made accessible by tagging today.
- Measurement without PyMuPDF: `pdftotext -bbox-layout` (poppler 22.02, local)
  gives word and line boxes. On the skill's template, built in scratch with
  pdflatex, a 20 pt body word had a 26.86 pt box (ratio 1.34) and the 28 pt
  title 36.26 pt (1.30). Size can be estimated from box height; colour is
  not available (local test).

*Google Slides.*
- No autofit on write. `Autofit.autofitType` takes `NONE`,
  `TEXT_AUTOFIT` ("Shrink text on overflow to fit the shape") and
  `SHAPE_AUTOFIT` ("Resize the shape to fit the text"), but "only
  AUTOFIT_TYPE_UNSPECIFIED and NONE are valid for write requests". The field
  "is automatically set to NONE if a request is made that might affect text
  fitting". `fontScale` and `lineSpacingReduction` are read-only (shapes
  reference).
- No text-measurement request was found in the request reference [verify:
  absence]. So the agent must size text itself, then look at the thumbnail.
  The smoke test already showed body text running past its box, unclipped,
  visible only in the thumbnail (Google brief).
- Styling requests (request reference; text, shapes and tables references):
  - `updateTextStyle` (`objectId`, `cellLocation`, `style`, `textRange`,
    `fields`). `TextStyle` has `fontFamily`, `fontSize` (a `Dimension`),
    `foregroundColor`, `bold`, `italic`, `weightedFontFamily` and more. An
    unknown `fontFamily` "is rendered in Arial".
  - `updateParagraphStyle`. `ParagraphStyle` has `lineSpacing` (percent, 100
    is normal), `alignment`, `spaceAbove`, `spaceBelow`, `indentStart`,
    `indentFirstLine`, `spacingMode`.
  - `createParagraphBullets` (`bulletPreset`, default
    `BULLET_DISC_CIRCLE_SQUARE`). Nesting comes from leading tabs, which the
    request removes, so later indices shift.
  - `updateShapeProperties` with `ShapeProperties.contentAlignment`,
    `shapeBackgroundFill`, `outline`.
  - Tables: `updateTableCellProperties` (`tableCellBackgroundFill`,
    `contentAlignment`), `updateTableBorderProperties` (`borderPosition`,
    `tableBorderProperties`), `updateTableColumnProperties` (`columnWidth`;
    under 406,400 EMU, 32 pt, gives a 400 error), `updateTableRowProperties`.
- Inheritance: a placeholder's text inherits default styles from its layout
  placeholder; "Text itself is never inherited"; inserted text "generally"
  keeps the style at the insertion index (concepts: text). A text box made by
  `createShape` has no parent placeholder, so unstyled text takes the
  defaults; this probably explains the small text of the smoke test [verify].
- Theme colours: `Page.pageProperties.colorScheme` holds `ThemeColorPair`s.
  "Only the concrete colors of the first 12 ThemeColorTypes are editable. In
  addition, only the color scheme on Master pages can be updated" (pages
  reference). Layouts come through `createSlide.slideLayoutReference`
  (`predefinedLayout` or `layoutId`) and `placeholderIdMappings`; a layout
  missing from the master gives a 400 (request reference).
- Size from transforms: a shape's rendered size needs both `size` and
  `transform` (concepts: transforms). The page is 720×405 pt; 12,700 EMU is
  1 pt (smoke test).

*Agent skills.*
- Anthropic's upstream `pptx` skill (Apache-2.0 since 2026-11-06) has rules
  that carry over to any slide tool: theme and scheme colours first, one
  layout per slide kind, fill placeholders by name; titles "at the same
  position, font, size, and alignment on every slide" of one type; no
  accent lines under titles; left-aligned body; no title period; no text
  overflow and no shrinking below the floors ("cut words, enlarge the
  container, or split the slide"); ~10% slack for fonts whose widths are
  unreliable; a fresh-eyes visual QA that checks overflow first and flags
  "a figure separated from its unit". The local `~/.claude/skills/pptx` copy
  is an older, proprietary version; only the upstream text is Apache-2.0.
- `theme-factory` and `canvas-design` (Apache-2.0) are already partly in use
  (theme-factory is vendored in figures). `frontend-design` is web advice
  (gradients, textures, distinctive fonts) and conflicts with the Beamer
  guide's contrast rules.
- Public Beamer skills found on GitHub (code search for `beamer` in
  `SKILL.md`), three opened:
  - aspi6246 `beamer-check` (MIT): compile, render, inspect, fix. Its fixes
    include `\small`, `\resizebox` and `[shrink=10]`, which the Beamer guide
    and research-skills reject. Nothing to take.
  - WILLOSCAR `beamer-compile-qa` (no licence): a build report only.
  - scdenney `beamer` (CC BY-NC 4.0): craft rules close to ours (20–40
    words citing the Beamer guide, sentence titles under about 12 words,
    contrast above 7:1 for ink, dark text on pale fill in blocks, a contact
    sheet of all pages). The licence is non-commercial, so its text cannot
    enter this MIT repo; the ideas trace to primary sources cited here.

*Evidence on design.*
- Garner & Alley (2013), 110 engineering students: assertion–evidence slides
  (sentence headline of at most two lines, a relevant graphic on every
  slide, mean 21.2 words a slide) against common practice (topic headline,
  bullets, mean 41.5 words). Assertion–evidence gave better comprehension,
  fewer misconceptions, lower perceived cognitive load and better delayed
  recall. It frames this through Mayer's signaling, coherence, redundancy
  and modality principles.
- Alley et al. (2006) on sentence headlines and retention, and Mayer &
  Moreno (2003) on reducing cognitive load: records confirmed in OpenAlex,
  full text not read [verify].
- WCAG 2.2: contrast ratio (L1+0.05)/(L2+0.05). SC 1.4.3: 4.5:1 for text,
  3:1 for large text ("at least 18 point or 14 point bold"). SC 1.4.11: 3:1
  for graphical objects. SC 1.4.1: colour is not the only visual means.
  "If no background color is specified, then white is assumed".
- Paul Tol: the bright scheme (#4477AA, #EE6677, #228833, #CCBB44, #66CCEE,
  #AA3377, #BBBBBB) is colour-blind safe. Where text colours need 4.5:1 on
  white, use its blue, green and purple, or the dark scheme, every colour of
  which reaches 4.5:1 on white. Own check: #4477AA 4.70, #228833 4.53,
  #AA3377 6.09; #EE6677 only 3.09.
- Minimum projected type sizes: no primary source found. The open item of
  the summary (floors as a fraction of slide height) stays open [verify].

**What research-skills already has**
- `slides`: 16:9 Beamer at 20 pt (title 32, frame title 28, captions 19),
  Latin Modern Sans, default theme, sentence (claim) titles, at most 7
  bullets and 45 words a frame, floors of title 24 / body 18 / caption 12 pt
  (`voice.py SLIDES_TYPE`).
- `figcritic.py slides` through `measure_figure.py` (PyMuPDF via uv): page
  shape, type sizes, margins, overlaps, bullets and words, image ppi, fonts.
  It already records every text colour (`colours` with use `text`) and each
  line's colour, but makes no finding from them. The deck critic is told
  "Colours are not measured: judge them".
- `CHECKLIST.md`: washed-out projector and colour-blindness checks by hand.
- `figures`: vendored theme-factory and `palette_audit.py` (WCAG roles 3.0 /
  4.5 / 7.0); the figure baseline names Paul Tol bright or Okabe–Ito.
  `poster` writes `beamercolorthemeprofile.sty` from the profile; `slides`
  does not. `voice.py` already has stdlib `luminance()` and `contrast()`
  and refuses poster theme pairs (`THEME_PAIRS`) under `MIN_CONTRAST` 4.5.
- `google.md` (Native text slides): BLANK slides, text boxes, native tables,
  notes, read-back, thumbnail inspection, and "do not silently truncate,
  shrink text to illegibility or split/reorder frames". It names no type
  sizes, fonts, colours or table styles for the Google copy.

**What we could take**
1. **Text contrast finding in `figcritic.py slides`.** From the existing
   `colours` entries with use `text`, compute the WCAG ratio against white
   and report each colour under 4.5:1 (under 3:1 for lines at or above
   18 pt, using the line colours). Reuse `voice.py`'s `contrast()` and
   `MIN_CONTRAST`; stdlib only; no measurement change.
   Coloured boxes behind text are not seen: keep that on the critic's
   `Not checked` line. Effort S; risk low (false alarms on light text in
   dark boxes, which the template does not use). Target: Beamer.
2. **Colour hygiene in the template.** Set `alerted text` to a dark red that
   passes 4.5:1 (for example #C00000, 6.48:1, own calculation), and let
   `slides` write a `beamercolorthemeprofile.sty` from the profile as
   `poster` does, with every text colour checked by `palette_audit.py`.
   State in SKILL.md: black on white, no shaded backgrounds, Tol blue,
   green or purple for coloured text. Effort S; risk low. Target: Beamer.
3. **A Google style table and fit budget in `google.md`.** One table that
   maps the Beamer sizes to the 720×405 pt page (the Beamer frame is
   453.5 pt wide, so ×1.59: frame title 28 → about 44 pt, body 20 → about
   32 pt, caption 19 → about 30 pt; confirmed on thumbnails, see the
   calibration below); one font from
   the Slides font menu; black on white. After each `insertText`, send
   `updateTextStyle` (`fontFamily`, `fontSize`, `foregroundColor`) and
   `updateParagraphStyle` (`lineSpacing`, `spaceBelow`) on the whole box,
   and `updateShapeProperties` (`contentAlignment`). Before writing, check a
   budget: lines ≈ box height ÷ (size × 1.2), characters a line ≈ box width
   ÷ (size × 0.5), with ~10% slack (calibrated below). Over
   budget means report, not shrink. Tables: header fill, thin borders and
   column widths ≥ 32 pt with the table requests. Leave master
   `colorScheme` and layouts alone unless the user agrees, since only the
   master is editable. Effort M; risk medium (factors are estimates until
   tested live). Target: Google.
4. **Visual-defect list for the deck critic and the thumbnail review.**
   Add to critic.md "A whole deck" and to `google.md` step 5: overflow
   first; titles at the same place, size and alignment on frames of one
   kind; no number split from its unit; no line or bar under titles; body
   left-aligned; no leftover placeholder text; colour never the only cue.
   Rewrite in our words with credit to the upstream `pptx` skill
   (Apache-2.0). Effort S; risk low. Target: both.
5. **Word and line limits from the evidence.** Keep 45 as the hard cap but
   have the critic flag frames over 40 words, and name the Beamer guide's
   20–40 words (80 at most) and Garner & Alley's 21-word mean. Ask for
   claim titles of at most two lines. Effort S; risk low (the 45 cap may
   then be judged redundant). Target: both.
6. **Watch list, no change now.** moloch as an opt-in theme (CC BY-SA; use the
   installed package, never vendored; needs v2.x, and its alert colours
   fail 4.5:1 unless overridden). ltx-talk for tagged PDF once it is stable.
   A `pdftotext -bbox-layout` fallback for sizes when uv is unavailable
   (sizes only, no colours). Effort M each; low value now.

**Licence/constraints**
- Upstream `pptx` is Apache-2.0: paraphrase with attribution, or copy with
  the licence and a NOTICE. Do not copy from the local proprietary copy.
- scdenney `beamer` is CC BY-NC 4.0: not compatible with an MIT repo. Take
  nothing from its text.
- moloch and metropolis are CC BY-SA 4.0; focus is GPL-3.0. Using an
  installed theme puts no licence on the talk, but vendoring a changed copy
  would. Recommend use, not vendoring.
- PyMuPDF is AGPL and stays a run-time uv dependency, as now.
- Repo scripts stay stdlib-only Python 3.6. `palette_audit.py` needs 3.7+
  (vendored, existing); item 1 reuses `voice.py`'s 3.6-safe `contrast()`
  instead.
- Google: no images by URL, no PPTX carrier, consent per transfer. Autofit
  cannot be turned on through the API; any fit check is the agent's.
- Paul Tol's scheme values are published for use; no licence text was seen
  on the page [verify].

**Verdict**
Recommend items 1, 2 and 4 first: small, stdlib, and they close the gap that
colours are measured but never judged (default `\alert` red already fails
WCAG text contrast). Then item 3, because the Google copy has no type or
colour rules and the API will not fit text for us. Item 5 is a cheap wording
change. Item 6 stays on watch. The user decides.

**How to check**
- Item 1: a test deck with black, #3333B3 and pure-red text. The finding names
  #FF0000 (4.0:1) and not the others. Run under `python3.6` and the skill
  tests.
- Item 2: build `talk.tex` with an `\alert{}`; the measured text colours
  include #C00000 and item 1 finds nothing.
- Item 3: with separate consent, build a three-frame test deck (title, 40-word
  body, 4×4 table) with synthetic content. Read back `fontSize` and
  `fontFamily`; inspect each thumbnail for overflow at the budgeted sizes;
  fit the factors to what the thumbnail shows. Done; see the calibration
  below.
- Item 4: a critic round on a deck with a planted title drift and a split
  "26 / M" reports both.
- Sources: re-open each URL below and confirm the quoted wording.

**Decision and implementation (2026-12-26)**
The user chose items 1, 2, 4 and 5 for Beamer, item 3 for Google, and a
live calibration for item 3. Done: the contrast finding, the dark-red
`\alert`, the defect list, the 40-word flag (commit 7abe9fa), and the style
table and fit budget in `google.md`. The poster's `alert` role is a block
fill, but in a talk `\alert` colours text, so the poster's roles cannot be
reused as they are.

**Slides colour theme (2026-12-26)**
The user then chose to design the deferred theme, in two grilling rounds:
- Roles: the poster's names plus `page`, read as text roles. `page` is the
  slide background, `text` the body, `heading` the frame titles and the
  title, `accent` bullets and structure, `alert` and `example` their text,
  and `banner`/`bannertext` a band behind the title slide's title only.
  Contrast pairs: every text role on `page`, `bannertext` on `banner`.
- Every key optional, in `[colour]` of `figures-slides.md`. A key left out
  keeps `talk.tex`'s colour: page #FFFFFF, text #000000, heading and accent
  #3333B3 (Beamer's structure), alert #BF0000, example #008000 (Beamer's
  green!50!black); banner the heading, bannertext the page.
  `voice.py figures --slides` writes `beamercolorthemeprofile.sty` only when
  `[colour]` is present, and `talk.tex` loads it when it exists. With it, the
  title gets a full-width band. The file is tested by `\IfFileExists`,
  which latexmk does not track, so the templates print
  `No file figures/beamercolorthemeprofile.sty.`, latexmk's missing-file
  line, and rebuild once it appears. The poster templates had the same
  latent bug and got the same line.
- The deck critic measures contrast on the profile's page instead of white,
  and flags text colours that are none of the roles or palette colours.
  Text under 1.91:1 on the page (the contrast of mid-grey, luminance 0.5, on
  white) is taken to sit on a fill and is left to the critic's eyes, as is
  the banner's text. This mirrors the white-page rule (skip light text on
  white, measure dark) by contrast rather than by lightness, so that
  mid-light text on a dark page (an alert #FF8A80, luminance 0.41) is still
  measured.
- `voice.py extract --target slides` proposes the roles from samples: a
  Beamer deck's `\setbeamercolor`, a PowerPoint theme's slots, or a PDF's
  measured colours (body, the largest lines, another non-grey colour).
- The Google copy uses the roles for its text and, with a profile, edits
  the master: `pageBackgroundFill` = page and a `colorScheme` of DARK1
  text, LIGHT1 page, DARK2 heading, LIGHT2 bannertext, ACCENT1 banner,
  ACCENT2 accent, ACCENT3 alert, ACCENT4 example, the other four slots
  copied from the read. The API reference says only a master's scheme can be
  updated and that an update must set all twelve editable slots.

**Master colour test (2026-12-26)**
One new presentation in the connected account's default Drive location,
synthetic text only, owner-only permission, left for inspection. A dark
profile: page #1E2A38, text #F2F2F2, heading #8FD3FF, accent and banner
#FFD166, alert #FF8A80, example #A5D6A7, bannertext #1E2A38.
- The master read first: `pageBackgroundFill` was the theme colour LIGHT1,
  and the scheme listed sixteen slots. The last four (TEXT1, BACKGROUND1,
  TEXT2, BACKGROUND2) are derived and followed the update: TEXT1 = DARK1,
  BACKGROUND1 = LIGHT1, TEXT2 = LIGHT2, BACKGROUND2 = DARK2.
- One `updatePageProperties` on the master with `colorScheme` (the twelve
  slots) and `pageBackgroundFill` (RGB), under `requiredRevisionId`, was
  accepted. The read-back matched every slot and the RGB fill; all eleven
  layouts and both slides read `INHERIT`. So a master accepts a background
  update; the per-slide fallback was not needed.
- The band: a `RECTANGLE` with no outline, sent behind the existing title
  placeholder with `updatePageElementsZOrder` SEND_TO_BACK; the read lists
  it first. Object IDs under five characters are refused (the whole batch,
  atomically).
- Thumbnails (1600×900, viewed): the page colour on both slides, the band
  full width behind the title, each role's colour on its line. The default
  title placeholder sets its text at the bottom of the box, so the title sat
  low in the band; the guide now centres it.
- A line with no colour set read `themeColor` DARK2 and showed in the
  heading colour, not DARK1. The guide now sets every run's colour.

**Item 3 calibration (2026-12-26)**
One new presentation in the connected account's default Drive location,
with synthetic text only, owner-only permission, and left for inspection.
Slides: a filled title slide; a 66-character title at 44 pt over a 40-word
paragraph at 32 pt; a one-line title over four 10-word bullets at 32 pt; a
4×4 table at 24 pt with a 30 pt caption. All in Arial, black, with line
spacing 100, no paragraph spacing, top-aligned boxes 36 pt from the sides,
and dashed outlines to show the box edges. A read-back confirmed every
`fontFamily`, `fontSize` and `bold`. We measured the 1600×900 thumbnails
from row profiles of dark pixels (2.22 px a point):
- Line pitch 1.20 × size at 32, 44 and 30 pt (38.3, 52.2, 36.5 pt). Text
  starts about 7.2 pt inside the box, and wraps before the box's inner
  right edge (box − 7.2 pt).
- Mixed-case Arial runs 0.40–0.46 em a character (0.43 on average). Greedy
  word wrap at 0.5 em predicted the line count of all nine paragraphs
  (3, 2, 1, 6, 2, 2, 2, 2, 2 lines). Plain characters ÷ capacity does not,
  because whole words wrap.
- Overflow: the title wrapped to 3 lines in a box sized for 2 and ran into
  the body. The paragraph's sixth line reached the box's bottom edge. The
  eighth bullet line fell below its box. Table rows grew from the
  requested 40 pt to 43.2 pt (1.2 × 24 + 14.4), and a read still reports
  40 pt.
- Reads give every shape as 3,000,000 EMU with the real size in the
  transform scale. A placeholder's style reads back empty where it equals
  the layout's.
- The 1.59 scale is the same on both axes, and Beamer's line pitch (24 on
  20 pt) is also 1.2. So the copy keeps the PDF's characters per line and
  lines per frame, up to the font difference between Latin Modern Sans and
  Arial. That difference was not measured [verify].

**Sources** (accessed 2026-12-26)
- Beamer user guide v3.78 (§5.1, §5.2, §5.5, §5.6, §8.3):
  https://mirrors.ctan.org/macros/latex/contrib/beamer/doc/beameruserguide.pdf
- moloch: https://ctan.org/pkg/moloch, https://github.com/jolars/moloch
  (README; `beamercolorthememoloch.dtx`, `beamercolorthememoloch-highcontrast.dtx`)
- J. Larsson, "Moloch: a modern Beamer theme", TUGboat 47(1), 2026:
  https://tug.org/TUGboat/tb47-1/tb145larsson-moloch.pdf
- metropolis: https://ctan.org/pkg/beamertheme-metropolis,
  https://github.com/matze/mtheme
- focus: https://ctan.org/pkg/beamertheme-focus
- ltx-talk: https://ctan.org/pkg/ltx-talk
- LaTeX tagging status: https://latex3.github.io/tagging-project/tagging-status/
- Google Slides API reference:
  https://developers.google.com/workspace/slides/api/reference/rest/v1/presentations/request,
  https://developers.google.com/workspace/slides/api/reference/rest/v1/presentations.pages,
  https://developers.google.com/workspace/slides/api/reference/rest/v1/presentations.pages/shapes,
  https://developers.google.com/workspace/slides/api/reference/rest/v1/presentations.pages/text,
  https://developers.google.com/workspace/slides/api/reference/rest/v1/presentations.pages/tables,
  https://developers.google.com/workspace/slides/api/reference/rest/v1/presentations.pages/other
- Google Slides API guides:
  https://developers.google.com/workspace/slides/api/concepts/text,
  https://developers.google.com/workspace/slides/api/concepts/transforms,
  https://developers.google.com/workspace/slides/api/guides/styling
- Anthropic skills: https://github.com/anthropics/skills (pptx:
  https://github.com/anthropics/skills/blob/main/skills/pptx/SKILL.md);
  local `~/.claude/skills/{pptx,theme-factory,canvas-design,frontend-design}`
- Public Beamer skills:
  https://github.com/aspi6246/Claude-Code-Skills-for-Academics (beamer-check),
  https://github.com/WILLOSCAR/research-units-pipeline-skills (beamer-compile-qa),
  https://github.com/scdenney/open-science-skills (plugin/skills/beamer)
- J. K. Garner, M. P. Alley, "How the design of presentation slides affects
  audience comprehension: A case for the assertion–evidence approach",
  Int. J. Eng. Educ. 29(6), 1564–1579, 2013:
  http://www.writing.engr.psu.edu/ae_comprehension.pdf
- M. Alley et al., Technical Communication 53(2), 2006 (OpenAlex W3152677673)
  and R. E. Mayer, R. Moreno, Educational Psychologist 38(1), 2003,
  doi:10.1207/s15326985ep3801_6: metadata only [verify]
- WCAG 2.2 (contrast ratio, relative luminance, SC 1.4.1, 1.4.3, 1.4.11):
  https://www.w3.org/TR/WCAG22/
- Paul Tol's Notes, colour schemes: https://sronpersonalpages.nl/~pault/
- Local: `skills/slides/`, `skills/harness/figcritic.py`,
  `skills/voice/scripts/{measure_figure.py,voice.py}`,
  `skills/figures/references/critic.md`, `skills/figures/vendor/`,
  `skills/experiment-report/references/google.md`, the two earlier briefs;
  poppler 22.02 `pdftotext -bbox-layout` on the template (scratch build).
