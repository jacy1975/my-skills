#!/usr/bin/env python3
"""Deterministic 4:5 Traditional-Chinese DM layout preflight using editable text data.

This is NOT OCR. Inputs must be the final editable text lines and their measured
Pillow font/box layout. Recheck in the actual target renderer and visually.

  python scripts/dm_typography_qc.py --spec tests/fixture.json \
      --preview simulated.png --report report.json

Exit 0=pass, 2=layout QC fail, 1=input/runtime error.
Requires Pillow and a locally available licensed CJK font; fonts are never bundled.
"""
import argparse
import json
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageCms
if __package__:
    from .footer_geometry import footer_geometry
else:
    from footer_geometry import footer_geometry

# Basic conservative Taiwan Traditional-Chinese horizontal line-break checks.
# Contextual rules (quotes, hanging punctuation, alternate glyphs) still require
# target layout engine, original source text, and visual review.
NO_LINE_START = set('，。、；：！？％‰）】》〉」』〕〗〙')
NO_LINE_END = set('（【《〈「『〔〖〘')


def _rect_intersects(a, b):
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def assess(spec):
    errors = []
    measurements = {}
    dims = spec.get('canvas')
    if not isinstance(dims, list) or len(dims) != 2 or not all(isinstance(x,int) and x>0 for x in dims):
        raise ValueError('canvas must be positive integer [width,height]')
    width, height = dims
    if width * 5 != height * 4:
        errors.append({'code':'not_4_to_5','canvas':dims})
    vector_h, footer_h = footer_geometry(width)
    footer_y = height - footer_h
    left, top, right = spec.get('safe_margins', [0,0,0])
    right = width - right
    if not (0 <= left <= right <= width and 0 <= top <= height):
        raise ValueError('bad safe_margins')
    canvas = Image.new('RGB', (width,height),tuple(spec.get('background',[230,234,237])))
    brush = ImageDraw.Draw(canvas)
    font_cache = {}
    text_regions = []
    by_id = {}
    for item in spec.get('boxes', []):
        box_id = item['id']
        if box_id in by_id:
            raise ValueError(f'duplicate box id {box_id}')
        by_id[box_id] = item
        x,y,bw,bh = [int(v) for v in item['rect']]
        lines = item['lines']
        if not isinstance(lines,list) or not all(isinstance(v,str) for v in lines):
            raise ValueError('lines must be list[str]')
        rendered_source = ''.join(lines)
        if 'source' in item and item['source'] != rendered_source:
            errors.append({'code':'source_text_mismatch','id':box_id,'actual':rendered_source,'expected':item['source']})
        for group in item.get('atomic_groups', []):
            if not isinstance(group,str) or not group:
                raise ValueError('atomic_groups require nonempty strings')
            if not any(group in line for line in lines):
                errors.append({'code':'atomic_group_split_or_missing','id':box_id,'group':group})
        for idx,line in enumerate(lines):
            if line and line[0] in NO_LINE_START:
                errors.append({'code':'prohibited_line_start','id':box_id,'line':idx+1,'char':line[0]})
            if line and line[-1] in NO_LINE_END:
                errors.append({'code':'prohibited_line_end','id':box_id,'line':idx+1,'char':line[-1]})
        if bw<=0 or bh<=0:
            errors.append({'code':'invalid_text_rect','id':box_id})
            continue
        if x<left or y<top or x+bw>right or y+bh>footer_y:
            errors.append({'code':'text_box_outside_safe_area','id':box_id,'rect':item['rect'],'footer_y':footer_y})
        font_path = item['font']
        font_size=int(item['font_size'])
        if font_size<=0:
            raise ValueError('font_size must be positive')
        font_key=(font_path,font_size,int(item.get('font_index',0)))
        if font_key not in font_cache:
            font_cache[font_key]=ImageFont.truetype(font_path,font_size,index=font_key[2])
        font=font_cache[font_key]
        advance = int(item.get('line_advance',round(font_size*1.35)))
        if advance <= 0:
            raise ValueError('line_advance must be positive')
        actuals=[]
        ink_color=tuple(item.get('fill',[26,45,65]))
        for idx,line in enumerate(lines):
            # This checks actual glyph bounding boxes; not merely character counts.
            bbox = brush.textbbox((0,0),line,font=font,anchor='lt')
            lw,lh=bbox[2]-bbox[0],bbox[3]-bbox[1]
            tx,ty=x,y+idx*advance
            rect=(tx,ty,tx+lw,ty+lh)
            actuals.append(rect)
            if lw>bw or (idx*advance)+lh>bh:
                errors.append({'code':'glyph_overflow','id':box_id,'line':idx+1,'glyph_size':[lw,lh], 'box':[bw,bh]})
            if idx and (idx*advance)<((idx-1)*advance+prev_h):
                errors.append({'code':'line_collision','id':box_id,'line':idx+1})
            prev_h=lh
            if rect[0]<left or rect[1]<top or rect[2]>right or rect[3]>footer_y:
                errors.append({'code':'glyph_outside_safe_area','id':box_id,'line':idx+1,'bbox':rect})
            brush.text((tx,ty),line,font=font,anchor='lt',fill=ink_color)
            if line:
                text_regions.append((box_id, idx+1, rect))
        measurements[box_id]={'rect':[x,y,bw,bh],'glyph_rects':[list(t) for t in actuals]}
    # Prevent different boxes' actually drawn glyphs from intersecting.
    for i,(a,ai,ra) in enumerate(text_regions):
        for b,bi,rb in text_regions[i+1:]:
            if a!=b and _rect_intersects(ra,rb):
                errors.append({'code':'cross_box_glyph_collision','boxes':[a,b]})
    # Check per-pair source grouping; dates and prices may be on separate lines in
    # one designated group, but cannot be mixed between separate price-date rows.
    for pair in spec.get('price_date_pairs',[]):
        box_id = pair['box_id']
        if box_id not in by_id:
            errors.append({'code':'missing_pair_box','id':pair['id'],'box':box_id})
            continue
        lines=by_id[box_id]['lines']
        for field in ('date','price'):
            value=pair[field]
            if not any(value in line for line in lines):
                errors.append({'code':'price_date_pair_mismatch','pair_id':pair['id'],'field':field,'expected':value,'box':box_id})
    return {'status':'pass' if not errors else 'fail', 'canvas':dims, 'footer_reserved_px':footer_h,
            'footer_y':footer_y, 'footer_vector_height_px':vector_h,
            'footer_vector_y':height-vector_h, 'errors':errors, 'measurements':measurements},canvas


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--spec',required=True)
    ap.add_argument('--preview',help='Optional synthetic raster review preview (not a commercial DM)')
    ap.add_argument('--report',help='Optional JSON QC report')
    a=ap.parse_args()
    try:
        spec=json.loads(Path(a.spec).read_text(encoding='utf-8'))
        result,preview=assess(spec)
        if a.preview:
            # Unlike content art, this is only a synthetic typography fixture.
            Path(a.preview).parent.mkdir(parents=True,exist_ok=True)
            icc=ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes()
            preview.save(a.preview,'PNG',icc_profile=icc)
        if a.report:
            Path(a.report).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return 0 if result['status']=='pass' else 2
    except Exception as e:
        print(json.dumps({'status':'error','message':str(e)},ensure_ascii=False),file=sys.stderr)
        return 1


if __name__=='__main__':
    sys.exit(main())
