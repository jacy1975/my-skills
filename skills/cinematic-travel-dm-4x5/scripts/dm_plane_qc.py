#!/usr/bin/env python3
"""Read-only planar QC from independent, manually marked segments on one surface.

The four corners map a known rectangular grid to its image in clockwise order.
Check samples must be independent of the fitted corners. No automatic image
recognition, edit authorization, or aesthetic verdict. See learning-2026-12-29.md.
"""
import argparse
import json
import math
from pathlib import Path
import sys


def finite(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("Expected a finite number")
    return value


def point(pair):
    if not isinstance(pair, (list, tuple)) or len(pair) != 2:
        raise ValueError("Expected a two-dimensional point")
    return tuple(finite(v) for v in pair)


def subtract(a, b):
    return a[0] - b[0], a[1] - b[1]


def cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def projection(corners):
    """Map (0,0), (1,0), (1,1), (0,1) onto a convex quadrilateral."""
    a, b, c, d = corners
    edges = [subtract(q, p) for p, q in zip((a,b,c,d), (b,c,d,a))]
    scale = max(math.hypot(*e) for e in edges)
    # Reject reversed, folded or numerically singular annotations. +y is down.
    if any(cross(edges[i-1], edges[i]) <= 1e-10 * scale**2 for i in range(4)):
        return None
    s, t = subtract(b, c), subtract(d, c)
    k = subtract(subtract(a, b), subtract(d, c))
    g, h = cross(k, t) / cross(s, t), cross(s, k) / cross(s, t)
    if min(1+g, 1+h, 1+g+h) <= 1e-10:
        return None

    def project(uv):
        u, v = uv
        divisor = 1 + g*u + h*v
        return tuple(a[i] + ((1+g)*(b[i]-a[i])*u +
                             (1+h)*(d[i]-a[i])*v) / divisor for i in (0,1))
    return project


def assess(spec):
    """Compare only the supplied points, in pixels of the measured output."""
    if not isinstance(spec, dict):
        raise ValueError("Expected an object for one plane")
    scope = spec.get('scope')
    surface = spec.get('surface')
    if scope in ('locked', 'text_only'):
        return dict(status='not_applicable', reason='no_scene_edit')
    if scope not in ('composite', 'repair'):
        raise ValueError("Specify scope: composite, repair, locked or text_only")
    if surface in ('natural', 'curved'):
        return dict(status='not_applicable', reason='no_single_plane')
    if surface != 'plane':
        return dict(status='review', reason='separate_planes_or_check_source')
    marks = spec.get('segments')
    nodes = spec.get('corners')
    if not isinstance(nodes, list) or len(nodes) != 4:
        return dict(status='review', reason='need_four_corners')
    corners = [point(p) for p in nodes]
    project = projection(corners)
    if not project:
        return dict(status='review', reason='invalid_corner_geometry_or_order')
    if not isinstance(marks, list) or len(marks) < 2:
        return dict(status='review', reason='need_independent_samples')
    if spec.get('tolerance_px') is None:
        return dict(status='review', reason='set_tolerance_from_source')
    tol = finite(spec['tolerance_px'])
    if tol <= 0:
        raise ValueError("tolerance_px must be positive")
    findings, seen = [], set()
    for mark in marks:
        if not isinstance(mark, dict):
            raise ValueError("Expected uv and xy point pairs")
        u0, u1 = map(point, mark['uv'])
        p0, p1 = map(point, mark['xy'])
        if not all(0 <= k <= 1 for k in (*u0, *u1)):
            return dict(status='review', reason='outside_reference_plane')
        if any(u in ((0,0),(1,0),(1,1),(0,1)) for u in (u0,u1)):
            return dict(status='review', reason='corner_is_not_a_check_point')
        pair = frozenset((u0, u1))
        if pair in seen:
            return dict(status='review', reason='duplicate_sample')
        seen.add(pair)
        q0, q1 = project(u0), project(u1)
        expected, measured = math.dist(q0, q1), math.dist(p0, p1)
        if min(expected, measured) <= 2 * tol:
            return dict(status='review', reason='sample_not_resolvable')
        off = max(math.dist(q0, p0), math.dist(q1, p1))
        a, b = subtract(q1, q0), subtract(p1, p0)
        angle = math.degrees(math.atan2(cross(a, b), a[0]*b[0] + a[1]*b[1]))
        findings.append(dict(expected_px=expected, observed_px=measured,
                             angle_delta_deg=angle, max_error_px=off))
    worst = max(item['max_error_px'] for item in findings)
    ok = worst <= tol
    return dict(status='consistent' if ok else 'review',
                reason='sampled_endpoints_only' if ok else 'check_alignment',
                max_error_px=worst, tolerance_px=tol, segments=findings)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--spec', type=Path, required=True)
    args = cli.parse_args()
    try:
        result = assess(json.loads(args.spec.read_text(encoding='utf-8')))
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return {'consistent': 0, 'not_applicable': 3, 'review': 2}[result['status']]
    except (OSError, KeyError, ValueError, TypeError, ArithmeticError) as exc:
        print(json.dumps(dict(status='error', message=str(exc))), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
