#!/usr/bin/env python3
"""Overlay the genuine original bird.svg on a 4:5 DM as the topmost layer.
Requires Pillow and CairoSVG. Does not supply or reproduce the bird artwork.
For color-safe compositing, input should be sRGB PNG. Embedded non-sRGB ICC
is rejected; use dm_color_qc.py to-srgb to convert, then overlay.
"""
import argparse
import hashlib
import re
from io import BytesIO
from pathlib import Path
import xml.etree.ElementTree as ET
from PIL import Image, ImageCms
import cairosvg
if __package__:
    from .footer_geometry import footer_geometry
else:
    from footer_geometry import footer_geometry

p = argparse.ArgumentParser()
p.add_argument('--svg', required=True, help='Path to original authorized bird.svg')
p.add_argument('--base', required=True)
p.add_argument('--output', required=True)
p.add_argument('--color', default=None, help='Optional #RRGGBB for the first (band) path only')
p.add_argument('--expected-svg-sha256', default=None, help='Optional preapproved SHA-256 of the exact original source SVG')
a = p.parse_args()
dest = Path(a.output)
for src in (Path(a.base), Path(a.svg)):
    if src.resolve() == dest.resolve() or (dest.exists() and src.samefile(dest)):
        raise ValueError('Output must differ from both the base master and original SVG')
original = Path(a.svg).read_bytes()
actual_sha = hashlib.sha256(original).hexdigest()
if a.expected_svg_sha256 is not None:
    if not re.fullmatch(r'[a-fA-F0-9]{64}', a.expected_svg_sha256):
        raise ValueError('Need 64 hex characters')
    if actual_sha != a.expected_svg_sha256.lower():
        raise ValueError('Original bird.svg SHA-256 does not match approved source')
root = ET.fromstring(original)
if root.tag.split('}')[-1] != 'svg' or list(map(float,root.get('viewBox', '').split())) != [0,0,1122,56.823]:
    raise ValueError('Wrong source viewBox')
paths = [el for el in root.iter() if el.tag.split('}')[-1] == 'path']
if len(paths) != 20 or not all(el.get('d','').strip() for el in paths):
    raise ValueError('Original source must have 1 band + 19 nonempty white bird paths')
if float(paths[0].get('opacity','1')) != 0.8:
    raise ValueError('Expected band opacity 0.8')
if not all(el.get('fill','').lower() == '#ffffff' and float(el.get('opacity','1')) == 1 for el in paths[1:]):
    raise ValueError('Expected 19 white bird fills with unchanged opacity')
if a.color is not None:
    if not re.fullmatch(r'#[a-fA-F0-9]{6}', a.color):
        raise ValueError('Need #RRGGBB')
    paths[0].set('fill', a.color)
# Set alignment only on the in-memory output viewport. Keep the original
# viewBox, path data and order. No nested clip or bitmap stretching.
viewport = ET.Element(root.tag, {**root.attrib, 'preserveAspectRatio':'xMidYMax meet'})
viewport.extend(root)
data = ET.tostring(viewport, encoding='utf-8', xml_declaration=True)
source = Image.open(a.base)
source.load()
icc = source.info.get('icc_profile')
if icc:
    profile = ImageCms.ImageCmsProfile(BytesIO(icc))
    desc = ImageCms.getProfileDescription(profile)
    if profile.profile.xcolor_space.strip() != 'RGB' or 'srgb' not in desc.lower():
        raise ValueError(f'Input profile is not verified sRGB ({desc!r}); convert explicitly with dm_color_qc.py to-srgb before overlay')
else:
    print('WARNING: base image is untagged (unknown color space); ICC cannot be certified; no profile silently assigned')
if source.mode not in ('RGB','RGBA'):
    raise ValueError('Only RGB/RGBA supported to avoid undocumented palette/CMYK transforms')
base = source.convert('RGBA')
w, h = base.size
out_h, rows = footer_geometry(w)
y = h - rows
if y < 0:
    raise ValueError('Canvas too small for bird strip')
footer = Image.open(BytesIO(cairosvg.svg2png(bytestring=data, output_width=w, output_height=rows))).convert('RGBA')
if footer.size != (w, rows):
    raise ValueError('Renderer returned unexpected viewport dimensions')
base.alpha_composite(footer, (0, y))
if source.mode == 'RGB' and 'transparency' not in source.info:
    base = base.convert('RGB')
kwargs = {'icc_profile':icc} if icc else {}
base.save(a.output, format='PNG', compress_level=6, **kwargs)
print(f'vector_height_px={out_h:.8f} vector_y={h-out_h:.8f} reserved_px={rows} footer_y={y}')
print(f'Output: {a.output}; canvas={w}x{h}; footer={footer.width}x{footer.height}; paths=20; birds=19; source_svg_sha256={actual_sha}; ICC={"preserved" if icc else "untagged"}; provenance={"sha256_verified" if a.expected_svg_sha256 else "NOT_verified"}')
