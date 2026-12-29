"""Analytic and synthetic raster checks. Never use customer images as fixtures."""
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image, ImageCms, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from dm_plane_qc import assess
from dm_color_qc import compare


def floor_spec():
    # Independent pinhole projection with integer checkpoint positions.
    # (200 + 360*(u-.5)/(3-2*v), -55 + 315/(3-2*v))
    return dict(scope='repair', surface='plane', tolerance_px=1,
                corners=[[140,50], [260,50], [380,260], [20,260]],
                segments=[{'uv':[[.25,.25],[.5,.25]], 'xy':[[164,71],[200,71]]},
                          {'uv':[[.25,.75],[.5,.75]], 'xy':[[140,155],[200,155]]}])


def grid_fixture(fault='none'):
    """400x500 pixel test card. The inner far joint alone is the repair target."""
    im = Image.new('RGB', (400,500), (76,92,110))
    draw = ImageDraw.Draw(im)
    draw.polygon([(140,50),(260,50),(380,260),(20,260)], fill=(200,182,161))
    # Draw all edges incident to the displaced joint, including the tilted
    # segment. Landmarks mark the actual intersections in the raster.
    def vertex(col, row):
        u, v = col / 4, row / 4
        x, y = 200 + 360*(u-.5)/(3-2*v), -55 + 315/(3-2*v)
        if row == 1 and col == 1:
            x += {'paste':-24, 'drift':-6}.get(fault,0)
            y += 8 if fault == 'tilt' else 0
        return x,y
    for col in range(5):
        for row in range(5):
            a = vertex(col,row)
            if col < 4:
                draw.line([a, vertex(col+1,row)], fill='#746B5D')
            if row < 4:
                draw.line([a, vertex(col,row+1)], fill='#746B5D')
    for col,row in ((1,1),(2,1),(1,3),(2,3)):
        x,y = vertex(col,row)
        draw.rectangle((x-1,y-1,x+1,y+1),fill='#FB0044')
    if fault == 'tone':
        draw.rectangle((169,83,192,96),fill='#FFEACC')
    if fault == 'outside':
        draw.point((3,450),fill='white')
    return im


def read_centers(im):
    # Read from rendered pixels, not from the predicted transformation.
    found = []
    for box in ((130,60,185,85),(185,60,215,85),(110,140,165,170),(185,140,215,170)):
        x0, y0, x1, y1 = box
        points = [(x,y) for y in range(y0,y1) for x in range(x0,x1)
                  if im.getpixel((x,y)) == (251,0,68)]
        if len(points) != 9:
            raise ValueError("Missing test landmark")
        found.append([sum(c)/len(c) for c in zip(*points)])
    spec = floor_spec()
    for i in range(2):
        spec['segments'][i]['xy'] = found[2*i:2*i+2]
    return spec


