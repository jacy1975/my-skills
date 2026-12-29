#!/usr/bin/env python3
"""Color-profile preflight, explicit sRGB conversion and pixel-lock QC for travel DM.

Requires Pillow (including ImageCms / LittleCMS). Never silently assign a profile.
Usage:
  python dm_color_qc.py inspect original.png
  python dm_color_qc.py to-srgb original.png converted.png
  python dm_color_qc.py compare original.png edited.png --allow 100,200,250,60
Exit code 0 = verified / success, 2 = QC failure, 1 = runtime or input error.
"""
import argparse
import hashlib
import json
import sys
from io import BytesIO
from pathlib import Path
from PIL import Image, ImageCms, ImageChops, ImageDraw, ImageOps


def profile_details(image):
    icc = image.info.get('icc_profile')
    result = {'icc_embedded': bool(icc), 'icc_sha256': hashlib.sha256(icc).hexdigest() if icc else None,
              'profile_description': None, 'profile_rgb': None}
    if icc:
        try:
            profile = ImageCms.ImageCmsProfile(BytesIO(icc))
            result['profile_description'] = ImageCms.getProfileDescription(profile)
            result['profile_rgb'] = profile.profile.xcolor_space.strip() == 'RGB'
        except (ImageCms.PyCMSError, ValueError, OSError) as exc:
            result['profile_error'] = str(exc)
    return result


def load(path):
    im = Image.open(path)
    im.load()
    return im


def inspect(path):
    im = load(path)
    return {'path': str(path), 'width': im.width, 'height': im.height, 'mode': im.mode,
            'format': im.format, **profile_details(im)}


def to_srgb(source_path, output_path, assume_srgb=False):
    source = load(source_path)
    if source.mode not in ('RGB', 'RGBA'):
        raise ValueError('Only 8-bit RGB/RGBA images supported for an explicit color conversion; convert other modes with professional color management first')
    icc = source.info.get('icc_profile')
    target = ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB'))
    dest_profile_bytes = target.tobytes()
    if icc:
        source_profile = ImageCms.ImageCmsProfile(BytesIO(icc))
        if source_profile.profile.xcolor_space.strip() != 'RGB':
            raise ValueError('Source profile is not RGB; refusing to reinterpret color numbers')
        rgb = ImageCms.profileToProfile(source.convert('RGB'), source_profile, target, outputMode='RGB')
        operation = 'converted ICC RGB -> sRGB'
    else:
        if not assume_srgb:
            raise ValueError('Input has no ICC tag: color space is unknown. Explicit --assume-srgb required to attach an sRGB tag without transforming pixels')
        rgb = source.convert('RGB')
        operation = 'assigned sRGB after explicit user assumption; no numeric color transform'
    if source.mode == 'RGBA':
        rgb.putalpha(source.getchannel('A'))
    if Path(source_path).resolve() == Path(output_path).resolve():
        raise ValueError('Output path must differ from original source')
    rgb.save(output_path, format='PNG', icc_profile=dest_profile_bytes)
    return {'operation': operation, 'source': inspect(source_path), 'output': inspect(output_path)}


def validate_rects(rects, size):
    results = []
    w, h = size
    for s in rects:
        vals = s.split(',')
        if len(vals) != 4:
            raise ValueError('Expected --allow x,y,width,height')
        x, y, rw, rh = (int(n) for n in vals)
        if min(x, y) < 0 or min(rw, rh) <= 0 or x + rw > w or y + rh > h:
            raise ValueError(f'Allowed rectangle outside canvas or empty: {s}')
        results.append((x, y, x + rw, y + rh))
    return results


def compare(before_path, after_path, allow_rectangles, max_delta=0):
    before, after = load(before_path), load(after_path)
    if before.size != after.size:
        return {'status': 'fail', 'reason': 'dimension_mismatch', 'before': before.size, 'after': after.size}
    pb, pa = profile_details(before), profile_details(after)
    if pb['icc_sha256'] != pa['icc_sha256']:
        return {'status': 'fail', 'reason': 'icc_profile_mismatch', 'before': pb, 'after': pa}
    if before.mode not in ('RGB', 'RGBA') or after.mode not in ('RGB', 'RGBA'):
        return {'status': 'fail', 'reason': 'unsupported_mode_for_exact_pixel_compare', 'before_mode': before.mode, 'after_mode': after.mode}
    areas = validate_rects(allow_rectangles, before.size)
    diff = ImageChops.difference(before.convert('RGBA'), after.convert('RGBA'))
    # Use the maximum across channels; RGBA diff may have zero alpha while RGB changed.
    channels = diff.split()
    maximum = channels[0]
    for ch in channels[1:]:
        maximum = ImageChops.lighter(maximum, ch)
    allowed_mask = Image.new('L', before.size, 0)
    pen = ImageDraw.Draw(allowed_mask)
    for box in areas:
        pen.rectangle((box[0], box[1], box[2]-1, box[3]-1), fill=255)
    protected = ImageChops.multiply(maximum, ImageOps.invert(allowed_mask))
    hist = protected.histogram()
    count = sum(hist[max_delta+1:])
    max_protected = protected.getextrema()[1]
    box = protected.point(lambda x: 255 if x > max_delta else 0).getbbox()
    return {'status': 'pass' if count == 0 else 'fail', 'reason': 'exact_protected_pixel_compare',
            'protected_changed_pixels': count, 'max_protected_channel_delta': max_protected,
            'protected_diff_bounds_xyxy': box, 'allowed_rectangles_xyxy': areas,
            'size': before.size, 'icc_sha256': pb['icc_sha256'],
            'max_delta_threshold': max_delta,
            'note': 'Exact comparison requires identical dimensions, mode, embedded ICC and lossless decoding. For --max-delta > 0, treated as tolerance, not bit-exact.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('inspect'); a.add_argument('image')
    b = sub.add_parser('to-srgb'); b.add_argument('input'); b.add_argument('output'); b.add_argument('--assume-srgb', action='store_true')
    c = sub.add_parser('compare'); c.add_argument('before'); c.add_argument('after'); c.add_argument('--allow', action='append', default=[], metavar='X,Y,W,H'); c.add_argument('--max-delta', type=int, default=0)
    args = parser.parse_args()
    try:
        if args.cmd == 'inspect':
            result = inspect(args.image)
        elif args.cmd == 'to-srgb':
            result = to_srgb(args.input, args.output, args.assume_srgb)
        else:
            if not (0 <= args.max_delta <= 255):
                raise ValueError('--max-delta must be in [0,255]')
            result = compare(args.before, args.after, args.allow, args.max_delta)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 2 if result.get('status') == 'fail' else 0
    except Exception as exc:
        print(json.dumps({'status':'error','error':str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
