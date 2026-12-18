# Kind: external

A figure drawn by an outside tool from a source file kept in `figures/`:
draw.io, Inkscape, Mermaid, Graphviz. The tool's command line builds it;
nobody edits the export.

## draw.io

`vendor/drawio/SKILL.md` (draw.io's own skill, a changed copy). Author the
diagram as Mermaid (`figures/<name>.mmd`) or draw.io XML
(`figures/<name>.drawio`), and export with the desktop CLI:

```
drawio -x -f xml -o figures/<name>.drawio figures/<name>.mmd
drawio -x -f pdf -e -b 10 -o figures/<name>.pdf figures/<name>.drawio
```

Build holds both commands and `drawio --version`. Without the desktop CLI,
tell the user, or plan the figure as a TikZ diagram (`diagram.md`).

## Inkscape (SVG)

A drawing kept as `figures/<name>.svg`, exported with
`inkscape figures/<name>.svg --export-type=pdf --export-filename=figures/<name>.pdf`
(the version from `inkscape --version` in Build). Text stays text
(`--export-text-to-path` only when a font cannot be embedded, and then say
so in the plan). When the SVG is edited by hand in Inkscape's window, the
figure is `hand-made`, not external.

## Other tools

Graphviz (`dot -Tpdf`), Mermaid CLI (`mmdc`) and the like: the source in
`figures/`, the exact command and the tool's version in Build, no network in
the build (the Mermaid CLI's headless browser must not fetch anything).

## Rules

- Inputs: the source file (`.mmd`, `.drawio`, `.svg`, `.dot`), never only
  the export.
- Fonts, sizes and colours follow the profile or the baseline; the critic
  measures the export like any figure.
