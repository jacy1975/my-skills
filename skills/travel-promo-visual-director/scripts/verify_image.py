#!/usr/bin/env python3
"""Fast image metadata and optional pixel-identity check. Requires Pillow.

Examples:
  python verify_image.py finished.png --width 800 --height 600 --pure
  python verify_image.py revised.png --reference original.png --ignore-top 160

Caution: pixel checks DO NOT prove photographic truth or location authenticity.
"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
from PIL import Image, ImageChops

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('image')
    ap.add_argument('--reference')
    ap.add_argument('--width', type=int, default=800)
    ap.add_argument('--height', type=int, default=600)
    ap.add_argument('--ignore-top', type=int, default=0, help='Rows excluded from unchanged-area pixel comparison')
    ap.add_argument('--pure', action='store_true', help='Report visual-only requirement for human review; cannot OCR')
    args = ap.parse_args()
    with Image.open(args.image) as im:
        im.load()
        info = {'file':str(args.image),'size':list(im.size),'format':im.format,'mode':im.mode,
                'target_size':[args.width,args.height], 'matches_target':im.size==(args.width,args.height)}
        if args.pure: info['human_review_required']='Check that no text, logos, price, frames, watermark, or unwanted icons appear.'
        if args.reference:
            with Image.open(args.reference) as ref:
                if ref.size != im.size:
                    info['pixel_comparison']='Skipped: dimension mismatch; registration/crop comparison needed'
                else:
                    a,b=im.convert('RGB'),ref.convert('RGB')
                    top=max(0,min(args.ignore_top,a.height))
                    rect=(0,top,a.width,a.height)
                    c=ImageChops.difference(a.crop(rect),b.crop(rect))
                    hist=c.convert('L').histogram()
                    unchanged=hist[0]/max(1,(a.width*(a.height-top)))
                    info['comparison_region']={'ignore_top_rows':top, 'unchanged_gray_pixels_pct':round(100*unchanged,4),'note':'Pixel identity only; not sharpness or semantics.'}
    print(json.dumps(info,ensure_ascii=False,indent=2))
    return 0 if info['matches_target'] else 2

if __name__ == '__main__':
    sys.exit(main())
