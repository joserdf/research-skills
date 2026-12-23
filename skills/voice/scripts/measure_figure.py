# /// script
# requires-python = ">=3.9"
# dependencies = ["pymupdf==1.26.3"]
# ///
"""Measure a figure: its size, fonts, text sizes, line widths and colours.

    uv run --script <skill folder>/scripts/measure_figure.py FILE [--png OUT.png] [--width-mm MM] [--layout] [--pages]

FILE is a PDF (or an SVG, EPS or XPS that PyMuPDF opens) or a raster image
(PNG, JPEG, TIFF). It prints one JSON object:

- "kind": "vector" or "raster";
- "width_mm", "height_mm": the page size of a vector figure, or the printed
  size of a raster one (from --width-mm, else from the dpi the file records);
- "fonts": each font's name, type and whether it is embedded;
- "text_pt": the sizes of the text spans, smallest first;
- "line_pt": the stroke widths of the drawn lines, thinnest first;
- "colours": each colour used, as #RRGGBB, with where it is used (stroke,
  fill, text) and how many times;
- "pixels", "dpi": for a raster figure, its size in pixels and its resolution
  at the printed size;
- "pages": for a vector figure, how many pages the file has;
- "layout", with --layout and a vector figure: "lines", each text line with
  its first 60 characters, how many words it holds, the size and colour of
  its largest span and its box in mm from the top left ("bbox_mm": x0, y0,
  x1, y1), and "images", each placed raster image with its box and its size
  in pixels. figcritic.py poster measures a whole poster with it;
- "each_page", with --pages and a vector file: every page measured as the
  first is (its size, fonts, text sizes, line widths and colours), each with
  its "layout". figcritic.py slides measures a whole deck with it.

--png writes a picture of the first page at 300 dpi, for a reader that looks
at the figure; with --pages, one picture per page instead, OUT-1.png,
OUT-2.png and so on. Without --pages only the first page is measured.

The voice skill measures the author's sample figures with it, and the harness's
figcritic.py measures each figure before the critic sees it. PyMuPDF is AGPL:
uv fetches it when the script runs; it is not part of the skills.
"""

import argparse
import json
import sys

import pymupdf

RASTER = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".gif", ".webp")
MM = 25.4 / 72


def hex_of(colour):
    """#RRGGBB for a PyMuPDF colour: a float tuple (grey, RGB or CMYK) or an sRGB integer."""
    if colour is None:
        return None
    if isinstance(colour, int):
        return "#{:06X}".format(colour)
    values = list(colour)
    if len(values) == 1:
        values = values * 3
    elif len(values) == 4:
        c, m, y, k = values
        values = [(1 - c) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k)]
    elif len(values) != 3:
        return None
    return "#" + "".join("{:02X}".format(max(0, min(255, round(value * 255)))) for value in values)


def count(colours, colour, use):
    if colour:
        entry = colours.setdefault(colour, {})
        entry[use] = entry.get(use, 0) + 1


def vector(page):
    colours = {}
    sizes = set()
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                if span["text"].strip():
                    sizes.add(round(span["size"], 2))
                    count(colours, hex_of(span["color"]), "text")
    widths = set()
    for drawing in page.get_drawings():
        if drawing.get("color") is not None and drawing.get("width"):
            widths.add(round(drawing["width"], 3))
            count(colours, hex_of(drawing["color"]), "stroke")
        count(colours, hex_of(drawing.get("fill")), "fill")
    fonts = []
    for _, extension, kind, base, _, _ in page.get_fonts(full=False):
        fonts.append({"name": base.split("+")[-1], "type": kind, "embedded": extension != "n/a"})
    return {
        "kind": "vector",
        "width_mm": round(page.rect.width * MM, 2),
        "height_mm": round(page.rect.height * MM, 2),
        "fonts": fonts,
        "text_pt": sorted(sizes),
        "line_pt": sorted(widths),
        "colours": [dict(colour=colour, **uses) for colour, uses in sorted(colours.items())],
    }


def box(rect):
    return [round(value * MM, 2) for value in (rect[0], rect[1], rect[2], rect[3])]


def layout(page):
    """Each text line (its start, largest size and box) and each placed image (its box and pixels), in mm from the top left."""
    lines = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            spans = [span for span in line["spans"] if span["text"].strip()]
            if spans:
                text = "".join(span["text"] for span in line["spans"]).strip()
                largest = max(spans, key=lambda span: span["size"])
                lines.append({"text": text[:60], "words": len(text.split()), "size": round(largest["size"], 2),
                              "colour": hex_of(largest["color"]), "bbox_mm": box(line["bbox"])})
    images = []
    for image in page.get_image_info():
        images.append({"bbox_mm": box(image["bbox"]), "pixels": [image["width"], image["height"]]})
    return {"lines": lines, "images": images}


def raster(path, width_mm):
    picture = pymupdf.Pixmap(path)
    recorded = picture.xres if picture.xres and picture.xres > 1 else None
    if width_mm:
        dpi = picture.width / (width_mm / 25.4)
    else:
        dpi = recorded
    result = {"kind": "raster", "pixels": [picture.width, picture.height], "fonts": [], "text_pt": [],
              "line_pt": [], "colours": []}
    if dpi:
        result.update(width_mm=round(picture.width / dpi * 25.4, 2), height_mm=round(picture.height / dpi * 25.4, 2),
                      dpi=round(dpi))
    return result


def main():
    parser = argparse.ArgumentParser(description="Measure a figure.")
    parser.add_argument("file")
    parser.add_argument("--png", help="write a 300 dpi picture of the first page here")
    parser.add_argument("--width-mm", type=float, help="for a raster figure: its printed width")
    parser.add_argument("--layout", action="store_true", help="also list each text line and placed image, with its box")
    parser.add_argument("--pages", action="store_true", help="measure every page, each with its layout")
    options = parser.parse_args()
    try:
        if options.file.lower().endswith(RASTER):
            result = raster(options.file, options.width_mm)
            if options.png:
                pymupdf.Pixmap(options.file).save(options.png)
        else:
            page = None
            document = pymupdf.open(options.file)
            page = document[0]
            result = vector(page)
            result["pages"] = document.page_count
            if options.pages:
                result["each_page"] = [dict(vector(each), layout=layout(each)) for each in document]
            if options.png and options.pages:
                stem = options.png[:-4] if options.png.lower().endswith(".png") else options.png
                for number, each in enumerate(document, 1):
                    each.get_pixmap(dpi=300).save("{}-{}.png".format(stem, number))
            elif options.png:
                page.get_pixmap(dpi=300).save(options.png)
    except (RuntimeError, ValueError, OSError) as error:
        print("measure_figure: cannot read {}: {}".format(options.file, error), file=sys.stderr)
        return 2
    if options.layout and result["kind"] == "vector":
        result["layout"] = layout(page)
    print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
