"""Fractional SVG alignment, text safety and master preservation.

Optional integration test: supply BIRD_SVG from bird-svg-footer-lock 1.0.2.
No brand artwork is embedded. Fixtures are not travel advertisements.
"""
import hashlib
from io import BytesIO
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

import cairosvg
from PIL import Image, ImageCms

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from dm_typography_qc import assess
from footer_geometry import footer_geometry

SIZES = [(800, 1000, 41), (1080, 1350, 55), (1200, 1500, 61),
         (1600, 2000, 82), (2160, 2700, 110)]
ORIGINAL_SHA = 'e539f4b544f635e06025325ce0fa2582cde7c3aa4ea2b57548e90701bc3de08f'
SVG = '{http://www.w3.org/2000/svg}'


def markers():
    # The end markers exercise both edges; tilted lines test antialiasing.
    paths = ['<path fill="#000000" opacity="0.8" d="M0 0 L561 20 L1122 0 V56.823 H0 Z"/>']
    for i in range(19):
        paths.append(f'<path fill="#ffffff" d="M{3 + i * 61} 27 l10 5 l-7 7 Z"/>')
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="1122" height="56.823" '
            'viewBox="0 0 1122 56.823">' + ''.join(paths) + '</svg>').encode()


def direct_render(data, width, rows, color=None):
    """Independent geometry reference: explicit translate + uniform scale."""
    src = ET.fromstring(data)
    if color:
        next(src.iter(SVG + 'path')).set('fill', color)
    out = ET.Element(SVG + 'svg', width=str(width), height=str(rows))
    s = width / 1122
    offset = rows - s * 56.823
    group = ET.SubElement(out, SVG + 'g', transform=f'translate(0,{offset:.15f}) scale({s:.15f})')
    group.extend(src)
    png = cairosvg.svg2png(bytestring=ET.tostring(out))
    with Image.open(BytesIO(png)) as im:
        return im.convert('RGBA')


