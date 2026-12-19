# /// script
# requires-python = ">=3.10"
# dependencies = ["playwright==1.65.3"]
# ///
"""Capture a web page, or one element of it, as a PNG, and record how.

    uv run --script screenshot.py URL OUTPUT --width PX --height PX [--scale N]
        [--wait-for SELECTOR] [--element SELECTOR] [--full-page] [--channel chrome]

It opens URL in a headless Chromium with a fixed viewport, light colour
scheme, en-US locale, UTC time zone and reduced motion, waits for the network
to go idle (and for SELECTOR to be visible, with --wait-for), hides the caret,
stops animations, and saves OUTPUT. OUTPUT.provenance.json records the URL,
the options, the browser and Playwright versions, the sha256 of the page's
HTML at capture time and of OUTPUT. A state that needs clicks or typing is
not for this script: write a Playwright script for it, pin it in the plan,
and run it instead.

Playwright needs its browser once: uv run --with playwright==1.65.3
playwright install chromium (a download). With --channel chrome it uses the
installed Google Chrome instead, and needs no download.
"""

import argparse
import hashlib
import json
import platform
import sys
from importlib import metadata

from playwright.sync_api import Error, sync_playwright


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def capture(args):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=args.channel) if args.channel else playwright.chromium.launch()
        try:
            context = browser.new_context(
                viewport={"width": args.width, "height": args.height}, device_scale_factor=args.scale,
                color_scheme="light", locale="en-US", timezone_id="UTC", reduced_motion="reduce")
            page = context.new_page()
            page.goto(args.url, wait_until="networkidle", timeout=args.timeout_ms)
            if args.wait_for:
                page.wait_for_selector(args.wait_for, state="visible", timeout=args.timeout_ms)
            html = page.content().encode("utf-8")
            options = {"path": args.output, "animations": "disabled", "caret": "hide"}
            if args.element:
                page.locator(args.element).first.screenshot(**options)
            else:
                page.screenshot(full_page=args.full_page, **options)
            version = browser.version
        finally:
            browser.close()
    with open(args.output, "rb") as handle:
        picture = handle.read()
    return {
        "output": args.output,
        "sha256": sha256_bytes(picture),
        "url": args.url,
        "page_html_sha256": sha256_bytes(html),
        "options": {"width": args.width, "height": args.height, "scale": args.scale, "wait_for": args.wait_for,
                    "element": args.element, "full_page": args.full_page, "channel": args.channel or "chromium"},
        "tools": {"browser": version, "playwright": metadata.version("playwright"), "python": platform.python_version()},
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("url")
    parser.add_argument("output")
    parser.add_argument("--width", type=int, required=True, help="viewport width in CSS pixels")
    parser.add_argument("--height", type=int, required=True, help="viewport height in CSS pixels")
    parser.add_argument("--scale", type=float, default=1, help="device scale factor: output pixels per CSS pixel")
    parser.add_argument("--wait-for", help="CSS selector to wait for before the capture")
    parser.add_argument("--element", help="CSS selector of the one element to capture")
    parser.add_argument("--full-page", action="store_true")
    parser.add_argument("--channel", choices=("chrome", "msedge"), help="use an installed browser instead of Playwright's")
    parser.add_argument("--timeout-ms", type=int, default=60000)
    args = parser.parse_args(argv)
    if not args.output.lower().endswith(".png"):
        print("screenshot: the output must be a .png file", file=sys.stderr)
        return 2
    if args.element and args.full_page:
        print("screenshot: --element and --full-page do not go together", file=sys.stderr)
        return 2
    try:
        record = capture(args)
    except Error as problem:
        print("screenshot: {}".format(str(problem).splitlines()[0]), file=sys.stderr)
        return 1
    with open(args.output + ".provenance.json", "w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=1, sort_keys=True)
        handle.write("\n")
    print(json.dumps({"output": record["output"], "sha256": record["sha256"], "browser": record["tools"]["browser"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
