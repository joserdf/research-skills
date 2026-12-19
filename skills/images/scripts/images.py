# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow==13.0.0"]
# ///
"""Crop a raster image or draw a scale bar on it, and record what was done.

    uv run --script images.py crop INPUT OUTPUT --box LEFT,TOP,RIGHT,BOTTOM [--dpi N]
    uv run --script images.py scalebar INPUT OUTPUT --um-per-px X --length-um L
        [--corner bottom-right|bottom-left] [--colour white|black] [--dpi N]

Both write OUTPUT (PNG or TIFF, by its extension) and OUTPUT.provenance.json:
the steps from the original image to OUTPUT, each with its input's sha256
and its parameters, the output's sha256 and size, and the Pillow and Python
versions. When INPUT has a provenance file of its own, its steps come first,
so a chain of steps keeps one record back to the original. The pixels are
only cropped or drawn on, never resampled, filtered or adjusted. The bar has
no text: give its length in the caption. The record never stores a time.
"""

import argparse
import hashlib
import json
import os
import platform
import sys

from PIL import Image, ImageDraw, __version__ as PILLOW

FORMATS = {".png": "PNG", ".tif": "TIFF", ".tiff": "TIFF"}


class Refusal(Exception):
    pass


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def record_path(path):
    return path + ".provenance.json"


def earlier_steps(path):
    """The steps that made PATH, from its provenance file, or [] for an original."""
    record = record_path(path)
    if not os.path.exists(record):
        return []
    with open(record, encoding="utf-8") as handle:
        found = json.load(handle)
    if found.get("sha256") != sha256(path):
        raise Refusal("{} changed after {} was written; rebuild it from its steps.".format(path, record))
    return found.get("steps", [])


def output_format(path):
    extension = os.path.splitext(path)[1].lower()
    if extension not in FORMATS:
        raise Refusal("The output must be a .png, .tif or .tiff file.")
    return FORMATS[extension]


def save(image, source, output, dpi, step):
    """Write OUTPUT and its provenance file, with STEP after the input's own steps."""
    steps = earlier_steps(source)
    if not steps:
        steps = [{"original": source, "sha256": sha256(source), "size_px": list(Image.open(source).size)}]
    step = dict(step, input=source, input_sha256=sha256(source))
    options = {}
    resolution = dpi or Image.open(source).info.get("dpi")
    if resolution:
        options["dpi"] = tuple(round(float(value), 2) for value in (resolution if isinstance(resolution, tuple) else (resolution, resolution)))
    if image.info.get("icc_profile"):
        options["icc_profile"] = image.info["icc_profile"]
    image.save(output, output_format(output), **options)
    record = {
        "output": output,
        "sha256": sha256(output),
        "size_px": list(image.size),
        "dpi": list(options["dpi"]) if "dpi" in options else None,
        "steps": steps + [step],
        "tools": {"pillow": PILLOW, "python": platform.python_version()},
    }
    with open(record_path(output), "w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=1, sort_keys=True)
        handle.write("\n")
    return record


def numbers(text, count, kind=int):
    try:
        values = [kind(part) for part in text.split(",")]
    except ValueError:
        values = []
    if len(values) != count:
        raise Refusal("Expected {} comma-separated numbers, got {!r}.".format(count, text))
    return values


def crop(args):
    output_format(args.output)
    image = Image.open(args.input)
    left, top, right, bottom = numbers(args.box, 4)
    width, height = image.size
    if not (0 <= left < right <= width and 0 <= top < bottom <= height):
        raise Refusal("The box {} is not inside the {}x{} image.".format(args.box, width, height))
    cropped = image.crop((left, top, right, bottom))
    cropped.info = dict(image.info)
    return save(cropped, args.input, args.output, args.dpi, {"op": "crop", "box": [left, top, right, bottom]})


def scalebar(args):
    output_format(args.output)
    image = Image.open(args.input)
    if image.mode == "P":
        image = image.convert("RGB")
    if image.mode not in ("L", "RGB", "RGBA"):
        raise Refusal("Cannot draw on a {} image; convert it to RGB or L first, as a step of its own.".format(image.mode))
    if args.um_per_px <= 0 or args.length_um <= 0:
        raise Refusal("--um-per-px and --length-um must be greater than zero.")
    width, height = image.size
    length = int(round(args.length_um / args.um_per_px))
    margin = max(2, int(round(min(width, height) * 0.04)))
    thick = max(2, int(round(height * 0.012)))
    if length < 10 or length > width - 2 * margin:
        raise Refusal("A {} um bar is {} px long; choose a length that is at least 10 px and fits the {} px width.".format(
            args.length_um, length, width))
    right = width - margin if args.corner == "bottom-right" else margin + length
    box = (right - length, height - margin - thick, right - 1, height - margin - 1)
    colour = {"white": 255, "black": 0}[args.colour]
    fill = colour if image.mode == "L" else (colour, colour, colour) + ((255,) if image.mode == "RGBA" else ())
    drawn = image.copy()
    drawn.info = dict(image.info)
    ImageDraw.Draw(drawn).rectangle(box, fill=fill)
    record = save(drawn, args.input, args.output, args.dpi, {
        "op": "scalebar", "um_per_px": args.um_per_px, "length_um": args.length_um, "length_px": length,
        "box": list(box), "corner": args.corner, "colour": args.colour})
    print("Give the bar's length in the caption: {:g} um.".format(args.length_um), file=sys.stderr)
    return record


def main(argv=None):
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    cropping = commands.add_parser("crop", help="crop to a box of pixels")
    cropping.add_argument("input")
    cropping.add_argument("output")
    cropping.add_argument("--box", required=True, help="LEFT,TOP,RIGHT,BOTTOM in pixels, right and bottom excluded")
    bar = commands.add_parser("scalebar", help="draw a scale bar")
    bar.add_argument("input")
    bar.add_argument("output")
    bar.add_argument("--um-per-px", type=float, required=True, help="pixel size in micrometres, from the instrument's metadata")
    bar.add_argument("--length-um", type=float, required=True)
    bar.add_argument("--corner", choices=("bottom-right", "bottom-left"), default="bottom-right")
    bar.add_argument("--colour", choices=("white", "black"), default="white")
    for command in (cropping, bar):
        command.add_argument("--dpi", type=float, help="resolution to store in the output (default: the input's)")
    args = parser.parse_args(argv)
    try:
        record = {"crop": crop, "scalebar": scalebar}[args.command](args)
    except (Refusal, OSError) as problem:
        print("images: {}".format(problem), file=sys.stderr)
        return 2
    print(json.dumps({"output": record["output"], "sha256": record["sha256"], "size_px": record["size_px"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
