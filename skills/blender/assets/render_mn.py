# /// script
# requires-python = ">=3.13,<3.14"
# dependencies = ["molecularnodes==520.3.0", "bpy==5.2.5"]
#
# [tool.uv]
# exclude-newer = "2026-12-04T00:00:00Z"
# ///
"""Blender render of figures/NAME.png with Molecular Nodes. Build:

    uv run --script figures/NAME.render.py

Run it from the folder that holds figures/. uv installs Blender as the bpy
module (Python 3.13, no Blender application needed) and Molecular Nodes, at
the versions above; the script prints both for the plan's Build line.
Replace NAME, the structure file, the styles and the view; keep the order:
canvas, load, style, camera, snapshot. Molecular Nodes' Python API is marked
experimental: keep the pinned versions, and check a new version against this
script before changing them.

The structure is a local file listed in the plan's Inputs. Never use
Molecule.fetch here: it downloads at build time.
"""

import struct
import sys
from importlib import metadata

import bpy
import molecularnodes as mn

OUTPUT = "figures/NAME.png"
STRUCTURE = "figures/inputs/STRUCTURE.cif"

# Printed width and height in mm, and the dpi, from the figure profile's
# [render] (or the baseline): pixels = mm / 25.4 * dpi (89 mm at 300 dpi =
# 1051 px).
WIDTH_MM, HEIGHT_MM, DPI = 89.0, 66.75, 300
RESOLUTION = (round(WIDTH_MM / 25.4 * DPI), round(HEIGHT_MM / 25.4 * DPI))

# Cycles samples and a fixed seed, so that a rebuild gives the same picture.
SAMPLES, SEED = 64, 0

# Colours as RGBA in 0-1: hex codes from the profile's palette, or the
# baseline's (#4477AA, #BBBBBB).
BLUE = (0x44 / 255, 0x77 / 255, 0xAA / 255, 1.0)
GREY = (0xBB / 255, 0xBB / 255, 0xBB / 255, 1.0)


def drop_png_text(path):
    """Remove the text chunks Blender writes (render date and timings), so
    that the same build gives the same file."""
    with open(path, "rb") as handle:
        data = handle.read()
    kept, at = [data[:8]], 8
    while at < len(data):
        (length,) = struct.unpack(">I", data[at:at + 4])
        end = at + 12 + length
        if data[at + 4:at + 8] not in (b"tEXt", b"zTXt", b"iTXt", b"tIME"):
            kept.append(data[at:end])
        at = end
    with open(path, "wb") as handle:
        handle.write(b"".join(kept))


def main():
    print("Build: blender {} (bpy), molecularnodes {}".format(bpy.app.version_string, metadata.version("molecularnodes")))
    canvas = mn.Canvas(mn.scene.Cycles(samples=SAMPLES), resolution=RESOLUTION)
    scene = bpy.context.scene
    scene.cycles.seed = SEED
    scene.cycles.device = "CPU"
    # Standard keeps the palette's hex codes and a white background as given
    # (Blender's default view transform, AgX, turns white into grey).
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    # Background from [render]: white is opaque white; for transparent, set
    # film_transparent to True.
    scene.render.film_transparent = False
    canvas.background = (1.0, 1.0, 1.0, 1.0)

    molecule = mn.Molecule.load(STRUCTURE, hide="element H")
    molecule.add_style("cartoon", selection="protein", color=GREY)
    molecule.add_style("ball_and_stick", selection="not protein and not resname HOH", color=BLUE)

    # The view: a principal axis ("front", "top", ...) or three Euler angles
    # in degrees, chosen by looking at a few snapshots; record it here.
    canvas.look_at(molecule, viewpoint="front", margin=0.05)
    canvas.snapshot(OUTPUT)
    if OUTPUT.endswith(".png"):
        drop_png_text(OUTPUT)
    print("Wrote {} at {}x{} px".format(OUTPUT, *RESOLUTION))
    return 0


if __name__ == "__main__":
    sys.exit(main())