class PlaneQC(unittest.TestCase):
    def test_raster_projective_spacing(self):
        r = assess(read_centers(grid_fixture()))
        self.assertEqual(r['status'], 'consistent')
        for row, n in zip(r['segments'], (36,60)):
            self.assertAlmostEqual(row['expected_px'], n)
            self.assertEqual(row['observed_px'], n)
            self.assertAlmostEqual(row['angle_delta_deg'], 0)

    def test_raster_constant_size_paste(self):
        r = assess(read_centers(grid_fixture('paste')))
        self.assertEqual(r['status'], 'review')
        self.assertAlmostEqual(r['max_error_px'], 24)
        self.assertEqual(r['segments'][0]['observed_px'], 60)

    def test_raster_direction_mismatch(self):
        r = assess(read_centers(grid_fixture('tilt')))
        self.assertEqual(r['status'], 'review')
        self.assertAlmostEqual(r['max_error_px'], 8)
        self.assertGreater(abs(r['segments'][0]['angle_delta_deg']), 10)

    def test_raster_displaced_joint(self):
        r = assess(read_centers(grid_fixture('drift')))
        self.assertEqual(r['status'], 'review')
        self.assertAlmostEqual(r['max_error_px'], 6)

    def test_front_parallel_equal_spacing_is_valid(self):
        spec = floor_spec()
        spec['corners'] = [[20,20],[380,20],[380,220],[20,220]]
        spec['segments'][0]['xy'] = [[110,70],[200,70]]
        spec['segments'][1]['xy'] = [[110,170],[200,170]]
        self.assertEqual(assess(spec)['status'], 'consistent')

    def test_two_vanishing_directions_and_plane_boundary(self):
        # Second plane has a distinct orientation, not the first plane's grid.
        def second(uv):
            u,v = uv
            return [(340*u + 45*v + 22)/(1+.4*u+.15*v),
                    (100*u + 290*v + 35)/(1+.4*u+.15*v)]
        spec = floor_spec()
        spec['scope'] = 'composite'
        spec['corners'] = [second(uv) for uv in ((0,0),(1,0),(1,1),(0,1))]
        for line in spec['segments']:
            line['xy'] = [second(p) for p in line['uv']]
        self.assertEqual(assess(spec)['status'], 'consistent')
        spec['corners'] = floor_spec()['corners']
        self.assertEqual(assess(spec)['status'], 'review')
        spec['surface'] = 'mixed'
        self.assertEqual(assess(spec)['reason'], 'separate_planes_or_check_source')

    def test_parallel_lines_shifted_together(self):
        spec = floor_spec()
        spec['segments'][0]['xy'] = [[168,71],[204,71]]
        r = assess(spec)
        self.assertEqual(r['status'], 'review')
        self.assertAlmostEqual(r['segments'][0]['angle_delta_deg'], 0)
        self.assertAlmostEqual(r['segments'][0]['observed_px'], r['segments'][0]['expected_px'])

    def test_only_text_or_locked_scene_excluded(self):
        for scope in ('text_only','locked'):
            self.assertEqual(assess({'scope':scope,'surface':'plane'})['status'], 'not_applicable')

    def test_nonplane_and_underconstrained_scenes(self):
        for surface in ('natural','curved'):
            r = assess(dict(scope='composite',surface=surface))
            self.assertEqual(r['status'], 'not_applicable')
        for surface in ('occluded','uncertain','mixed'):
            self.assertEqual(assess(dict(scope='repair',surface=surface))['status'], 'review')

    def test_missing_anchors_or_tolerance(self):
        for key in ('corners','segments','tolerance_px'):
            spec = floor_spec()
            del spec[key]
            self.assertEqual(assess(spec)['status'], 'review')
        spec = floor_spec()
        spec['segments'].pop()
        self.assertEqual(assess(spec)['status'], 'review')

    def test_folded_collinear_or_reversed_corners(self):
        for points in ([[0,0],[1,1],[1,0],[0,1]],[[0,0],[10,0],[20,0],[30,0]],
                       [[2,2]]*4,list(reversed(floor_spec()['corners']))):
            spec = floor_spec()
            spec['corners'] = points
            self.assertEqual(assess(spec)['status'], 'review')

    def test_no_reuse_of_reference_or_duplicate_measurements(self):
        spec = floor_spec()
        spec['segments'][1] = spec['segments'][0]
        self.assertEqual(assess(spec)['reason'], 'duplicate_sample')
        for invalid in ([0,0],[1,1],[1.1,.2]):
            spec = floor_spec()
            spec['segments'][1]['uv'][0] = invalid
            self.assertEqual(assess(spec)['status'], 'review')

    def test_no_fixed_tolerance_or_nonfinite_measurements(self):
        spec = floor_spec()
        spec['segments'][0]['xy'][0][0] += 0.75
        self.assertEqual(assess(spec)['status'], 'consistent')
        spec['tolerance_px'] = .5
        self.assertEqual(assess(spec)['status'], 'review')
        spec['tolerance_px'] = 20
        self.assertEqual(assess(spec)['reason'], 'sample_not_resolvable')
        for val in (0, -1, True, float('nan'), float('inf')):
            spec['tolerance_px'] = val
            with self.assertRaises(ValueError):
                assess(spec)

    def test_locked_pixels_and_geometry_need_separate_checks(self):
        with tempfile.TemporaryDirectory() as folder:
            p,q,r = [Path(folder)/n for n in ('before.png','after.png','outside.png')]
            icc = ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes()
            for path, kind in ((p,'paste'),(q,'none'),(r,'outside')):
                grid_fixture(kind).save(path,icc_profile=icc)
            allow = ['125,48,79,62']
            self.assertEqual(compare(p,q,allow)['protected_changed_pixels'],0)
            self.assertEqual(compare(p,r,allow)['protected_changed_pixels'],1)
            with Image.open(r) as bad:
                self.assertEqual(assess(read_centers(bad))['status'],'consistent')

    def test_scale_and_translation_change_pixel_units(self):
        for scale in (.5,1.0,1.5,2.0):
            for kind, expected in (('none','consistent'),('drift','review')):
                spec = read_centers(grid_fixture(kind))
                def move(pair):
                    return [scale*pair[0]+35, scale*pair[1]+80]
                spec['corners'] = [move(p) for p in spec['corners']]
                for m in spec['segments']:
                    m['xy'] = [move(p) for p in m['xy']]
                spec['tolerance_px'] *= scale
                r = assess(spec)
                self.assertEqual(r['status'],expected)
                if kind == 'drift':
                    self.assertAlmostEqual(r['max_error_px'],6*scale)

    def test_tone_change_cannot_be_cleared_by_geometry_alone(self):
        before, altered = grid_fixture(), grid_fixture('tone')
        r = assess(read_centers(altered))
        self.assertEqual(r['status'], 'consistent')
        self.assertEqual(r['reason'], 'sampled_endpoints_only')
        self.assertNotEqual(before.getpixel((177,87)), altered.getpixel((177,87)))

    def test_controls_from_another_surface_do_not_certify_selected_plane(self):
        spec = floor_spec()
        spec['corners'][1][0] += 45
        self.assertEqual(assess(spec)['status'], 'review')

    def test_independent_camera_views(self):
        # Project a tilted facade with horizontal and vertical foreshortening.
        # Check two window rows for multiple camera poses and ray depths.
        for yaw in (-45,-15,0,25,50):
            for tilt in (-12,0,12):
                for depth in (4,9):
                    a,b=map(math.radians,(yaw,tilt))
                    def camera(uv):
                        x,y = 2*uv[0]-1, 2*uv[1]-1
                        z = depth-x*math.sin(a)+y*math.sin(b)*math.cos(a)
                        return [540+800*(x*math.cos(a)+y*math.sin(b)*math.sin(a))/z,
                                675+800*y*math.cos(b)/z]
                    spec = floor_spec()
                    spec['corners'] = [camera(p) for p in ((0,0),(1,0),(1,1),(0,1))]
                    for seg in spec['segments']:
                        seg['xy'] = [[round(k) for k in camera(uv)] for uv in seg['uv']]
                    self.assertEqual(assess(spec)['status'],'consistent')
                    spec['segments'][1]['xy'][0][1] += 4
                    self.assertEqual(assess(spec)['status'],'review')

    def test_cli_reports_review_skip_and_input_error(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'case.json'
            for obj,status in ((floor_spec(),0),({'scope':'repair'},2),
                               ({'scope':'locked'},3),({},1)):
                original = json.dumps(obj)
                p.write_text(original,encoding='utf-8')
                proc = subprocess.run([sys.executable,str(ROOT/'scripts'/'dm_plane_qc.py'),
                                       '--spec',str(p)],capture_output=True,text=True)
                self.assertEqual(proc.returncode,status,proc.stderr)
                self.assertEqual(p.read_text(encoding='utf-8'), original)
                self.assertIn('status',json.loads(proc.stderr if status==1 else proc.stdout))


if __name__ == '__main__':
    unittest.main()
