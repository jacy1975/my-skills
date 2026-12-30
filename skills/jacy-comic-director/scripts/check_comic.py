"""Read-only geometry and locked-pixel checks for static comic pages (Pillow)."""

import argparse
import json
from functools import reduce

from PIL import Image, ImageChops, ImageOps


def numbers(value, separator, count):
    parts = value.split(separator)
    if len(parts) != count or not all(p.isdecimal() for p in parts):
        raise ValueError(f"Expected {count} integers separated by {separator!r}: {value}")
    return tuple(map(int, parts))


def read(path, mode="RGBA"):
    with Image.open(path) as im:
        if getattr(im, "n_frames", 1) != 1:
            raise ValueError("Expected one static page")
        if mode == "L":
            if im.mode not in ("1", "L", "I;16", "I;16L", "I;16B") or "transparency" in im.info:
                raise ValueError("Use an opaque grayscale mask")
            # Only zero versus nonzero matters, including the lowest 16-bit values.
            return ImageOps.exif_transpose(im).convert("I").point(
                lambda x: x * 255
            ).convert("L")
        return ImageOps.exif_transpose(im).convert(mode)


def compare(before, after, rects, mask_path):
    if before.size != after.size:
        raise ValueError("Local edits must preserve canvas dimensions")
    w, h = after.size
    if mask_path:
        mask = read(mask_path, "L")
        if mask.size != after.size:
            raise ValueError("Mask and page must have identical dimensions")
        allowed = mask
    else:
        allowed = Image.new("L", after.size, 0)
        for rect in rects:
            x, y, width, height = numbers(rect, ",", 4)
            if not width or not height or x + width > w or y + height > h:
                raise ValueError(f"Invalid edit rectangle: {rect}")
            allowed.paste(255, (x, y, x + width, y + height))
    if allowed.getextrema() != (0, 255):
        raise ValueError("Local checks require both editable and locked pixels")
    # All four channels matter, even if alpha alone stays constant.
    delta = reduce(ImageChops.lighter, ImageChops.difference(before, after).split())
    outside = ImageChops.subtract(delta, allowed)
    return {
        "changed_pixels": w * h - delta.histogram()[0],
        "locked_changes": w * h - outside.histogram()[0],
        "locked_changes_bbox": outside.getbbox(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("page")
    parser.add_argument("--ratio", metavar="W:H")
    parser.add_argument("--size", metavar="WIDTHxHEIGHT")
    parser.add_argument("--before")
    region = parser.add_mutually_exclusive_group()
    region.add_argument("--allow", action="append", metavar="X,Y,W,H")
    region.add_argument("--mask")
    args = parser.parse_args()
    if bool(args.before) != bool(args.allow or args.mask):
        parser.error("Use --before with --allow or --mask")
    try:
        page = read(args.page)
        width, height = page.size
        result = {"width": width, "height": height}
        issues = []
        if args.ratio:
            a, b = numbers(args.ratio, ":", 2)
            if not a or not b:
                raise ValueError("Ratio must be positive")
            if width * b != height * a:
                issues.append("ratio")
        if args.size and page.size != numbers(args.size.lower(), "x", 2):
            issues.append("size")
        if args.before:
            result.update(compare(read(args.before), page, args.allow, args.mask))
            if result["locked_changes"]:
                issues.append("locked_pixels")
            if not result["changed_pixels"]:
                issues.append("no_change")
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        parser.error(str(exc))
    print(json.dumps(dict(result, issues=issues)))
    return int(bool(issues))


if __name__ == "__main__":
    raise SystemExit(main())
