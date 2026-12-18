# Kind: screenshot

A picture of a web page or an app's interface.

## Tools

- `vendor/webapp-testing/SKILL.md` (Anthropic's webapp-testing, a changed
  copy): explore the app with Playwright to find the selectors, what to wait
  for and the state to show. Its screenshots are for looking, never for
  `figures/`.
- The `images` skill's `screenshot.py` (`../images/SKILL.md`): captures the
  figure in a fixed browser context and writes a provenance file with the
  browser version and the page's sha256.

## Files

- `figures/<name>.png` and its `.provenance.json`.
- A capture script (`figures/<name>.capture.py`) when the state needs clicks
  or typing.
- `figures/<name>.plan.md`: Inputs the capture script, and what the page is
  built from (a fixture, a data file); Build the command, the app's version
  or commit, and the browser version.

## Text size

The viewport width decides how large the text prints. For a font of F CSS
pixels, printed W mm wide from a viewport of V CSS pixels, the text is
F x W / V x 72 / 25.4 pt. To keep the baseline's 5 pt, V is at most
F x W x 72 / (25.4 x 5): 706 px for a 14 px font printed 89 mm wide. Choose
`--width` from this; `--scale 2` adds pixels, not text size.

## Rules

- Same page, same picture: fixed viewport, light scheme, en-US, UTC,
  reduced motion; no live data, dates or random ids in the region shown, or
  the plan says what changes.
- Crop to what the plan's What it shows needs (`--element`), not the whole
  window with browser chrome.
- No personal data, tokens or internal URLs in the picture.
