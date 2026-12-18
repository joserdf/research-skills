---
name: blender
description: Render a 3D molecular structure as a figure with Blender and Molecular Nodes from a locked Python script, headless, at its printed size, so that a rebuild gives the same file - for the figures skill's render kind. Use when a figure of a report, a paper, slides or a poster needs a Blender render of a structure (Cycles lighting, materials, a cover-style picture) rather than PyMOL or ChimeraX.
---

# Blender renders with Molecular Nodes

A Blender render is a figure of kind `render` in the `figures` skill. That
skill owns the plan, the pin and the critic rounds; this one says how to
build the picture. For PyMOL or ChimeraX, see the `molrender` skill: they are
quicker to set up, and enough for most figures of a paper. Choose Blender
when the plan asks for what they cannot do (soft global lighting, materials,
depth of field).

Paths that start with `assets/` are inside this skill's folder. Run every
command from the folder that holds `figures/`.

## How it runs

Blender is not installed for this: uv installs it as the `bpy` Python
module, with Molecular Nodes, at the versions the script pins.

- `assets/render_mn.py` is the template. Copy it to
  `figures/<name>.render.py`. Its header pins `molecularnodes==520.3.0` and
  `bpy==5.2.5` (Blender 5.2.5 LTS, Python 3.13; uv fetches that Python), and
  an `exclude-newer` date so that their own dependencies resolve the same
  way later.
- Lock it once: `uv lock --script figures/<name>.render.py` writes
  `figures/<name>.render.py.lock` with every package's version and hash.
- Build: `uv run --locked --script figures/<name>.render.py`. The first run
  downloads about 500 MB (bpy is 384 MB). The script prints the line for
  Build: `blender 5.2.5 LTS (bpy), molecularnodes 520.3.0`.
- Inputs: the structure file in `figures/inputs/`, the script and its lock.
- A protein of about 500 residues (PDB 1B3H) in cartoon, at 1051 x 788 px
  and 64 samples, took about 25 s on a CPU.

## What the template fixes, and why

- **The structure is a local file.** `Molecule.fetch` downloads from the PDB
  at build time; never use it in a build.
- **Same file on every build.** Cycles runs on the CPU with a fixed seed
  (`scene.cycles.seed`), and the script removes the PNG text chunks in which
  Blender stamps the render date and timings. Two builds of the template
  gave the same sha256. On a GPU, or with another Blender version, the
  pixels can change: say so in Build when you change the device.
- **Colours as given.** Blender's default view transform (AgX) maps white
  to grey and desaturates the palette. The template sets `Standard`, so the
  background is white and the hex codes from the profile's palette come out
  as written (lit surfaces are still shaded by the lighting).
- **Printed size.** Resolution in pixels = printed mm / 25.4 * dpi, from
  `[render]` `dpi` (300 at least). The document includes the PNG without
  scaling.
- **The view.** `canvas.look_at(molecule, viewpoint=...)` frames what is
  styled. A viewpoint is a principal axis (`"front"`, `"top"`, ...) or three
  Euler angles in degrees; write the one you chose in the script. Do not use
  the experimental automatic viewpoints (`"pca"`, `"entropy"`, ...): they can
  change between versions.

## The figure profile

| `[render]` key | In the script |
|---|---|
| `background = white` | `film_transparent = False`, `canvas.background = (1, 1, 1, 1)` |
| `background = transparent` | `film_transparent = True` |
| `supersample = N` | more Cycles samples (`SAMPLES`): noise, not edges, is the limit here |
| `dpi = N` | `DPI` |
| `ray` | Cycles always traces rays; nothing to set |

## Caveats

- Molecular Nodes' Python API is marked experimental. Keep the pinned
  versions; before raising them, rebuild a figure and compare.
- Neither Blender nor Molecular Nodes is copied into this repository; they
  are installed by uv when a figure is built.
- Styles: `add_style("cartoon" | "ribbon" | "sticks" | "ball_and_stick" |
  "spheres" | "surface", selection=..., color=(r, g, b, a))`; selections are
  MDAnalysis selection phrases. `hide="element H"` on `load` hides hydrogens
  from every style.
