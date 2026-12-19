# /// script
# requires-python = ">=3.10,<3.15"
# dependencies = ["rdkit==2026.3.6"]
# ///
"""RDKit drawing of figures/NAME.png (or .svg), a 2D chemical structure. Build:

    uv run --script figures/NAME.structure.py

Run it from the folder that holds figures/. It reads the molecule from
INPUT (a .smi, .mol or .sdf in figures/inputs/), applies figures/structure.json
when it exists (voice.py figures writes it from the profile's [structure];
without it, RDKit's defaults), and draws at the printed size. The drawing
carries the molecule's metadata, so figcritic.py can read it back and compare
it with INPUT. It prints the RDKit version for the plan's Build line.
"""

import json
import os
import sys

from rdkit import Chem, rdBase
from rdkit.Chem.Draw import rdMolDraw2D

INPUT = "figures/inputs/MOLECULE.smi"
OUTPUT = "figures/NAME.png"  # .png (Cairo) or .svg
OPTIONS = "figures/structure.json"

# Printed width and height in mm and the dpi: pixels = mm / 25.4 * dpi.
WIDTH_MM, HEIGHT_MM, DPI = 60.0, 40.0, 300
SIZE = (round(WIDTH_MM / 25.4 * DPI), round(HEIGHT_MM / 25.4 * DPI))
PALETTES = {"default": "useDefaultAtomPalette", "bw": "useBWAtomPalette",
            "cdk": "useCDKAtomPalette", "avalon": "useAvalonAtomPalette"}


def read(path):
    if path.endswith(".smi"):
        with open(path, encoding="utf-8") as handle:
            return Chem.MolFromSmiles(handle.read().split()[0])
    if path.endswith(".sdf"):
        return next(iter(Chem.SDMolSupplier(path)), None)
    return Chem.MolFromMolFile(path)


def main():
    print("Build: RDKit {}".format(rdBase.rdkitVersion))
    molecule = read(INPUT)
    if molecule is None:
        print("structure: RDKit cannot read {}".format(INPUT), file=sys.stderr)
        return 1
    molecule = rdMolDraw2D.PrepareMolForDrawing(molecule)
    svg = OUTPUT.endswith(".svg")
    drawer = rdMolDraw2D.MolDraw2DSVG(*SIZE) if svg else rdMolDraw2D.MolDraw2DCairo(*SIZE)
    options = drawer.drawOptions()
    if os.path.exists(OPTIONS):
        with open(OPTIONS, encoding="utf-8") as handle:
            chosen = json.load(handle)
        if chosen.get("acs1996"):
            rdMolDraw2D.SetACS1996Mode(options, rdMolDraw2D.MeanBondLength(molecule))
        getattr(options, PALETTES[chosen.get("palette", "default")])()
        for name in ("fixedBondLength", "bondLineWidth", "minFontSize"):
            if name in chosen:
                setattr(options, name, type(getattr(options, name))(chosen[name]))
    drawer.DrawMolecule(molecule)
    if svg:
        # Before FinishDrawing, which closes the SVG element.
        drawer.AddMoleculeMetadata(molecule)
    drawer.FinishDrawing()
    if svg:
        with open(OUTPUT, "w", encoding="utf-8") as handle:
            handle.write(drawer.GetDrawingText())
    else:
        with open(OUTPUT, "wb") as handle:
            handle.write(drawer.GetDrawingText())
    print("Wrote {} at {}x{} px".format(OUTPUT, *SIZE))
    return 0


if __name__ == "__main__":
    sys.exit(main())
