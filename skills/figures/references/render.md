# Kind: render

A 3D molecular structure drawn by a renderer from a structure file.

## Which tool

- **PyMOL or ChimeraX**: the `molrender` skill (`../molrender/SKILL.md`).
  Templates `render.pml` and `render.cxc`; quick, and enough for most
  figures of a paper.
- **Blender with Molecular Nodes**: the `blender` skill
  (`../blender/SKILL.md`). Template `render_mn.py`, run by uv with Blender
  as a Python module; for soft global lighting or materials.

Ask the user which tool when the plan does not say; recommend PyMOL when it
is installed and the plan needs nothing it cannot do.

## Files

- `figures/inputs/<structure>.cif` (or `.pdb`, `.sdf`): a local file. Never
  fetch by PDB id at build time.
- The script (`figures/<name>.pml`, `.cxc` or `.render.py` with its
  `.lock`), and `figures/<name>.png`.
- `figures/<name>.plan.md`: Inputs the structure and the script (and the
  lock); Build the command and the version the tool prints.

## Rules

- The view is written in the script as numbers or a named axis, never
  found at build time.
- The picture is drawn at its printed size from `[render]` `dpi`; the text
  includes it without scaling.
- Two builds give the same sha256 before you pin; when they cannot (a GPU
  renderer), say so in Build and pin the one you checked.
- The plan's Elements name the chains, ligands, residues, representations
  and colours shown; the critic compares the picture with them.
