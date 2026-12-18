# PyMOL render of figures/NAME.png. Build:
#   pymol -cqk figures/NAME.pml
# (-c no GUI, -q quiet, -k no .pymolrc or plugins, so nothing outside this
# file changes the picture). Run it from the folder that holds figures/.
# Replace NAME, the structure file and the selections; keep the order:
# load, represent, colour, view, render settings, png.

load figures/inputs/STRUCTURE.cif, mol
remove solvent

hide everything
show cartoon, mol and polymer
show sticks, mol and organic
set cartoon_transparency, 0
set stick_radius, 0.2

# Colours: hex codes from the figure profile's palette, or the baseline's.
color 0xBBBBBB, mol and polymer
color 0x4477AA, mol and organic and elem C

# The camera: in a PyMOL session with this file loaded, orient the view and
# run get_view; paste the 18 numbers here. Never rely on orient or zoom at
# render time: they depend on the PyMOL version.
set_view (\
     1.000000000,    0.000000000,    0.000000000,\
     0.000000000,    1.000000000,    0.000000000,\
     0.000000000,    0.000000000,    1.000000000,\
     0.000000000,    0.000000000,  -50.000000000,\
     0.000000000,    0.000000000,    0.000000000,\
    40.000000000,   60.000000000,  -20.000000000 )

# Render settings, from the figure profile's [render] (background, ray, dpi).
bg_color white
set ray_opaque_background, 1
set antialias, 2
set ray_trace_mode, 0
set ray_shadows, 0
set orthoscopic, 1

# The printed width in cm and the dpi: the picture is drawn at its own size.
png figures/NAME.png, width=8.9cm, dpi=300, ray=1
