---
name: drawio
description: "Vendored copy of draw.io's diagram skill, changed for research-skills. The figures skill sends you here for a figure of kind external drawn in draw.io: author it as Mermaid or draw.io XML, keep the source and the .drawio, and export figures/<name>.pdf with the draw.io desktop CLI."
---

> **Changed copy.** This file is draw.io's `plugins/claude-code/skills/drawio/SKILL.md`
> (jgraph/drawio-mcp, Apache-2.0), changed for research-skills; `NOTICE` lists
> the source commit and every change. Where this file and the `figures` skill
> differ, the `figures` skill wins.

# Draw.io Diagram Skill

Generate draw.io diagrams as native `.drawio` files. Author each diagram either as **Mermaid** (concise text that draw.io converts to editable shapes and connectors and lays out) or as **draw.io XML** directly. Optionally auto-layout XML with **ELK**, and export to PNG/SVG/PDF with the diagram XML embedded (so the file stays editable in draw.io).

**In research-skills.** A draw.io figure is of kind `external` in the `figures` skill. Its plan (`figures/<name>.plan.md`) is approved before you draw, and it pins the source (`figures/<name>.mmd` or `figures/<name>.drawio`). Its Build line is the exact `drawio` command, with the version `drawio --version` prints. Every file lives in `figures/` and is kept: the `.mmd` (when authored as Mermaid), the `.drawio` and the export. The export is `figures/<name>.pdf` (or `.png` / `.svg`), with no double extension, because the figures tools find a figure's plan and critique by its name. Only the desktop CLI builds a figure. Nothing in the build path uses the network, a browser URL or an MCP server.

## Authoring: Mermaid or XML?

Converted Mermaid is a native `.drawio` file, laid out automatically, which is far more reliable than hand-positioning cells in XML.

| Author as | Best for | Needs |
|-----------|----------|-------|
| **Mermaid** | Flowcharts, sequence, class, state, ER, gantt, mindmap, timeline, user journey, quadrant, C4, git graph, pie, and other standard types | The desktop CLI to convert it |
| **XML** | Custom styling, precise/hand positioning, specific shape libraries (AWS, Azure, network, UML detail…) | Nothing (optional ELK `--layout` needs the CLI) |

