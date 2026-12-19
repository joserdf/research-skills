# Kind: structure

A 2D chemical structure drawn by RDKit from a molecule file. For a 3D
structure, see `render.md`.

## Files

- `figures/inputs/<molecule>.smi` (or `.mol`, `.sdf`): the molecule, the
  single source of truth. A `.smi` holds the SMILES as the first word.
- `figures/<name>.structure.py`, a copy of `assets/structure.py` with
  INPUT, OUTPUT and the printed size set.
- `figures/structure.json` when the figure profile has `[structure]`
  (`voice.py figures` writes it).
- `figures/<name>.png` or `figures/<name>.svg`, and
  `figures/<name>.plan.md`; Inputs the molecule file, the script and
  `structure.json` when it exists.

## Build

`uv run --script figures/<name>.structure.py`, with the RDKit version it
prints in Build (`RDKit 2026.03.6`). The script:

- prepares the molecule with `PrepareMolForDrawing` (2D coordinates,
  wedges from the stereochemistry);
- applies `structure.json`: the atom palette, ACS 1996 mode, and the
  `fixedBondLength`, `bondLineWidth` and `minFontSize` options;
- draws at the printed size (mm / 25.4 * dpi);
- writes the molecule's metadata into the drawing: a Cairo PNG carries it
  by default; an SVG needs `AddMoleculeMetadata`, called before
  `FinishDrawing`.

`figcritic.py round` reads the drawing back with `structure_roundtrip.py`
and compares the canonical isomeric SMILES with the input. A mismatch (a lost
stereocentre, a wrong charge) is an open faithfulness finding.

## Rules

- Never draw a structure by hand in ChemDraw or a GUI and call it this
  kind: that is `hand-made`, with Source and a sign-off.
- Several molecules in one figure: one drawing each, placed by a composite
  (`composite.md`), so that each can be read back.
- Labels (names, compound numbers) go in the composite or the caption, not
  inside the RDKit drawing, unless the plan says so.
