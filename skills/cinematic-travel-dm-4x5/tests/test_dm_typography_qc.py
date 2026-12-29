"""Synthetic regression tests only; no real approved travel advertising assets."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image, ImageCms

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from dm_typography_qc import assess
from dm_color_qc import compare

FONT_CANDIDATES=[
    '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
    '/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc',
    '/usr/share/fonts/truetype/arphic/uming.ttc',
]
FONT=next((x for x in FONT_CANDIDATES if Path(x).exists()),None)


def valid_spec():
    return {
      'canvas':[1080,1350], 'safe_margins':[80,70,80],
      'boxes':[
        {'id':'title','rect':[98,90,860,145],'font':FONT,'font_size':54,
         'lines':['北疆秋韻・禾木童話','十三日深度之旅'],
         'source':'北疆秋韻・禾木童話十三日深度之旅'},
        {'id':'A','rect':[98,1040,380,154],'font':FONT,'font_size':40,
         'lines':['03/15 出發','NT$12,345 起'],
         'source':'03/15 出發NT$12,345 起','atomic_groups':['03/15','NT$12,345 起']},
        {'id':'B','rect':[560,1040,400,154],'font':FONT,'font_size':40,
         'lines':['03/22 出發','NT$23,456 起'],
         'source':'03/22 出發NT$23,456 起','atomic_groups':['03/22','NT$23,456 起']}
      ],
      'price_date_pairs':[
        {'id':'A','box_id':'A','date':'03/15','price':'NT$12,345 起'},
        {'id':'B','box_id':'B','date':'03/22','price':'NT$23,456 起'}
      ]
    }

@unittest.skipIf(FONT is None,'No CJK font installed; real glyph metrics unavailable')
class TypographyQC(unittest.TestCase):
    def test_positive_case_actual_cjk_font_glyphs(self):
        result, image=assess(valid_spec())
        self.assertEqual(result['status'],'pass',result)
        self.assertEqual(image.size,(1080,1350))
        self.assertEqual(result['footer_reserved_px'],55)

    def test_prohibited_line_start_comma(self):
        s=valid_spec();s['boxes'][0]['lines'][1]='，十三日深度之旅'
        r,_=assess(s)
        self.assertIn('prohibited_line_start',{e['code'] for e in r['errors']})

    def test_prohibited_line_end_open_quote(self):
        s=valid_spec();s['boxes'][0]['lines'][0]='北疆秋韻「'
        r,_=assess(s)
        self.assertIn('prohibited_line_end',{e['code'] for e in r['errors']})

    def test_price_split_across_lines_is_rejected(self):
        s=valid_spec();s['boxes'][1]['lines']=['03/15 出發','NT$','12,345 起']
        r,_=assess(s)
        self.assertIn('atomic_group_split_or_missing',{e['code'] for e in r['errors']})

    def test_date_split_across_lines_is_rejected(self):
        s=valid_spec();s['boxes'][1]['lines']=['03/','15 出發','NT$12,345 起']
        r,_=assess(s)
        self.assertIn('atomic_group_split_or_missing',{e['code'] for e in r['errors']})

    def test_pair_swap_is_rejected(self):
        s=valid_spec();s['boxes'][2]['lines'][1]='NT$12,345 起'
        r,_=assess(s)
        self.assertIn('price_date_pair_mismatch',{e['code'] for e in r['errors']})

    def test_glyph_width_overflow_is_rejected(self):
        s=valid_spec();s['boxes'][0]['rect'][2]=130
        r,_=assess(s)
        self.assertIn('glyph_overflow',{e['code'] for e in r['errors']})

    def test_footer_guard_rejects_collision(self):
        s=valid_spec();s['boxes'][2]['rect'][1]=1260
        r,_=assess(s)
        self.assertIn('text_box_outside_safe_area',{e['code'] for e in r['errors']})

    def test_locked_pixels_unchanged_after_text_render(self):
        s=valid_spec()
        r,im=assess(s)
        self.assertEqual(r['status'],'pass')
        with tempfile.TemporaryDirectory() as d:
            d=Path(d)
            bg=Image.new('RGB',(1080,1350),(230,234,237))
            icc=ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes()
            p0=d/'base.png';p1=d/'mock.png'
            bg.save(p0,icc_profile=icc);im.save(p1,icc_profile=icc)
            allow=[f"{b['rect'][0]},{b['rect'][1]},{b['rect'][2]},{b['rect'][3]}" for b in s['boxes']]
            result=compare(p0,p1,allow)
            self.assertEqual(result['status'],'pass',result)
            # A one-pixel stray edit must fail even when most pixels match.
            im.putpixel((5,5),(0,0,0))
            im.save(p1,icc_profile=icc)
            result=compare(p0,p1,allow)
            self.assertEqual(result['status'],'fail',result)
            self.assertEqual(result['protected_changed_pixels'],1)

    def test_synthetic_preview_preserves_srgb_icc_and_dimensions(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d)
            specfile=d/'fixture.json';specfile.write_text(json.dumps(valid_spec(),ensure_ascii=False),encoding='utf8')
            preview=d/'preview.png';report=d/'qc.json'
            cmd=[sys.executable,str(ROOT/'scripts/dm_typography_qc.py'),'--spec',str(specfile),'--preview',str(preview),'--report',str(report)]
            p=subprocess.run(cmd,capture_output=True,text=True)
            self.assertEqual(p.returncode,0,p.stderr+p.stdout)
            self.assertEqual(json.loads(report.read_text(encoding='utf8'))['status'],'pass')
            with Image.open(preview) as image:
                self.assertEqual(image.size,(1080,1350))
                self.assertTrue(image.info.get('icc_profile'))

if __name__=='__main__':unittest.main()