class FooterQC(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name)
        self.src = path / 'master.png'
        self.svg = path / 'test.svg'
        self.dest = path / 'output.png'
        self.svg.write_bytes(markers())
        self.icc = ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes()

    def invoke(self, *args, dest=None, optimized=False):
        command = [sys.executable] + (['-O'] if optimized else [])
        command += [str(ROOT / 'scripts' / 'apply_bird_footer.py'), '--base', str(self.src),
                    '--svg', str(self.svg), '--output', str(dest or self.dest), *args]
        return subprocess.run(command, capture_output=True, text=True)

    def test_geometry_and_text_share_envelope(self):
        for w, h, rows in SIZES:
            with self.subTest(width=w):
                actual, reserved = footer_geometry(w)
                self.assertAlmostEqual(actual, 56.823 * w / 1122)
                self.assertEqual(reserved, rows)
                result, _ = assess({'canvas': [w,h]})
                self.assertEqual(result['footer_y'], h-rows)
                self.assertEqual(result['footer_reserved_px'], rows)
                self.assertAlmostEqual(result['footer_vector_y'], h-actual)
        # Exact rational heights do not get padded by another row.
        self.assertEqual(footer_geometry(374000), (18941.0, 18941))

    def test_one_pixel_encroachment(self):
        from test_dm_typography_qc import FONT
        if FONT is None:
            self.skipTest('Requires a local CJK font')
        for w, h, rows in SIZES:
            with self.subTest(width=w):
                box = {'id':'flight', 'rect':[70, h-rows-52, 360, 52],
                       'font':FONT, 'font_size':24, 'lines':['參考航班']}
                spec = {'canvas':[w,h], 'boxes':[box]}
                self.assertEqual(assess(spec)[0]['status'], 'pass')
                box['rect'][1] += 1
                self.assertIn('text_box_outside_safe_area', [e['code'] for e in assess(spec)[0]['errors']])

    def check_renders(self, data, color):
        self.svg.write_bytes(data)
        sha = hashlib.sha256(data).hexdigest()
        for w, h, rows in SIZES:
            with self.subTest(width=w):
                Image.new('RGBA', (w,h)).save(self.src, icc_profile=self.icc)
                before = self.src.read_bytes()
                args = ['--expected-svg-sha256', sha]
                if color:
                    args.extend(['--color',color])
                proc = self.invoke(*args)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(self.svg.read_bytes(), data)
                self.assertEqual(self.src.read_bytes(), before)
                with Image.open(self.dest) as result:
                    self.assertEqual(result.size, (w,h))
                    self.assertEqual(result.info.get('icc_profile'), self.icc)
                    self.assertIsNone(result.crop((0,0,w,h-rows)).getbbox())
                    strip = result.crop((0,h-rows,w,h))
                    alpha = strip.getchannel('A')
                    self.assertEqual(alpha.crop((0,rows-1,w,rows)).getextrema(), (204,204))
                    self.assertGreater(sum(alpha.histogram()[1:204]), 0)
                    self.assertGreater(sum(alpha.histogram()[205:255]), 0)
                    ref = direct_render(data, w, rows, color)
                    self.assertTrue(strip.tobytes() == ref.tobytes(), f'Geometry/edge mismatch at {w}')

    def test_five_sizes_with_recolored_markers(self):
        self.check_renders(markers(), '#123456')

    @unittest.skipUnless(os.getenv('BIRD_SVG'), 'Set BIRD_SVG to the original from bird-svg-footer-lock 1.0.2')
    def test_original_asset_five_sizes(self):
        data = Path(os.environ['BIRD_SVG']).read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(), ORIGINAL_SHA)
        self.check_renders(data, None)

    def test_opaque_high_frequency_master_and_top_layer(self):
        w, h, rows = SIZES[3]
        # Alternating high-frequency RGB stripes reveal any full-frame resampling.
        src = Image.frombytes('RGB', (w,h), bytes([42,77,140,230,171,23]) * (w*h//2))
        src.save(self.src, icc_profile=self.icc)
        p = self.invoke('--color','#14375E')
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('provenance=NOT_verified', p.stdout)
        with Image.open(self.dest) as out:
            self.assertEqual(out.mode, 'RGB')
            self.assertEqual(out.info['icc_profile'], self.icc)
            box = (0, 0, w, h-rows)
            self.assertTrue(out.crop(box).tobytes() == src.crop(box).tobytes())
            strip = (0,h-rows,w,h)
            ref = direct_render(markers(), w, rows, '#14375E')
            expected = Image.alpha_composite(src.crop(strip).convert('RGBA'), ref)
            self.assertTrue(out.crop(strip).tobytes() == expected.convert('RGB').tobytes())

    def test_sources_cannot_be_overwritten(self):
        Image.new('RGB', (100,125)).save(self.src)
        for f in (self.src,self.svg):
            before = f.read_bytes()
            self.assertNotEqual(self.invoke(dest=f).returncode, 0)
            self.assertEqual(f.read_bytes(), before)

    def test_wrong_viewbox_opacity_or_fill_rejected_even_under_optimization(self):
        Image.new('RGBA', (100,125)).save(self.src)
        for old,new in [(b'0 0 1122 56.823',b'0 0 1122 56.8229'),
                        (b'opacity="0.8"',b'opacity="0.7"'),
                        (b'#ffffff',b'#eeeeee')]:
            self.svg.write_bytes(markers().replace(old,new,1))
            self.assertNotEqual(self.invoke(optimized=True).returncode, 0)
            self.assertFalse(self.dest.exists())

    def test_too_short_even_by_a_fraction(self):
        Image.new('RGB', (1600,81)).save(self.src)
        proc = self.invoke()
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn('Canvas too small', proc.stderr)
        self.assertFalse(self.dest.exists())


if __name__ == '__main__':
    unittest.main()
