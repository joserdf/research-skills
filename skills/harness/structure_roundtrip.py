# /// script
# requires-python = ">=3.10,<3.15"
# dependencies = ["rdkit==2026.3.6"]
# ///
"""Read a molecule back from an RDKit drawing and compare it with its input.

    uv run --script structure_roundtrip.py DRAWING INPUT

DRAWING is an SVG or a PNG that RDKit drew with the molecule's metadata: a
PNG from MolDraw2DCairo has it by default (drawOptions().includeMetadata); an
SVG from MolDraw2DSVG has it only after drawer.AddMoleculeMetadata(mol), which
needs the 2D coordinates of rdMolDraw2D.PrepareMolForDrawing(mol). INPUT is a
.smi (the first word of the first line), a .mol or an .sdf (its first
record). It prints one JSON object: "drawn" and "input", the canonical
isomeric SMILES of each, and "same", whether they are equal. figcritic.py
runs it on every 2D structure before the critic sees it.
"""

import json
import sys

from rdkit import Chem


def read_input(path):
    if path.endswith(".smi"):
        with open(path, encoding="utf-8") as handle:
            return Chem.MolFromSmiles(handle.read().split()[0])
    if path.endswith(".sdf"):
        return next(iter(Chem.SDMolSupplier(path)), None)
    return Chem.MolFromMolFile(path)


def read_drawing(path):
    if path.endswith(".png"):
        return Chem.MolFromPNGFile(path)
    with open(path, encoding="utf-8") as handle:
        return Chem.MolFromRDKitSVG(handle.read())


def main():
    drawing, source = sys.argv[1:3]
    drawn, given = read_drawing(drawing), read_input(source)
    if drawn is None:
        print("structure_roundtrip: {} holds no RDKit molecule metadata".format(drawing), file=sys.stderr)
        return 2
    if given is None:
        print("structure_roundtrip: cannot read a molecule from {}".format(source), file=sys.stderr)
        return 2
    smiles = [Chem.MolToSmiles(molecule) for molecule in (drawn, given)]
    print(json.dumps({"drawn": smiles[0], "input": smiles[1], "same": smiles[0] == smiles[1]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
