---
name: molrender
description: Render a 3D molecular structure (a protein, a complex, a ligand pose) as a figure with PyMOL or ChimeraX from a script, at its printed size, with a fixed view and a record of the tool's version, for the figures skill's render kind. Use when a figure of a report, a paper, slides or a poster shows a 3D structure drawn by PyMOL or ChimeraX.
---

# Molecular renders with PyMOL or ChimeraX

A render is a figure of kind `render` in the `figures` skill. That skill owns
the plan, the pin and the critic rounds; this one says how to build the
picture so that the same command gives the same file again. For Blender with
Molecular Nodes, see the `blender` skill.

Paths that start with `assets/` are inside this skill's folder. Run every
command from the folder that holds `figures/`.

## Rules

- The structure is a file in `figures/inputs/` (`.cif`, `.pdb`, `.sdf`),
  listed in the plan's Inputs. Never fetch it by its PDB id at build time:
  the archive's file can change, and a build must not need the network.
- One script makes the picture: `figures/<name>.pml` for PyMOL,
  `figures/<name>.cxc` for ChimeraX. It is listed in Inputs too. Start from
  `assets/render.pml` or `assets/render.cxc`.
- The view is written in the script as numbers (PyMOL `set_view`, ChimeraX
  `view matrix camera`). `orient`, `zoom` and `view` without arguments
  depend on the tool's version and on what is loaded; use them only to find
  the view in an interactive session, then paste the numbers.
- The picture is drawn at its printed size: width in pixels = printed width
  in mm / 25.4 * dpi (89 mm at 300 dpi = 1051 px). The document includes it
  without scaling.
- No session file (`.pse`, `.cxs`) is an input: it hides what the script
  does and ties the figure to one version.
- The plan's Build line holds the exact command and the version the tool
  prints (see below), for example
  ``Build: `pymol -cqk figures/site.pml` (PyMOL 2.5.0)``.

## The figure profile

The `[render]` section of the figure profile (or the baseline) sets:

| Key | PyMOL | ChimeraX |
|---|---|---|
| `background = white` | `bg_color white`, `set ray_opaque_background, 1` | `set bgColor white`, `transparentBackground false` |
| `background = transparent` | `set ray_opaque_background, 0` | `transparentBackground true` |
| `ray = yes` | `png ..., ray=1` | no ray tracer: `lighting soft` or `full` for shadows |
| `supersample = N` | `set antialias, 2` (its most) | `save ... supersample N` |
| `dpi = N` (300 at least) | `png ..., width=<cm>cm, dpi=N` | width and height in pixels from mm and dpi |

Colours are hex codes from the profile's palette or the baseline's (Paul
Tol's bright: protein grey `#BBBBBB`, ligand carbons `#4477AA`); keep element
colours for heteroatoms so that a reader can read them.

## PyMOL

1. Install: the open-source build from conda-forge (`pymol-open-source`) or
   the system package. Print its version:
   `pymol -cqk -d '/print(cmd.get_version()[0])'`.
   If another Python shadows the one PyMOL was built for (a `python3` first
   in `PATH`), run it with the system `PATH`, e.g.
   `PATH=/usr/bin:/bin pymol ...`, and say so in Build.
2. Copy `assets/render.pml` to `figures/<name>.pml`. Set the structure, the
   selections, the representations and the colours.
3. Find the view: open the script in PyMOL with a window
   (`pymol figures/<name>.pml`), turn the molecule, run `get_view`, and paste
   the 18 numbers into `set_view`. Without a display, load the file in a
   short Python script (`from pymol import cmd`), apply `orient` once, and
   print `cmd.get_view()`; then adjust the numbers by hand.
4. Build: `pymol -cqk figures/<name>.pml`. `-k` skips `.pymolrc` and
   plugins, so nothing outside the script changes the picture.
5. Check that two builds give the same sha256 before you pin.

## ChimeraX

1. Install from UCSF (free for academic, non-profit and personal use; read
   its licence before any other use). Print its version: `chimerax --version`.
2. Copy `assets/render.cxc` to `figures/<name>.cxc` and set the structure,
   selections, styles and colours.
3. Find the view: open the script in ChimeraX, turn the molecule, run
   `view matrix`, and paste the camera's 12 numbers into
   `view matrix camera ...`.
4. Build: `chimerax --nogui --offscreen --exit --script figures/<name>.cxc`.
   `--offscreen` works on Linux only; on other systems run it without
   `--nogui --offscreen` (a window opens and closes) and say so in Build.

## What the critic sees

The critic checks the render against the plan: structure, chains and
ligands shown, representation, colours and view. Write them all in the
plan's Elements and Style, so that a finding can point at the line it
breaks. A scale is rarely meaningful in a perspective render; when the
plan's What it shows needs distances, label them in the picture (PyMOL
`distance`, ChimeraX `distance`) and say so in the caption.
