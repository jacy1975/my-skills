#!/usr/bin/env python3
"""Exact, non-generative travel DM footer compositor using the bundled bird.svg."""
import argparse
import io
import re
from pathlib import Path
import xml.etree.ElementTree as ET

SVG_NS = 'http://www.w3.org/2000/svg'
SOURCE = Path(__file__).resolve().parents[1] / 'assets' / 'bird.svg'


def recolor_svg(color: str) -> bytes:
    if not re.fullmatch(r'#[0-9a-fA-F]{6}', color):
        raise ValueError('Color must be #RRGGBB')
    original = SOURCE.read_bytes().decode('utf-8')
    root = ET.fromstring(original)
    if root.attrib.get('viewBox') != '0 0 1122 56.823':
        raise ValueError('Unexpected SVG viewBox')
    paths = root.findall('.//{%s}path' % SVG_NS)
    if len(paths) != 20 or paths[0].get('fill') != '#000000' or paths[0].get('opacity') != '0.8' or any(p.get('fill') != '#ffffff' for p in paths[1:]):
        raise ValueError('bird.svg path integrity check failed')
    # Replace *exactly the first occurrence* of the source's background path fill.
    updated = original.replace('fill="#000000"', f'fill="{color.upper()}"', 1)
    altered = ET.fromstring(updated)
    newpaths = altered.findall('.//{%s}path' % SVG_NS)
    for idx, (a,b) in enumerate(zip(paths,newpaths)):
        if a.get('d') != b.get('d'):
            raise ValueError('SVG geometry changed at path %d' % idx)
        if idx > 0 and a.attrib != b.attrib:
            raise ValueError('Bird path changed at path %d' % idx)
    return updated.encode('utf-8')


def composite(basefile: Path, outfile: Path, color: str, svg_output: Path|None):
    from PIL import Image
    import cairosvg
    payload = recolor_svg(color)
    if svg_output:
        svg_output.parent.mkdir(parents=True, exist_ok=True)
        svg_output.write_bytes(payload)
    with Image.open(basefile) as pic:
        base = pic.convert('RGBA')
    width, height = base.size
    footer_height = round(width * (56.823/1122))
    if footer_height > height:
        raise ValueError('Footer is taller than image')
    footer = Image.open(io.BytesIO(cairosvg.svg2png(bytestring=payload,output_width=width,output_height=footer_height))).convert('RGBA')
    base.alpha_composite(footer, (0, height - footer_height))
    outfile.parent.mkdir(parents=True, exist_ok=True)
    base.save(outfile, format='PNG', optimize=True)
    return width,height,footer_height


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--color', default='#172B50')
    p.add_argument('--svg-output', type=Path)
    a=p.parse_args()
    w,h,fh=composite(a.base,a.output,a.color,a.svg_output)
    print(f'OK: {a.output} | {w}x{h} | bird footer {w}x{fh} | 19 birds | source {SOURCE} | {a.color}')


if __name__=='__main__':
    main()
