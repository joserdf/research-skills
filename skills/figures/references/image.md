# Kind: image

A raster image from an instrument or a camera: a micrograph, a gel or blot,
a photograph.

## Tool

The `images` skill (`../images/SKILL.md`): `images.py crop` and
`images.py scalebar`, each with a provenance file that chains every step back
to the original. Its Integrity rules are the faithfulness rules the critic
applies to this kind.

## Files

- `figures/inputs/<original>` as it came from the instrument, never edited.
- `figures/<name>.sh`: the chain of `images.py` commands, in order.
- `figures/<name>.png` (or `.tif`), its `.provenance.json`, and
  `figures/<name>.plan.md`: Inputs the original and the `.sh`; Build
  `bash figures/<name>.sh` with the Pillow version from the provenance file.

## Rules

- Pixel size from the instrument's metadata; the scale bar's length in the
  caption.
- At least `[raster]` `min_dpi` (300) at the printed width, with no
  upsampling.
- `image_metadata.py` in `vendor/scientific-visualization/scripts/` reports
  the size, the dpi at a target width and the colour mode of a file:
  `uv run --with pillow==13.0.0 --with pypdf python3 vendor/scientific-visualization/scripts/image_metadata.py <file>`.
- Panels of several images: a composite (`composite.md`) of the separate
  image figures, each with its own provenance.
