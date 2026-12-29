"""Synthetic-only regression tests; does NOT authenticate the official bird.svg."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from PIL import Image, ImageCms, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
QC = ROOT / 'scripts' / 'dm_color_qc.py'
FOOTER = ROOT / 'scripts' / 'apply_bird_footer.py'


def call(*args):
    return subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True)


class ColorQC(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.d = Path(self.temp.name)
        self.icc = ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes()
        base = Image.new('RGB', (300, 375), (100, 135, 170))
        pen = ImageDraw.Draw(base)
        for i in range(12):
            pen.line((i*20, 0, 299, 300-i*20), fill=(i*18, 130, 60), width=2)
        self.before = self.d/'before.png'
        base.save(self.before, icc_profile=self.icc)

    def test_profile_conversion_srgb_keeps_tag_and_alpha(self):
        p = call(QC, 'to-srgb', self.before, self.d/'converted.png')
        self.assertEqual(p.returncode, 0, p.stderr)
        with Image.open(self.d/'converted.png') as im:
            self.assertEqual(im.size, (300,375))
            self.assertIn('icc_profile', im.info)
        p = call(QC, 'inspect', self.d/'converted.png')
        self.assertEqual(p.returncode, 0)
        self.assertTrue(json.loads(p.stdout)['icc_embedded'])

    def test_rgba_srgb_conversion_keeps_alpha(self):
        original = Image.new('RGBA', (10, 12), (60, 120, 180, 100))
        original.putpixel((3,4), (60,120,180,0))
        infile = self.d/'alpha.png'; outfile = self.d/'alpha-out.png'
        original.save(infile, icc_profile=self.icc)
        r = call(QC, 'to-srgb', infile, outfile)
        self.assertEqual(r.returncode, 0, r.stderr)
        with Image.open(outfile) as after:
            self.assertEqual(after.mode, 'RGBA')
            self.assertEqual(after.getchannel('A').tobytes(), original.getchannel('A').tobytes())

    def test_untagged_refuses_silent_profile_assignment(self):
        p = self.d/'untagged.png'
        Image.new('RGB',(30,40),(2,3,4)).save(p)
        bad = call(QC,'to-srgb',p,self.d/'t.png')
        self.assertEqual(bad.returncode,1)
        good = call(QC,'to-srgb',p,self.d/'t.png','--assume-srgb')
        self.assertEqual(good.returncode,0,good.stderr)
        with Image.open(self.d/'t.png') as out:
            self.assertEqual(out.getpixel((0,0)),(2,3,4))

    def test_allow_area_only_and_outside_detected(self):
        target = Image.open(self.before).copy()
        target.putpixel((5, 330), (255,255,255))
        after = self.d/'after.png'; target.save(after, icc_profile=self.icc)
        ok = call(QC,'compare',self.before,after,'--allow','0,320,300,55')
        self.assertEqual(ok.returncode,0,ok.stdout+ok.stderr)
        target.putpixel((2, 2),(1,2,3))
        target.save(after, icc_profile=self.icc)
        bad = call(QC,'compare',self.before,after,'--allow','0,320,300,55')
        self.assertEqual(bad.returncode,2)
        self.assertEqual(json.loads(bad.stdout)['protected_changed_pixels'],1)

    def test_icc_mismatch_fails_before_pixel_test(self):
        after = self.d/'after.png'; Image.open(self.before).convert('RGB').save(after, icc_profile=b'')
        p = call(QC,'compare',self.before,after,'--allow','0,320,300,55')
        self.assertEqual(p.returncode,2)
        self.assertEqual(json.loads(p.stdout)['reason'],'icc_profile_mismatch')

    def test_footer_tag_preserved_and_upper_area_unchanged(self):
        # Synthetic test fixture only: 1 geometric band + 19 tiny white paths.
        paths = ['<path fill="#113355" opacity="0.8" d="M0 5 H1122 V56.823 H0 Z"/>']
        paths += [f'<path fill="#ffffff" d="M{i*30} 4 l3 0 l-1 3 Z"/>' for i in range(19)]
        svg = '<svg xmlns="http://www.w3.org/2000/svg" width="1122" height="56.823" viewBox="0 0 1122 56.823">' + ''.join(paths) + '</svg>'
        svg_path = self.d/'synthetic-fixture-not-original.svg'; svg_path.write_text(svg,encoding='utf-8')
        sha = hashlib.sha256(svg.encode()).hexdigest()
        after = self.d/'composited.png'
        p = call(FOOTER,'--svg',svg_path,'--base',self.before,'--output',after,'--color','#123456','--expected-svg-sha256',sha)
        self.assertEqual(p.returncode,0,p.stderr+p.stdout)
        self.assertIn('sha256_verified',p.stdout)
        
        with Image.open(after) as output_im:
            self.assertEqual(output_im.info.get('icc_profile'), self.icc)
        p2 = call(QC,'compare',self.before,after,'--allow','0,355,300,20')
        self.assertEqual(p2.returncode,0,p2.stderr+p2.stdout)
        p3 = call(FOOTER,'--svg',svg_path,'--base',self.before,'--output',self.d/'rejected.png','--expected-svg-sha256','0'*64)
        self.assertNotEqual(p3.returncode,0)


if __name__=='__main__':
    unittest.main()