- **Prefer Mermaid** for the standard types above.
- **Use XML** for precise control. For XML the CLI can apply an [ELK auto-layout](#elk-layout-for-xml) instead of you computing coordinates.

If you're unsure whether the desktop CLI is present, detect it first (see [Locating the CLI](#locating-the-cli)).

## The pipeline

Every diagram becomes a native `.drawio` file first, then is delivered in the requested output format, whether you authored Mermaid or XML.

1. **Author → `.drawio`**
   - **Mermaid**: write the Mermaid to `figures/<name>.mmd`, then convert it with the CLI:
     ```bash
     drawio -x -f xml -o figures/<name>.drawio figures/<name>.mmd
     ```
     Keep the `.mmd`: it is the source the plan pins.
   - **XML**: write the mxGraphModel XML to `figures/<name>.drawio` (see [XML format](#xml-format)), then run the [repair pass](#repair-pass) on it. Optionally apply an [ELK layout](#elk-layout-for-xml).
2. **Export** (identical for both sources) from the `.drawio`, with embedded XML, and keep the `.drawio`:
   ```bash
   drawio -x -f pdf -e -b 10 -o figures/<name>.pdf figures/<name>.drawio
   ```
   Use `-f png` or `-f svg` with the same name when the plan asks for it.
3. **Check it** with the `figures` skill's critic rounds; there is nothing to open by hand.

**Always convert Mermaid to `.drawio` first, then export**: direct `.mmd` → PNG with `-e` crashes in current draw.io Desktop.

Without the desktop CLI there is no draw.io figure: tell the user that the draw.io desktop app is needed, or plan the figure as a TikZ diagram instead. The upstream Chrome converter (`scripts/mermaid-to-drawio.js`) and its `--link` mode are not in this copy: they download draw.io's scripts or open app.diagrams.net.

## ELK layout for XML

The CLI's `--layout` step auto-positions XML-authored diagrams with the same ELK layouts as the editor's *Arrange ▸ Layout* menu. Generate the cells with approximate (or even `0,0`) positions and get the graph *structure* — nodes and edges — right. Use `verticalFlow` / `horizontalFlow` for flow-style diagrams and `organic` for networks. Mermaid-authored diagrams are already laid out — don't add `--layout`.

Lay out in place after you write the file (reading and overwriting the same path is supported), or combine layout with export in one call:

```bash
drawio -x -f xml --layout verticalFlow -o diagram.drawio diagram.drawio
drawio -x -f pdf -e -b 10 --layout verticalFlow -o diagram.pdf diagram.drawio
```

A layout combined with an export changes only the export. For a figure, lay out the `.drawio` in place first, so the kept `.drawio` matches the PDF.

### Layout presets

| Name | Layout |
|------|--------|
| `verticalFlow` | Layered, top-to-bottom — flowcharts, pipelines |
| `horizontalFlow` | Layered, left-to-right |
| `verticalTree` | Tree, top-down — hierarchies, org charts |
| `horizontalTree` | Tree, left-to-right |
| `radialTree` | Radial tree |
| `organic` | Force-directed — networks, mind-map-like graphs |

### Custom layout JSON

For finer control, pass a JSON **array** (starting with `[`) instead of a preset name — the format of the editor's custom-layout dialog:

```bash
drawio -x -f xml --layout '[{"layout":"elkLayered","config":{"elk.direction":"RIGHT"}}]' -o diagram.drawio diagram.drawio
```

Each entry is `{"layout": <algorithm>, "config": { … }}`. Algorithms: `elkLayered`, `elkTree`, `elkRadial`, `elkOrganic`, `elkStress`, `elkBox`. Config entries starting with `elk.` are ELK options, e.g. `elk.direction` (`UP` / `DOWN` / `LEFT` / `RIGHT`), `elk.spacing.nodeNode`, `elk.layered.spacing.nodeNodeBetweenLayers`; `edgeStyle` (e.g. `orthogonal`) and `corners` (e.g. `rounded`) control connector rendering.

### Orthogonal edge routing

`--layout libavoid` routes the **edges** orthogonally around the shapes (*Arrange ▸ Layout ▸ Orthogonal Routing*) without moving any vertex. Run it in place on hand-positioned XML whose connectors cross shapes; skip it after a flow/tree preset, which already routes its edges:

```bash
drawio -x -f xml --layout libavoid -o diagram.drawio diagram.drawio
```

## Mermaid syntax reference

When authoring Mermaid, read and follow the shared Mermaid reference (all supported diagram types plus flowchart styling — `style`, `classDef`, `linkStyle`). This copy points at the commit it was taken from, so the reference matches it:

https://raw.githubusercontent.com/jgraph/drawio-mcp/ff097cca30c8de99c0c3233c1bccecc0220588f5/shared/mermaid-reference.md

Reading it is the only network use, and it is not part of the build.

Match the language of the diagram labels to the language of the text the figure goes into.

## Output format

The plan names the format; a figure for a LaTeX report or paper is a PDF. PNG, SVG and PDF are exported with `-e` (`--embed-diagram`), so draw.io opens them as editable diagrams; `jpg` can't embed the XML and is never used. Colours and fonts follow the figure profile or the baseline the plan names, set in each cell's `style` (`fillColor`, `strokeColor`, `fontColor`, `fontFamily`, `fontSize`).

The upstream browser URL output (`app.diagrams.net/#R…`) is not in this copy: it puts the diagram in a URL and opens it in a browser.

## draw.io CLI

The draw.io desktop app's command-line interface **converts Mermaid** to `.drawio`, applies **ELK layouts** (`--layout`), and **exports** to PNG/SVG/PDF. All three need the desktop app installed.

### Locating the CLI

Detect the environment first, then locate the CLI. On Windows (native and WSL2) the installer does **not** put draw.io on PATH and the install directory is user-selectable, so work through the whole fallback chain before concluding the CLI is absent.

#### WSL2 (Windows Subsystem for Linux)

WSL2 is detected when `/proc/version` contains `microsoft` or `WSL`:

```bash
grep -qi microsoft /proc/version 2>/dev/null && echo "WSL2"
```

On WSL2, use the Windows draw.io Desktop executable via `/mnt/c/...`:

```bash
DRAWIO_CMD="/mnt/c/Program Files/draw.io/draw.io.exe"
```

Double-quote the path so the space in `Program Files` stays part of it. Do **not** wrap it in backticks — in bash that is command substitution, which would *execute* the binary instead of storing its path.

If the default path doesn't exist, try the per-user install `"/mnt/c/Users/$WIN_USER/AppData/Local/Programs/draw.io/draw.io.exe"`. If neither exists, the install is on another drive or in a custom directory:

```bash
# Program Files on the other drives (D:, E:, …)
ls /mnt/*/Program\ Files/draw.io/draw.io.exe 2>/dev/null | head -1

# Registry — the installer records the directory the user picked
for REG_PATH in 'HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall' \
                'HKLM\Software\Microsoft\Windows\CurrentVersion\Uninstall' \
                'HKLM\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall'; do
  WIN_DIR=$(reg.exe query "$REG_PATH" /s /v InstallLocation 2>/dev/null |
            grep -i 'REG_SZ.*draw\.io' | head -1 |
            sed 's/.*REG_SZ[[:space:]]*//' | tr -d '\r')
  [ -n "$WIN_DIR" ] && DRAWIO_CMD="$(wslpath -u "${WIN_DIR%\\}")/draw.io.exe" && break
done
```

#### macOS and Linux

- **Linux (native)**: `drawio`, typically on PATH via snap/apt/flatpak — confirm with `which drawio`
- **macOS**: this prints the first of `drawio` on PATH (Homebrew), `/Applications`, the per-user `~/Applications` and Spotlight, or nothing if draw.io is absent:

```bash
{ command -v drawio; ls /Applications/draw.io.app/Contents/MacOS/draw.io ~/Applications/draw.io.app/Contents/MacOS/draw.io
  mdfind "kMDItemCFBundleIdentifier == 'com.jgraph.drawio.desktop'" | sed 's|$|/Contents/MacOS/draw.io|'; } 2>/dev/null | head -1
```

Call the binary inside the `.app`: a copy or symlink outside it dies with `Unable to find helper app`.

#### Windows (native, non-WSL2)

A missing PATH entry or a non-`C:` install drive is normal, not a sign that draw.io is missing. Save this as `find-drawio.ps1`: it checks PATH (the executable is `draw.io.exe`, with a dot), the default and per-user install paths, the registry's uninstall entries and `Program Files\draw.io` on every drive, in that order, and prints the first executable it finds, or nothing if draw.io really is not installed:

```powershell
$c = @()
$c += (where.exe draw.io 2>$null)
$c += "$env:ProgramFiles\draw.io\draw.io.exe", "$env:LOCALAPPDATA\Programs\draw.io\draw.io.exe"
$c += Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*',
                       'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*',
                       'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*' -ErrorAction SilentlyContinue |
      Where-Object { $_.DisplayName -like '*draw.io*' } |
      ForEach-Object { if ($_.InstallLocation) { Join-Path $_.InstallLocation 'draw.io.exe' } else { ($_.DisplayIcon -split ',')[0] } }
$c += (Get-PSDrive -PSProvider FileSystem).Root | ForEach-Object { Join-Path $_ 'Program Files\draw.io\draw.io.exe' }
$c | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
```

From a bash or cmd shell, run it with:

```bash
powershell.exe -NoProfile -ExecutionPolicy Bypass -File find-drawio.ps1
```

Quote the resulting path on every call — it almost always contains spaces:

```
& "D:\Program Files\draw.io\draw.io.exe" -x -f xml -o diagram.drawio diagram.mmd
```

Only once every step comes up empty should you treat the CLI as absent and tell the user (see [The pipeline](#the-pipeline)). When you find it outside PATH, mention that adding its folder (e.g. `D:\Program Files\draw.io`) to PATH makes it discoverable next time, and write the full path in the plan's Build line.

### Export command

```bash
drawio -x -f <format> -e -b 10 -o "<output>" "<input.drawio>"
```

On WSL2, call the Windows executable, e.g. `"/mnt/c/Program Files/draw.io/draw.io.exe" -x -f pdf -e -b 10 -o "figures/<name>.pdf" "figures/<name>.drawio"`. The convert and layout commands are in [The pipeline](#the-pipeline) and [ELK layout for XML](#elk-layout-for-xml).

Key flags:
- `-x` / `--export`: export mode (also used for Mermaid conversion and layouts)
- `-f` / `--format`: output format (`xml`, png, svg, pdf, jpg) — use `xml` to produce a `.drawio` from Mermaid or a layout
- `--layout`: run a layout before writing the output — an ELK preset name, `libavoid` edge routing, or a custom-layout JSON array
- `--mermaid-image 1`: Mermaid as one static image cell instead of editable shapes — only when the user explicitly asks for that
- `-e` / `--embed-diagram`: embed diagram XML in the output (PNG, SVG, PDF only)
- `-o` / `--output`: output file path
- `-b` / `--border`: border width around diagram (default: 0)
- `-t` / `--transparent`: transparent background (PNG only)
- `-s` / `--scale`: scale the diagram size
- `--width` / `--height`: fit into specified dimensions (preserves aspect ratio)
- `-a` / `--all-pages`: export all pages (PDF only)
- `-p` / `--page-index`: select a specific page (1-based)
- `--disable-gpu`: skip GPU initialisation, when a command dies with `GPU process isn't usable` (see [Troubleshooting](#troubleshooting))

## File naming

- Use the figure's name from its plan: a descriptive, lowercase, hyphenated name (e.g., `login-flow`, `database-schema`)
- `figures/<name>.mmd` (Mermaid source), `figures/<name>.drawio`, and one export `figures/<name>.pdf` (or `.png` / `.svg`), with no double extension

## XML format

A `.drawio` file is native mxGraphModel XML, the same format the CLI converts Mermaid to.

### Basic structure

Every diagram must have this structure:

```xml
<mxGraphModel adaptiveColors="auto">
  <root>
    <mxCell id="0"/>
    <mxCell id="1" parent="0"/>
  </root>
</mxGraphModel>
```

- Cell `id="0"` is the root layer
- Cell `id="1"` is the default parent layer
- All diagram elements use `parent="1"` unless using multiple layers
- **Cells inside a container** use `parent="<container_id>"` and coordinates relative to that container
- **Edges belong to the innermost container that holds BOTH endpoints** — same container (at any nesting depth) → that container's id; one end outside every container → `parent="1"`. An auto-layout reads an edge's coordinates in its parent's frame, so an edge parked further out than its endpoints is laid out in the wrong place

### CRITICAL: XML well-formedness

- **NEVER include ANY XML comments (`<!-- -->`) in the output.** They waste tokens and can cause parse errors.
- Escape special characters in attribute values: `&amp;`, `&lt;`, `&gt;`, `&quot;`
- Always use unique `id` values for each `mxCell`
- Every edge needs a child `<mxGeometry relative="1" as="geometry" />` — a self-closing edge `mxCell` doesn't render

### Repair pass

Run this right after writing XML to a `.drawio` file, before any layout or export. It fixes the slips that make draw.io reject a diagram: text around the diagram (a code fence, a sentence, a stray closing tag), `<` or a stray `&` in an attribute value (an HTML label, "R&D", `&nbsp;`), and the default layer as its own parent (`<mxCell id="1" parent="1"/>`, which hides everything). It changes nothing in a well-formed file and needs only Node.js (skip it without `node`). Replace `DIAGRAM.drawio` with the actual filename:

```bash
node -e '
const fs = require("fs");
const file = process.argv[1];
let xml = fs.readFileSync(file, "utf8");
const diagram = xml.match(/<mxfile[\s\S]*?<\/mxfile>|<mxGraphModel[\s\S]*?<\/mxGraphModel>/);
if (diagram && xml.trim() !== diagram[0]) xml = diagram[0];
xml = xml.replace(/="([^"]*)"/g, function(m, v)
{
  return "=\"" + v.replace(/</g, "&lt;").replace(/&(?!(?:amp|lt|gt|quot|apos|#[0-9]+|#x[0-9a-fA-F]+);)/g, "&amp;") + "\"";
});
xml = xml.replace(/<mxCell id="([^"]+)" parent="\1"\s*\/>/g, "<mxCell id=\"$1\" parent=\"0\"/>");
fs.writeFileSync(file, xml);
' "DIAGRAM.drawio"
```

## XML reference

Before authoring XML, read and follow the condensed XML rules — skeleton, vertex and edge templates, labels, shapes, the layout grid, containers, swimlanes and edge styles (pinned to the commit this copy was taken from):
https://raw.githubusercontent.com/jgraph/drawio-mcp/ff097cca30c8de99c0c3233c1bccecc0220588f5/shared/xml-essentials.md

They cover most diagrams. Only when a diagram needs layers, tags, metadata and placeholders, tables, cross-functional grids or dark-mode colors, also read the full XML reference (it describes the draw.io MCP servers: their `search_shapes` tool has no counterpart here, see [below](#shapes-and-icons); for `postLayout` / `routing` use the CLI's [`--layout`](#elk-layout-for-xml)):
https://raw.githubusercontent.com/jgraph/drawio-mcp/ff097cca30c8de99c0c3233c1bccecc0220588f5/shared/xml-reference.md

### Shapes and icons

Use draw.io's basic shapes for scientific figures. Never guess `mxgraph.*` names for cloud, network or brand icons. The upstream lookup script (`scripts/find-shapes.js`) is not in this copy, because it queries draw.io's online index. When a figure needs such an icon, ask the user to place it in the draw.io app. The figure then becomes `hand-made` in the `figures` skill, signed off by the user.

## Troubleshooting

| Problem | Cause | Solution |
|---------|-------|----------|
| draw.io CLI not found | Desktop app not installed or not on PATH | Work through [Locating the CLI](#locating-the-cli); if it's really absent, tell the user that the draw.io desktop app is needed, or plan the figure as a TikZ diagram |
| Blank diagram from Mermaid | Misspelled type keyword, or a syntax error (bad node ID, unquoted label) | Check the [Mermaid reference](#mermaid-syntax-reference); the first non-directive line's keyword selects the diagram type |
| Layout does nothing / errors | Unknown preset name, custom JSON not an array, or a desktop build too old for `--layout` / `.mmd` input | Use a [preset](#layout-presets) or a JSON array starting with `[`; on an old desktop build, author as XML with explicit positions and tell the user updating draw.io Desktop enables Mermaid conversion and layouts |
| Export produces empty/corrupt file, or the diagram looks blank | Invalid XML, or missing root cells `id="0"` and `id="1"` | Run the [repair pass](#repair-pass) and check the [basic structure](#basic-structure) |
| `GPU process isn't usable. Goodbye.` during convert/layout/export | Electron cannot start a GPU process — typical on Windows remote-desktop sessions, VMs, and CI runners. The `os_crypt` / `Failed to decrypt` lines printed before it are unrelated noise | Retry the same command with `--disable-gpu` added (and write it in the plan's Build line); draw.io Desktop's own `--disable-acceleration` switch has the same effect |
